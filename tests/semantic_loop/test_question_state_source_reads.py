import re

import pytest

from fyralis.foundation import HandleKind, RunHandle, RunId
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval, RetrievalBudget
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SearchCall,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticLoop,
    SemanticRunRequest,
    SemanticToolName,
    SemanticTurnResponse,
    TrustedAdmission,
)
from tests.retrieval.conftest import commit_evidence, principal, register_object
from tests.support.semantic_loop_state_discovery import seed


@pytest.mark.parametrize("correct_mistake", [False, True])
@pytest.mark.parametrize(
    "question",
    [
        "Quote the exact original Vega launch requirement.",
        "Compare the original current and prior Vega source records for launch readiness.",
        "Read the original Vega launch description and comment.",
    ],
)
def test_question_reads_issued_state_source_then_releases_and_replays(
    connection_factory,
    evidence_ledger,
    object_registry,
    memory_ledger,
    tenant,
    correct_mistake,
    question,
):
    viewer = principal(tenant)
    owner = register_object(object_registry, tenant, "Vega", "vega")
    evidence = seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        owner,
        "Vega requires a reviewed recovery rehearsal before its launch. " * 8,
    )
    commit_evidence(
        evidence_ledger,
        tenant,
        source="unrelated-manual",
        item="read-instructions",
        content="Read this unrelated manual before starting. " * 12,
    )
    retrieval = PostgresRetrieval(connection_factory)
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("state-source-question"),
            question=question,
            object_ids=(owner.object_id,),
            budget=RetrievalBudget(max_results=1, max_characters=256),
        ),
    )
    assert not context.visible_evidence  # The original does not fit; its State does.

    class Provider:
        calls = 0
        handle = None

        def deliberate(self, turn):
            self.calls += 1
            if self.calls == 1:
                assert turn.instructions.startswith("Original Evidence required for this question.")
                entry = next(e for obj in turn.object_local_states for e in obj.entries)
                self.handle = entry.supporting_evidence_handles[0]
                assert self.handle not in turn.model_evidence_handles
                example = next(
                    value
                    for value in re.findall(r'"([^"]+)"', turn.instructions)
                    if "evidence:<issued token>" in value
                )
                return SemanticTurnResponse(
                    calls=(
                        SearchCall(
                            questions=(example.replace("<issued token>", self.handle.token),)
                        ),
                    )
                )
            original = next(
                item
                for search in turn.search_results
                for item in search.results.visible_evidence
                if item.handle == self.handle
            )
            assert turn.remaining_search_rounds == 0
            assert len(turn.search_results[0].results.visible_evidence) == 1
            if self.calls == 3:
                assert turn.repair_scope is not None
                assert "bounded correction" in turn.instructions
            citation = (
                RunHandle(kind=HandleKind.EVIDENCE, token="h_" + "f" * 24)
                if correct_mistake and self.calls == 2
                else original.handle
            )
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text=original.content,
                                factual=True,
                                citation_handles=(citation,),
                            ),
                        ),
                        coverage_statement="The original Vega launch requirement.",
                    ),
                )
            )

    provider = Provider()
    loop = SemanticLoop(
        provider,
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        PostgresRunJournal(connection_factory),
        object_state_store=PostgresObjectLocalStateStore(connection_factory),
    )
    request = SemanticRunRequest(
        tenant_id=tenant,
        semantic_run_id=context.snapshot.scope_id,
        principal=viewer,
        mode=RunMode.QUESTION,
        capabilities=frozenset({RunCapability.SEARCH, RunCapability.ANSWER}),
        context=context,
        config=SemanticExecutionConfig(
            max_search_rounds=1, max_semantic_repairs=1, max_protocol_corrections=1
        ),
    )
    outcome = loop.run(request)
    expected_calls = 3 if correct_mistake else 2
    assert outcome.disposition == SemanticDisposition.ANSWERED, outcome
    assert (outcome.semantic_calls, outcome.searches, outcome.repairs) == (
        expected_calls,
        1,
        int(correct_mistake),
    )
    assert outcome.answer_citations[0].evidence_id == evidence.evidence_id
    original = evidence_ledger.get(tenant, evidence.evidence_id, viewer)
    assert outcome.answer.segments[0].text == original.candidate.content
    replay = loop.run(request)
    assert replay.replayed and replay.answer == outcome.answer
    assert provider.calls == expected_calls


@pytest.mark.parametrize("reduce_request", [False, True])
def test_oversized_question_source_read_is_corrected_within_original_limits(
    connection_factory,
    evidence_ledger,
    object_registry,
    memory_ledger,
    tenant,
    reduce_request,
):
    viewer = principal(tenant)
    owners = tuple(
        register_object(object_registry, tenant, name, name.lower()) for name in ("Vega", "Rigel")
    )
    for owner in owners:
        seed(
            connection_factory,
            evidence_ledger,
            object_registry,
            tenant,
            owner,
            (owner.canonical_name + " requires a reviewed recovery rehearsal before launch. ") * 60,
        )
    retrieval = PostgresRetrieval(connection_factory)
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("state-source-budget-question"),
            question="Quote one original Vega or Rigel launch requirement.",
            object_ids=tuple(owner.object_id for owner in owners),
            budget=RetrievalBudget(max_results=1, max_characters=256),
        ),
    )
    assert not context.visible_evidence

    class Provider:
        calls = 0
        handles = ()

        def deliberate(self, turn):
            self.calls += 1
            if self.calls == 1:
                self.handles = tuple(
                    e.supporting_evidence_handles[0]
                    for obj in turn.object_local_states
                    for e in obj.entries
                )
                assert len(self.handles) == 2
            if self.calls <= 2:
                if self.calls == 2:
                    assert turn.remaining_search_rounds == 1
                    assert turn.repair_scope is not None
                    assert turn.repair_scope.allowed_replacement_tools == (
                        SemanticToolName.SEARCH_MEMORY,
                    )
                    assert "max_characters=5000" in turn.instructions
                    assert "fewer exact Evidence references" in turn.instructions
                chosen = self.handles[:1] if reduce_request and self.calls == 2 else self.handles
                return SemanticTurnResponse(
                    calls=(SearchCall(questions=("Read " + " and ".join(map(str, chosen)),)),)
                )
            assert turn.remaining_search_rounds == 0
            original = next(
                item
                for search in turn.search_results
                for item in search.results.visible_evidence
                if item.handle == self.handles[0]
            )
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text=original.content,
                                factual=True,
                                citation_handles=(original.handle,),
                            ),
                        ),
                        coverage_statement="One requested original requirement.",
                    ),
                )
            )

    provider = Provider()
    loop = SemanticLoop(
        provider,
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        PostgresRunJournal(connection_factory),
        object_state_store=PostgresObjectLocalStateStore(connection_factory),
    )
    request = SemanticRunRequest(
        tenant_id=tenant,
        semantic_run_id=context.snapshot.scope_id,
        principal=viewer,
        mode=RunMode.QUESTION,
        capabilities=frozenset({RunCapability.SEARCH, RunCapability.ANSWER}),
        context=context,
        config=SemanticExecutionConfig(
            max_search_rounds=1,
            max_semantic_repairs=1,
            max_protocol_corrections=1,
            search_max_characters=5000,
        ),
    )
    outcome = loop.run(request)
    if reduce_request:
        assert outcome.disposition == SemanticDisposition.ANSWERED, outcome
        assert (outcome.semantic_calls, outcome.searches, outcome.semantic_repairs) == (3, 1, 1)
        assert outcome.answer.segments[0].citation_handles == (provider.handles[0],)
    else:
        assert outcome.disposition == SemanticDisposition.FAILED_TERMINAL, outcome
        assert outcome.error_code == "semantic_repair_exhausted"
        assert (outcome.semantic_calls, outcome.searches, outcome.semantic_repairs) == (2, 0, 2)
        assert outcome.answer is None
    assert outcome.memory_commit is None and outcome.object_state_receipt is None
    replay = loop.run(request)
    assert replay.replayed and replay.answer == outcome.answer
    assert provider.calls == (3 if reduce_request else 2)
