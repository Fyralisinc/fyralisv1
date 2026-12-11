"""Opt-in managed manifest transports and owned shared-service restart proof."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import time
from contextlib import ExitStack
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import pytest
from confluent_kafka import Consumer, TopicPartition
from confluent_kafka.admin import AdminClient, NewTopic
from psycopg.conninfo import make_conninfo
from pydantic import SecretStr

from fyralis.app import source_poll_runtime_environment as poll
from fyralis.app.commands import ROLE_SPECS, RuntimeRole
from fyralis.app.database_access import apply_database_access_policy, bind_tenant_session
from fyralis.app.migrations import apply_migrations
from fyralis.app.source_connection_lifecycle import SourceSecretReferenceV1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_evidence_runtime_environment import (
    compose_environment_native_evidence_role_process,
)
from fyralis.app.source_onboarding import write_private_contract
from fyralis.app.source_prethink import ManagedSourcePreThinkWorker
from fyralis.app.source_raw_normalizer_runtime_environment import (
    compose_environment_source_raw_normalizer_role_process,
)
from fyralis.app.worker import ProbeKind
from fyralis.connectors.runtime import (
    RawDeliveryV1,
    deserialize_normalization_dlq_v1,
    ingestion_topic_v1,
    redrive_raw_message_v1,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import (
    FrozenClock,
    PrincipalContext,
    PrincipalId,
    SourceInstanceId,
    TenantId,
)
from scripts.local_kafka_restore_state import capture_state, committed
from scripts.rehearse_deployment_recovery import (
    PostgresConnectionSettings,
    capture_database_snapshot,
    run_snapshot_backup,
    verified_tool,
)
from tests.app.test_source_activation_jira import _artifact
from tests.app.test_source_onboarding_runtime import _config, _parse
from tests.connectors.test_source_http import mock_source
from tests.deployment.managed_transport_services import ManagedTransportServices
from tests.deployment.test_upgrade_recovery_postgres import _recovery_databases


@pytest.mark.postgres
def test_managed_real_transports_survive_shared_service_restart(tmp_path, monkeypatch):
    if os.environ.get("FYRALIS_MANAGED_TRANSPORT_RESTART") != "1":
        pytest.skip("explicitly authorize owned isolated service fixtures and fictional Jira")
    import boto3

    services = ManagedTransportServices(tmp_path / "services")
    processes = []
    success = False
    root = tmp_path / "private"
    root.mkdir(mode=0o700)

    def close_roles():
        for process in processes:
            process.close()
        processes.clear()

    sdk = None
    try:
        services.start()
        monkeypatch.setenv("FYRALIS_PR1C_ADMIN_URL", services.admin_url)
        monkeypatch.setenv("AWS_ACCESS_KEY_ID", services.access)
        monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", services.secret)
        monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")
        topics = [
            ingestion_topic_v1(stage, "jira") for stage in ("raw", "normalized", "control", "dlq")
        ]
        admin = AdminClient({"bootstrap.servers": services.broker})
        assert not set(topics).intersection(admin.list_topics(timeout=10).topics)
        for future in admin.create_topics([NewTopic(t, 3, 1) for t in topics]).values():
            future.result(15)
        sdk = boto3.client("s3", endpoint_url=services.endpoint, region_name="us-east-1")
        bucket = "fyralis-managed-proof-" + services.nonce
        sdk.create_bucket(Bucket=bucket)
        sdk.put_bucket_versioning(Bucket=bucket, VersioningConfiguration={"Status": "Enabled"})
        now = datetime.now(UTC).replace(microsecond=0)
        clock = FrozenClock(now)

        def no_exchange(*args, **kwargs):
            pytest.fail("unexpired native credential must not exchange or refresh")

        monkeypatch.setattr(poll.JiraOAuthCoordinatorV1, "refresh", no_exchange)

        page = json.loads(
            Path("tests/connectors/fixtures/jira/trial_v2/issues_page_1.json").read_bytes()
        )
        page["issues"][0]["fields"]["updated"] = now.strftime("%Y-%m-%dT%H:%M:%S.000+0000")
        issue_id = page["issues"][0]["id"]
        page["issues"][0]["fields"]["comment"]["total"] = 0
        responses = [
            (200, {}, json.dumps(page).encode()),
            (
                200,
                {},
                json.dumps({"id": issue_id, "fields": {"project": {"id": "10001"}}}).encode(),
            ),
            (200, {}, b'{"startAt":0,"maxResults":50,"total":0,"comments":[]}'),
        ]
        with (
            _recovery_databases() as (source_url, _target_url, roles, passwords, host, port),
            ExitStack() as role_cleanup,
        ):
            role_cleanup.callback(close_roles)

            def settings(url, role):
                return PostgresConnectionSettings(
                    host=host,
                    port=port,
                    database=url.rsplit("/", 1)[1],
                    user=roles[role],
                    password=passwords[role],
                )

            def factory(url, role):
                def connect():
                    c = psycopg.connect(**settings(url, role).connect_keywords())
                    bind_tenant_session(c, "tenant-a")
                    return c

                with connect() as c:
                    assert c.execute(
                        "SELECT rolsuper,rolbypassrls,rolinherit FROM pg_roles WHERE rolname=current_user"
                    ).fetchone() == (False, False, False)
                return connect

            with psycopg.connect(
                **settings(source_url, "migrator").connect_keywords(), autocommit=True
            ) as c:
                apply_migrations(c)
            with psycopg.connect(source_url, autocommit=True) as c:
                apply_database_access_policy(c, roles)
            values = _config(root)
            values["tenant_id"] = "tenant-a"
            values["jira"].update(
                connector_installation_id="jira-installation-a", source_instance_id="jira:a"
            )
            cfg = _parse(values)
            cfg_path = root / "config.json"
            cfg_path.write_text(json.dumps(values))
            cfg_path.chmod(0o600)
            artifact = _artifact().model_copy(update={"allowed_project_ids": frozenset({"10001"})})
            write_private_contract(
                cfg.jira.disabled_configuration_path, artifact.model_copy(update={"enabled": False})
            )
            write_private_contract(
                cfg.jira.activation_directory / "jira-installation.json", artifact
            )
            source_connect = factory(source_url, "source-runtime")
            source_store = PostgresSourceConnectionStoreV1(source_connect, tenant_id="tenant-a")
            # Commit the native lifecycle using its original transition sequence and exact scope.
            from fyralis.app.source_connection_lifecycle import SourceConnectionLifecycleV1

            lifecycle = SourceConnectionLifecycleV1(
                connector_installation_id=artifact.connector_installation_id,
                installation_generation=3,
                canary_item_limit=2,
                commit_transition=source_store.commit_transition,
            )
            reference = SourceSecretReferenceV1(
                secret_id=f"secret://kubernetes/{cfg.jira.secret_namespace}/{cfg.jira.secret_name}/{cfg.jira.secret_key}"
            )
            lifecycle.record_authorization_ready(
                installation_generation=3, secret_reference=reference
            )
            lifecycle.record_authority_verified(
                installation_generation=3, authority_reference=artifact.expected_account_id
            )
            lifecycle.record_scope_selected(installation_generation=3, scope_ids=("10001",))
            lifecycle.record_bounded_canary_passed(installation_generation=3, item_count=1)
            lifecycle.record_ready(installation_generation=3)
            lifecycle.activate(installation_generation=3)
            bundle = SecretStr(
                json.dumps(
                    {
                        "schema_version": "jira-oauth-token-pair-v1",
                        "access_token": "synthetic-managed-poll",
                        "refresh_token": "synthetic-not-used",
                        "issued_at": now.isoformat(),
                        "expires_at": (now + timedelta(hours=2)).isoformat(),
                        "expires_in": 7200,
                        "token_type": "Bearer",
                    }
                )
            )
            cfg.jira.secret_mount_root.mkdir(mode=0o700)
            mount = cfg.jira.secret_mount_root / cfg.jira.secret_key
            mount.write_text(bundle.get_secret_value())
            mount.chmod(0o600)
            versions = source_store.credential_version_store(
                source_key="jira",
                connector_installation_id=artifact.connector_installation_id,
                installation_generation=3,
            )
            versions.stage_projection(bundle, now=now, provider_expires_at=now + timedelta(hours=2))
            versions.confirm_projection(1, bundle, now=now)

            def environment(role, database_role):
                return {
                    "FYRALIS_ROLE": role.value,
                    "FYRALIS_RELEASE_VERSION": "0.1.0",
                    "FYRALIS_ROLE_ENABLED": "true",
                    "FYRALIS_SOURCE_INTAKE_ENABLED": "true",
                    "FYRALIS_THINK_ENABLED": "false",
                    "FYRALIS_ROUTE_RELEASE_ENABLED": "false",
                    "FYRALIS_DATABASE_CONNECTIONS_PER_POD": str(
                        ROLE_SPECS[role].database_connections_per_pod
                    ),
                    "FYRALIS_SOURCE_ONBOARDING_CONFIG": str(cfg_path),
                    "FYRALIS_DATABASE_URL": make_conninfo(
                        "", **settings(source_url, database_role).connect_keywords()
                    ),
                    "FYRALIS_AUTHORITY_DATABASE_URL": make_conninfo(
                        "", **settings(source_url, "identity-repair-redrive").connect_keywords()
                    ),
                    "FYRALIS_ACQUISITION_OWNER_ID": "isolated-transport-recovery",
                    "JIRA_OAUTH_CLIENT_SECRET": "synthetic-unused-client",
                    "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS": services.broker,
                    "FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL": "PLAINTEXT",
                    "FYRALIS_RAW_KAFKA_ALLOW_INSECURE_PLAINTEXT": "true",
                    "FYRALIS_RAW_S3_BUCKET": bucket,
                    "FYRALIS_RAW_S3_REGION": "us-east-1",
                    "FYRALIS_RAW_S3_RETENTION_CLASS": "raw-30d",
                    "FYRALIS_RAW_S3_ENDPOINT_URL": services.endpoint,
                    "FYRALIS_RAW_S3_ALLOW_INSECURE_HTTP": "true",
                    "FYRALIS_KAFKA_CLUSTER_ID": admin.list_topics(timeout=10).cluster_id,
                }

            options = dict(
                clock=clock,
                shutdown_requested=lambda: True,
                idle_wait=lambda: None,
                readiness=lambda: True,
            )

            def compose():
                running = poll.compose_environment_source_poll_role_process(
                    environment(RuntimeRole.POLL_BACKFILL, "source-runtime"), **options
                )
                processes.append(running)
                normalizer = compose_environment_source_raw_normalizer_role_process(
                    environment(RuntimeRole.RAW_NORMALIZER, "source-runtime"),
                    now=clock.now,
                    shutdown_requested=lambda: True,
                    idle_wait=lambda: None,
                    readiness=lambda: True,
                )
                processes.append(normalizer)
                canonical = compose_environment_native_evidence_role_process(
                    environment(RuntimeRole.EVIDENCE_COORDINATOR, "evidence-coordinator"), **options
                )
                processes.append(canonical)
                assert all(p.probe(ProbeKind.READY).status == "ready" for p in processes)
                return running, normalizer, canonical

            def eventually(operation):
                deadline = time.monotonic() + 40
                while time.monotonic() < deadline:
                    result = operation()
                    if result is not None:
                        return result
                pytest.fail("native managed role did not complete within the bounded fixture wait")

            def snapshot():
                with psycopg.connect(**settings(source_url, "backup").connect_keywords()) as c:
                    return capture_database_snapshot(c)

            def objects():
                versions = sdk.list_object_versions(Bucket=bucket)
                assert not versions.get("DeleteMarkers")
                result = []
                for v in versions.get("Versions", []):
                    r = sdk.get_object(Bucket=bucket, Key=v["Key"], VersionId=v["VersionId"])
                    try:
                        data = r["Body"].read()
                    finally:
                        r["Body"].close()
                    result.append(
                        {
                            "key": v["Key"],
                            "version": v["VersionId"],
                            "digest": hashlib.sha256(data).hexdigest(),
                            "metadata": r["Metadata"],
                        }
                    )
                return sorted(result, key=lambda r: (r["key"], r["version"]))

            def read_record(topic, partition, offset):
                audit = Consumer(
                    {
                        "bootstrap.servers": services.broker,
                        "group.id": "owned-record-audit",
                        "enable.auto.commit": False,
                        "enable.auto.offset.store": False,
                    }
                )
                try:
                    audit.assign([TopicPartition(topic, partition, offset)])
                    deadline = time.monotonic() + 15
                    while time.monotonic() < deadline:
                        message = audit.poll(0.2)
                        if message is not None:
                            assert message.error() is None and message.offset() == offset
                            return message.value()
                    pytest.fail("native record not readable within fixture bound")
                finally:
                    audit.close()

            def log_state():
                audit = Consumer(
                    {
                        "bootstrap.servers": services.broker,
                        "group.id": "owned-audit",
                        "enable.auto.commit": False,
                        "enable.auto.offset.store": False,
                    }
                )
                try:
                    state = capture_state(
                        admin,
                        audit,
                        topics,
                        {
                            "fyralis-source-normalizer-v1": [topics[0]],
                            "fyralis-native-evidence-v1": [topics[1], topics[2]],
                        },
                    )
                    records = []
                    for topic, spec in state["topics"].items():
                        for part in spec["ranges"]:
                            if part["high"] == 0:
                                continue
                            audit.assign([TopicPartition(topic, part["partition"], 0)])
                            for offset in range(part["high"]):
                                deadline = time.monotonic() + 15
                                message = None
                                while message is None and time.monotonic() < deadline:
                                    message = audit.poll(0.2)
                                assert message is not None and message.error() is None
                                assert message.offset() == offset

                                def encode(v):
                                    return None if v is None else base64.b64encode(v).decode()

                                records.append(
                                    {
                                        "topic": topic,
                                        "partition": part["partition"],
                                        "offset": offset,
                                        "value": encode(message.value()),
                                        "key": encode(message.key()),
                                        "headers": [
                                            (k, encode(v)) for k, v in message.headers() or []
                                        ],
                                        "timestamp": message.timestamp(),
                                    }
                                )
                    return state, records
                finally:
                    audit.close()

            def prepare():
                return ManagedSourcePreThinkWorker(
                    factory(source_url, "identity-repair-redrive"),
                    tenant_id=TenantId("tenant-a"),
                    source_instance_id=SourceInstanceId("jira:a"),
                    connector_installation_id="jira-installation-a",
                    source_type="jira",
                    clock=clock,
                ).process_one()

            principal = PrincipalContext(
                tenant_id=TenantId("tenant-a"),
                principal_id=PrincipalId("synthetic-reader"),
                policy_version=1,
                compartments=frozenset({"jira.project:10001"}),
            )
            reader = EvidenceLedger(factory(source_url, "assimilation"), clock=clock)
            with mock_source(responses) as (origin, requests):
                original_provider = poll.JiraActivationBindingProviderV1
                monkeypatch.setattr(
                    poll,
                    "JiraActivationBindingProviderV1",
                    lambda **kwargs: original_provider(**kwargs, provider_free_base_url=origin),
                )
                # No S3, Kafka, delivery, publication or SQL adapter is patched.
                running, normalizer, canonical = compose()
                assert running.runtime.process_one() == 1 and len(requests) == 1
                retained_objects = objects()
                assert len(retained_objects) == 1
                key = retained_objects[0]["key"]
                marker = sdk.delete_object(Bucket=bucket, Key=key)
                assert marker["DeleteMarker"]
                parked = eventually(normalizer.runtime.process_one)
                assert parked.outcome == "dlq" and len(parked.publish_receipts) == 1
                dlq_receipt = parked.publish_receipts[0]
                prior = deserialize_normalization_dlq_v1(
                    read_record(dlq_receipt.stream_name, dlq_receipt.partition, dlq_receipt.offset)
                )
                assert prior.reason.value == "raw_object_missing" and prior.attempt_generation == 1
                raw_commits = committed(
                    admin,
                    "fyralis-source-normalizer-v1",
                    partitions=[(topics[0], p) for p in range(3)],
                )
                assert raw_commits == {
                    (parked.raw_stream_name, parked.raw_partition): parked.raw_offset + 1
                }
                with psycopg.connect(**settings(source_url, "backup").connect_keywords()) as c:
                    assert c.execute("SELECT count(*) FROM evidence.items").fetchone() == (0,)
                services.save(
                    "missing-custody-dlq.json",
                    {
                        "prior": prior.model_dump(mode="json"),
                        "confirmed_publication": parked.model_dump(mode="json"),
                        "raw_offset_committed_after_dlq": True,
                        "canonical_items": 0,
                    },
                )
                sdk.delete_object(Bucket=bucket, Key=key, VersionId=marker["VersionId"])
                assert objects() == retained_objects
                delivery = RawDeliveryV1(
                    stream_name=parked.raw_stream_name,
                    partition=parked.raw_partition,
                    offset=parked.raw_offset,
                    message=read_record(
                        parked.raw_stream_name, parked.raw_partition, parked.raw_offset
                    ),
                )
                worker = normalizer.runtime.process_one.__self__
                arguments = dict(
                    prior=prior,
                    expected_attempt_generation=1,
                    operator_id="synthetic-operator",
                    operator_reason="Restored retained exact raw version",
                    max_attempt_generations=2,
                    objects=worker.objects,
                    broker=worker.broker,
                    normalizer=worker.registry.resolve(delivery).normalizer,
                )
                with pytest.raises(ValueError, match="generation fence"):
                    redrive_raw_message_v1(
                        delivery, **{**arguments, "expected_attempt_generation": 2}
                    )
                corrected = redrive_raw_message_v1(delivery, **arguments)
                assert corrected.outcome == "resolved" and corrected.attempt_generation == 2
                first_normalization = corrected.delivery_receipt
                assert (
                    committed(
                        admin,
                        "fyralis-source-normalizer-v1",
                        partitions=[(topics[0], p) for p in range(3)],
                    )
                    == raw_commits
                )
                services.save("native-redrive.json", corrected.model_dump(mode="json"))
                initial_outcomes = [eventually(canonical.runtime.process_one) for _ in range(2)]
                evidence_outcomes = [
                    o for o in initial_outcomes if o.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
                ]
                assert len(evidence_outcomes) == 1
                first_outcome = evidence_outcomes[0]
                assert prepare()["ready"] == 1
                close_roles()
                with psycopg.connect(**settings(source_url, "backup").connect_keywords()) as c:
                    evidence_id, route = c.execute(
                        "SELECT evidence_id,route_event_id FROM ingestion.grounding_readiness_work"
                    ).fetchone()
                    checkpoint = c.execute(
                        "SELECT resource_id,lane,cursor_version FROM connector_runtime.ingestion_resources ORDER BY 1,2"
                    ).fetchall()
                assert reader.get(principal.tenant_id, evidence_id, principal) is not None
                sql_before, objects_before, logs_before = snapshot(), objects(), log_state()
                assert len(objects_before) == 1
                services.save("sql-before.json", sql_before)
                services.save("objects-before.json", objects_before)
                services.save("kafka-before.json", logs_before)
                pg_dump, _, _ = verified_tool(
                    Path(shutil.which("pg_dump")), expected_name="pg_dump"
                )
                run_snapshot_backup(
                    pg_dump=pg_dump,
                    dump=tmp_path / "acknowledged.dump",
                    source=settings(source_url, "backup"),
                )
                services.restart()
                assert snapshot() == sql_before
                assert objects() == objects_before
                assert log_state() == logs_before
                services.save(
                    "restart-state-equality.json",
                    {
                        "sql": True,
                        "s3_versions_bytes_metadata": True,
                        "kafka_policies_records_commits": True,
                    },
                )
                # New native clients/compositions bind the retained checkpoint and credential.
                running, normalizer, canonical = compose()
                assert reader.get(principal.tenant_id, evidence_id, principal) is not None
                current = source_store.load(
                    connector_installation_id="jira-installation-a", installation_generation=3
                )
                current.pause(installation_generation=3)
                assert running.runtime.process_one() is None and len(requests) == 1
                assert reader.get(principal.tenant_id, evidence_id, principal) is None
                assert (
                    reader.claim_outbox_events(
                        principal.tenant_id, (route,), "paused", now + timedelta(minutes=1)
                    )
                    == ()
                )
                current.resume_to_ready(installation_generation=3)
                current.activate(installation_generation=3)
                with psycopg.connect(**settings(source_url, "backup").connect_keywords()) as c:
                    assert (
                        c.execute(
                            "SELECT resource_id,lane,cursor_version FROM connector_runtime.ingestion_resources ORDER BY 1,2"
                        ).fetchall()
                        == checkpoint
                    )
                assert running.runtime.process_one() == 1 and len(requests) == 3
                assert "/search/jql" not in requests[1][0] and "/comment" in requests[2][0]
                eventually(normalizer.runtime.process_one)
                # Empty child page may have no normalized output; its control is still native ACKed.
                eventually(canonical.runtime.process_one)
                assert prepare()["ready"] == 1
                close_roles()
                assert reader.get(principal.tenant_id, evidence_id, principal) is not None
                claimed = reader.claim_outbox_events(
                    principal.tenant_id, (route,), "resumed", now + timedelta(minutes=1)
                )
                assert len(claimed) == 1
                reader.release_outbox_batch(principal.tenant_id, (route,), "resumed")
                with psycopg.connect(**settings(source_url, "backup").connect_keywords()) as c:
                    assert c.execute("SELECT count(*) FROM evidence.items").fetchone() == (1,)
                    assert c.execute("SELECT count(*) FROM evidence.route_outbox").fetchone() == (
                        1,
                    )
                assert len(objects()) == 2
                services.save("kafka-final.json", log_state())
                services.save("objects-final.json", objects())
                services.save(
                    "native-receipt.json",
                    {
                        "managed_manifest_transports": True,
                        "missing_raw_durable_dlq_and_generation_fenced_redrive": True,
                        "real_pg_s3_kafka_shared_service_restart": True,
                        "quiesced_restart": True,
                        "sql_s3_kafka_equal_before_after_restart": True,
                        "paused_authority_denied_then_native_resume_child_continued": True,
                        "credential_profile": "unexpired direct OAuth pair",
                        "http_provider_calls": len(requests),
                        "canonical_items": 1,
                        "first_normalization": first_normalization.model_dump(mode="json"),
                        "first_outcome": first_outcome.model_dump(mode="json"),
                        "think_and_release_executed": False,
                    },
                )
            close_roles()
        success = True
    finally:
        for process in processes:
            process.close()
        hashes = {
            str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*")
            if p.is_file()
        }
        services.save("fixture-custody.json", hashes)
        shutil.rmtree(root)
        if sdk is not None:
            sdk.close()
        services.finish(success=success)
