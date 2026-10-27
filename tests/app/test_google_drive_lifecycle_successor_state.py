from __future__ import annotations

from datetime import timedelta

import pytest

from fyralis.app.google_drive_lifecycle_journal import GoogleDriveLifecycleJournal
from fyralis.app.google_drive_lifecycle_successor_state import (
    PostgresGoogleDriveLifecycleSuccessorState,
)
from fyralis.connectors import PostgresGoogleDriveRootCustody
from fyralis.foundation import FrozenClock
from tests.app.test_google_drive_custodied_membership import _successor_receipt
from tests.app.test_google_drive_tracked_refresh import NOW, _setup
from tests.app.test_google_drive_visibility_loss import _refresh_plan


def test_successor_stage_is_exact_durable_and_idempotent(connection_factory) -> None:
    authority, objects, broker, prior, _, _, _, _, _, _, stable, _ = _setup(connection_factory)
    plan = _refresh_plan(authority, stable)
    journal = GoogleDriveLifecycleJournal(connection_factory, clock=FrozenClock(NOW))
    admitted = journal.admit(plan, stable=stable, authority=authority)
    successor = _successor_receipt(
        authority,
        objects,
        broker,
        include_doc_child=True,
        include_doc_new=False,
    )
    state = PostgresGoogleDriveLifecycleSuccessorState(connection_factory, clock=FrozenClock(NOW))

    staged = state.stage(
        plan,
        prior_root_receipt=prior,
        successor_root_receipt=successor,
        authority=authority,
        objects=objects,
    )
    replay = state.stage(
        plan,
        prior_root_receipt=prior,
        successor_root_receipt=successor,
        authority=authority,
        objects=objects,
    )

    assert replay == staged
    assert staged.plan_digest == admitted.plan_digest
    assert staged.successor_root_receipt == successor
    assert state.load(authority.tenant_id, admitted.plan_digest) == staged


def test_successor_stage_rejects_collision_and_changed_current_root(connection_factory) -> None:
    authority, objects, broker, prior, _, _, _, _, _, _, stable, _ = _setup(connection_factory)
    plan = _refresh_plan(authority, stable)
    journal = GoogleDriveLifecycleJournal(connection_factory, clock=FrozenClock(NOW))
    journal.admit(plan, stable=stable, authority=authority)
    second_plan = plan.model_copy(update={"change_page_digest": "f" * 64})
    journal.admit(second_plan, stable=stable, authority=authority)
    first = _successor_receipt(
        authority,
        objects,
        broker,
        include_doc_child=True,
        include_doc_new=False,
    )
    state = PostgresGoogleDriveLifecycleSuccessorState(connection_factory, clock=FrozenClock(NOW))
    state.stage(
        plan,
        prior_root_receipt=prior,
        successor_root_receipt=first,
        authority=authority,
        objects=objects,
    )
    different = _successor_receipt(
        authority,
        objects,
        broker,
        include_doc_child=True,
        include_doc_new=True,
    )
    with pytest.raises(ValueError, match="successor identity collided"):
        state.stage(
            plan,
            prior_root_receipt=prior,
            successor_root_receipt=different,
            authority=authority,
            objects=objects,
        )

    roots = PostgresGoogleDriveRootCustody(connection_factory)
    roots.select_current(
        authority,
        first,
        expected_previous_digest=prior.stable_inventory_digest,
        objects=objects,
        now=NOW + timedelta(minutes=1),
    )
    with pytest.raises(ValueError, match="exact current prior root"):
        state.stage(
            second_plan,
            prior_root_receipt=prior,
            successor_root_receipt=different,
            authority=authority,
            objects=objects,
        )
