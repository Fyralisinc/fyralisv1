"""Bind only issued Goal proposals; reject the whole Goal group independently of State."""

from __future__ import annotations

from typing import TYPE_CHECKING

from fyralis.foundation import HandleKind, RunHandle

if TYPE_CHECKING:
    from fyralis.semantic_loop.types import SemanticRunRequest
from fyralis.retrieval import make_run_handle
from fyralis.semantic_loop.admission import AdmissionContext
from fyralis.semantic_loop.goals import (
    GoalContext,
    GoalDisposition,
    GoalHandle,
    GoalOperation,
    GoalRejection,
    GoalSnapshot,
    GoalUpdateCall,
    GoalVersion,
    goal_digest,
)
from fyralis.semantic_loop.object_states import _access_scope_digest


def goal_handle(version: GoalVersion) -> GoalHandle:
    return GoalHandle(token="goal:" + goal_digest([version.goal_id, version.version])[:24])


def goal_contexts(
    snapshot: GoalSnapshot | None,
    request: SemanticRunRequest,
    exposed_object_handles: set[RunHandle],
) -> tuple[GoalContext, ...]:
    if snapshot is None:
        return ()

    def handle(kind: HandleKind, identifier: str) -> RunHandle:
        return make_run_handle(request.tenant_id, request.context.snapshot, kind, str(identifier))

    result = []
    for version in snapshot.goals:
        owner = handle(HandleKind.OBJECT, version.owner_object_id)
        grounded = tuple(handle(HandleKind.OBJECT, oid) for oid in version.grounded_object_ids)
        if owner not in exposed_object_handles or not set(grounded) <= exposed_object_handles:
            continue
        result.append(
            GoalContext(
                handle=goal_handle(version),
                owner=owner,
                desired_state=version.desired_state,
                standing=version.standing,
                status=version.status,
                close_reason=version.close_reason,
                grounded_objects=grounded,
                basis_evidence=tuple(
                    handle(HandleKind.EVIDENCE, eid) for eid in version.supporting_evidence_ids
                ),
                version=version.version,
            )
        )
    return tuple(result)


def admit_goal_group(
    calls: tuple[GoalUpdateCall, ...],
    context: AdmissionContext,
    snapshot: GoalSnapshot,
    visible_goals: tuple[GoalContext, ...],
    catalog_complete: bool,
    *,
    max_actions: int = 16,
    max_evidence_references: int = 64,
    max_basis_per_action: int = 8,
) -> GoalDisposition:
    proposal_digest = goal_digest([call.model_dump(mode="json") for call in calls])
    try:
        if snapshot.access_scope_digest != _access_scope_digest(context.principal):
            raise ValueError("goal_access_scope_changed")
        if len(calls) > max_actions:
            raise ValueError("goal_action_budget_exceeded")
        if any(len(call.basis_evidence) > max_basis_per_action for call in calls):
            raise ValueError("goal_basis_budget_exceeded")
        if len({h for call in calls for h in call.basis_evidence}) > max_evidence_references:
            raise ValueError("goal_evidence_budget_exceeded")
        return GoalDisposition(
            operations=_bind(calls, context, snapshot, visible_goals, catalog_complete)
        )
    except (KeyError, ValueError) as error:
        code = str(error) if isinstance(error, ValueError) else "goal_handle_not_issued"
        return GoalDisposition(
            rejection=GoalRejection(error_code=code, proposal_digest=proposal_digest)
        )


def _bind(
    calls: tuple[GoalUpdateCall, ...],
    context: AdmissionContext,
    snapshot: GoalSnapshot,
    visible_goals: tuple[GoalContext, ...],
    catalog_complete: bool,
    *,
    explicit_creation: bool = False,
) -> tuple[GoalOperation, ...]:
    evidence = {item.handle: item for item in context.evidence}
    objects = {item.handle: item for item in context.objects}
    visible = {item.handle for item in visible_goals}
    versions = {goal_handle(item): item for item in snapshot.goals if goal_handle(item) in visible}
    operations = []
    changed = set()
    for ordinal, call in enumerate(calls, start=1):
        if call.standing != "declared":
            raise ValueError("inferred_goal_not_qualified")
        if context.trigger_evidence_handles and not set(call.basis_evidence) & set(
            context.trigger_evidence_handles
        ):
            raise ValueError("goal_trigger_evidence_missing")
        basis = tuple(evidence[item] for item in call.basis_evidence)
        source_ids = tuple(sorted((item.evidence_id for item in basis), key=str))
        if call.operation != "add" and call.goal is None:
            raise ValueError("goal_handle_missing")
        predecessor = None if call.goal is None else versions[call.goal]
        if predecessor is None:
            assert call.owner is not None
            owner = objects[call.owner].object_id
            if not explicit_creation and (
                not catalog_complete
                or owner
                not in {
                    *snapshot.object_ids,
                    *snapshot.owner_object_ids,
                }
            ):
                raise ValueError("goal_catalog_incomplete")
            goal_id = (
                "goal:"
                + goal_digest([str(context.tenant_id), str(context.semantic_run_id), ordinal])[:32]
            )
        else:
            owner = predecessor.owner_object_id
            goal_id = predecessor.goal_id
            if call.operation in {"revise", "close"} and predecessor.status != "active":
                raise ValueError("goal_not_active")
            if call.operation == "reopen" and predecessor.status != "closed":
                raise ValueError("goal_not_closed")
        if goal_id in changed:
            raise ValueError("goal_updated_twice")
        changed.add(goal_id)
        inherit = call.inherit_prior_support or call.operation in {"close", "reopen"}
        support = tuple(
            sorted(
                set(source_ids)
                | (set(predecessor.supporting_evidence_ids) if inherit and predecessor else set()),
                key=str,
            )
        )
        grounded = {owner, *(objects[item].object_id for item in call.grounded_objects)}
        if inherit and predecessor:
            grounded.update(predecessor.grounded_object_ids)
        bound = {oid for item in basis for oid in item.bound_object_ids}
        # Exact native personal authorship is grounding only, never authority over a company.
        bound.update(item.author_object_id for item in basis if item.author_object_id is not None)
        prior_grounded = (
            {predecessor.owner_object_id, *predecessor.grounded_object_ids}
            if inherit and predecessor
            else set()
        )
        if not {owner, *grounded} <= bound | prior_grounded:
            raise ValueError("goal_object_not_grounded")
        desired_state = call.desired_state or (predecessor.desired_state if predecessor else "")
        operations.append(
            GoalOperation(
                goal_id=goal_id,
                operation=call.operation,
                ordinal=ordinal,
                expected_version=0 if predecessor is None else predecessor.version,
                owner_object_id=owner,
                desired_state=desired_state,
                standing=call.standing,
                status="closed" if call.operation == "close" else "active",
                close_reason=call.close_reason,
                grounded_object_ids=tuple(sorted(grounded, key=str)),
                operation_evidence_ids=source_ids,
                supporting_evidence_ids=support,
                inherit_prior_support=inherit,
                reason=call.reason,
                access_scope_digest=_access_scope_digest(context.principal),
            )
        )
    return tuple(operations)


def admit_goal_declaration(call: GoalUpdateCall, context: AdmissionContext) -> GoalOperation:
    """Bind an explicitly authorized new pursuit, without claiming catalog absence.

    The application caller authenticates and authorizes the declarer, creates original
    declaration Evidence, and issues only its exact bound Objects and Evidence here.
    """
    if call.operation != "add" or len(call.basis_evidence) != 1:
        raise ValueError("external_goal_declaration_requires_one_original_source")
    snapshot = GoalSnapshot(
        publication_sequence=0,
        access_scope_digest=_access_scope_digest(context.principal),
        complete=False,
    )
    return _bind((call,), context, snapshot, (), False, explicit_creation=True)[0]
