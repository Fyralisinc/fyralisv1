from __future__ import annotations

from datetime import timedelta

import psycopg
import pytest

from fyralis.app.google_drive_lifecycle_successor_state import (
    PostgresGoogleDriveLifecycleSuccessorState,
)
from fyralis.app.google_drive_new_document_reconciliation import (
    GoogleDriveNewDocumentReconciliationService,
)
from fyralis.app.google_drive_newly_visible_document import (
    GoogleDriveNewlyVisibleDocumentService,
)
from fyralis.connectors import (
    GoogleDrivePermissionBindingV1,
    PostgresGoogleDriveDocumentState,
    google_drive_authority_digest_v1,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock
from tests.app.test_google_drive_document_projection import (
    TENANT,
    _principal,
    _register_source,
)
from tests.app.test_google_drive_newly_visible_document import (
    _FenceClient,
    _new_document_fence,
    _promoted_entry,
)
from tests.app.test_google_drive_tracked_refresh import NOW
from tests.connectors.test_google_drive_permission_entitlement import _policy


def _selected_new_document(connection_factory):
    (
        authority,
        objects,
        broker,
        roots,
        _,
        plan,
        membership,
        promotion,
    ) = _promoted_entry(connection_factory)
    state = PostgresGoogleDriveDocumentState(connection_factory)
    receipt = GoogleDriveNewlyVisibleDocumentService(
        client=_FenceClient(_new_document_fence(authority, roots, objects)),
        roots=roots,
        documents=state,
        successors=PostgresGoogleDriveLifecycleSuccessorState(connection_factory),
        objects=objects,
        broker=broker,
    ).acquire(
        plan,
        membership=membership,
        promotion=promotion,
        authority=authority,
        permission_policy=_policy(
            authority,
            google_drive_authority_digest_v1(authority),
            GoogleDrivePermissionBindingV1(
                permission_id="user-1",
                grantee_type="user",
                fyralis_subject_id="principal-alice",
            ),
        ),
        observed_at=NOW + timedelta(minutes=1),
        now=NOW + timedelta(minutes=1),
    )
    return authority, objects, state, receipt


def test_new_document_projects_only_guarded_pending_grounding(
    connection_factory,
    postgres_database_url: str,
) -> None:
    authority, objects, state, selected = _selected_new_document(connection_factory)
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    _register_source(evidence)
    service = GoogleDriveNewDocumentReconciliationService(
        connection_factory,
        evidence,
        current_documents=state,
        clock=FrozenClock(NOW),
    )

    first = service.reconcile(
        selected,
        authority=authority,
        objects=objects,
        principal=_principal(),
        command_id="drive-new-doc-new-v1",
        source_authority_version=2,
    )
    replay = service.reconcile(
        selected,
        authority=authority,
        objects=objects,
        principal=_principal(),
        command_id="drive-new-doc-new-v1",
        source_authority_version=2,
    )

    assert replay == first
    assert first.membership_plan_digest == selected.plan_digest
    assert first.projection.document.section_count > 0
    assert len(first.bridge.route_event_ids) == first.projection.document.section_count
    assert (
        evidence.claim_outbox(
            TENANT,
            "think-worker",
            100,
            NOW + timedelta(minutes=2),
        )
        == ()
    )
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT current_state, count(*) FROM ingestion.grounding_readiness_work "
            "GROUP BY current_state"
        ).fetchall() == [("PENDING_GROUNDING", first.projection.document.section_count)]
        assert connection.execute(
            "SELECT current_decision, count(*) FROM evidence.route_readiness "
            "GROUP BY current_decision"
        ).fetchall() == [(None, first.projection.document.section_count)]
        assert connection.execute(
            "SELECT authorized, count(*) FROM evidence.evidence_authorization_heads "
            "GROUP BY authorized"
        ).fetchall() == [(False, first.projection.document.section_count)]
        assert connection.execute(
            "SELECT count(*) FROM ingestion.scope_authorization_heads"
        ).fetchone() == (0,)


def test_new_document_reconciliation_rejects_stale_selection_before_evidence(
    connection_factory,
    postgres_database_url: str,
) -> None:
    authority, objects, state, selected = _selected_new_document(connection_factory)
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    _register_source(evidence)
    service = GoogleDriveNewDocumentReconciliationService(
        connection_factory,
        evidence,
        current_documents=state,
        clock=FrozenClock(NOW),
    )
    stale = selected.model_copy(
        update={
            "selection": selected.selection.model_copy(
                update={"observed_at": NOW + timedelta(minutes=2)}
            )
        }
    )

    with pytest.raises(ValueError, match="not the current document selection"):
        service.reconcile(
            stale,
            authority=authority,
            objects=objects,
            principal=_principal(),
            command_id="drive-new-doc-stale",
            source_authority_version=2,
        )
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (0,)
        assert connection.execute("SELECT count(*) FROM evidence.route_outbox").fetchone() == (0,)
