"""Correct a model-invented Search reference through native reading and release."""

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
from tests.retrieval.conftest import principal, register_object
from tests.semantic_loop.conftest import evidence_ledger as evidence_ledger
from tests.semantic_loop.conftest import memory_ledger as memory_ledger
from tests.semantic_loop.conftest import object_registry as object_registry
from tests.support.semantic_loop_state_discovery import seed


@pytest.mark.parametrize("correct_reference", [True, False])
def test_nonissued_search_reference_corrects_reads_releases_and_replays(
    connection_factory,
    evidence_ledger,
    object_registry,
    memory_ledger,
    tenant,
    correct_reference,
):
    viewer = principal(tenant)
    owner = register_object(object_registry, tenant, "Vega", "vega")
    evidence = seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        owner,
        "Vega requires a reviewed recovery rehearsal before launch. " * 8,
    )
    retrieval = PostgresRetrieval(connection_factory)
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("correct-search-reference"),
            question="Read the original Vega launch requirement.",
            object_ids=(owner.object_id,),
            budget=RetrievalBudget(max_results=1, max_characters=256),
        ),
    )
    assert not context.visible_evidence
    unissued = RunHandle(kind=HandleKind.EVIDENCE, token="h_" + "f" * 24)

    class Provider:
        calls = 0
        issued = None

        def deliberate(self, turn):
            self.calls += 1
            if self.calls == 1:
                entry = next(entry for obj in turn.object_local_states for entry in obj.entries)
                self.issued = entry.supporting_evidence_handles[0]
                assert self.issued != unissued
                assert self.issued not in turn.model_evidence_handles
            if self.calls <= 2:
                if self.calls == 2:
                    assert turn.remaining_search_rounds == 1
                    assert turn.search_results == ()
                    assert turn.repair_scope is not None
                    assert turn.repair_scope.issues[0].code == "search_reference_not_issued"
                    assert SemanticToolName.SEARCH_MEMORY in (
                        turn.repair_scope.allowed_replacement_tools
                    )
                    assert "bounded correction" in turn.instructions
                chosen = self.issued if self.calls == 2 and correct_reference else unissued
                return SemanticTurnResponse(calls=(SearchCall(questions=(str(chosen),)),))
            assert self.calls == 3 and turn.remaining_search_rounds == 0
            original = next(
                item
                for search in turn.search_results
                for item in search.results.visible_evidence
                if item.handle == self.issued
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
                        coverage_statement="The explicitly read original launch requirement.",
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
    if correct_reference:
        assert outcome.disposition == SemanticDisposition.ANSWERED, outcome
        assert (outcome.semantic_calls, outcome.searches, outcome.semantic_repairs) == (3, 1, 1)
        assert outcome.answer_citations[0].evidence_id == evidence.evidence_id
        original = evidence_ledger.get(tenant, evidence.evidence_id, viewer)
        assert original is not None
        assert outcome.answer.segments[0].text == original.candidate.content
        assert outcome.answer.segments[0].citation_handles == (provider.issued,)
    else:
        assert outcome.disposition == SemanticDisposition.FAILED_TERMINAL, outcome
        assert outcome.error_code == "semantic_repair_exhausted"
        assert (outcome.semantic_calls, outcome.searches, outcome.semantic_repairs) == (2, 0, 2)
        assert outcome.answer is None
    assert outcome.memory_commit is None and outcome.object_state_receipt is None
    replay = loop.run(request)
    assert replay.replayed and replay.answer == outcome.answer
    assert provider.calls == (3 if correct_reference else 2)
