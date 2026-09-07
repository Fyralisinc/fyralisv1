"""The current and historical semantic policies share the current repair contract."""

import subprocess
import types

import pytest

from fyralis.semantic_loop import prompts
from fyralis.semantic_loop.types import RunMode
from scripts.old_prompt_policy import use_current_repair_contract


@pytest.mark.parametrize("state_only", [False, True])
def test_both_semantic_policies_drop_forced_keep(state_only: bool) -> None:
    source = subprocess.check_output(
        ["git", "show", "e8cce5cf:src/fyralis/semantic_loop/prompts.py"], text=True
    )
    old = types.ModuleType("historical_semantic_policy_test")
    exec(compile(source, "historical-prompts.py", "exec"), old.__dict__)
    before = old.trusted_instructions(RunMode.ASSIMILATE, state_only=state_only)
    use_current_repair_contract(old)
    after = old.trusted_instructions(RunMode.ASSIMILATE, state_only=state_only)
    assert after.startswith(before)
    for mode in (RunMode.ASSIMILATE, RunMode.QUESTION):
        for policy in (old, prompts):
            assert prompts.dependency_meaning_guidance(mode) in policy.trusted_instructions(
                mode, state_only=state_only
            )
    for policy in (old, prompts):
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
    assert old.STATE_ONLY_PROTOCOL_VERSION == prompts.STATE_ONLY_PROTOCOL_VERSION
