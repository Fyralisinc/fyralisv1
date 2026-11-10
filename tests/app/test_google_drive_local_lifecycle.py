from __future__ import annotations

import hashlib
import json
from datetime import timedelta

import psycopg

from fyralis.app.google_drive_current_authorization import (
    GoogleDriveCurrentDocumentAuthorizationService,
)
from fyralis.app.google_drive_current_file_acquisition import (
    GoogleDriveCurrentFileAcquisitionService,
)
from fyralis.app.google_drive_lifecycle_journal import GoogleDriveLifecycleJournal
from fyralis.app.google_drive_lifecycle_post_promotion import (
    GoogleDriveLifecyclePostPromotionCoordinator,
)
from fyralis.app.google_drive_lifecycle_successor_state import (
    PostgresGoogleDriveLifecycleSuccessorState,
)
from fyralis.app.google_drive_local_lifecycle import GoogleDriveLocalLifecycleRunner
from fyralis.app.google_drive_new_document_authorization import (
    GoogleDriveNewDocumentAuthorizationService,
)
from fyralis.app.google_drive_new_document_reconciliation import (
    GoogleDriveNewDocumentReconciliationService,
)
from fyralis.app.google_drive_post_promotion_authorization import (
    GoogleDrivePostPromotionAuthorizationWorker,
)
from fyralis.app.google_drive_post_promotion_reconciliation import (
    GoogleDriveCurrentFileReconciliationService,
    GoogleDrivePostPromotionReconciliationWorker,
)
from fyralis.app.google_drive_post_promotion_work import PostgresGoogleDrivePostPromotionWork
from fyralis.app.google_drive_post_promotion_worker import GoogleDrivePostPromotionWorker
from fyralis.app.google_drive_refresh_authorization import GoogleDriveRefreshAuthorizationService
from fyralis.app.google_drive_refresh_reconciliation import (
    GoogleDriveRefreshReconciliationService,
)
from fyralis.app.google_drive_successor_promotion import (
    GoogleDriveLifecycleSuccessorPromotionService,
)
from fyralis.app.grounding import ExactGroundingWorker
from fyralis.connectors import PostgresGoogleDriveRootCustody, replay_google_drive_root_custody_v1
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock
from tests.app.test_google_drive_custodied_membership import _successor_receipt
from tests.app.test_google_drive_document_projection import _principal, _register_source
from tests.app.test_google_drive_lifecycle_action_worker import _worker as _action_worker
from tests.app.test_google_drive_lifecycle_journal import _mixed_plan
from tests.app.test_google_drive_newly_visible_document import _FenceClient, _new_document_fence
from tests.app.test_google_drive_tracked_refresh import NOW, _RefreshClient, _setup


def test_local_runner_orders_refresh_through_authorization_and_replays(
    connection_factory,
    postgres_database_url: str,
) -> None:
    (
        authority,
        objects,
        broker,
        prior,
        fence,
        _,
        _,
        policy,
        documents,
        _,
        stable,
        plan,
    ) = _setup(connection_factory)
    journal = GoogleDriveLifecycleJournal(connection_factory, clock=FrozenClock(NOW))
    journal.admit(plan, stable=stable, authority=authority)
    roots = PostgresGoogleDriveRootCustody(connection_factory)
    successors = PostgresGoogleDriveLifecycleSuccessorState(connection_factory)
    successors.stage(
        plan,
        prior_root_receipt=prior,
        successor_root_receipt=_successor_receipt(
            authority,
            objects,
            broker,
            include_doc_child=True,
            include_doc_new=False,
        ),
        authority=authority,
        objects=objects,
    )
    work = PostgresGoogleDrivePostPromotionWork(
        connection_factory,
        journal=journal,
        successors=successors,
        clock=FrozenClock(NOW),
    )
    lifecycle = GoogleDriveLifecyclePostPromotionCoordinator(
        actions=_action_worker(
            connection_factory,
            journal=journal,
            roots=roots,
            documents=documents,
            objects=objects,
        ),
        journal=journal,
        promotion=GoogleDriveLifecycleSuccessorPromotionService(
            roots=roots,
            journal=journal,
            objects=objects,
            successors=successors,
        ),
        work=work,
        clock=FrozenClock(NOW),
    )
    effects = GoogleDrivePostPromotionWorker(
        work=work,
        current_files=GoogleDriveCurrentFileAcquisitionService(
            client=_RefreshClient(fence),
            roots=roots,
            documents=documents,
            objects=objects,
            broker=broker,
        ),
        successors=successors,
    )
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    _register_source(evidence)
    reconciliation = GoogleDrivePostPromotionReconciliationWorker(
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
    authorization = GoogleDrivePostPromotionAuthorizationWorker(
        work=work,
        reconciliation=reconciliation,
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
    runner = GoogleDriveLocalLifecycleRunner(
        lifecycle=lifecycle,
        effects=effects,
        grounding=ExactGroundingWorker(
            connection_factory,
            evidence,
            clock=FrozenClock(NOW),
        ),
        authorization=authorization,
    )

    completed = runner.run_once(
        tenant_id=authority.tenant_id,
        plan=plan,
        stable=stable,
        prior_root_receipt=prior,
        authority=authority,
        permission_policy=policy,
        lifecycle_authority_version=2,
        post_promotion_authority_version=3,
        objects=objects,
        principal=_principal(),
        worker_id="drive-local-lifecycle",
        lease_until=NOW + timedelta(minutes=1),
        now=NOW,
        grounding_limit=100,
    )
    replay = runner.run_once(
        tenant_id=authority.tenant_id,
        plan=plan,
        stable=stable,
        prior_root_receipt=prior,
        authority=authority,
        permission_policy=policy,
        lifecycle_authority_version=2,
        post_promotion_authority_version=3,
        objects=objects,
        principal=_principal(),
        worker_id="drive-local-lifecycle-replay",
        lease_until=NOW + timedelta(minutes=2),
        now=NOW,
        grounding_limit=100,
    )

    assert completed.lifecycle.lifecycle.outcome == "completed"
    assert completed.effect.outcome == "completed"
    assert completed.before_grounding.items[0].outcome == "pending_grounding"
    assert completed.grounding is not None
    assert completed.grounding.claimed > 0
    assert completed.authorization.items[0].outcome == "authorized"
    assert replay.lifecycle.lifecycle.outcome == "idle"
    assert replay.effect.outcome == "idle"
    assert replay.before_grounding == replay.authorization
    assert replay.before_grounding.items[0].outcome == "authorized"
    assert replay.grounding is None
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT authority_version, access_state FROM ingestion.scope_authorization_heads "
            "WHERE reference_namespace='google_drive.file.id' "
            "AND reference_value='doc-child'"
        ).fetchone() == (3, "allowed")


def test_local_runner_resumes_mixed_plan_and_authorizes_both_document_paths(
    connection_factory,
) -> None:
    (
        authority,
        objects,
        broker,
        prior,
        refresh_fence,
        _,
        _,
        policy,
        documents,
        _,
        stable,
        _,
    ) = _setup(connection_factory)
    plan = _mixed_plan(authority, stable)
    journal = GoogleDriveLifecycleJournal(connection_factory, clock=FrozenClock(NOW))
    journal.admit(plan, stable=stable, authority=authority)
    roots = PostgresGoogleDriveRootCustody(connection_factory)
    successors = PostgresGoogleDriveLifecycleSuccessorState(connection_factory)
    successor = _successor_receipt(
        authority,
        objects,
        broker,
        include_doc_child=True,
        include_doc_new=True,
    )
    successors.stage(
        plan,
        prior_root_receipt=prior,
        successor_root_receipt=successor,
        authority=authority,
        objects=objects,
    )
    successor_inventory = replay_google_drive_root_custody_v1(
        successor, authority, objects=objects
    ).inventory
    successor_inventory_digest = hashlib.sha256(
        json.dumps(
            successor_inventory.model_dump(mode="json"),
            ensure_ascii=True,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
    refresh_fence = refresh_fence.model_copy(
        update={
            "inventory_digest": successor_inventory_digest,
            "document_read": refresh_fence.document_read.model_copy(
                update={"inventory_digest": successor_inventory_digest}
            ),
        }
    )
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    _register_source(evidence)

    def fresh_runner(*, new_document_fence=None) -> GoogleDriveLocalLifecycleRunner:
        work = PostgresGoogleDrivePostPromotionWork(
            connection_factory,
            journal=journal,
            successors=successors,
            clock=FrozenClock(NOW),
        )
        reconciliation = GoogleDrivePostPromotionReconciliationWorker(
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
        return GoogleDriveLocalLifecycleRunner(
            lifecycle=GoogleDriveLifecyclePostPromotionCoordinator(
                actions=_action_worker(
                    connection_factory,
                    journal=journal,
                    roots=roots,
                    documents=documents,
                    objects=objects,
                ),
                journal=journal,
                promotion=GoogleDriveLifecycleSuccessorPromotionService(
                    roots=roots,
                    journal=journal,
                    objects=objects,
                    successors=successors,
                ),
                work=work,
                clock=FrozenClock(NOW),
            ),
            effects=GoogleDrivePostPromotionWorker(
                work=work,
                current_files=GoogleDriveCurrentFileAcquisitionService(
                    client=(
                        _RefreshClient(refresh_fence)
                        if new_document_fence is None
                        else _FenceClient(new_document_fence)
                    ),
                    roots=roots,
                    documents=documents,
                    objects=objects,
                    broker=broker,
                ),
                successors=successors,
            ),
            grounding=ExactGroundingWorker(
                connection_factory,
                evidence,
                clock=FrozenClock(NOW),
            ),
            authorization=GoogleDrivePostPromotionAuthorizationWorker(
                work=work,
                reconciliation=reconciliation,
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
            ),
        )

    def run(runner: GoogleDriveLocalLifecycleRunner, attempt: int):
        return runner.run_once(
            tenant_id=authority.tenant_id,
            plan=plan,
            stable=stable,
            prior_root_receipt=prior,
            authority=authority,
            permission_policy=policy,
            lifecycle_authority_version=2,
            post_promotion_authority_version=3,
            objects=objects,
            principal=_principal(),
            worker_id=f"mixed-local-lifecycle-{attempt}",
            lease_until=NOW + timedelta(minutes=attempt + 1),
            now=NOW,
            grounding_limit=100,
        )

    first_runner = fresh_runner()
    restriction = run(first_runner, 0)
    tracked_preparation = run(first_runner, 1)

    restarted = fresh_runner()
    tracked = run(restarted, 2)
    new_document = run(
        fresh_runner(new_document_fence=_new_document_fence(authority, roots, objects)),
        3,
    )
    replay = run(fresh_runner(), 4)

    assert restriction.lifecycle.lifecycle.action == "restrict_tracked_file"
    assert restriction.effect.outcome == "idle"
    assert restriction.authorization.items == ()
    assert tracked_preparation.lifecycle.lifecycle.action == "refresh_tracked_file"
    assert tracked_preparation.effect.outcome == "idle"
    assert tracked.lifecycle.lifecycle.action == "inspect_file_membership"
    assert tracked.effect.work_kind == "refresh_tracked_file"
    assert [item.work_kind for item in tracked.authorization.items] == ["refresh_tracked_file"]
    assert [item.outcome for item in tracked.authorization.items] == ["authorized"]
    assert new_document.lifecycle.lifecycle.outcome == "idle"
    assert new_document.effect.work_kind == "acquire_new_document"
    assert [item.work_kind for item in new_document.authorization.items] == [
        "refresh_tracked_file",
        "acquire_new_document",
    ]
    assert all(item.outcome == "authorized" for item in new_document.authorization.items)
    assert replay.lifecycle.lifecycle.outcome == "idle"
    assert replay.effect.outcome == "idle"
    assert replay.grounding is None
    assert replay.authorization == new_document.authorization
