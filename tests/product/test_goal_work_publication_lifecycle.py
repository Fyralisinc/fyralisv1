"""Publication must traverse its real consumers; all providers remain synthetic."""

import pytest

from tests.execution.test_goal_completion import goal_company as goal_company
from tests.goals.test_goal_clarifications import clarifications as clarifications
from tests.goals.test_goal_next_core import next_core as next_core
from tests.goals.test_goal_pursuit_assessment import open_inquiry_case as open_inquiry_case
from tests.retrieval.conftest import commit_evidence
from tests.support.goal_work_loop import install_world


@pytest.mark.parametrize("at_fence", [False, True])
def test_closure_checks_undelivered_relevant_changes(goal_company, tmp_path, monkeypatch, at_fence):
    from fyralis.evidence import RevisionCapability

    runtime, _, p, goal, service, initial, _, effects = install_world(goal_company, tmp_path)
    achieved = commit_evidence(
        runtime.evidence,
        p.tenant_id,
        source="mutable-measurement",
        item="measured",
        capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        order=1,
        content="Synthetic CRM original: conversion=26%; qualified population=100.",
    )
    service.supply_pursuit_sources(
        p, initial.pursuit_id, command_id="achievement", evidence_ids=(achieved.evidence_id,)
    )
    state = service.advance_pursuit(p, initial.pursuit_id)
    assert state.phase == "close", state.message
    changed = []

    def revise():
        changed.append(
            commit_evidence(
                runtime.evidence,
                p.tenant_id,
                source="mutable-measurement",
                item="measured",
                revision="r2",
                order=2,
                capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
                content="Synthetic CRM original: conversion=18%; qualified population=100.",
            )
        )

    if not at_fence:
        revise()
    # The event exists, but no worker has delivered it to the Gap generation.
    view = runtime.goal_gaps._store.get_view(p, goal.version_id)
    assert view.requested_generation == view.completed_generation
    from fyralis.app import goal_next_acceptance

    lock = goal_next_acceptance.lock_input_publishers

    def interleaved(*args):
        from concurrent.futures import ThreadPoolExecutor

        # Publish from an independent transaction while closure owns its connection.
        with ThreadPoolExecutor(max_workers=1) as publisher:
            publisher.submit(revise).result(timeout=10)
        return lock(*args)

    with monkeypatch.context() as race:
        if at_fence:
            race.setattr(goal_next_acceptance, "lock_input_publishers", interleaved)
        stopped = service.advance_pursuit(p, state.pursuit_id)
    assert stopped.status == "needs_attention" and stopped.failure.recovery == "replan"
    assert runtime.goal_gaps.read_goal(p, goal.goal_id).status == "active"
    assert effects.read_text() == "{}"
    service.replan_pursuit(
        p, state.pursuit_id, command_id="refresh-changed-source", expected_version=stopped.version
    )
    reassessed = service.advance_pursuit(p, state.pursuit_id)
    assert reassessed.status == "active" and reassessed.phase == "select", reassessed.message
    assert reassessed.required_source_ids == (changed[0].evidence_id,)


@pytest.mark.parametrize(
    "disposition", ["keep_open", "resolved", "rejected", "expired", "superseded"]
)
def test_saved_goal_receipts_survive_legitimate_inquiry_changes(
    open_inquiry_case, connection_factory, disposition
):
    from fyralis.answering import GoalNextResolveRequest, QuestionInputsChanged
    from fyralis.foundation import RunId
    from fyralis.semantic_loop.investigations import (
        InvestigationDecisionEffect,
        PostgresInvestigationStore,
    )
    from fyralis.semantic_loop.types import InvestigationDisposition, InvestigationDurability

    app, model, p, goal, gap, next_service, identifier, source = open_inquiry_case
    deliberate = model.deliberate

    def keep_open(turn):
        result = deliberate(turn)
        if turn.allow_goal_gap:
            answer = result.calls[0]
            result = result.model_copy(
                update={
                    "calls": (
                        answer.model_copy(
                            update={
                                "goal_gap": answer.goal_gap.model_copy(
                                    update={"answered_inquiries": ()}
                                )
                            }
                        ),
                    )
                }
            )
        return result

    model.deliberate = keep_open
    published = gap.refresh(p, goal.goal_id, "read-open-input")
    assessment = gap._store.get_assessment(p, published.assessment_id)
    issued = next_service.resolve(
        p,
        goal.goal_id,
        GoalNextResolveRequest(
            command_id="before-external-change",
            expected_goal_version_id=goal.version_id,
            expected_gap_assessment_id=published.assessment_id,
        ),
    )
    digest = assessment.released.model_dump_json()
    with connection_factory() as c:
        writer = c.execute(
            "SELECT created_by_run FROM semantic_runs.investigations WHERE investigation_id=%s",
            (identifier,),
        ).fetchone()[0]
    store = PostgresInvestigationStore(connection_factory)
    decision = disposition if disposition in {"resolved", "rejected"} else "keep_open"
    store.apply_effects(
        p.tenant_id,
        RunId(writer),
        (),
        (
            InvestigationDecisionEffect(
                effect_ordinal=97,
                investigation_id=identifier,
                disposition=InvestigationDisposition(decision),
                reason="Independent native inquiry update.",
                working_state="The external answer changed." if decision == "keep_open" else None,
                next_needed="Review the original again." if decision == "keep_open" else None,
                evidence_ids=(source.evidence_id,),
                matched_evidence_sequence=source.evidence_sequence,
                durability=InvestigationDurability.LOCAL_ONLY
                if disposition == "resolved"
                else None,
            ),
        ),
        max_open=32,
        inactivity_window=1 if disposition == "expired" else 100,
        principal=p,
        snapshot=assessment.released.answer.snapshot,
    )
    if disposition == "expired":
        from fyralis.semantic_loop import PostgresRunJournal
        from tests.semantic_loop.test_investigations import _run

        for index in range(2):
            trigger = commit_evidence(
                app.evidence,
                p.tenant_id,
                source="expiry",
                item=str(index),
                content="Independent later observation.",
            )
        context = _run(
            app.retrieval,
            PostgresRunJournal(connection_factory),
            p.tenant_id,
            p,
            trigger,
            "history-expiry",
        )
        store.activate(
            p.tenant_id,
            p,
            RunId("history-expiry"),
            (trigger.evidence_id,),
            evidence_cutoff_sequence=context.snapshot.evidence_cutoff_sequence,
            max_results=3,
            inactivity_window=1,
            snapshot=context.snapshot,
        )
        # Current activation deliberately preserves unresolved inquiries. Expiry is
        # a legacy stored state, so restore that historical row as a read control.
        with connection_factory() as c:
            c.execute(
                "UPDATE semantic_runs.investigations SET status='expired', "
                "closed_by_run=%s,closed_at=clock_timestamp(),close_reason='Legacy expiry' "
                "WHERE tenant_id=%s AND investigation_id=%s",
                (writer, str(p.tenant_id), identifier),
            )
    elif disposition == "superseded":
        from fyralis.semantic_loop import PostgresRunJournal
        from tests.semantic_loop.test_investigations import _open_effect, _run

        _run(
            app.retrieval,
            PostgresRunJournal(connection_factory),
            p.tenant_id,
            p,
            source,
            "history-supersession",
        )

        replacement = store.apply_effects(
            p.tenant_id,
            RunId("history-supersession"),
            (
                _open_effect(
                    question=(
                        "When will the certificate be issued, with an independently verified date?"
                    ),
                    seed_evidence_ids=(source.evidence_id,),
                    focus_object_ids=(goal.owner_object_id,),
                    resolution_need="Issuer confirmation with a definitive current date.",
                    effect_ordinal=96,
                    reviewed_investigation_ids=(identifier,),
                    novelty_reason="An explicit current canonical replacement.",
                ),
            ),
            (),
            max_open=32,
            inactivity_window=100,
            principal=p,
            snapshot=assessment.released.answer.snapshot,
        ).opened_investigation_ids[0]
        store.supersede(
            p.tenant_id,
            p,
            RunId(writer),
            identifier,
            replacement,
            "Use the current canonical inquiry.",
        )
    with connection_factory() as c:
        assert c.execute(
            "SELECT status FROM semantic_runs.investigations WHERE investigation_id=%s",
            (identifier,),
        ).fetchone() == ("open" if disposition == "keep_open" else disposition,)
    app.answering.reauthorize_saved(p, assessment.released)
    with pytest.raises(QuestionInputsChanged):
        gap.reauthorize_assessment(p, assessment, current=True)
    assert gap.get(p, goal.goal_id, include_connections=False).current_gap.freshness == "stale"
    assert published.assessment_id in {
        a.assessment_id for a in gap.history(p, goal.goal_id).assessments
    }
    assert next_service.read(p, goal.goal_id, issued.run_id).freshness == "historical"
    assert (
        gap._store.get_assessment(p, published.assessment_id).released.model_dump_json() == digest
    )


def test_exact_native_settlement_proof_is_required(open_inquiry_case, monkeypatch):
    from fyralis.answering import QuestionInputsChanged
    from fyralis.app.goal_gap_inquiries import settlement_effects

    app, _, p, goal, gap, _, _, _ = open_inquiry_case
    published = gap.refresh(p, goal.goal_id, "exact-settlement")
    assessment = gap._store.get_assessment(p, published.assessment_id)
    originals = app.evidence.get_many(p.tenant_id, assessment.released.receipt.evidence_ids, p)
    effects = settlement_effects(
        assessment.released,
        assessment.released.answer.goal_gap.answered_inquiries,
        originals,
        first_ordinal=1,
    )
    app.answering.reauthorize(p, assessment.released, committed_inquiry_effects=effects)
    for field, value in (("effect_ordinal", 99), ("reason", "Different settlement")):
        with pytest.raises(QuestionInputsChanged):
            app.answering.reauthorize(
                p,
                assessment.released,
                committed_inquiry_effects=(effects[0].model_copy(update={field: value}),),
            )
    from fyralis.app import goal_gaps
    from fyralis.app.goal_gap_inquiries import GapInquiryAdmission

    with monkeypatch.context() as missing:
        missing.setattr(
            goal_gaps,
            "read_inquiry_admission",
            lambda *_: GapInquiryAdmission(
                status="rejected", rejection_code="inquiry_admission_rejected"
            ),
        )
        with pytest.raises(QuestionInputsChanged):
            gap.reauthorize_assessment(p, assessment, current=True)


def test_next_commit_ack_reuses_released_identity(goal_company, tmp_path, monkeypatch):
    from tests.support.goal_work_loop import advance_until

    runtime, _, p, _goal, service, initial, model, effects = install_world(goal_company, tmp_path)
    state = advance_until(service, p, initial.pursuit_id, "select")
    resolve = runtime.goal_next.resolve
    committed = []

    def lose_ack(*args, **kwargs):
        result = resolve(*args, **kwargs)
        committed.append(result)
        raise RuntimeError("Lost response after durable Next publication")

    with monkeypatch.context() as fault:
        fault.setattr(runtime.goal_next, "resolve", lose_ack)
        stopped = service.advance_pursuit(p, state.pursuit_id)
    assert stopped.status == "needs_attention" and len(committed) == 1
    before = stopped.allowance, len(model.requests), effects.read_bytes()
    service.control_pursuit(
        p,
        state.pursuit_id,
        command_id="resume-committed-next",
        expected_version=stopped.version,
        kind="resume",
    )
    current = service.advance_pursuit(p, state.pursuit_id)
    assert current.status == "active" and current.phase == "handoff", current.message
    assert current.next_run_id == committed[0].run_id and current.allowance == before[0]
    assert (len(model.requests), effects.read_bytes()) == before[1:]


def test_goal_loop_settles_inquiry_and_completes_after_unsuccessful_work(
    connection_factory, tmp_path, tenant, instant, monkeypatch
):
    from scripts.goal_work_trial import run_trial
    from tests.support import goal_work_requester as case
    from tests.support.goal_work_loop import seed_published_inquiry

    env = case.install(connection_factory, tmp_path / "company", tenant, instant, requester=False)
    runtime, _host, p, goal, service, initial, world, *_ = env
    model = service.proposer
    deliberate = model.deliberate
    decide = model.next
    history_checks = []

    def verify_only_completion(context):
        decision = decide(context)
        if decision.kind == "complete":
            decision = type(decision).model_validate_json(
                decision.model_copy(
                    update={
                        "evidence_commands": tuple(
                            r.command_id
                            for r in context.frame.results
                            if r.status == "completed" and r.tool == case.VERIFY
                        )
                    }
                ).model_dump_json()
            )
        return decision

    monkeypatch.setattr(model, "next", verify_only_completion)

    def require_both_approval_chains(turn):
        import json

        from fyralis.semantic_loop.goal_assessment import GoalAchievementAssessment
        from fyralis.semantic_loop.types import AnswerSegment

        response = deliberate(turn)
        if (
            response.calls[0].goal_gap is not None
            and world.config()["enterprise_queue"] == "copper"
        ):
            originals = {}
            handles = []
            for evidence in turn.context.visible_evidence:
                if not evidence.content.startswith("{"):
                    continue
                value = json.loads(evidence.content)
                if value.get("kind") == "native_goal_action_approval":
                    originals[value["action"]["command_id"]] = (value, evidence.handle)
            writes = {}
            for evidence in turn.context.visible_evidence:
                if not evidence.content.startswith("{"):
                    continue
                value = json.loads(evidence.content)
                result = value.get("result", {})
                if result.get("tool", {}).get("tool_id") == case.UPDATE.tool_id:
                    approval, handle = originals[result["command_id"]]
                    assert approval["approved_by"] == str(env[7].object_id)
                    assert approval["work_id"] == value["work_id"]
                    assert approval["action"]["tool"] == result["tool"]
                    arguments = json.loads(approval["action"]["arguments_json"])
                    writes[arguments["enterprise_queue"]] = result["command_id"]
                    handles.extend((handle, evidence.handle))
            assert set(writes) == {"blue", "copper"}, writes
            assert len(set(writes.values())) == 2
            history_checks.append(tuple(writes.values()))
            answer = response.calls[0]
            achievement = GoalAchievementAssessment(
                status="achieved",
                rationale="Independent cohort passes; both configuration writes have exact native approval chains.",
                basis_evidence=(*answer.goal_gap.achievement.basis_evidence, *handles),
            )
            answer = answer.model_copy(
                update={
                    "segments": (
                        *answer.segments,
                        AnswerSegment(
                            text="Exact native Bob approvals bind both completed blue and copper configuration writes.",
                            factual=True,
                            citation_handles=tuple(handles),
                        ),
                    ),
                    "goal_gap": answer.goal_gap.model_copy(update={"achievement": achievement}),
                }
            )
            response = type(response).model_validate_json(
                response.model_copy(update={"calls": (answer,)}).model_dump_json()
            )
        return response

    monkeypatch.setattr(model, "deliberate", require_both_approval_chains)
    identifier = seed_published_inquiry(runtime, p, goal, model, coordinator=service)
    refresh = runtime.goal_gaps.refresh
    committed = []

    def lose_ack(*args, **kwargs):
        status = refresh(*args, **kwargs)
        committed.append(status)
        raise RuntimeError("Lost response after committed Gap and inquiry publication")

    with monkeypatch.context() as fault:
        fault.setattr(runtime.goal_gaps, "refresh", lose_ack)
        stopped = service.advance_pursuit(p, initial.pursuit_id)
    assert stopped.status == "needs_attention" and len(committed) == 1
    contacts = len(model.requests)
    service.control_pursuit(
        p,
        initial.pursuit_id,
        command_id="resume-published-gap",
        expected_version=stopped.version,
        kind="resume",
    )
    replayed = service.advance_pursuit(p, initial.pursuit_id)
    assert replayed.phase == "select" and replayed.status == "active", replayed.message
    assert len(model.requests) == contacts and replayed.assessment_id == committed[0].assessment_id
    assert (
        runtime.goal_gaps.get(p, goal.goal_id, include_connections=False).current_gap.freshness
        == "current"
    )
    with connection_factory() as c:
        assert c.execute(
            "SELECT status FROM semantic_runs.investigations WHERE investigation_id=%s",
            (identifier,),
        ).fetchone() == ("resolved",)
    result = run_trial(env, tmp_path / "trial", write_tool=case.UPDATE)
    assert result["metrics"] == [18, 18, 0] and result["approvals"] == 2 and result["cold_read"]
    assert service.read_pursuit(p, initial.pursuit_id).status == "achieved"
    assert world.measure() == (0, 100) and not world.config()["handover_ready"]
    assert history_checks
    frames = _host.work.list(p, goal_id=goal.goal_id)["items"]
    assert len(frames) == 2
    for frame in frames:
        writes = {
            r["command_id"] for r in frame["results"] if r["tool"]["tool_id"] == case.UPDATE.tool_id
        }
        assert writes and writes.isdisjoint(frame["completion_commands"])


def test_new_required_original_blocks_old_achievement_closure(goal_company, tmp_path):
    runtime, _, p, goal, service, initial, _, effects = install_world(goal_company, tmp_path)
    later = commit_evidence(
        runtime.evidence,
        p.tenant_id,
        source="synthetic-crm",
        item="later-required",
        content="Independent mandatory original: conversion remains 18%; population=100.",
    )
    achieved = commit_evidence(
        runtime.evidence,
        p.tenant_id,
        source="synthetic-crm",
        item="achieved",
        content="Synthetic CRM original: conversion=26%; qualified population=100.",
    )
    service.supply_pursuit_sources(
        p, initial.pursuit_id, command_id="achieved-original", evidence_ids=(achieved.evidence_id,)
    )
    state = service.advance_pursuit(p, initial.pursuit_id)
    assert state.phase == "close" and state.status == "active", state.message
    # Already stored: coverage/ingestion changes cannot substitute for this check.
    service.supply_pursuit_sources(
        p, state.pursuit_id, command_id="late-original", evidence_ids=(later.evidence_id,)
    )
    stopped = service.advance_pursuit(p, state.pursuit_id)
    assert stopped.status == "needs_attention", stopped
    assert stopped.failure.recovery == "replan"
    assert runtime.goal_gaps.read_goal(p, goal.goal_id).status == "active"
    assert effects.read_text() == "{}"
    service.supply_pursuit_sources(
        p,
        state.pursuit_id,
        command_id="corrected-current-original",
        evidence_ids=(achieved.evidence_id,),
    )
    replanned = service.replan_pursuit(
        p,
        stopped.pursuit_id,
        command_id="explicit-reassessment",
        expected_version=service.read_pursuit(p, stopped.pursuit_id).version,
    )
    assert replanned.phase == "reassess"
    assessed = service.advance_pursuit(p, replanned.pursuit_id)
    assert assessed.phase == "close" and assessed.assessment_id != state.assessment_id
    assert service.advance_pursuit(p, assessed.pursuit_id).status == "achieved"


def test_gap_publication_fences_interleaved_inquiry_changes(
    open_inquiry_case, connection_factory, monkeypatch
):
    from fyralis.answering import QuestionAnsweringError
    from fyralis.app.goal_gap_worker import GoalGapChangeRouter
    from fyralis.foundation import RunId
    from fyralis.semantic_loop.investigations import (
        InvestigationDecisionEffect,
        PostgresInvestigationStore,
    )
    from fyralis.semantic_loop.types import InvestigationDisposition

    _app, _, p, goal, gap, _, identifier, source = open_inquiry_case
    deliver = GoalGapChangeRouter.deliver
    injected = []

    def external_progress(self, *args, **kwargs):
        result = deliver(self, *args, **kwargs)
        if not injected:
            injected.append(True)
            with connection_factory() as c:
                writer = c.execute(
                    "SELECT created_by_run FROM semantic_runs.investigations "
                    "WHERE investigation_id=%s",
                    (identifier,),
                ).fetchone()[0]
            snapshot = gap._store.get_by_command(
                p, "external:racing-answer"
            ).frozen_request.question_request.snapshot
            PostgresInvestigationStore(connection_factory).apply_effects(
                p.tenant_id,
                RunId(writer),
                (),
                (
                    InvestigationDecisionEffect(
                        effect_ordinal=99,
                        investigation_id=identifier,
                        disposition=InvestigationDisposition.KEEP_OPEN,
                        reason="External progress",
                        working_state="Independent correction arrived.",
                        next_needed="Review that correction.",
                        evidence_ids=(source.evidence_id,),
                        matched_evidence_sequence=source.evidence_sequence,
                    ),
                ),
                max_open=32,
                inactivity_window=100,
                principal=p,
                snapshot=snapshot,
            )
        return result

    with monkeypatch.context() as race:
        race.setattr(GoalGapChangeRouter, "deliver", external_progress)
        with pytest.raises(QuestionAnsweringError):
            gap.refresh(p, goal.goal_id, "racing-answer")
    with connection_factory() as c:
        assert c.execute(
            "SELECT status,working_state FROM semantic_runs.investigations "
            "WHERE investigation_id=%s",
            (identifier,),
        ).fetchone() == ("open", "Independent correction arrived.")
    corrected = gap.refresh(p, goal.goal_id, "corrected-after-external-progress")
    assert corrected.status == "completed"
    assert gap.get(p, goal.goal_id, include_connections=False).current_gap.freshness == "current"


def test_current_question_projection_and_reply_use_canonical_state(
    clarifications, connection_factory
):
    from fyralis.app.goal_clarifications import GoalClarificationConflict
    from fyralis.foundation import RunId
    from fyralis.semantic_loop.investigations import (
        InvestigationDecisionEffect,
        PostgresInvestigationStore,
    )
    from fyralis.semantic_loop.types import InvestigationDisposition, InvestigationDurability

    app, provider, p, goal, assessment, service, request = clarifications(inquiry=True)
    first = service.submit(p, request)
    identifier = request.question_id
    original = app.evidence.get(p.tenant_id, assessment.released.receipt.evidence_ids[0], p)
    PostgresInvestigationStore(connection_factory).apply_effects(
        p.tenant_id,
        RunId(assessment.question_run_id),
        (),
        (
            InvestigationDecisionEffect(
                effect_ordinal=98,
                investigation_id=identifier,
                disposition=InvestigationDisposition.RESOLVED,
                reason="The question is resolved.",
                evidence_ids=(original.evidence_id,),
                matched_evidence_sequence=original.evidence_sequence,
                durability=InvestigationDurability.LOCAL_ONLY,
            ),
        ),
        max_open=32,
        inactivity_window=100,
        principal=p,
        snapshot=assessment.released.answer.snapshot,
    )
    # No delivery/refresh: issuance alone cannot advertise an active question.
    from fyralis.answering import PostgresGoalGapStore
    from fyralis.app.goal_gaps import GoalGapService
    from fyralis_evaluation.goals.gap_cases import gap_config

    gaps = GoalGapService(
        connection_factory,
        answering=app.answering,
        retrieval=app.retrieval,
        goals=app.goals,
        store=PostgresGoalGapStore(connection_factory),
        config=gap_config(),
        authorizer=lambda *_: True,
    )
    assert identifier not in {
        q.investigation_id
        for q in gaps.get(
            p, goal.goal_id, include_connections=False
        ).current_gap.supporting_questions
    }
    with pytest.raises(GoalClarificationConflict):
        service.submit(p, request.model_copy(update={"command_id": "fresh-reply-after-resolution"}))
    calls = provider.calls
    replay = service.submit(p, request)
    assert replay.replayed and replay.evidence_id == first.evidence_id and provider.calls == calls
