from __future__ import annotations

import pytest

from fyralis.app.google_drive_lifecycle_successor_state import (
    PostgresGoogleDriveLifecycleSuccessorState,
)
from fyralis.app.google_drive_successor_promotion import (
    GoogleDriveLifecycleSuccessorPromotionService,
)
from fyralis.connectors import PostgresGoogleDriveRootCustody
from tests.app.test_google_drive_custodied_membership import (
    _leased_service,
    _successor_receipt,
)
from tests.app.test_google_drive_tracked_refresh import NOW


def _stage(connection_factory, plan, prior, successor, authority, objects):
    state = PostgresGoogleDriveLifecycleSuccessorState(connection_factory)
    state.stage(
        plan,
        prior_root_receipt=prior,
        successor_root_receipt=successor,
        authority=authority,
        objects=objects,
    )
    return state


def test_complete_plan_promotes_exact_bound_successor_and_replays(
    connection_factory,
) -> None:
    (
        authority,
        objects,
        _,
        prior,
        successor,
        plan,
        journal,
        claim,
        membership,
    ) = _leased_service(connection_factory)
    roots = PostgresGoogleDriveRootCustody(connection_factory)
    successors = _stage(connection_factory, plan, prior, successor, authority, objects)
    service = GoogleDriveLifecycleSuccessorPromotionService(
        roots=roots,
        journal=journal,
        objects=objects,
        successors=successors,
    )

    with pytest.raises(ValueError, match="plan is not complete"):
        service.promote(
            plan,
            prior_root_receipt=prior,
            authority=authority,
            now=NOW,
        )
    assert roots.current(authority, "folder-root") == prior

    membership.resolve_and_complete(
        claim,
        plan=plan,
        prior_root_receipt=prior,
        successor_root_receipt=successor,
        authority=authority,
    )
    promoted = service.promote(
        plan,
        prior_root_receipt=prior,
        authority=authority,
        now=NOW,
    )
    replay = service.promote(
        plan,
        prior_root_receipt=prior,
        authority=authority,
        now=NOW,
    )

    assert replay == promoted
    assert promoted.plan_digest == claim.plan_digest
    assert promoted.prior_stable_inventory_digest == prior.stable_inventory_digest
    assert promoted.successor_stable_inventory_digest == successor.stable_inventory_digest
    assert roots.current(authority, "folder-root") == successor


def test_completed_membership_plan_rejects_a_different_successor(
    connection_factory,
) -> None:
    (
        authority,
        objects,
        broker,
        prior,
        successor,
        plan,
        journal,
        claim,
        membership,
    ) = _leased_service(connection_factory)
    membership.resolve_and_complete(
        claim,
        plan=plan,
        prior_root_receipt=prior,
        successor_root_receipt=successor,
        authority=authority,
    )
    different = _successor_receipt(authority, objects, broker, name="Different successor document")
    successors = _stage(connection_factory, plan, prior, different, authority, objects)
    service = GoogleDriveLifecycleSuccessorPromotionService(
        roots=PostgresGoogleDriveRootCustody(connection_factory),
        journal=journal,
        objects=objects,
        successors=successors,
    )

    with pytest.raises(ValueError, match="does not match completed actions"):
        service.promote(
            plan,
            prior_root_receipt=prior,
            authority=authority,
            now=NOW,
        )


def test_completed_plan_cannot_promote_without_durable_successor_stage(
    connection_factory,
) -> None:
    (
        authority,
        objects,
        _,
        prior,
        successor,
        plan,
        journal,
        claim,
        membership,
    ) = _leased_service(connection_factory)
    membership.resolve_and_complete(
        claim,
        plan=plan,
        prior_root_receipt=prior,
        successor_root_receipt=successor,
        authority=authority,
    )
    service = GoogleDriveLifecycleSuccessorPromotionService(
        roots=PostgresGoogleDriveRootCustody(connection_factory),
        journal=journal,
        objects=objects,
        successors=PostgresGoogleDriveLifecycleSuccessorState(connection_factory),
    )

    with pytest.raises(ValueError, match="not staged for exact prior root"):
        service.promote(
            plan,
            prior_root_receipt=prior,
            authority=authority,
            now=NOW,
        )


def test_promotion_rejects_noncurrent_prior_without_changing_root(
    connection_factory,
) -> None:
    (
        authority,
        objects,
        broker,
        prior,
        successor,
        plan,
        journal,
        claim,
        membership,
    ) = _leased_service(connection_factory)
    membership.resolve_and_complete(
        claim,
        plan=plan,
        prior_root_receipt=prior,
        successor_root_receipt=successor,
        authority=authority,
    )
    roots = PostgresGoogleDriveRootCustody(connection_factory)
    successors = _stage(connection_factory, plan, prior, successor, authority, objects)
    service = GoogleDriveLifecycleSuccessorPromotionService(
        roots=roots,
        journal=journal,
        objects=objects,
        successors=successors,
    )
    competing = _successor_receipt(authority, objects, broker, name="Concurrent successor document")
    roots.select_current(
        authority,
        competing,
        expected_previous_digest=prior.stable_inventory_digest,
        objects=objects,
        now=NOW,
    )

    with pytest.raises(ValueError, match="prior is not current"):
        service.promote(
            plan,
            prior_root_receipt=prior,
            authority=authority,
            now=NOW,
        )
    assert roots.current(authority, "folder-root") == competing
