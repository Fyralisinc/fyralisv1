from __future__ import annotations

from datetime import timedelta

import psycopg

from fyralis.app.google_drive_current_authorization import (
    GoogleDriveCurrentDocumentAuthorizationService,
)
from fyralis.app.google_drive_current_file_acquisition import (
    GoogleDriveCurrentFileAcquisitionV1,
    GoogleDrivePostPromotionFileResultV1,
)
from fyralis.app.google_drive_lifecycle_journal import GoogleDriveLifecycleJournal
from fyralis.app.google_drive_lifecycle_successor_state import (
    PostgresGoogleDriveLifecycleSuccessorState,
)
from fyralis.app.google_drive_new_document_authorization import (
    GoogleDriveNewDocumentAuthorizationService,
)
from fyralis.app.google_drive_newly_visible_document import GoogleDriveNewlyVisibleDocumentService
from fyralis.app.google_drive_post_promotion_authorization import (
    GoogleDrivePostPromotionAuthorizationWorker,
)
from fyralis.app.google_drive_post_promotion_work import PostgresGoogleDrivePostPromotionWork
from fyralis.app.google_drive_refresh_authorization import GoogleDriveRefreshAuthorizationService
from fyralis.app.grounding import ExactGroundingWorker
from fyralis.connectors import (
    GoogleDrivePermissionBindingV1,
    PostgresGoogleDriveDocumentState,
    google_drive_authority_digest_v1,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock
from tests.app.test_google_drive_document_projection import _principal, _register_source
from tests.app.test_google_drive_newly_visible_document import (
    _FenceClient,
    _new_document_fence,
    _promoted_entry,
)
from tests.app.test_google_drive_post_promotion_reconciliation import _worker
from tests.app.test_google_drive_post_promotion_work import _record_historical_completion
from tests.app.test_google_drive_promoted_refresh import _promoted_refresh
from tests.app.test_google_drive_tracked_refresh import NOW
from tests.connectors.test_google_drive_permission_entitlement import _policy


def _authorization_worker(connection_factory, work, documents, evidence):
    return GoogleDrivePostPromotionAuthorizationWorker(
        work=work,
        reconciliation=_worker(connection_factory, work, documents, evidence),
        tracked=GoogleDriveRefreshAuthorizationService(
            connection_factory,
            current_documents=documents,
            clock=FrozenClock(NOW),
        ),
        new_documents=GoogleDriveNewDocumentAuthorizationService(
            connection_factory,
            current_documents=documents,
            clock=FrozenClock(NOW),
        ),
        current_files=GoogleDriveCurrentDocumentAuthorizationService(
            connection_factory,
            current_documents=documents,
            clock=FrozenClock(NOW),
        ),
    )


def test_completed_refresh_waits_for_grounding_then_authorizes_idempotently(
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
        worker_id="tracked-authorization-effect",
        lease_until=NOW + timedelta(minutes=1),
    )
    assert claim is not None
    work.complete(
        claim,
        GoogleDrivePostPromotionFileResultV1(
            plan_digest=claim.plan_digest,
            action_sequence=claim.action_sequence,
            file_id=claim.file_id,
            input_digest=claim.input_digest,
            promotion_digest=claim.promotion_digest,
            acquisition=GoogleDriveCurrentFileAcquisitionV1(
                file_id=claim.file_id,
                outcome="selected",
                selection=refreshed.selection,
            ),
        ),
    )
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    _register_source(evidence)
    worker = _authorization_worker(connection_factory, work, documents, evidence)

    pending = worker.authorize_completed(
        tenant_id=authority.tenant_id,
        plan_digest=promotion.plan_digest,
        authority=authority,
        objects=objects,
        principal=_principal(),
    )

    assert len(pending.items) == 1
    assert pending.items[0].outcome == "pending_grounding"
    assert pending.items[0].authorization is None
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT authority_version, access_state FROM ingestion.scope_authorization_heads "
            "WHERE reference_namespace='google_drive.file.id' "
            "AND reference_value='doc-child'"
        ).fetchone() == (2, "revoked")

    ExactGroundingWorker(connection_factory, evidence, clock=FrozenClock(NOW)).run_batch(
        worker_id="drive-grounder",
        limit=100,
        lease_until=NOW + timedelta(minutes=1),
    )
    authorized = worker.authorize_completed(
        tenant_id=authority.tenant_id,
        plan_digest=promotion.plan_digest,
        authority=authority,
        objects=objects,
        principal=_principal(),
    )
    replay = worker.authorize_completed(
        tenant_id=authority.tenant_id,
        plan_digest=promotion.plan_digest,
        authority=authority,
        objects=objects,
        principal=_principal(),
    )

    assert replay == authorized
    assert authorized.items[0].outcome == "authorized"
    assert authorized.items[0].authorization is not None
    assert authorized.items[0].authorization.schema_version == (
        "google-drive-current-document-authorization-result-v1"
    )
    assert authorized.items[0].authorization.authorization.authority_version == 3
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT authority_version, access_state FROM ingestion.scope_authorization_heads "
            "WHERE reference_namespace='google_drive.file.id' "
            "AND reference_value='doc-child'"
        ).fetchone() == (3, "allowed")


def test_completed_new_document_uses_frozen_authority_version_after_grounding(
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
        worker_id="new-document-authorization-effect",
        lease_until=NOW + timedelta(minutes=1),
    )
    assert claim is not None
    _record_historical_completion(connection_factory, claim, selected)
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    _register_source(evidence)
    worker = _authorization_worker(connection_factory, work, documents, evidence)

    pending = worker.authorize_completed(
        tenant_id=authority.tenant_id,
        plan_digest=promotion.plan_digest,
        authority=authority,
        objects=objects,
        principal=_principal(),
    )
    assert pending.items[0].outcome == "pending_grounding"

    ExactGroundingWorker(connection_factory, evidence, clock=FrozenClock(NOW)).run_batch(
        worker_id="drive-grounder",
        limit=100,
        lease_until=NOW + timedelta(minutes=1),
    )
    authorized = worker.authorize_completed(
        tenant_id=authority.tenant_id,
        plan_digest=promotion.plan_digest,
        authority=authority,
        objects=objects,
        principal=_principal(),
    )

    assert authorized.items[0].work_kind == "acquire_new_document"
    assert authorized.items[0].outcome == "authorized"
    assert authorized.items[0].authorization is not None
    assert authorized.items[0].authorization.authorization.authority_version == 7
