from __future__ import annotations

import hashlib
import os
import threading
import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from fyralis.connectors.erp_synthetic import (
    ErpCloudExecutorV1,
    SyntheticCorpus,
    SyntheticErpService,
)
from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    AcquisitionStateConflict,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    KafkaConfirmedPublisher,
    KafkaRuntimeConfig,
    PostgresAcquisitionState,
    S3RawObjectStore,
    S3RawObjectStoreConfig,
    provision_ingestion_topics_v1,
)
from fyralis.foundation import SourceInstanceId, TenantId

ROOT = Path(__file__).parent / "fixtures/erp_synthetic/v1"
NOW = datetime(2026, 11, 25, 1, tzinfo=UTC)


@pytest.fixture
def setup(connection_factory):
    state = PostgresAcquisitionState(connection_factory)
    current = AcquisitionInstallationV1(
        tenant_id=TenantId("synthetic_company_a"),
        source_instance_id=SourceInstanceId("erp_synthetic:synthetic_company_a"),
        connector_installation_id=f"fabricated-installation-{uuid.uuid4().hex}",
        installation_generation=1,
        source_type="erp_synthetic",
        authority_digest="a" * 64,
        credential_reference="secret://fabricated/company-a",
        enabled=True,
    )
    resource = AcquisitionResourceV1(
        tenant_id=current.tenant_id,
        source_instance_id=current.source_instance_id,
        connector_installation_id=current.connector_installation_id,
        installation_generation=1,
        resource_id="parties",
        lane=AcquisitionLaneV1.LIVE,
    )
    state.register_installation(current, now=NOW)
    state.register_resource(resource, now=NOW)
    corpus = SyntheticCorpus(ROOT / "semantic.manifest.json")
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    calls = []
    with SyntheticErpService(corpus) as service:

        def credential():
            calls.append("credential")
            return "fabricated-synthetic_company_a"

        executor = ErpCloudExecutorV1(
            state,
            current,
            "synthetic_company_a",
            "parties",
            service.endpoint,
            corpus,
            credential,
            objects,
            objects,
            broker,
            lambda: NOW,
        )
        yield executor, resource, service, calls


def test_installation_isolation(setup):
    executor, _resource, service, calls = setup
    foreign = executor.installation.model_copy(
        update={"tenant_id": TenantId("synthetic_company_b")}
    )
    with pytest.raises(AcquisitionStateConflict):
        replace(executor, installation=foreign).process_one()
    with pytest.raises(AcquisitionStateConflict):
        executor.process_one(resource_id="invoices")
    assert calls == [] and service.reads == 0
    assert executor.process_one().cursor.cursor_version == 1
    assert calls == ["credential"]


def test_generation_fence_before_io_and_custody(setup):
    executor, resource, service, calls = setup
    successor = executor.installation.model_copy(update={"installation_generation": 2})
    executor.state.register_installation(successor, now=NOW)
    with pytest.raises(AcquisitionStateConflict, match="generation"):
        executor.process_one()
    assert not calls and service.reads == 0 and executor.objects.write_count == 0
    fresh_resource = resource.model_copy(update={"installation_generation": 2})
    executor.state.register_resource(fresh_resource, now=NOW)
    assert replace(executor, installation=successor).process_one().cursor.cursor_version == 1


@pytest.mark.parametrize("mutation", ["generation", "takeover"])
def test_guard_serializes_generation_and_lease_takeover(setup, mutation):
    executor, _resource, _, _ = setup
    state = executor.state
    current = executor.installation
    lease = state.acquire_next_lease(
        current, owner_id="original", now=NOW, ttl=timedelta(seconds=60)
    )
    entered, finished = threading.Event(), threading.Event()
    errors = []

    def mutate():
        entered.set()
        try:
            if mutation == "generation":
                state.register_installation(
                    current.model_copy(update={"installation_generation": 2}), now=NOW
                )
            else:
                state.acquire_next_lease(
                    current,
                    owner_id="new",
                    now=NOW + timedelta(seconds=61),
                    ttl=timedelta(seconds=60),
                )
        except Exception as error:
            errors.append(error)
        finally:
            finished.set()

    with state.guard_leased_io(current, lease, clock=lambda: NOW):
        thread = threading.Thread(target=mutate)
        thread.start()
        assert entered.wait(1)
        if mutation == "generation":
            assert not finished.wait(0.1)
        else:
            assert finished.wait(1)
            assert errors and str(errors[0]) == "no acquisition resource is currently eligible"
    thread.join(3)
    assert finished.is_set()
    # acquire_next_lease uses SKIP LOCKED, so takeover can safely reject while held.
    if mutation == "generation":
        assert not errors
        with pytest.raises(AcquisitionStateConflict):
            state.assert_lease(current, lease, now=NOW)
    else:
        if errors:
            assert str(errors[0]) == "no acquisition resource is currently eligible"
            state.acquire_next_lease(
                current, owner_id="new", now=NOW + timedelta(seconds=61), ttl=timedelta(seconds=60)
            )
        with pytest.raises(AcquisitionStateConflict):
            state.assert_lease(current, lease, now=NOW)


@pytest.mark.parametrize(
    "stage,expected_reads",
    [
        ("leased", 1),
        ("response", 2),
        ("prepared", 2),
        ("object", 1),
        ("custody_confirmed", 1),
        ("receipt_persisted", 1),
    ],
)
def test_acquisition_crash_recovery(setup, stage, expected_reads):
    executor, resource, service, _ = setup

    def crash(observed):
        if observed == stage:
            raise RuntimeError("injected acquisition stop")

    if stage == "object":
        original = executor.broker.publish_confirmed
        executor.broker.publish_confirmed = lambda **_: (_ for _ in ()).throw(
            RuntimeError("injected acquisition stop")
        )
    else:
        executor.after_stage = crash
    with pytest.raises(RuntimeError, match="injected acquisition stop"):
        executor.process_one()
    assert executor.state.cursor(executor.installation, resource).cursor_version == 0
    executor.after_stage = lambda _: None
    if stage == "object":
        executor.broker.publish_confirmed = original
    result = executor.process_one()
    assert result.cursor.cursor_version == 1
    assert result.cursor.cursor_value.endswith(":001")
    assert (
        result.receipt.object_receipt.content_digest
        == hashlib.sha256(
            (ROOT / "semantic/synthetic_company_a/parties-000.json").read_bytes()
        ).hexdigest()
    )
    assert service.reads == expected_reads
    assert executor.objects.write_count == 1


def test_duplicate_and_conflicting_completion(setup):
    executor, resource, service, _ = setup
    executor.after_stage = lambda stage: (
        (_ for _ in ()).throw(RuntimeError("stop")) if stage == "prepared" else None
    )
    with pytest.raises(RuntimeError):
        executor.process_one()
    raw = (ROOT / "semantic/synthetic_company_a/parties-000.json").read_bytes()
    service.response_override = raw.replace(b"Fabricated Party", b"Fabricated Other")
    executor.after_stage = lambda _: None
    with pytest.raises(AcquisitionStateConflict, match="different content"):
        executor.process_one()
    assert executor.objects.write_count == 0
    assert executor.state.cursor(executor.installation, resource).cursor_version == 0
    service.response_override = None
    result = executor.process_one()
    lease = executor.state.acquire_next_lease(
        executor.installation, owner_id="replay", now=NOW, ttl=timedelta(seconds=60)
    )
    from fyralis.connectors.erp_synthetic import decode_page

    command = executor.state.capture_command(executor.installation, result.attempt.capture_id)
    page = decode_page(
        raw,
        company_id="synthetic_company_a",
        resource_kind="parties",
        cursor_before="opaque:synthetic_company_a:parties:000",
        installation_generation=1,
        bounds=executor.bounds,
    )
    replay = executor.complete(
        lease,
        command,
        page,
        cursor_after=result.attempt.cursor_after,
        cycle_complete=False,
        next_eligible_at=result.attempt.next_eligible_at,
    )
    assert replay.receipt == result.receipt
    assert replay.cursor.cursor_version == 1 and executor.objects.write_count == 1


@pytest.mark.parametrize(
    "crash_stage",
    [None, "leased", "response", "prepared", "object", "custody_confirmed", "receipt_persisted"],
)
def test_real_v3_exact_custody(setup, crash_stage):
    executor, _, service, _ = setup
    required = ["FYRALIS_ERP_KAFKA_BOOTSTRAP_SERVERS", "FYRALIS_ERP_S3_ENDPOINT"]
    if not all(os.environ.get(key) for key in required):
        pytest.skip("dedicated encrypted ERP infrastructure required; not qualification")
    config = KafkaRuntimeConfig(
        bootstrap_servers=os.environ[required[0]],
        client_id="erp-phase1",
        security_protocol="SSL",
        ssl_ca_location=os.environ["FYRALIS_ERP_KAFKA_SSL_CA_LOCATION"],
        ssl_certificate_location=os.environ["FYRALIS_ERP_KAFKA_SSL_CERTIFICATE_LOCATION"],
        ssl_key_location=os.environ["FYRALIS_ERP_KAFKA_SSL_KEY_LOCATION"],
    )
    provision_ingestion_topics_v1(config)
    with S3RawObjectStore(
        S3RawObjectStoreConfig(
            bucket=os.environ["FYRALIS_ERP_RAW_BUCKET"],
            endpoint_url=os.environ[required[1]],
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
            if crash_stage is not None:

                def fail(stage):
                    if stage == crash_stage:
                        raise RuntimeError("injected native acquisition stop")

                executor.after_stage = fail
                publish = broker.publish_confirmed
                if crash_stage == "object":

                    def failed_publish(**kwargs):
                        raise RuntimeError("injected native acquisition stop")

                    broker.publish_confirmed = failed_publish
                with pytest.raises(RuntimeError, match="injected native acquisition stop"):
                    executor.process_one()
                assert (
                    executor.state.cursor(
                        executor.installation,
                        executor.state.registered_resource(
                            executor.installation,
                            resource_id="parties",
                            lane=AcquisitionLaneV1.LIVE,
                        ),
                    ).cursor_version
                    == 0
                )
                executor.after_stage = lambda _: None
                broker.publish_confirmed = publish
            result = executor.process_one()
            assert (
                store.read_verified(
                    result.receipt.object_receipt.object_key,
                    expected_digest=result.receipt.page_digest,
                    expected_length=result.receipt.object_receipt.content_length,
                )
                == (ROOT / "semantic/synthetic_company_a/parties-000.json").read_bytes()
            )
            expected_reads = 2 if crash_stage in {"response", "prepared"} else 1
            assert result.cursor.cursor_version == 1 and service.reads == expected_reads
            from fyralis.connectors.erp_synthetic import decode_page

            command = executor.state.capture_command(
                executor.installation, result.attempt.capture_id
            )
            raw = store.read(result.receipt.object_receipt.object_key)
            page = decode_page(
                raw,
                company_id=executor.company_id,
                resource_kind="parties",
                cursor_before=executor.corpus.initial_cursor(
                    executor.company_id, "parties", "live"
                ),
                installation_generation=1,
                bounds=executor.bounds,
            )
            lease = executor.state.acquire_next_lease(
                executor.installation,
                owner_id="native-replay",
                now=NOW,
                ttl=timedelta(seconds=60),
                resource_id="parties",
            )
            replay = executor.complete(
                lease,
                command,
                page,
                cursor_after=result.attempt.cursor_after,
                cycle_complete=False,
                next_eligible_at=result.attempt.next_eligible_at,
            )
            assert replay.receipt == result.receipt and replay.cursor.cursor_version == 1
            assert service.reads == expected_reads
            assert result.receipt.raw_message_digest == result.receipt.broker_receipt.message_digest
            import json

            import boto3

            head = boto3.client(
                "s3", endpoint_url=os.environ[required[1]], region_name="us-east-1"
            ).head_object(
                Bucket=os.environ["FYRALIS_ERP_RAW_BUCKET"],
                Key=result.receipt.object_receipt.object_key,
            )
            assert head["ServerSideEncryption"] == "aws:kms"
            assert head["SSEKMSKeyId"] == os.environ["FYRALIS_ERP_S3_KMS_KEY_ID"]
            receipt_path = os.environ.get("FYRALIS_ERP_PROOF_RECEIPT")
            if receipt_path:
                case = {
                    "crash_stage": crash_stage,
                    "command": command.model_dump(mode="json"),
                    "receipt": result.receipt.model_dump(mode="json"),
                    "cursor": result.cursor.model_dump(mode="json"),
                    "provider_reads": service.reads,
                    "raw_objects": 1,
                    "capture_receipts": 1,
                    "matching_duplicate_receipt": True,
                    "kafka_transport": "SSL-mutual-certificate",
                    "object_transport": "HTTPS-verified",
                    "object_encryption": head["ServerSideEncryption"],
                    "object_key_id_matches": True,
                }
                path = Path(receipt_path)
                proof = (
                    json.loads(path.read_text())
                    if path.exists()
                    else {"schema_version": "erp-phase1-native-application-v2", "cases": []}
                )
                assert proof["schema_version"] == "erp-phase1-native-application-v2"
                proof["cases"].append(case)
                path.write_text(json.dumps(proof, sort_keys=True, indent=2) + "\n")

        finally:
            broker.close()


@pytest.mark.parametrize(
    "fault",
    ["rate_limit", "credential_expired", "terminal_denial", "outage", "timeout", "malformed"],
)
def test_provider_failure_correction_native_completion(setup, fault):
    executor, resource, service, _ = setup
    from fyralis.connectors.erp_synthetic import ErpBoundsV1
    from fyralis.connectors.erp_synthetic.types import ErpProviderFailure

    executor.bounds = ErpBoundsV1(timeout_seconds=0.03)
    clock = [NOW]
    executor.clock = lambda: clock[0]
    service.fault = fault
    with pytest.raises(ErpProviderFailure):
        executor.process_one()
    assert executor.state.cursor(executor.installation, resource).cursor_version == 0
    assert executor.objects.write_count == 0 and service.reads == 1
    # Explicit correction plus elapsed scheduler deferral; no hidden adapter retry.
    service.fault = None
    clock[0] += timedelta(seconds=1)
    assert executor.process_one().cursor.cursor_version == 1
    assert service.reads == 2


@pytest.mark.parametrize(
    "forgery", ["foreign_company", "envelope", "successor", "generation", "oversize"]
)
def test_completion_revalidates_exact_untrusted_bytes(setup, forgery):
    from fyralis.connectors.erp_synthetic import decode_page

    executor, resource, _, _ = setup
    lease = executor.state.acquire_next_lease(
        executor.installation, owner_id="completion", now=NOW, ttl=timedelta(seconds=60)
    )
    entry = executor.corpus.entry(
        "synthetic_company_a", "parties", "live", "opaque:synthetic_company_a:parties:000"
    )
    from fyralis.connectors.runtime import RawCaptureCommandV3

    command = RawCaptureCommandV3(
        tenant_id=executor.installation.tenant_id,
        source_instance_id=executor.installation.source_instance_id,
        connector_installation_id=executor.installation.connector_installation_id,
        installation_generation=1,
        capture_id=entry["capture_id"],
        captured_at=NOW,
        ingress_kind="erp_synthetic_poll",
        resource_kind="parties",
        resource_id="parties",
        stream_name="fyralis.v1.raw.erp_synthetic",
    )
    raw = (ROOT / entry["path"]).read_bytes()
    page = decode_page(
        raw,
        company_id="synthetic_company_a",
        resource_kind="parties",
        cursor_before=entry["cursor_before"],
        installation_generation=1,
        bounds=executor.bounds,
    )
    after = entry["cursor_after"]
    if forgery == "foreign_company":
        page = replace(
            page, raw_response=raw.replace(b"synthetic_company_a", b"synthetic_company_b")
        )
    elif forgery == "envelope":
        page = replace(page, envelope=page.envelope.model_copy(update={"cursor_after": "forged"}))
    elif forgery == "successor":
        after = "forged"
    elif forgery == "generation":
        page = replace(page, installation_generation=2)
    elif forgery == "oversize":
        page = replace(page, raw_response=b"x" * 65537)
    from fyralis.connectors.erp_synthetic import ErpProviderFailure

    with pytest.raises((AcquisitionStateConflict, ErpProviderFailure)):
        executor.complete(
            lease, command, page, cursor_after=after, cycle_complete=False, next_eligible_at=NOW
        )
    assert executor.objects.write_count == 0
    assert executor.state.cursor(executor.installation, resource).cursor_version == 0


def test_generation_replaced_after_prepare_cannot_custody(setup):
    executor, _, _, _ = setup

    def rotate(stage):
        if stage == "prepared":
            executor.state.register_installation(
                executor.installation.model_copy(update={"installation_generation": 2}), now=NOW
            )

    executor.after_stage = rotate
    with pytest.raises(AcquisitionStateConflict, match="generation"):
        executor.process_one()
    assert executor.objects.write_count == 0


def test_expiry_is_checked_with_fresh_clock_before_custody(setup):
    executor, resource, _, _ = setup
    clock = [NOW]
    executor.clock = lambda: clock[0]

    def expire(stage):
        if stage == "prepared":
            clock[0] += timedelta(seconds=61)

    executor.after_stage = expire
    with pytest.raises(AcquisitionStateConflict, match="expired"):
        executor.process_one()
    assert executor.objects.write_count == 0
    assert executor.state.cursor(executor.installation, resource).cursor_version == 0


def test_expiry_between_object_and_broker_prevents_publication(setup):
    executor, resource, _, _ = setup
    clock = [NOW]
    executor.clock = lambda: clock[0]
    put = executor.objects.put_if_absent

    def expiring_put(*args):
        receipt = put(*args)
        clock[0] += timedelta(seconds=61)
        return receipt

    executor.objects.put_if_absent = expiring_put
    with pytest.raises(AcquisitionStateConflict, match="expired"):
        executor.process_one()
    assert executor.objects.write_count == 1 and executor.broker.publish_count == 0
    assert executor.state.cursor(executor.installation, resource).cursor_version == 0
    executor.objects.put_if_absent = put
    assert executor.process_one().cursor.cursor_version == 1


def test_expired_during_credential_resolution_cannot_read_provider(setup):
    executor, _, service, _ = setup
    clock = [NOW]
    executor.clock = lambda: clock[0]

    def credential():
        clock[0] += timedelta(seconds=61)
        return "fabricated-synthetic_company_a"

    executor.resolve_credential = credential
    with pytest.raises(AcquisitionStateConflict, match="expired"):
        executor.process_one()
    assert service.reads == 0 and executor.objects.write_count == 0


def test_process_one_reuses_bound_page_without_duplicate_native_reconstruction(setup, monkeypatch):
    executor, _resource, service, _calls = setup
    counts = {name: 0 for name in ("resource_for_lease", "cursor", "capture_attempt")}
    for name in counts:
        original = getattr(executor.state, name)

        def counted(*args, _name=name, _original=original, **kwargs):
            counts[_name] += 1
            return _original(*args, **kwargs)

        monkeypatch.setattr(executor.state, name, counted)
    stages = []
    positions = []
    executor.after_stage = stages.append
    executor.on_position = lambda lease, cursor: positions.append((lease, cursor))
    result = executor.process_one()
    assert len(positions) == 1 and positions[0][1].cursor_version == 0
    assert result.cursor.cursor_version == 1 and service.reads == 1
    assert counts == {"resource_for_lease": 1, "cursor": 1, "capture_attempt": 1}
    assert stages == ["leased", "response", "prepared", "custody_confirmed", "receipt_persisted"]


class CountingAcquisitionConnect:
    """Observe actual native connections and SELECT work without recording SQL/parameters."""

    def __init__(self, connect):
        self.connect = connect
        self.connections = 0
        self.selects = 0

    def reset(self):
        self.connections = self.selects = 0

    def counts(self):
        return {"connections": self.connections, "selects": self.selects}

    def __call__(self):
        owner = self
        native = self.connect()
        self.connections += 1

        class Connection:
            def __enter__(self):
                native.__enter__()
                return self

            def __exit__(self, *args):
                return native.__exit__(*args)

            def __getattr__(self, name):
                return getattr(native, name)

            def cursor(self, *args, **kwargs):
                cursor = native.cursor(*args, **kwargs)

                class Cursor:
                    def __enter__(self):
                        cursor.__enter__()
                        return self

                    def __exit__(self, *args):
                        return cursor.__exit__(*args)

                    def __getattr__(self, name):
                        return getattr(cursor, name)

                    def execute(self, query, *args, **kwargs):
                        if isinstance(query, str) and query.lstrip().upper().startswith("SELECT"):
                            owner.selects += 1
                        return cursor.execute(query, *args, **kwargs)

                return Cursor()

        return Connection()


def test_native_lease_position_old_api_work_baseline(setup, connection_factory, tmp_path):
    import json

    executor, _resource, service, calls = setup
    lease = executor.state.acquire_next_lease(
        executor.installation,
        owner_id="position-baseline",
        now=NOW,
        ttl=timedelta(seconds=60),
        resource_id="parties",
    )
    counted = CountingAcquisitionConnect(connection_factory)
    state = PostgresAcquisitionState(counted)
    proof = {
        "schema_version": "erp-native-leased-position-old-api-baseline-v1",
        "status": "open",
        "source_pins": {
            path: hashlib.sha256(Path(path).read_bytes()).hexdigest()
            for path in (
                "src/fyralis/connectors/runtime/acquisition.py",
                "src/fyralis/connectors/erp_synthetic/acquisition.py",
                "src/fyralis/connectors/erp_synthetic/gateway.py",
                "tests/connectors/test_erp_acquisition_postgres.py",
            )
        },
    }
    try:
        resource = state.resource_for_lease(executor.installation, lease, now=NOW)
        position = state.cursor(executor.installation, resource)
        proof["old_pair"] = counted.counts()
        assert counted.counts() == {"connections": 2, "selects": 4}
        counted.reset()
        existing = state.assert_lease(executor.installation, lease, now=NOW)
        proof["existing_assert_lease"] = counted.counts()
        assert counted.counts() == {"connections": 1, "selects": 2}
        assert existing == position
        proof["resource_position_digest"] = hashlib.sha256(
            json.dumps(
                [resource.model_dump(mode="json"), position.model_dump(mode="json")],
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        ).hexdigest()
        assert service.reads == 0 and calls == [] and executor.objects.write_count == 0
        proof.update(status="passed", same_cursor=True, provider_reads=0)
    finally:
        path = Path(
            os.environ.get(
                "FYRALIS_ERP_POSITION_BASELINE_RECEIPT", str(tmp_path / "position-baseline.json")
            )
        )
        path.write_text(json.dumps(proof, sort_keys=True, indent=2) + "\n")


def test_native_combined_lease_position_exact_results_and_select_bound(
    setup, connection_factory, tmp_path
):
    import json

    executor, live, _, _ = setup
    backfill = live.model_copy(
        update={
            "resource_id": "parties:backfill",
            "lane": AcquisitionLaneV1.BACKFILL,
            "range_start": NOW - timedelta(days=30),
            "range_end": NOW,
        }
    )
    executor.state.register_resource(backfill, now=NOW)
    counted = CountingAcquisitionConnect(connection_factory)
    state = PostgresAcquisitionState(counted)
    proof = {
        "schema_version": "erp-native-leased-position-combined-v1",
        "status": "open",
        "positions": [],
    }
    try:
        for resource in (live, backfill):
            lease = executor.state.acquire_next_lease(
                executor.installation,
                owner_id="combined-position",
                now=NOW,
                ttl=timedelta(seconds=60),
                resource_id=resource.resource_id,
            )
            counted.reset()
            expected_resource = state.resource_for_lease(executor.installation, lease, now=NOW)
            expected_cursor = state.cursor(executor.installation, expected_resource)
            old = counted.counts()
            counted.reset()
            actual = state.leased_resource_position(executor.installation, lease, now=NOW)
            proof["positions"].append(
                {"lane": resource.lane.value, "old_pair": old, "combined": counted.counts()}
            )
            assert old == {"connections": 2, "selects": 4}
            assert counted.counts() == {"connections": 1, "selects": 2}
            assert actual == (expected_resource, expected_cursor)
            assert actual[0] == resource
        proof["status"] = "passed"
    finally:
        path = Path(
            os.environ.get(
                "FYRALIS_ERP_POSITION_COMBINED_RECEIPT", str(tmp_path / "combined-position.json")
            )
        )
        path.write_text(json.dumps(proof, sort_keys=True, indent=2) + "\n")


@pytest.mark.parametrize("fault", ["foreign", "expiry", "generation", "pause", "fence"])
def test_combined_position_rejects_fresh_authority_change_and_explicit_correction(setup, fault):
    executor, resource, service, calls = setup
    state, installation = executor.state, executor.installation
    lease = state.acquire_next_lease(
        installation,
        owner_id="fresh-position",
        now=NOW,
        ttl=timedelta(seconds=60),
        resource_id=resource.resource_id,
    )
    rejected_installation = installation
    now = NOW
    corrected_installation = installation
    corrected_lease = None
    if fault == "foreign":
        rejected_installation = installation.model_copy(
            update={"tenant_id": TenantId("synthetic_company_b")}
        )
    elif fault == "expiry":
        now += timedelta(seconds=61)
    elif fault == "generation":
        corrected_installation = installation.model_copy(update={"installation_generation": 2})
        state.register_installation(corrected_installation, now=NOW)
        resource = resource.model_copy(update={"installation_generation": 2})
        state.register_resource(resource, now=NOW)
    elif fault == "pause":
        state.set_paused(
            installation,
            paused=True,
            operator_id="fabricated-operator",
            reason="pause before fresh metadata read",
            now=NOW,
        )
    else:
        state.release_lease(installation, lease, now=NOW)
        corrected_lease = state.acquire_next_lease(
            installation,
            owner_id="replacement-position",
            now=NOW,
            ttl=timedelta(seconds=60),
            resource_id=resource.resource_id,
        )
    with pytest.raises(AcquisitionStateConflict):
        state.leased_resource_position(rejected_installation, lease, now=now)
    assert service.reads == 0 and calls == [] and executor.objects.write_count == 0
    if fault == "pause":
        state.set_paused(
            installation,
            paused=False,
            operator_id="fabricated-operator",
            reason="explicit metadata-read correction",
            now=now,
        )
    if corrected_lease is None:
        corrected_lease = (
            lease
            if fault == "foreign"
            else state.acquire_next_lease(
                corrected_installation,
                owner_id="corrected-position",
                now=now,
                ttl=timedelta(seconds=60),
                resource_id=resource.resource_id,
            )
        )
    corrected_resource, corrected_cursor = state.leased_resource_position(
        corrected_installation, corrected_lease, now=now
    )
    assert corrected_resource == resource and corrected_cursor.cursor_version == 0
    assert service.reads == 0 and calls == []


def test_gateway_issue_and_public_complete_use_single_position_owner(setup, monkeypatch):
    import base64

    from fyralis.connectors.erp_synthetic.assignment import ErpCompletionV1
    from fyralis.connectors.erp_synthetic.gateway import ErpGatewayMount

    executor, resource, service, calls = setup
    counts = {
        name: 0
        for name in ("assert_lease", "leased_resource_position", "resource_for_lease", "cursor")
    }
    for name in counts:
        original = getattr(executor.state, name)

        def count(*args, _name=name, _original=original, **kwargs):
            counts[_name] += 1
            return _original(*args, **kwargs)

        monkeypatch.setattr(executor.state, name, count)
    mount = ErpGatewayMount([executor], peer_companies={"fabricated-peer": executor.company_id})
    try:
        assignment = mount.issue(company=executor.company_id, resource_id=resource.resource_id)
        assert counts == {
            "assert_lease": 1,
            "leased_resource_position": 0,
            "resource_for_lease": 0,
            "cursor": 0,
        }
        entry = executor.corpus.entry(
            executor.company_id, "parties", "live", assignment.cursor_before
        )
        raw = (ROOT / entry["path"]).read_bytes()
        completion = ErpCompletionV1(
            assignment=assignment,
            raw_base64=base64.b64encode(raw).decode("ascii"),
            raw_digest=entry["raw_sha256"],
            raw_length=len(raw),
            cursor_after=entry["cursor_after"],
            cycle_complete=entry["cycle_complete"],
        )
        acknowledgement = mount.complete(completion, company=executor.company_id)
        assert counts == {
            "assert_lease": 1,
            "leased_resource_position": 1,
            "resource_for_lease": 0,
            "cursor": 0,
        }
        assert acknowledgement.matches(completion)
        assert executor.objects.write_count == 1 and len(executor.broker.messages) == 1
        assert (
            executor.state.capture_attempt(executor.installation, assignment.capture_id).status
            == "complete"
        )
        assert service.reads == 0 and calls == []
    finally:
        mount.close()
