"""Synthesis must not silently inherit the former small ordinary-reader view."""

import pytest

from fyralis.answering import QuestionRequest
from fyralis.app import compose_runtime
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, RunId
from fyralis.objects import ObjectRegistry
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    SemanticExecutionConfig,
    SemanticTurnResponse,
)
from tests.retrieval.conftest import principal, register_object
from tests.support.semantic_loop_state_discovery import seed


@pytest.mark.parametrize(
    "version,has_later",
    [
        ("product-ask-v34-saved-goal-context", False),
        ("product-ask-v35-qualified-findings", True),
    ],
)
def test_qualified_current_synthesis_delivers_later_direction_beside_long_earlier_account(
    connection_factory,
    tenant,
    instant,
    version,
    has_later,
):
    evidence_ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    object_registry = ObjectRegistry(
        connection_factory, evidence_ledger, clock=FrozenClock(instant)
    )
    old = register_object(object_registry, tenant, "Release process", "old-release-process")
    later = register_object(object_registry, tenant, "Release direction", "new-release-direction")
    seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        old,
        "Release work has a history of release coordination. " * 120,
    )
    seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        later,
        "A later release report proposes front-porting the fix. "
        + "Known scope remains qualified. " * 110,
    )
    seen = []

    class Author:
        def deliberate(self, turn):
            entries = [e for t in turn.object_local_states for e in t.entries]
            assert any("front-porting" in e.statement for e in entries) is has_later
            assert any("history of release" in e.statement for e in entries)
            seen.append(turn)
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=tuple(
                            AnswerSegment(
                                text=e.statement,
                                factual=True,
                                state_entry_version_ids=(e.entry_version_id,),
                                citation_handles=e.supporting_evidence_handles,
                            )
                            for e in entries
                        ),
                        coverage_statement="Qualified recorded accounts.",
                    ),
                )
            )

    app = compose_runtime(connection_factory, Author())
    answer = app.answering.ask_with_receipt(
        QuestionRequest(
            tenant_id=tenant,
            principal=principal(tenant),
            question_run_id=RunId("qualified-product-context"),
            question="What do the records establish about release work and its current direction?",
            state_candidate_version_ids=(f"{old.object_id}-role-v1", f"{later.object_id}-role-v1"),
            config=SemanticExecutionConfig(product_question=True, prompt_version=version),
        )
    )
    assert len(seen) == 1 and len(answer.answer.segments) == (2 if has_later else 1)
    assert any("front-porting" in s.text for s in answer.answer.segments) is has_later
