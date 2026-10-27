from __future__ import annotations

from datetime import timedelta

import psycopg
import pytest

from fyralis.app.google_drive_new_document_authorization import (
    GoogleDriveNewDocumentAuthorizationService,
)
from fyralis.app.google_drive_new_document_reconciliation import (
    GoogleDriveNewDocumentReconciliationService,
)
from fyralis.app.grounding import ExactGroundingWorker
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock
from tests.app.test_google_drive_document_projection import (
    TENANT,
    _principal,
    _register_source,
)
from tests.app.test_google_drive_new_document_reconciliation import _selected_new_document
from tests.app.test_google_drive_tracked_refresh import NOW


def _pending(connection_factory):
    authority, objects, state, selected = _selected_new_document(connection_factory)
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    _register_source(evidence)
    reconciliation = GoogleDriveNewDocumentReconciliationService(
        connection_factory,
        evidence,
        current_documents=state,
        clock=FrozenClock(NOW),
    ).reconcile(
        selected,
        authority=authority,
        objects=objects,
        principal=_principal(),
        command_id="drive-new-document-authorization-v1",
        source_authority_version=2,
    )
    service = GoogleDriveNewDocumentAuthorizationService(
        connection_factory,
        current_documents=state,
        clock=FrozenClock(NOW),
    )
    return authority, objects, state, selected, evidence, reconciliation, service


def test_current_grounded_new_document_releases_ready_routes(
    connection_factory,
    postgres_database_url: str,
) -> None:
    authority, objects, _, selected, evidence, reconciliation, service = _pending(
        connection_factory
    )
    assert not service.grounding_complete(reconciliation)
    ExactGroundingWorker(connection_factory, evidence, clock=FrozenClock(NOW)).run_batch(
        worker_id="drive-grounder",
        limit=100,
        lease_until=NOW + timedelta(minutes=1),
    )
    assert service.grounding_complete(reconciliation)

    authorized = service.authorize(
        selected,
        reconciliation,
        authority=authority,
        objects=objects,
        principal=_principal(),
        authority_version=2,
    )
    replay = service.authorize(
        selected,
        reconciliation,
        authority=authority,
        objects=objects,
        principal=_principal(),
        authority_version=2,
    )

    assert replay == authorized
    assert authorized.selection_digest == selected.selection.selection_digest
    assert authorized.ready_route_event_ids == tuple(sorted(reconciliation.bridge.route_event_ids))
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT authority_version, access_state FROM ingestion.scope_authorization_heads "
            "WHERE reference_namespace='google_drive.file.id' AND reference_value='doc-new'"
        ).fetchone() == (2, "allowed")
        assert connection.execute(
            "SELECT current_state, count(*) FROM ingestion.grounding_readiness_work "
            "GROUP BY current_state"
        ).fetchall() == [("READY_FOR_THINK", len(reconciliation.bridge.grounding_work_ids))]
    assert all(
        evidence.get(TENANT, evidence_id, _principal()) is not None
        for evidence_id in authorized.ready_evidence_ids
    )


def test_ungrounded_new_document_cannot_gain_file_scope(
    connection_factory,
    postgres_database_url: str,
) -> None:
    authority, objects, _, selected, _, reconciliation, service = _pending(connection_factory)

    assert not service.grounding_complete(reconciliation)

    with pytest.raises(ValueError, match="grounding is not complete"):
        service.authorize(
            selected,
            reconciliation,
            authority=authority,
            objects=objects,
            principal=_principal(),
            authority_version=2,
        )

    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT count(*) FROM ingestion.scope_authorization_heads "
            "WHERE reference_namespace='google_drive.file.id' AND reference_value='doc-new'"
        ).fetchone() == (0,)


def test_superseded_new_document_selection_cannot_gain_access(
    connection_factory,
    postgres_database_url: str,
) -> None:
    authority, objects, state, selected, evidence, reconciliation, service = _pending(
        connection_factory
    )
    ExactGroundingWorker(connection_factory, evidence, clock=FrozenClock(NOW)).run_batch(
        worker_id="drive-grounder",
        limit=100,
        lease_until=NOW + timedelta(minutes=1),
    )
    current = selected.selection
    state.select_current(
        authority,
        current.document_receipt,
        current.permission_receipt,
        current.root_receipt,
        current.permission_policy.model_copy(update={"policy_version": "superseding-v2"}),
        observed_at=NOW + timedelta(minutes=2),
        expected_previous_digest=current.selection_digest,
        objects=objects,
        now=NOW + timedelta(minutes=2),
    )

    with pytest.raises(ValueError, match="not the current document selection"):
        service.authorize(
            selected,
            reconciliation,
            authority=authority,
            objects=objects,
            principal=_principal(),
            authority_version=2,
        )

    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT count(*) FROM ingestion.scope_authorization_heads "
            "WHERE reference_namespace='google_drive.file.id' AND reference_value='doc-new'"
        ).fetchone() == (0,)
