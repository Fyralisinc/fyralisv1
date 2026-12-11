"""Native managed polling/canonical recovery; only HTTP provider and transports are synthetic."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import pytest
from psycopg.conninfo import make_conninfo
from pydantic import SecretStr

from fyralis.app import ingestion_runtime
from fyralis.app import source_poll_runtime_environment as poll
from fyralis.app.commands import ROLE_SPECS, RuntimeRole
from fyralis.app.database_access import apply_database_access_policy, bind_tenant_session
from fyralis.app.jira_byoc_types import JiraBrokerAccessV1, JiraBrokerSiteV1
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
    InMemoryNormalizationBroker,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    RawDeliveryV1,
    ingestion_topic_v1,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import (
    FrozenClock,
    PrincipalContext,
    PrincipalId,
    SourceInstanceId,
    TenantId,
)
from fyralis.ingestion import IngestionCoordinatorError
from scripts.rehearse_deployment_recovery import (
    PostgresConnectionSettings,
    capture_database_snapshot,
    run_restore,
    run_snapshot_backup,
    verified_tool,
)
from tests.app.test_source_activation_jira import _artifact
from tests.app.test_source_onboarding_runtime import _config, _parse
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_upgrade_recovery_postgres import _recovery_databases


class _Queue:
    def __init__(self, deliveries):
        self.pending = list(deliveries)
        self.commits = []

    def poll(self):
        return self.pending.pop(0) if self.pending else None

    def commit(self, receipt):
        self.commits.append(receipt)

    commit_durable = commit

    def check_ready(self):
        pass

    def close(self):
        pass


@pytest.mark.postgres
@pytest.mark.parametrize("brokered", [False, True])
def test_managed_poll_restore_replays_canonical_and_fences_paused_authority(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, brokered: bool
) -> None:
    if os.environ.get("FYRALIS_MANAGED_POLL_RECOVERY") != "1":
        pytest.skip("explicitly configure native isolated SQL recovery with fictional Jira content")
    root = tmp_path / "private"
    root.mkdir(mode=0o700)
    processes = []
    memory = InMemoryRawObjectStore()
    raw_broker, normalized = InMemoryRawBroker(), InMemoryNormalizationBroker()
    queue = [_Queue([])]

    class Objects:
        def __init__(self, *args, **kwargs):
            pass

        def put_if_absent(self, *args):
            return memory.put_if_absent(*args)

        def read(self, key):
            return memory.read(key)

        def read_verified(self, key, *, expected_digest):
            body = memory.read(key)
            assert hashlib.sha256(body).hexdigest() == expected_digest
            return body

        def check_ready(self):
            pass

        def close(self):
            pass

    class Publisher:
        def __init__(self, *args, **kwargs):
            pass

        def publish_confirmed(self, **kwargs):
            return raw_broker.publish_confirmed(**kwargs)

        def publish_output_confirmed(self, output):
            return normalized.publish_confirmed(output)

        def check_ready(self, **kwargs):
            pass

        def close(self):
            pass

    for module in (poll, ingestion_runtime):
        monkeypatch.setattr(module, "S3RawObjectStore", Objects)
        monkeypatch.setattr(module, "KafkaConfirmedPublisher", Publisher)
    monkeypatch.setattr(ingestion_runtime, "KafkaManualConsumer", lambda *args, **kwargs: queue[0])

    def no_credential_exchange(*args, **kwargs):
        pytest.fail("unexpired mounted credential polling must not exchange or refresh a token")

    monkeypatch.setattr(poll.JiraBrokerOAuthCoordinatorV1, "_request", no_credential_exchange)
    monkeypatch.setattr(poll.JiraOAuthCoordinatorV1, "refresh", no_credential_exchange)
    now = datetime.now(UTC).replace(microsecond=0)
    clock = FrozenClock(now)
    page = json.loads(
        Path("tests/connectors/fixtures/jira/trial_v2/issues_page_1.json").read_bytes()
    )
    page["issues"][0]["fields"]["updated"] = now.strftime("%Y-%m-%dT%H:%M:%S.000+0000")
    issue_id = page["issues"][0]["id"]
    page["issues"][0]["fields"]["comment"]["total"] = 0
    responses = [
        (200, {}, json.dumps(page).encode()),
        (200, {}, json.dumps({"id": issue_id, "fields": {"project": {"id": "10001"}}}).encode()),
        (200, {}, b'{"startAt":0,"maxResults":50,"total":0,"comments":[]}'),
    ]
    try:
        with _recovery_databases() as (source_url, target_url, roles, passwords, host, port):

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
            if brokered:
                values["jira"].pop("oauth_client_id")
                values["jira"].pop("oauth_client_secret_reference")
                values["jira"]["byoc_broker"] = {
                    "base_url": "https://authorization.example",
                    "deployment_id": "poll-proof",
                    "credential_reference": {"variable_name": "JIRA_ENROLLMENT"},
                }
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
            if brokered:
                bundle = JiraBrokerAccessV1(
                    tenant_id=cfg.tenant_id,
                    connector_installation_id=cfg.jira.connector_installation_id,
                    deployment_id="poll-proof",
                    installation_generation=3,
                    grant_id="synthetic-grant-" + "x" * 32,
                    revision=1,
                    access_token=SecretStr("synthetic-managed-poll"),
                    expires_at=(now + timedelta(hours=2)).timestamp(),
                    sites=(
                        JiraBrokerSiteV1(
                            cloud_id=artifact.cloud_id, name="Synthetic", site_url=artifact.site_url
                        ),
                    ),
                ).encoded()
                assert "refresh_token" not in bundle.get_secret_value()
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

            def environment(url, role, database_role):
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
                        "", **settings(url, database_role).connect_keywords()
                    ),
                    "FYRALIS_AUTHORITY_DATABASE_URL": make_conninfo(
                        "", **settings(url, "identity-repair-redrive").connect_keywords()
                    ),
                    "FYRALIS_ACQUISITION_OWNER_ID": "isolated-poll-recovery",
                    "JIRA_OAUTH_CLIENT_SECRET": "synthetic-unused-client",
                    "JIRA_ENROLLMENT": "synthetic-enrollment-" + "x" * 40,
                    "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS": "fake.invalid:9093",
                    "FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL": "SSL",
                    "FYRALIS_RAW_S3_BUCKET": "synthetic-retained",
                    "FYRALIS_RAW_S3_REGION": "us-east-1",
                    "FYRALIS_RAW_S3_RETENTION_CLASS": "raw-30d",
                    "FYRALIS_KAFKA_CLUSTER_ID": "synthetic-managed-poll-recovery",
                }

            options = dict(
                clock=clock,
                shutdown_requested=lambda: True,
                idle_wait=lambda: None,
                readiness=lambda: True,
            )

            def polling(url):
                process = poll.compose_environment_source_poll_role_process(
                    environment(url, RuntimeRole.POLL_BACKFILL, "source-runtime"), **options
                )
                processes.append(process)
                assert process.probe(ProbeKind.READY).status == "ready"
                return process

            def normalize(url, deliveries):
                queue[0] = _Queue(deliveries)
                process = compose_environment_source_raw_normalizer_role_process(
                    environment(url, RuntimeRole.RAW_NORMALIZER, "source-runtime"),
                    now=clock.now,
                    shutdown_requested=lambda: True,
                    idle_wait=lambda: None,
                    readiness=lambda: True,
                )
                processes.append(process)
                results = [process.runtime.process_one() for _ in deliveries]
                assert len(queue[0].commits) == len(deliveries)
                return results

            def canonical(url, deliveries):
                queue[0] = _Queue(deliveries)
                process = compose_environment_native_evidence_role_process(
                    environment(url, RuntimeRole.EVIDENCE_COORDINATOR, "evidence-coordinator"),
                    **options,
                )
                processes.append(process)
                results = [process.runtime.process_one() for _ in deliveries]
                return results, list(queue[0].commits)

            def output_deliveries():
                return [
                    RawDeliveryV1(
                        stream_name=o.stream_name, partition=0, offset=i, message=o.payload
                    )
                    for i, o in enumerate(normalized.messages)
                ]

            def prepare(url):
                return ManagedSourcePreThinkWorker(
                    factory(url, "identity-repair-redrive"),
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

            def reader(url):
                return EvidenceLedger(factory(url, "assimilation"), clock=clock)

            with mock_source(responses) as (origin, requests):
                original_provider = poll.JiraActivationBindingProviderV1
                monkeypatch.setattr(
                    poll,
                    "JiraActivationBindingProviderV1",
                    lambda **kwargs: original_provider(**kwargs, provider_free_base_url=origin),
                )
                running = polling(source_url)
                assert running.runtime.process_one() == 1
                assert len(requests) == len(raw_broker.messages) == 1
                raw_delivery = RawDeliveryV1(
                    stream_name=ingestion_topic_v1("raw", "jira"),
                    partition=0,
                    offset=0,
                    message=raw_broker.messages[0],
                )
                normalize(source_url, [raw_delivery])
                deliveries = output_deliveries()
                outcomes, acks = canonical(source_url, deliveries)
                assert (
                    len(outcomes) == len(acks) == 1
                    and outcomes[0].outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
                )
                assert prepare(source_url)["ready"] == 1
                with psycopg.connect(**settings(source_url, "backup").connect_keywords()) as c:
                    evidence_id, route = c.execute(
                        "SELECT evidence_id,route_event_id FROM ingestion.grounding_readiness_work"
                    ).fetchone()
                    checkpoint = c.execute(
                        "SELECT resource_id,lane,cursor_version FROM connector_runtime.ingestion_resources ORDER BY 1,2"
                    ).fetchall()
                assert (
                    reader(source_url).get(principal.tenant_id, evidence_id, principal) is not None
                )
                for process in processes:
                    process.close()
                processes.clear()
                pg_dump, _, _ = verified_tool(
                    Path(shutil.which("pg_dump") or "/missing/pg_dump"), expected_name="pg_dump"
                )
                pg_restore, _, _ = verified_tool(
                    Path(shutil.which("pg_restore") or "/missing/pg_restore"),
                    expected_name="pg_restore",
                )
                dump = tmp_path / "canonical.dump"
                snapshot, inventory, digest = run_snapshot_backup(
                    pg_dump=pg_dump, dump=dump, source=settings(source_url, "backup")
                )
                run_restore(
                    pg_restore=pg_restore,
                    dump=dump,
                    expected_archive_digest=digest,
                    target=settings(target_url, "migrator"),
                    expected_vector_version=snapshot.vector_version,
                )
                with psycopg.connect(target_url, autocommit=True) as c:
                    apply_database_access_policy(c, roles)
                with psycopg.connect(**settings(target_url, "backup").connect_keywords()) as c:
                    assert capture_database_snapshot(c) == (snapshot, inventory)
                normalize(target_url, [raw_delivery])
                replay, replay_acks = canonical(target_url, deliveries)
                assert replay == outcomes and replay_acks == acks
                assert prepare(target_url)["ready"] == 1
                target_connect = factory(target_url, "source-runtime")
                with target_connect() as c:
                    assert (
                        c.execute(
                            "SELECT resource_id,lane,cursor_version FROM connector_runtime.ingestion_resources ORDER BY 1,2"
                        ).fetchall()
                        == checkpoint
                    )
                target_store = PostgresSourceConnectionStoreV1(target_connect, tenant_id="tenant-a")
                paused = target_store.load(
                    connector_installation_id="jira-installation-a", installation_generation=3
                )
                paused.pause(installation_generation=3)
                with psycopg.connect(**settings(target_url, "backup").connect_keywords()) as c:
                    assert c.execute(
                        "SELECT current_state FROM ingestion.grounding_readiness_work"
                    ).fetchone() == ("READY_FOR_THINK",)
                cold = polling(target_url)
                before_requests = len(requests)
                assert cold.runtime.process_one() is None and len(requests) == before_requests
                denied = reader(target_url)
                assert denied.get(principal.tenant_id, evidence_id, principal) is None
                assert denied.get_many(principal.tenant_id, (evidence_id,), principal) == ()
                assert (
                    denied.visible_ids(principal.tenant_id, (evidence_id,), principal)
                    == frozenset()
                )
                assert (
                    denied.claim_outbox(
                        principal.tenant_id, "denied", 1, now + timedelta(minutes=1)
                    )
                    == ()
                )
                assert (
                    denied.claim_outbox_events(
                        principal.tenant_id, (route,), "denied", now + timedelta(minutes=1)
                    )
                    == ()
                )
                paused.resume_to_ready(installation_generation=3)
                paused.activate(installation_generation=3)
                resumed = polling(target_url)
                assert resumed.runtime.process_one() == 1
                assert (
                    len(requests) == 3
                    and "/search/jql" not in requests[1][0]
                    and "/comment" in requests[2][0]
                )
                assert len(raw_broker.messages) == 2
                child = RawDeliveryV1(
                    stream_name=ingestion_topic_v1("raw", "jira"),
                    partition=0,
                    offset=1,
                    message=raw_broker.messages[1],
                )
                normalize(target_url, [child])
                more = output_deliveries()[len(deliveries) :]
                canonical(target_url, more)
                assert prepare(target_url)["ready"] == 1
                recovered = reader(target_url)
                assert recovered.get(principal.tenant_id, evidence_id, principal) is not None
                claimed = recovered.claim_outbox_events(
                    principal.tenant_id, (route,), "corrected", now + timedelta(minutes=1)
                )
                assert len(claimed) == 1
                recovered.release_outbox_batch(principal.tenant_id, (route,), "corrected")
                # A warm provider has a cached runner: fresh lifecycle must fence it too.
                again = target_store.load(
                    connector_installation_id="jira-installation-a", installation_generation=3
                )
                again.pause(installation_generation=3)
                before_requests, before_captures = len(requests), len(raw_broker.messages)
                assert resumed.runtime.process_one() is None
                assert (
                    len(requests) == before_requests and len(raw_broker.messages) == before_captures
                )
                assert recovered.get(principal.tenant_id, evidence_id, principal) is None
                assert (
                    recovered.claim_outbox(
                        principal.tenant_id, "warm-denied", 1, now + timedelta(minutes=1)
                    )
                    == ()
                )
                assert (
                    recovered.claim_outbox_events(
                        principal.tenant_id, (route,), "warm-denied", now + timedelta(minutes=1)
                    )
                    == ()
                )
                again.resume_to_ready(installation_generation=3)
                again.activate(installation_generation=3)
                assert recovered.get(principal.tenant_id, evidence_id, principal) is not None
                changed = deliveries[0].model_copy(
                    update={"message": deliveries[0].message.replace(b"Caf", b"Xaf")}
                )
                assert changed.message != deliveries[0].message
                with pytest.raises(
                    IngestionCoordinatorError, match=r"delivery position.*different"
                ):
                    canonical(target_url, [changed])
                assert queue[0].commits == []
                with psycopg.connect(**settings(source_url, "backup").connect_keywords()) as c:
                    assert capture_database_snapshot(c) == (snapshot, inventory)
                with psycopg.connect(**settings(target_url, "backup").connect_keywords()) as c:
                    assert c.execute("SELECT count(*) FROM evidence.items").fetchone() == (1,)
                    assert c.execute("SELECT count(*) FROM evidence.route_outbox").fetchone() == (
                        1,
                    )
                (tmp_path / "native-receipt.json").write_text(
                    json.dumps(
                        {
                            "scope": "provider-free managed polling and canonical SQL restore with synthetic transports",
                            "native_poll_requests": len(requests),
                            "canonical_items": 1,
                            "credential_profile": "byoc_access_lease"
                            if brokered
                            else "direct_oauth_pair",
                            "native_composition_roles": [
                                "source-runtime",
                                "evidence-coordinator",
                                "identity-repair-redrive",
                                "assimilation",
                            ],
                            "exact_restore_and_replay": True,
                            "paused_poll_and_read_claim_denials": True,
                            "ready_record_stays_ready_while_fenced": True,
                            "warm_cached_runner_and_claims_fenced": True,
                            "explicit_resume_child_checkpoint_continuation": True,
                            "changed_position_denied_without_ack": True,
                            "source_sql_snapshot_unchanged": True,
                            "think_and_release_executed": False,
                        },
                        indent=2,
                    )
                    + "\n"
                )
    finally:
        for process in processes:
            process.close()
        hashes = {
            str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*")
            if p.is_file()
        }
        (tmp_path / "fixture-custody.json").write_text(
            json.dumps(
                {"fixture_hashes": hashes, "synthetic_raw_objects": len(memory._objects)}, indent=2
            )
            + "\n"
        )
        shutil.rmtree(root)
        assert not root.exists()
        (tmp_path / "cleanup.json").write_text(
            json.dumps(
                {
                    "owned_private_fixture_retired": True,
                    "owned_database_role_cleanup": "exact-OID zero-client _recovery_databases",
                },
                indent=2,
            )
            + "\n"
        )
