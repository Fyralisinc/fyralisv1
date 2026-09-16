"""Current repair never forces KEEP for unsupported State."""

import pytest

from fyralis.semantic_loop import prompts
from fyralis.semantic_loop.types import RunMode


@pytest.mark.parametrize("state_only", [False, True])
def test_current_semantic_policy_drops_forced_keep(state_only: bool) -> None:
    for mode in (RunMode.ASSIMILATE, RunMode.QUESTION):
        for policy in (prompts,):
            assert prompts.dependency_meaning_guidance(mode) in policy.trusted_instructions(
                mode, state_only=state_only
            )
    for policy in (prompts,):
        rendered = policy.trusted_instructions(
            RunMode.ASSIMILATE,
            "call_2:object_state_basis_does_not_address_dimension",
            state_only=state_only,
        )
        assert "reconsidered_evidence_handles" in rendered
        assert "including frozen siblings" in rendered
        assert "Replace the invalid REVISE with KEEP" not in rendered
        assert (
            "The current Evidence does not answer the issued entry's exact question" not in rendered
        )
