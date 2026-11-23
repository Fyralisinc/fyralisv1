from __future__ import annotations

import hashlib
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from fyralis.app import source_evidence_runtime_environment as runtime
from fyralis.app.commands import RuntimeRole
from fyralis.app.evidence_coordinator import (
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
)
from fyralis.app.ingestion_composition import StaticIngestionCapabilitiesV1
from fyralis.app.settings import load_role_settings
from fyralis.app.source_raw_normalizer_runtime_environment import _versions
from fyralis.app.worker import RoleProcess
from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawCaptureCommandV3,
    RawDeliveryV1,
    capture_raw_page_v3,
    deserialize_raw_capture_message,
    ingestion_topic_v1,
)
from fyralis.evidence import RevisionCapability
from fyralis.foundation import SourceInstanceId, SystemClock, TenantId
from fyralis.ingestion import AuthorityAssertionV1, IngestionCoordinator
from tests.app import test_jira_v3_ingestion_capability as jira_pipeline
from tests.app import test_slack_v3_ingestion_capability as slack_pipeline
from tests.deployment.test_database_access_postgres import _disposable_database


def _environment(*, enabled: bool = True) -> dict[str, str]:
    return {
        "FYRALIS_ROLE": RuntimeRole.EVIDENCE_COORDINATOR.value,
        "FYRALIS_RELEASE_VERSION": "0.1.0",
        "FYRALIS_ROLE_ENABLED": "true" if enabled else "false",
        "FYRALIS_SOURCE_INTAKE_ENABLED": "false",
        "FYRALIS_ROUTE_RELEASE_ENABLED": "false",
        "FYRALIS_THINK_ENABLED": "false",
        "FYRALIS_DATABASE_CONNECTIONS_PER_POD": "1",
    }


def _compose(environment: dict[str, str]) -> RoleProcess:
    return runtime.compose_environment_native_evidence_role_process(
        environment,
        clock=SystemClock(),
        shutdown_requested=lambda: True,
        idle_wait=lambda: None,
        readiness=lambda: True,
    )


@pytest.mark.parametrize("enabled,configured", [(False, False), (False, True), (True, False)])
def test_inert_or_unconfigured_role_uses_fail_closed_fallback(
    monkeypatch: pytest.MonkeyPatch, enabled: bool, configured: bool
) -> None:
    monkeypatch.setattr(
        runtime,
        "load_source_onboarding_runtime_config_v1",
        lambda _path: pytest.fail("inert composer loaded source configuration"),
    )
    environment = _environment(enabled=enabled)
    if configured:
        environment["FYRALIS_SOURCE_ONBOARDING_CONFIG"] = "/not-read.json"
    process = _compose(environment)
    assert process.runtime is None
    assert process.settings.role is RuntimeRole.EVIDENCE_COORDINATOR


def _capture_composition(
    monkeypatch: pytest.MonkeyPatch,
    *,
    selected: tuple[str, ...],
    database_url: str = "postgresql://unused/fyralis",
    authority_database_url: str = "postgresql://unused-authority/fyralis",
    tenant_id: str = "tenant-composed-evidence",
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    observed: dict[str, Any] = {}
    arguments: dict[str, dict[str, Any]] = {}
    configured = SimpleNamespace(
        tenant_id=tenant_id,
        github=object() if "github" in selected else None,
        jira=object() if "jira" in selected else None,
        slack_notion=object() if "slack" in selected else None,
        machine_sources=(),
        discord=None,
        telegram=None,
    )
    monkeypatch.setattr(
        runtime, "load_source_onboarding_runtime_config_v1", lambda _path: configured
    )

    def wrap(source: str, factory: Any) -> Any:
        def call(**values: Any) -> Any:
            arguments[source] = values
            return factory(**values)

        return call

    for source in ("github", "jira", "slack"):
        name = f"{source}_v3_ingestion_capability"
        monkeypatch.setattr(runtime, name, wrap(source, getattr(runtime, name)))

    def compose(environment: dict[str, str], **values: Any) -> RoleProcess:
        observed.update(values)
        return RoleProcess(
            settings=load_role_settings(RuntimeRole.EVIDENCE_COORDINATOR, environment)
        )

    monkeypatch.setattr(runtime, "compose_concrete_evidence_coordinator_role_process", compose)
    environment = {
        **_environment(),
        "FYRALIS_SOURCE_ONBOARDING_CONFIG": str(Path("/private/source-onboarding.json")),
        "FYRALIS_DATABASE_URL": database_url,
        "FYRALIS_AUTHORITY_DATABASE_URL": authority_database_url,
        "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS": "kafka.internal:9093",
        "FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL": "SSL",
        "FYRALIS_NORMALIZED_TRANSPORT_CREDENTIAL": "normalized-test-credential",
        "FYRALIS_RAW_TRANSPORT_CREDENTIAL": "raw-test-credential",
    }
    _compose(environment)
    return observed, arguments


@pytest.mark.parametrize(
    "selected", [("github",), ("jira",), ("slack",), ("github", "jira", "slack")]
)
def test_configured_sources_use_real_factories_coordinators_and_native_versions(
    monkeypatch: pytest.MonkeyPatch, selected: tuple[str, ...]
) -> None:
    observed, arguments = _capture_composition(monkeypatch, selected=selected)
    capabilities = observed["capabilities"]
    assert isinstance(capabilities, StaticIngestionCapabilitiesV1)
    assert capabilities.sources == tuple(sorted(selected))
    assert set(arguments) == set(selected)
    versions = {
        "github": "github-normalizer-v1",
        "jira": "jira-normalizer-v1",
        "slack": "slack-governed-v1",
    }
    for source in selected:
        coordinator = arguments[source]["coordinator"]
        assert isinstance(coordinator, IngestionCoordinator)
        assert coordinator._accepted_normalizer_version == versions[source]
        registration = capabilities.evidence_capabilities().resolve(source)
        assert registration.accepted_normalizer_version == versions[source]
        assert callable(registration.authority_loader)
        assert callable(registration.coordinator)
        if source in {"jira", "slack"}:
            assert registration.authority_observer is not None
            assert callable(arguments[source]["authority_connect"])
        if source != "slack":
            assert arguments[source]["producer_versions"] == _versions(source, versions[source])
    assert observed["configuration"].consumer_group_id == "fyralis-native-evidence-v1"
    assert observed["configuration"].cluster_id == "fyralis-native"
    assert observed["database_url"]() == "postgresql://unused/fyralis"
    assert observed["normalized_transport_password"]() == "normalized-test-credential"


def test_config_without_native_evidence_sources_uses_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    observed, arguments = _capture_composition(monkeypatch, selected=())
    assert observed == {}
    assert arguments == {}


@pytest.mark.parametrize("source", ("github", "jira", "slack"))
def test_foreign_tenant_authority_is_rejected_before_any_database_access(
    monkeypatch: pytest.MonkeyPatch, source: str
) -> None:
    observed, _ = _capture_composition(monkeypatch, selected=(source,))
    monkeypatch.setattr(
        psycopg,
        "connect",
        lambda *args, **kwargs: pytest.fail("foreign tenant attempted database access"),
    )
    registration = observed["capabilities"].evidence_capabilities().resolve(source)
    with pytest.raises(PermissionError, match="tenant"):
        registration.authority_loader(
            AuthorityAssertionV1(
                tenant_id=TenantId("tenant-foreign"),
                source_instance_id=SourceInstanceId(f"{source}:foreign"),
                connector_installation_id="foreign-installation",
                installation_generation=3,
                source_type=source,
            )
        )


def test_native_descriptor_registration_reuses_exact_source_and_rejects_type_substitution(
    monkeypatch: pytest.MonkeyPatch, postgres_database_url: str
) -> None:
    _, arguments = _capture_composition(
        monkeypatch,
        selected=("github", "jira", "slack"),
        database_url=postgres_database_url,
        authority_database_url=postgres_database_url,
    )
    for source, values in arguments.items():
        authority = SimpleNamespace(
            installation=SimpleNamespace(
                tenant_id="tenant-composed-evidence",
                source_instance_id=f"{source}:composed",
                source_type=source,
            )
        )
        descriptor = values["descriptor_loader"](authority)
        assert descriptor.source_type == source
        assert descriptor.source_instance_id == f"{source}:composed"
        assert descriptor.tenant_id == "tenant-composed-evidence"
        assert descriptor.revision_capability is RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER
        assert values["descriptor_loader"](authority) == descriptor
        authority.installation.source_type = "jira" if source != "jira" else "slack"
        with pytest.raises(PermissionError, match="descriptor type"):
            values["descriptor_loader"](authority)
        with values["coordinator"]._connect() as connection:
            assert connection.execute("SELECT current_setting('fyralis.tenant_id')").fetchone() == (
                "tenant-composed-evidence",
            )


@pytest.mark.parametrize("source", ("github", "jira", "slack"))
def test_native_composer_requires_explicit_authority_database(
    monkeypatch: pytest.MonkeyPatch, source: str
) -> None:
    monkeypatch.setattr(
        runtime,
        "load_source_onboarding_runtime_config_v1",
        lambda _path: SimpleNamespace(
            github=object() if source == "github" else None,
            jira=object() if source == "jira" else None,
            slack_notion=object() if source == "slack" else None,
            machine_sources=(),
            discord=None,
            telegram=None,
        ),
    )
    with pytest.raises(ValueError, match="FYRALIS_AUTHORITY_DATABASE_URL"):
        _compose({**_environment(), "FYRALIS_SOURCE_ONBOARDING_CONFIG": "/private/config.json"})


@pytest.mark.parametrize("source", ("jira", "slack"))
def test_native_canonical_delivery_and_observer_use_true_split_nonowner_roles(
    monkeypatch: pytest.MonkeyPatch, source: str
) -> None:
    monkeypatch.setenv("FYRALIS_PR1C_ADMIN_URL", os.environ["FYRALIS_TEST_ADMIN_DSN"])
    pipeline = jira_pipeline if source == "jira" else slack_pipeline
    authority = pipeline._authority()
    installation = authority.installation if source == "jira" else authority
    now = pipeline.CAPTURED_AT
    with _disposable_database() as (database_url, roles, passwords):

        def admin_connect() -> psycopg.Connection[tuple[object, ...]]:
            return psycopg.connect(database_url)

        store_type = (
            pipeline.PostgresJiraInstallationAuthorityStore
            if source == "jira"
            else pipeline.PostgresSlackInstallationAuthorityStore
        )
        digest = (
            pipeline.jira_authority_digest_v1
            if source == "jira"
            else pipeline.slack_authority_digest_v1
        )
        PostgresAcquisitionState(admin_connect).register_installation(
            AcquisitionInstallationV1(
                tenant_id=installation.tenant_id,
                source_instance_id=installation.source_instance_id,
                connector_installation_id=installation.connector_installation_id,
                installation_generation=installation.installation_generation,
                source_type=source,
                authority_digest=digest(authority),
                credential_reference=f"secret://synthetic/{source}-split",
                enabled=True,
            ),
            now=now,
        )
        store_type(admin_connect).record(authority, recorded_at=now)
        canonical_url = make_conninfo(
            database_url,
            user=roles["evidence-coordinator"],
            password=passwords["evidence-coordinator"],
        )
        authority_url = make_conninfo(
            database_url,
            user=roles["identity-repair-redrive"],
            password=passwords["identity-repair-redrive"],
        )
        observed, arguments = _capture_composition(
            monkeypatch,
            selected=(source,),
            database_url=canonical_url,
            authority_database_url=authority_url,
            tenant_id=str(installation.tenant_id),
        )
        coordinator = arguments[source]["coordinator"]
        for connect, role in (
            (coordinator._connect, "evidence-coordinator"),
            (arguments[source]["authority_connect"], "identity-repair-redrive"),
        ):
            with connect() as connection:
                assert connection.execute(
                    "SELECT current_user,rolsuper,rolbypassrls "
                    "FROM pg_roles WHERE rolname=current_user"
                ).fetchone() == (roles[role], False, False)
        with coordinator._connect() as connection:
            assert connection.execute(
                "SELECT has_table_privilege(current_user,"
                "'ingestion.scope_authorization_heads','INSERT'),"
                "has_table_privilege(current_user,'evidence.source_descriptors','INSERT')"
            ).fetchone() == (False, False)
        broker = InMemoryRawBroker()
        objects = InMemoryRawObjectStore()
        resource_kind = "jira_project_issues" if source == "jira" else "slack_channel_history"
        resource_id = "project/10001" if source == "jira" else "channel/C-ALLOWED/history"
        fixture = pipeline.FIXTURE
        receipt = capture_raw_page_v3(
            RawCaptureCommandV3(
                tenant_id=installation.tenant_id,
                source_instance_id=installation.source_instance_id,
                connector_installation_id=installation.connector_installation_id,
                installation_generation=installation.installation_generation,
                capture_id="a" * 32,
                captured_at=now,
                ingress_kind=f"{source}_poll",
                resource_kind=resource_kind,
                resource_id=resource_id,
                stream_name=ingestion_topic_v1("raw", source),
            ),
            SimpleNamespace(
                installation_generation=installation.installation_generation,
                resource_kind=resource_kind,
                resource_id=resource_id,
                raw_response=fixture,
                raw_digest=hashlib.sha256(fixture).hexdigest(),
            ),
            objects=objects,
            broker=broker,
        )
        raw = RawDeliveryV1(
            stream_name=receipt.broker_receipt.stream_name,
            partition=0,
            offset=receipt.broker_receipt.offset,
            message=broker.messages[receipt.broker_receipt.offset],
        )
        capabilities = observed["capabilities"]
        outputs = (
            capabilities.raw_normalizers()
            .resolve(raw)
            .normalizer(
                deserialize_raw_capture_message(raw.message),
                fixture,
                raw,
            )
        )
        assert len(outputs) == 1
        normalized = RawDeliveryV1(
            stream_name=outputs[0].stream_name, partition=0, offset=1, message=outputs[0].payload
        )
        for _ in range(2):
            consumer = pipeline._EvidenceConsumer(normalized)
            worker = EvidenceCoordinatorWorker(
                consumer=consumer,
                registry=capabilities.evidence_capabilities(),
                non_evidence_store=PostgresPipelineDeliveryStore(
                    coordinator._connect, clock=lambda: now
                ),
                cluster_id="native-split-roles",
            )
            outcome = worker.process_one()
            assert outcome is not None and outcome.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
            assert len(consumer.commits) == 1
        with admin_connect() as connection:
            for table in (
                "evidence.items",
                "evidence.source_descriptors",
                "ingestion.item_lifecycle_heads",
                "ingestion.grounding_readiness_work",
            ):
                assert connection.execute(
                    f"SELECT count(*) FROM {table} WHERE tenant_id=%s AND source_instance_id=%s",
                    (installation.tenant_id, installation.source_instance_id),
                ).fetchone() == (1,)


@pytest.mark.parametrize("source", ("github", "jira", "slack"))
@pytest.mark.parametrize("head,denied", [(2, True), (1, False), (None, False), (0, False)])
def test_only_proven_superseded_native_generation_is_terminally_denied(
    monkeypatch, source, head, denied
):
    from unittest.mock import MagicMock

    # Exercise the actual source capability and composition closure, replacing DB I/O only.
    observed, _ = _capture_composition(monkeypatch, selected=(source,))
    connection = MagicMock()
    connection.__enter__.return_value = connection
    connection.info.transaction_status.name = "IDLE"
    connection.execute.return_value.fetchone.return_value = None if head is None else (head,)
    monkeypatch.setattr(runtime.psycopg, "connect", lambda *a, **k: connection)
    registration = observed["capabilities"].evidence_capabilities().resolve(source)
    error = RuntimeError("typed loader must still resolve current/missing/future authority")
    store_type = getattr(
        runtime,
        "Postgres" + source.title().replace("Github", "GitHub") + "InstallationAuthorityStore",
    )

    def typed_loader(*args):
        raise error

    monkeypatch.setattr(store_type, "load", typed_loader)
    assertion = AuthorityAssertionV1(
        tenant_id=TenantId("tenant-composed-evidence"),
        source_instance_id=SourceInstanceId(f"{source}:composed"),
        connector_installation_id="exact-installation",
        installation_generation=1,
        source_type=source,
    )
    if denied:
        with pytest.raises(PermissionError, match="superseded"):
            registration.authority_loader(assertion)
    else:
        with pytest.raises(RuntimeError, match="typed loader"):
            registration.authority_loader(assertion)
    query_call = connection.execute.call_args_list[-1]
    assert query_call.args[1] == (
        assertion.tenant_id,
        assertion.source_instance_id,
        assertion.connector_installation_id,
        source,
    )
