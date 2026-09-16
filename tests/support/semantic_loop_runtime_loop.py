"""Shared scenario builders; contains no test cases."""

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import PrincipalContext, RunHandle, RunId, TenantId
from fyralis.objects import (
    ObjectRegistry,
)
from fyralis.retrieval import (
    BootstrapMode,
    BootstrapRequest,
    ContextBundle,
    PostgresRetrieval,
)
from fyralis.semantic_loop import (
    RunCapability,
    RunMode,
    SemanticExecutionConfig,
    SemanticRunRequest,
)
from tests.retrieval.conftest import (
    bind_objects,
    commit_evidence,
    principal,
    register_object,
)


def _seed_assimilation(
    retrieval: PostgresRetrieval,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    *,
    run_id: str,
    content: str = "Atlas is approved.",
) -> tuple[ContextBundle, PrincipalContext, RunHandle]:
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", f"{run_id}-atlas")
    trigger = commit_evidence(
        evidence_ledger,
        tenant,
        attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
        source=f"{run_id}-signals",
        item="approval",
        content=content,
    )
    bind_objects(object_registry, trigger, (atlas,), viewer)
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId(run_id),
            trigger_evidence_id=trigger.evidence_id,
        ),
    )
    assert context.trigger.evidence_handle is not None
    return context, viewer, context.trigger.evidence_handle


def _run_request(
    tenant: TenantId,
    viewer: PrincipalContext,
    context: ContextBundle,
    *,
    config: SemanticExecutionConfig | None = None,
) -> SemanticRunRequest:
    return SemanticRunRequest(
        tenant_id=tenant,
        semantic_run_id=context.snapshot.scope_id,
        principal=viewer,
        mode=RunMode.ASSIMILATE,
        capabilities=frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT}),
        context=context,
        config=config or SemanticExecutionConfig(),
    )
