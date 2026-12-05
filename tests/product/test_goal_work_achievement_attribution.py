"""Business achievement must not depend on assigning credit to an intervention."""

import json

import pytest

from tests.execution.test_goal_completion import goal_company as goal_company
from tests.retrieval.conftest import commit_evidence
from tests.support.goal_work_loop import advance_until, install_world, seed_published_inquiry


@pytest.mark.parametrize(
    "case,expected",
    [
        ("read", True),
        ("inherited", True),
        ("mixed", False),
        ("missing", False),
        ("uncertain", False),
        ("running", False),
        ("empty", False),
    ],
)
def test_read_credit_cannot_hide_write_unknown_or_unfinished_effects(case, expected):
    from types import SimpleNamespace as S

    from fyralis.app.goal_pursuit import GoalPursuitCoordinator
    from tests.support.goal_work_loop import APPLY, CHECK

    effects = [S(ref=CHECK, effect="read"), S(ref=APPLY, effect="write")]
    results = [S(tool=CHECK, status="completed")]
    if case == "mixed":
        results.append(S(tool=APPLY, status="completed"))
    if case == "missing":
        effects = []
    if case == "uncertain":
        results[0].status = "uncertain"
    if case == "empty":
        results = []
    frame = S(status="running" if case == "running" else "completed", results=results)
    service = object.__new__(GoalPursuitCoordinator)
    service.host = S(bindings=effects, work=S(store=S(read=lambda *_: frame)))
    state = S(work_id=None if case == "inherited" else "work", inherited_work_id="prior")
    assert service._completed_read_only_work(object(), state) is expected


@pytest.mark.parametrize("legacy_wait", [False, True])
def test_completed_read_returns_to_next_with_open_credit_and_recovers_legacy_wait(
    goal_company, tmp_path, monkeypatch, legacy_wait
):
    """Read effects are complete; downstream action credit must not prevent that action."""
    from fyralis.execution.preparation_contracts import LiteralValue
    from fyralis.execution.store import WorkConflict
    from fyralis.execution.workflow_authoring import TrustedVerificationProfile, WorkflowDraft
    from fyralis.tools import canonical_json
    from tests.product.test_goal_work_boundary_recovery import read_assignment
    from tests.support.goal_work_loop import CHECK

    runtime, host, p, goal, service, initial, model, effects = install_world(goal_company, tmp_path)
    write_profiles = service.oneoff_profiles
    service.oneoff_profiles = (
        TrustedVerificationProfile(
            profile_id="current-read",
            tool=CHECK,
            pointer="/done",
            expected=LiteralValue(value=False),
            semantics="Read the current unmodified local state.",
        ),
    )
    propose, deliberate = model.propose, model.deliberate
    first = []

    def read_first(request):
        result = propose(request)
        if first:
            return result
        first.append(request)
        raw = result.draft.model_dump(mode="json")
        raw["digest"] = ""
        raw["method"]["steps"] = [{**raw["method"]["steps"][1], "depends_on": []}]
        raw["preparation"]["checks"][0]["expected"]["value"] = False
        raw["checks"]["coverage"][0]["profile_id"] = "current-read"
        raw["limits"]["effects"] = ["read"]
        return result.model_copy(
            update={"draft": WorkflowDraft.model_validate_json(canonical_json(raw))}
        )

    def open_read_credit(request):
        result = deliberate(request)
        if request.goal_outcome_context is None or json.loads(effects.read_text()):
            return result
        answer = result.calls[0]
        return result.model_copy(
            update={
                "calls": (
                    answer.model_copy(
                        update={
                            "goal_outcome": answer.goal_outcome.model_copy(
                                update={
                                    "disposition": "continue_observing",
                                    "disposition_reason": "The downstream corrective action has not happened yet.",
                                }
                            ),
                        }
                    ),
                )
            }
        )

    monkeypatch.setattr(model, "propose", read_first)
    monkeypatch.setattr(model, "deliberate", open_read_credit)
    model.recommendation = lambda request, source, default: (
        default.model_copy(
            update={
                "recommendation": default.recommendation.model_copy(
                    update={
                        "statement": "Run the installed synthetic.verify_intervention operational check and record its result.",
                        "intended_effect": "A current operational reading is available for the next intervention.",
                        "constraints": "Read-only synthetic operation; no writes.",
                    }
                )
            }
        )
        if not first
        else default
    )
    read = advance_until(service, p, initial.pursuit_id, "observe")
    assert read.status == "active", read.message
    read_id, expectation = read.work_id, read.expectation_id
    assert host.work.read(p, read_id).status == "completed" and effects.read_text() == "{}"
    service.oneoff_profiles = write_profiles
    if legacy_wait:
        read = service.advance_pursuit(p, read.pursuit_id)
        assert read.phase == "reassess" and read.observation_ids
        # Load the state saved by an older coordinator through the native journal.
        with service.pursuits.claim(p, read.pursuit_id) as token:
            read = service.pursuits.change(
                p,
                read.pursuit_id,
                token,
                "historical-observation-wait",
                "observation_wait",
                {
                    "status": "waiting",
                    "phase": "observe",
                    "wait_reason": "observation",
                    "wake_digest": service._observation_wake(p, read),
                },
                expected_version=read.version,
            )
        assert read.status == "waiting" and read.wait_reason == "observation", read.message
        paused = service.control_pursuit(
            p,
            read.pursuit_id,
            command_id="pause-read-wait",
            expected_version=read.version,
            kind="pause",
        )
        fresh = commit_evidence(
            runtime.evidence,
            p.tenant_id,
            source="synthetic-crm",
            item="read-followup",
            content="Synthetic CRM original: conversion=18%; qualified population=100; current independent measurement.",
        )
        with pytest.raises(WorkConflict, match="paused"):
            service.supply_pursuit_sources(
                p, read.pursuit_id, command_id="denied-read-wake", evidence_ids=(fresh.evidence_id,)
            )
        service.control_pursuit(
            p,
            read.pursuit_id,
            command_id="resume-read-wait",
            expected_version=paused.version,
            kind="resume",
        )
        service.supply_pursuit_sources(
            p,
            read.pursuit_id,
            command_id="fresh-read-wake",
            evidence_ids=(*read.required_source_ids, fresh.evidence_id),
        )
    before = len(model.requests)
    selected = advance_until(service, p, read.pursuit_id, "select")
    assert selected.status == "active" and selected.phase == "select", selected.message
    assert selected.work_id is None and effects.read_text() == "{}"
    if not legacy_wait:
        turns = model.requests[before:]
        assert len(turns) == 1 and turns[0].allow_goal_gap
        assert turns[0].goal_outcome_context is None
        assert turns[0].goal_assessment_context.execution_check
        assert turns[0].remaining_search_rounds == 0
        assert "search_memory" not in {tool.value for tool in turns[0].allowed_tools}
    assert runtime.goal_outcomes.read(p, goal.goal_id, expectation).status == "open"
    corrective = advance_until(service, p, read.pursuit_id, "observe")
    assert corrective.status == "active" and corrective.work_id != read_id, corrective.message
    assert len(json.loads(effects.read_text())) == 1
    achieved = commit_evidence(
        runtime.evidence,
        p.tenant_id,
        source="synthetic-crm",
        item="read-correction-result",
        content="Synthetic CRM original: conversion=26%; qualified population=100; current independent measurement.",
    )
    service.supply_pursuit_sources(
        p, read.pursuit_id, command_id="corrective-result", evidence_ids=(achieved.evidence_id,)
    )
    closed = advance_until(service, p, read.pursuit_id, "close")
    assert closed.status == "active", closed.message
    assert service.advance_pursuit(p, read.pursuit_id).status == "achieved"
    assert len(json.loads(effects.read_text())) == 1
    final = read_assignment(service, p, initial.pursuit_id)
    assert final.assignment.status == "achieved"
    assert final.observation.evidence_ids == (achieved.evidence_id,)
    assert runtime.goal_outcomes.read(p, goal.goal_id, expectation).status == "open"


def test_verified_write_releases_next_with_open_outcome(goal_company, tmp_path, monkeypatch):
    from tests.product.test_goal_work_boundary_recovery import read_assignment
    from tests.support.goal_work_loop import APPLY, CHECK

    runtime, host, p, goal, service, initial, model, effects = install_world(goal_company, tmp_path)
    deliberate = model.deliberate

    def open_credit(request):
        result = deliberate(request)
        if request.goal_outcome_context is None:
            return result
        answer = result.calls[0]
        outcome = answer.goal_outcome
        return result.model_copy(
            update={
                "calls": (
                    answer.model_copy(
                        update={
                            "goal_outcome": outcome.model_copy(
                                update={
                                    "parent_effect": outcome.parent_effect.model_copy(
                                        update={"status": "inconclusive"}
                                    ),
                                    "disposition": "continue_observing",
                                    "disposition_reason": "The downstream intervention still has to run.",
                                }
                            ),
                        }
                    ),
                )
            }
        )

    monkeypatch.setattr(model, "deliberate", open_credit)
    follow_up = "Record the verified deployment change in the buyer qualification workflow."

    def choose_next(_request, _source, proposed):
        if not json.loads(effects.read_bytes()):
            return proposed
        return proposed.model_copy(
            update={
                "recommendation": proposed.recommendation.model_copy(
                    update={
                        "statement": follow_up,
                        "intended_effect": "Complete buyer qualification.",
                    },
                )
            }
        )

    model.recommendation = choose_next
    original = initial.pursuit_id
    first = advance_until(service, p, original, "observe")
    assert first.status == "active", first.message
    frame = host.work.read(p, first.work_id)
    assert frame.status == "completed" and [r.tool for r in frame.results] == [APPLY, CHECK]
    assert len(json.loads(effects.read_bytes())) == 1

    selected = advance_until(service, p, original, "select")
    assert (selected.status, selected.phase) == ("active", "select"), selected.wait_reason
    credit = runtime.goal_outcomes.read(p, goal.goal_id, first.expectation_id)
    assert credit.status == "open" and credit.latest_assessment is not None
    assert runtime.goal_gaps.read_goal(p, goal.goal_id).status == "active"

    second = advance_until(service, p, original, "observe")
    assert second.status == "active" and second.work_id != first.work_id, second.message
    frame = host.work.read(p, second.work_id)
    assert frame.status == "completed" and [r.tool for r in frame.results] == [APPLY, CHECK]
    assert frame.request.outcome == follow_up
    assert len(json.loads(effects.read_bytes())) == 2
    measured = commit_evidence(
        runtime.evidence,
        p.tenant_id,
        source="synthetic-crm",
        item="after-follow-up",
        content="Synthetic CRM original: conversion=26%; qualified population=100; independent retest.",
    )
    service.supply_pursuit_sources(
        p, original, command_id="follow-up-measurement", evidence_ids=(measured.evidence_id,)
    )
    assert advance_until(service, p, original, "close").status == "active"
    assert service.advance_pursuit(p, original).status == "achieved"
    signed = read_assignment(service, p, original)
    assert signed.assignment.status == "achieved" and signed.assignment.assignment_id == original
    assert [job.request.command_id for job in signed.jobs] == [first.work_id, second.work_id]
    assert signed.observation.evidence_ids == (measured.evidence_id,)
    assert runtime.goal_outcomes.read(p, goal.goal_id, first.expectation_id).status == "open"


def test_current_goal_achievement_closes_with_inconclusive_attribution(
    goal_company, tmp_path, monkeypatch
):
    from fyralis.semantic_loop import GoalNextAnswer
    from tests.product.test_goal_work_boundary_recovery import read_assignment

    runtime, host, p, goal, service, initial, model, effects = install_world(goal_company, tmp_path)
    deliberate = model.deliberate

    def inconclusive(request):
        result = deliberate(request)
        if request.goal_outcome_context is None:
            return result
        answer = result.calls[0]
        outcome = answer.goal_outcome
        outcome = outcome.model_copy(
            update={
                "parent_effect": outcome.parent_effect.model_copy(
                    update={
                        "status": "inconclusive",
                        "summary": "Concurrent teams prevent attributing the measured result.",
                    }
                ),
                "disposition": "continue_observing",
                "disposition_reason": "The business metric is known; causal credit remains open.",
            }
        )
        return result.model_copy(
            update={"calls": (answer.model_copy(update={"goal_outcome": outcome}),)}
        )

    monkeypatch.setattr(model, "deliberate", inconclusive)
    state = advance_until(service, p, initial.pursuit_id, "observe")
    assert state.status == "active" and state.phase == "observe", state.message
    work_id, expectation_id = state.work_id, state.expectation_id
    assert host.work.read(p, work_id).status == "completed"
    model.recommendation = lambda *_: GoalNextAnswer(status="no_next")
    state = advance_until(service, p, state.pursuit_id, "waiting")
    assert state.status == "needs_attention" and state.wait_reason == "no_supported_next", (
        state.message
    )
    first_review = [
        "goal" if r.allow_goal_gap and r.goal_outcome_context is None else "outcome"
        for r in model.requests
        if r.goal_outcome_context is not None or (r.allow_goal_gap and r.goal_next_context is None)
    ]
    # Causal credit used the same originals, so Next reuses the current business assessment.
    assert first_review[-3:] == ["goal", "goal", "outcome"]
    assert model.requests[-1].goal_next_context is not None
    before = (state.allowance, len(model.requests), effects.read_bytes())
    worker = host.worker(principal=lambda *_: p)
    worker.run_once(limit=1)
    assert service.read_pursuit(p, state.pursuit_id).allowance == before[0]
    assert (len(model.requests), effects.read_bytes()) == before[1:]

    import pytest

    from fyralis.execution.goal_pursuit_store import GoalPursuitStore
    from fyralis.execution.store import WorkConflict

    paused = service.control_pursuit(
        p,
        state.pursuit_id,
        command_id="pause-native-observation-wait",
        expected_version=state.version,
        kind="pause",
    )
    assert (
        paused.paused_from_status == "needs_attention" and paused.wait_reason == "no_supported_next"
    )
    assert GoalPursuitStore(host.connect, host.clock).read(p, state.pursuit_id) == paused
    observed = commit_evidence(
        runtime.evidence,
        p.tenant_id,
        source="synthetic-crm",
        item="independent-achievement",
        content=(
            "Synthetic CRM original: conversion=26%; qualified population=100; "
            "independent current measurement exceeds 25%; concurrent teams changed routing."
        ),
    )
    with pytest.raises(WorkConflict, match="paused"):
        service.supply_pursuit_sources(
            p,
            state.pursuit_id,
            command_id="cannot-resume-paused-observation",
            evidence_ids=(observed.evidence_id,),
        )
    worker.run_once(limit=8)
    assert service.read_pursuit(p, state.pursuit_id) == paused
    assert (paused.allowance, len(model.requests), effects.read_bytes()) == before
    assert runtime.goal_gaps.read_goal(p, goal.goal_id).status == "active"
    resumed = service.control_pursuit(
        p,
        state.pursuit_id,
        command_id="resume-exact-observation-wait",
        expected_version=paused.version,
        kind="resume",
    )
    assert resumed.status == "needs_attention" and resumed.wait_reason == "no_supported_next"
    assert resumed.work_id is None and resumed.expectation_id is None
    assert read_assignment(service, p, initial.pursuit_id).jobs[0].request.command_id == work_id
    assert resumed.allowance == state.allowance and resumed.wake_digest == state.wake_digest
    service.supply_pursuit_sources(
        p, state.pursuit_id, command_id="new-measurement", evidence_ids=(observed.evidence_id,)
    )
    inquiry_id = seed_published_inquiry(runtime, p, goal, model, coordinator=service)
    state = advance_until(service, p, state.pursuit_id, "close")
    assert state.phase == "close" and state.status == "active", state.message
    state = service.advance_pursuit(p, state.pursuit_id)
    assert state.status == "achieved", state.message
    with host.connect() as connection:
        assert connection.execute(
            "SELECT status FROM semantic_runs.investigations WHERE investigation_id=%s",
            (inquiry_id,),
        ).fetchone() == ("resolved",)
    assert runtime.goal_gaps.read_goal(p, goal.goal_id).close_reason == "achieved"
    attribution = runtime.goal_outcomes.read(p, goal.goal_id, expectation_id)
    assert attribution.status == "open"
    assert attribution.latest_assessment.answer.goal_outcome.parent_effect.status == "inconclusive"
    final = read_assignment(service, p, initial.pursuit_id)
    assert final.assignment.status == "achieved" and final.jobs[0].request.command_id == work_id
    assert effects.read_bytes() == before[2]
    # A terminal read/poll neither starts another intervention nor claims causal credit.
    count = len(model.requests)
    assert service.advance_pursuit(p, state.pursuit_id) == state
    assert len(model.requests) == count


def test_undetermined_goal_derives_information_next_without_waiting_for_credit(
    goal_company, tmp_path
):
    from fyralis.foundation import HandleKind
    from fyralis.retrieval import make_run_handle
    from fyralis.semantic_loop import GoalNextAnswer, GoalNextQuestion

    runtime, _, p, goal, service, initial, model, _ = install_world(goal_company, tmp_path)
    runtime.goal_next._inquiry_authorizer = lambda *_: True
    state = advance_until(service, p, initial.pursuit_id, "observe")
    assert state.status == "active" and state.phase == "observe", state.message
    expectation_id = state.expectation_id

    def missing_measurement(request, source, gap):
        return gap.model_copy(
            update={
                "achievement": gap.achievement.model_copy(
                    update={"status": "undetermined", "rationale": "A current cohort is needed."}
                )
            }
        )

    def ask_for_measurement(request, source, default):
        return GoalNextAnswer(
            status="ready",
            recommendation=GoalNextQuestion(
                purpose="factual",
                question="What is the current conversion for the comparable qualified cohort?",
                rationale="Current business achievement is undetermined.",
                materiality="This measurement determines whether any intervention is needed.",
                resolution_need="Obtain the current dated original cohort measurement.",
                focus_objects=(
                    make_run_handle(
                        p.tenant_id,
                        request.context.snapshot,
                        HandleKind.OBJECT,
                        str(goal.owner_object_id),
                    ),
                ),
                basis_evidence=(source.handle,),
                novelty_reason="The completed intervention does not establish current conversion.",
            ),
        )

    model.achievement_for = missing_measurement
    model.recommendation = ask_for_measurement
    state = service.advance_pursuit(p, state.pursuit_id)
    assert state.phase == "reassess", state.message
    state = service.advance_pursuit(p, state.pursuit_id)
    assert state.phase == "select" and state.status == "active", state.message
    assert state.work_id is None and state.expectation_id is None
    assert not any(r.goal_outcome_context is not None for r in model.requests)
    state = service.advance_pursuit(p, state.pursuit_id)
    assert state.phase == "handoff" and state.status == "active", state.message
    issued = runtime.goal_next.read(p, goal.goal_id, state.next_run_id)
    assert issued.answer.goal_next.recommendation.type == "question"
    assert runtime.goal_outcomes.read(p, goal.goal_id, expectation_id).status == "open"
    assert runtime.goal_gaps.read_goal(p, goal.goal_id).status == "active"


def test_declared_delivery_requires_its_own_on_time_source_and_recovers_on_same_assignment(
    goal_company,
    tmp_path,
    monkeypatch,
):
    import json
    from datetime import timedelta

    from fyralis.app.goal_declarations import CreateGoalRequest
    from fyralis.evidence import (
        EvidenceCandidate,
        EvidenceKind,
        RevisionCapability,
        SourceDescriptor,
    )
    from fyralis.foundation import AccessLabel, SourceInstanceId
    from fyralis.product.work_assignments import read_assignment
    from fyralis.semantic_loop import (
        AnswerCall,
        AnswerSegment,
        GoalGapAnswerDetails,
        GoalGapBrief,
        GoalSuccessCriterion,
        SemanticTurnResponse,
    )
    from fyralis.semantic_loop.goal_assessment import GoalAchievementAssessment
    from fyralis.semantic_loop.goal_gap import GoalGapCondition
    from tests.support.goal_work_loop import advance_until, install_world

    runtime, host, p, previous, service, _, model, _ = install_world(goal_company, tmp_path)
    deadline = host.clock.now() - timedelta(hours=1)
    sent_source = SourceInstanceId("synthetic-sent-copies")
    delivered_source = SourceInstanceId("synthetic-recipient-receipts")
    requirements = (
        GoalSuccessCriterion(
            key="published",
            statement="The approved notice is in Sent.",
            proof_source=sent_source,
            proof_item_key="notice-alpha",
        ),
        GoalSuccessCriterion(
            key="arrived",
            statement="The recipient received the approved notice by the due time.",
            proof_source=delivered_source,
            proof_item_key="notice-alpha",
            occurred_by=deadline,
            proof_fields={"/state": "delivered"},
        ),
    )
    goal = runtime.goal_declarations.create(
        p,
        CreateGoalRequest(
            command_id="declare-recipient-delivery",
            owner_object_id=previous.owner_object_id,
            desired_state="Publish the approved notice and establish timely recipient delivery.",
            success_criteria=requirements,
        ),
    ).goal
    assert goal.success_criteria == requirements
    pursuit = service.start_pursuit(
        p, "confirm-recipient-delivery", "Complete this goal.", goal.goal_id, goal.version_id
    )

    def original(source, key, text, at, *, state="delivered", revision=1):
        runtime.evidence.register_source(
            SourceDescriptor(
                tenant_id=p.tenant_id,
                source_instance_id=source,
                descriptor_version=1,
                source_type="synthetic_example",
                semantic_role="Fixture source observation",
                authority_notes="The scoped provider supplies the event observation.",
                freshness_notes="Use the original event timestamp.",
                revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            )
        )
        return runtime.evidence.append(
            EvidenceCandidate(
                tenant_id=p.tenant_id,
                source_instance_id=source,
                source_item_key=key,
                revision_key=f"r{revision}",
                revision_order=revision,
                kind=EvidenceKind.EVENT,
                content=json.dumps({"state": state, "description": text}),
                source_created_at=at,
                source_locator="test:" + key,
                access=AccessLabel(tenant_id=p.tenant_id),
            ),
            "original:" + text,
        ).evidence

    sent = original(
        sent_source, "notice-alpha", "Sent copy for notice alpha", deadline - timedelta(minutes=10)
    )
    wrong = original(
        delivered_source,
        "notice-beta",
        "Receipt for a different notice",
        deadline - timedelta(minutes=5),
    )
    late = original(
        delivered_source,
        "notice-alpha",
        "Late receipt for notice alpha",
        deadline + timedelta(minutes=5),
    )
    omit_delivery = True

    def assess(turn):
        context = turn.goal_assessment_context
        assert context.success_criteria == requirements
        originals = {
            json.loads(item.content)["description"]: item.handle
            for item in turn.context.visible_evidence
            if item.content.startswith('{"state": ')
        }
        published = originals["Sent copy for notice alpha"]
        choice = next(
            (
                originals[text]
                for text in (
                    "On-time receipt for notice alpha",
                    "Queued receipt for notice alpha",
                    "Late receipt for notice alpha",
                    "Receipt for a different notice",
                )
                if text in originals
            ),
            published,
        )
        basis = tuple(dict.fromkeys((published, choice)))
        detail = GoalGapAnswerDetails(
            brief=GoalGapBrief(
                title="Notice and recipient delivery",
                position="The cited originals are available.",
                basis_evidence=basis,
            ),
            achievement=GoalAchievementAssessment(
                status="achieved", rationale="Check the cited originals.", basis_evidence=basis
            ),
            conditions=tuple(
                GoalGapCondition(
                    label=criterion.key,
                    summary=criterion.statement,
                    status="satisfied",
                    completion_key=criterion.key,
                    completion_statement=criterion.statement,
                    basis_evidence=(handle,),
                )
                for criterion, handle in zip(requirements, (published, choice), strict=True)
                if not omit_delivery or criterion.key != "arrived"
            ),
        )
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(
                            text="The originals were assessed.",
                            factual=True,
                            citation_handles=basis,
                        ),
                    ),
                    coverage_statement="Current publisher and recipient originals.",
                    goal_gap=detail,
                ),
            )
        )

    monkeypatch.setattr(model, "deliberate", assess)
    stages = (
        ("omitted-obligation", (sent,)),
        ("another-recipient", (sent, wrong)),
        ("late", (sent, late)),
        ("queued", None),
    )
    for command, evidence in stages:
        if evidence is None:
            queued = original(
                delivered_source,
                "notice-alpha",
                "Queued receipt for notice alpha",
                deadline - timedelta(minutes=2),
                state="queued",
                revision=2,
            )
            evidence = (sent, queued)
        service.supply_pursuit_sources(
            p,
            pursuit.pursuit_id,
            command_id=command,
            evidence_ids=tuple(record.evidence_id for record in evidence),
        )
        assert advance_until(service, p, pursuit.pursuit_id, "close").phase == "close"
        held = service.advance_pursuit(p, pursuit.pursuit_id)
        assert (
            held.status == "needs_attention"
            and held.wait_reason == "goal_achievement_evidence_missing"
        )
        assert runtime.goal_gaps.read_goal(p, goal.goal_id).status == "active"
        same = read_assignment(service, p, pursuit.pursuit_id)
        assert {item.key for item in same.criteria} == {"published", "arrived"}
        assert (
            next(item for item in same.criteria if item.key == "arrived").assessment != "satisfied"
        )
        omit_delivery = False

    # Same provider resource, later arrival in the review channel. The event time is on time.
    on_time = original(
        delivered_source,
        "notice-alpha",
        "On-time receipt for notice alpha",
        deadline - timedelta(minutes=1),
        revision=3,
    )
    service.supply_pursuit_sources(
        p,
        pursuit.pursuit_id,
        command_id="eligible-on-time-receipt",
        evidence_ids=(sent.evidence_id, on_time.evidence_id),
    )
    assert advance_until(service, p, pursuit.pursuit_id, "close").phase == "close"
    final = service.advance_pursuit(p, pursuit.pursuit_id)
    assert final.status == "achieved"
    closed = runtime.goal_gaps.read_goal(p, goal.goal_id)
    assert closed.close_reason == "achieved" and closed.success_criteria == requirements
    assert frozenset(closed.operation_evidence_ids) == {sent.evidence_id, on_time.evidence_id}
    assert (
        read_assignment(service, p, pursuit.pursuit_id).assignment.assignment_id
        == pursuit.pursuit_id
    )
