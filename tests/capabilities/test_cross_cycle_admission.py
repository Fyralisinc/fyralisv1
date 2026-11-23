"""Preserved capability knowledge and host receipts cross a later Learning question."""

from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from fyralis.providers.learning_wire import decode_learning_effect
from fyralis.semantic_loop.capabilities import (
    CapabilityChange,
    CapabilityEpisode,
    CapabilityPublication,
    CapabilityPublicationRejected,
    CapabilityReference,
    CapabilityReview,
    CapabilitySupport,
    CapabilityView,
    apply_capability_changes,
    validate_capability_review,
    validate_capability_support,
)
from fyralis.semantic_loop.capability_store import PostgresCapabilityStore
from tests.capabilities.test_core import (
    OWNER,
    STATEMENTS,
    apply,
    assessment,
    create,
    definition,
    observation,
)
from tests.support.providers_learning_material import request_with_entries


def later_change(record, operation):
    values = {}
    if operation == "episode":
        values["episode"] = CapabilityEpisode(
            key="later",
            summary="A later deployment was reported; reliability remains unverified.",
            step_status={"deploy": "reported_done"},
            support=(observation("s2"),),
        )
    elif operation == "revise":
        values["assessment"] = assessment().model_copy(
            update={"observations": (observation("s2"),)}
        )
    return CapabilityChange(
        key="later",
        operation=operation,
        capability_id=record.capability_id,
        expected_version=record.version,
        provider_object_id=OWNER,
        **values,
    )


def apply_later(record, change):
    return apply_capability_changes(
        CapabilityPublication(command_id="later-question", changes=(change,)),
        publication_id="later-question",
        current={record.capability_id: record},
        issued={record.capability_id: record},
        statements={"s2": STATEMENTS["s2"]},
        owner_ids=frozenset({OWNER}),
    )[0]


def later_context(record):
    context = request_with_entries()
    entry = (
        context.trajectories[0]
        .entries[0]
        .model_copy(update={"entry_version_id": "s2", "statement": STATEMENTS["s2"]})
    )
    reference = CapabilityReference(capability_id=record.capability_id, version=record.version)
    return context.model_copy(
        update={
            "trajectories": (context.trajectories[0].model_copy(update={"entries": (entry,)}),),
            "target_entry_version_id": None,
            "active_synthesized_entries": (),
            "working_explanation": "Keep the local update; no recurring rule is established.",
            "capability_review_required": True,
            "capability_context": (CapabilityView(record=record, needs_review=True),),
            "capability_writes": (reference,),
        }
    )


@pytest.mark.parametrize("operation", ["episode", "retire", "revise"])
def test_later_question_finalizes_exact_committed_receipt_without_reissuing_old_support(operation):
    (prior,) = apply((create(),))
    original = prior.model_dump_json()
    updated = apply_later(prior, later_change(prior, operation))
    context = later_context(updated)
    result, issues = decode_learning_effect(
        {
            "result": {
                "decision": "no_candidate",
                "reason": "Keep the bounded capability update without a scientific rule.",
            }
        },
        context,
    )
    assert not issues and result is not None
    expected = CapabilityReview.from_committed(
        context.capability_writes, context.capability_context
    )
    assert result.capability_review == expected
    validate_capability_review(
        result.capability_review,
        statements={"s2": STATEMENTS["s2"]},
        views=context.capability_context,
        writes=context.capability_writes,
    )
    assert updated.version == 2 and updated.definition_version == 1
    assert updated.definition == prior.definition
    assert prior.model_dump_json() == original
    assert context.capability_context[0].needs_review  # Receipt does not certify readiness.
    if operation != "revise":
        assert updated.assessment == prior.assessment
        assert expected.observations[0].entry_version_id == "s1"
    if operation == "episode":
        assert updated.episodes[-1].support[0].model_dump() == observation("s2").model_dump()


def test_committed_support_exception_does_not_authorize_forged_review_or_missing_receipt():
    (prior,) = apply((create(),))
    updated = apply_later(prior, later_change(prior, "episode"))
    context = later_context(updated)
    receipt = CapabilityReview.from_committed(context.capability_writes, context.capability_context)
    assert receipt is not None
    forged = receipt.model_copy(
        update={
            "observations": (
                CapabilitySupport(entry_version_id="s1", quote="An invented old observation"),
            )
        }
    )
    with pytest.raises(ValueError, match="exact issued observed-State"):
        validate_capability_review(
            forged,
            statements={"s2": STATEMENTS["s2"]},
            views=context.capability_context,
            writes=context.capability_writes,
        )
    with pytest.raises(ValueError, match="exact committed capability receipts"):
        validate_capability_review(
            receipt,
            statements={},
            views=(),
            writes=context.capability_writes,
        )
    with pytest.raises(ValueError, match="exact issued observed-State"):
        validate_capability_review(
            receipt.model_copy(update={"disposition": "retained"}),
            statements={"s2": STATEMENTS["s2"]},
            views=context.capability_context,
            writes=(),
        )


def test_inherited_definition_does_not_exempt_new_assessment_episode_or_explicit_definition():
    (prior,) = apply((create(),))
    change = later_change(prior, "revise")
    # An invalid new assessment receives normal feedback; explicit correction completes.
    bad = change.model_copy(update={"assessment": assessment()})
    with pytest.raises(ValueError, match="Capability grounding requires exact"):
        apply_later(prior, bad)
    assert apply_later(prior, change).assessment == change.assessment
    # Supplying a definition authors its support again; it does not inherit permission
    # to introduce an arbitrary old quote merely because the target is known.
    with pytest.raises(ValueError, match="Program/episode support"):
        apply_later(prior, change.model_copy(update={"definition": definition()}))
    bad_episode = later_change(prior, "episode")
    bad_episode = bad_episode.model_copy(
        update={
            "episode": bad_episode.episode.model_copy(
                update={
                    "support": (CapabilitySupport(entry_version_id="s2", quote="not in State"),)
                }
            )
        }
    )
    with pytest.raises(ValueError, match="Program/episode support"):
        apply_later(prior, bad_episode)
    assert apply_later(prior, later_change(prior, "episode")).version == 2
    with pytest.raises(ValueError, match="Stale capability version"):
        apply_later(prior, change.model_copy(update={"expected_version": 99}))


def test_assessment_only_revision_preserves_component_closure_consistency_checks():
    child, parent = apply(
        (
            create("child"),
            create("parent", CapabilityReference(capability_id="new:child", version=1)),
        )
    )
    change = later_change(parent, "revise")
    publication = CapabilityPublication(command_id="later-parent", changes=(change,))
    kwargs = dict(
        publication_id="later-parent",
        current={parent.capability_id: parent},
        statements={"s2": STATEMENTS["s2"]},
        owner_ids=frozenset({OWNER}),
    )
    with pytest.raises(ValueError, match="exact issued active capability"):
        apply_capability_changes(publication, issued={parent.capability_id: parent}, **kwargs)
    with pytest.raises(ValueError, match="exact issued active capability"):
        apply_capability_changes(
            publication,
            issued={
                parent.capability_id: parent,
                child.capability_id: child.model_copy(update={"status": "retired"}),
            },
            **kwargs,
        )
    (updated,) = apply_capability_changes(
        publication, issued={parent.capability_id: parent, child.capability_id: child}, **kwargs
    )
    assert updated.definition == parent.definition
    assert updated.definition_version == parent.definition_version


@pytest.mark.parametrize("fault", ["duplicate", "duplicate_target", "cycle", "missing_child"])
def test_local_graph_rejection_precedes_historical_basis_and_new_write(fault):
    if fault == "duplicate":
        changes = (create("same"), create("same"))
    elif fault == "duplicate_target":
        changes = tuple(
            CapabilityChange(
                key=key,
                operation="retire",
                capability_id="same-target",
                expected_version=1,
                provider_object_id=OWNER,
            )
            for key in ("a", "b")
        )
    elif fault == "cycle":
        changes = (
            create("a", CapabilityReference(capability_id="new:b", version=1)),
            create("b", CapabilityReference(capability_id="new:a", version=1)),
        )
    else:
        changes = (create("parent", CapabilityReference(capability_id="new:missing", version=1)),)
    publication = CapabilityPublication(command_id="invalid-graph", changes=changes)
    queries = []

    class Connection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def transaction(self):
            return nullcontext()

        def cursor(self, **kwargs):
            return self

        def execute(self, query, *args):
            queries.append(query)
            return self

        def fetchone(self):
            return None

    authority = Mock(
        side_effect=AssertionError("Historical basis is unnecessary for invalid local graph")
    )
    store = PostgresCapabilityStore(Connection, authority)
    store._scope = lambda _: ("tenant", "scope")
    principal = SimpleNamespace(tenant_id="tenant")
    with pytest.raises(CapabilityPublicationRejected) as caught:
        store.publish(
            principal,
            SimpleNamespace(principal=principal),
            SimpleNamespace(seed_id="later", capability_context=()),
            publication,
            statements=STATEMENTS,
            owner_ids=frozenset({OWNER}),
        )
    assert caught.value.issues[0]["code"] == "capability_structure_invalid"
    authority.assert_not_called()
    assert not any("INSERT" in query or "UPDATE" in query for query in queries)
    validate_capability_support(
        CapabilityPublication(command_id="corrected", changes=(create(),)), STATEMENTS
    )
