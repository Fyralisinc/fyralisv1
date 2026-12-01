"""G0 Gmail: actual nonowner composition/current read and durable document handoff."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from fyralis.app import source_document_projection_runtime_environment as module
from fyralis.app.commands import RuntimeRole
from fyralis.app.database_access import (
    apply_database_access_policy,
    bind_tenant_session,
    inspect_database_access_policy,
)
from fyralis.app.document_projection_worker import DocumentProjectionWorkerV1
from fyralis.app.document_route_runtime_environment import (
    compose_environment_document_routes_role_process,
)
from fyralis.app.evidence_coordinator import PostgresPipelineDeliveryStore
from fyralis.app.google_gmail_current_authority import (
    gmail_native_authority_reference_v1,
    google_gmail_runtime_generation_v1,
    load_current_gmail_configuration_v1,
)
from fyralis.app.google_workspace_ingestion_capability import gmail_raw_normalizer_registration_v1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding import write_private_contract
from fyralis.app.source_onboarding_google_gmail_runtime import (
    GoogleGmailSourceOnboardingRuntimeConfigV1,
)
from fyralis.connectors.document_projection import document_projection_output_v1
from fyralis.connectors.gmail import (
    GmailAuthorizationModeV1,
    GmailMailboxMutationV1,
    GmailMailboxV1,
    PostgresGmailMailboxState,
    adapt_gmail_message_v1,
    gmail_authority_digest_v1,
    normalize_gmail_message_bundle_v1,
)
from fyralis.connectors.gmail.lifecycle import gmail_acquisition_installation_v1
from fyralis.connectors.google_workspace.dwd import GoogleWorkspaceDwdKeyReferenceV1
from fyralis.connectors.runtime import (
    KafkaRuntimeConfig,
    PostgresAcquisitionState,
    RawCaptureMessageV2,
    RawDeliveryV1,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId, TenantId
from fyralis.ingestion import ProducerVersionsV1
from tests.app.test_local_role_entrypoint import _environment
from tests.connectors.test_document_source_replay import _case
from tests.connectors.test_google_workspace_dwd import authority
from tests.deployment.test_database_access_postgres import _disposable_database

NOW = datetime(2026, 11, 16, tzinfo=UTC)


@pytest.mark.postgres
def test_gmail_native_document_owner_current_read_routes_successor_restart(tmp_path, monkeypatch):
    base, raw, message, _replay = _case("gmail")
    other = GmailMailboxV1(
        email_address="other@example.invalid", owner_principal_id="fixture-other"
    )
    base = base.model_copy(
        update={
            "authorization_mode": GmailAuthorizationModeV1.DOMAIN_WIDE_DELEGATION,
            "selected_mailboxes": tuple(
                sorted((*base.selected_mailboxes, other), key=lambda m: m.email_address)
            ),
        }
    )
    tenant, clock = TenantId(base.tenant_id), FrozenClock(NOW)
    keyref = "secret://kubernetes/fyralis/google-workspace/service-account.json"
    delegated = authority(
        tenant_id=tenant,
        workspace_domain="example.invalid",
        allowed_subjects=tuple(m.email_address for m in base.selected_mailboxes),
        key_reference=GoogleWorkspaceDwdKeyReferenceV1(secret_id=keyref),
    )
    settings = GoogleGmailSourceOnboardingRuntimeConfigV1(
        authority=delegated,
        gmail=base.model_copy(update={"enabled": False}),
        directory_customer_id="C-fixture",
        administrator_subject="operator@example.invalid",
        canary_item_limit=2,
        secret_namespace="fyralis",
        secret_name="google-workspace",
        secret_mount_root=tmp_path / "key",
        disabled_configuration_path=tmp_path / "reviewed.json",
        activation_directory=tmp_path / "active",
    )
    from fyralis.connectors.google_calendar import GoogleCalendarAuthorizationModeV1
    from tests.app.test_source_onboarding_google_workspace_services import _calendar_configuration

    calendar_template = _calendar_configuration("https://www.googleapis.com").model_copy(
        update={
            "tenant_id": tenant,
            "enabled": False,
            "authorization_mode": GoogleCalendarAuthorizationModeV1.DOMAIN_WIDE_DELEGATION,
        }
    )
    runtime = SimpleNamespace(
        tenant_id=tenant,
        slack_notion=None,
        machine_sources=(),
        google_workspace=SimpleNamespace(
            gmail=settings,
            calendar=calendar_template,
            calendar_disabled_configuration_path=tmp_path / "calendar-reviewed.json",
            calendar_activation_directory=tmp_path / "calendar",
            drive_activation_directory=tmp_path / "drive",
        ),
    )
    monkeypatch.setattr(module, "load_source_onboarding_runtime_config_v1", lambda p: runtime)
    from fyralis.app import document_route_runtime_environment as routes_module

    monkeypatch.setattr(
        routes_module, "load_source_onboarding_runtime_config_v1", lambda p: runtime
    )
    # Replace only Kafka transport construction; the actual environment factory owns DB/authority.
    monkeypatch.setattr(
        module,
        "compose_concrete_document_projection_role_process",
        lambda environment, **kwargs: kwargs["capabilities"],
    )
    monkeypatch.setattr(
        module,
        "_kafka_configuration",
        lambda env: KafkaRuntimeConfig(
            bootstrap_servers="fixture.invalid:9093", client_id="g0", security_protocol="SSL"
        ),
    )
    with _disposable_database() as (dsn, roles, passwords):

        def factory(role):
            def connect():
                connection = psycopg.connect(dsn, user=roles[role], password=passwords[role])
                bind_tenant_session(connection, tenant)
                return connection

            return connect

        source, canonical = (factory(role) for role in ("source-runtime", "document-projection"))
        store = PostgresSourceConnectionStoreV1(source, tenant_id=tenant)
        ledger = EvidenceLedger(canonical, clock=clock)
        canonical_dsn = make_conninfo(
            dsn, user=roles["document-projection"], password=passwords["document-projection"]
        )
        environment = {
            **_environment(RuntimeRole.EVIDENCE_COORDINATOR),
            "FYRALIS_DATABASE_URL": canonical_dsn,
            "FYRALIS_SOURCE_ONBOARDING_CONFIG": "/protected/onboarding.json",
            "FYRALIS_DOCUMENT_ROUTES_OWNER_ID": "g0-native",
            "FYRALIS_KAFKA_CLUSTER_ID": "g0-normalized",
        }

        def compose():
            return module.compose_environment_source_document_projection_role_process(
                environment,
                clock=clock,
                shutdown_requested=lambda: False,
                idle_wait=lambda: None,
                readiness=lambda: True,
            )

        def approve(generation, selected, predecessor=None):
            configured = google_gmail_runtime_generation_v1(settings, generation)
            value = configured.gmail.model_copy(
                update={"selected_mailboxes": selected, "enabled": True}
            )
            lifecycle = (
                SourceConnectionLifecycleV1(
                    connector_installation_id=base.connector_installation_id,
                    installation_generation=generation,
                    canary_item_limit=2,
                    commit_transition=store.commit_transition,
                )
                if predecessor is None
                else store.start_successor(
                    connector_installation_id=base.connector_installation_id,
                    predecessor_generation=predecessor,
                )
            )
            write_private_contract(
                configured.disabled_configuration_path, value.model_copy(update={"enabled": False})
            )
            write_private_contract(
                configured.activation_directory / "gmail-installation.json", value
            )
            lifecycle.record_authorization_ready(
                installation_generation=generation,
                secret_reference=SourceSecretReferenceV1(secret_id=keyref),
            )
            lifecycle.record_authority_verified(
                installation_generation=generation,
                authority_reference=gmail_native_authority_reference_v1(configured),
            )
            lifecycle.record_scope_selected(
                installation_generation=generation,
                scope_ids=tuple(m.email_address for m in selected),
            )
            lifecycle.record_bounded_canary_passed(installation_generation=generation, item_count=1)
            lifecycle.record_ready(installation_generation=generation)
            lifecycle.activate(installation_generation=generation)
            PostgresAcquisitionState(source).register_installation(
                gmail_acquisition_installation_v1(value), now=NOW
            )
            return lifecycle, value

        lifecycle, current = approve(3, base.selected_mailboxes)
        capabilities = compose()
        assert capabilities.sources == ("gmail", "google_calendar")

        def principal(config):
            return PrincipalContext(
                tenant_id=tenant,
                principal_id=PrincipalId("gmail-grounding:" + gmail_authority_digest_v1(config)),
                policy_version=1,
            )

        versions = ProducerVersionsV1(
            connector_version="gmail-native-v1",
            parser_version="gmail-parser-v1",
            normalizer_version="gmail-document-v1",
        )
        commits = []

        def normalize(config, generation=3, mailbox="operator@example.invalid", offset=1):
            payload = json.loads(raw)
            payload.update(installation_generation=generation, mailbox_address=mailbox)
            body = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
            custody = RawCaptureMessageV2.model_validate_json(
                message.model_copy(
                    update={
                        "installation_generation": generation,
                        "capture_id": str(generation) * 32,
                        "resource_id": mailbox + ":message-003",
                        "object_content_digest": hashlib.sha256(body).hexdigest(),
                        "object_content_length": len(body),
                    }
                ).model_dump_json()
            )
            dossier = normalize_gmail_message_bundle_v1(body)
            PostgresGmailMailboxState(source).apply(
                config,
                GmailMailboxMutationV1(
                    mailbox_address=mailbox,
                    message_id=dossier.message_id,
                    thread_id=dossier.thread_id,
                    history_id=dossier.history_id,
                    basis="full_hydration",
                    lifecycle_state="active",
                    label_ids=dossier.label_ids,
                    custody_digest=hashlib.sha256(body).hexdigest(),
                ),
                observed_at=NOW,
            )
            registration = gmail_raw_normalizer_registration_v1(
                load_configuration=lambda: load_current_gmail_configuration_v1(
                    settings, store=store, tenant_id=tenant
                ),
                producer_versions=versions,
                legacy_normalized_at=clock.now,
            )
            delivery = RawDeliveryV1(
                stream_name=custody.stream_name,
                partition=0,
                offset=offset,
                message=custody.model_dump_json().encode(),
            )
            return registration.normalizer(custody, body, delivery)[0]

        output = normalize(current)

        def publish(output, registry=capabilities):
            class Consumer:
                def poll(self):
                    return RawDeliveryV1(
                        stream_name=output.stream_name,
                        partition=0,
                        offset=1,
                        message=output.payload,
                    )

                def commit_durable(self, receipt):
                    commits.append(receipt)

            return DocumentProjectionWorkerV1(
                consumer=Consumer(), registry=registry.document_projections()
            ).process_one()

        def ids(config):
            with canonical() as connection:
                return tuple(
                    row[0]
                    for row in connection.execute(
                        "SELECT section.evidence_id FROM "
                        "evidence.document_revision_sections section "
                        "JOIN evidence.document_revision_attributes attribute "
                        "USING(tenant_id,source_instance_id,document_key,revision_key) WHERE "
                        "section.tenant_id=%s AND "
                        "attribute.attribute_key='gmail_installation_generation' AND "
                        "attribute.attribute_value=%s",
                        (tenant, str(config.installation_generation)),
                    )
                )

        assert publish(output).retrieval_ready
        original = ids(current)
        who = principal(current)
        assert original and all(ledger.get(tenant, key, who) is not None for key in original)
        assert ledger.visible_ids(tenant, original, who) == frozenset(original)
        assert len(ledger.get_many(tenant, original, who)) == len(original)
        assert not ledger.get_many(
            tenant, original, who.model_copy(update={"principal_id": PrincipalId("unapproved")})
        )
        # A self-consistent source body cannot borrow a current header/digest to write foreign work.
        for fault in (
            "tenant",
            "source",
            "connector",
            "generation",
            "mailbox",
            "principal",
            "groups",
            "native-stamp",
        ):
            changes = {
                "tenant": {"tenant_id": "tenant-foreign"},
                "source": {"source_instance_id": "gmail:foreign"},
                "connector": {"connector_installation_id": "foreign"},
                "generation": {"installation_generation": 4},
                "mailbox": {
                    "selected_mailboxes": (
                        GmailMailboxV1(
                            email_address="outside@example.invalid",
                            owner_principal_id="fixture-outside",
                        ),
                    )
                },
            }.get(fault, {})
            foreign = current.model_copy(update=changes)
            body = json.loads(raw)
            body.update(
                installation_generation=foreign.installation_generation,
                mailbox_address="outside@example.invalid"
                if fault == "mailbox"
                else "operator@example.invalid",
            )
            adaptation = adapt_gmail_message_v1(
                normalize_gmail_message_bundle_v1(json.dumps(body).encode()),
                foreign,
                revision_order=1,
            )
            digest = gmail_authority_digest_v1(current)
            attributes = dict(adaptation.occurrence.attributes)
            attributes["gmail_authority_digest"] = digest
            if fault == "native-stamp":
                attributes["gmail_native_authority_reference"] = "google-dwd-gmail:" + "0" * 64
            grounding = "unapproved" if fault == "principal" else "gmail-grounding:" + digest
            forged = adaptation.model_copy(
                update={
                    "authority_digest": digest,
                    "grounding_principal_id": grounding,
                    "occurrence": adaptation.occurrence.model_copy(
                        update={
                            "attributes": tuple(sorted(attributes.items())),
                            "entitlement": adaptation.occurrence.entitlement.model_copy(
                                update={
                                    "allowed_principal_ids": (grounding,),
                                    "source_acl_version": "gmail-grounding-only-v1:" + digest,
                                    "allowed_group_ids": ("unapproved",)
                                    if fault == "groups"
                                    else (),
                                }
                            ),
                        }
                    ),
                }
            )
            forged = type(forged).model_validate_json(forged.model_dump_json())
            malformed = document_projection_output_v1(
                source="gmail",
                projection_contract="gmail.message.document.v1",
                adaptation=forged,
                message=message,
                delivery=RawDeliveryV1(
                    stream_name=message.stream_name,
                    partition=0,
                    offset=1,
                    message=message.model_dump_json().encode(),
                ),
                producer_versions=versions,
                normalized_at=NOW,
            )
            with canonical() as connection:
                before = connection.execute(
                    "SELECT (SELECT count(*) FROM objects.objects),(SELECT count(*) FROM "
                    "evidence.items)"
                ).fetchone()
            with pytest.raises(
                ValueError,
                match="canonical-owner metadata"
                if fault == "native-stamp"
                else "Gmail projection payload differs",
            ):
                publish(malformed)

            with canonical() as connection:
                assert (
                    before
                    == connection.execute(
                        "SELECT (SELECT count(*) FROM objects.objects),(SELECT count(*) FROM "
                        "evidence.items)"
                    ).fetchone()
                )
        # Exact native DWD-reference mismatch is denied by SQL before any restored fixture state.
        from psycopg import sql

        with psycopg.connect(dsn) as admin:
            bind_tenant_session(admin, tenant)
            with admin.transaction(force_rollback=True):
                admin.execute(
                    "UPDATE connector_runtime.source_connection_snapshots SET "
                    "snapshot=jsonb_set(snapshot,'{authority_reference}',to_jsonb(%s::text)) "
                    "WHERE tenant_id=%s AND connector_installation_id=%s AND "
                    "installation_generation=3",
                    ("google-dwd-gmail:" + "0" * 64, tenant, base.connector_installation_id),
                )
                admin.execute(
                    sql.SQL("SET LOCAL ROLE {}").format(
                        sql.Identifier(roles["document-projection"])
                    )
                )
                assert admin.execute("SELECT current_user").fetchone() == (
                    roles["document-projection"],
                )
                assert admin.execute(
                    "SELECT evidence.current_native_source_authority_valid(%s,%s)",
                    (tenant, original[0]),
                ).fetchone() == (False,)
        from fyralis.app.google_gmail_current_authority import (
            GmailStructuralEvidenceReaderV1,
            gmail_document_native_reference_v1,
        )

        structural = GmailStructuralEvidenceReaderV1(
            canonical,
            EvidenceLedger(canonical, clock=clock),
            lambda: load_current_gmail_configuration_v1(settings, store=store, tenant_id=tenant),
            lambda cfg: gmail_document_native_reference_v1(settings, cfg, canonical),
        )
        assert (
            structural.get(
                tenant,
                original[0],
                who.model_copy(update={"principal_id": PrincipalId("unapproved")}),
            )
            is None
        )

        # Isolated admin fault injection removes the native row, never a runtime owner bypass.
        with psycopg.connect(dsn) as admin:
            admin.execute(
                "DELETE FROM connector_runtime.ingestion_installations WHERE tenant_id=%s "
                "AND source_instance_id=%s",
                (tenant, base.source_instance_id),
            )
        assert all(ledger.get(tenant, key, who) is None for key in original)
        PostgresAcquisitionState(source).register_installation(
            gmail_acquisition_installation_v1(current), now=NOW
        )
        assert all(ledger.get(tenant, key, who) is not None for key in original)
        route_process = compose_environment_document_routes_role_process(
            environment,
            clock=clock,
            shutdown_requested=lambda: False,
            idle_wait=lambda: None,
            readiness=lambda: True,
        )
        assert route_process.runtime.process_one()
        downstream = EvidenceLedger(factory("assimilation"), clock=clock)
        with canonical() as connection:
            old_events = tuple(
                row[0]
                for row in connection.execute(
                    "SELECT event_id FROM evidence.route_outbox WHERE tenant_id=%s", (tenant,)
                )
            )
        assert downstream.claim_outbox_events(
            tenant, old_events, "g0-downstream", NOW + timedelta(minutes=2)
        )
        downstream.release_outbox_batch(tenant, old_events, "g0-downstream")
        lifecycle.pause(installation_generation=3)
        assert compose().sources == ("gmail", "google_calendar")
        assert structural.get(tenant, original[0], who) is None
        assert not downstream.claim_outbox_events(
            tenant, old_events, "g0-downstream", NOW + timedelta(minutes=2)
        )
        assert not ledger.get_many(tenant, original, who)
        with pytest.raises((ValueError, PermissionError)):
            publish(output)
        lifecycle.disconnect(installation_generation=3)
        store.start_successor(
            connector_installation_id=base.connector_installation_id, predecessor_generation=3
        )
        assert load_current_gmail_configuration_v1(settings, store=store, tenant_id=tenant) is None
        assert not ledger.get_many(tenant, original, who)
        assert route_process.runtime.process_one() is None
        # Reconnect reuses existing native SETUP, then explicitly reviews a narrower mailbox scope.
        lifecycle, narrowed = approve(4, (other,), predecessor=3)
        assert not ledger.get_many(tenant, original, who)
        fresh = normalize(narrowed, generation=4, mailbox=other.email_address, offset=2)
        queue, position, fail_commit = [output, fresh], [0], [True]

        class StickyConsumer:
            def poll(self):
                if position[0] == len(queue):
                    return None
                value = queue[position[0]]
                return RawDeliveryV1(
                    stream_name=value.stream_name,
                    partition=0,
                    offset=91 + position[0],
                    message=value.payload,
                )

            def commit_durable(self, receipt):
                assert receipt.offset == 91 + position[0]
                if position[0] == 0:
                    with canonical() as connection:
                        assert connection.execute(
                            "SELECT outcome,reason FROM ingestion.pipeline_delivery_receipts WHERE "
                            "cluster_id='g0-normalized' AND stream_name=%s AND partition_id=0 AND "
                            "offset_id=91",
                            (receipt.stream_name,),
                        ).fetchone() == ("QUARANTINED", "retired_managed_gmail_delivery")
                if fail_commit[0]:
                    fail_commit[0] = False
                    raise RuntimeError("injected offset commit failure")
                position[0] += 1

        # A coherent normalized header cannot make an undecodable retired body ACK-able.
        from fyralis.foundation import Contract

        class MalformedBody(Contract):
            invalid: str

        malformed_retired = document_projection_output_v1(
            source="gmail",
            projection_contract="gmail.message.document.v1",
            adaptation=MalformedBody(invalid="fixture"),
            message=message,
            delivery=RawDeliveryV1(
                stream_name=message.stream_name,
                partition=0,
                offset=90,
                message=message.model_dump_json().encode(),
            ),
            producer_versions=versions,
            normalized_at=NOW,
        )

        class InvalidConsumer:
            def poll(self):
                return RawDeliveryV1(
                    stream_name=malformed_retired.stream_name,
                    partition=0,
                    offset=90,
                    message=malformed_retired.payload,
                )

            def commit_durable(self, receipt):
                raise AssertionError("malformed retired body cannot ACK")

        with pytest.raises(ValueError):
            DocumentProjectionWorkerV1(
                consumer=InvalidConsumer(), registry=capabilities.document_projections()
            ).process_one()

        retained_consumer = StickyConsumer()
        worker = DocumentProjectionWorkerV1(
            consumer=retained_consumer, registry=capabilities.document_projections()
        )
        # A pre-existing deployment role can reconcile the exact new metadata grant in place.
        from psycopg import sql

        with psycopg.connect(dsn) as admin:
            admin.execute(
                sql.SQL("REVOKE INSERT ON ingestion.pipeline_delivery_receipts FROM {}").format(
                    sql.Identifier(roles["document-projection"])
                )
            )
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            worker.process_one()
        assert position[0] == 0
        with psycopg.connect(dsn) as admin:
            apply_database_access_policy(admin, roles)
            assert inspect_database_access_policy(admin, roles) == ()
        with canonical() as connection:
            assert connection.execute(
                "SELECT "
                "has_table_privilege(current_user,'ingestion.pipeline_delivery_receipts','SELECT'),has_table_privilege(current_user,'ingestion.pipeline_delivery_receipts','INSERT'),has_table_privilege(current_user,'ingestion.pipeline_delivery_receipts','UPDATE'),has_table_privilege(current_user,'ingestion.pipeline_delivery_receipts','DELETE')"
            ).fetchone() == (True, True, False, False)
        with monkeypatch.context() as patch:
            patch.setattr(
                PostgresPipelineDeliveryStore,
                "quarantine",
                lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("injected receipt failure")),
            )
            with pytest.raises(RuntimeError, match="receipt failure"):
                worker.process_one()
        assert position[0] == 0
        with pytest.raises(RuntimeError, match="offset commit failure"):
            worker.process_one()
        assert position[0] == 0  # DB receipt exists, broker ACK was not observed.
        # Restart against the same retained head; idempotent durable receipt precedes ACK again.
        worker = DocumentProjectionWorkerV1(
            consumer=retained_consumer, registry=compose().document_projections()
        )
        worker.process_one()
        assert position[0] == 1
        restarted_worker = DocumentProjectionWorkerV1(
            consumer=retained_consumer, registry=compose().document_projections()
        )
        assert restarted_worker.process_one().retrieval_ready
        assert position[0] == 2
        with canonical() as connection:
            assert connection.execute(
                "SELECT count(*) FROM ingestion.pipeline_delivery_receipts WHERE "
                "cluster_id='g0-normalized' AND offset_id=91"
            ).fetchone() == (1,)
        corrected = ids(narrowed)
        assert corrected and all(
            ledger.get(tenant, key, principal(narrowed)) is not None for key in corrected
        )
        assert publish(fresh, compose()).retrieval_ready
        assert route_process.runtime.process_one()
        with canonical() as connection:
            assert connection.execute(
                "SELECT count(*) FROM evidence.route_outbox WHERE tenant_id=%s", (tenant,)
            ).fetchone()[0] >= len(corrected)
