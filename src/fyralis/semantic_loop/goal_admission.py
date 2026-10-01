"""Bind only issued Goal proposals; reject the whole Goal group independently of State."""

from __future__ import annotations

from typing import TYPE_CHECKING, NoReturn

from fyralis.foundation import HandleKind, RunHandle

if TYPE_CHECKING:
    from fyralis.semantic_loop.types import SemanticRunRequest
from fyralis.retrieval import make_run_handle
from fyralis.semantic_loop.admission import AdmissionContext
from fyralis.semantic_loop.errors import SemanticHostDefect
from fyralis.semantic_loop.goals import (
    GoalContext,
    GoalDisposition,
    GoalHandle,
    GoalOperation,
    GoalRejection,
    GoalRejectionIssue,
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
        contextual = tuple(handle(HandleKind.OBJECT, oid) for oid in version.contextual_object_ids)
        if owner not in exposed_object_handles:
            continue
        result.append(
            GoalContext(
                handle=goal_handle(version),
                owner=owner,
                desired_state=version.desired_state,
                standing=version.standing,
                status=version.status,
                close_reason=version.close_reason,
                # Orientation exposes usable handles, not a replacement for the
                # canonical Goal's complete grounding retained by admission/store.
                grounded_objects=tuple(h for h in grounded if h in exposed_object_handles),
                contextual_objects=tuple(h for h in contextual if h in exposed_object_handles),
                basis_evidence=tuple(
                    handle(HandleKind.EVIDENCE, eid) for eid in version.supporting_evidence_ids
                ),
                version=version.version,
            )
        )
    return tuple(result)


class _GoalBindingRejected(ValueError):
    def __init__(self, code: str, issue: GoalRejectionIssue) -> None:
        super().__init__(code)
        self.issue = issue


def admit_goal_group(
    calls: tuple[GoalUpdateCall, ...],
    context: AdmissionContext,
    snapshot: GoalSnapshot,
    visible_goals: tuple[GoalContext, ...],
    *,
    max_actions: int = 16,
    max_evidence_references: int = 64,
    max_basis_per_action: int = 8,
) -> GoalDisposition:
    proposal_digest = goal_digest([call.model_dump(mode="json") for call in calls])

    def reject(code: str, path: str, message: str, action: str) -> GoalDisposition:
        return GoalDisposition(
            rejection=GoalRejection(
                error_code=code,
                proposal_digest=proposal_digest,
                issues=(GoalRejectionIssue(path=path, message=message, next_action=action),),
            )
        )

    group = "/response/goal_updates"
    if snapshot.access_scope_digest != _access_scope_digest(context.principal):
        return reject(
            "goal_access_scope_changed",
            group,
            "The authorized Goal scope changed.",
            "Refresh authorized context before retrying this proposal.",
        )
    if len(calls) > max_actions:
        return reject(
            "goal_action_budget_exceeded",
            group,
            f"This turn permits at most {max_actions} Goal updates.",
            "Combine duplicate updates and keep the proposal within the stated limit.",
        )
    for index, call in enumerate(calls):
        if len(call.basis_evidence) > max_basis_per_action:
            return reject(
                "goal_basis_budget_exceeded",
                f"{group}/{index}/basis_evidence",
                f"A Goal update permits at most {max_basis_per_action} Evidence references.",
                "Retain the necessary supporting Evidence within this row's limit.",
            )
    if len({h for call in calls for h in call.basis_evidence}) > max_evidence_references:
        return reject(
            "goal_evidence_budget_exceeded",
            group,
            f"This turn permits at most {max_evidence_references} distinct "
            "Goal Evidence references.",
            "Use only the necessary issued Evidence within the stated turn limit.",
        )
    try:
        return GoalDisposition(operations=_bind(calls, context, snapshot, visible_goals))
    except _GoalBindingRejected as error:
        return GoalDisposition(
            rejection=GoalRejection(
                error_code=str(error),
                proposal_digest=proposal_digest,
                issues=(error.issue,),
            )
        )
    except (KeyError, ValueError) as error:
        # Expected reference failures are checked below. An unexpected lookup or
        # invariant failure is a host defect, not an instruction to invent a Goal.
        raise SemanticHostDefect("goal_binding_host_failure") from error


def _bind(
    calls: tuple[GoalUpdateCall, ...],
    context: AdmissionContext,
    snapshot: GoalSnapshot,
    visible_goals: tuple[GoalContext, ...],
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

        def reject(
            code: str, field: str, message: str, action: str, row_index: int = ordinal - 1
        ) -> NoReturn:
            raise _GoalBindingRejected(
                code,
                GoalRejectionIssue(
                    path=f"/response/goal_updates/{row_index}/{field}",
                    message=message,
                    next_action=action,
                ),
            )

        for field, values, issued in (
            ("basis_evidence", call.basis_evidence, evidence),
            ("owner", (call.owner,) if call.owner is not None else (), objects),
            ("goal", (call.goal,) if call.goal is not None else (), versions),
            ("grounded_objects", call.grounded_objects, objects),
            ("contextual_objects", call.contextual_objects, objects),
        ):
            for index, handle in enumerate(values):
                if handle not in issued:
                    location = field if field in {"owner", "goal"} else f"{field}/{index}"
                    reject(
                        "goal_handle_not_issued",
                        location,
                        "This reference is not in the currently authorized issued catalog.",
                        "Use a currently issued handle of the required kind; retrieve missing "
                        "Goal context or Evidence before retrying this row.",
                    )
        basis = tuple(evidence[item] for item in call.basis_evidence)
        source_ids = tuple(sorted((item.evidence_id for item in basis), key=str))
        if call.operation != "add" and call.goal is None:
            reject(
                "goal_handle_missing",
                "goal",
                "This operation requires an existing Goal.",
                "Supply the issued Goal handle for this supported pursuit.",
            )
        predecessor = None if call.goal is None else versions[call.goal]
        if predecessor is None:
            assert call.owner is not None
            owner = objects[call.owner].object_id
            # Completeness is orientation for the model, not evidence that an ADD
            # is semantically novel. Keep the issued, frozen owner scope and let
            # source-grounded model judgment distinguish a new pursuit from a
            # revision of an earlier one.
            if not explicit_creation and owner not in {
                *snapshot.object_ids,
                *snapshot.owner_object_ids,
            }:
                reject(
                    "goal_owner_outside_snapshot",
                    "owner",
                    "The Goal owner's catalog scope has not been loaded.",
                    "Use lookup_goals with this issued owner, compare its pursuits, then retry.",
                )
            goal_id = (
                "goal:"
                + goal_digest([str(context.tenant_id), str(context.semantic_run_id), ordinal])[:32]
            )
        else:
            owner = predecessor.owner_object_id
            goal_id = predecessor.goal_id
            if call.operation in {"revise", "close"} and predecessor.status != "active":
                reject(
                    "goal_not_active",
                    "operation",
                    "This Goal is already closed.",
                    "Preserve the closed Goal, or use reopen for a supported resumed pursuit.",
                )
            if call.operation == "reopen" and predecessor.status != "closed":
                reject(
                    "goal_not_closed",
                    "operation",
                    "This Goal is already active.",
                    "Preserve the active Goal; revise only if supported intent changed.",
                )
        if predecessor is not None and call.standing != predecessor.standing:
            reject(
                "goal_standing_requires_explicit_adoption",
                "standing",
                "This operation cannot change the issued Goal's standing.",
                "Copy the standing from the issued Goal; do not promote inferred intent.",
            )
        if goal_id in changed:
            reject(
                "goal_updated_twice",
                "goal",
                "This Goal already has an update in this proposal.",
                "Keep one supported update for this Goal and preserve other rows.",
            )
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
        contextual = {objects[item].object_id for item in call.contextual_objects}
        if inherit and predecessor:
            grounded.update(predecessor.grounded_object_ids)
        # The issued owner identifies the pursuit. Cited Evidence supports the
        # desired outcome without an occurrence binding on that particular item.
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
                contextual_object_ids=tuple(sorted(contextual, key=str)),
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
    return _bind((call,), context, snapshot, (), explicit_creation=True)[0]
