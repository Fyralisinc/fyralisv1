from __future__ import annotations

import hashlib
import json
from datetime import timedelta

import psycopg

from fyralis.app.google_drive_current_file_acquisition import (
    GoogleDriveCurrentFileAcquisitionV1,
    GoogleDrivePostPromotionFileResultV1,
)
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
from fyralis.app.google_drive_post_promotion_authorization import (
    GoogleDrivePostPromotionAuthorizationWorker,
)
from fyralis.app.google_drive_post_promotion_reconciliation import (
    GoogleDriveCurrentFileReconciliationService,
    GoogleDrivePostPromotionReconciliationWorker,
)
from fyralis.app.google_drive_post_promotion_work import (
    GoogleDrivePostPromotionCompletionV1,
    PostgresGoogleDrivePostPromotionWork,
)
from fyralis.app.google_drive_refresh_reconciliation import (
    GoogleDriveRefreshReconciliationService,
)
from fyralis.connectors import (
    GoogleDriveMixedNormalizationStatusV1,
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
from tests.app.test_google_drive_post_promotion_work import _record_historical_completion
from tests.app.test_google_drive_promoted_refresh import _promoted_refresh
from tests.app.test_google_drive_tracked_refresh import NOW
from tests.connectors.test_google_drive_mixed_content_adapter import _inputs
from tests.connectors.test_google_drive_permission_entitlement import _policy


class _CompletedWork:
    def __init__(self, completion):
        self.completion = completion

    def completed_results(self, **kwargs):
        return (self.completion,)


class _UnusedAuthorization:
    def grounding_complete(self, *args, **kwargs):
        raise AssertionError("parked result cannot inspect grounding")

    def restore(self, *args, **kwargs):
        raise AssertionError("parked result cannot restore authorization")

    def authorize(self, *args, **kwargs):
        raise AssertionError("parked result cannot authorize")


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
        current_files=GoogleDriveCurrentFileReconciliationService(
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
    assert first.items[0].outcome == "pending_grounding"
    assert first.items[0].reconciliation is not None
    assert first.items[0].reconciliation.schema_version == (
        "google-drive-current-file-reconciliation-receipt-v1"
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
    _record_historical_completion(connection_factory, claim, selected)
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
    assert result.items[0].outcome == "pending_grounding"
    assert result.items[0].reconciliation is not None
    assert result.items[0].reconciliation.schema_version == (
        "google-drive-new-document-reconciliation-receipt-v1"
    )


def test_parked_unified_result_terminalizes_without_projection(connection_factory) -> None:
    normalized, permission, file, _, authority, _, objects = _inputs()
    provisional = normalized.model_copy(
        update={
            "status": GoogleDriveMixedNormalizationStatusV1.OCR_REQUIRED,
            "blocks": (),
            "structural_content_digest": hashlib.sha256(b"[]").hexdigest(),
            "normalization_digest": "0" * 64,
        }
    )
    payload = provisional.model_dump(mode="python")
    payload["normalization_digest"] = hashlib.sha256(
        json.dumps(
            provisional.model_dump(mode="json", exclude={"normalization_digest"}),
            ensure_ascii=True,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
    parked = type(normalized).model_validate(
        payload,
        strict=True,
    )
    result = GoogleDrivePostPromotionFileResultV1(
        plan_digest="a" * 64,
        action_sequence=0,
        file_id=file.file_id,
        input_digest="b" * 64,
        promotion_digest="c" * 64,
        acquisition=GoogleDriveCurrentFileAcquisitionV1(
            file_id=file.file_id,
            outcome="parked",
            normalization=parked,
            file_receipt=file,
            permission_receipt=permission,
        ),
    )
    completion = GoogleDrivePostPromotionCompletionV1(
        tenant_id=authority.tenant_id,
        plan_digest=result.plan_digest,
        action_sequence=result.action_sequence,
        work_kind="refresh_tracked_file",
        file_id=result.file_id,
        attempt_number=1,
        result_digest="d" * 64,
        result=result,
        source_authority_version=3,
        completed_at=NOW,
    )
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    work = _CompletedWork(completion)
    worker = _worker(
        connection_factory,
        work,
        PostgresGoogleDriveDocumentState(connection_factory),
        evidence,
    )

    reconciled = worker.reconcile_completed(
        tenant_id=authority.tenant_id,
        plan_digest=result.plan_digest,
        authority=authority,
        objects=objects,
        principal=_principal(),
    )

    assert len(reconciled.items) == 1
    assert reconciled.items[0].outcome == "parked"
    assert reconciled.items[0].reconciliation is None
    authorized = GoogleDrivePostPromotionAuthorizationWorker(
        work=work,
        reconciliation=worker,
        tracked=_UnusedAuthorization(),
        new_documents=_UnusedAuthorization(),
    ).authorize_completed(
        tenant_id=authority.tenant_id,
        plan_digest=result.plan_digest,
        authority=authority,
        objects=objects,
        principal=_principal(),
    )
    assert authorized.items[0].outcome == "parked"
    assert authorized.items[0].authorization is None
    assert evidence.claim_outbox(TENANT, "think-worker", 100, NOW + timedelta(minutes=1)) == ()
