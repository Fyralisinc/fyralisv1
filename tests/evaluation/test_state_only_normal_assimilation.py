from collections.abc import Callable
from datetime import datetime, timedelta

import pytest
from psycopg import Connection

from fyralis.app.companyyear import ProviderFreeCorpusModel
from fyralis.evidence import (
    Evidence,
    EvidenceCandidate,
    EvidenceKind,
    EvidenceLedger,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import (
    AccessLabel,
    FrozenClock,
    HandleKind,
    PrincipalContext,
    RunHandle,
    RunId,
    SourceInstanceId,
    TenantId,
)
from fyralis.objects import ObjectKind, ObjectRegistry
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    STATE_ONLY_PROMPT_VERSION,
    STATE_ONLY_PROTOCOL_VERSION,
    NoChangeCall,
    ObjectLocalStateCloseDisposition,
    ObjectLocalStateRevisionSupportMode,
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticLoop,
    SemanticModelPreflightError,
    SemanticRunRequest,
    SemanticToolName,
    SemanticTurnRequest,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryClosure,
    StateEntryKeep,
    StateEntryRevision,
    TrustedAdmission,
    UpdateObjectStateCall,
)
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object


def _with_complete_state_reviews(
    deliberate: Callable[[object, SemanticTurnRequest], SemanticTurnResponse],
) -> Callable[[object, SemanticTurnRequest], SemanticTurnResponse]:
    def wrapped(model: object, request: SemanticTurnRequest) -> SemanticTurnResponse:
        response = deliberate(model, request)
        required = set(request.required_state_review_entry_handles)
        if not required:
            return response
        calls = tuple(
            call for call in response.calls if isinstance(call, UpdateObjectStateCall)
        )
        by_object = {call.object: call for call in calls}
        for state in request.object_local_states:
            missing = {entry.entry for entry in state.entries if entry.entry in required}
            if not missing:
                continue
            call = by_object.get(state.object_handle)
            handled = set()
            if call is not None:
                handled = {
                    *(item.entry for item in call.keep),
                    *(item.entry for item in call.revise),
                    *(item.entry for item in call.close),
                    *(item.entry for item in call.support),
                }
            reviews = tuple(
                StateEntryKeep(
                    entry=entry,
                    reason="The fixture Evidence does not change this exact current answer.",
                )
                for entry in missing
                if entry not in handled
            )
            if not reviews:
                continue
            by_object[state.object_handle] = (
                UpdateObjectStateCall(object=state.object_handle, keep=reviews)
                if call is None
                else call.model_copy(update={"keep": (*call.keep, *reviews)})
            )
        return SemanticTurnResponse(calls=tuple(by_object.values()))

    return wrapped


class _StateOnlyModel:
    def __init__(self) -> None:
        self.requests: list[SemanticTurnRequest] = []

    @_with_complete_state_reviews
    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.requests.append(request)
        assert request.capabilities == frozenset({RunCapability.OBJECT_STATE})
        assert request.context.propositions == ()
        assert request.mutable_proposition_handles == ()
        assert request.corroboration_proposition_handles == ()
        assert request.activated_investigations == ()
        assert set(request.allowed_tools) <= {
            SemanticToolName.UPDATE_OBJECT_STATE,
            SemanticToolName.NO_CHANGE,
            SemanticToolName.ABSTAIN,
        }
        assert "PROPOSITIONS" not in request.instructions
        assert "Do not infer recurring patterns" in request.instructions

        evidence = {
            item.handle: item
            for item in request.context.visible_evidence
            if item.handle in request.model_evidence_handles
        }
        trigger_text = "\n".join(
            evidence[handle].content for handle in request.context.trigger.evidence_handles
        )
        objects = {item.canonical_name: item.handle for item in request.context.resolved_objects}

        if "Project D9BE44 is in review" in trigger_text:
            return SemanticTurnResponse(
                calls=(
                    UpdateObjectStateCall(
                        object=objects["Project D9BE44"],
                        add=(
                            StateEntryAdd(
                                dimension="execution status",
                                statement="Project D9BE44 is currently in review.",
                                basis_evidence_handles=request.context.trigger.evidence_handles,
                            ),
                        ),
                    ),
                )
            )
        if "late-arriving older record" in trigger_text or "repeats that" in trigger_text:
            return SemanticTurnResponse(
                calls=(NoChangeCall(reason="Older Evidence does not replace current State."),)
            )
        if "stale replica" in trigger_text or "event timestamp is ambiguous" in trigger_text:
            return SemanticTurnResponse(
                calls=(NoChangeCall(reason="Weak Evidence does not establish current State."),)
            )
        if "corrects its current status to blocked" in trigger_text:
            project_state = next(
                item
                for item in request.object_local_states
                if item.object_handle == objects["Project D9BE44"]
            )
            review = next(item for item in project_state.entries if "in review" in item.statement)
            return SemanticTurnResponse(
                calls=(
                    UpdateObjectStateCall(
                        object=objects["Project D9BE44"],
                        revise=(
                            StateEntryRevision(
                                entry=review.entry,
                                support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                                statement="Project D9BE44 is currently blocked.",
                                basis_evidence_handles=request.context.trigger.evidence_handles,
                            ),
                        ),
                    ),
                )
            )
        if "CP-9 requires Aster" in trigger_text:
            return SemanticTurnResponse(
                calls=(
                    UpdateObjectStateCall(
                        object=objects["CP-9 Requirement"],
                        add=(
                            StateEntryAdd(
                                dimension="recovery certification dependency",
                                statement=(
                                    "CP-9 Requirement currently requires Aster recovery "
                                    "certification before EMEA expansion."
                                ),
                                basis_evidence_handles=request.context.trigger.evidence_handles,
                            ),
                        ),
                    ),
                )
            )
        if "Sales attributes Q2 churn" in trigger_text:
            return SemanticTurnResponse(
                calls=(
                    UpdateObjectStateCall(
                        object=objects["Project D9BE44"],
                        add=(
                            StateEntryAdd(
                                dimension="Q2 churn cause",
                                statement=(
                                    "Sales and Support currently disagree whether Project D9BE44 "
                                    "Q2 churn is driven by pricing or onboarding failures."
                                ),
                                basis_evidence_handles=request.context.trigger.evidence_handles,
                            ),
                        ),
                    ),
                )
            )
        if "is no longer blocked" in trigger_text:
            project_state = next(
                item
                for item in request.object_local_states
                if item.object_handle == objects["Project D9BE44"]
            )
            review = next(item for item in project_state.entries if "blocked" in item.statement)
            return SemanticTurnResponse(
                calls=(
                    UpdateObjectStateCall(
                        object=objects["Project D9BE44"],
                        close=(
                            StateEntryClosure(
                                entry=review.entry,
                                disposition=ObjectLocalStateCloseDisposition.RESOLVED,
                                reason="Project D9BE44 review is complete and no longer current.",
                                basis_evidence_handles=request.context.trigger.evidence_handles,
                            ),
                        ),
                    ),
                )
            )
        if "remains unchanged" in trigger_text:
            return SemanticTurnResponse(
                calls=(NoChangeCall(reason="The observation changes no active Object State."),)
            )
        raise AssertionError(f"unexpected State-only fixture: {trigger_text}")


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


def _source_only_evidence(
    ledger: EvidenceLedger,
    tenant: TenantId,
) -> Evidence:
    source_id = SourceInstanceId("ledger-state-only-proof")
    ledger.register_source(
        SourceDescriptor(
            source_instance_id=source_id,
            tenant_id=tenant,
            descriptor_version=1,
            source_type="Ledger export",
            semantic_role="Finance observation source",
            authority_notes=(
                "Ledger forecast, commitment, invoice, and cash are distinct accounting states."
            ),
            freshness_notes="Frozen provider-free proof source.",
            revision_capability=RevisionCapability.IMMUTABLE_EVENT,
        )
    )
    return ledger.append(
        EvidenceCandidate(
            tenant_id=tenant,
            source_instance_id=source_id,
            source_item_key="unchanged-project",
            revision_key="r1",
            kind=EvidenceKind.EVENT,
            content="Project D9BE44 remains unchanged.",
            source_locator="synthetic://ledger-state-only-proof/unchanged-project",
            access=AccessLabel(tenant_id=tenant),
        ),
        "state-only-source-evidence",
    ).evidence


def test_state_only_normal_assimilation_uses_no_proposition_path(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    evidence_ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    object_registry = ObjectRegistry(
        connection_factory,
        evidence_ledger,
        clock=FrozenClock(instant),
    )
    viewer = principal(tenant)
    project = register_object(object_registry, tenant, "Project D9BE44", "state-only-project")
    requirement = register_object(
        object_registry,
        tenant,
        "CP-9 Requirement",
        "state-only-requirement",
        kind=ObjectKind.OTHER,
    )
    orion = register_object(object_registry, tenant, "Orion", "state-only-orion")
    aster = register_object(
        object_registry,
        tenant,
        "Aster",
        "state-only-aster",
        kind=ObjectKind.SYSTEM,
    )
    sales = register_object(
        object_registry,
        tenant,
        "Sales",
        "state-only-sales",
        kind=ObjectKind.ORGANIZATION,
    )
    support = register_object(
        object_registry,
        tenant,
        "Support",
        "state-only-support",
        kind=ObjectKind.ORGANIZATION,
    )
    retrieval = PostgresRetrieval(connection_factory)
    model = _StateOnlyModel()
    state_store = PostgresObjectLocalStateStore(
        connection_factory,
        clock=FrozenClock(instant),
    )
    loop = SemanticLoop(
        model,
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        None,
        PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
        object_state_store=state_store,
    )

    review_time = instant - timedelta(days=3)
    review = commit_evidence(
        evidence_ledger,
        tenant,
        source="state-only-project-status",
        item="status",
        content="Project D9BE44 is in review.",
        order=1,
        capability=RevisionCapability.PATCH_PREDECESSOR_CHAIN,
        source_created_at=review_time,
        source_updated_at=review_time,
    )
    bind_objects(object_registry, review, (project,), viewer)
    late_older = commit_evidence(
        evidence_ledger,
        tenant,
        source="state-only-late-archive",
        item="old-status",
        content="A late-arriving older record says Project D9BE44 is queued.",
        source_created_at=review_time - timedelta(days=10),
        source_updated_at=review_time - timedelta(days=10),
    )
    stale = commit_evidence(
        evidence_ledger,
        tenant,
        source="state-only-stale-replica",
        item="status",
        content="A stale replica says Project D9BE44 is watching.",
        source_created_at=review_time + timedelta(days=1),
        source_updated_at=review_time + timedelta(days=1),
        attributes=(("quality.stale_replica", "true"),),
    )
    ambiguous = commit_evidence(
        evidence_ledger,
        tenant,
        source="state-only-ambiguous-export",
        item="status",
        content="Project D9BE44 may be complete, but its event timestamp is ambiguous.",
        source_created_at=review_time + timedelta(days=1),
        source_updated_at=review_time + timedelta(days=1),
        attributes=(("quality.ambiguous_event_time", "true"),),
    )
    for item in (late_older, stale, ambiguous):
        bind_objects(object_registry, item, (project,), viewer)
    correction = commit_evidence(
        evidence_ledger,
        tenant,
        source="state-only-project-status",
        item="status",
        revision="r2",
        order=2,
        predecessor="r1",
        capability=RevisionCapability.PATCH_PREDECESSOR_CHAIN,
        content="Project D9BE44 corrects its current status to blocked.",
        source_created_at=review_time + timedelta(days=2),
        source_updated_at=review_time + timedelta(days=2),
    )
    bind_objects(object_registry, correction, (project,), viewer)
    repeated = commit_evidence(
        evidence_ledger,
        tenant,
        source="state-only-project-repeat",
        item="status",
        content="A second current source repeats that Project D9BE44 is blocked.",
        source_created_at=review_time + timedelta(days=3),
        source_updated_at=review_time + timedelta(days=3),
    )
    bind_objects(object_registry, repeated, (project,), viewer)

    rule = commit_evidence(
        evidence_ledger,
        tenant,
        source="state-only-requirement-source",
        item="cp-9",
        content=(
            "CP-9 Requirement states CP-9 requires Aster recovery certification before EMEA "
            "expansion; Orion has not begun EMEA expansion."
        ),
    )
    bind_objects(object_registry, rule, (requirement, aster, orion), viewer)

    sales_view = commit_evidence(
        evidence_ledger,
        tenant,
        source="state-only-sales-view",
        item="churn",
        content="Sales attributes Q2 churn for Project D9BE44 to pricing.",
    )
    support_view = commit_evidence(
        evidence_ledger,
        tenant,
        source="state-only-support-view",
        item="churn",
        content="Support attributes Q2 churn for Project D9BE44 to onboarding failures.",
    )
    bind_objects(object_registry, sales_view, (sales, project), viewer)
    bind_objects(object_registry, support_view, (support, project), viewer)

    closure = commit_evidence(
        evidence_ledger,
        tenant,
        source="state-only-project-status",
        item="review-closed",
        content=(
            "Project D9BE44 is no longer blocked; its review is complete and the blocked review "
            "status is no longer current."
        ),
        order=1,
        capability=RevisionCapability.PATCH_PREDECESSOR_CHAIN,
        source_created_at=instant,
        source_updated_at=instant,
    )
    bind_objects(object_registry, closure, (project,), viewer)

    unchanged = _source_only_evidence(evidence_ledger, tenant)
    bind_objects(object_registry, unchanged, (project,), viewer)

    cases: tuple[tuple[str, tuple[Evidence, ...], SemanticDisposition], ...] = (
        ("state-only-review", (review,), SemanticDisposition.COMPLETED_WITH_WRITES),
        ("state-only-late", (late_older,), SemanticDisposition.COMPLETED_NO_CHANGE),
        (
            "state-only-weak-source",
            (stale, ambiguous),
            SemanticDisposition.COMPLETED_NO_CHANGE,
        ),
        (
            "state-only-correction",
            (correction,),
            SemanticDisposition.COMPLETED_WITH_WRITES,
        ),
        ("state-only-repeated-agreement", (repeated,), SemanticDisposition.COMPLETED_NO_CHANGE),
        ("state-only-rule", (rule,), SemanticDisposition.COMPLETED_WITH_WRITES),
        (
            "state-only-perspectives",
            (sales_view, support_view),
            SemanticDisposition.COMPLETED_WITH_WRITES,
        ),
        ("state-only-closure", (closure,), SemanticDisposition.COMPLETED_WITH_WRITES),
        ("state-only-source-description", (unchanged,), SemanticDisposition.COMPLETED_NO_CHANGE),
    )
    outcomes = [
        loop.run(_state_only_request(retrieval, viewer, run_id, evidence)).disposition
        for run_id, evidence, _ in cases
    ]
    assert outcomes == [expected for _, _, expected in cases]

    mismatched = _state_only_request(
        retrieval,
        viewer,
        "state-only-version-mismatch",
        (unchanged,),
    )
    with pytest.raises(
        SemanticModelPreflightError,
        match="state_only_contract_version_mismatch",
    ):
        loop.run(
            mismatched.model_copy(
                update={
                    "config": mismatched.config.model_copy(
                        update={"prompt_version": "semantic-scarce-object-state-v26"}
                    )
                }
            )
        )

    assert len(model.requests) == 9
    ambiguous_request = next(
        request
        for request in model.requests
        if any(
            "event timestamp is ambiguous" in evidence.content
            for evidence in request.context.visible_evidence
        )
    )
    ambiguous_evidence = next(
        evidence
        for evidence in ambiguous_request.context.visible_evidence
        if "event timestamp is ambiguous" in evidence.content
    )
    ambiguous_revision = ambiguous_evidence.model_copy(
        update={
            "content": "Project D9BE44 is queued.",
            "predecessor_revision_key": "r1",
        }
    )
    add_attempt = ambiguous_request.model_copy(
        update={
            "context": ambiguous_request.context.model_copy(
                update={
                    "trigger": ambiguous_request.context.trigger.model_copy(
                        update={"evidence_handles": (ambiguous_evidence.handle,)}
                    ),
                    "visible_evidence": (ambiguous_revision,),
                }
            ),
            "object_local_states": (),
        }
    )
    provider_free_response = ProviderFreeCorpusModel().deliberate(add_attempt)
    assert len(provider_free_response.calls) == 1
    assert isinstance(provider_free_response.calls[0], NoChangeCall)
    assert all(request.remaining_search_rounds == 0 for request in model.requests)
    assert all(
        not {
            SemanticToolName.REMEMBER,
            SemanticToolName.REPLACE,
            SemanticToolName.SAME_AS,
            SemanticToolName.RETIRE,
            SemanticToolName.OPEN_INVESTIGATION,
        }
        & set(request.allowed_tools)
        for request in model.requests
    )
    state_only_turn = model.requests[-1].model_dump(mode="python")
    with pytest.raises(ValueError, match="Proposition tools require memory_edit capability"):
        SemanticTurnRequest.model_validate(
            {**state_only_turn, "allowed_tools": (SemanticToolName.REMEMBER,)}
        )
    investigation_turn = SemanticTurnRequest.model_validate(
        {**state_only_turn, "allowed_tools": (SemanticToolName.OPEN_INVESTIGATION,)}
    )
    assert investigation_turn.allowed_tools == (SemanticToolName.OPEN_INVESTIGATION,)

    provider = CodexCliProvider(CodexCliConfig())
    payload = provider.render_payload(model.requests[-1])
    rendered_prompt = provider.render_prompt(model.requests[-1])
    assert payload["record_catalog"]["propositions"] == []
    assert len(payload["record_catalog"]["sources"]) == 1
    assert (
        "distinct accounting states" in payload["record_catalog"]["sources"][0]["authority_notes"]
    )
    assert "distinct accounting states" not in payload["record_catalog"]["evidence"][0]["content"]
    assert "Use only `mutable_proposition_handles`" not in rendered_prompt
    assert "Source descriptors are interpretation context, never operation basis" in rendered_prompt

    with connection_factory() as connection:
        assert connection.execute("SELECT count(*) FROM memory.propositions").fetchone() == (0,)
        assert connection.execute("SELECT count(*) FROM memory.memory_commits").fetchone() == (0,)
        operations = connection.execute(
            """
            SELECT operation, count(*)
            FROM semantic_runs.object_local_state_entry_versions
            GROUP BY operation
            ORDER BY operation
            """
        ).fetchall()
        assert operations == [("add", 3), ("close", 1), ("revise", 1)]
        object_effects = dict(
            connection.execute(
                """
                SELECT object_id, count(*)
                FROM semantic_runs.object_local_state_effects
                GROUP BY object_id
                """
            ).fetchall()
        )
        assert object_effects == {project.object_id: 4, requirement.object_id: 1}
        project_active = connection.execute(
            """
            SELECT active_entry_version_ids
            FROM semantic_runs.object_local_state_effects
            WHERE object_id = %s
            ORDER BY state_version DESC
            LIMIT 1
            """,
            (str(project.object_id),),
        ).fetchone()
        assert project_active is not None and len(project_active[0]) == 1
        active_dimensions = connection.execute(
            """
            WITH latest AS (
                SELECT active_entry_version_ids
                FROM semantic_runs.object_local_state_effects
                WHERE object_id = %s
                ORDER BY state_version DESC
                LIMIT 1
            )
            SELECT entry.dimension
            FROM latest
            CROSS JOIN LATERAL unnest(latest.active_entry_version_ids) AS active(entry_version_id)
            JOIN semantic_runs.object_local_state_entry_versions AS entry
              ON entry.entry_version_id = active.entry_version_id
            ORDER BY entry.dimension
            """,
            (str(project.object_id),),
        ).fetchall()
        assert active_dimensions == [("Q2 churn cause",)]
        assert connection.execute(
            """
            SELECT count(*)
            FROM semantic_runs.object_local_state_effects
            WHERE object_id = %s
            """,
            (str(orion.object_id),),
        ).fetchone() == (0,)

    source_handle = model.requests[-1].context.source_context[0].handle
    assert source_handle.kind == HandleKind.SOURCE_INSTANCE
    try:
        StateEntryAdd(
            dimension="source-derived state",
            statement="Project D9BE44 has a source-derived state.",
            basis_evidence_handles=(RunHandle(kind=HandleKind.SOURCE_INSTANCE, token="source"),),
        )
    except ValueError as error:
        assert "Evidence" in str(error)
    else:
        raise AssertionError("Source Descriptor handle was accepted as State basis")
