"""Independent execution matrix and composed histories through actual native services."""

import json

import pytest

from scripts.goal_work_trial import run_trial
from tests.execution.test_goal_completion import goal_company as goal_company
from tests.support import goal_work_requester as case
from tests.support.goal_next_execution_matrix import (
    READ_ACTION,
    UNSUPPORTED,
    ComposedHistoryController,
)


def test_earlier_next_correction_then_unmanaged_goal_feedback_finishes_original_goal(
    connection_factory, tmp_path, tenant, instant, record_testsuite_property
):
    model = ComposedHistoryController()
    env = case.install(
        connection_factory,
        tmp_path / "company",
        tenant,
        instant,
        controller=model,
    )
    runtime, host, principal, goal, service, initial, world, bob, _ = env
    original = goal.model_dump_json()
    paused_work_events = []
    default_participant = case.participant(env)

    def participant(kind, item):
        if kind != "company_decision" or paused_work_events:
            return default_participant(kind, item)
        from fyralis.app.decisions import DecisionCommitRequest

        waiting = service.read_pursuit(principal, initial.pursuit_id)
        assert waiting.status == "waiting" and waiting.wait_reason == "work"
        paused = service.control_pursuit(
            principal,
            initial.pursuit_id,
            command_id="pause-before-exact-approval",
            expected_version=waiting.version,
            kind="pause",
        )
        _cold_native(host, principal, paused, tmp_path, (waiting.work_id,))
        before = paused.allowance, world.path.read_bytes()
        runtime.decision_service.commit(
            principal,
            item.decision_id,
            DecisionCommitRequest(
                command_id="approve-while-parent-paused",
                expected_version=item.version,
                chosen_option_id="approve",
            ),
            actor_object_id=bob.object_id,
        )
        host.worker(principal=lambda *_: principal).run_once(limit=8)
        held = service.read_pursuit(principal, initial.pursuit_id)
        assert held.status == "paused" and held.work_id == waiting.work_id
        assert (held.allowance, world.path.read_bytes()) == before
        restored = service.control_pursuit(
            principal,
            initial.pursuit_id,
            command_id="resume-approved-work-wait",
            expected_version=held.version,
            kind="resume",
        )
        assert restored.status == "waiting" and restored.wait_reason == "work"
        assert restored.allowance == waiting.allowance
        paused_work_events.append(item.decision_id)
        return True

    result = run_trial(
        env,
        tmp_path / "trial",
        write_tool=case.UPDATE,
        participant=participant,
        allow_undetermined=True,
    )
    state = service.read_pursuit(principal, initial.pursuit_id)
    assert state.status == "achieved" and result["metrics"] == [18, 18, 0]
    assert model.next_feedback == [UNSUPPORTED]
    assert model.read_completed and model.child_injected and model.child_corrected
    assert model.child_feedback and any(
        "goal" in feedback.lower() for feedback in model.child_feedback
    )
    read_requests = [request for request in model.authoring if request.instruction == READ_ACTION]
    assert len(read_requests) == 2 and read_requests[0].current_draft is None
    assert read_requests[1].current_draft is not None and read_requests[1].compiler_feedback
    assert "unissued-original-alias" in read_requests[1].current_draft.model_dump_json()
    assert paused_work_events and len(world.effects()) == result["approvals"] == 2
    assert [effect["arguments"]["enterprise_queue"] for effect in world.effects()] == [
        "blue",
        "copper",
    ]
    assert world.measure() == (0, 100) and not world.config()["handover_ready"]
    assert runtime.goal_gaps.read_goal(principal, goal.goal_id).close_reason == "achieved"
    assert (
        runtime.goal_gaps.read_goal(principal, goal.goal_id).desired_state
        == json.loads(original)["desired_state"]
    )
    assert result["cold_read"]
    assert model.verification_packets
    verification_deliveries = {}
    for request, source, data in model.verification_packets:
        assert data["result"]["status"] == "completed"
        reading = json.loads(data["result"]["data_json"])
        assert reading["total"] == 100 and reading["handover_ready"] is False
        from fyralis.app.goal_work import observation_source

        head = runtime.evidence.head(
            principal.tenant_id,
            observation_source(data["work_id"]),
            data["result"]["command_id"],
        )
        assert head is not None
        original_source = runtime.evidence.get(principal.tenant_id, head.evidence_id, principal)
        assert original_source is not None and original_source.candidate.content == source.content
        assert data["result"].get("observed_at")
        if (
            reading["enterprise_queue"] == "blue"
            and reading["failed"] == 18
            and original_source.evidence_id in request.goal_assessment_context.required_evidence_ids
        ):
            verification_deliveries.setdefault(str(original_source.evidence_id), set()).add(
                str(request.context.snapshot.scope_id)
            )
    assert any(len(deliveries) >= 2 for deliveries in verification_deliveries.values())
    with host.connect() as connection:
        work_ids = [row[0] for row in connection.execute("SELECT work_id FROM tool_execution.work")]
    frames = [host.work.read(principal, work_id) for work_id in work_ids]
    operational_read = [frame for frame in frames if frame.request.outcome == READ_ACTION]
    assert len(operational_read) == 1
    assert set(operational_read[0].request.tools) == {case.READ, case.VERIFY}
    before = state.allowance, world.path.read_bytes(), len(model.requests), len(model.decisions)
    assert (
        run_trial(
            env,
            tmp_path / "trial",
            write_tool=case.UPDATE,
            allow_undetermined=True,
        )
        == result
    )
    assert (
        service.read_pursuit(principal, initial.pursuit_id).allowance,
        world.path.read_bytes(),
        len(model.requests),
        len(model.decisions),
    ) == before
    record_testsuite_property(
        "composed_next_execution_history",
        json.dumps(
            {
                "metrics": result["metrics"],
                "approvals": result["approvals"],
                "unsupported_feedback": model.next_feedback,
                "child_feedback": model.child_feedback,
                "cold_read": result["cold_read"],
                "physical_model_contacts": 0,
            }
        ),
    )


def test_partial_confirmed_work_replans_to_distinct_completion_and_cold_closure(
    goal_company, tmp_path
):
    from fyralis.semantic_loop import AnswerSegment
    from fyralis.semantic_loop.goal_outcomes import GoalOutcomeLayer
    from tests.retrieval.conftest import commit_evidence
    from tests.support.goal_work_loop import APPLY, advance_until, install_world

    runtime, host, principal, goal, service, initial, model, effects = install_world(
        goal_company, tmp_path
    )
    deliberate = model.deliberate

    def truthful_partial(request):
        result = deliberate(request)
        if request.goal_outcome_context is None:
            return result
        visible = [
            *request.context.visible_evidence,
            *(
                source
                for search in request.search_results
                for source in search.results.visible_evidence
            ),
        ]
        retirement = next(
            (source for source in visible if '"native_work_retirement"' in source.content), None
        )
        if retirement is None:
            return result
        answer = result.calls[0]
        outcome = answer.goal_outcome.model_copy(
            update={
                "execution_outcome": "partially_completed",
                "execution_summary": "A confirmed effect was retained before cancellation.",
                "execution_basis": (retirement.handle,),
                "immediate_effect": GoalOutcomeLayer(
                    status="supported",
                    summary="The original native result records the confirmed effect.",
                    basis_evidence=(retirement.handle,),
                ),
            }
        )
        return result.model_copy(
            update={
                "calls": (
                    answer.model_copy(
                        update={
                            "goal_outcome": outcome,
                            "segments": (
                                *answer.segments,
                                AnswerSegment(
                                    text=retirement.content,
                                    factual=True,
                                    citation_handles=(retirement.handle,),
                                ),
                            ),
                        }
                    ),
                )
            }
        )

    model.deliberate = truthful_partial
    queued = advance_until(service, principal, initial.pursuit_id, "execute")
    for _ in range(8):
        service.advance_pursuit(principal, initial.pursuit_id)
        first = host.work.store.read(principal, queued.work_id)
        if any(result.tool == APPLY and result.status == "completed" for result in first.results):
            break
    else:
        raise AssertionError("The first actual effect was not confirmed")
    first_effects = json.loads(effects.read_text())
    assert len(first_effects) == 1
    host.work.control_response(
        principal,
        queued.work_id,
        command_id="stop-after-confirmed-effect",
        expected_version=first.version,
        kind="cancel",
    )
    stopped = service.advance_pursuit(principal, initial.pursuit_id)
    assert stopped.status == "needs_attention"
    observed = service.replan_pursuit(
        principal,
        initial.pursuit_id,
        command_id="retain-confirmed-partial-work",
        expected_version=stopped.version,
    )
    assert observed.phase == "observe" and observed.work_id == queued.work_id
    reassess = service.advance_pursuit(principal, initial.pursuit_id)
    originals = runtime.evidence.get_many(principal.tenant_id, reassess.observation_ids, principal)
    retirement = [
        json.loads(source.candidate.content)
        for source in originals
        if '"native_work_retirement"' in source.candidate.content
    ]
    assert len(retirement) == 1 and retirement[0]["confirmed_commands"]
    assert json.loads(effects.read_text()) == first_effects
    completed = advance_until(service, principal, initial.pursuit_id, "observe", maximum=32)
    assert completed.status == "active", completed.message
    assert completed.work_id != queued.work_id
    replacement = host.work.read(principal, completed.work_id)
    assert replacement.status == "completed"
    assert replacement.request.outcome != first.request.outcome
    final_effects = json.loads(effects.read_text())
    assert len(final_effects) == 2 and all(
        final_effects[key] == value for key, value in first_effects.items()
    )
    assert len(set(final_effects.values())) == 2
    measured = commit_evidence(
        runtime.evidence,
        principal.tenant_id,
        source="synthetic-crm",
        item="qualified-result",
        content=(
            "Synthetic CRM original: conversion=26%; qualified population=100; "
            "independent review after the distinct replacement intervention; "
            "the earlier partial effect remains recorded and was not repeated."
        ),
    )
    service.supply_pursuit_sources(
        principal,
        initial.pursuit_id,
        command_id="final-independent-measurement",
        evidence_ids=(measured.evidence_id,),
    )
    for _ in range(6):
        final = service.advance_pursuit(principal, initial.pursuit_id)
        if final.status == "achieved":
            break
    assert final.status == "achieved", final.message
    assert runtime.goal_gaps.read_goal(principal, goal.goal_id).close_reason == "achieved"
    retired = host.work.read(principal, queued.work_id)
    assert retired.status == "cancelled" and retired.results == first.results
    before = final.allowance, effects.read_bytes()
    assert service.advance_pursuit(principal, initial.pursuit_id) == final
    assert (
        service.read_pursuit(principal, initial.pursuit_id).allowance,
        effects.read_bytes(),
    ) == before
    _cold_native(host, principal, final, tmp_path, (queued.work_id, completed.work_id))


def _cold_native(host, principal, state, root, work_ids=()):
    import subprocess
    import sys

    with host.connect() as connection:
        dsn = connection.info.dsn
    payload = root / "matrix-cold.json"
    payload.write_text(
        json.dumps(
            {
                "dsn": dsn,
                "principal": principal.model_dump(mode="json"),
                "pursuit": state.model_dump(mode="json"),
                "work": {
                    key: host.work.store.read(principal, key).model_dump(mode="json")
                    for key in work_ids
                },
            }
        )
    )
    payload.chmod(0o600)
    code = """
import json,sys,psycopg
from datetime import UTC,datetime
from fyralis.foundation import PrincipalContext,FrozenClock
from fyralis.execution.goal_pursuit_store import GoalPursuitStore
from fyralis.execution.store import PostgresWorkStore
p=json.load(open(sys.argv[1]));actor=PrincipalContext.model_validate_json(json.dumps(p["principal"]))
connect=lambda:psycopg.connect(p["dsn"])
s=GoalPursuitStore(connect,FrozenClock(datetime.now(UTC))).read(actor,p["pursuit"]["pursuit_id"])
assert s.model_dump(mode="json")==p["pursuit"]
w=PostgresWorkStore(connect)
assert all(w.read(actor,key).model_dump(mode="json")==value for key,value in p["work"].items())
"""
    try:
        result = subprocess.run(
            [sys.executable, "-c", code, str(payload)], capture_output=True, text=True, timeout=30
        )
        assert result.returncode == 0, result.stderr
    finally:
        payload.unlink()


def test_factual_inquiry_reuse_keeps_inquiry_identity_and_completes_distinct_read_work(
    connection_factory, tmp_path, tenant, instant
):
    from tests.support.goal_work_feasibility import FactualController
    from tests.support.goal_work_loop import advance_until

    class Reuse(FactualController):
        def __init__(self):
            super().__init__()
            self.inquiry_id = None
            self.issued_reuse = []

        def deliberate(self, request):
            result = super().deliberate(request)
            if request.goal_next_context is None or self.inquiry_id is None:
                return result
            assert self.inquiry_id in {
                inquiry.investigation_id for inquiry in request.question_uncertainties
            }
            answer = result.calls[0]
            question = answer.goal_next.recommendation.model_copy(
                update={
                    "reviewed_investigation_ids": (self.inquiry_id,),
                    "reuse_investigation_id": self.inquiry_id,
                    "novelty_reason": None,
                }
            )
            self.issued_reuse.append(self.inquiry_id)
            return result.model_copy(
                update={
                    "calls": (
                        answer.model_copy(
                            update={
                                "goal_next": answer.goal_next.model_copy(
                                    update={"recommendation": question}
                                ),
                            }
                        ),
                    )
                }
            )

    model = Reuse()
    env = case.install(connection_factory, tmp_path, tenant, instant, controller=model)
    runtime, host, principal, goal, service, initial, world, *_ = env
    first = advance_until(service, principal, initial.pursuit_id, "observe", maximum=32)
    assert first.status == "active" and first.destination_id and first.work_id
    first_work = host.work.read(principal, first.work_id)
    assert first_work.status == "completed" and set(first_work.request.tools) == {
        case.READ,
        case.VERIFY,
    }
    model.inquiry_id = first.destination_id
    service.advance_pursuit(principal, initial.pursuit_id)
    second = advance_until(service, principal, initial.pursuit_id, "observe", maximum=32)
    assert second.status == "active", second.message
    assert second.destination_id == first.destination_id and second.work_id != first.work_id
    assert model.issued_reuse == [first.destination_id]
    second_work = host.work.read(principal, second.work_id)
    assert second_work.status == "completed" and set(second_work.request.tools) == {
        case.READ,
        case.VERIFY,
    }
    with host.connect() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.investigations WHERE investigation_id=%s",
            (first.destination_id,),
        ).fetchone() == (1,)
    assert host.work.read(principal, first.work_id) == first_work
    assert world.effects() == [] and world.measure() == (18, 100)
    assert runtime.goal_gaps.read_goal(principal, goal.goal_id).status == "active"


@pytest.mark.parametrize("status", ["no_next", "insufficient_context"])
def test_each_empty_next_waits_without_spend_then_new_original_can_close(
    goal_company, tmp_path, status
):
    from fyralis.evidence import RevisionCapability
    from fyralis.semantic_loop import GoalNextAnswer
    from tests.retrieval.conftest import commit_evidence
    from tests.support.goal_work_loop import install_world

    runtime, host, principal, goal, service, initial, model, effects = install_world(
        goal_company, tmp_path
    )
    watched = commit_evidence(
        runtime.evidence,
        principal.tenant_id,
        source="matrix-watched-crm",
        item="measurement",
        content="Synthetic CRM original: conversion=18%; fixed qualified population=100.",
        capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        order=1,
    )
    service.supply_pursuit_sources(
        principal,
        initial.pursuit_id,
        command_id="watch-current-business-original",
        evidence_ids=(watched.evidence_id,),
    )
    model.recommendation = lambda *_: GoalNextAnswer(status=status)
    service.advance_pursuit(principal, initial.pursuit_id)
    waiting = service.advance_pursuit(principal, initial.pursuit_id)
    assert waiting.status == "needs_attention" and waiting.wait_reason == "no_supported_next"
    assert waiting.message
    assert runtime.goal_gaps.read_goal(principal, goal.goal_id).status == "active"
    calls = waiting.allowance.model_calls
    paused = service.control_pursuit(
        principal,
        initial.pursuit_id,
        command_id="pause-no-next-wait",
        expected_version=waiting.version,
        kind="pause",
    )
    _cold_native(host, principal, paused, tmp_path)
    worker = host.worker(principal=lambda *_: principal)
    for _ in range(3):
        worker.run_once(limit=8)
    assert service.read_pursuit(principal, initial.pursuit_id) == paused
    observed = commit_evidence(
        runtime.evidence,
        principal.tenant_id,
        source="matrix-watched-crm",
        item="measurement",
        revision="r2",
        content="Synthetic CRM original: conversion=26%; current fixed qualified population=100.",
        capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        order=2,
    )
    for _ in range(3):
        worker.run_once(limit=8)
    held = service.read_pursuit(principal, initial.pursuit_id)
    assert held == paused and held.allowance.model_calls == calls
    assert runtime.goal_gaps.read_goal(principal, goal.goal_id).status == "active"
    resumed = service.control_pursuit(
        principal,
        initial.pursuit_id,
        command_id="resume-changed-no-next-wait",
        expected_version=held.version,
        kind="resume",
    )
    assert resumed.status == "needs_attention" and resumed.wait_reason == waiting.wait_reason
    assert resumed.allowance == waiting.allowance and resumed.wake_digest == waiting.wake_digest
    for _ in range(8):
        worker.run_once(limit=8)
        final = service.read_pursuit(principal, initial.pursuit_id)
        if final.status == "achieved":
            break
    assert final.status == "achieved", final.message
    assert runtime.goal_gaps.read_goal(principal, goal.goal_id).close_reason == "achieved"
    assert observed.evidence_id in final.required_source_ids
    assert final.allowance.model_calls == calls + 1 and effects.read_text() == "{}"


# Independent specification. Values name actual native assertions, including retained
# lifecycle proof; this table is not generated from the eligibility implementation.
RETAINED_NATIVE_PROOF = {
    "binding": (
        "tests/product/test_goal_work_binding_correction.py",
        "test_known_binder_rejection_corrects_same_adopted_work",
        ("completed.work_id == launched.work_id", "binding_revision == 1"),
    ),
    "capacity": (
        "tests/execution/test_goal_pursuit_capacity.py",
        "test_next_capacity_denial_is_not_a_stale_plan_and_spends_nothing_more",
        ("stopped.failure.kind == 'capacity'", "len(model.requests) == 1"),
    ),
    "authority": (
        "tests/product/test_goal_work_loop_journey.py",
        "test_goal_step_keeps_exact_native_approval_guard",
        (
            "code == 403 and json.loads(body)['error'] == 'decision_denied'",
            "code == 200 and json.loads(body)['committed_by'] == bob.object_id",
            "host.work.store.read(p, state.work_id).status == 'completed'",
        ),
    ),
    "stale": (
        "tests/product/test_goal_work_loop_journey.py",
        "test_stale_intervention_replans_without_repeating_effects",
        ("complete.work_id != queued.work_id", "status == 'cancelled'"),
    ),
    "empty_next": (
        __file__,
        "test_each_empty_next_waits_without_spend_then_new_original_can_close",
        ("waiting.wait_reason == 'no_supported_next'", "final.allowance.model_calls == calls + 1"),
    ),
    "composed": (
        __file__,
        "test_earlier_next_correction_then_unmanaged_goal_feedback_finishes_original_goal",
        ("model.child_feedback", "result['metrics'] == [18, 18, 0]", "result['cold_read']"),
    ),
    "partial": (
        __file__,
        "test_partial_confirmed_work_replans_to_distinct_completion_and_cold_closure",
        ("retired.status == 'cancelled'", "final.status == 'achieved'", "first_effects"),
    ),
    "inquiry_reuse": (
        __file__,
        "test_factual_inquiry_reuse_keeps_inquiry_identity_and_completes_distinct_read_work",
        ("second.destination_id == first.destination_id", "second.work_id != first.work_id"),
    ),
    "saved": (
        "tests/product/test_goal_next_preparation_scope.py",
        "test_saved_step_keeps_frozen_scope_after_same_policy_expansion_and_completes",
        (
            "frame.status == 'completed'",
            "frame.request.capability_id == selected.capability.capability_id",
            "bounded.resource_ids == initial.grant.resources",
        ),
    ),
    "ordinary": (
        "tests/product/test_goal_work_loop_journey.py",
        "test_oneoff_next_adoption_expectation_and_native_work_effect",
        ("host.work.read(p, state.work_id).status == 'completed'", "goal_step"),
    ),
    "handoffs": (
        "tests/product/test_goal_work_loop_journey.py",
        "test_next_question_decision_and_child_use_native_handoffs",
        ("status == 'achieved'", "parent_effect.status == 'not_supported'", "parent.phase"),
    ),
    "owner": (
        "tests/product/test_goal_work_runner_protocol.py",
        "test_runner_owner_choice_uses_named_decision_then_separate_action_approval",
        ("result['metrics'] == [18, 0]", "result['approvals'] == 1", "len(choices) == 1"),
    ),
    "event": (
        "tests/product/test_goal_work_runner_protocol.py",
        "test_runner_external_report_uses_correlated_native_event_before_goal_reassessment",
        (
            "first.frame.status == 'queued'",
            "second.status == 'delivered'",
            "delivered == ['operator-reply']",
        ),
    ),
    "no_next": (
        "tests/product/test_goal_work_loop_journey.py",
        "test_no_next_wait_wakes_or_expires_without_idle_spend",
        ("wait_reason == 'no_supported_next'", "allowance.model_calls == before"),
    ),
    "eligibility": (
        "tests/goals/test_goal_next_execution_contract.py",
        "test_unavailable_choice_gets_actionable_native_feedback",
        ("raises", "code"),
    ),
    "provider_correction": (
        "tests/goals/test_goal_next_execution_contract.py",
        "test_each_provider_rejects_then_accepts_the_corrected_offer",
        ("rejected", "goal_next_managed_goal_not_eligible"),
    ),
    "scope": (
        "tests/product/test_goal_next_host_offer.py",
        "test_missing_oneoff_route_is_not_offered_as_factual_work",
        ("not offer.oneoff_available", "'factual' not in offer.handoffs"),
    ),
    "cycle": (
        "tests/product/test_goal_next_host_offer.py",
        "test_native_child_adoption_cannot_create_a_dependency_cycle",
        ("b.failure is not None or b.phase == 'select'", "effects.read_text() == '{}'"),
    ),
    "repair": (
        "tests/execution/test_goal_pursuit_execution_contract.py",
        "test_next_repairs_are_independent_across_completed_assessments",
        ("assessment", "next_revision"),
    ),
    "waits": (
        "tests/execution/test_goal_pursuit_execution_contract.py",
        "test_pause_restores_every_declared_wait_and_attention_without_spending",
        ("waiting", "paused"),
    ),
    "cancel": (
        "tests/execution/test_goal_pursuit.py",
        "test_explicit_restart_uses_fresh_authority_and_preserves_closed_allowance",
        ("preserved.status == 'cancelled'", "allowance == old.allowance"),
    ),
    "verification_recovery": (
        "tests/product/test_goal_work_recovery_journey.py",
        "test_goal_ask_recovers_and_verifies_on_original_assignment",
        (
            "'verify' in verification_phases",
            "resume_verification",
            "len([item for item in simulator['writes']",
            "close_reason == 'achieved'",
        ),
    ),
    "attribution": (
        "tests/product/test_goal_work_achievement_attribution.py",
        "test_current_goal_achievement_closes_with_inconclusive_attribution",
        ("achieved", "inconclusive"),
    ),
}

# Every executable variant has a positive consumer, unavailable/stale containment,
# and a classified history. Unsupported options explicitly have no positive route.
OPTION_MATRIX = {
    "action:saved": ("saved", "eligibility", "scope", "repair"),
    "action:oneoff": ("ordinary", "eligibility", "scope", "composed"),
    "action:operational_read": ("composed", "eligibility", "scope", "composed"),
    "action:existing_work_metadata": (None, "eligibility", "eligibility", "partial"),
    "action:outreach": ("event", "eligibility", "event", "event"),
    "question:factual:new": ("handoffs", "scope", "eligibility", "composed"),
    "question:factual:reuse": ("inquiry_reuse", "eligibility", "inquiry_reuse", "inquiry_reuse"),
    "question:owner_choice": ("owner", "eligibility", "owner", "owner"),
    "goal:new": (None, "eligibility", "eligibility", "composed"),
    "goal:unmanaged": (None, "eligibility", "eligibility", "composed"),
    "goal:managed": ("handoffs", "cycle", "cycle", "handoffs"),
    "no_next": ("empty_next", "empty_next", "no_next", "waits"),
    "insufficient_context": ("empty_next", "empty_next", "no_next", "waits"),
}
UNSUPPORTED_OPTIONS = {
    "action:existing_work_metadata": "A State reference is not a native resumable Work identity.",
    "goal:new": "Autonomous child creation is not an offered execution route.",
    "goal:unmanaged": "A child needs its own current independently admitted pursuit.",
}


STATE_PROOF = {
    "status": {
        "active": "ordinary",
        "waiting": "event",
        "paused": "waits",
        "needs_attention": "partial",
        "achieved": "composed",
        "cancelled": "cancel",
    },
    "phase": {
        "assess": "composed",
        "select": "repair",
        "handoff": "ordinary",
        "execute": "ordinary",
        "observe": "partial",
        "verify": "verification_recovery",
        "reassess": "composed",
        "close": "composed",
    },
    # `goal` is a readable legacy adopted-child wait; new managed adoption uses reused_goal.
    "wait": {
        "work": "event",
        "owner_choice": "owner",
        "goal": "waits",
        "reused_goal": "handoffs",
        "observation": "attribution",
        "no_supported_next": "empty_next",
    },
    "failure": {
        "proposal": "composed",
        "next": "repair",
        "binding": "binding",
        "stale_step": "stale",
        "capacity": "capacity",
        "authority": "authority",
        "execution": "partial",
    },
    "recovery": {"correct": "repair", "replan": "partial"},
}


def test_execution_matrix_is_complete_and_retains_real_native_assertions():
    import ast
    from pathlib import Path
    from typing import get_args

    from fyralis.execution.goal_pursuit import (
        PURSUIT_WAIT_REASONS,
        GoalPursuit,
        GoalPursuitFailure,
    )
    from fyralis.semantic_loop import GoalNextAnswer, GoalNextQuestion
    from scripts.qualify_goal_work_loop import NODES, ROOT

    assert set(get_args(GoalNextAnswer.model_fields["status"].annotation)) == {
        "ready",
        "no_next",
        "insufficient_context",
    }

    def models(annotation):
        if hasattr(annotation, "model_fields"):
            return {annotation}
        return {model for child in get_args(annotation) for model in models(child)}

    assert {
        get_args(model.model_fields["type"].annotation)[0]
        for model in models(GoalNextAnswer.model_fields["recommendation"].annotation)
    } == {"action", "question", "goal"}
    assert set(get_args(GoalNextQuestion.model_fields["purpose"].annotation)) == {
        "factual",
        "owner_choice",
    }
    assert set(get_args(GoalPursuit.model_fields["status"].annotation)) == {
        "active",
        "waiting",
        "paused",
        "needs_attention",
        "achieved",
        "cancelled",
    }
    assert set(get_args(GoalPursuit.model_fields["phase"].annotation)) == {
        "assess",
        "select",
        "handoff",
        "execute",
        "observe",
        "verify",
        "reassess",
        "close",
    }
    assert set(PURSUIT_WAIT_REASONS) == {
        "work",
        "owner_choice",
        "goal",
        "reused_goal",
        "observation",
        "no_supported_next",
    }
    assert set(get_args(GoalPursuitFailure.model_fields["kind"].annotation)) == {
        "proposal",
        "next",
        "binding",
        "stale_step",
        "capacity",
        "authority",
        "execution",
    }
    assert set(get_args(get_args(GoalPursuitFailure.model_fields["recovery"].annotation)[0])) == {
        "correct",
        "replan",
    }
    assert set(OPTION_MATRIX) == {
        "action:saved",
        "action:oneoff",
        "action:operational_read",
        "action:existing_work_metadata",
        "action:outreach",
        "question:factual:new",
        "question:factual:reuse",
        "question:owner_choice",
        "goal:new",
        "goal:unmanaged",
        "goal:managed",
        "no_next",
        "insufficient_context",
    }
    assert {key for key, proof in OPTION_MATRIX.items() if proof[0] is None} == set(
        UNSUPPORTED_OPTIONS
    )
    assert all(UNSUPPORTED_OPTIONS.values())
    assert set(STATE_PROOF["status"]) == set(
        get_args(GoalPursuit.model_fields["status"].annotation)
    )
    assert set(STATE_PROOF["phase"]) == set(get_args(GoalPursuit.model_fields["phase"].annotation))
    assert set(STATE_PROOF["wait"]) == set(PURSUIT_WAIT_REASONS)
    assert set(STATE_PROOF["failure"]) == set(
        get_args(GoalPursuitFailure.model_fields["kind"].annotation)
    )
    assert set(STATE_PROOF["recovery"]) == {"correct", "replan"}
    assert all(
        alias in RETAINED_NATIVE_PROOF for group in STATE_PROOF.values() for alias in group.values()
    )
    assert all(
        proof in RETAINED_NATIVE_PROOF for row in OPTION_MATRIX.values() for proof in row if proof
    )
    for path, node, required in RETAINED_NATIVE_PROOF.values():
        path = Path(path)
        path = path if path.is_absolute() else ROOT / path
        tree = ast.parse(path.read_text())
        function = next(
            item for item in tree.body if isinstance(item, ast.FunctionDef) and item.name == node
        )
        assertions = [item for item in ast.walk(function) if isinstance(item, ast.Assert)]
        assert assertions, (path, node)
        body = ast.unparse(function)
        assert all(fragment in body for fragment in required), (path, node, required)
        relative = str(path.relative_to(ROOT))
        target = f"{relative}::{node}"
        assert any(
            selected in {relative, target} or selected.startswith(target + "[")
            for selected in NODES
        ), (relative, node, "not selected by native gate")
