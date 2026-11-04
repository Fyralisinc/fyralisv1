"""Compose the old semantic policy with the current runtime repair contract for comparisons."""

from types import ModuleType

from fyralis.semantic_loop import prompts


def use_current_repair_contract(policy: ModuleType) -> ModuleType:
    """Keep old semantic instructions; do not revive retired runtime repair instructions."""
    original = policy.trusted_instructions

    def with_current_meaning(mode, *args, **kwargs):
        return original(mode, *args, **kwargs) + "\n\n" + prompts.dependency_meaning_guidance(mode)

    policy.trusted_instructions = with_current_meaning
    policy._repair_guidance = prompts._repair_guidance
    policy.PROMPT_VERSION = (
        f"{policy.PROMPT_VERSION}+meaning-and-repair-"
        f"{prompts.PROMPT_VERSION}-{prompts.PROTOCOL_VERSION}"
    )
    policy.STATE_ONLY_PROMPT_VERSION = (
        f"{policy.STATE_ONLY_PROMPT_VERSION}+meaning-and-repair-"
        f"{prompts.STATE_ONLY_PROMPT_VERSION}-{prompts.STATE_ONLY_PROTOCOL_VERSION}"
    )
    policy.PROTOCOL_VERSION = prompts.PROTOCOL_VERSION
    policy.STATE_ONLY_PROTOCOL_VERSION = prompts.STATE_ONLY_PROTOCOL_VERSION
    return policy
