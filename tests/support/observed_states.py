from collections.abc import Callable
from datetime import datetime

from psycopg import Connection

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, PrincipalContext, RunId, TenantId
from fyralis.objects import Object, ObjectKind, ObjectRegistry
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticRunRequest,
)
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateFormationContext,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object


def _seed_connected_observed_states(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    *,
    compartments: tuple[str, ...] = (),
    connected: bool = True,
    paired: bool = True,
    owner_count: int = 3,
    observed_records: tuple[tuple[str, str, str], ...] | None = None,
) -> tuple[PrincipalContext, Object, tuple[Object, ...], PostgresObjectLocalStateStore]:
    viewer = principal(tenant, *compartments)
    workflow = register_object(
        object_registry,
        tenant,
        "Release Readiness Workflow",
        "learning-runtime-workflow",
        kind=ObjectKind.SYSTEM,
    )
    projects = tuple(
        register_object(
            object_registry,
            tenant,
            name,
            f"learning-runtime-project-{index}",
        )
        for index, name in enumerate(
            (
                (
                    "Atlas",
                    "Beacon",
                    "Comet",
                    "Delta",
                    "Echo",
                    "Foxtrot",
                    *tuple(f"Project {n}" for n in range(7, owner_count + 1)),
                )
            )[:owner_count],
            start=1,
        )
    )
    connectors = (
        (workflow,) * len(projects)
        if connected
        else tuple(
            register_object(
                object_registry,
                tenant,
                f"Independent Workflow {index}",
                f"learning-runtime-independent-workflow-{index}",
                kind=ObjectKind.SYSTEM,
            )
            for index in range(1, len(projects) + 1)
        )
    )
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresObjectLocalStateStore(connection_factory, clock=FrozenClock(instant))
    if observed_records is not None and len(observed_records) != len(projects):
        raise ValueError("Each fixture project needs a source, project fact and workflow fact")
    for index, project in enumerate(projects, start=1):
        connector = connectors[index - 1]
        content = f"{project.canonical_name} was reviewed through {connector.canonical_name}."
        statement = f"{project.canonical_name} has " + (
            "assigned rollback ownership." if index == 3 else "no assigned rollback owner."
        )
        workflow_statement = (
            f"{connector.canonical_name} currently uses the "
            + ("pre-approved automated review path" if index == 3 else "manual review path")
            + f" for {project.canonical_name}."
        )
        if observed_records is not None:
            content, statement, workflow_statement = observed_records[index - 1]
        evidence = commit_evidence(
            evidence_ledger,
            tenant,
            source=f"learning-runtime-{index}",
            item="readiness",
            content=content,
            compartments=frozenset(compartments),
        )
        bind_objects(object_registry, evidence, (project, connector), viewer)
        run_id = RunId(f"learning-runtime-observed-{index}")
        context = retrieval.bootstrap(
            tenant,
            viewer,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=run_id,
                trigger_evidence_id=evidence.evidence_id,
            ),
        )
        journal.begin_or_load(
            SemanticRunRequest(
                tenant_id=tenant,
                semantic_run_id=run_id,
                principal=viewer,
                mode=RunMode.ASSIMILATE,
                capabilities=frozenset({RunCapability.OBJECT_STATE}),
                context=context,
            )
        )
        mutation = make_object_local_state_entry_mutation(
            operation_ordinal=1,
            operation="add",
            dimension="rollback ownership",
            entry_id=f"learning-runtime-entry-{index}",
            entry_version=1,
            entry_version_id=f"learning-runtime-entry-{index}-v1",
            statement=statement,
            basis_evidence_ids=(evidence.evidence_id,),
            grounded_object_ids=(project.object_id, connector.object_id),
            predecessor_version_id=None,
            close_disposition=None,
            close_reason=None,
        )
        project_effect = make_object_local_state_entry_effect(
            effect_ordinal=1,
            object_id=project.object_id,
            expected_object_version=project.object_version,
            expected_state_version=0,
            expected_prior_effect_digest=None,
            supporting_evidence_ids=(evidence.evidence_id,),
            grounded_object_ids=(project.object_id, connector.object_id),
            entry_mutations=(mutation,),
            active_entry_version_ids=(mutation.entry_version_id,),
            access_scope_digest=context.snapshot.access_scope_digest,
            formation_context=ObjectLocalStateFormationContext(
                turn_request_digest=(str(index) * 64)[:64],
                model_evidence_ids=(evidence.evidence_id,),
                trigger_evidence_ids=(evidence.evidence_id,),
            ),
        )
        if not paired:
            store.apply_effects(tenant, run_id, viewer, (project_effect,))
            continue
        connector_head = (
            store.load(tenant, viewer, context.snapshot, (connector.object_id,)).targets[0].current
        )
        connector_mutation = make_object_local_state_entry_mutation(
            operation_ordinal=1,
            operation="add",
            dimension=f"{project.canonical_name} review path",
            entry_id=f"learning-runtime-connector-entry-{index}",
            entry_version=1,
            entry_version_id=f"learning-runtime-connector-entry-{index}-v1",
            statement=workflow_statement,
            basis_evidence_ids=(evidence.evidence_id,),
            grounded_object_ids=(connector.object_id, project.object_id),
            predecessor_version_id=None,
            close_disposition=None,
            close_reason=None,
        )
        connector_effect = make_object_local_state_entry_effect(
            effect_ordinal=2,
            object_id=connector.object_id,
            expected_object_version=connector.object_version,
            expected_state_version=0 if connector_head is None else connector_head.state_version,
            expected_prior_effect_digest=(
                None if connector_head is None else connector_head.effect_digest
            ),
            supporting_evidence_ids=(evidence.evidence_id,),
            grounded_object_ids=(connector.object_id, project.object_id),
            entry_mutations=(connector_mutation,),
            active_entry_version_ids=tuple(
                sorted(
                    {
                        *(
                            ()
                            if connector_head is None
                            else connector_head.active_entry_version_ids
                        ),
                        connector_mutation.entry_version_id,
                    }
                )
            ),
            access_scope_digest=context.snapshot.access_scope_digest,
            formation_context=ObjectLocalStateFormationContext(
                turn_request_digest=(str(index) * 64)[:64],
                model_evidence_ids=(evidence.evidence_id,),
                trigger_evidence_ids=(evidence.evidence_id,),
            ),
        )
        store.apply_effects(tenant, run_id, viewer, (project_effect, connector_effect))
    return viewer, workflow, projects, store


def _append_connected_observed_states(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    viewer: PrincipalContext,
    workflow: Object,
    projects: tuple[Object, ...],
    store: PostgresObjectLocalStateStore,
) -> None:
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    for index, project in enumerate(projects, start=4):
        evidence = commit_evidence(
            evidence_ledger,
            tenant,
            source=f"learning-runtime-later-{index}",
            item="readiness",
            content=f"{project.canonical_name} remains in the Release Readiness Workflow.",
        )
        bind_objects(object_registry, evidence, (project, workflow), viewer)
        run_id = RunId(f"learning-runtime-later-observed-{index}")
        context = retrieval.bootstrap(
            tenant,
            viewer,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=run_id,
                trigger_evidence_id=evidence.evidence_id,
            ),
        )
        journal.begin_or_load(
            SemanticRunRequest(
                tenant_id=tenant,
                semantic_run_id=run_id,
                principal=viewer,
                mode=RunMode.ASSIMILATE,
                capabilities=frozenset({RunCapability.OBJECT_STATE}),
                context=context,
            )
        )
        project_head = (
            store.load(tenant, viewer, context.snapshot, (project.object_id,)).targets[0].current
        )
        assert project_head is not None and len(project_head.active_entries) == 1
        workflow_head = (
            store.load(tenant, viewer, context.snapshot, (workflow.object_id,)).targets[0].current
        )
        assert workflow_head is not None
        predecessor = project_head.active_entries[0]
        statement = f"{project.canonical_name} still has " + (
            "assigned rollback ownership." if index == 6 else "no assigned rollback owner."
        )
        mutation = make_object_local_state_entry_mutation(
            operation_ordinal=1,
            operation="revise",
            dimension=predecessor.dimension,
            entry_id=predecessor.entry_id,
            entry_version=predecessor.entry_version + 1,
            entry_version_id=f"learning-runtime-later-entry-{index}-v2",
            statement=statement,
            basis_evidence_ids=(evidence.evidence_id,),
            grounded_object_ids=(project.object_id, workflow.object_id),
            predecessor_version_id=predecessor.entry_version_id,
            close_disposition=None,
            close_reason=None,
        )
        project_effect = make_object_local_state_entry_effect(
            effect_ordinal=1,
            object_id=project.object_id,
            expected_object_version=project.object_version,
            expected_state_version=project_head.state_version,
            expected_prior_effect_digest=project_head.effect_digest,
            supporting_evidence_ids=(evidence.evidence_id,),
            grounded_object_ids=(project.object_id, workflow.object_id),
            entry_mutations=(mutation,),
            active_entry_version_ids=(mutation.entry_version_id,),
            access_scope_digest=context.snapshot.access_scope_digest,
            formation_context=ObjectLocalStateFormationContext(
                turn_request_digest=(str(index) * 64)[:64],
                model_evidence_ids=(evidence.evidence_id,),
                trigger_evidence_ids=(evidence.evidence_id,),
                governing_synthesized_entry_version_ids=tuple(
                    sorted(
                        entry.entry_version_id
                        for entry in workflow_head.active_entries
                        if entry.formation_mode == "synthesized"
                    )
                ),
            ),
        )
        store.apply_effects(tenant, run_id, viewer, (project_effect,))
