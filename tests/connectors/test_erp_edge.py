from __future__ import annotations

import os
from dataclasses import replace
from datetime import timedelta

import pytest
from test_erp_acquisition_postgres import NOW
from test_erp_acquisition_postgres import setup as setup

from fyralis.connectors.erp_synthetic.assignment import ErpAssignmentV1
from fyralis.connectors.erp_synthetic.edge import (
    EdgeProviderConfiguration,
    EdgeTransportUnavailable,
    ErpEdgeAgent,
    ErpGatewayClient,
)
from fyralis.connectors.erp_synthetic.gateway import ErpGatewayMount, ErpGatewayServer
from fyralis.connectors.erp_synthetic.spool import EncryptedErpSpool
from fyralis.connectors.runtime import AcquisitionStateConflict


@pytest.fixture
def edge_runtime(setup, tmp_path):
    executor, resource, service, calls = setup
    required = [
        "FYRALIS_ERP_TLS_SERVER_CERTIFICATE",
        "FYRALIS_ERP_TLS_SERVER_KEY",
        "FYRALIS_ERP_TLS_CA",
        "FYRALIS_ERP_TLS_CLIENT_A_CERTIFICATE",
        "FYRALIS_ERP_TLS_CLIENT_A_KEY",
        "FYRALIS_ERP_TLS_EDGE_CLIENT_CA",
    ]
    if not all(os.environ.get(k) for k in required):
        pytest.skip("dedicated mTLS edge proof topology required; not qualification")
    mount = ErpGatewayMount(
        [executor],
        peer_companies={
            "erp-synthetic-client-company-a": "synthetic_company_a",
            "erp-synthetic-client-company-b": "synthetic_company_b",
        },
    )
    with ErpGatewayServer(
        mount,
        certificate=os.environ[required[0]],
        private_key=os.environ[required[1]],
        ca=os.environ["FYRALIS_ERP_TLS_EDGE_CLIENT_CA"],
    ) as server:
        client = ErpGatewayClient(
            server.endpoint,
            ca=os.environ[required[2]],
            certificate=os.environ[required[3]],
            private_key=os.environ[required[4]],
        )
        spool = EncryptedErpSpool(tmp_path / "spool", b"k" * 32)
        agent = ErpEdgeAgent(
            executor.company_id,
            client,
            spool,
            {
                "synthetic://synthetic_company_a/semantic": EdgeProviderConfiguration(
                    service.endpoint, executor.resolve_credential
                )
            },
            clock=lambda: NOW,
        )
        try:
            yield executor, resource, service, calls, mount, agent
        finally:
            spool.close()


def test_mtls_edge_exact_capture_and_lost_ack_recovery(edge_runtime):
    executor, resource, service, _, mount, agent = edge_runtime
    mount.lose_next_ack = True
    with pytest.raises(EdgeTransportUnavailable):
        agent.process_one(resource_id="parties")
    assert agent.spool.health()["items"] == 1
    assert executor.state.cursor(executor.installation, resource).cursor_version == 1
    pending = agent.spool.pending()[0][1]
    assert pending is not None
    acknowledgement = agent.process_one(resource_id="parties")
    assert acknowledgement.matches(pending)
    assert agent.spool.health()["items"] == 0 and service.reads == 1


def test_stale_foreign_assignment_before_local_secret_and_gateway_restart(edge_runtime):
    executor, _, service, calls, mount, agent = edge_runtime
    assignment = ErpAssignmentV1.model_validate_json(
        __import__("json").dumps(agent.gateway.post("/assign", {"resource_id": "parties"}))
    )
    agent.spool.reserve(assignment)
    mount.authorize(assignment, company="synthetic_company_a")
    mount.close()  # restarting the gateway releases outstanding authority locks.
    executor.state.register_installation(
        executor.installation.model_copy(update={"installation_generation": 2}), now=NOW
    )
    with pytest.raises(ValueError, match="gateway authority"):
        agent.process_one(resource_id="parties")
    assert not calls and service.reads == 0 and executor.objects.write_count == 0
    with pytest.raises((ValueError, AcquisitionStateConflict)):
        mount.authorize(assignment, company="synthetic_company_b")


def test_completed_lost_ack_after_expiry_needs_no_provider_read(edge_runtime):
    executor, resource, service, _, mount, agent = edge_runtime
    mount.lose_next_ack = True
    with pytest.raises(EdgeTransportUnavailable):
        agent.process_one(resource_id="parties")
    executor.clock = lambda: NOW + timedelta(seconds=61)
    agent.clock = executor.clock
    acknowledgement = agent.process_one(resource_id="parties")
    assert acknowledgement.raw_length > 0 and service.reads == 1
    assert executor.state.cursor(executor.installation, resource).cursor_version == 1
    assert agent.spool.health()["items"] == 0


def test_company_b_certificate_cannot_read_company_a(edge_runtime):
    executor, _, service, calls, _, agent = edge_runtime
    foreign = ErpGatewayClient(
        agent.gateway.endpoint,
        ca=os.environ["FYRALIS_ERP_TLS_CA"],
        certificate=os.environ["FYRALIS_ERP_TLS_CLIENT_B_CERTIFICATE"],
        private_key=os.environ["FYRALIS_ERP_TLS_CLIENT_B_KEY"],
    )
    with pytest.raises(ValueError, match="gateway authority"):
        replace(agent, gateway=foreign).process_one(resource_id="parties")
    assert not calls and service.reads == 0 and executor.objects.write_count == 0


def test_built_edge_process_kill_restart_preserves_exact_spool(edge_runtime, tmp_path):
    import json
    import subprocess
    import threading
    import uuid
    from datetime import UTC, datetime

    executor, resource, service, _, mount, agent = edge_runtime
    executor.clock = lambda: datetime.now(UTC)
    directory = tmp_path / "process"
    directory.mkdir(mode=0o700)
    for name, value in [("key", b"k" * 32), ("token", b"fabricated-synthetic_company_a")]:
        path = directory / name
        path.write_bytes(value)
        path.chmod(0o600)
    config = {
        "company_id": "synthetic_company_a",
        "resources": ["parties"],
        "max_pages": 1,
        "workers": 1,
        "gateway": agent.gateway.endpoint,
        "ca": "/edge/ca.pem",
        "certificate": "/edge/client.pem",
        "private_key": "/edge/client.key",
        "spool": "/edge/state/spool",
        "spool_key": "/edge/state/key",
        "provider_credential": "/edge/state/token",
        "provider": service.endpoint,
        "configuration_reference": "synthetic://synthetic_company_a/semantic",
    }
    (directory / "config.json").write_text(json.dumps(config))
    entered, release = threading.Event(), threading.Event()

    def hold():
        entered.set()
        assert release.wait(10)

    mount.before_complete = hold
    name = "fyralis-erp-edge-kill-" + uuid.uuid4().hex[:10]
    command = [
        "docker",
        "run",
        "--name",
        name,
        "--network",
        "host",
        "--user",
        f"{os.getuid()}:{os.getgid()}",
        "-v",
        f"{directory}:/edge/state",
        "-v",
        f"{os.environ['FYRALIS_ERP_TLS_CA']}:/edge/ca.pem:ro",
        "-v",
        f"{os.environ['FYRALIS_ERP_TLS_CLIENT_A_CERTIFICATE']}:/edge/client.pem:ro",
        "-v",
        f"{os.environ['FYRALIS_ERP_TLS_CLIENT_A_KEY']}:/edge/client.key:ro",
        "fyralis-erp-edge:local-proof",
        "agent",
        "/edge/state/config.json",
    ]
    child = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert entered.wait(8), child.poll()
        sealed = list((directory / "spool").glob("*.spool"))
        assert len(sealed) == 1
        assert b"Fabricated Party" not in sealed[0].read_bytes()
        subprocess.run(
            ["docker", "kill", "--signal", "KILL", name], check=True, capture_output=True
        )
        child.communicate(timeout=5)
        assert child.returncode != 0
        release.set()
        mount.before_complete = lambda: None
        subprocess.run(["docker", "rm", name], check=True, capture_output=True)
        recovered = subprocess.run(command, capture_output=True, text=True, timeout=20)
        assert recovered.returncode == 0, recovered.stdout + recovered.stderr
        acknowledgement = json.loads(recovered.stdout)
        assert acknowledgement["raw_length"] == 445
        assert not list((directory / "spool").glob("*.spool"))
        assert service.reads == 1
        assert executor.state.cursor(executor.installation, resource).cursor_version == 1
    finally:
        release.set()
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)


def test_mtls_edge_native_encrypted_custody(edge_runtime):
    import json
    from pathlib import Path

    from fyralis.connectors.runtime import (
        KafkaConfirmedPublisher,
        KafkaRuntimeConfig,
        S3RawObjectStore,
        S3RawObjectStoreConfig,
        provision_ingestion_topics_v1,
    )

    executor, resource, service, _, mount, agent = edge_runtime
    config = KafkaRuntimeConfig(
        bootstrap_servers=os.environ["FYRALIS_ERP_KAFKA_BOOTSTRAP_SERVERS"],
        client_id="erp-edge-native",
        security_protocol="SSL",
        ssl_ca_location=os.environ["FYRALIS_ERP_KAFKA_SSL_CA_LOCATION"],
        ssl_certificate_location=os.environ["FYRALIS_ERP_KAFKA_SSL_CERTIFICATE_LOCATION"],
        ssl_key_location=os.environ["FYRALIS_ERP_KAFKA_SSL_KEY_LOCATION"],
    )
    provision_ingestion_topics_v1(config)
    with S3RawObjectStore(
        S3RawObjectStoreConfig(
            bucket=os.environ["FYRALIS_ERP_RAW_BUCKET"],
            endpoint_url=os.environ["FYRALIS_ERP_S3_ENDPOINT"],
            region="us-east-1",
            retention_class="erp-synthetic",
            max_object_bytes=65536,
            server_side_encryption="aws:kms",
            kms_key_id=os.environ["FYRALIS_ERP_S3_KMS_KEY_ID"],
        )
    ) as store:
        broker = KafkaConfirmedPublisher(config)
        try:
            executor.objects = executor.reader = store
            executor.broker = broker
            mount.lose_next_ack = True
            with pytest.raises(EdgeTransportUnavailable):
                agent.process_one(resource_id="parties")
            pending = agent.spool.pending()[0][1]
            assert pending is not None
            ack = agent.process_one(resource_id="parties")
            receipt = executor.state.capture_attempt(executor.installation, ack.capture_id).receipt
            assert ack.matches(pending) and receipt is not None
            assert (
                store.read_verified(
                    ack.object_key, expected_digest=ack.raw_digest, expected_length=ack.raw_length
                )
                == pending.exact_bytes()
            )
            assert receipt.raw_message_digest == ack.message_digest
            assert executor.state.cursor(executor.installation, resource).cursor_version == 1
            assert service.reads == 1 and agent.spool.health()["items"] == 0
            import base64
            import hashlib

            changed = pending.exact_bytes().replace(b"Fabricated Party", b"Fabricated Other")
            forged = pending.model_copy(
                update={
                    "raw_base64": base64.b64encode(changed).decode(),
                    "raw_digest": hashlib.sha256(changed).hexdigest(),
                    "raw_length": len(changed),
                }
            )
            published = broker.metrics().confirmed_deliveries
            with pytest.raises(ValueError, match="gateway authority"):
                agent.gateway.post("/complete", forged.model_dump(mode="json"))
            assert (
                store.read_verified(
                    ack.object_key, expected_digest=ack.raw_digest, expected_length=ack.raw_length
                )
                == pending.exact_bytes()
            )
            assert broker.metrics().confirmed_deliveries == published
            assert executor.state.cursor(executor.installation, resource).cursor_version == 1
            path = os.environ.get("FYRALIS_ERP_EDGE_PROOF_RECEIPT")
            if path:
                Path(path).write_text(
                    json.dumps(
                        {
                            "schema_version": "erp-edge-native-custody-v1",
                            "receipt": receipt.model_dump(mode="json"),
                            "acknowledgement": ack.model_dump(mode="json"),
                            "provider_reads": 1,
                            "cursor_version": 1,
                            "spool_items_after_ack": 0,
                            "lost_ack_recovered": True,
                            "gateway_transport": "mutual-TLS",
                            "raw_object_transport": "verified-HTTPS",
                            "raw_object_encryption": "aws:kms",
                            "raw_broker_transport": "mutual-TLS",
                        },
                        sort_keys=True,
                        indent=2,
                    )
                    + "\n"
                )
        finally:
            broker.close()


def test_gateway_process_kill_releases_permit_and_restart_fences_old_assignment(
    edge_runtime, tmp_path
):
    import json
    import multiprocessing
    import threading
    import time

    executor, _resource, service, calls, _, agent = edge_runtime
    assignment = ErpAssignmentV1.model_validate_json(
        json.dumps(agent.gateway.post("/assign", {"resource_id": "parties"}))
    )
    agent.spool.reserve(assignment)
    context = multiprocessing.get_context("fork")
    children = []

    def start():
        parent, child = context.Pipe()

        def serve():
            mount = ErpGatewayMount(
                [executor], peer_companies={"erp-synthetic-client-company-a": "synthetic_company_a"}
            )
            with ErpGatewayServer(
                mount,
                certificate=os.environ["FYRALIS_ERP_TLS_SERVER_CERTIFICATE"],
                private_key=os.environ["FYRALIS_ERP_TLS_SERVER_KEY"],
                ca=os.environ["FYRALIS_ERP_TLS_EDGE_CLIENT_CA"],
            ) as server:
                child.send(server.endpoint)
                while True:
                    time.sleep(0.1)

        process = context.Process(target=serve)
        process.start()
        children.append(process)
        assert parent.poll(3)
        endpoint = parent.recv()
        return process, ErpGatewayClient(
            endpoint,
            ca=os.environ["FYRALIS_ERP_TLS_CA"],
            certificate=os.environ["FYRALIS_ERP_TLS_CLIENT_A_CERTIFICATE"],
            private_key=os.environ["FYRALIS_ERP_TLS_CLIENT_A_KEY"],
        )

    try:
        process, client = start()
        assert client.post("/authorize", assignment.model_dump(mode="json")) == {"authorized": True}
        done = threading.Event()
        successor = executor.installation.model_copy(update={"installation_generation": 2})

        def rotate():
            executor.state.register_installation(successor, now=NOW)
            done.set()

        rotation = threading.Thread(target=rotate)
        rotation.start()
        assert not done.wait(0.1)
        process.kill()
        process.join(3)
        assert done.wait(3)
        rotation.join()
        _, restarted = start()
        agent.gateway = restarted
        with pytest.raises(ValueError, match="gateway authority"):
            agent.process_one(resource_id="parties")
        assert not calls and service.reads == 0
        assert agent.spool.health()["items"] == 1
    finally:
        for process in children:
            if process.is_alive():
                process.kill()
            process.join(3)


def test_forged_expiry_and_cursor_cannot_authorize_provider_read(edge_runtime):
    import json

    _executor, _, service, calls, mount, agent = edge_runtime
    assignment = ErpAssignmentV1.model_validate_json(
        json.dumps(agent.gateway.post("/assign", {"resource_id": "parties"}))
    )
    for changed in [
        {"expires_at": assignment.expires_at + timedelta(hours=1)},
        {"cursor_version_before": 1},
    ]:
        forged = assignment.model_copy(update=changed)
        with pytest.raises((ValueError, AcquisitionStateConflict)):
            mount.authorize(forged, company="synthetic_company_a")
    assert not mount.permits and not calls and service.reads == 0


def test_acknowledged_page_releases_lease_for_next_page(edge_runtime):
    executor, resource, service, _, _, agent = edge_runtime
    first = agent.process_one(resource_id="parties")
    second = agent.process_one(resource_id="parties")
    assert first.capture_id != second.capture_id
    assert service.reads == 2
    assert executor.state.cursor(executor.installation, resource).cursor_version == 2


def test_concurrent_duplicate_uploads_share_one_durable_receipt(edge_runtime):
    from concurrent.futures import ThreadPoolExecutor

    executor, resource, service, _, mount, agent = edge_runtime
    mount.lose_next_ack = True
    with pytest.raises(EdgeTransportUnavailable):
        agent.process_one(resource_id="parties")
    completion = agent.spool.pending()[0][1]
    assert completion is not None

    def upload(_):
        return agent.gateway.post("/complete", completion.model_dump(mode="json"))

    with ThreadPoolExecutor(max_workers=4) as pool:
        acknowledgements = list(pool.map(upload, range(4)))
    assert len({a["receipt_digest"] for a in acknowledgements}) == 1
    assert service.reads == 1 and executor.broker.publish_count == 1
    assert executor.state.cursor(executor.installation, resource).cursor_version == 1
    assert not mount.capture_locks


@pytest.mark.parametrize(
    "fault",
    ["rate_limit", "outage", "timeout", "credential_expired", "terminal_denial", "malformed"],
)
def test_remote_failure_feedback_explicit_correction_native_completion(edge_runtime, fault):
    from fyralis.connectors.erp_synthetic import ErpBoundsV1, ErpProviderFailure
    from fyralis.connectors.erp_synthetic.scheduling import ErpSchedulingPolicyV1
    from fyralis.connectors.runtime import (
        KafkaConfirmedPublisher,
        KafkaRuntimeConfig,
        S3RawObjectStore,
        S3RawObjectStoreConfig,
        provision_ingestion_topics_v1,
    )

    executor, resource, service, _, mount, agent = edge_runtime
    clock = [NOW]
    executor.clock = lambda: clock[0]
    agent.clock = executor.clock
    if fault == "timeout":
        executor.bounds = ErpBoundsV1(timeout_seconds=0.03)
    mount.failure_handler = ErpSchedulingPolicyV1().failure_handler
    config = KafkaRuntimeConfig(
        bootstrap_servers=os.environ["FYRALIS_ERP_KAFKA_BOOTSTRAP_SERVERS"],
        client_id="erp-edge-correction",
        security_protocol="SSL",
        ssl_ca_location=os.environ["FYRALIS_ERP_KAFKA_SSL_CA_LOCATION"],
        ssl_certificate_location=os.environ["FYRALIS_ERP_KAFKA_SSL_CERTIFICATE_LOCATION"],
        ssl_key_location=os.environ["FYRALIS_ERP_KAFKA_SSL_KEY_LOCATION"],
    )
    provision_ingestion_topics_v1(config)
    with S3RawObjectStore(
        S3RawObjectStoreConfig(
            bucket=os.environ["FYRALIS_ERP_RAW_BUCKET"],
            endpoint_url=os.environ["FYRALIS_ERP_S3_ENDPOINT"],
            region="us-east-1",
            retention_class="erp-synthetic",
            max_object_bytes=65536,
            server_side_encryption="aws:kms",
            kms_key_id=os.environ["FYRALIS_ERP_S3_KMS_KEY_ID"],
        )
    ) as store:
        broker = KafkaConfirmedPublisher(config)
        try:
            executor.objects = executor.reader = store
            executor.broker = broker
            service.fault = fault
            with pytest.raises(ErpProviderFailure) as failed:
                agent.process_one(resource_id="parties")
            assert failed.value.kind == {"malformed": "malformed_response"}.get(fault, fault)
            assert agent.spool.health()["items"] == 0
            assert executor.state.cursor(executor.installation, resource).cursor_version == 0
            assert service.reads == 1
            clock[0] += timedelta(seconds=1)
            if fault in {"credential_expired", "terminal_denial", "malformed"}:
                executor.state.reset_erp_provider_attempt_budget(
                    executor.installation,
                    resource,
                    operator_id="synthetic-correction-proof",
                    reason="explicit corrected synthetic provider fault",
                    now=clock[0],
                )
            service.fault = None
            acknowledgement = agent.process_one(resource_id="parties")
            assert executor.state.cursor(executor.installation, resource).cursor_version == 1
            assert service.reads == 2
            assert (
                len(
                    store.read_verified(
                        acknowledgement.object_key,
                        expected_digest=acknowledgement.raw_digest,
                        expected_length=acknowledgement.raw_length,
                    )
                )
                == 445
            )
        finally:
            broker.close()


def test_full_spool_stops_agent_before_secret_and_recovers_after_matching_ack(edge_runtime):
    executor, _, service, calls, mount, agent = edge_runtime
    from fyralis.connectors.erp_synthetic.spool import SpoolFull
    from fyralis.connectors.runtime import AcquisitionLaneV1, AcquisitionResourceV1

    products = AcquisitionResourceV1(
        tenant_id=executor.installation.tenant_id,
        source_instance_id=executor.installation.source_instance_id,
        connector_installation_id=executor.installation.connector_installation_id,
        installation_generation=1,
        resource_id="products",
        lane=AcquisitionLaneV1.LIVE,
    )
    executor.state.register_resource(products, now=NOW)
    product_executor = replace(executor, resource_kind="products")
    mount.executors["synthetic_company_a", "products"] = product_executor
    agent.spool.max_items = 1
    mount.lose_next_ack = True
    with pytest.raises(EdgeTransportUnavailable):
        agent.process_one(resource_id="parties")
    assert agent.spool.health()["items"] == 1 and service.reads == len(calls) == 1
    with pytest.raises(SpoolFull):
        agent.process_one(resource_id="products")
    assert service.reads == len(calls) == 1
    assert agent.spool.health()["items"] == 1
    agent.process_one(resource_id="parties")
    assert service.reads == 1 and agent.spool.health()["items"] == 0
    agent.process_one(resource_id="products")
    assert service.reads == len(calls) == 2
    assert executor.state.cursor(executor.installation, products).cursor_version == 1


def test_built_edge_clears_poisoned_central_environment_and_dependencies():
    import hashlib
    import json
    import subprocess
    from pathlib import Path

    keys = [
        "FYRALIS_DATABASE_URL",
        "FYRALIS_AUTHORITY_DATABASE_URL",
        "AWS_ACCESS_KEY_ID",
        "PGPASSWORD",
        "FYRALIS_ERP_DOCKER_DATABASE_DSN",
        "FYRALIS_ERP_S3_ENDPOINT",
        "FYRALIS_ERP_KAFKA_BOOTSTRAP_SERVERS",
    ]
    command = ["docker", "run", "--rm", "--network", "none"]
    for key in keys:
        command.extend(["-e", key + "=poisoned-proof-only"])
    result = subprocess.run(
        [*command, "fyralis-erp-edge:local-proof", "probe"],
        capture_output=True,
        text=True,
        check=True,
    )
    probe = json.loads(result.stdout)
    assert probe["central_environment_absent"]
    assert (
        probe["entrypoint_sha256"]
        == hashlib.sha256(
            (
                Path(__file__).resolve().parents[2] / "deploy/local/erp-core/edge/entrypoint.py"
            ).read_bytes()
        ).hexdigest()
    )
    assert all(probe["central_dependencies_absent"].values())
    assert "poisoned-proof-only" not in result.stdout


def test_spooled_local_stop_retains_upload_capability_without_provider_reread(edge_runtime):
    executor, resource, service, _, _, agent = edge_runtime

    def stop(stage):
        if stage == "spooled":
            raise RuntimeError("injected after durable edge spool")

    agent.after_stage = stop
    with pytest.raises(RuntimeError, match="durable edge spool"):
        agent.process_one(resource_id="parties")
    assert agent.spool.health()["items"] == 1 and service.reads == 1
    agent.after_stage = lambda _: None
    agent.process_one(resource_id="parties")
    assert (
        service.reads == 1
        and executor.state.cursor(executor.installation, resource).cursor_version == 1
    )


def test_provider_admission_waits_for_slow_local_credential_resolution(edge_runtime):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    executor, resource, service, calls, _, agent = edge_runtime
    entered, release, resolved = Event(), Event(), Event()
    stages = []
    configuration = next(iter(agent.configurations.values()))

    def credential():
        entered.set()
        assert release.wait(5), "controlled local credential resolver was not released"
        value = executor.resolve_credential()
        resolved.set()
        return value

    def stage(name):
        if name == "provider_admitted":
            assert resolved.is_set() and service.reads == 0
        stages.append(name)

    configuration.resolve_credential = credential
    agent.after_stage = stage
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(agent.process_one, resource_id="parties")
        try:
            assert entered.wait(5)
            assert "authorized" in stages and "provider_admitted" not in stages
            assert service.reads == 0 and calls == []
        finally:
            release.set()
        acknowledgement = future.result(timeout=10)
    assert stages.count("provider_admitted") == 1
    assert stages.index("authorized") < stages.index("provider_admitted") < stages.index("spooled")
    assert acknowledgement.raw_length > 0 and service.reads == 1 and calls == ["credential"]
    assert executor.state.cursor(executor.installation, resource).cursor_version == 1
    assert agent.spool.health()["items"] == 0


def test_expired_during_local_resolution_has_no_provider_admission(edge_runtime):
    executor, resource, service, calls, _, agent = edge_runtime
    clock = [NOW]
    executor.clock = lambda: clock[0]
    agent.clock = executor.clock
    configuration = next(iter(agent.configurations.values()))
    stages = []
    routes = []
    post = agent.gateway.post

    def observed_post(path, body):
        routes.append(path)
        return post(path, body)

    def expired_credential():
        value = executor.resolve_credential()
        clock[0] = NOW + timedelta(seconds=61)
        return value

    agent.gateway.post = observed_post
    configuration.resolve_credential = expired_credential
    agent.after_stage = stages.append
    with pytest.raises(ValueError, match="assignment scope or expiry"):
        agent.process_one(resource_id="parties")
    assert routes[-1] == "/cancel"
    assert "authorized" in stages and "provider_admitted" not in stages
    assert service.reads == 0 and calls == ["credential"] and executor.objects.write_count == 0
    assert executor.state.cursor(executor.installation, resource).cursor_version == 0
    pending = agent.spool.pending()
    assert len(pending) == 1 and pending[0][1] is None
    assert agent.spool.health()["items"] == 1
    assert all(b"fabricated-" not in path.read_bytes() for path in agent.spool.root.glob("*.spool"))


@pytest.mark.parametrize(
    "path,timeout",
    [
        ("/complete", 40),
        ("/assign", 10),
        ("/authorize", 10),
        ("/cancel", 10),
        ("/failure", 10),
    ],
)
def test_gateway_completion_transport_wait_is_route_scoped(monkeypatch, path, timeout):
    from io import BytesIO

    from fyralis.connectors.erp_synthetic import edge

    calls = []

    def urlopen(request, **kwargs):
        calls.append((request, kwargs))
        return BytesIO(b"{}")

    monkeypatch.setattr(edge, "urlopen", urlopen)
    # This transport-only witness supplies an already constructed TLS context;
    # actual certificate/identity validation remains in the native mTLS tests.
    client = ErpGatewayClient.__new__(ErpGatewayClient)
    client.endpoint = "https://fabricated-gateway.invalid"
    client.context = object()
    assert client.post(path, {}) == {}
    assert len(calls) == 1 and calls[0][1] == {"context": client.context, "timeout": timeout}
    assert calls[0][0].full_url == client.endpoint + path
    with pytest.raises(ValueError, match="route rejected"):
        client.post("/unknown", {})
    with pytest.raises(ValueError, match="request bound"):
        client.post(path, {"oversized": "x" * 100001})
    assert len(calls) == 1


@pytest.mark.parametrize("completed_startup_spool", [False, True])
def test_actual_entrypoint_quota_counts_fresh_live_work_and_bounds_backfill(
    monkeypatch, tmp_path, capsys, completed_startup_spool
):
    import importlib.util
    import json
    import sys
    from pathlib import Path
    from types import SimpleNamespace

    from fyralis.connectors.erp_synthetic import edge, spool

    launcher_path = Path(__file__).resolve().parents[2] / "deploy/local/erp-core/edge/entrypoint.py"
    spec = importlib.util.spec_from_file_location(
        "erp_actual_launcher_quota_witness", launcher_path
    )
    launcher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(launcher)
    # The real launcher scrubs central settings; isolate that behavior from later
    # native tests sharing this pytest process and its owned-infrastructure env.
    monkeypatch.setattr(launcher.os, "environ", dict(launcher.os.environ))
    resources = [
        f"{kind}:{lane}"
        for kind in ("parties", "products", "invoices", "inventory_movements")
        for lane in ("live", "backfill")
    ]
    startup = ["parties:live", "products:live"]
    calls = []
    per_resource = dict.fromkeys(resources, 0)
    spools = []

    class Spool:
        def __init__(self, *_args):
            self.pending_calls = 0
            self.upload_only = set(startup) if completed_startup_spool else set()
            self.closed = False
            spools.append(self)

        def pending(self):
            self.pending_calls += 1
            return [
                (
                    SimpleNamespace(resource_id=resource),
                    object() if completed_startup_spool else None,
                )
                for resource in startup
            ]

        def close(self):
            self.closed = True

    class Agent:
        def __init__(self, company_id, gateway, spool, configurations):
            self.company_id, self.gateway = company_id, gateway
            self.spool, self.configurations = spool, configurations
            self.after_stage = lambda _: None

        def process_one(self, *, resource_id):
            upload = resource_id in self.spool.upload_only
            self.spool.upload_only.discard(resource_id)
            calls.append((resource_id, "upload" if upload else "fresh"))
            if not upload:
                self.after_stage("provider_admitted")
            per_resource[resource_id] += 1
            complete = per_resource[resource_id] == 4
            return SimpleNamespace(
                cycle_complete=complete,
                model_dump=lambda **_: {"resource_id": resource_id, "cycle_complete": complete},
            )

    monkeypatch.setattr(edge, "ErpGatewayClient", lambda *_args, **_kwargs: object())
    monkeypatch.setattr(edge, "ErpEdgeAgent", Agent)
    monkeypatch.setattr(spool, "EncryptedErpSpool", Spool)
    monkeypatch.setattr(launcher.ssl, "create_default_context", lambda **_: object())
    key = tmp_path / "key"
    key.write_bytes(b"k" * 32)
    key.chmod(0o600)
    configuration = tmp_path / "config.json"
    configuration.write_text(
        json.dumps(
            {
                "company_id": "synthetic_company_a",
                "resources": resources,
                "workers": 1,
                "max_pages": 32,
                "gateway": "https://fabricated-gateway.invalid",
                "ca": "unused",
                "certificate": "unused",
                "private_key": "unused",
                "spool": str(tmp_path / "spool"),
                "spool_key": str(key),
                "provider_credential": "unused",
                "provider": "https://fabricated-provider.invalid/page",
                "configuration_reference": "synthetic://synthetic_company_a/capacity",
            }
        )
    )
    monkeypatch.setattr(sys, "argv", [str(launcher_path), "agent", str(configuration)])
    launcher.main()
    assert len(calls) == len(capsys.readouterr().out.splitlines()) == 32
    assert set(per_resource.values()) == {4}
    assert len(spools) == 1 and spools[0].closed and spools[0].pending_calls == 1
    first_backfill = next(
        index
        for index, (resource, kind) in enumerate(calls)
        if resource.endswith(":backfill") and kind == "fresh"
    )
    fresh_live = sum(
        kind == "fresh" and resource.endswith(":live") for resource, kind in calls[:first_backfill]
    )
    assert fresh_live == 12
    assert first_backfill == 12 + (2 if completed_startup_spool else 0)
    assert calls[:2] == [
        (resource, "upload" if completed_startup_spool else "fresh") for resource in startup
    ]
    total_live = sum(kind == "fresh" and resource.endswith(":live") for resource, kind in calls)
    seen_live, since_backfill, interleaved_backfill = 0, 0, 0
    for resource, kind in calls:
        if kind == "upload":
            continue
        if resource.endswith(":live"):
            seen_live += 1
            since_backfill += 1
        elif seen_live < total_live:
            assert 1 <= since_backfill <= 12
            interleaved_backfill += 1
            since_backfill = 0
    assert interleaved_backfill >= 1
