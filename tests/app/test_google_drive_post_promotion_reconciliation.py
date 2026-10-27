from __future__ import annotations

from datetime import timedelta

import psycopg

from fyralis.app.google_drive_lifecycle_journal import GoogleDriveLifecycleJournal
from fyralis.app.google_drive_lifecycle_successor_state import (
    PostgresGoogleDriveLifecycleSuccessorState,
)
from fyralis.app.google_drive_new_document_reconciliation import (
    GoogleDriveNewDocumentReconciliationService,
)
from fyralis.app.google_drive_newly_visible_document import (
    GoogleDriveNewlyVisibleDocumentService,
)
from fyralis.app.google_drive_post_promotion_reconciliation import (
    GoogleDrivePostPromotionReconciliationWorker,
)
from fyralis.app.google_drive_post_promotion_work import (
    PostgresGoogleDrivePostPromotionWork,
)
from fyralis.app.google_drive_refresh_reconciliation import (
    GoogleDriveRefreshReconciliationService,
)
from fyralis.connectors import (
    GoogleDrivePermissionBindingV1,
    PostgresGoogleDriveDocumentState,
    google_drive_authority_digest_v1,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock
from tests.app.test_google_drive_document_projection import TENANT, _principal, _register_source
from tests.app.test_google_drive_newly_visible_document import (
    _FenceClient,
    _new_document_fence,
    _promoted_entry,
)
from tests.app.test_google_drive_promoted_refresh import _promoted_refresh
from tests.app.test_google_drive_tracked_refresh import NOW
from tests.connectors.test_google_drive_permission_entitlement import _policy


def _worker(connection_factory, work, documents, evidence):
    return GoogleDrivePostPromotionReconciliationWorker(
        work=work,
        tracked=GoogleDriveRefreshReconciliationService(
            connection_factory,
            evidence,
            current_documents=documents,
            clock=FrozenClock(NOW),
        ),
        new_documents=GoogleDriveNewDocumentReconciliationService(
            connection_factory,
            evidence,
            current_documents=documents,
            clock=FrozenClock(NOW),
        ),
    )


def test_completed_tracked_refresh_reconciles_idempotently_but_stays_unready(
    connection_factory,
    postgres_database_url: str,
) -> None:
    authority, objects, _, documents, _, refreshed, _, plan, _, promotion, _, policy = (
        _promoted_refresh(connection_factory)
    )
    work = PostgresGoogleDrivePostPromotionWork(
        connection_factory,
        journal=GoogleDriveLifecycleJournal(connection_factory),
        successors=PostgresGoogleDriveLifecycleSuccessorState(connection_factory),
        clock=FrozenClock(NOW),
    )
    work.prepare(
        plan,
        promotion=promotion,
        authority=authority,
        permission_policy=policy,
        source_authority_version=3,
        objects=objects,
    )
    claim = work.claim(
        tenant_id=authority.tenant_id,
        plan_digest=promotion.plan_digest,
        worker_id="completed-tracked-effect",
        lease_until=NOW + timedelta(minutes=1),
    )
    assert claim is not None
    work.complete(claim, refreshed)
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    _register_source(evidence)
    worker = _worker(connection_factory, work, documents, evidence)

    first = worker.reconcile_completed(
        tenant_id=authority.tenant_id,
        plan_digest=promotion.plan_digest,
        authority=authority,
        objects=objects,
        principal=_principal(),
    )
    replay = worker.reconcile_completed(
        tenant_id=authority.tenant_id,
        plan_digest=promotion.plan_digest,
        authority=authority,
        objects=objects,
        principal=_principal(),
    )

    assert replay == first
    assert len(first.items) == 1
    assert first.items[0].work_kind == "refresh_tracked_file"
    assert first.items[0].reconciliation.schema_version == (
        "google-drive-refresh-reconciliation-receipt-v1"
    )
    assert evidence.claim_outbox(TENANT, "think-worker", 100, NOW + timedelta(minutes=2)) == ()
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT current_state, count(*) FROM ingestion.grounding_readiness_work "
            "GROUP BY current_state"
        ).fetchall() == [
            ("PENDING_GROUNDING", len(first.items[0].reconciliation.bridge.route_event_ids))
        ]


def test_completed_new_document_uses_its_frozen_authority_version(
    connection_factory,
) -> None:
    authority, objects, broker, roots, _, plan, membership, promotion = _promoted_entry(
        connection_factory
    )
    policy = _policy(
        authority,
        google_drive_authority_digest_v1(authority),
        GoogleDrivePermissionBindingV1(
            permission_id="user-1",
            grantee_type="user",
            fyralis_subject_id="principal-alice",
        ),
    )
    documents = PostgresGoogleDriveDocumentState(connection_factory)
    selected = GoogleDriveNewlyVisibleDocumentService(
        client=_FenceClient(_new_document_fence(authority, roots, objects)),
        roots=roots,
        documents=documents,
        successors=PostgresGoogleDriveLifecycleSuccessorState(connection_factory),
        objects=objects,
        broker=broker,
    ).acquire(
        plan,
        membership=membership,
        promotion=promotion,
        authority=authority,
        permission_policy=policy,
        observed_at=NOW,
        now=NOW,
    )
    work = PostgresGoogleDrivePostPromotionWork(
        connection_factory,
        journal=GoogleDriveLifecycleJournal(connection_factory),
        successors=PostgresGoogleDriveLifecycleSuccessorState(connection_factory),
        clock=FrozenClock(NOW),
    )
    work.prepare(
        plan,
        promotion=promotion,
        authority=authority,
        permission_policy=policy,
        source_authority_version=7,
        objects=objects,
    )
    claim = work.claim(
        tenant_id=authority.tenant_id,
        plan_digest=promotion.plan_digest,
        worker_id="completed-new-document-effect",
        lease_until=NOW + timedelta(minutes=1),
    )
    assert claim is not None
    work.complete(claim, selected)
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    _register_source(evidence)

    result = _worker(connection_factory, work, documents, evidence).reconcile_completed(
        tenant_id=authority.tenant_id,
        plan_digest=promotion.plan_digest,
        authority=authority,
        objects=objects,
        principal=_principal(),
    )

    assert len(result.items) == 1
    assert result.items[0].work_kind == "acquire_new_document"
    assert result.items[0].source_authority_version == 7
    assert result.items[0].reconciliation.schema_version == (
        "google-drive-new-document-reconciliation-receipt-v1"
    )
