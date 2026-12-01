from types import SimpleNamespace

import pytest

from fyralis.semantic_loop import RunMode, SemanticExecutionConfig
from fyralis.semantic_loop.runtime import _question_requires_evidence_search


@pytest.mark.parametrize(
    ("question", "requires_sources"),
    [
        ("Compare the September 7 and September 14 source records.", False),
        ("Compare the original September 7 and September 14 source records.", True),
        ("Compare STR-4298's original description with its later audit comment.", True),
        ("Read the original launch description and comment.", True),
        ("Repeat the acceptance criterion word for word.", True),
        ("How did the initial description differ from the later comment?", True),
        ("What changed between these source records?", False),
        ("What changed between these original source records?", True),
        ("What is the current human audit status?", False),
        ("Compare the team's current goals and priorities.", False),
        ("What did the auditor finish?", False),
        ("Were the bridge-node changes applied and verified?", False),
    ],
)
def test_source_intent_follows_the_request_not_word_adjacency(question, requires_sources):
    request = SimpleNamespace(
        mode=RunMode.QUESTION,
        config=SemanticExecutionConfig(),
        context=SimpleNamespace(trigger=SimpleNamespace(question=question)),
    )
    assert _question_requires_evidence_search(request) is requires_sources


def test_internal_assessment_template_is_not_user_source_audit_intent():
    request = SimpleNamespace(
        mode=RunMode.QUESTION,
        config=SemanticExecutionConfig(goal_gap=True),
        context=SimpleNamespace(
            trigger=SimpleNamespace(question="Verify prior cited originals and assess the Goal.")
        ),
    )
    assert not _question_requires_evidence_search(request)
    request.config = SemanticExecutionConfig()
    assert _question_requires_evidence_search(request)
