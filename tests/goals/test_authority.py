from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from fyralis.foundation import RunId
from fyralis.objects import ObjectKind
from fyralis.semantic_loop.authority import AuthorityBinding, authority_is_active
from fyralis.semantic_loop.authority_store import PostgresAuthorityBindingStore
from tests.retrieval.conftest import register_object

pytest_plugins = ("tests.goals.test_goal_store",)


def authority(**changes):
    fields = dict(
        binding_id="atlas-approval",
        subject_object_id="maya",
        scope="approval",
        target_goal_ids=("goal-atlas",),
        rationale="Maya owns the recorded production approval.",
        basis_evidence_ids=("ev-approval",),
    )
    return AuthorityBinding(**(fields | changes))


def test_explicit_authority_requires_bounded_unique_targets_and_visible_basis_shape():
    with pytest.raises(ValidationError, match="targets must be unique"):
        authority(target_goal_ids=("goal-atlas", "goal-atlas"))
    with pytest.raises(ValidationError, match="basis Evidence must be unique"):
        authority(basis_evidence_ids=("ev-approval", "ev-approval"))
    with pytest.raises(ValidationError, match="validity must end"):
        authority(
            valid_from=datetime(2026, 9, 17, tzinfo=UTC),
            valid_to=datetime(2026, 9, 17, tzinfo=UTC),
        )


def test_authority_validity_is_deterministic_and_never_title_inferred():
    now = datetime(2026, 9, 17, tzinfo=UTC)
    binding = authority(valid_from=now - timedelta(days=1), valid_to=now + timedelta(days=1))
    assert authority_is_active(binding, at=now)
    assert not authority_is_active(binding.model_copy(update={"status": "revoked"}), at=now)
    assert not authority_is_active(binding, at=now + timedelta(days=1))


def test_authority_write_is_versioned_and_requires_visible_goal_evidence_and_person(
    scenario, connection_factory
):
    tenant, viewer, sources, context, goals, run, op, _, registry, _ = scenario
    person = register_object(registry, tenant, "Maya", "maya", kind=ObjectKind.PERSON)
    run("authority-goal")
    goals.apply(
        tenant,
        RunId("authority-goal"),
        viewer,
        (op(goal_id="goal-atlas"),),
        expected_publication_sequence=0,
    )
    store = PostgresAuthorityBindingStore(connection_factory)
    binding = authority(
        subject_object_id=person.object_id,
        target_goal_ids=("goal-atlas",),
        basis_evidence_ids=(sources[0].evidence_id,),
    )
    first = store.write(
        tenant,
        viewer,
        context.snapshot,
        command_id="authorize-maya",
        binding=binding,
        expected_version=0,
    )
    assert first.version == 1
    assert (
        store.write(
            tenant,
            viewer,
            context.snapshot,
            command_id="authorize-maya",
            binding=binding,
            expected_version=99,
        )
        == first
    )
    assert store.active_for_goal(
        tenant,
        viewer,
        context.snapshot,
        goal_id="goal-atlas",
        at=datetime(2026, 9, 17, tzinfo=UTC),
    ) == (first,)
