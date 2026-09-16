"""Question relevance must survive activity noise without reviving obsolete facts."""

from fyralis.foundation import FrozenClock, RunId
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import PostgresObjectLocalStateStore, PostgresRunJournal
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateFormationContext,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from fyralis.semantic_loop.scientific_learning import _bounded_case_entries
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.support.semantic_loop_coherent_company_loop import _entry
from tests.support.semantic_loop_object_states import _start_run


def test_question_relevance_keeps_stable_policy_and_pinned_history_within_budget():
    policy = _entry("applicability", 1, statement="Re-entry requires recovery and tail evidence.")
    pinned = _entry("staffing", 2)
    noise = [_entry(f"routine update {i}", i + 3) for i in range(12)]
    entries = [policy, pinned, *noise]
    assert policy not in _bounded_case_entries(entries, (pinned.entry_version_id,))
    selected = _bounded_case_entries(
        entries, (pinned.entry_version_id,), question="What evidence is required for re-entry?"
    )
    assert len(selected) == 8
    assert policy in selected and pinned in selected


def test_query_match_never_replaces_current_head_with_matching_obsolete_revision():
    old = _entry("applicability", 1, statement="Re-entry required recovery and tail evidence.")
    current = _entry("applicability", 2, statement="The experiment has been discontinued.")
    noise = [_entry(f"status {i}", i + 3) for i in range(9)]
    selected = _bounded_case_entries([old, current, *noise], question="re-entry recovery tail")
    assert old not in selected
    # Exact historical references deliberately requested by a caller remain available.
    selected = _bounded_case_entries(
        [old, current, *noise], (old.entry_version_id,), question="re-entry recovery tail"
    )
    assert old in selected and len(selected) == 8


def test_body_evidence_beats_incidental_title_match_in_real_state_search(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    viewer = principal(tenant)
    obj = register_object(object_registry, tenant, "Atlas", "relevance-atlas")
    statements = [
        ("Recovery evidence report", "Atlas status panel has a renamed heading."),
        (
            "Current applicability",
            "Atlas re-entry requires recovery evidence, tail evidence and "
            "a separate decision; a recovery report alone does not approve re-entry.",
        ),
    ]
    ev = commit_evidence(
        evidence_ledger,
        tenant,
        source="relevance",
        item="policy",
        content="\n".join(text for _, text in statements),
    )
    bind_objects(object_registry, ev, (obj,), viewer)
    clock = FrozenClock(instant)
    store = PostgresObjectLocalStateStore(connection_factory, clock=clock)
    context = _start_run(
        PostgresRetrieval(connection_factory),
        PostgresRunJournal(connection_factory, clock=clock),
        tenant,
        viewer,
        ev,
        "relevance",
    )
    mutations = tuple(
        make_object_local_state_entry_mutation(
            operation_ordinal=i + 1,
            operation="add",
            dimension=dimension,
            entry_id=f"entry-{i}",
            entry_version=1,
            entry_version_id=f"version-{i}",
            statement=text,
            basis_evidence_ids=(ev.evidence_id,),
            grounded_object_ids=(obj.object_id,),
            predecessor_version_id=None,
            close_disposition=None,
            close_reason=None,
        )
        for i, (dimension, text) in enumerate(statements)
    )
    effect = make_object_local_state_entry_effect(
        effect_ordinal=1,
        object_id=obj.object_id,
        expected_object_version=obj.object_version,
        expected_state_version=0,
        expected_prior_effect_digest=None,
        supporting_evidence_ids=(ev.evidence_id,),
        grounded_object_ids=(obj.object_id,),
        entry_mutations=mutations,
        active_entry_version_ids=tuple(m.entry_version_id for m in mutations),
        access_scope_digest=context.snapshot.access_scope_digest,
        formation_context=ObjectLocalStateFormationContext(
            turn_request_digest="f" * 64,
            model_evidence_ids=(ev.evidence_id,),
            trigger_evidence_ids=(ev.evidence_id,),
        ),
    )
    store.apply_effects(tenant, RunId("relevance"), viewer, (effect,))
    result = store.search(
        tenant,
        viewer,
        context.snapshot,
        "What recovery evidence is required for Atlas re-entry?",
        seed_object_ids=(obj.object_id,),
        max_objects=1,
        max_entries=1,
    )
    assert result.targets[0].current.active_entries[0].entry_version_id == "version-1"
