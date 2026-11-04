"""Shared scenario builders; contains no test cases."""

from fyralis.evidence import Evidence
from fyralis.foundation import PrincipalContext, RunId, TenantId
from fyralis.retrieval import BootstrapMode, BootstrapRequest, ContextBundle, PostgresRetrieval
from fyralis.semantic_loop import (
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticRunRequest,
)


def _start_run(
    retrieval: PostgresRetrieval,
    journal: PostgresRunJournal,
    tenant: TenantId,
    viewer: PrincipalContext,
    evidence: Evidence,
    run_id: str,
) -> ContextBundle:
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId(run_id),
            trigger_evidence_id=evidence.evidence_id,
        ),
    )
    journal.begin_or_load(
        SemanticRunRequest(
            tenant_id=tenant,
            semantic_run_id=RunId(run_id),
            principal=viewer,
            mode=RunMode.ASSIMILATE,
            capabilities=frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT}),
            context=context,
        )
    )
    return context
