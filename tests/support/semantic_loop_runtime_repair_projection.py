"""Shared scenario builders; contains no test cases."""

from fyralis.foundation import PrincipalContext, TenantId
from fyralis.retrieval import ContextBundle
from fyralis.semantic_loop import (
    RunCapability,
    RunMode,
    SemanticExecutionConfig,
    SemanticRunRequest,
)
from fyralis.semantic_loop.prompts import STATE_ONLY_PROMPT_VERSION, STATE_ONLY_PROTOCOL_VERSION


def _request(
    tenant: TenantId,
    viewer: PrincipalContext,
    context: ContextBundle,
) -> SemanticRunRequest:
    return SemanticRunRequest(
        tenant_id=tenant,
        semantic_run_id=context.snapshot.scope_id,
        principal=viewer,
        mode=RunMode.ASSIMILATE,
        capabilities=frozenset({RunCapability.OBJECT_STATE}),
        context=context,
        config=SemanticExecutionConfig(
            prompt_version=STATE_ONLY_PROMPT_VERSION,
            protocol_version=STATE_ONLY_PROTOCOL_VERSION,
            max_actions_per_finalization=20,
        ),
    )
