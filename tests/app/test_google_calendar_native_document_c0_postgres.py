"""Calendar C0: exact native event-copy authority through the existing document owner."""

import hashlib
import json
from datetime import UTC, datetime
from types import SimpleNamespace

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from fyralis.app import source_document_projection_runtime_environment as module
from fyralis.app.commands import RuntimeRole
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.document_projection_worker import DocumentProjectionWorkerV1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding import write_private_contract
from fyralis.app.source_onboarding_google_gmail_runtime import (
    GoogleGmailSourceOnboardingRuntimeConfigV1,
)
from fyralis.app.source_onboarding_google_workspace_runtime import (
    GoogleWorkspaceSourceOnboardingRuntimeConfigV1,
)
from fyralis.connectors.gmail import GmailAuthorizationModeV1
from fyralis.connectors.google_calendar import (
    GoogleCalendarAuthorizationModeV1,
    GoogleCalendarSelectedCalendarV1,
)
from fyralis.connectors.google_calendar.lifecycle import google_calendar_acquisition_installation_v1
from fyralis.connectors.google_workspace.dwd import GoogleWorkspaceDwdKeyReferenceV1
from fyralis.connectors.runtime import KafkaRuntimeConfig, PostgresAcquisitionState, RawDeliveryV1
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId
from fyralis.ingestion import ProducerVersionsV1
from tests.app.test_local_role_entrypoint import _environment
from tests.app.test_source_onboarding_google_workspace_services import _drive_configuration
from tests.connectors.test_document_source_replay import _case
from tests.connectors.test_google_workspace_dwd import authority
from tests.deployment.test_database_access_postgres import _disposable_database


def _managed_fixture_replay(message, raw, configuration, offset):
    # Preserve the retained legacy raw fixture/decoder, but use the same current canonical
    # observation policy as the actual governed producer gate. This is not producer proof.
    from fyralis.connectors.google_calendar.normalization import (
        normalize_google_calendar_event_page_v1,
    )
    from fyralis.connectors.google_calendar.replay import replay_google_calendar_documents_v1
    from fyralis.connectors.google_calendar_documents import (
        adapt_google_calendar_event_observation_v2,
    )

    replay_google_calendar_documents_v1(
        message, raw, configuration=configuration, revision_order=offset
    )
    dossier = normalize_google_calendar_event_page_v1(raw, configuration)
    return tuple(
        adapt_google_calendar_event_observation_v2(dossier, event.event_id, configuration)
        for event in dossier.events
    )


def _record_calendar_list_state(connect, configuration, *, version, deleted=False):
    from fyralis.connectors.google_calendar.lifecycle import (
        PostgresGoogleCalendarLifecycleState,
        classify_google_calendar_list_page_v1,
    )
    from fyralis.connectors.google_calendar.types import (
        GoogleCalendarListEntryV1,
        GoogleCalendarListPageV1,
    )

    for subject in configuration.selected_subjects:
        entries = tuple(
            GoogleCalendarListEntryV1(
                calendar_id=item.calendar_id, etag=f"calendar-v{version}", deleted=deleted
            )
            for item in subject.selected_calendars
        )
        raw = json.dumps(
            {
                "items": [item.model_dump(mode="json") for item in entries],
                "nextSyncToken": f"calendar-sync-{version}",
            }
        ).encode()
        page = GoogleCalendarListPageV1(
            installation_generation=configuration.installation_generation,
            credential_subject=subject.email_address,
            raw_response=raw,
            entries=entries,
            next_sync_token=f"calendar-sync-{version}",
        )
        for mutation in classify_google_calendar_list_page_v1(
            page,
            configuration,
            collection_version=version,
            custody_digest=hashlib.sha256(raw).hexdigest(),
        ):
            PostgresGoogleCalendarLifecycleState(connect).apply(
                configuration, mutation, observed_at=datetime.now(UTC)
            )


@pytest.mark.postgres
@pytest.mark.parametrize("calendar_removed", (False, True), ids=("successor", "calendar_removed"))
def test_calendar_native_current_event_copy_pause_and_successor_correction(
    tmp_path, monkeypatch, calendar_removed
):
    now = datetime.now(UTC)
    clock = FrozenClock(now)
    base, raw, message, _legacy_replay = _case("google_calendar")
    original_subject = base.selected_subjects[0]
    extra_calendar = GoogleCalendarSelectedCalendarV1(
        calendar_id="unselected-after-reconnect@example.invalid"
    )
    widened_subject = original_subject.model_copy(
        update={
            "selected_calendars": tuple(
                sorted(
                    (*original_subject.selected_calendars, extra_calendar),
                    key=lambda v: v.calendar_id,
                )
            )
        }
    )
    base = base.model_copy(
        update={
            "authorization_mode": GoogleCalendarAuthorizationModeV1.DOMAIN_WIDE_DELEGATION,
            "selected_subjects": (widened_subject,),
        }
    )
    delegated = authority(
        tenant_id=base.tenant_id,
        workspace_domain="example.invalid",
        allowed_subjects=tuple(s.email_address for s in base.selected_subjects),
        key_reference=GoogleWorkspaceDwdKeyReferenceV1(
            secret_id="secret://kubernetes/fyralis/google-workspace/service-account.json"
        ),
    )
    gmail = _case("gmail")[0].model_copy(
        update={
            "enabled": False,
            "authorization_mode": GmailAuthorizationModeV1.DOMAIN_WIDE_DELEGATION,
        }
    )
    gmail_settings = GoogleGmailSourceOnboardingRuntimeConfigV1(
        authority=delegated,
        gmail=gmail,
        directory_customer_id="C-fixture",
        administrator_subject="operator@example.invalid",
        canary_item_limit=2,
        secret_namespace="fyralis",
        secret_name="google-workspace",
        secret_mount_root=tmp_path / "key",
        disabled_configuration_path=tmp_path / "gmail-reviewed.json",
        activation_directory=tmp_path / "gmail-active",
    )
    drive_template = _drive_configuration("http://127.0.0.1:9999")
    drive_template = drive_template.model_copy(
        update={
            "tenant_id": base.tenant_id,
            "root_access_ceiling": drive_template.root_access_ceiling.model_copy(
                update={"tenant_id": base.tenant_id}
            ),
        }
    )
    workspace = GoogleWorkspaceSourceOnboardingRuntimeConfigV1(
        gmail=gmail_settings,
        calendar=base.model_copy(update={"enabled": False}),
        drive=drive_template,
        drive_impersonation_subject="operator@example.invalid",
        calendar_canary_item_limit=2,
        drive_canary_item_limit=2,
        calendar_disabled_configuration_path=tmp_path / "calendar-reviewed.json",
        calendar_activation_directory=tmp_path / "calendar-active",
        drive_disabled_configuration_path=tmp_path / "drive-reviewed.json",
        drive_activation_directory=tmp_path / "drive-active",
    )
    runtime = SimpleNamespace(
        tenant_id=base.tenant_id, google_workspace=workspace, slack_notion=None, machine_sources=()
    )
    monkeypatch.setattr(module, "load_source_onboarding_runtime_config_v1", lambda _: runtime)
    from fyralis.app import document_route_runtime_environment as route_module

    monkeypatch.setattr(route_module, "load_source_onboarding_runtime_config_v1", lambda _: runtime)

    monkeypatch.setattr(
        module,
        "compose_concrete_document_projection_role_process",
        lambda _env, **kw: kw["capabilities"],
    )
    monkeypatch.setattr(
        module,
        "_kafka_configuration",
        lambda _: KafkaRuntimeConfig(
            bootstrap_servers="unused.internal:9093", client_id="calendar-C0"
        ),
    )
    with _disposable_database() as (dsn, roles, passwords):

        def connect(role):
            conn = psycopg.connect(dsn, user=roles[role], password=passwords[role])
            bind_tenant_session(conn, base.tenant_id)
            return conn

        def source():
            return connect("source-runtime")

        def canonical():
            return connect("document-projection")

        with canonical() as conn:
            assert conn.execute("SELECT current_user").fetchone() == (roles["document-projection"],)
        store = PostgresSourceConnectionStoreV1(source, tenant_id=base.tenant_id)
        template = workspace.calendar
        native_ref = (
            "google-dwd-calendar:"
            + hashlib.sha256(
                (delegated.model_dump_json() + "\n" + template.model_dump_json()).encode()
            ).hexdigest()
        )
        write_private_contract(workspace.calendar_disabled_configuration_path, template)
        write_private_contract(
            workspace.calendar_activation_directory / "google-calendar-installation.json", base
        )
        lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id=base.connector_installation_id,
            installation_generation=base.installation_generation,
            canary_item_limit=2,
            commit_transition=store.commit_transition,
        )
        generation = base.installation_generation
        lifecycle.record_authorization_ready(
            installation_generation=generation,
            secret_reference=SourceSecretReferenceV1(secret_id=delegated.key_reference.secret_id),
        )
        lifecycle.record_authority_verified(
            installation_generation=generation, authority_reference=native_ref
        )
        lifecycle.record_scope_selected(
            installation_generation=generation,
            scope_ids=tuple(
                sorted(
                    json.dumps((s.email_address, cal.calendar_id), separators=(",", ":"))
                    for s in base.selected_subjects
                    for cal in s.selected_calendars
                )
            ),
        )
        lifecycle.record_bounded_canary_passed(installation_generation=generation, item_count=1)
        lifecycle.record_ready(installation_generation=generation)
        lifecycle.activate(installation_generation=generation)
        PostgresAcquisitionState(source).register_installation(
            google_calendar_acquisition_installation_v1(base), now=now
        )
        _record_calendar_list_state(source, base, version=1)
        env = {
            **_environment(RuntimeRole.EVIDENCE_COORDINATOR),
            "FYRALIS_DATABASE_URL": make_conninfo(
                dsn, user=roles["document-projection"], password=passwords["document-projection"]
            ),
            "FYRALIS_SOURCE_ONBOARDING_CONFIG": "/protected/onboarding.json",
            "FYRALIS_KAFKA_CLUSTER_ID": "calendar-C0-native",
            "FYRALIS_DOCUMENT_ROUTES_OWNER_ID": "calendar-C0-native",
        }
        registry = module.compose_environment_source_document_projection_role_process(
            env,
            clock=clock,
            shutdown_requested=lambda: False,
            idle_wait=lambda: None,
            readiness=lambda: True,
        )
        versions = ProducerVersionsV1(
            connector_version="google_calendar-native-v1",
            parser_version="google_calendar-parser-v1",
            normalizer_version="google-calendar-document-v1",
        )
        raw_delivery = RawDeliveryV1(
            stream_name=message.stream_name,
            partition=0,
            offset=1,
            message=message.model_dump_json().encode(),
        )
        # Existing fixture is the retained event-page replay contract. The managed
        # raw registry's governed wrapper is a separately owned producer-wiring gate.
        from fyralis.connectors.document_projection import DocumentRawNormalizerV1
        from fyralis.connectors.google_calendar import google_calendar_authority_digest_v1

        fixture_bundle = json.loads(raw)
        fixture_bundle["authority_digest"] = google_calendar_authority_digest_v1(base)
        raw = json.dumps(fixture_bundle, sort_keys=True, separators=(",", ":")).encode()
        message = message.model_copy(
            update={
                "object_content_digest": hashlib.sha256(raw).hexdigest(),
                "object_content_length": len(raw),
            }
        )
        raw_delivery = raw_delivery.model_copy(
            update={"message": message.model_dump_json().encode()}
        )
        outputs = DocumentRawNormalizerV1(
            source="google_calendar",
            replay=lambda m, b, d: _managed_fixture_replay(m, b, base, d.offset),
            projection_contract=lambda _: "google_calendar.event.document.v1",
            producer_versions=versions,
            normalized_at=clock.now,
        )(message, raw, raw_delivery)

        deliveries = [
            RawDeliveryV1(stream_name=v.stream_name, partition=0, offset=i + 1, message=v.payload)
            for i, v in enumerate(outputs)
        ]

        commits = []

        class Consumer:
            def poll(self):
                return deliveries[0] if deliveries else None

            def commit_durable(self, receipt):
                commits.append(receipt)
                deliveries.pop(0)

        worker = DocumentProjectionWorkerV1(
            consumer=Consumer(), registry=registry.document_projections()
        )
        while deliveries:
            assert worker.process_one().retrieval_ready
        ledger = EvidenceLedger(canonical, clock=clock)
        from fyralis.connectors.google_calendar import google_calendar_authority_digest_v1

        principal = PrincipalContext(
            tenant_id=base.tenant_id,
            principal_id=PrincipalId(
                "google-calendar-grounding:" + google_calendar_authority_digest_v1(base)
            ),
            policy_version=1,
        )
        with canonical() as conn:
            ids = tuple(
                v[0]
                for v in conn.execute(
                    "SELECT evidence_id FROM evidence.items "
                    "WHERE tenant_id=%s AND source_instance_id=%s ORDER BY evidence_sequence",
                    (base.tenant_id, base.source_instance_id),
                )
            )
        assert ids and len(ledger.get_many(base.tenant_id, ids, principal)) == len(ids)
        if calendar_removed:
            # A successful selected Calendar-list deletion is a provider fact, not
            # an installation pause or an employee ACL decision.
            _record_calendar_list_state(source, base, version=2, deleted=True)
            assert lifecycle.snapshot.state.value == "active"
            visible_after_removal = bool(ledger.get_many(base.tenant_id, ids, principal))
            routes = route_module.compose_environment_document_routes_role_process(
                env,
                clock=clock,
                shutdown_requested=lambda: False,
                idle_wait=lambda: None,
                readiness=lambda: True,
            )
            admitted_after_removal = routes.runtime.process_one() is not None
            assert (visible_after_removal, admitted_after_removal) == (False, False)
            from fyralis.app.google_calendar_current_authority import (
                CalendarStructuralEvidenceReaderV1,
            )

            reader = CalendarStructuralEvidenceReaderV1(
                connect=canonical,
                evidence=ledger,
                current_configuration=lambda: base,
                authority_reference=lambda _: native_ref,
            )
            assert not reader.get_many(base.tenant_id, ids, principal)
            # Explicit provider correction uses a newer real lifecycle version,
            # keeping the same installation, document owner and original service ACL.
            _record_calendar_list_state(source, base, version=3)
            assert len(ledger.get_many(base.tenant_id, ids, principal)) == len(ids)
            assert len(reader.get_many(base.tenant_id, ids, principal)) == len(ids)
            assert routes.runtime.process_one() is not None
            return
        lifecycle.pause(installation_generation=generation)
        assert not ledger.get_many(base.tenant_id, ids, principal)

        # Native admission belongs to the existing document owner, not employee policy.
        routes = route_module.compose_environment_document_routes_role_process(
            env,
            clock=clock,
            shutdown_requested=lambda: False,
            idle_wait=lambda: None,
            readiness=lambda: True,
        )
        assert routes.runtime.process_one() is None  # pause has fenced admission
        retained = RawDeliveryV1(
            stream_name=outputs[0].stream_name, partition=0, offset=100, message=outputs[0].payload
        )
        deliveries.append(retained)
        with pytest.raises(ValueError):
            worker.process_one()
        assert deliveries[0] is retained
        lifecycle.disconnect(installation_generation=generation)
        successor = store.start_successor(
            connector_installation_id=base.connector_installation_id,
            predecessor_generation=generation,
        )
        from fyralis.app.google_calendar_current_authority import (
            calendar_configuration_scope_ids_v1,
            calendar_native_authority_reference_v1,
            google_calendar_runtime_generation_v1,
            load_current_calendar_configuration_v1,
        )

        assert (
            load_current_calendar_configuration_v1(workspace, store=store, tenant_id=base.tenant_id)
            is None
        )
        assert not ledger.get_many(base.tenant_id, ids, principal)
        configured = google_calendar_runtime_generation_v1(workspace, generation + 1)
        narrowed = configured.calendar.model_copy(
            update={"selected_subjects": (original_subject,), "enabled": True}
        )
        write_private_contract(
            configured.calendar_disabled_configuration_path,
            narrowed.model_copy(update={"enabled": False}),
        )
        write_private_contract(
            configured.calendar_activation_directory / "google-calendar-installation.json", narrowed
        )
        successor.record_authorization_ready(
            installation_generation=generation + 1,
            secret_reference=SourceSecretReferenceV1(secret_id=delegated.key_reference.secret_id),
        )
        successor.record_authority_verified(
            installation_generation=generation + 1,
            authority_reference=calendar_native_authority_reference_v1(configured),
        )
        successor.record_scope_selected(
            installation_generation=generation + 1,
            scope_ids=calendar_configuration_scope_ids_v1(narrowed),
        )
        successor.record_bounded_canary_passed(installation_generation=generation + 1, item_count=1)
        successor.record_ready(installation_generation=generation + 1)
        successor.activate(installation_generation=generation + 1)
        PostgresAcquisitionState(source).register_installation(
            google_calendar_acquisition_installation_v1(narrowed), now=now
        )
        _record_calendar_list_state(source, narrowed, version=1)
        assert not ledger.get_many(base.tenant_id, ids, principal)
        fixture_bundle["installation_generation"] = generation + 1
        fixture_bundle["authority_digest"] = google_calendar_authority_digest_v1(narrowed)
        body = json.dumps(fixture_bundle, sort_keys=True, separators=(",", ":")).encode()
        fresh_message = message.model_copy(
            update={
                "installation_generation": generation + 1,
                "capture_id": "8" * 32,
                "object_content_digest": hashlib.sha256(body).hexdigest(),
                "object_content_length": len(body),
            }
        )
        fresh_raw = RawDeliveryV1(
            stream_name=message.stream_name,
            partition=0,
            offset=2,
            message=fresh_message.model_dump_json().encode(),
        )
        fresh_outputs = DocumentRawNormalizerV1(
            source="google_calendar",
            replay=lambda m, b, d: _managed_fixture_replay(m, b, narrowed, d.offset),
            projection_contract=lambda _: "google_calendar.event.document.v1",
            producer_versions=versions,
            normalized_at=clock.now,
        )(fresh_message, body, fresh_raw)
        deliveries.extend(
            RawDeliveryV1(stream_name=v.stream_name, partition=0, offset=101 + i, message=v.payload)
            for i, v in enumerate(fresh_outputs)
        )
        # The SAME real consumer first receives retained old-generation input, durably
        # quarantines that exact wire, then reaches the reviewed replacement behind it.
        assert worker.process_one() is None
        assert commits[-1].outcome == "QUARANTINED" and commits[-1].offset == 100
        with canonical() as conn:
            assert conn.execute(
                "SELECT count(*) FROM ingestion.pipeline_delivery_receipts "
                "WHERE cluster_id='calendar-C0-native' AND offset_id=100 "
                "AND outcome='QUARANTINED'"
            ).fetchone() == (1,)
        while deliveries:
            assert worker.process_one().retrieval_ready
        who = principal.model_copy(
            update={
                "principal_id": PrincipalId(
                    "google-calendar-grounding:" + google_calendar_authority_digest_v1(narrowed)
                )
            }
        )
        with canonical() as conn:
            fresh_ids = tuple(
                v[0]
                for v in conn.execute(
                    "SELECT section.evidence_id FROM evidence.document_revision_sections section "
                    "JOIN evidence.document_revision_attributes a "
                    "USING(tenant_id,source_instance_id,document_key,revision_key) "
                    "WHERE section.tenant_id=%s "
                    "AND a.attribute_key='google_calendar_installation_generation' "
                    "AND a.attribute_value=%s",
                    (base.tenant_id, str(generation + 1)),
                )
            )
            before = conn.execute("SELECT count(*) FROM evidence.document_revisions").fetchone()[0]
        assert fresh_ids and ledger.visible_ids(base.tenant_id, fresh_ids, who) == frozenset(
            fresh_ids
        )
        assert len(ledger.get_many(base.tenant_id, fresh_ids, who)) == len(fresh_ids)
        assert not ledger.get_many(base.tenant_id, ids, principal)
        assert routes.runtime.process_one()
        # An internally consistent event-copy identity from an unselected Calendar
        # must be rejected by the canonical owner's current-pair check before writes.
        from fyralis.connectors.document_projection import decode_document_projection_v1
        from fyralis.ingestion import DocumentProjectionPayloadV1, deserialize_normalized_envelope

        envelope = deserialize_normalized_envelope(fresh_outputs[0].payload).root
        adaptation = decode_document_projection_v1(envelope)
        attrs = dict(adaptation.occurrence.attributes)
        identity = json.loads(adaptation.primary_object_claim.reference_value)
        identity[2] = extra_calendar.calendar_id
        foreign_ref = json.dumps(identity, ensure_ascii=False, separators=(",", ":"))
        attrs["google_calendar_calendar_id"] = extra_calendar.calendar_id
        attrs["source_primary_reference_value"] = foreign_ref
        update = {
            "primary_object_claim": adaptation.primary_object_claim.model_copy(
                update={"reference_value": foreign_ref}
            )
        }
        if adaptation.series_reference_value is not None:
            series = json.loads(adaptation.series_reference_value)
            series[2] = extra_calendar.calendar_id
            series_ref = json.dumps(series, ensure_ascii=False, separators=(",", ":"))
            attrs["google_calendar_series_reference_value"] = series_ref
            update["series_reference_value"] = series_ref
        update["occurrence"] = adaptation.occurrence.model_copy(
            update={
                "document_key": "google-calendar:event-copy:v1:"
                + hashlib.sha256(foreign_ref.encode()).hexdigest(),
                "attributes": tuple(sorted(attrs.items())),
            }
        )
        bad = adaptation.model_copy(update=update)
        encoded = json.dumps(
            bad.model_dump(mode="json"), ensure_ascii=False, sort_keys=True, separators=(",", ":")
        )
        malformed = envelope.model_copy(
            update={
                "payload": DocumentProjectionPayloadV1(
                    projection_contract=envelope.payload.projection_contract,
                    projection_json=encoded,
                    projection_digest=hashlib.sha256(encoded.encode()).hexdigest(),
                )
            }
        )
        registration = registry.document_projections().resolve("google_calendar")
        with pytest.raises(ValueError, match="current reviewed authority"):
            registration.projector(malformed)
        with canonical() as conn:
            assert (
                conn.execute("SELECT count(*) FROM evidence.document_revisions").fetchone()[0]
                == before
            )
        # Restart uses current generation; no new source grant or replacement queue.
        restarted = module.compose_environment_source_document_projection_role_process(
            env,
            clock=clock,
            shutdown_requested=lambda: False,
            idle_wait=lambda: None,
            readiness=lambda: True,
        )
        deliveries.append(
            RawDeliveryV1(
                stream_name=fresh_outputs[0].stream_name,
                partition=0,
                offset=200,
                message=fresh_outputs[0].payload,
            )
        )
        restarted_worker = DocumentProjectionWorkerV1(
            consumer=worker.consumer, registry=restarted.document_projections()
        )
        assert restarted_worker.process_one().retrieval_ready and not deliveries
        assert len(ledger.get_many(base.tenant_id, fresh_ids, who)) == len(fresh_ids)
