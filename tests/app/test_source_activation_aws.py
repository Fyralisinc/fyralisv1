from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import ClassVar, cast

import pytest
from psycopg import Connection
from pydantic import SecretStr

from fyralis.app import source_activation_aws as activation
from fyralis.app.source_activation_aws import (
    AwsActivationBindingProviderV1,
    PersistedAwsRawNormalizerV1,
)
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_native_runner import GovernedNativeAcquisitionRunnerV1
from fyralis.connectors.aws import AwsBootstrapCredentialsV1, AwsInstallationV1, AwsRejected
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    NormalizationOutputKindV1,
    PostgresAcquisitionState,
    RawCustodyError,
    RawDeliveryV1,
    deserialize_raw_capture_message_v3,
)
from tests.connectors.test_aws_native import authority, page

NOW = datetime(2026, 11, 8, 16, tzinfo=UTC)
SECRET_REFERENCE = "secret://kubernetes/fyralis/aws-bootstrap/credential"


def _authority() -> AwsInstallationV1:
    return authority(enabled=True, installation_generation=2)


def _lifecycle(value: AwsInstallationV1, commit_transition=None) -> SourceConnectionLifecycleV1:
    lifecycle = SourceConnectionLifecycleV1(
        connector_installation_id=value.connector_installation_id,
        installation_generation=value.installation_generation,
        canary_item_limit=1,
        commit_transition=commit_transition,
    )
    lifecycle.record_authorization_ready(
        installation_generation=value.installation_generation,
        secret_reference=SourceSecretReferenceV1(secret_id=SECRET_REFERENCE),
    )
    lifecycle.record_authority_verified(
        installation_generation=value.installation_generation,
        authority_reference=f"account:{value.account_id}:role:{value.role_arn}",
    )
    lifecycle.record_scope_selected(
        installation_generation=value.installation_generation,
        scope_ids=tuple(
            sorted(
                [f"region:{item}" for item in value.selected_regions]
                + [f"type:{item}" for item in value.selected_resource_types]
            )
        ),
    )
    lifecycle.record_bounded_canary_passed(
        installation_generation=value.installation_generation, item_count=1
    )
    lifecycle.record_ready(installation_generation=value.installation_generation)
    lifecycle.activate(installation_generation=value.installation_generation)
    return lifecycle


class Client:
    calls: ClassVar[int] = 0

    def read(self, region: str, token: str, capture: Callable[[bytes], None]) -> None:
        assert region == "us-east-1" and token == ""
        type(self).calls += 1
        capture(page())


@pytest.mark.postgres
@pytest.mark.parametrize("native_evidence", [False, True])
def test_cycle_restarts_from_preparse_custody_and_normalizes(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
    postgres_database_url,
    native_evidence,
    native_runtime_urls=None,
) -> None:
    monkeypatch.setattr(
        activation.AwsReadOnlyClientV1,
        "assume_role",
        lambda *_args, **_kwargs: Client(),
    )
    Client.calls = 0
    observed_now = [NOW]
    value = _authority()
    from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1

    store = PostgresSourceConnectionStoreV1(connection_factory, tenant_id=str(value.tenant_id))
    lifecycle = _lifecycle(value, store.commit_transition if native_evidence else None)
    state = PostgresAcquisitionState(connection_factory)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker(fail_publishes=True)
    provider = AwsActivationBindingProviderV1(
        state=state,
        load_enabled=lambda: value,
        load_lifecycle=lambda _value: lifecycle,
        expected_secret_reference=SECRET_REFERENCE,
        resolve_bootstrap=lambda _reference: AwsBootstrapCredentialsV1(
            external_id=SecretStr("external")
        ),
        sdk=cast(activation.AwsSdkPort, object()),
        objects=objects,
        reader=objects,
        broker=broker,
        owner_id="aws-worker",
        now=lambda: observed_now[0],
    )
    runner = cast(GovernedNativeAcquisitionRunnerV1, provider()[0].runner)

    with pytest.raises(RawCustodyError):
        runner.process_once(on_initial_backfill_complete=lambda: None)
    assert Client.calls == 1
    broker.fail_publishes = False
    observed_now[0] = NOW + timedelta(minutes=1)
    completed: list[bool] = []
    runner.process_once(on_initial_backfill_complete=lambda: completed.append(True))

    assert Client.calls == 1
    assert completed == [True]
    message = deserialize_raw_capture_message_v3(broker.messages[0])
    assert message.captured_at == NOW  # The later retry must retain original observation time.
    outputs = PersistedAwsRawNormalizerV1(state=state, load_authority=lambda: value)(
        message,
        objects.read(message.object_key),
        RawDeliveryV1(
            stream_name=message.stream_name,
            partition=0,
            offset=0,
            message=broker.messages[0],
        ),
    )
    assert {item.kind for item in outputs} == {
        NormalizationOutputKindV1.NORMALIZED_ENVELOPE,
        NormalizationOutputKindV1.CONTROL,
    }

    if not native_evidence:
        return
    from pathlib import Path
    from types import SimpleNamespace

    migration_path = (
        Path(__file__).resolve().parents[2]
        / "migrations/connector_runtime/057_aws_current_authority.sql"
    )
    migration_sql = migration_path.read_text()
    with connection_factory() as c:
        current_sql = c.execute(
            "select pg_get_functiondef('evidence.current_native_source_authority_valid(text,text)'::regprocedure)"
        ).fetchone()[0]
        guard = migration_sql.split("guard text := $body$", 1)[1].split("$body$;", 1)[0]
        previous_types = "('github','jira','slack','miro','figma','grafana','discord','telegram','ashby','hibob')"
        current_types = previous_types[:-1] + ",'aws')"
        prior = current_sql.replace(
            guard, "    SELECT * INTO primary_head FROM ingestion.primary_lifecycle_heads"
        ).replace(current_types, previous_types)
        assert prior != current_sql and "-- aws-current-resource-scope-v1" not in prior
        c.execute(prior)
        # SAP/ERP add independent lookups; retain their branches through forward convergence.
        c.execute(
            (migration_path.parent / "067_aws_sap_current_authority_convergence.sql").read_text()
        )
        c.execute(migration_sql)
        upgraded = c.execute(
            "select pg_get_functiondef('evidence.current_native_source_authority_valid(text,text)'::regprocedure)"
        ).fetchone()[0]
        assert upgraded == current_sql
        c.execute(migration_sql)
        assert (
            c.execute(
                "select pg_get_functiondef('evidence.current_native_source_authority_valid(text,text)'::regprocedure)"
            ).fetchone()[0]
            == upgraded
        )

    from fyralis.app import source_evidence_runtime_environment as runtime
    from fyralis.app.commands import RuntimeRole
    from fyralis.app.evidence_coordinator import (
        EvidenceCoordinatorWorker,
        PostgresPipelineDeliveryStore,
    )
    from fyralis.app.settings import load_role_settings
    from fyralis.app.worker import RoleProcess
    from fyralis.foundation import FrozenClock
    from fyralis.ingestion import AuthorityAssertionV1
    from tests.app.test_jira_v3_ingestion_capability import _EvidenceConsumer
    from tests.app.test_source_evidence_runtime_environment import _environment

    enabled = tmp_path / "enabled.json"
    enabled.write_text(value.model_dump_json())
    enabled.chmod(0o600)
    machine = SimpleNamespace(
        source_key="aws",
        connector_installation_id=value.connector_installation_id,
        source_instance_id=value.source_instance_id,
        installation_generation=value.installation_generation,
        native_credential_reference=value.credential_reference,
        target=lambda: SimpleNamespace(
            namespace="fyralis", secret_name="aws-bootstrap", secret_key="credential"
        ),
        artifact_paths=lambda: (
            tmp_path / "recovery.json",
            tmp_path / "disabled.json",
            enabled,
            tmp_path / "canary.json",
        ),
    )
    configured = SimpleNamespace(
        tenant_id=str(value.tenant_id),
        machine_sources=(machine,),
        github=None,
        jira=None,
        slack_notion=None,
        discord=None,
        telegram=None,
    )
    monkeypatch.setattr(runtime, "load_source_onboarding_runtime_config_v1", lambda _: configured)
    observed = {}

    def compose(environment, **kwargs):
        observed.update(kwargs)
        return RoleProcess(
            settings=load_role_settings(RuntimeRole.EVIDENCE_COORDINATOR, environment)
        )

    monkeypatch.setattr(runtime, "compose_concrete_evidence_coordinator_role_process", compose)
    environment = {
        **_environment(),
        "FYRALIS_SOURCE_ONBOARDING_CONFIG": "/unused.json",
        "FYRALIS_DATABASE_URL": (native_runtime_urls or {}).get("evidence", postgres_database_url),
        "FYRALIS_AUTHORITY_DATABASE_URL": (native_runtime_urls or {}).get(
            "authority", postgres_database_url
        ),
        "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS": "localhost:9092",
    }

    def cold_registry():
        runtime.compose_environment_native_evidence_role_process(
            environment,
            clock=FrozenClock(NOW),
            shutdown_requested=lambda: True,
            idle_wait=lambda: None,
            readiness=lambda: True,
        )
        assert observed["capabilities"].sources == ("aws",)
        return observed["capabilities"].evidence_capabilities()

    authority_url = environment.pop("FYRALIS_AUTHORITY_DATABASE_URL")
    with pytest.raises(ValueError, match="AUTHORITY_DATABASE_URL"):
        cold_registry()
    environment["FYRALIS_AUTHORITY_DATABASE_URL"] = authority_url
    registry = cold_registry()
    assertion = AuthorityAssertionV1(
        tenant_id=value.tenant_id,
        source_instance_id=value.source_instance_id,
        connector_installation_id=value.connector_installation_id,
        installation_generation=2,
        source_type="aws",
    )
    loader = registry.resolve("aws").authority_loader
    assert loader(assertion).installation.source_type == "aws"
    for drift in (
        {"enabled": False},
        {"selected_regions": ("us-west-2",)},
        {"role_arn": "arn:aws:iam::123456789012:role/other"},
        {"source_instance_id": "aws:foreign"},
        {"required_compartments": frozenset({"foreign-access"})},
    ):
        enabled.write_text(value.model_copy(update=drift).model_dump_json())
        with pytest.raises(PermissionError):
            loader(assertion)
    enabled.write_text(value.model_dump_json())
    for drift in ({"tenant_id": "foreign"}, {"installation_generation": 1}):
        with pytest.raises((PermissionError, ValueError)):
            loader(assertion.model_copy(update=drift))
    with connection_factory() as c:
        c.execute(
            "update connector_runtime.ingestion_installations set paused=true where tenant_id=%s",
            (value.tenant_id,),
        )
    with pytest.raises(PermissionError, match="acquisition grant"):
        loader(assertion)
    with connection_factory() as c:
        c.execute(
            "update connector_runtime.ingestion_installations set paused=false where tenant_id=%s",
            (value.tenant_id,),
        )
    lifecycle.pause(installation_generation=2)
    with pytest.raises(PermissionError):
        loader(assertion)
    lifecycle.resume_to_ready(installation_generation=2)
    lifecycle.activate(installation_generation=2)
    registry = cold_registry()
    # A source change at the final projection fence must roll back every new head.
    from fyralis.app.aws_authority import (
        AwsSourceAuthorizationProjectorV1,
        current_aws_authority_v1,
    )
    from fyralis.ingestion import deserialize_normalized_envelope

    projection_calls = [0]

    def changing_source():
        projection_calls[0] += 1
        return value if projection_calls[0] < 3 else None

    witness = next(o for o in outputs if o.kind == NormalizationOutputKindV1.NORMALIZED_ENVELOPE)
    with pytest.raises(PermissionError, match="during projection"):
        AwsSourceAuthorizationProjectorV1(connection_factory, changing_source).observe(
            deserialize_normalized_envelope(witness.payload),
            current_aws_authority_v1(connection_factory, value),
        )
    with connection_factory() as c:
        for table in (
            "installation_authorization_heads",
            "scope_authorization_heads",
            "primary_lifecycle_heads",
        ):
            assert (
                c.execute(
                    f"select count(*) from ingestion.{table} where tenant_id=%s", (value.tenant_id,)
                ).fetchone()[0]
                == 0
            )
    for index, output in enumerate(outputs):
        for _ in range(2):
            consumer = _EvidenceConsumer(
                RawDeliveryV1(
                    stream_name=output.stream_name,
                    partition=0,
                    offset=index,
                    message=output.payload,
                )
            )
            worker = EvidenceCoordinatorWorker(
                cluster_id="aws-native-test",
                consumer=consumer,
                registry=registry,
                non_evidence_store=PostgresPipelineDeliveryStore(
                    connection_factory, clock=lambda: NOW
                ),
            )
            if index == 0 and _ == 0:
                commit = consumer.commit_durable

                def fail_ack(_receipt):
                    raise RuntimeError("injected lost ACK after durable outcome")

                consumer.commit_durable = fail_ack
                with pytest.raises(RuntimeError, match="lost ACK"):
                    worker.process_one()
                consumer.commit_durable = commit
                # Fresh consumer below replays the persisted delivery.
                continue
            outcome = worker.process_one()
            assert outcome.outcome in {"EVIDENCE_STORED_PENDING_GROUNDING", "CONTROL_COMPLETE"}, (
                repr(outcome)
            )
            assert len(consumer.commits) == 1
    # Capture subsequent native cycles, then deliver out of order and restore an old value.
    original_page = page
    pending = []

    def normalize_managed(message, raw_delivery):
        import psycopg

        from fyralis.app.database_access import bind_tenant_session

        def raw_connect():
            c = psycopg.connect((native_runtime_urls or {}).get("raw", postgres_database_url))
            bind_tenant_session(c, value.tenant_id)
            return c

        return PersistedAwsRawNormalizerV1(
            state=PostgresAcquisitionState(raw_connect), load_authority=lambda: value
        )(message, objects.read(message.object_key), raw_delivery)

    for step, tag in enumerate(("staging", "third", "production"), start=1):
        observed_now[0] = NOW + timedelta(minutes=16 * step)
        monkeypatch.setattr(
            __import__(__name__, fromlist=["page"]),
            "page",
            lambda tag=tag: original_page(value=tag),
        )
        runner.process_once(on_initial_backfill_complete=lambda: None)
        raw_message = deserialize_raw_capture_message_v3(broker.messages[-1])
        raw_delivery = RawDeliveryV1(
            stream_name=raw_message.stream_name,
            partition=0,
            offset=len(broker.messages) - 1,
            message=broker.messages[-1],
        )
        normalized = normalize_managed(raw_message, raw_delivery)
        payload = next(
            o for o in normalized if o.kind == NormalizationOutputKindV1.NORMALIZED_ENVELOPE
        )
        pending.append(payload)

    def deliver(output, offset):
        consumer = _EvidenceConsumer(
            RawDeliveryV1(
                stream_name=output.stream_name, partition=0, offset=offset, message=output.payload
            )
        )
        outcome = EvidenceCoordinatorWorker(
            cluster_id="aws-native-test",
            consumer=consumer,
            registry=cold_registry(),
            non_evidence_store=PostgresPipelineDeliveryStore(connection_factory, clock=lambda: NOW),
        ).process_one()
        assert len(consumer.commits) == 1
        return outcome

    assert deliver(pending[1], 100).outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    late = deliver(pending[0], 101)
    assert late.outcome == "NO_ROUTE_COMPLETE" and late.append_disposition == "inserted_historical"
    assert deliver(pending[2], 102).outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    deliver(pending[1], 103)  # Exact replay must not undo the later value reversion.
    with connection_factory() as c:
        assert (
            c.execute(
                "select count(*) from evidence.items where tenant_id=%s", (value.tenant_id,)
            ).fetchone()[0]
            == 4
        )
        assert (
            c.execute(
                "select count(*) from ingestion.grounding_readiness_work where tenant_id=%s",
                (value.tenant_id,),
            ).fetchone()[0]
            == 3
        )

        heads = c.execute(
            "select current_head_revision_key from evidence.source_items where tenant_id=%s",
            (value.tenant_id,),
        ).fetchall()
        from fyralis.ingestion.wire import deserialize_normalized_envelope

        reverted = deserialize_normalized_envelope(pending[2].payload).root.payload
        assert heads == [(reverted.revision_key,)]
        assert reverted.source_updated_at is None
        assert c.execute(
            "select distinct source_grounding_policy_version,current_state from ingestion.grounding_readiness_work where tenant_id=%s",
            (value.tenant_id,),
        ).fetchall() == [("aws-resource-v1", "PENDING_GROUNDING")]
    from fyralis.app.authorization import AuthorizationCoordinator, ScopeAuthorizationV1
    from fyralis.app.aws_authority import load_current_aws_configuration_v1
    from fyralis.app.source_prethink import ManagedSourcePreThinkWorker
    from fyralis.evidence import EvidenceLedger
    from fyralis.foundation import PrincipalContext, PrincipalId

    def load_current():
        return load_current_aws_configuration_v1(
            machine, store=store, tenant_id=str(value.tenant_id)
        )

    def native_connect(url):
        import psycopg

        from fyralis.app.database_access import bind_tenant_session

        c = psycopg.connect(url)
        bind_tenant_session(c, value.tenant_id)
        return c

    def authority_connect():
        return native_connect(environment["FYRALIS_AUTHORITY_DATABASE_URL"])

    def prepare():
        return ManagedSourcePreThinkWorker(
            authority_connect,
            tenant_id=value.tenant_id,
            source_instance_id=value.source_instance_id,
            connector_installation_id=value.connector_installation_id,
            source_type="aws",
            clock=FrozenClock(observed_now[0]),
            load_aws_authority=load_current,
        ).process_one()

    from fyralis.app import source_prethink as prethink_runtime

    monkeypatch.setattr(
        prethink_runtime, "load_source_onboarding_runtime_config_v1", lambda _: configured
    )
    composed = prethink_runtime.compose_managed_prethink_role_process(
        {
            **environment,
            "FYRALIS_ROLE": RuntimeRole.IDENTITY_REPAIR_REDRIVE.value,
            "FYRALIS_DATABASE_URL": environment["FYRALIS_AUTHORITY_DATABASE_URL"],
        },
        clock=FrozenClock(observed_now[0]),
        shutdown_requested=lambda: True,
        idle_wait=lambda: None,
        readiness=lambda: True,
    )
    assert composed.runtime is not None
    composed.runtime.process_one()
    assert prepare()["ready"] == 1
    assert prepare()["ready"] == 1  # Cold construction and idempotent authority projection.
    principal = PrincipalContext(
        tenant_id=value.tenant_id,
        principal_id=PrincipalId("aws-reader"),
        compartments=value.required_compartments,
        policy_version=1,
    )
    reader = EvidenceLedger(
        lambda: native_connect(
            (native_runtime_urls or {}).get("publication", postgres_database_url)
        ),
        clock=FrozenClock(observed_now[0]),
    )
    publication = EvidenceLedger(
        lambda: native_connect(
            (native_runtime_urls or {}).get("publication", postgres_database_url)
        ),
        clock=FrozenClock(observed_now[0]),
    )
    with connection_factory() as c:
        evidence_id = c.execute(
            "select current_head_evidence_id from evidence.source_items where tenant_id=%s",
            (value.tenant_id,),
        ).fetchone()[0]
        routes = tuple(
            row[0]
            for row in c.execute(
                "select route_event_id from ingestion.grounding_readiness_work where tenant_id=%s",
                (value.tenant_id,),
            )
        )
    assert reader.get(value.tenant_id, evidence_id, principal) is not None
    assert reader.get_many(value.tenant_id, (evidence_id,), principal)
    assert reader.visible_ids(value.tenant_id, (evidence_id,), principal)
    lifecycle.pause(installation_generation=2)
    assert reader.get(value.tenant_id, evidence_id, principal) is None
    assert reader.get_many(value.tenant_id, (evidence_id,), principal) == ()
    assert not reader.visible_ids(value.tenant_id, (evidence_id,), principal)
    assert (
        publication.claim_outbox(
            value.tenant_id, "denied", 1, observed_now[0] + timedelta(minutes=1)
        )
        == ()
    )
    assert (
        publication.claim_outbox_events(
            value.tenant_id, routes, "denied", observed_now[0] + timedelta(minutes=1)
        )
        == ()
    )
    lifecycle.resume_to_ready(installation_generation=2)
    lifecycle.activate(installation_generation=2)
    assert reader.get(value.tenant_id, evidence_id, principal) is not None
    # Scope narrowing must fence reads even while every projector is stopped.
    with connection_factory() as c:
        snapshot = c.execute(
            "select snapshot from connector_runtime.source_connection_snapshots where installation_generation=2"
        ).fetchone()[0]
    from psycopg.types.json import Jsonb

    changed_scopes = [
        {
            **snapshot,
            "selected_scope_ids": [
                x for x in snapshot["selected_scope_ids"] if not x.startswith(prefix)
            ],
        }
        for prefix in ("region:", "type:")
    ]
    changed_scopes.append(
        {**snapshot, "authority_reference": snapshot["authority_reference"] + "-different-role"}
    )
    for narrowed in changed_scopes:
        with connection_factory() as c:
            c.execute(
                "update connector_runtime.source_connection_snapshots set snapshot=%s where installation_generation=2",
                (Jsonb(narrowed),),
            )
        assert reader.get(value.tenant_id, evidence_id, principal) is None
        assert (
            publication.claim_outbox_events(
                value.tenant_id, routes, "scope-denied", observed_now[0] + timedelta(minutes=1)
            )
            == ()
        )
    with connection_factory() as c:
        c.execute(
            "update connector_runtime.source_connection_snapshots set snapshot=%s where installation_generation=2",
            (Jsonb(snapshot),),
        )
        primary = c.execute(
            "select reference_value,authority_version from ingestion.scope_authorization_heads where scope_kind='primary' and tenant_id=%s",
            (value.tenant_id,),
        ).fetchone()
    AuthorizationCoordinator(
        connection_factory, clock=FrozenClock(observed_now[0])
    ).record_scope_access(
        ScopeAuthorizationV1(
            tenant_id=value.tenant_id,
            source_instance_id=value.source_instance_id,
            scope_kind="primary",
            reference_namespace="aws.resource.arn",
            reference_value=primary[0],
            authority_version=primary[1] + 1,
            access_state="revoked",
            required_compartments=value.required_compartments,
            installation_generation=2,
        )
    )
    assert reader.get(value.tenant_id, evidence_id, principal) is None
    assert prepare()["ready"] == 0
    # Ordinary same-generation redelivery must not undo explicit revocation.
    deliver(pending[2], 105)
    assert prepare()["ready"] == 0
    assert reader.get(value.tenant_id, evidence_id, principal) is None

    # Previous normalized writers cannot silently enter the new current consumer.
    from fyralis.ingestion.wire import serialize_normalized_envelope_v1

    old = deserialize_normalized_envelope(pending[2].payload)
    old = old.model_copy(
        update={
            "root": old.root.model_copy(
                update={
                    "producer_versions": old.root.producer_versions.model_copy(
                        update={"normalizer_version": "aws-evidence-v1"}
                    )
                }
            )
        }
    )
    rejected = deliver(
        pending[2].model_copy(update={"payload": serialize_normalized_envelope_v1(old)}), 104
    )
    assert rejected.outcome == "QUARANTINED" and rejected.reason == "normalizer_version_mismatch"
    lifecycle.disconnect(installation_generation=2)
    store.start_successor(
        connector_installation_id=value.connector_installation_id, predecessor_generation=2
    )
    with pytest.raises(PermissionError, match="current source"):
        loader(assertion)
    value = value.model_copy(update={"installation_generation": 3})
    lifecycle = _lifecycle(value, store.commit_transition)
    machine.installation_generation = 3
    enabled.write_text(value.model_dump_json())
    observed_now[0] += timedelta(minutes=16)
    runner = cast(GovernedNativeAcquisitionRunnerV1, provider()[0].runner)
    monkeypatch.setattr(__import__(__name__, fromlist=["page"]), "page", original_page)
    runner.process_once(on_initial_backfill_complete=lambda: None)
    wire = broker.messages[-1]
    raw_message = deserialize_raw_capture_message_v3(wire)
    raw_delivery = RawDeliveryV1(
        stream_name=raw_message.stream_name,
        partition=0,
        offset=len(broker.messages) - 1,
        message=wire,
    )
    cold_registry()
    fresh = normalize_managed(raw_message, raw_delivery)
    fresh = next(o for o in fresh if o.kind == NormalizationOutputKindV1.NORMALIZED_ENVELOPE)
    assert deliver(fresh, 106).outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    assert prepare()["ready"] == 1
    with connection_factory() as c:
        restored = c.execute(
            "select current_head_evidence_id from evidence.source_items where tenant_id=%s",
            (value.tenant_id,),
        ).fetchone()[0]
    assert restored != evidence_id and reader.get(value.tenant_id, restored, principal) is not None
    assert reader.get(value.tenant_id, evidence_id, principal) is None
    with connection_factory() as c:
        restored_routes = tuple(
            r[0]
            for r in c.execute(
                "select route_event_id from ingestion.grounding_readiness_work where evidence_id=%s",
                (restored,),
            )
        )
    assert (
        len(
            publication.claim_outbox_events(
                value.tenant_id,
                restored_routes,
                "positive-synthetic",
                observed_now[0] + timedelta(minutes=1),
            )
        )
        == 1
    )


def test_provider_rejects_reviewed_role_drift() -> None:
    value = _authority()
    lifecycle = _lifecycle(value)
    changed = value.model_copy(update={"role_arn": "arn:aws:iam::123456789012:role/other"})
    provider = AwsActivationBindingProviderV1(
        state=cast(PostgresAcquisitionState, object()),
        load_enabled=lambda: changed,
        load_lifecycle=lambda _value: lifecycle,
        expected_secret_reference=SECRET_REFERENCE,
        resolve_bootstrap=lambda _reference: AwsBootstrapCredentialsV1(
            external_id=SecretStr("external")
        ),
        sdk=cast(activation.AwsSdkPort, object()),
        objects=InMemoryRawObjectStore(),
        reader=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
        owner_id="aws-worker",
        now=lambda: NOW,
    )
    with pytest.raises(AwsRejected, match="reviewed lifecycle authority"):
        provider()


@pytest.mark.postgres
def test_aws_readiness_uses_nonowner_canonical_and_identity_roles(monkeypatch, tmp_path):
    import psycopg
    from psycopg.conninfo import make_conninfo

    from tests.deployment.test_database_access_postgres import _disposable_database

    with _disposable_database() as (dsn, roles, passwords):
        urls = {
            key: make_conninfo(dsn, user=roles[role], password=passwords[role])
            for key, role in (
                ("evidence", "evidence-coordinator"),
                ("authority", "identity-repair-redrive"),
                ("publication", "assimilation"),
                ("raw", "source-runtime"),
            )
        }
        for url in urls.values():
            with psycopg.connect(url) as c:
                assert c.execute(
                    "select rolsuper,rolbypassrls from pg_roles where rolname=current_user"
                ).fetchone() == (False, False)
        test_cycle_restarts_from_preparse_custody_and_normalizes(
            lambda: psycopg.connect(dsn), monkeypatch, tmp_path, dsn, True, urls
        )
