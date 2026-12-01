from __future__ import annotations

import hashlib
import json
from datetime import timedelta

import pytest
from psycopg.types.json import Jsonb

from fyralis.app.google_drive_current_file_acquisition import (
    GoogleDriveCurrentFileAcquisitionV1,
    GoogleDrivePostPromotionFileResultV1,
)
from fyralis.app.google_drive_lifecycle_journal import GoogleDriveLifecycleJournal
from fyralis.app.google_drive_lifecycle_successor_state import (
    PostgresGoogleDriveLifecycleSuccessorState,
)
from fyralis.app.google_drive_newly_visible_document import (
    GoogleDriveNewlyVisibleDocumentService,
)
from fyralis.app.google_drive_post_promotion_work import (
    PostgresGoogleDrivePostPromotionWork,
    _work_from_payload,
)
from fyralis.app.google_drive_successor_promotion import (
    GoogleDriveLifecycleSuccessorPromotionService,
)
from fyralis.connectors import (
    GoogleDrivePermissionBindingV1,
    PostgresGoogleDriveDocumentState,
    PostgresGoogleDriveRootCustody,
    google_drive_authority_digest_v1,
)
from fyralis.foundation import FrozenClock
from tests.app.test_google_drive_custodied_membership import _successor_receipt
from tests.app.test_google_drive_lifecycle_action_worker import _worker
from tests.app.test_google_drive_lifecycle_journal import _mixed_plan
from tests.app.test_google_drive_newly_visible_document import (
    _FenceClient,
    _new_document_fence,
    _promoted_entry,
)
from tests.app.test_google_drive_promoted_refresh import _promoted_refresh
from tests.app.test_google_drive_tracked_refresh import NOW, _setup
from tests.connectors.test_google_drive_permission_entitlement import _policy


def _record_historical_completion(connection_factory, claim, result) -> None:
    payload = result.model_dump(mode="json")
    digest = hashlib.sha256(
        json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    with connection_factory() as connection:
        connection.execute(
            "UPDATE connector_runtime.google_drive_post_promotion_work "
            "SET work_state='COMPLETE', lease_owner=NULL, lease_expires_at=NULL, "
            "result_digest=%s, result_payload=%s, completed_at=%s "
            "WHERE tenant_id=%s AND plan_digest=%s AND change_sequence=%s",
            (
                digest,
                Jsonb(payload),
                NOW,
                str(claim.tenant_id),
                claim.plan_digest,
                claim.action_sequence,
            ),
        )


@pytest.mark.parametrize(
    ("mime_type", "scheduled"),
    [
        ("application/vnd.google-apps.document", True),
        ("application/vnd.google-apps.spreadsheet", True),
        ("application/pdf", True),
        ("text/plain", True),
        ("application/vnd.google-apps.folder", False),
        ("application/octet-stream", False),
    ],
)
def test_newly_visible_work_uses_supported_content_families(
    connection_factory,
    mime_type: str,
    scheduled: bool,
) -> None:
    _, _, _, _, _, plan, membership, promotion = _promoted_entry(connection_factory)
    discovered = membership.resolution.discovered_file
    assert discovered is not None
    candidate = membership.model_copy(
        update={
            "resolution": membership.resolution.model_copy(
                update={"discovered_file": discovered.model_copy(update={"mime_type": mime_type})}
            )
        }
    )

    result = _work_from_payload(
        candidate.model_dump(mode="json"),
        promotion,
        selected_root_file_id=plan.root_file_id,
    )

    assert (result is not None) is scheduled


def test_tracked_refresh_work_is_derived_leased_completed_and_replayed(
    connection_factory,
) -> None:
    (
        authority,
        objects,
        _,
        _,
        _,
        refreshed,
        _,
        plan,
        _,
        promotion,
        _,
        policy,
    ) = _promoted_refresh(connection_factory)
    state = PostgresGoogleDrivePostPromotionWork(
        connection_factory,
        journal=GoogleDriveLifecycleJournal(connection_factory),
        successors=PostgresGoogleDriveLifecycleSuccessorState(connection_factory),
        clock=FrozenClock(NOW),
    )

    prepared = state.prepare(
        plan,
        promotion=promotion,
        authority=authority,
        permission_policy=policy,
        source_authority_version=3,
        objects=objects,
    )
    replay = state.prepare(
        plan,
        promotion=promotion,
        authority=authority,
        permission_policy=policy,
        source_authority_version=3,
        objects=objects,
    )
    with pytest.raises(ValueError, match="work identity collided"):
        state.prepare(
            plan,
            promotion=promotion,
            authority=authority,
            permission_policy=policy.model_copy(update={"policy_version": "changed-policy"}),
            source_authority_version=3,
            objects=objects,
        )
    with pytest.raises(ValueError, match="work identity collided"):
        state.prepare(
            plan,
            promotion=promotion,
            authority=authority,
            permission_policy=policy,
            source_authority_version=4,
            objects=objects,
        )
    claim = state.claim(
        tenant_id=authority.tenant_id,
        plan_digest=promotion.plan_digest,
        worker_id="post-promotion-worker",
        lease_until=NOW + timedelta(minutes=1),
    )
    assert claim is not None
    unified = GoogleDrivePostPromotionFileResultV1(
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
    )
    completion = state.complete(claim, unified)
    completion_replay = state.complete(claim, unified)

    assert replay == prepared
    assert prepared.work_count == 1
    assert claim.work_kind == "refresh_tracked_file"
    assert claim.observed_at == NOW
    assert claim.permission_policy == policy
    assert claim.source_authority_version == 3
    assert claim.input.schema_version == "google-drive-tracked-continuation-result-v1"
    assert completion.result == unified
    assert completion_replay == completion
    assert completion.source_authority_version == 3
    assert (
        state.claim(
            tenant_id=authority.tenant_id,
            plan_digest=promotion.plan_digest,
            worker_id="post-promotion-replay",
            lease_until=NOW + timedelta(minutes=2),
        )
        is None
    )
    assert state.completed_results(
        tenant_id=authority.tenant_id,
        plan_digest=promotion.plan_digest,
    ) == (completion,)


def test_new_document_work_is_derived_and_lease_expiry_is_recoverable(
    connection_factory,
) -> None:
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
    documents = PostgresGoogleDriveDocumentState(connection_factory)
    policy = _policy(
        authority,
        google_drive_authority_digest_v1(authority),
        GoogleDrivePermissionBindingV1(
            permission_id="user-1",
            grantee_type="user",
            fyralis_subject_id="principal-alice",
        ),
    )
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
        observed_at=NOW + timedelta(minutes=1),
        now=NOW + timedelta(minutes=1),
    )
    first_clock = FrozenClock(NOW)
    state = PostgresGoogleDrivePostPromotionWork(
        connection_factory,
        journal=GoogleDriveLifecycleJournal(connection_factory),
        successors=PostgresGoogleDriveLifecycleSuccessorState(connection_factory),
        clock=first_clock,
    )
    prepared = state.prepare(
        plan,
        promotion=promotion,
        authority=authority,
        permission_policy=policy,
        source_authority_version=2,
        objects=objects,
    )
    first = state.claim(
        tenant_id=authority.tenant_id,
        plan_digest=promotion.plan_digest,
        worker_id="crashed-worker",
        lease_until=NOW + timedelta(seconds=30),
    )
    assert first is not None

    recovered = PostgresGoogleDrivePostPromotionWork(
        connection_factory,
        journal=GoogleDriveLifecycleJournal(connection_factory),
        successors=PostgresGoogleDriveLifecycleSuccessorState(connection_factory),
        clock=FrozenClock(NOW + timedelta(minutes=1)),
    ).claim(
        tenant_id=authority.tenant_id,
        plan_digest=promotion.plan_digest,
        worker_id="recovery-worker",
        lease_until=NOW + timedelta(minutes=2),
    )
    assert recovered is not None
    unified = GoogleDrivePostPromotionFileResultV1(
        plan_digest=recovered.plan_digest,
        action_sequence=recovered.action_sequence,
        file_id=recovered.file_id,
        input_digest=recovered.input_digest,
        promotion_digest=recovered.promotion_digest,
        acquisition=GoogleDriveCurrentFileAcquisitionV1(
            file_id=recovered.file_id,
            outcome="selected",
            selection=selected.selection,
        ),
    )
    completion = state.complete(recovered, unified)

    assert prepared.work_count == 1
    assert recovered.work_kind == "acquire_new_document"
    assert recovered.observed_at == NOW
    assert recovered.permission_policy == policy
    assert recovered.source_authority_version == 2
    assert recovered.attempt_number == 2
    assert completion.result == unified
    assert completion.source_authority_version == 2


def test_post_promotion_work_rejects_colliding_result(connection_factory) -> None:
    (
        authority,
        objects,
        _,
        _,
        _,
        refreshed,
        _,
        plan,
        _,
        promotion,
        _,
        policy,
    ) = _promoted_refresh(connection_factory)
    state = PostgresGoogleDrivePostPromotionWork(
        connection_factory,
        journal=GoogleDriveLifecycleJournal(connection_factory),
        successors=PostgresGoogleDriveLifecycleSuccessorState(connection_factory),
        clock=FrozenClock(NOW),
    )
    state.prepare(
        plan,
        promotion=promotion,
        authority=authority,
        permission_policy=policy,
        source_authority_version=3,
        objects=objects,
    )
    claim = state.claim(
        tenant_id=authority.tenant_id,
        plan_digest=promotion.plan_digest,
        worker_id="post-promotion-worker",
        lease_until=NOW + timedelta(minutes=1),
    )
    assert claim is not None
    unified = GoogleDrivePostPromotionFileResultV1(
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
    )
    state.complete(claim, unified)

    with pytest.raises(ValueError, match="result collided"):
        state.complete(
            claim,
            unified.model_copy(
                update={
                    "acquisition": unified.acquisition.model_copy(
                        update={
                            "selection": refreshed.selection.model_copy(
                                update={"observed_at": NOW + timedelta(seconds=1)}
                            )
                        }
                    )
                }
            ),
        )


def test_post_promotion_work_rejects_new_legacy_completion_but_reads_history(
    connection_factory,
) -> None:
    authority, objects, _, _, _, refreshed, _, plan, _, promotion, _, policy = _promoted_refresh(
        connection_factory
    )
    state = PostgresGoogleDrivePostPromotionWork(
        connection_factory,
        journal=GoogleDriveLifecycleJournal(connection_factory),
        successors=PostgresGoogleDriveLifecycleSuccessorState(connection_factory),
        clock=FrozenClock(NOW),
    )
    state.prepare(
        plan,
        promotion=promotion,
        authority=authority,
        permission_policy=policy,
        source_authority_version=3,
        objects=objects,
    )
    claim = state.claim(
        tenant_id=authority.tenant_id,
        plan_digest=promotion.plan_digest,
        worker_id="legacy-result-worker",
        lease_until=NOW + timedelta(minutes=1),
    )
    assert claim is not None
    with pytest.raises(ValueError, match=r"legacy .* completions are not accepted"):
        state.complete(claim, refreshed)  # type: ignore[arg-type]

    _record_historical_completion(connection_factory, claim, refreshed)

    assert (
        state.completed_results(
            tenant_id=authority.tenant_id,
            plan_digest=promotion.plan_digest,
        )[0].result
        == refreshed
    )


def test_post_promotion_preparation_rejects_unbound_promotion(connection_factory) -> None:
    authority, objects, _, _, _, _, _, plan, _, promotion, _, policy = _promoted_refresh(
        connection_factory
    )
    state = PostgresGoogleDrivePostPromotionWork(
        connection_factory,
        journal=GoogleDriveLifecycleJournal(connection_factory),
        successors=PostgresGoogleDriveLifecycleSuccessorState(connection_factory),
        clock=FrozenClock(NOW),
    )

    with pytest.raises(ValueError, match="promotion lineage is invalid"):
        state.prepare(
            plan,
            promotion=promotion.model_copy(update={"successor_root_receipt_digest": "f" * 64}),
            authority=authority,
            permission_policy=policy,
            source_authority_version=3,
            objects=objects,
        )


def test_post_promotion_claim_rejects_tampered_persisted_input(connection_factory) -> None:
    authority, objects, _, _, _, _, _, plan, _, promotion, _, policy = _promoted_refresh(
        connection_factory
    )
    state = PostgresGoogleDrivePostPromotionWork(
        connection_factory,
        journal=GoogleDriveLifecycleJournal(connection_factory),
        successors=PostgresGoogleDriveLifecycleSuccessorState(connection_factory),
        clock=FrozenClock(NOW),
    )
    state.prepare(
        plan,
        promotion=promotion,
        authority=authority,
        permission_policy=policy,
        source_authority_version=3,
        objects=objects,
    )
    with connection_factory() as connection:
        connection.execute(
            """
            UPDATE connector_runtime.google_drive_post_promotion_work
            SET input_digest=%s
            WHERE tenant_id=%s AND plan_digest=%s
            """,
            ("f" * 64, str(authority.tenant_id), promotion.plan_digest),
        )

    with pytest.raises(ValueError, match="persisted lineage is invalid"):
        state.claim(
            tenant_id=authority.tenant_id,
            plan_digest=promotion.plan_digest,
            worker_id="post-promotion-worker",
            lease_until=NOW + timedelta(minutes=1),
        )


def test_prepare_omits_restriction_results_from_mixed_plan(connection_factory) -> None:
    authority, objects, broker, prior, _, _, _, _, documents, _, stable, _ = _setup(
        connection_factory
    )
    plan = _mixed_plan(authority, stable)
    journal = GoogleDriveLifecycleJournal(connection_factory, clock=FrozenClock(NOW))
    journal.admit(plan, stable=stable, authority=authority)
    roots = PostgresGoogleDriveRootCustody(connection_factory)
    successor = _successor_receipt(
        authority,
        objects,
        broker,
        include_doc_child=True,
        include_doc_new=True,
    )
    worker = _worker(
        connection_factory,
        journal=journal,
        roots=roots,
        documents=documents,
        objects=objects,
    )
    worker.run_once(
        tenant_id=authority.tenant_id,
        plan=plan,
        stable=stable,
        prior_root_receipt=prior,
        authority=authority,
        authority_version=2,
        objects=objects,
        worker_id="restriction-worker",
        lease_until=NOW + timedelta(minutes=1),
    )
    successors = PostgresGoogleDriveLifecycleSuccessorState(connection_factory)
    successors.stage(
        plan,
        prior_root_receipt=prior,
        successor_root_receipt=successor,
        authority=authority,
        objects=objects,
    )
    for index in range(2):
        worker.run_once(
            tenant_id=authority.tenant_id,
            plan=plan,
            stable=stable,
            prior_root_receipt=prior,
            authority=authority,
            authority_version=2,
            objects=objects,
            worker_id=f"successor-worker-{index}",
            lease_until=NOW + timedelta(minutes=1),
        )
    promotion = GoogleDriveLifecycleSuccessorPromotionService(
        roots=roots,
        journal=journal,
        objects=objects,
        successors=successors,
    ).promote(
        plan,
        prior_root_receipt=prior,
        authority=authority,
        now=NOW,
    )
    state = PostgresGoogleDrivePostPromotionWork(
        connection_factory,
        journal=journal,
        successors=successors,
        clock=FrozenClock(NOW),
    )

    prepared = state.prepare(
        plan,
        promotion=promotion,
        authority=authority,
        permission_policy=_policy(authority, google_drive_authority_digest_v1(authority)),
        source_authority_version=2,
        objects=objects,
    )

    assert prepared.work_count == 2


def test_post_promotion_work_has_fail_closed_tenant_policy(connection_factory) -> None:
    with connection_factory() as connection:
        row = connection.execute(
            """
            SELECT relation.relrowsecurity, policy.qual, policy.with_check
            FROM pg_class AS relation
            JOIN pg_namespace AS namespace ON namespace.oid = relation.relnamespace
            JOIN pg_policies AS policy
              ON policy.schemaname=namespace.nspname
             AND policy.tablename=relation.relname
            WHERE namespace.nspname='connector_runtime'
              AND relation.relname='google_drive_post_promotion_work'
              AND policy.policyname='fyralis_tenant_isolation'
            """
        ).fetchone()

    assert row is not None and row[0] is True
    assert "fyralis.tenant_id" in row[1] and "tenant_id" in row[1]
    assert "fyralis.tenant_id" in row[2] and "tenant_id" in row[2]
