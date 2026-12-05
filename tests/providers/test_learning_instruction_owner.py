"""Current directions preserve policy bytes without rewriting a historical transport."""

import hashlib

import pytest

from fyralis.providers.learning_wire import learning_effect_instructions
from fyralis.semantic_loop import HUMAN_INQUIRY_GUIDANCE, learning_hypothesis_instructions
from fyralis.semantic_loop.prompts import LEARNING_SOURCE_READ_GUIDANCE
from tests.providers.test_learning_effect_phase_contract import _context


@pytest.mark.parametrize(
    "exploratory,published,expected",
    [
        (False, False, "2958295c4c6c5be0715783e42d588895ec69ac87483e8395818ad31158a8c8dd"),
        (False, True, "3f09f1f07aa41cd8def6af1fa76803ab4e477423be5bd8df42e9f42d11397bcc"),
        (False, None, "fbc9ac5ccf2da1cb51430d61215e9d4b6015c1d2a9bdb451c398bb0ca22bd4a6"),
        (True, False, "06f8a92abd848dae50bfc3b046d2e6993f11a12c0351a7bb989efe2636fecf24"),
        (True, True, "a0724bd96cdda56fa297a3c28502211cbd13e18bdede982a7d1ff771649a6dbb"),
        (True, None, "0f16a0d93db4af74474afe2dc2dd716a0c57641252450c46ab77d0fb38b6096f"),
    ],
)
def test_current_native_policy_preserves_each_existing_phase(exploratory, published, expected):
    context = _context(published=published) if published is not None else None
    emitted = learning_effect_instructions(exploratory=exploratory, context=context)
    # Prompt v75 deliberately adds one shared guide in concrete effect contexts.
    # Preserve the pre-existing phase policy byte for byte underneath that addition.
    assert emitted.count(HUMAN_INQUIRY_GUIDANCE) == (1 if context is not None else 0)
    previous_policy = emitted.replace(HUMAN_INQUIRY_GUIDANCE, "", 1)
    # v83 deliberately replaces only the shared source-read/correction directions.
    # Preserve all surrounding phase policy against the existing byte-level witness.
    assert emitted.count(LEARNING_SOURCE_READ_GUIDANCE) == 1
    assert "Retry an exact read when possible" not in emitted
    for instructions in (
        emitted,
        learning_hypothesis_instructions(exploratory=exploratory),
    ):
        assert instructions.count(LEARNING_SOURCE_READ_GUIDANCE) == 1
        assert "Do not repeat an unchanged failed reference" in instructions
        assert "a failed read never establishes source absence" in instructions
    previous_policy = previous_policy.replace(
        LEARNING_SOURCE_READ_GUIDANCE + "\n",
        "When using the native search_state_history tool to open known records, pass their "
        "exact locators or issue keys in source_reads. Jira root reads include authorized "
        "comments. The first question describes the read's purpose; other questions remain "
        "discovery searches. Do not retry the same named read by rephrasing prose. Use a full "
        "locator for an ambiguous key.\n",
        1,
    ).replace(
        "Correct a failed exact reference using the tool feedback and delivered metadata; "
        "state a retrieval gap if still unavailable.",
        "Retry an exact read when possible; state a retrieval gap if still unavailable.",
        1,
    )
    # The current effect permits a supported finding and its open inquiry together.
    # Require both new directions and preserve the byte witness for surrounding policy.
    comparison = (
        "When the records support a reusable bounded comparison, submit learned_belief with the exact\n"
        "cases, conditions, exceptions and limits. If two reports directly record outcomes under comparable\n"
        "stated conditions, save their scoped reported comparison even while the causal account needs more\n"
        "evidence. Judge falsification against that scoped comparison. If the broader explanation remains\n"
        "consequentially open, include next_needed with that learned_belief to retain the inquiry as well. "
        "Use investigation alone only when no independently\n"
        "supported, useful comparison or finding can be published. Do not seek an experiment simply because\n"
        "descriptive understanding cannot establish causality.\n"
    )
    publication = (
        "inquiry. Use next_needed on learned_belief to keep the unresolved question open "
        "while publishing the supported finding as State. An investigation alone does not "
        "publish a comparison for Ask. "
    )
    assert emitted.count(comparison) == (0 if exploratory else 1)
    assert emitted.count(publication) == 1
    previous_policy = previous_policy.replace(
        comparison,
        "When the meaningful question remains consequentially unresolved, use the existing investigation\n"
        "outcome with its actual unresolved question and decisive next_needed; do not mark it settled\n"
        "because a narrower comparison is supported. Do not manufacture an inquiry when the records suffice,\n"
        "or seek an experiment simply because descriptive understanding cannot establish causality.\n",
        1,
    ).replace(
        publication,
        "inquiry. next_needed is the inquiry's decisive remaining evidence need. ",
        1,
    )
    assert hashlib.sha256(previous_policy.encode()).hexdigest() == expected
