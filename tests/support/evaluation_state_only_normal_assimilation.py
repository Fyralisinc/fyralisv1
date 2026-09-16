"""Shared scenario builders; contains no test cases."""

from fyralis.evidence import (
    Evidence,
)
from fyralis.foundation import (
    PrincipalContext,
    RunId,
)
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    STATE_ONLY_PROMPT_VERSION,
    STATE_ONLY_PROTOCOL_VERSION,
    RunCapability,
    RunMode,
    SemanticExecutionConfig,
    SemanticRunRequest,
)


def _state_only_request(
    retrieval: PostgresRetrieval,
    viewer: PrincipalContext,
    run_id: str,
    evidence: tuple[Evidence, ...],
) -> SemanticRunRequest:
    context = retrieval.bootstrap(
        viewer.tenant_id,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId(run_id),
            trigger_evidence_ids=tuple(item.evidence_id for item in evidence),
        ),
    )
    context = context.model_copy(
        update={
            "current_propositions": (),
            "historical_predecessors": (),
            "directly_affected_propositions": (),
        }
    )
    return SemanticRunRequest(
        tenant_id=viewer.tenant_id,
        semantic_run_id=RunId(run_id),
        principal=viewer,
        mode=RunMode.ASSIMILATE,
        capabilities=frozenset({RunCapability.OBJECT_STATE}),
        context=context,
        config=SemanticExecutionConfig(
            prompt_version=STATE_ONLY_PROMPT_VERSION,
            protocol_version=STATE_ONLY_PROTOCOL_VERSION,
            max_search_rounds=0,
            max_new_investigations_per_run=0,
            max_activated_investigations_per_run=0,
        ),
    )
