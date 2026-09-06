"""Question selection must preserve comparable facts across actual authorized cases."""

import json

import pytest

from fyralis.foundation import FrozenClock, RunId
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval, RetrievalBudget
from fyralis.semantic_loop import PostgresObjectLocalStateStore, PostgresRunJournal
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateFormationContext,
    ObjectLocalStateSnapshot,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.semantic_loop.test_object_states import _start_run

QUESTION = (
    "Compare January review durations for projects with assigned and unassigned rollback owners."
)


def _seed_cases(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
    *,
    missing=False,
    private=False,
    oversized=False,
    mixed_periods=False,
):
    retrieval = PostgresRetrieval(connection_factory)
    store = PostgresObjectLocalStateStore(connection_factory, clock=FrozenClock(instant))
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    for index, name in enumerate(
        ("Aster", "Birch", "Cedar", "Dune", "Elm", "Fir", "Secret")
        if private
        else ("Aster", "Birch", "Cedar", "Dune", "Elm", "Fir")
    ):
        compartments = ("leadership",) if name == "Secret" else ()
        viewer = principal(tenant, *compartments)
        obj = register_object(object_registry, tenant, name, f"coverage-{index}")
        facts = [
            (
                "January review rollback ownership",
                f"{name} had {'no ' if index < 3 else ''}rollback owner assigned "
                "at January review entry.",
            ),
            (
                "January review duration",
                f"{name}'s January review lasted {index + 3 if index < 3 else 0} days.",
            ),
            ("January review entry date", f"{name} entered review on January 1."),
            ("January review outcome", f"{name}'s January review was approved."),
            (
                "January review historical status",
                f"{name}'s review was pending at January 1 entry.",
            ),
        ]
        if mixed_periods and name == "Cedar":
            facts.extend(
                (
                    ("February review duration", "Cedar's February review lasted 0 days."),
                    (
                        "January review duration disputed report",
                        "A competing report puts Cedar's January review at 7 days; "
                        "it is unresolved.",
                    ),
                )
            )
        if missing and name == "Cedar":
            facts.pop(1)
            facts[2] = (
                "January review outcome",
                "Cedar's January review remains pending; no duration is known.",
            )
        if oversized:
            facts[0] = (facts[0][0], facts[0][1] + " Detailed ownership qualification." * 35)
        evidence = commit_evidence(
            evidence_ledger,
            tenant,
            source=f"coverage-{index}",
            item="review",
            content=" ".join(text for _, text in facts),
            compartments=frozenset(compartments),
        )
        bind_objects(object_registry, evidence, (obj,), viewer)
        run = f"coverage-seed-{index}"
        context = _start_run(retrieval, journal, tenant, viewer, evidence, run)
        target = store.load(tenant, viewer, context.snapshot, (obj.object_id,)).targets[0]
        mutations = tuple(
            make_object_local_state_entry_mutation(
                operation_ordinal=n,
                operation="add",
                dimension=dimension,
                entry_id=f"case-{index}-dimension-{n}",
                entry_version=1,
                entry_version_id=f"case-{index}-dimension-{n}-v1",
                statement=text,
                basis_evidence_ids=(evidence.evidence_id,),
                grounded_object_ids=(obj.object_id,),
                predecessor_version_id=None,
                close_disposition=None,
                close_reason=None,
            )
            for n, (dimension, text) in enumerate(facts, 1)
        )
        store.apply_effects(
            tenant,
            RunId(run),
            viewer,
            (
                make_object_local_state_entry_effect(
                    effect_ordinal=1,
                    object_id=obj.object_id,
                    expected_object_version=target.object_version,
                    expected_state_version=0,
                    expected_prior_effect_digest=None,
                    supporting_evidence_ids=(evidence.evidence_id,),
                    grounded_object_ids=(obj.object_id,),
                    entry_mutations=mutations,
                    active_entry_version_ids=tuple(m.entry_version_id for m in mutations),
                    access_scope_digest=context.snapshot.access_scope_digest,
                    formation_context=ObjectLocalStateFormationContext(
                        turn_request_digest="9" * 64,
                        model_evidence_ids=(evidence.evidence_id,),
                        trigger_evidence_ids=(evidence.evidence_id,),
                    ),
                ),
            ),
        )
    viewer = principal(tenant)
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("coverage-question"),
            question=QUESTION,
            budget=RetrievalBudget(max_results=1),
        ),
    )
    return store, viewer, context


@pytest.mark.parametrize("missing", [False, True])
def test_six_case_question_preserves_values_and_real_missing_outcome(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
    missing,
):
    store, viewer, context = _seed_cases(
        connection_factory, instant, evidence_ledger, object_registry, tenant, missing=missing
    )
    result = store.search_current(tenant, viewer, context.snapshot, QUESTION)
    assert len(result.targets) == 6
    assert sum(len(t.current.active_entries) for t in result.targets) == (29 if missing else 30)
    assert not result.selection_truncated
    for target in result.targets:
        entries = {e.dimension: e for e in target.current.active_entries}
        assert "January review rollback ownership" in entries
        if missing and target.canonical_name == "Cedar":
            assert "January review duration" not in entries
            assert "remains pending" in entries["January review outcome"].statement
        else:
            assert "January review duration" in entries
        assert all(e.full_support_evidence_ids for e in entries.values())


def test_tight_budget_distributes_requested_dimensions_before_supplementary_facts(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
):
    store, viewer, context = _seed_cases(
        connection_factory, instant, evidence_ledger, object_registry, tenant
    )
    result = store.search_current(tenant, viewer, context.snapshot, QUESTION, max_entries=12)
    assert len(result.targets) == 6
    assert result.selection_truncated
    for target in result.targets:
        assert {e.dimension for e in target.current.active_entries} == {
            "January review rollback ownership",
            "January review duration",
        }
    assert json.loads(result.model_dump_json())["selection_truncated"] is True


def test_oversized_fact_does_not_prevent_smaller_comparison_values(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
):
    store, viewer, context = _seed_cases(
        connection_factory, instant, evidence_ledger, object_registry, tenant, oversized=True
    )
    result = store.search_current(tenant, viewer, context.snapshot, QUESTION, max_characters=700)
    assert result.selection_truncated
    assert len(result.targets) == 6
    assert all(
        any(e.dimension == "January review duration" for e in t.current.active_entries)
        for t in result.targets
    )


def test_private_case_does_not_publish_a_truncation_signal(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
):
    store, viewer, context = _seed_cases(
        connection_factory, instant, evidence_ledger, object_registry, tenant, private=True
    )
    result = store.search_current(
        tenant, viewer, context.snapshot, QUESTION, max_entries=30, max_objects=6
    )
    assert len(result.targets) == 6
    assert not result.selection_truncated
    assert "Secret" not in result.model_dump_json()
    assert "selection_truncated" not in result.model_dump_json()


def test_old_snapshot_wire_shape_is_preserved():
    old = {
        "access_scope_digest": "0" * 64,
        "targets": [],
        "context_objects": [],
        "history_windows": [],
    }
    assert (
        json.loads(ObjectLocalStateSnapshot.model_validate_json(json.dumps(old)).model_dump_json())
        == old
    )


@pytest.mark.parametrize("missing", [False, True, "empty_search"])
@pytest.mark.parametrize("entry_limit", [1, 6])
def test_question_can_recover_gaps_across_two_search_rounds_and_replay(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    memory_ledger,
    tenant,
    missing,
    entry_limit,
):
    from fyralis.providers.codex_cli import _prompt
    from fyralis.semantic_loop import (
        AnswerCall,
        AnswerSegment,
        RunCapability,
        RunMode,
        SearchCall,
        SemanticDisposition,
        SemanticLoop,
        SemanticRunRequest,
        SemanticToolName,
        SemanticTurnResponse,
        TrustedAdmission,
    )

    _, viewer, context = _seed_cases(
        connection_factory, instant, evidence_ledger, object_registry, tenant, missing=missing
    )

    class TightQuestionStore(PostgresObjectLocalStateStore):
        def search_current(self, *args, **kwargs):
            return super().search_current(*args, **{**kwargs, "max_entries": entry_limit})

    class SearchComparisonGaps:
        def __init__(self):
            self.turns = []

        def deliberate(self, turn):
            self.turns.append(turn)
            assert turn.question_state_selection_truncated
            assert '"question_state_selection_truncated":true' in _prompt(turn)
            assert "continue targeted Search for unresolved necessary" in turn.instructions
            if len(self.turns) == 1:
                return SemanticTurnResponse(
                    calls=(
                        SearchCall(
                            questions=(
                                "What is NORECORD731ZZ?"
                                if missing == "empty_search"
                                else "What are Aster and Birch's January review durations?",
                            )
                        ),
                    )
                )
            if len(self.turns) == 2:
                assert turn.remaining_search_rounds == 1
                assert SemanticToolName.SEARCH_MEMORY in turn.allowed_tools
                return SemanticTurnResponse(
                    calls=(
                        SearchCall(
                            questions=(
                                "What is NORECORD984YY?"
                                if missing == "empty_search"
                                else "What does Cedar's review record say about January review "
                                "duration and outcome?",
                            )
                        ),
                    )
                )
            assert turn.remaining_search_rounds == 0
            assert SemanticToolName.SEARCH_MEMORY not in turn.allowed_tools
            if missing == "empty_search":
                assert all(not result.results.visible_evidence for result in turn.search_results)
                known = turn.context.visible_evidence[0]
                return SemanticTurnResponse(
                    calls=(
                        AnswerCall(
                            segments=(
                                AnswerSegment(
                                    text=known.content,
                                    factual=True,
                                    citation_handles=(known.handle,),
                                ),
                            ),
                            coverage_statement=(
                                "Partial answer from the initial review record. Both searches "
                                "returned no new records; the comparison is unresolved "
                                "within this search budget."
                            ),
                        ),
                    )
                )
            cedar = next(
                e
                for result in turn.search_results
                for e in result.results.visible_evidence
                if "Cedar" in e.content
            )
            statement = (
                "Cedar's January review remains pending; no duration is known."
                if missing
                else "Cedar's January review lasted 5 days."
            )
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text=statement,
                                factual=True,
                                citation_handles=(cedar.handle,),
                            ),
                        ),
                        coverage_statement=(
                            "Checked the January review records; Cedar's pending outcome "
                            "prevents a complete comparison."
                            if missing
                            else "Recovered Cedar's January duration from the review record."
                        ),
                    ),
                )
            )

    provider = SearchComparisonGaps()
    retrieval = PostgresRetrieval(connection_factory)
    loop = SemanticLoop(
        provider,
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
        object_state_store=TightQuestionStore(connection_factory, clock=FrozenClock(instant)),
    )
    request = SemanticRunRequest(
        tenant_id=tenant,
        semantic_run_id=context.snapshot.scope_id,
        principal=viewer,
        mode=RunMode.QUESTION,
        context=context,
        capabilities=frozenset({RunCapability.SEARCH, RunCapability.ANSWER}),
    )
    outcome = loop.run(request)
    assert outcome.disposition == SemanticDisposition.ANSWERED, outcome
    assert (outcome.searches, outcome.semantic_calls, outcome.repairs) == (2, 3, 0)
    assert len(provider.turns) == 3
    replay = loop.run(request)
    assert replay.replayed
    assert len(provider.turns) == 3


def test_comparison_retains_conflicting_reports_and_distinct_periods(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
):
    store, viewer, context = _seed_cases(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        mixed_periods=True,
    )
    result = store.search_current(tenant, viewer, context.snapshot, QUESTION)
    cedar = next(t for t in result.targets if t.canonical_name == "Cedar")
    entries = {e.dimension: e.statement for e in cedar.current.active_entries}
    assert "5 days" in entries["January review duration"]
    assert "7 days" in entries["January review duration disputed report"]
    assert "unresolved" in entries["January review duration disputed report"]
    assert "0 days" in entries["February review duration"]
    assert not result.selection_truncated
