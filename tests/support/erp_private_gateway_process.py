"""Current native cloud/gateway owner process for the isolated network proof."""

from __future__ import annotations

import hashlib
import json
import os
import socket
import ssl
import sys
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

import psycopg

from fyralis.connectors.erp_synthetic import ErpCloudExecutorV1, ErpProviderFailure, SyntheticCorpus
from fyralis.connectors.erp_synthetic.gateway import ErpGatewayMount, ErpGatewayServer
from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
    AcquisitionLaneV1,
    KafkaConfirmedPublisher,
    KafkaRuntimeConfig,
    PostgresAcquisitionState,
    S3RawObjectStore,
    S3RawObjectStoreConfig,
    provision_ingestion_topics_v1,
)


def main():
    config = json.loads(Path(sys.argv[1]).read_text())

    def connect():
        return psycopg.connect(os.environ["FYRALIS_TEST_ADMIN_DSN"])

    state = PostgresAcquisitionState(connect)
    kafka = KafkaRuntimeConfig(
        bootstrap_servers=os.environ["FYRALIS_ERP_KAFKA_BOOTSTRAP_SERVERS"],
        client_id="erp-private-central",
        security_protocol="SSL",
        ssl_ca_location="/tls/ca.pem",
        ssl_certificate_location="/tls/client.pem",
        ssl_key_location="/tls/client.key",
    )
    provision_ingestion_topics_v1(kafka)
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
        broker = KafkaConfirmedPublisher(kafka)
        try:
            provider_context = ssl.create_default_context(cafile="/tls/ca.pem")
            corpus = SyntheticCorpus(
                Path(
                    f"/candidate/tests/connectors/fixtures/erp_synthetic/v1/{config['profile']}.manifest.json"
                )
            )
            executors = []
            for spec in config["executors"]:
                installation = AcquisitionInstallationV1.model_validate_json(
                    json.dumps(spec["installation"])
                )
                executors.append(
                    ErpCloudExecutorV1(
                        state,
                        installation,
                        spec["company_id"],
                        spec["resource_kind"],
                        "https://erp-provider.test:8080/page",
                        corpus,
                        lambda company=spec["company_id"]: f"fabricated-{company}",
                        store,
                        store,
                        broker,
                        lambda: datetime.now(UTC),
                        resource_id=spec["resource_id"],
                        provider_ssl_context=provider_context,
                    )
                )
            executor = executors[0]
            blocked = False
            try:
                socket.create_connection((config["private_provider_ip"], 8080), timeout=1).close()
            except OSError:
                blocked = True
            assert blocked, "central container unexpectedly reached private provider IP"
            try:
                executor.process_one()
            except ErpProviderFailure as failure:
                assert failure.kind == "timeout"
            else:
                raise AssertionError("actual cloud executor reached private provider")
            selected = state.registered_resource(
                executor.installation,
                resource_id=executor.resource_id or executor.resource_kind,
                lane=AcquisitionLaneV1.BACKFILL
                if (executor.resource_id or "").endswith(":backfill")
                else AcquisitionLaneV1.LIVE,
            )
            assert selected is not None
            eligible = state.cursor(executor.installation, selected).next_eligible_at
            while datetime.now(UTC) < eligible:
                time.sleep(max(0, min(0.05, (eligible - datetime.now(UTC)).total_seconds())))
            mount = ErpGatewayMount(
                executors,
                peer_companies={
                    "erp-synthetic-client-company-a": "synthetic_company_a",
                    "erp-synthetic-client-company-b": "synthetic_company_b",
                },
            )
            if config.get("sql_work_observation_path"):
                from tests.support.erp_gateway_sql_work import GatewaySqlWorkObserver

                sql_work = GatewaySqlWorkObserver(
                    connect, Path(config["sql_work_observation_path"])
                )
                state._connect = sql_work.connect
                for route in ("issue", "authorize", "complete", "failure", "abandon"):
                    setattr(mount, route, sql_work.route(route, getattr(mount, route)))
            from fyralis.connectors.erp_synthetic.scheduling import ErpSchedulingPolicyV1

            mount.failure_handler = ErpSchedulingPolicyV1().failure_handler
            if config.get("completion_observation_path"):
                observation_path = Path(config["completion_observation_path"])
                observation_lock = threading.Lock()
                observation_context = threading.local()
                observations = 0

                def observe(event):
                    nonlocal observations
                    with observation_lock:
                        if observations >= 2048:
                            return
                        observations += 1
                        record = {
                            "event": event,
                            "monotonic": time.monotonic(),
                            "thread_id": threading.get_ident(),
                            **getattr(observation_context, "scope", {}),
                        }
                        try:
                            with observation_path.open("a") as stream:
                                stream.write(json.dumps(record, sort_keys=True) + "\n")
                        except OSError:
                            # Attribution must never replace native results or exceptions.
                            pass

                complete = mount.complete

                def observed_complete(completion, *, company):
                    assignment = completion.assignment
                    observation_context.scope = {
                        "capture_id": assignment.capture_id,
                        "resource_id": assignment.resource_id,
                        "installation_scope_digest": hashlib.sha256(
                            json.dumps(
                                [
                                    assignment.tenant_id,
                                    assignment.source_instance_id,
                                    assignment.connector_installation_id,
                                    assignment.installation_generation,
                                ],
                                separators=(",", ":"),
                            ).encode()
                        ).hexdigest(),
                    }
                    observe("completion_entry")
                    try:
                        result = complete(completion, company=company)
                    except BaseException:
                        observe("completion_raised")
                        raise
                    else:
                        observe("completion_return")
                        return result
                    finally:
                        observation_context.scope = {}

                mount.complete = observed_complete
                advance_cursor = state.advance_cursor

                def observed_advance_cursor(*args, **kwargs):
                    result = advance_cursor(*args, **kwargs)
                    observe("advance_cursor_return_after_commit")
                    return result

                state.advance_cursor = observed_advance_cursor
                release_lease = state.release_lease

                def observed_release_lease(*args, **kwargs):
                    result = release_lease(*args, **kwargs)
                    observe("release_lease_return")
                    return result

                state.release_lease = observed_release_lease
                for current in executors:
                    previous_stage = current.after_stage

                    def stage(name, previous=previous_stage):
                        previous(name)
                        if name in {"prepared", "custody_confirmed", "receipt_persisted"}:
                            observe(name)

                    current.after_stage = stage
            if config["completion_hold_path"] is not None:

                def hold():
                    deadline = time.monotonic() + 45
                    while Path(config["completion_hold_path"]).exists():
                        if time.monotonic() >= deadline:
                            raise ValueError("bounded proof completion hold expired")
                        time.sleep(0.05)

                mount.before_complete = hold
            with ErpGatewayServer(
                mount,
                certificate="/tls/server.pem",
                private_key="/tls/server.key",
                ca="/tls/edge-ca.pem",
                bind_host="0.0.0.0",
                port=8081,
            ):
                Path(config["ready_receipt"]).write_text(
                    json.dumps(
                        {
                            "central_private_ip_denied": True,
                            "actual_cloud_executor_denied": True,
                            "central_runtime": sys.version.split()[0],
                        }
                    )
                )
                while True:
                    time.sleep(0.1)
        finally:
            broker.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        import traceback

        print(
            json.dumps(
                {
                    "condition": "private_gateway_proof_failed",
                    "error_type": type(error).__name__,
                    "frames": [
                        {"file": Path(f.filename).name, "line": f.lineno}
                        for f in traceback.extract_tb(error.__traceback__)
                    ],
                }
            ),
            flush=True,
        )
        raise SystemExit(1) from None
