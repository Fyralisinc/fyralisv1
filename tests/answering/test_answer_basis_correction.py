"""Cited nonfactual Answer rejection must permit explicit correction and native replay."""

import json

import pytest

from fyralis.foundation import RunId
from fyralis.providers.codex_cli import _parse_transport_response
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticLoop,
    SemanticRunRequest,
    TrustedAdmission,
)
from tests.retrieval.conftest import principal, register_object
from tests.semantic_loop.conftest import evidence_ledger as evidence_ledger
from tests.semantic_loop.conftest import memory_ledger as memory_ledger
from tests.semantic_loop.conftest import object_registry as object_registry
from tests.support.semantic_loop_state_discovery import seed


@pytest.mark.postgres
@pytest.mark.parametrize("correct", (True, False))
def test_cited_nonfactual_answer_corrects_and_replays(
    connection_factory,
    evidence_ledger,
    object_registry,
    memory_ledger,
    tenant,
    correct,
):
    viewer = principal(tenant)
    owner = register_object(object_registry, tenant, "Vega", "vega")
    source = seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        owner,
        "Vega launch is blocked by security approval; Mira owns approval.",
    )
    retrieval = PostgresRetrieval(connection_factory)
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("answer-basis-correction"),
            question="What blocks Vega launch?",
            object_ids=(owner.object_id,),
        ),
    )
    assert context.visible_evidence

    class Provider:
        calls = 0

        def deliberate(self, turn):
            self.calls += 1
            if self.calls == 2:
                assert "set factual=true" in turn.instructions
                assert turn.protocol_issues[0].code == (
                    "answer_nonfactual_basis_requires_factual_true_or_empty_basis"
                )
            # Exercise the actual wire compiler, not a constructed AnswerSegment.
            wire = turn.model_copy(
                update={"question_findings": True, "max_input_characters": 200000}
            )
            return _parse_transport_response(
                wire,
                json.dumps(
                    {
                        "calls": [
                            {
                                "tool": "answer",
                                "segments": [
                                    {
                                        "claim": "Vega launch is blocked by security approval; Mira owns approval.",
                                        "conditions": [],
                                        "uncertainty": [],
                                        "factual": self.calls == 2 and correct,
                                        "basis": [context.visible_evidence[0].handle.token],
                                    }
                                ],
                                "coverage_statement": "The fictional launch record.",
                            }
                        ]
                    }
                ).encode(),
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
        capabilities=frozenset({RunCapability.ANSWER, RunCapability.SEARCH}),
        context=context,
        config=SemanticExecutionConfig(max_protocol_corrections=1),
    )
    result = loop.run(request)
    assert provider.calls == 2
    if correct:
        assert result.disposition == SemanticDisposition.ANSWERED, result
        assert result.answer_citations[0].evidence_id == source.evidence_id
        assert "Mira" in result.answer.segments[0].text
    else:
        assert result.disposition == SemanticDisposition.FAILED_TERMINAL
        assert result.error_code == "protocol_correction_exhausted"
        assert result.answer is None
    assert result.memory_commit is None and result.object_state_receipt is None
    replay = loop.run(request)
    assert replay.replayed and replay.answer == result.answer and provider.calls == 2
