"""Phase-separated source-to-feedback canary using the production application services."""

from datetime import UTC, datetime

from pydantic import SecretStr

from fyralis.answering import GoalNextAcceptRequest, GoalNextResolveRequest
from fyralis.app import GoalApiHttpApp, GoalHostPolicy, compose_runtime
from fyralis.foundation import FrozenClock
from fyralis.objects import ObjectKind
from fyralis_evaluation.goals.gap_cases import gap_config
from fyralis_evaluation.goals.outcome_cases import BASELINE, OUTCOMES
from scripts.qualify_goal_source_pilot import (
    PILOT_CAPABILITIES,
    pilot_config,
    run_source,
    stage_source,
)
from tests.app.test_goal_gap_http import invoke
from tests.retrieval.conftest import register_object

INITIAL = (
    "Rook Systems is a continuing company and owns Project Atlas, "
    "its continuing software delivery project. "
    + BASELINE.declaration.replace("Rook CEO", "Rook Systems CEO")
    + " "
    + BASELINE.withheld.replace("September 16", "July 16")
)
OBSERVATION = (
    OUTCOMES["main"]
    .replace("Atlas enterprise", "Project Atlas enterprise")
    .replace("October 30", "August 30")
    .replace("September 17", "July 17")
)
CORRECTION = (
    "August 31 Atlas audit correction for Project Atlas, by the same reviewer: the August 30 "
    "report was mistakenly published from a draft projection, not an actual audit. Its assertions "
    "of completed rollout, 6-day deployment and 18 conversions from 100 subsequent opportunities "
    "are withdrawn. The July 16 baseline of 24 days and 18 percent remains documented. "
    "No completion record is available for the approved rollout; actual execution and later "
    "deployment/conversion are unknown. We need original completion records and measured cohort "
    "outcomes before judging the expected benefit. This does not say nobody performed the work "
    "or that the strategy failed. The declared Goal is unchanged."
)


def run_story(
    connect,
    model,
    save,
    *,
    calls,
    next_command_id="initial-next",
    checkpoints=None,
    republish_observation=False,
):
    checkpoints = checkpoints or {}
    clock = FrozenClock(datetime(2026, 7, 16, 12, tzinfo=UTC))
    policy = None
    app = compose_runtime(
        connect,
        model,
        identity_model=model,
        belief_reconciliation_model=model,
        semantic_config=pilot_config(),
        assimilation_batch_size=20,
        normal_write_capabilities=PILOT_CAPABILITIES,
        goal_gap_config=gap_config(),
        clock=clock,
        goal_gap_authorizer=lambda p, g: policy is not None and policy.gap_authorizer(p, g),
        goal_next_authorizer=lambda p, g: policy is not None and policy.next_authorizer(p, g),
        goal_outcome_authorizer=lambda p, g: policy is not None and policy.outcome_authorizer(p, g),
        goal_outcome_observation_authorizer=lambda p, o: (
            None if policy is None else policy.outcome_observation_authorizer(p, o)
        ),
    )
    viewer, ids, raw, _ = stage_source(app, content=INITIAL, source_created_at=clock.now())
    save("initial-source", raw)
    source = run_source(app, connect, model, viewer, ids)
    save("initial-ingestion", source)
    assert source.acknowledged and source.batch.status == "complete"
    assert source.batch.terminal_outcome.goal_receipt
    goals = source.batch.terminal_outcome.goal_receipt.versions
    goal = next(g for g in goals if "conversion" in g.desired_state.lower())
    save("goal", goal)
    # Administrative host actor only; all company/project identities and bindings were discovered.
    actor = register_object(
        app.objects, goal.tenant_id, "Mara", "outcome-reviewer", kind=ObjectKind.PERSON
    )
    policy = GoalHostPolicy(
        principal=viewer,
        actor_object_id=actor.object_id,
        refresh_owner_object_ids=frozenset({goal.owner_object_id}),
        next_owner_object_ids=frozenset({goal.owner_object_id}),
        outcome_owner_object_ids=frozenset({goal.owner_object_id}),
        outcome_observation_owner_object_ids=frozenset({goal.owner_object_id}),
    )
    token = "local-disposable-canary-token-20260917"
    api = GoalApiHttpApp(app, bearer_secret=SecretStr(token), policy=policy)
    headers = [
        (b"authorization", ("Bearer " + token).encode()),
        (b"content-type", b"application/json"),
    ]

    def http(path, *, method="GET", payload=None):
        status, _, response = invoke(
            api, path=path, method=method, payload=payload, headers=headers
        )
        assert status in {200, 201, 202}, (status, response)
        return response

    if "accepted" in checkpoints:
        draft = checkpoints["draft"]
    else:
        gap = app.goal_gaps.refresh(viewer, goal.goal_id, "baseline-gap")
        save("baseline-gap", app.goal_gaps.get(viewer, goal.goal_id))
        command = GoalNextResolveRequest(
            command_id=next_command_id,
            expected_goal_version_id=gap.goal_version_id,
            expected_gap_assessment_id=gap.assessment_id,
        )
        draft = http(
            f"/goals/{goal.goal_id}/next/resolve",
            method="POST",
            payload=command.model_dump(mode="json"),
        )
    save("draft", draft)
    assert (
        draft["status"] == "completed"
        and draft["answer"]["goal_next"]["recommendation"]["type"] == "action"
    ), "The approved concrete rollout should be an Action"
    before = calls()
    acceptance = GoalNextAcceptRequest(
        command_id="accept-rollout",
        expected_goal_version_id=draft["goal_version_id"],
        expected_gap_assessment_id=draft["gap_assessment_id"],
        proposal_digest=draft["proposal_digest"],
    )
    accepted = checkpoints.get("accepted") or http(
        f"/goals/{goal.goal_id}/next/runs/{draft['run_id']}/accept",
        method="POST",
        payload=acceptance.model_dump(mode="json"),
    )
    save("accepted", accepted)
    eid = accepted["acceptance"]["expectation_id"]
    path = f"/goals/{goal.goal_id}/expectations/{eid}"
    initial_view = http(path)
    frozen = initial_view["expectation"]
    continuation = checkpoints.get("continuation") or {
        "republished": republish_observation,
        "prior_assessment_id": initial_view["latest_assessment_id"]
        if republish_observation
        else None,
        "history_count": sum(
            item["status"] == "completed" for item in http(path + "/assessments")["items"]
        )
        if republish_observation
        else 0,
        "report_command": next_command_id + ":report"
        if republish_observation
        else "outcome-report",
        "evaluation_command": next_command_id + ":evaluate"
        if republish_observation
        else "evaluate-outcome",
    }
    save("continuation", continuation)
    assert calls() == before
    clock._instant = datetime(2026, 8, 30, 12, tzinfo=UTC)
    report = checkpoints.get("observation") or http(
        path + "/observations",
        method="POST",
        payload={
            "command_id": continuation["report_command"],
            "expected_assessment_id": continuation["prior_assessment_id"],
            "text": OBSERVATION
            + (
                " This republishes the same August 30 audit; it is not an independent measurement."
                if continuation["republished"]
                else ""
            ),
        },
    )
    save("observation", report)
    assert calls() == before
    crashes = ["after_state_commit"] if "injected-crash" in checkpoints else []

    def fault(point):
        if point == "after_state_commit" and not crashes:
            crashes.append(point)
            raise RuntimeError("injected outcome source interruption")

    try:
        run_source(app, connect, model, viewer, (report["evidence_id"],), fault=fault)
    except RuntimeError as error:
        if str(error) != "injected outcome source interruption":
            raise
        save("injected-crash", {"point": crashes[0], "error": str(error)})
    assert crashes
    before_recovery = calls()
    recovered = run_source(app, connect, model, viewer, (report["evidence_id"],), fault=fault)
    save("observation-ingestion-recovered", recovered)
    assert recovered.acknowledged and recovered.batch.status == "complete", recovered
    assert calls() == before_recovery
    evaluate = {
        "command_id": continuation["evaluation_command"],
        "expected_assessment_id": continuation["prior_assessment_id"],
    }
    assessed = checkpoints.get("assessment") or http(
        path + "/evaluate", method="POST", payload=evaluate
    )
    save("assessment", assessed)
    assert assessed["status"] == "completed", assessed
    details = assessed["answer"]["goal_outcome"]
    assert details["execution_outcome"] == "completed", details
    assert details["immediate_effect"]["status"] == "supported", details
    assert details["parent_effect"]["status"] == "not_supported", details
    if "feedback-gap" in checkpoints:
        gap_view = checkpoints["feedback-gap"]
    else:
        app.goal_gaps.refresh(viewer, goal.goal_id, next_command_id + ":feedback-gap")
        gap_view = app.goal_gaps.get(viewer, goal.goal_id).model_dump(mode="json")
    save("feedback-gap", gap_view)
    following = checkpoints.get("feedback-next") or http(
        f"/goals/{goal.goal_id}/next/resolve",
        method="POST",
        payload={
            "command_id": next_command_id + ":feedback-next",
            "expected_goal_version_id": gap_view["current_gap"]["goal_version_id"],
            "expected_gap_assessment_id": gap_view["current_gap"]["assessment_id"],
        },
    )
    save("feedback-next", following)
    assert (
        following["status"] == "completed"
        and following["answer"]["goal_next"]["recommendation"]["type"] == "question"
    )
    before = calls()
    assert http(path + "/evaluate", method="POST", payload=evaluate)["replayed"]
    assert calls() == before
    clock._instant = datetime(2026, 8, 31, 12, tzinfo=UTC)
    correction = checkpoints.get("correction") or http(
        path + "/observations",
        method="POST",
        payload={
            "command_id": "corrected-report",
            "expected_assessment_id": assessed["assessment_id"],
            "corrects_evidence_id": report["evidence_id"],
            "text": CORRECTION
            + (
                " This withdrawal applies to the original audit report and its republication."
                if continuation["republished"]
                else ""
            ),
        },
    )
    save("correction", correction)
    assert calls() == before
    corrected = run_source(app, connect, model, viewer, (correction["evidence_id"],))
    save("correction-ingestion", corrected)
    assert corrected.acknowledged and corrected.batch.status == "complete", corrected
    revision_command = {
        "command_id": continuation.get("revision_command", "review-correction"),
        "expected_assessment_id": assessed["assessment_id"],
    }
    revised = checkpoints.get("revised-assessment") or http(
        path + "/evaluate", method="POST", payload=revision_command
    )
    save("revised-assessment", revised)
    assert revised["status"] == "completed", revised
    assert revised["answer"]["goal_outcome"]["execution_outcome"] == "unknown"
    assert revised["answer"]["goal_outcome"]["parent_effect"]["status"] == "inconclusive"
    view = http(path)
    save("final-expectation", view)
    assert view["status"] == "open" and view["expectation"] == frozen
    before = calls()
    assert http(path + "/evaluate", method="POST", payload=revision_command)["replayed"]
    history = http(path + "/assessments")
    save("history", history)
    assert (
        sum(item["status"] == "completed" for item in history["items"])
        == continuation["history_count"] + 2
        and calls() == before
    )
    old = http(path + "/evaluations/" + assessed["assessment_id"])
    assert old["freshness"] == "historical" and old["answer"] == assessed["answer"]
    return {
        "mechanics": "passed",
        "semantic_review": "pending",
        "batch_size": 20,
        "source_batches": 3,
        "source_items_per_phase": 1,
        "learning_due": False,
        "boundary": (
            "Synthetic single-story source-to-outcome flow, "
            "not full company or Learning qualification"
        ),
        "provider_calls": calls(),
        "goal_id": goal.goal_id,
        "expectation_id": eid,
    }
