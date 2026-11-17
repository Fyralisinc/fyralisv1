"""One native nonowner Notion document core; no models or live provider mutation."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from psycopg.conninfo import make_conninfo
from pydantic import SecretStr

from fyralis.app.commands import RuntimeRole
from fyralis.app.document_route_runtime_environment import (
    compose_environment_document_routes_role_process,
)
from fyralis.app.ingestion_runtime import PostgresConnectionFactoryV1
from fyralis.app.notion_aggregate_composition import build_persisted_notion_aggregate_capability
from fyralis.app.notion_aggregate_worker import (
    NotionAggregateWorker,
    PostgresNotionAcquisitionInstallationLoader,
)
from fyralis.app.notion_ingestion_service_authorization import (
    NotionIngestionServiceAuthorizationIssuerV1,
)
from fyralis.app.notion_installation_authority import PostgresNotionInstallationAuthorityStore
from fyralis.app.notion_single_operator_authorization import (
    NotionSingleOperatorAuthorizationUnavailable,
    PostgresNotionSingleOperatorAuthorizationStore,
)
from fyralis.app.source_activation_notion import NotionActivationBindingProviderV1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding import write_private_contract
from fyralis.app.source_onboarding_runtime import SourceOnboardingRuntimeConfigV1
from fyralis.app.source_onboarding_slack_notion_runtime import notion_runtime_generation_v1
from fyralis.app.worker import ProbeKind
from fyralis.connectors import normalize_document
from fyralis.connectors.http import (
    EnvironmentSecretReferenceV1,
    SourceHttpLimitsV1,
    SourceRuntimeCredentialV1,
)
from fyralis.connectors.notion import (
    NotionInstallationConfigV1,
    NotionTrialLimitsV1,
    NotionTrustedPageV1,
)
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawDeliveryV1,
)
from fyralis.evidence import (
    DocumentEntitlement,
    DocumentRevisionConflict,
    EntitlementCapability,
    EvidenceLedger,
)
from fyralis.foundation import AccessLabel, EvidenceId, FrozenClock, TenantId
from fyralis.ingestion import AuthorityAssertionV1
from fyralis.objects import EvidenceNotAccessible
from tests.app.test_local_role_entrypoint import _environment
from tests.app.test_notion_v3_page_ingestion import _AggregateConsumer
from tests.app.test_source_onboarding_slack_notion_runtime import configuration
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_database_access_postgres import _disposable_database
from tests.evidence.test_document_store import _first_blocks, _ledger, _occurrence

FIXTURES = Path(__file__).parents[1] / "connectors/fixtures/notion/trial_v1"
NOW = datetime(2026, 11, 15, tzinfo=UTC)


def responses(*, changed=False):
    result = []
    for name in (
        "me.json",
        "page.json",
        "blocks_page_1.json",
        "blocks_page_2.json",
        "nested_blocks.json",
        "page.json",
    ):
        raw = (FIXTURES / name).read_bytes()
        if name == "page.json":
            payload = json.loads(raw)
            payload["request_id"] = str(uuid4())
            payload["last_edited_time"] = (NOW + timedelta(minutes=1)).isoformat()
            raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        if changed and name == "blocks_page_1.json":
            raw = raw.replace(b"Hello caf", b"Changed caf")
        result.append((200, {}, raw))
    return result


def test_managed_notion_g0_native_approval_custody_document_policy_and_successor(
    monkeypatch, tmp_path
):
    with _disposable_database() as (database, roles, passwords):
        tenant = TenantId("tenant-notion-g0")

        def factory(role):
            return PostgresConnectionFactoryV1(
                lambda: make_conninfo(database, user=roles[role], password=passwords[role]),
                10,
                tenant_id=tenant,
            )

        source = factory("source-runtime")
        aggregate = factory("notion-aggregate")
        read = factory("notion-aggregate")
        route = factory("document-projection")
        for role, connect in (
            ("source-runtime", source),
            ("notion-aggregate", aggregate),
            ("document-projection", route),
        ):
            with connect() as connection:
                assert connection.execute(
                    "SELECT current_user,current_setting('fyralis.tenant_id')"
                ).fetchone() == (roles[role], tenant)
        for connect in (aggregate, route):
            with connect() as connection:
                for table in ("identity_reference_support", "contextual_binding_support"):
                    assert connection.execute(
                        "SELECT has_table_privilege(current_user,%s,'SELECT'),"
                        "has_table_privilege(current_user,%s,'INSERT')",
                        (f"objects.{table}", f"objects.{table}"),
                    ).fetchone() == (True, False)
        store = PostgresSourceConnectionStoreV1(source, tenant_id=tenant)
        connector = "notion-g0"
        instance = "notion:g0"
        workspace = "notion-workspace-synthetic"

        def approve(generation, *, predecessor=None, before_authorization=None):
            lifecycle = (
                SourceConnectionLifecycleV1(
                    connector_installation_id=connector,
                    installation_generation=generation,
                    canary_item_limit=10,
                    commit_transition=store.commit_transition,
                )
                if predecessor is None
                else store.start_successor(
                    connector_installation_id=connector, predecessor_generation=predecessor
                )
            )
            if before_authorization is not None:
                before_authorization()
            lifecycle.record_authorization_ready(
                installation_generation=generation,
                secret_reference=SourceSecretReferenceV1(
                    secret_id="secret://synthetic/notion/token"
                ),
            )
            lifecycle.record_authority_verified(
                installation_generation=generation, authority_reference=workspace
            )
            lifecycle.record_scope_selected(
                installation_generation=generation, scope_ids=("page-root",)
            )
            lifecycle.record_bounded_canary_passed(installation_generation=generation, item_count=1)
            lifecycle.record_ready(installation_generation=generation)
            lifecycle.activate(installation_generation=generation)
            return lifecycle

        approve(1)
        moment = [NOW]
        objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()

        def artifact(generation, labels=frozenset()):
            return NotionInstallationConfigV1(
                tenant_id=tenant,
                source_instance_id=instance,
                connector_installation_id=connector,
                installation_generation=generation,
                enabled=True,
                base_url="https://api.notion.com",
                expected_workspace_identity=workspace,
                credential_reference=EnvironmentSecretReferenceV1(variable_name="NOTION_TOKEN"),
                allowed_page_ids=frozenset({"page-root"}),
                selected_pages=(
                    NotionTrustedPageV1(
                        page_id="page-root",
                        display_name="Root",
                        access=AccessLabel(tenant_id=tenant, required_compartments=labels),
                    ),
                ),
                notion_version="2022-06-28",
                http_limits=SourceHttpLimitsV1(),
                limits=NotionTrialLimitsV1(page_size=2, max_pages=10),
            )

        def provider(config, origin, *, issuer=True):
            return NotionActivationBindingProviderV1(
                state=PostgresAcquisitionState(source),
                authorities=PostgresNotionInstallationAuthorityStore(source),
                record_ingestion_authorization=NotionIngestionServiceAuthorizationIssuerV1(
                    source
                ).issue
                if issuer
                else None,
                load_enabled=lambda: config,
                load_lifecycle=lambda a: store.load(
                    connector_installation_id=connector,
                    installation_generation=a.installation_generation,
                ),
                resolve_credential=lambda: SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
                credential_reference="secret://synthetic/notion/token",
                objects=objects,
                broker=broker,
                owner_id="notion-g0",
                now=lambda: moment[0],
                provider_free_base_url=origin,
            )

        clock = FrozenClock(NOW + timedelta(hours=1))

        def capability():
            return build_persisted_notion_aggregate_capability(
                aggregate, objects=objects, clock=clock
            )

        def trigger(receipt, cap=None):
            r = receipt.broker_receipt
            consumer = _AggregateConsumer(
                RawDeliveryV1(
                    stream_name=r.stream_name,
                    partition=r.partition,
                    offset=r.offset,
                    message=broker.messages[r.offset],
                )
            )
            worker = NotionAggregateWorker(
                consumer,
                PostgresNotionAcquisitionInstallationLoader(aggregate),
                cap or capability(),
            )
            result = worker.process_one()
            assert result is not None and len(consumer.commits) == 1
            return result

        def capture(config, origin):
            binding = provider(config, origin)()[0]
            worker = binding.runner.worker
            start = moment[0]
            for step in range(4):
                result = worker.process_one(now=start + timedelta(microseconds=step))
                assert result is not None
            result = worker.process_one(now=start + timedelta(minutes=5))
            assert result is not None
            return result.receipt

        def policy(generation):
            authority = PostgresNotionInstallationAuthorityStore(aggregate).load_pages(
                AuthorityAssertionV1(
                    tenant_id=tenant,
                    source_instance_id=instance,
                    connector_installation_id=connector,
                    installation_generation=generation,
                    source_type="notion",
                )
            )
            return PostgresNotionSingleOperatorAuthorizationStore(aggregate).load_page(
                authority, "page-root"
            )

        ledger = EvidenceLedger(read, clock=clock)
        outbox = EvidenceLedger(route, clock=clock)
        with mock_source(responses() + responses() + responses(changed=True) + responses()) as (
            origin,
            requests,
        ):
            config = artifact(1)
            with pytest.raises(Exception, match="issuer is not configured"):
                provider(config, origin, issuer=False)()
            with pytest.raises(
                NotionSingleOperatorAuthorizationUnavailable, match="no current operator"
            ):
                policy(1)
            assert requests == []
            # The grant is reviewed first; the real provider revision then advances after it.
            # Closing observation must come from verified custody, never the worker wall clock.
            provider(config, origin)()
            moment[0] = NOW + timedelta(minutes=2)
            receipt = capture(config, origin)
            # Verified approval issuance is idempotent and uses exact reviewed empty access.
            entitlement, principal = policy(1)
            assert principal.compartments == frozenset()
            provider(config, origin)()
            assert policy(1) == (entitlement, principal)
            cap = capability()
            with monkeypatch.context() as patch:
                patch.setattr(
                    cap.pages.projection._evidence,
                    "append_document_entitlement",
                    lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("before-entitlement")),
                )
                with pytest.raises(RuntimeError, match="before-entitlement"):
                    trigger(receipt, cap)
            with aggregate() as connection:
                ids = tuple(
                    EvidenceId(row[0])
                    for row in connection.execute(
                        "SELECT evidence_id FROM evidence.items WHERE tenant_id=%s", (tenant,)
                    ).fetchall()
                )
            assert ids and all(ledger.get(tenant, key, principal) is None for key in ids)
            assert (
                outbox.claim_document_outbox(
                    tenant, "notion-g0", 10, clock.now() + timedelta(minutes=1)
                )
                == ()
            )
            cap = capability()
            with monkeypatch.context() as patch:
                patch.setattr(
                    cap.pages.projection._objects,
                    "bind",
                    lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("before-binding")),
                )
                with pytest.raises(RuntimeError, match="before-binding"):
                    trigger(receipt, cap)
            assert all(ledger.get(tenant, key, principal) is None for key in ids)
            assert (
                outbox.claim_document_outbox(
                    tenant, "notion-g0", 10, clock.now() + timedelta(minutes=1)
                )
                == ()
            )
            assert trigger(receipt).projection_count == 1
            assert all(ledger.get(tenant, key, principal) is not None for key in ids)
            with aggregate() as connection:
                observed = connection.execute(
                    "SELECT last_observed_at FROM evidence.document_entitlement_heads "
                    "WHERE tenant_id=%s AND source_instance_id=%s",
                    (tenant, instance),
                ).fetchone()
            assert observed == (NOW + timedelta(minutes=7),)
            assert entitlement.observed_at == NOW  # Immutable issuance time is preserved.

            manifest = ledger.document_manifest(
                tenant, instance, "notion:page:page-root", principal
            )
            assert manifest is not None and {s.evidence_id for s in manifest.sections} == set(ids)
            assert trigger(receipt).projection_count == 1
            # A claimed document cannot release after an intervening source pause.
            claims = outbox.claim_document_outbox(
                tenant, "notion-g0", 10, clock.now() + timedelta(minutes=1)
            )
            assert len(claims) == 1
            current = store.load(connector_installation_id=connector, installation_generation=1)
            current.pause(installation_generation=1)
            with pytest.raises(NotionSingleOperatorAuthorizationUnavailable):
                trigger(receipt)

            assert all(ledger.get(tenant, key, principal) is None for key in ids)
            with pytest.raises(Exception, match="source authority changed"):
                outbox.acknowledge_document_outbox(tenant, claims[0].event_id, "notion-g0")
            current.disconnect(installation_generation=1)

            def setup_denies():
                assert all(ledger.get(tenant, key, principal) is None for key in ids)
                assert (
                    outbox.claim_document_outbox(
                        tenant, "setup-denied", 10, clock.now() + timedelta(minutes=1)
                    )
                    == ()
                )

            approve(2, predecessor=1, before_authorization=setup_denies)
            moment[0] = NOW + timedelta(minutes=7)
            # Exact same provider content is reattested under narrower reviewed classification.
            narrowed = artifact(2, frozenset({"team:product"}))
            receipt2 = capture(narrowed, origin)
            assert trigger(receipt2).projection_count == 1
            _, current_principal = policy(2)
            assert current_principal.compartments == frozenset({"team:product"})
            assert all(ledger.get(tenant, key, principal) is None for key in ids)
            assert all(ledger.get(tenant, key, current_principal) is not None for key in ids)
            with aggregate() as connection:
                assert connection.execute(
                    "SELECT evidence_id FROM evidence.items "
                    "WHERE tenant_id=%s ORDER BY evidence_id",
                    (tenant,),
                ).fetchall() == [(key,) for key in sorted(ids)]
                assert connection.execute(
                    "SELECT count(*) FROM evidence.document_revisions WHERE tenant_id=%s", (tenant,)
                ).fetchone() == (1,)
            # Newer explicit revocation survives ordinary same-generation complete replay.
            EvidenceLedger(aggregate, clock=clock).append_document_entitlement(
                tenant,
                instance,
                "notion:page:page-root",
                DocumentEntitlement(
                    capability=EntitlementCapability.UNAVAILABLE,
                    observed_at=NOW + timedelta(minutes=13),
                    source_acl_version="explicit-revocation",
                ),
                "notion-g0-revoke",
            )
            with pytest.raises(EvidenceNotAccessible):
                trigger(receipt2)
            assert all(ledger.get(tenant, key, current_principal) is None for key in ids)
            assert (
                outbox.claim_document_outbox(
                    tenant, "notion-g0", 10, clock.now() + timedelta(minutes=1)
                )
                == ()
            )
            # An actual changed HTTP body at the same provider revision remains a conflict.
            store.load(connector_installation_id=connector, installation_generation=2).disconnect(
                installation_generation=2
            )
            approve(3, predecessor=2)
            moment[0] = NOW + timedelta(minutes=14)
            changed_receipt = capture(artifact(3, frozenset({"team:product"})), origin)
            with pytest.raises(DocumentRevisionConflict, match="immutable semantic content"):
                trigger(changed_receipt)
            assert all(ledger.get(tenant, key, current_principal) is None for key in ids)
            # Explicit reviewed successor plus unchanged real body corrects through the same owner.
            store.load(connector_installation_id=connector, installation_generation=3).disconnect(
                installation_generation=3
            )
            approve(4, predecessor=3)
            moment[0] = NOW + timedelta(minutes=16)
            corrected_receipt = capture(artifact(4, frozenset({"team:product"})), origin)
            assert trigger(corrected_receipt).projection_count == 1
            _, corrected_principal = policy(4)
            assert all(ledger.get(tenant, key, corrected_principal) is not None for key in ids)
            # The managed handoff must not publish another legacy/unconfigured source.
            peer = _ledger(aggregate, NOW, tenant)
            peer.append_document_revision(
                normalize_document(_occurrence(tenant, _first_blocks(), revision="r1")),
                "unconfigured-peer",
            )
            runtime = configuration(tmp_path).model_copy(
                update={
                    "installation_generation": 1,
                    "expected_notion_workspace_id": workspace,
                }
            )
            runtime_path = tmp_path / "onboarding.json"
            write_private_contract(
                runtime_path,
                SourceOnboardingRuntimeConfigV1(
                    tenant_id=tenant,
                    origin="https://onboarding.invalid",
                    slack_notion=runtime,
                ),
            )
            for generation in (1, 4):
                selected = notion_runtime_generation_v1(runtime, generation)
                value = artifact(
                    generation, frozenset({"team:product"}) if generation == 4 else frozenset()
                )
                write_private_contract(
                    selected.activation_directory / "notion-installation.json", value
                )
                write_private_contract(
                    selected.disabled_configuration_directory / "notion-installation.json",
                    value.model_copy(update={"enabled": False}),
                )
            environment = {
                **_environment(RuntimeRole.EVIDENCE_COORDINATOR),
                "FYRALIS_DATABASE_URL": make_conninfo(
                    database,
                    user=roles["document-projection"],
                    password=passwords["document-projection"],
                ),
                "FYRALIS_SOURCE_ONBOARDING_CONFIG": str(runtime_path),
                "FYRALIS_DOCUMENT_ROUTES_OWNER_ID": "native-g3",
            }

            def managed_routes():
                return compose_environment_document_routes_role_process(
                    environment,
                    clock=FrozenClock(NOW + timedelta(hours=2)),
                    shutdown_requested=lambda: False,
                    idle_wait=lambda: None,
                    readiness=lambda: True,
                )

            current = store.load(connector_installation_id=connector, installation_generation=4)
            current.pause(installation_generation=4)
            process = managed_routes()
            assert process.probe(ProbeKind.READY).ok
            assert process.runtime.process_one() is None
            # A restart does not resurrect a paused artifact or touch the peer's outbox.
            assert managed_routes().runtime.process_one() is None
            current.resume_to_ready(installation_generation=4)
            current.activate(installation_generation=4)
            released = process.runtime.process_one()
            assert len(released) == 1
            assert released[0].source_instance_id == instance
            assert managed_routes().runtime.process_one() is None
            with route() as connection:
                assert connection.execute(
                    "SELECT count(*) FROM evidence.route_outbox WHERE tenant_id=%s", (tenant,)
                ).fetchone() == (len(ids),)
                assert connection.execute(
                    "SELECT status,attempts FROM evidence.document_route_outbox "
                    "WHERE tenant_id=%s AND source_instance_id='docs'",
                    (tenant,),
                ).fetchone() == ("pending", 0)
            assert len(requests) == 24
