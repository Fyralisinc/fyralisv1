"""Current, owner-authorized pursuit closure through the canonical Goal journal/store."""

import json
import re
from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Literal, cast

from psycopg import Connection

from fyralis.evidence import Evidence
from fyralis.execution.goal_pursuit import GoalPursuit
from fyralis.foundation import PrincipalContext

if TYPE_CHECKING:
    from fyralis.app.goal_pursuit import GoalPursuitCoordinator

from fyralis.answering import QuestionInputsChanged
from fyralis.answering.goal_gap_store import gap_principal_digest
from fyralis.execution import WorkConflict
from fyralis.foundation import RunId
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    GoalDisposition,
    GoalOperation,
    PostgresGoalStore,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticRunOutcome,
    SemanticRunRequest,
)


class GoalAchievementEvidenceMissing(QuestionInputsChanged):
    """A fresh reassessment must establish the outcome before it can be recorded."""

    error_code = "goal_achievement_evidence_missing"


# Only explicit percentage bounds with a named metric and an unambiguous
# measured field are executable here. Unknown prose is still a semantic claim.
_PERCENT_BOUND = re.compile(
    r"(?:raise|increase|reduce|lower) (?P<metric>[a-z][a-z -]*?)"
    r"(?: from [^\n.]*?)? to (?P<relation>at least|at most) "
    r"(?P<target>[0-9]+(?:\.[0-9]+)?)%\.?\s*",
    re.IGNORECASE,
)
_MEASURED_PERCENT = re.compile(
    r"(?<![\w-])(?P<metric>[a-z][a-z_-]*)\s*=\s*"
    r"(?P<actual>[0-9]+(?:\.[0-9]+)?)%(?![\w])",
    re.IGNORECASE,
)


def _require_no_measured_contradiction(
    desired_state: str, observations: tuple[Evidence, ...]
) -> None:
    bound = _PERCENT_BOUND.fullmatch(desired_state.strip())
    if bound is None:
        return
    metric = bound["metric"].lower().split()[-1]
    target = Decimal(bound["target"])
    for original in observations:
        for value in _MEASURED_PERCENT.finditer(original.candidate.content):
            if value["metric"].lower() != metric:
                continue
            actual = Decimal(value["actual"])
            if actual < target if bound["relation"].lower() == "at least" else actual > target:
                raise GoalAchievementEvidenceMissing(
                    f"The cited {metric} measurement is {actual}%. "
                    f"The Goal requires {bound['relation'].lower()} {target}%. "
                    "Reassess against a current measurement before closure."
                )


def native_goal_evidence_role(
    original: Evidence,
) -> Literal["observation", "authorization", "execution_record"]:
    source = str(original.candidate.source_instance_id)
    if source == "fyralis:native-work-resume-audit:v1":
        return "execution_record"
    if source.startswith(("goal-pursuit-proposals", "fyralis:workflow-proposals:")):
        return "execution_record"
    if source.startswith("fyralis:human-goal-decisions:"):
        return "authorization"
    if source.startswith("goal-work-results:"):
        content = json.loads(original.candidate.content)
        if content.get("kind") == "native_goal_action_approval":
            return "authorization"
        if content.get("record_role") == "native_verification":
            return "observation"
        return "execution_record"
    if source.startswith("fyralis:goal-pursuit-receipts:"):
        content = json.loads(original.candidate.content)
        if content.get("kind") == "native_goal_decision":
            return "authorization"
        if (
            content.get("kind") == "native_child_goal_outcome"
            and (content.get("child_goal") or {}).get("close_reason") == "achieved"
        ):
            return "observation"
        return "execution_record"
    return "observation"


def close_pursuit_goal(
    service: "GoalPursuitCoordinator", p: PrincipalContext, state: GoalPursuit, token: str, key: str
) -> GoalPursuit:
    goal = service.authorize_pursuit(p, state)
    grant = service.runtime.goal_declarations._authorize(p, goal.owner_object_id)
    gap = service.runtime.goal_gaps.get(p, state.goal_id, include_connections=False).current_gap
    if gap.freshness != "current" or gap.assessment_id != state.assessment_id:
        raise QuestionInputsChanged(
            "Achievement assessment changed before canonical Goal closure; reassess"
        )
    if state.assessment_id is None:
        raise WorkConflict("Closure requires an assessment receipt")
    assessment = service.runtime.goal_gaps._store.get_assessment(p, state.assessment_id)
    if assessment is None or assessment.released.answer.goal_gap is None:
        raise WorkConflict("Closure assessment is inaccessible")
    service.runtime.goal_gaps.reauthorize_assessment(p, assessment, current=True)
    verdict = assessment.released.answer.goal_gap.achievement
    if verdict is None or verdict.status != "achieved":
        raise WorkConflict("Canonical closure requires the current achievement assessment")
    details = assessment.released.answer.goal_gap
    conditions = details.conditions
    required = {criterion.key: criterion for criterion in goal.success_criteria}
    keyed = {condition.completion_key: condition for condition in conditions}
    if required and (
        len(conditions) != len(required)
        or keyed.keys() != required.keys()
        or any(keyed[key].completion_statement != item.statement for key, item in required.items())
    ):
        raise GoalAchievementEvidenceMissing(
            "Reassess all declared Goal criteria before recording achievement."
        )
    by_handle = {
        c.handle: c.evidence_id
        for segment in assessment.released.answer.segments
        for c in segment.citations
    }
    basis = tuple(
        dict.fromkeys(
            (
                *(by_handle[h] for h in verdict.basis_evidence),
                *(
                    by_handle[h]
                    for condition in conditions
                    for h in condition.basis_evidence
                    if required
                ),
            )
        )
    )
    originals = service.runtime.evidence.get_many(p.tenant_id, basis, p)
    intent = set((*goal.operation_evidence_ids, *goal.supporting_evidence_ids))

    observations = tuple(
        e
        for e in originals
        if e.evidence_id not in intent and native_goal_evidence_role(e) == "observation"
    )
    if not observations:
        raise GoalAchievementEvidenceMissing(
            "Add an independent result that shows whether the goal was met, then reassess."
        )
    if any(condition.status != "satisfied" for condition in conditions):
        raise GoalAchievementEvidenceMissing(
            "The current assessment lists a Goal condition without verified completion. "
            "Resolve it before recording achievement."
        )
    independently_observed = {item.evidence_id: item for item in observations}
    for criterion in required.values():
        witnesses = tuple(
            item
            for handle in keyed[criterion.key].basis_evidence
            if (item := independently_observed.get(by_handle[handle])) is not None
        )
        if not service.criterion_has_witness(goal, criterion, witnesses):
            raise GoalAchievementEvidenceMissing(
                f"Provide eligible independent evidence for: {criterion.statement}"
            )
    _require_no_measured_contradiction(goal.desired_state, observations)

    def close(
        connection: Connection[Any], current: GoalPursuit
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        from fyralis.app.goal_next_acceptance import lock_input_publishers

        lock_input_publishers(connection, p, assessment.released.receipt.object_ids)
        service.runtime.goal_gaps.reauthorize_assessment(
            p, assessment, current=True, connection=connection
        )
        pinned = connection.execute(
            "SELECT latest_assessment_id,requested_generation=completed_generation "
            "FROM semantic_runs.goal_gap_views WHERE tenant_id=%s AND goal_id=%s "
            "AND principal_digest=%s FOR SHARE",
            (str(p.tenant_id), state.goal_id, gap_principal_digest(p)),
        ).fetchone()
        if pinned != (state.assessment_id, True):
            raise WorkConflict("Goal assessment changed at the closure fence")

        @contextmanager
        def borrowed() -> Iterator[Connection[Any]]:
            yield connection

        run_id = RunId("pursuit-close:" + state.pursuit_id.removeprefix("goal-pursuit:"))
        retrieval = PostgresRetrieval(cast(Any, borrowed), clock=service.host.clock)
        context = retrieval.bootstrap(
            p.tenant_id,
            p,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION, scope_id=run_id, trigger_evidence_id=basis[0]
            ),
            in_write_transaction=True,
        )
        store = PostgresGoalStore(borrowed, clock=service.host.clock)
        frozen = store.load(p.tenant_id, p, context.snapshot, goal_ids=(state.goal_id,))
        if len(frozen.goals) != 1 or frozen.goals[0].version_id != state.goal_version:
            raise WorkConflict("Goal version changed at closure")
        if service.runtime.goal_declarations._authorize(p, goal.owner_object_id) != grant:
            raise PermissionError("Goal owner closure authority changed")
        operation = GoalOperation(
            goal_id=goal.goal_id,
            operation="close",
            ordinal=1,
            expected_version=goal.version,
            owner_object_id=goal.owner_object_id,
            desired_state=goal.desired_state,
            standing=goal.standing,
            status="closed",
            close_reason="achieved",
            grounded_object_ids=goal.grounded_object_ids,
            contextual_object_ids=goal.contextual_object_ids,
            operation_evidence_ids=basis,
            supporting_evidence_ids=tuple(sorted(set(goal.supporting_evidence_ids) | set(basis))),
            inherit_prior_support=True,
            reason="Authorized pursuit completed against current original business evidence.",
            access_scope_digest=frozen.access_scope_digest,
        )
        request = SemanticRunRequest(
            tenant_id=p.tenant_id,
            semantic_run_id=run_id,
            principal=p,
            mode=RunMode.ASSIMILATE,
            capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
            context=context,
            config=SemanticExecutionConfig(
                provider_id="goal-pursuit-closure", model_version="native-v1"
            ),
        )
        journal = PostgresRunJournal(cast(Any, borrowed), clock=service.host.clock)
        journal.begin_or_load(request)
        with journal.claim(request) as lease:
            journal.record_goal_context(request, lease, frozen)
            journal.record_goal_disposition(
                request,
                lease,
                GoalDisposition(
                    operations=(operation,),
                    scope_object_ids=goal.grounded_object_ids,
                    visibility_evidence_ids=operation.supporting_evidence_ids,
                ),
            )
            receipt = store.apply(
                p.tenant_id,
                run_id,
                p,
                (operation,),
                expected_publication_sequence=frozen.publication_sequence,
                verified_criteria=bool(required),
            )
            journal.mark_terminal(
                request,
                lease,
                SemanticRunOutcome(
                    tenant_id=p.tenant_id,
                    semantic_run_id=run_id,
                    mode=RunMode.ASSIMILATE,
                    disposition=SemanticDisposition.COMPLETED_WITH_WRITES,
                    semantic_calls=0,
                    searches=0,
                    repairs=0,
                    goal_receipt=receipt,
                ),
            )
        return {"status": "achieved", "closure_version": receipt.versions[0].version_id}, {
            "assessment_id": state.assessment_id,
            "receipt": receipt.model_dump(mode="json"),
        }

    return service.pursuits.transition(p, state.pursuit_id, token, key, "achieved", close)
