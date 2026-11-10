from __future__ import annotations

from datetime import timedelta

import psycopg
import pytest

from fyralis.app.google_drive_refresh_authorization import (
    GoogleDriveRefreshAuthorizationService,
)
from fyralis.app.google_drive_refresh_reconciliation import (
    GoogleDriveRefreshReconciliationService,
)
from fyralis.app.grounding import ExactGroundingWorker
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock
from tests.app.test_google_drive_document_projection import (
    TENANT,
    _principal,
    _register_source,
)
from tests.app.test_google_drive_refresh_reconciliation import _refresh
from tests.app.test_google_drive_tracked_refresh import NOW


def _pending(connection_factory):
    authority, objects, state, refresh = _refresh(connection_factory)
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    _register_source(evidence)
    reconciliation = GoogleDriveRefreshReconciliationService(
        connection_factory,
        evidence,
        current_documents=state,
        clock=FrozenClock(NOW),
    ).reconcile(
        refresh,
        authority=authority,
        objects=objects,
        principal=_principal(),
        command_id="drive-refresh-authorization-v1",
        source_authority_version=3,
    )
    service = GoogleDriveRefreshAuthorizationService(
        connection_factory,
        current_documents=state,
        clock=FrozenClock(NOW),
    )
    return authority, objects, state, refresh, evidence, reconciliation, service


def test_current_grounded_refresh_restores_access_and_releases_ready_routes(
    connection_factory,
    postgres_database_url: str,
) -> None:
    authority, objects, _, refresh, evidence, reconciliation, service = _pending(connection_factory)
    assert not service.grounding_complete(reconciliation)
    ExactGroundingWorker(connection_factory, evidence, clock=FrozenClock(NOW)).run_batch(
        worker_id="drive-grounder",
        limit=100,
        lease_until=NOW + timedelta(minutes=1),
    )
    assert service.grounding_complete(reconciliation)

    restored = service.restore(
        refresh,
        reconciliation,
        authority=authority,
        objects=objects,
        principal=_principal(),
        authority_version=3,
    )
    replay = service.restore(
        refresh,
        reconciliation,
        authority=authority,
        objects=objects,
        principal=_principal(),
        authority_version=3,
    )

    assert replay == restored
    assert restored.selection_digest == refresh.selection.selection_digest
    assert restored.ready_route_event_ids == tuple(sorted(reconciliation.bridge.route_event_ids))
    assert len(restored.ready_evidence_ids) == len(reconciliation.bridge.grounding_work_ids)
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT authority_version, access_state FROM ingestion.scope_authorization_heads "
            "WHERE tenant_id=%s AND source_instance_id=%s AND scope_kind='primary' "
            "AND reference_namespace='google_drive.file.id' AND reference_value='doc-child'",
            (str(authority.tenant_id), str(authority.source_instance_id)),
        ).fetchone() == (3, "allowed")
        assert connection.execute(
            "SELECT current_state, count(*) FROM ingestion.grounding_readiness_work "
            "GROUP BY current_state"
        ).fetchall() == [("READY_FOR_THINK", len(reconciliation.bridge.grounding_work_ids))]
    assert all(
        evidence.get(TENANT, evidence_id, _principal()) is not None
        for evidence_id in restored.ready_evidence_ids
    )


def test_ungrounded_refresh_cannot_restore_file_scope(
    connection_factory,
    postgres_database_url: str,
) -> None:
    authority, objects, _, refresh, _, reconciliation, service = _pending(connection_factory)

    assert not service.grounding_complete(reconciliation)

    with pytest.raises(ValueError, match="grounding is not complete"):
        service.restore(
            refresh,
            reconciliation,
            authority=authority,
            objects=objects,
            principal=_principal(),
            authority_version=3,
        )

    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT authority_version, access_state FROM ingestion.scope_authorization_heads "
            "WHERE reference_namespace='google_drive.file.id' AND reference_value='doc-child'"
        ).fetchone() == (2, "revoked")


def test_stale_refresh_selection_cannot_restore_access(
    connection_factory,
    postgres_database_url: str,
) -> None:
    authority, objects, state, refresh, evidence, reconciliation, service = _pending(
        connection_factory
    )
    ExactGroundingWorker(connection_factory, evidence, clock=FrozenClock(NOW)).run_batch(
        worker_id="drive-grounder",
        limit=100,
        lease_until=NOW + timedelta(minutes=1),
    )
    selected = refresh.selection
    state.select_current(
        authority,
        selected.document_receipt,
        selected.permission_receipt,
        selected.root_receipt,
        selected.permission_policy.model_copy(update={"policy_version": "superseding-v2"}),
        observed_at=NOW + timedelta(minutes=2),
        expected_previous_digest=selected.selection_digest,
        objects=objects,
        now=NOW + timedelta(minutes=2),
    )

    with pytest.raises(ValueError, match="not the current document selection"):
        service.restore(
            refresh,
            reconciliation,
            authority=authority,
            objects=objects,
            principal=_principal(),
            authority_version=3,
        )

    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT authority_version, access_state FROM ingestion.scope_authorization_heads "
            "WHERE reference_namespace='google_drive.file.id' AND reference_value='doc-child'"
        ).fetchone() == (2, "revoked")
