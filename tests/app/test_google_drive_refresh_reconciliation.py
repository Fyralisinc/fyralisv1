from __future__ import annotations

from datetime import timedelta

import psycopg
import pytest

from fyralis.app.google_drive_refresh_reconciliation import (
    GoogleDriveRefreshReconciliationService,
)
from fyralis.app.google_drive_tracked_refresh import GoogleDriveTrackedRefreshService
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock
from tests.app.test_google_drive_document_projection import (
    TENANT,
    _principal,
    _register_source,
)
from tests.app.test_google_drive_tracked_refresh import NOW, _RefreshClient, _setup


def _refresh(connection_factory):
    (
        authority,
        objects,
        broker,
        root_receipt,
        fence,
        _,
        _,
        policy,
        state,
        _,
        _,
        plan,
    ) = _setup(connection_factory)
    receipt = GoogleDriveTrackedRefreshService(
        client=_RefreshClient(fence),
        documents=state,
        objects=objects,
        broker=broker,
        connect=connection_factory,
        clock=FrozenClock(NOW),
    ).refresh(
        plan,
        action_sequence=0,
        root_receipt=root_receipt,
        authority=authority,
        permission_policy=policy,
        authority_version=1,
        observed_at=NOW + timedelta(minutes=1),
        now=NOW + timedelta(minutes=1),
    )
    return authority, objects, state, receipt


def test_current_refresh_projects_only_guarded_pending_grounding(
    connection_factory,
    postgres_database_url: str,
) -> None:
    authority, objects, state, refresh = _refresh(connection_factory)
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    _register_source(evidence)
    service = GoogleDriveRefreshReconciliationService(
        connection_factory,
        evidence,
        current_documents=state,
        clock=FrozenClock(NOW),
    )

    first = service.reconcile(
        refresh,
        authority=authority,
        objects=objects,
        principal=_principal(),
        command_id="drive-refresh-doc-child-v1",
        source_authority_version=2,
    )
    replay = service.reconcile(
        refresh,
        authority=authority,
        objects=objects,
        principal=_principal(),
        command_id="drive-refresh-doc-child-v1",
        source_authority_version=2,
    )

    assert replay == first
    assert first.refresh_plan_digest == refresh.plan_digest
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
            "SELECT reference_value, authority_version, access_state "
            "FROM ingestion.scope_authorization_heads"
        ).fetchall() == [("doc-child", 1, "revoked")]


def test_reconciliation_rejects_stale_refresh_or_unauthorized_principal_before_evidence(
    connection_factory,
    postgres_database_url: str,
) -> None:
    authority, objects, state, refresh = _refresh(connection_factory)
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    _register_source(evidence)
    service = GoogleDriveRefreshReconciliationService(
        connection_factory,
        evidence,
        current_documents=state,
        clock=FrozenClock(NOW),
    )

    stale = refresh.model_copy(
        update={
            "selection": refresh.selection.model_copy(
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
            command_id="drive-refresh-stale",
            source_authority_version=2,
        )
    with pytest.raises(ValueError, match="lacks current document authorization"):
        service.reconcile(
            refresh,
            authority=authority,
            objects=objects,
            principal=_principal(allowed=False),
            command_id="drive-refresh-denied",
            source_authority_version=2,
        )

    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (0,)
        assert connection.execute("SELECT count(*) FROM evidence.route_outbox").fetchone() == (0,)


def test_locked_current_adaptation_fences_every_current_head(
    connection_factory,
    postgres_database_url: str,
) -> None:
    authority, objects, state, refresh = _refresh(connection_factory)
    key = (
        str(authority.tenant_id),
        str(authority.source_instance_id),
        authority.connector_installation_id,
    )

    def assert_update_lock_is_blocked(query: str, parameters: tuple[object, ...]) -> None:
        with (
            psycopg.connect(postgres_database_url) as connection,
            pytest.raises(psycopg.errors.LockNotAvailable),
        ):
            connection.execute(query, parameters).fetchone()

    with state.locked_current_adaptation(authority, refresh.file_id, objects=objects) as current:
        assert current is not None
        assert_update_lock_is_blocked(
            "SELECT 1 FROM connector_runtime.ingestion_installations "
            "WHERE tenant_id=%s AND source_instance_id=%s "
            "AND connector_installation_id=%s FOR UPDATE NOWAIT",
            key,
        )
        assert_update_lock_is_blocked(
            "SELECT 1 FROM connector_runtime.current_google_drive_root_custody "
            "WHERE tenant_id=%s AND source_instance_id=%s "
            "AND connector_installation_id=%s AND root_file_id=%s FOR UPDATE NOWAIT",
            (*key, refresh.selection.selected_root_file_id),
        )
        assert_update_lock_is_blocked(
            "SELECT 1 FROM connector_runtime.current_google_drive_document_state "
            "WHERE tenant_id=%s AND source_instance_id=%s "
            "AND connector_installation_id=%s AND file_id=%s FOR UPDATE NOWAIT",
            (*key, refresh.file_id),
        )
