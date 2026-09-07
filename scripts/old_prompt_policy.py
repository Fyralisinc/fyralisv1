"""Compose the old semantic policy with the current runtime repair contract for comparisons."""

from types import ModuleType

from fyralis.semantic_loop import prompts


def use_current_repair_contract(policy: ModuleType) -> ModuleType:
    """Keep old semantic instructions; do not revive retired runtime repair instructions."""
    policy._repair_guidance = prompts._repair_guidance
    policy.PROMPT_VERSION = f"{policy.PROMPT_VERSION}+repair-{prompts.PROTOCOL_VERSION}"
    policy.STATE_ONLY_PROMPT_VERSION = (
        f"{policy.STATE_ONLY_PROMPT_VERSION}+repair-{prompts.STATE_ONLY_PROTOCOL_VERSION}"
    )
    policy.PROTOCOL_VERSION = prompts.PROTOCOL_VERSION
    policy.STATE_ONLY_PROTOCOL_VERSION = prompts.STATE_ONLY_PROTOCOL_VERSION
    return policy
