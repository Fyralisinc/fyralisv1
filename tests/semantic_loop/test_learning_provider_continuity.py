"""Capability provider eligibility outlives ranking without widening scientific ownership."""

from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from fyralis.foundation import ObjectId
from fyralis.providers.learning_handles import LearningHandles
from fyralis.providers.learning_material import material_context
from fyralis.semantic_loop.capabilities import apply_capability_changes
from fyralis.semantic_loop.scientific_learning import (
    LearningHypothesisOutput,
    LearningHypothesisRequest,
    LearningOwnerCandidate,
    LearningSearchRound,
    PostgresScientificLearningLoop,
    batch_learning_hypothesis_requests,
    validate_learning_assessment_references,
)
from tests.semantic_loop.test_learning_publication_prerequisites import _publication
from tests.support.providers_learning_material import request_with_entries
from tests.support.semantic_loop_learning_assessment import assessment, case


def _context():
    return request_with_entries().model_copy(
        update={
            "target_entry_version_id": None,
            "active_synthesized_entries": (),
            "search_round_limit": 2,
        }
    )


def _ranked(prefix):
    return tuple(
        LearningOwnerCandidate(
            object_id=ObjectId(f"{prefix}-{index}"),
            object_name=f"{prefix} {index}",
            object_kind="system",
        )
        for index in range(8)
    )


def _search(loop, context, owners):
    loop._validate_seed_context = Mock()
    loop._execute_search = Mock(
        return_value=LearningSearchRound(
            ordinal=len(context.search_rounds) + 1,
            questions=("A new bounded comparison",),
            result_digest="0" * 64,
        )
    )
    loop._owners_and_active = Mock(return_value=(owners, ()))
    return loop.search_question(
        SimpleNamespace(),
        context.seed_id,
        context,
        ("A new bounded comparison",),
        (),
        attempt_number=1,
    )


def _apply(context, publication, providers):
    return apply_capability_changes(
        publication,
        publication_id="provider-continuity",
        current={},
        issued={},
        statements={
            e.entry_version_id: e.statement for h in context.trajectories for e in h.entries
        },
        owner_ids=providers,
    )


def test_search_preserves_original_provider_and_same_proposal_after_two_rank_replacements():
    loop = PostgresScientificLearningLoop(Mock(), Mock(), Mock(), Mock(), Mock())
    original = _context()
    proposal = _publication(original)
    provider = proposal.changes[0].provider_object_id
    first = _search(loop, original, _ranked("first"))
    second = _search(loop, first, _ranked("second"))
    assert provider not in {owner.object_id for owner in second.owner_candidates}
    assert len(second.owner_candidates) == 8
    assert len(second.capability_provider_object_ids) == 17
    assert provider in loop._capability_provider_ids(second)
    records = _apply(second, proposal, loop._capability_provider_ids(second))
    assert records[0].provider_object_id == provider
    assert records[0].definition == proposal.changes[0].definition
    assert records[0].assessment == proposal.changes[0].assessment
    # Same good proposal fails with the original rank-as-authority behavior.
    with (
        patch.object(
            loop,
            "_capability_provider_ids",
            side_effect=lambda value: frozenset(
                owner.object_id for owner in value.owner_candidates
            ),
        ),
        pytest.raises(ValueError, match="issued owner"),
    ):
        _apply(second, proposal, loop._capability_provider_ids(second))


def test_wrong_question_provider_is_not_eligible_even_if_its_handle_is_globally_known():
    loop = PostgresScientificLearningLoop(Mock(), Mock(), Mock(), Mock(), Mock())
    original = _context()
    handles = LearningHandles()
    globally_known = ObjectId("another-question-provider")
    known = handles.issue({"provider_object_id": str(globally_known)})
    assert handles.decode(known)["provider_object_id"] == str(globally_known)
    expanded = _search(loop, original, _ranked("new"))
    proposal = _publication(original)
    wrong = proposal.model_copy(
        update={
            "changes": (
                proposal.changes[0].model_copy(update={"provider_object_id": globally_known}),
            )
        }
    )
    with pytest.raises(ValueError, match="issued owner"):
        _apply(expanded, wrong, loop._capability_provider_ids(expanded))
    # Explicit correction changes only the provider, not the source or definition.
    corrected = _apply(expanded, proposal, loop._capability_provider_ids(expanded))[0]
    assert corrected.definition == wrong.changes[0].definition


def test_retained_capability_provider_does_not_expand_scientific_owner_admission():
    loop = PostgresScientificLearningLoop(Mock(), Mock(), Mock(), Mock(), Mock())
    original = _context()
    expanded = _search(loop, original, _ranked("new"))
    entry = expanded.trajectories[0].entries[0]
    authored = assessment(
        [case(entry=entry.entry_version_id, quote=entry.statement)],
        owner_object_id=original.owner_candidates[0].object_id,
    )
    output = LearningHypothesisOutput(
        decision="no_candidate", reason="Only test the declared owner boundary", assessment=authored
    )
    with pytest.raises(ValueError, match="unissued owner"):
        validate_learning_assessment_references(expanded, output)


def test_question_provider_metadata_roundtrips_batch_and_restore_with_short_object_handles():
    loop = PostgresScientificLearningLoop(Mock(), Mock(), Mock(), Mock(), Mock())
    original = _context()
    before = original.model_dump_json()
    assert "capability_provider_object_ids" not in before
    assert LearningHypothesisRequest.model_validate_json(before).model_dump_json() == before
    expanded = _search(loop, original, _ranked("new"))
    batch = batch_learning_hypothesis_requests((expanded,))
    assert batch.individual_requests() == (expanded,)
    handles = LearningHandles()
    first = handles.issue(material_context(original).model_dump(mode="json"))
    old = first["capability_provider_object_ids"][0]
    restored = handles.issue(material_context(expanded).model_dump(mode="json"))
    assert old in restored["capability_provider_object_ids"]
    assert old not in {owner["object_id"] for owner in restored["owners"]}
    assert all(value.startswith("O") for value in restored["capability_provider_object_ids"])


def test_unfinished_legacy_restore_checks_reintroduced_identity_before_issuing_context():
    from fyralis.foundation import PrincipalContext, PrincipalId, TenantId
    from fyralis.semantic_loop import SemanticRunConflict
    from fyralis.semantic_loop.scientific_learning import LearningSeedProposal, _digest

    loop = PostgresScientificLearningLoop(Mock(), Mock(), Mock(), Mock(), Mock())
    initial = _context()
    expanded = _search(loop, initial, _ranked("later"))
    # An old journal did not persist the provider-continuity field.
    legacy = expanded.model_copy(update={"capability_provider_object_ids": ()})
    old_bytes = legacy.model_dump_json()
    initial_bytes = initial.model_dump_json()
    writes = []

    class Connection:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def execute(self, query, params):
            if query.startswith("UPDATE"):
                writes.append(params[0])
            return SimpleNamespace(fetchone=lambda: None, rowcount=1)

    seed = LearningSeedProposal(
        ordinal=1,
        hypothesis=initial.hypothesis,
        why_useful=initial.why_useful,
        focus_object_ids=(initial.trajectories[0].entries[0].object_id,),
        source_entry_version_ids=(initial.trajectories[0].entries[0].entry_version_id,),
    )
    loop._claim_seed = Mock(
        return_value=(
            {
                "seed_id": initial.seed_id,
                "status": "testing",
                "seed_json": seed.model_dump(mode="json"),
            },
            False,
        )
    )
    loop._connect = Connection
    loop._validate_seed_context = Mock(return_value=None)
    loop._load_learning_conversation = Mock(return_value=(initial, legacy))
    loop._load_attempts = Mock(
        return_value={
            1: {"status": "inflight", "request_digest": _digest(initial.model_dump(mode="json"))}
        }
    )
    loop._authorize_resumed_learning_context = Mock()
    loop._normalize_legacy_source_scopes = Mock(side_effect=lambda request, value: value)
    loop._authorize_capability_provider_objects = Mock(
        side_effect=SemanticRunConflict("restored identity permission withdrawn")
    )
    request = SimpleNamespace(
        tenant_id=TenantId("audit"),
        principal=PrincipalContext(
            tenant_id=TenantId("audit"), principal_id=PrincipalId("reader"), policy_version=1
        ),
    )
    checkpoint = {
        "issued_context_digests": {legacy.seed_id: _digest(legacy.model_dump(mode="json"))},
        "reason": "provider_deadline",
        "pending_tool": {"tool": "prepare_learning_question"},
    }
    with pytest.raises(SemanticRunConflict, match="permission withdrawn"):
        loop._prepare_native_question(request, resume_checkpoint=checkpoint)
    expected = {owner.object_id for owner in (*initial.owner_candidates, *legacy.owner_candidates)}
    loop._authorize_capability_provider_objects.assert_called_once_with(request, expected)
    # The normal resume checkpoint does not backfill historical provider metadata.
    assert all("capability_provider_object_ids" not in value for value in writes)
    assert initial.model_dump_json() == initial_bytes and legacy.model_dump_json() == old_bytes
    loop._authorize_capability_provider_objects.side_effect = None
    question = loop._prepare_native_question(request, resume_checkpoint=checkpoint)
    assert set(question.current().capability_provider_object_ids) == expected
    # NativeQuestion.initial is the newly delivered resumed working view; the
    # durable initial context is the unchanged `initial` returned by the journal.
    assert question.initial == question.current()
    assert initial.model_dump_json() == initial_bytes and legacy.model_dump_json() == old_bytes
    assert all("capability_provider_object_ids" not in value for value in writes)
