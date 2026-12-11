"""Current, owner-authorized pursuit closure through the canonical Goal journal/store."""

import json
import re
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Literal, cast

from psycopg import Connection

from fyralis.evidence import Evidence
from fyralis.execution import GoalPursuit
from fyralis.foundation import PrincipalContext

if TYPE_CHECKING:
    from fyralis.app.goal_pursuit import GoalPursuitCoordinator

from fyralis.answering import GapAssessment, QuestionInputsChanged, gap_principal_digest
from fyralis.app.goal_work_proof import (
    is_work_verification,
    verified_native_results,
    work_criterion_witness,
)
from fyralis.execution import WorkConflict
from fyralis.foundation import EvidenceId, RunId
from fyralis.semantic_loop import (
    GoalDisposition,
    GoalMeasurementBound,
    GoalOperation,
    GoalVersion,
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


# Older declarations can carry an explicit percentage comparison in prose.
# Recognize a narrow compatibility grammar. Typed criteria bind the actual
# measurement and cohort without deriving proof identity from prose.
_PERCENT_BOUND = re.compile(
    r"(?:raise |increase |reduce |lower |get )?(?P<metric>[a-z][a-z _-]*?)"
    r"(?: from [^\n.]*?)?(?: to| must be| should be| is)?"
    r" (?:(?P<relation>at least|at most|above|below|less than|more than) )?"
    r"(?P<target>[0-9]+(?:\.[0-9]+)?)%(?: (?P<tail>or higher|or lower))?"
    r"(?: for [^\n.]+)?\.?\s*",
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
    relation = {
        "at least": "at_least",
        "or higher": "at_least",
        "at most": "at_most",
        "or lower": "at_most",
        "above": "above",
        "more than": "above",
        "below": "below",
        "less than": "below",
    }.get((bound["relation"] or bound["tail"] or "").lower())
    if relation is None:
        return
    metric = bound["metric"].lower().replace("-", "_").split()[-1]
    keys = {metric, metric.removesuffix("s")}
    if metric in {"failure", "failures"}:
        keys.add("failure_rate")
    comparison = GoalMeasurementBound(
        path="/measurement",
        relation=cast(Literal["at_least", "at_most", "above", "below"], relation),
        value=Decimal(bound["target"]),
    )
    for original in observations:
        for value in _MEASURED_PERCENT.finditer(original.candidate.content):
            if value["metric"].lower() not in keys:
                continue
            actual = Decimal(value["actual"])
            if not comparison.accepts(actual):
                raise GoalAchievementEvidenceMissing(
                    f"The cited {metric} measurement is {actual}%. "
                    f"The Goal requires {relation.replace('_', ' ')} {comparison.value}%. "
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
        if is_work_verification(original):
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


def review_criteria(
    service: "GoalPursuitCoordinator",
    p: PrincipalContext,
    state: GoalPursuit,
    goal: GoalVersion,
    assessment: GapAssessment,
) -> tuple[dict[str, str], dict[str, Evidence], dict[EvidenceId, Evidence]]:
    """Use the same admitted originals and decision in Work and at canonical closure."""
    answer = assessment.released.answer
    details = answer.goal_gap
    if details is None:
        return {}, {}, {}
    conditions = {condition.completion_key: condition for condition in details.conditions}
    handles = {c.handle: c.evidence_id for segment in answer.segments for c in segment.citations}
    context = assessment.released.receipt.request.goal_assessment_context
    admitted = (
        tuple(source.evidence_id for source in context.sources if source.role == "observation")
        if context is not None
        else ()
    )
    cited = tuple(handles.values())
    originals = service.runtime.evidence.get_many(
        p.tenant_id,
        tuple(dict.fromkeys((*cited, *admitted))),
        p,
    )
    verified = verified_native_results(service, p, state, originals)
    intent = set((*goal.operation_evidence_ids, *goal.supporting_evidence_ids))
    observations = {
        item.evidence_id: item
        for item in originals
        if item.evidence_id not in intent
        and native_goal_evidence_role(item) == "observation"
        and (not is_work_verification(item) or item.evidence_id in verified)
    }
    admitted_observations = tuple(observations[e] for e in admitted if e in observations)
    statuses: dict[str, str] = {}
    witnesses: dict[str, Evidence] = {}
    for criterion in goal.success_criteria:
        condition = conditions.get(criterion.key)
        if condition is None or condition.completion_statement != criterion.statement:
            continue
        statuses[criterion.key] = condition.status
        if condition.status != "satisfied":
            continue
        if criterion.work_proof is not None:
            witness = work_criterion_witness(
                service,
                p,
                state,
                criterion,
                admitted_observations,
                verified,
            )
        else:
            eligible = tuple(
                observations[handles[h]]
                for h in condition.basis_evidence
                if h in handles and handles[h] in observations
            )
            if (
                criterion.proof_source is not None
                and criterion.proof_item_key is not None
                and (criterion.proof_fields or criterion.measurement is not None)
            ):
                eligible = (*eligible, *admitted_observations)
            witness = next(
                (
                    item
                    for item in eligible
                    if service.criterion_has_witness(goal, criterion, (item,))
                ),
                None,
            )
        if witness is None:
            statuses[criterion.key] = "blocked"
        else:
            witnesses[criterion.key] = witness
    return statuses, witnesses, observations


def _current_closure_observations(
    connection: Connection[Any], principal: PrincipalContext, observations: tuple[Evidence, ...]
) -> tuple[Evidence, ...]:
    """Resolve the cited items under the existing publication fence."""
    cited = {item.evidence_id for item in observations}
    heads = {
        head
        for (head,) in connection.execute(
            "SELECT DISTINCT h.current_head_evidence_id FROM evidence.items e "
            "JOIN evidence.source_items h USING (tenant_id,source_instance_id,source_item_key) "
            "WHERE e.tenant_id=%s AND e.evidence_id=ANY(%s)",
            (str(principal.tenant_id), sorted(cited)),
        )
    }
    if not heads or not heads <= cited:
        raise GoalAchievementEvidenceMissing(
            "A cited observation changed. Reassess against the current originals before closure."
        )
    return tuple(item for item in observations if item.evidence_id in heads)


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
    cited = tuple(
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
    statuses, witnesses, all_observations = review_criteria(service, p, state, goal, assessment)
    observations = tuple(all_observations[e] for e in cited if e in all_observations)
    for criterion in required.values():
        if keyed[criterion.key].status != "satisfied":
            raise GoalAchievementEvidenceMissing(
                f"Verify the declared Goal criterion before closure: {criterion.statement}"
            )
        if statuses.get(criterion.key) != "satisfied":
            raise GoalAchievementEvidenceMissing(
                f"Provide eligible independent evidence for: {criterion.statement}"
            )
    if not observations and not witnesses:
        raise GoalAchievementEvidenceMissing(
            "Add an independent result that shows whether the goal was met, then reassess."
        )
    run_id = RunId("pursuit-close:" + state.pursuit_id.removeprefix("goal-pursuit:"))
    original = observations[0] if observations else next(iter(witnesses.values()))
    context = service.runtime.retrieval.context_for_evidence(
        p.tenant_id,
        p,
        run_id,
        original.evidence_id,
    )
    store = service.runtime.goals
    frozen = store.load(p.tenant_id, p, context.snapshot, goal_ids=(state.goal_id,))
    if len(frozen.goals) != 1 or frozen.goals[0].version_id != state.goal_version:
        raise WorkConflict("Goal version changed before closure")

    def commit(
        connection: Connection[Any], current: GoalPursuit
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        from fyralis.app.goal_next_acceptance import lock_input_publishers

        released = assessment.released.receipt
        proof_candidates = (*observations, *witnesses.values())
        lock_input_publishers(
            connection,
            p,
            released.object_ids,
            tuple(
                dict.fromkeys(
                    (
                        *released.evidence_ids,
                        *(item.evidence_id for item in proof_candidates),
                    )
                )
            ),
        )
        service.runtime.goal_gaps.reauthorize_assessment(
            p, assessment, current=True, connection=connection
        )
        current_observations = (
            observations if required else _current_closure_observations(connection, p, observations)
        )
        proof = witnesses.values() if required else current_observations
        basis = tuple(dict.fromkeys(item.evidence_id for item in proof))
        if not any(criterion.measurement is not None for criterion in required.values()):
            _require_no_measured_contradiction(
                goal.desired_state, (*current_observations, *witnesses.values())
            )
        for criterion in required.values():
            if criterion.measurement is not None and not service.criterion_has_witness(
                goal,
                criterion,
                (witnesses[criterion.key],),
            ):
                raise GoalAchievementEvidenceMissing("The current measured Goal proof changed")
        current_native = tuple(
            dict.fromkeys(
                item.evidence_id
                for item in (*current_observations, *witnesses.values())
                if is_work_verification(item)
            )
        )
        if current_native:
            originals = service.runtime.evidence.get_many(p.tenant_id, current_native, p)
            verified = verified_native_results(service, p, current, originals)
            if set(verified) != set(current_native):
                raise GoalAchievementEvidenceMissing("The native Work proof changed before closure")
            for criterion in required.values():
                if (
                    criterion.work_proof is not None
                    and work_criterion_witness(
                        service,
                        p,
                        current,
                        criterion,
                        (witnesses[criterion.key],),
                        verified,
                    )
                    is None
                ):
                    raise GoalAchievementEvidenceMissing(
                        "The approved Work proof changed before closure"
                    )
        pinned = connection.execute(
            "SELECT latest_assessment_id,requested_generation=completed_generation "
            "FROM semantic_runs.goal_gap_views WHERE tenant_id=%s AND goal_id=%s "
            "AND principal_digest=%s FOR SHARE",
            (str(p.tenant_id), state.goal_id, gap_principal_digest(p)),
        ).fetchone()
        if pinned != (state.assessment_id, True):
            raise WorkConflict("Goal assessment changed at the closure fence")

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
        journal = service.runtime.journal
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
            "closure_version": receipt.versions[0].version_id,
            "semantic_run_id": str(run_id),
        }

    def close(
        connection: Connection[Any], current: GoalPursuit
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        with service.runtime.database_scope.borrow_publication(connection):
            return commit(connection, current)

    return service.pursuits.transition(p, state.pursuit_id, token, key, "achieved", close)
