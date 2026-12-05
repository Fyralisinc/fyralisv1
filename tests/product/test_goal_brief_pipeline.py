"""Actual HTTP/QA/Search/persistence/release with an injected semantic provider."""

from fyralis.answering import QuestionRequest
from fyralis.answering.goal_next_types import GoalNextResolveRequest
from fyralis.app.goal_briefs import GoalBriefRefreshRequest, refresh_goal_brief
from fyralis.app.goal_declarations import (
    GoalDeclarationGrant,
    GoalDeclarationService,
    ReviseGoalRequest,
)
from fyralis.app.goal_gap_http import GoalGapHttpApp
from fyralis.foundation import RunId
from fyralis.objects import ObjectKind
from fyralis.product.goals import ProductGoalService
from fyralis.retrieval import BootstrapMode, BootstrapRequest, ContextBundle, RetrievalBudget
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    GoalGapAnswerDetails,
    GoalGapBrief,
    SemanticTurnResponse,
)
from tests.goals.test_goal_next_core import next_core as next_core
from tests.product.test_goal_projections import invoke
from tests.retrieval.conftest import register_object


def test_selected_goal_original_support_is_delivered_when_keyword_bootstrap_misses_it(next_core):
    runtime, model, reader, goal, gaps, next_service = next_core
    retrieval = runtime.retrieval

    class MissingSupportBootstrap:
        def freeze_snapshot(self, *args, **kwargs):
            return retrieval.freeze_snapshot(*args, **kwargs)

        def bootstrap(self, tenant, principal, request):
            context = retrieval.bootstrap(tenant, principal, request)
            if not (request.question or "").startswith("Assess the selected pursuit"):
                return context
            # Reproduce optional recall exhausting the full budget in the failed live v6 run.
            if (
                "Selected pursuit (orientation, not independent Evidence)" in request.question
                and request.budget.max_characters > 256
            ):
                context = context.model_copy(
                    update={
                        "budget_report": context.budget_report.model_copy(
                            update={"consumed_characters": context.budget_report.max_characters}
                        ),
                    }
                )
            support = retrieval.hydrate_evidence(
                tenant, principal, context.snapshot, goal.supporting_evidence_ids
            )
            hidden = {item.handle for item in support.evidence}
            return context.model_copy(
                update={
                    "visible_evidence": tuple(
                        item for item in context.visible_evidence if item.handle not in hidden
                    ),
                    "evidence_candidates": tuple(
                        handle for handle in context.evidence_candidates if handle not in hidden
                    ),
                    "counterevidence_candidates": tuple(
                        handle
                        for handle in context.counterevidence_candidates
                        if handle not in hidden
                    ),
                }
            )

        def hydrate_evidence(self, *args):
            return retrieval.hydrate_evidence(*args)

    runtime.answering._bootstrapper = MissingSupportBootstrap()
    gaps._config = gaps._config.model_copy(update={"bootstrap_max_characters": 20_000})
    original = model.deliberate
    delivered = []

    def require_original_support(request):
        if request.allow_goal_gap:
            support = retrieval.hydrate_evidence(
                reader.tenant_id,
                reader,
                request.context.snapshot,
                goal.supporting_evidence_ids,
            )
            visible = {item.handle: item for item in request.context.visible_evidence}
            assert all(
                item.handle in visible and visible[item.handle].content == item.content
                for item in support.evidence
            )
            ContextBundle.model_validate_json(request.context.model_dump_json())
            delivered.append(True)
            if request.search_results:
                model.requests.append(request)
                source = visible[support.evidence[0].handle]
                return SemanticTurnResponse(
                    calls=(
                        AnswerCall(
                            segments=(
                                AnswerSegment(
                                    text=source.content,
                                    factual=True,
                                    citation_handles=(source.handle,),
                                ),
                            ),
                            coverage_statement="Selected original support was read.",
                            goal_gap=GoalGapAnswerDetails(
                                brief=GoalGapBrief(
                                    title="Launch Atlas",
                                    position=(
                                        "The original commitment is recorded; "
                                        "launch remains unconfirmed."
                                    ),
                                    basis_evidence=(source.handle,),
                                )
                            ),
                        ),
                    )
                )
        return original(request)

    model.deliberate = require_original_support
    host = GoalGapHttpApp(gaps, authenticate=lambda _: reader, next_service=next_service)
    command = {"command_id": "missing-support", "expected_goal_version_id": goal.version_id}
    native = refresh_goal_brief(
        gaps, next_service, reader, goal.goal_id, GoalBriefRefreshRequest(**command)
    )
    status, result = 200, native.model_dump(mode="json")
    assert status == 200 and result["refresh"]["status"] == "completed"
    assert result["next_status"] == "completed" and delivered
    used = len(model.requests)
    assert invoke(
        host, path=f"/goals/{goal.goal_id}/brief/refresh", method="POST", body=command
    ) == (status, result)
    assert len(model.requests) == used


def test_legacy_frozen_gap_question_keeps_its_original_source_acquisition(next_core, monkeypatch):
    runtime, model, reader, goal, gaps, _ = next_core

    def unexpected_hydration(*args):
        raise AssertionError("A legacy frozen question must retain its original inputs")

    monkeypatch.setattr(runtime.answering, "_goal_gap_sources", unexpected_hydration)
    legacy = gaps._config.model_copy(update={"goal_gap": True})
    assert not legacy.prompt_version.endswith(
        (":goal-gap-v6", ":goal-gap-v7", ":goal-gap-v8", ":goal-gap-v9")
    )
    result = runtime.answering.ask_with_receipt(
        QuestionRequest(
            tenant_id=reader.tenant_id,
            principal=reader,
            question_run_id=RunId("legacy-frozen-acquisition"),
            question="What is known about Atlas certificate readiness?",
            goal_id=goal.goal_id,
            config=legacy,
        )
    )
    assert result.answer.goal_gap.brief is not None
    assert len(model.requests) == 2


def test_known_goal_sources_stay_bounded_when_the_declared_budget_cannot_fit_them(next_core):
    runtime, _, reader, goal, gaps, _ = next_core
    config = gaps._config.model_copy(update={"bootstrap_max_characters": 256})
    request = QuestionRequest(
        tenant_id=reader.tenant_id,
        principal=reader,
        question_run_id=RunId("bounded-original-support"),
        question="Atlas readiness?",
        config=config,
    )
    context = runtime.retrieval.bootstrap(
        reader.tenant_id,
        reader,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=request.question_run_id,
            question=request.question,
            budget=RetrievalBudget(max_results=1, max_characters=256),
        ),
    )
    bounded = runtime.answering._selected_originals(request, context, goal)
    ContextBundle.model_validate_json(bounded.model_dump_json())
    assert bounded.budget_report.consumed_characters <= 256
    assert bounded.retrieval_coverage.truncated
    assert (
        "Selected Goal original support exceeds bootstrap budget"
        in bounded.retrieval_coverage.omissions
    )


def test_explicit_refresh_releases_generated_brief_and_next_and_replays(next_core, tmp_path):
    runtime, model, reader, goal, gaps, next_service = next_core
    host = GoalGapHttpApp(gaps, authenticate=lambda _: reader, next_service=next_service)
    path = f"/goals/{goal.goal_id}/brief/refresh"
    command = {"command_id": "brief-first", "expected_goal_version_id": goal.version_id}
    status, result = invoke(host, path=path, method="POST", body=command)
    assert status == 200 and result["refresh"]["status"] == "completed"
    assert result["next_status"] == "completed"
    assert len(model.requests) == 4
    _, gap = invoke(host, path=f"/goals/{goal.goal_id}/gap")
    assert gap["brief"]["title"] == "Launch Atlas"
    assert gap["brief"]["evidence_ids"]
    runtime.goal_graphs._reader_authorizer = lambda p, g: True
    product = ProductGoalService(
        retrieval=runtime.retrieval,
        goals=runtime.goals,
        gaps=gaps,
        goal_next=next_service,
        graph=runtime.goal_graphs,
        object_states=runtime.object_states,
        connect=runtime.connect,
        authorizer=lambda p, g: True,
    )
    focus = product.focus(reader, goal.goal_id, include_state=False)
    assert focus.gap.brief.title == gap["brief"]["title"]
    assert focus.latest_next.run_id == result["next_run_id"]
    (tmp_path / "generated-focus.json").write_text(focus.model_dump_json(indent=2))
    _, proposed = invoke(host, path=f"/goals/{goal.goal_id}/next/runs/{result['next_run_id']}")
    assert proposed["answer"]["goal_next"]["recommendation"]["type"] == "question"
    assert proposed["acceptance"] is None
    assert invoke(host, path=path, method="POST", body=command) == (status, result)
    assert len(model.requests) == 4
    gaps._reader_authorizer = lambda p, g: False
    assert invoke(host, path=f"/goals/{goal.goal_id}/gap")[0] == 403
    assert len(model.requests) == 4


def test_cut_off_brief_corrects_before_native_http_publication(next_core):
    _runtime, model, reader, goal, gaps, _next = next_core
    gaps._config = gaps._config.model_copy(update={"max_semantic_repairs": 1})
    original = model.deliberate
    corrections = []

    def correct_cut_off_position(request):
        response = original(request)
        if request.phase == "semantic_repair":
            assert request.repair_scope is not None
            assert any(
                issue.code == "goal_gap_brief_position_incomplete"
                for issue in request.repair_scope.issues
            )
            corrections.append(True)
        elif request.allow_goal_gap and request.search_results:
            call = response.calls[0]
            clipped = ("The certificate is still unissued and its delivery date is unknown " * 10)[
                :500
            ]
            brief = call.goal_gap.brief.model_copy(update={"position": clipped})
            # Preserve decoding of old saved metadata; admission of new v9 output is stricter.
            assert GoalGapBrief.model_validate(brief.model_dump()).position == clipped
            response = response.model_copy(
                update={
                    "calls": (
                        call.model_copy(
                            update={"goal_gap": call.goal_gap.model_copy(update={"brief": brief})}
                        ),
                    )
                }
            )
        return response

    model.deliberate = correct_cut_off_position
    host = GoalGapHttpApp(gaps, authenticate=lambda _: reader)
    path = f"/goals/{goal.goal_id}/brief/refresh"
    command = {"command_id": "complete-sentence", "expected_goal_version_id": goal.version_id}
    status, result = invoke(host, path=path, method="POST", body=command)
    assert status == 200 and result["refresh"]["status"] == "completed"
    assert corrections == [True]
    view = gaps.get(reader, goal.goal_id)
    assert view.current_gap.brief.position == "The certificate is unissued; timing remains unknown."
    used = len(model.requests)
    assert used == 3
    assert invoke(host, path=path, method="POST", body=command) == (status, result)
    assert len(model.requests) == used and view.goal == goal


def test_saved_failed_next_is_visible_without_releasing_its_proposal(next_core):
    runtime, model, reader, goal, gaps, next_service = next_core
    assessed = gaps.refresh(reader, goal.goal_id, "failed-next-gap")
    good = next_service.resolve(
        reader,
        goal.goal_id,
        GoalNextResolveRequest(
            command_id="earlier-completed-next",
            expected_goal_version_id=goal.version_id,
            expected_gap_assessment_id=assessed.assessment_id,
        ),
    )
    assert good.status == "completed"
    model.uncited_basis = True
    failed = next_service.resolve(
        reader,
        goal.goal_id,
        GoalNextResolveRequest(
            command_id="failed-next-visible",
            expected_goal_version_id=goal.version_id,
            expected_gap_assessment_id=assessed.assessment_id,
        ),
    )
    assert failed.status == "failed" and failed.answer is None
    runtime.goal_graphs._reader_authorizer = lambda p, g: True
    product = ProductGoalService(
        retrieval=runtime.retrieval,
        goals=runtime.goals,
        gaps=gaps,
        goal_next=next_service,
        graph=runtime.goal_graphs,
        object_states=runtime.object_states,
        connect=runtime.connect,
        authorizer=lambda p, g: True,
    )
    used = len(model.requests)
    work_sources = []
    original_workstreams = product._workstreams

    def retain_completed_work(principal, snapshot, selected, latest, *, graph):
        work_sources.append(latest.run_id if latest else None)
        return original_workstreams(principal, snapshot, selected, latest, graph=graph)

    product._workstreams = retain_completed_work
    focus = product.focus(reader, goal.goal_id, include_state=False)
    assert focus.latest_next is not None and focus.latest_next.run_id == failed.run_id
    assert focus.latest_next.status == "failed" and focus.latest_next.answer is None
    assert focus.workstreams == () and len(model.requests) == used
    assert work_sources == [good.run_id]
    assert focus.gap.assessment_id == assessed.assessment_id
    assert (
        product._latest_next(reader, goal.goal_id, focus.gap, completed_only=True).run_id
        == good.run_id
    )


def test_authority_and_expected_version_precede_inference(next_core):
    _, model, reader, goal, gaps, next_service = next_core
    host = GoalGapHttpApp(gaps, authenticate=lambda _: reader, next_service=next_service)
    path = f"/goals/{goal.goal_id}/brief/refresh"
    assert invoke(host, path=path, method="GET")[0] == 405
    assert (
        invoke(
            host,
            path=path,
            method="POST",
            body={"command_id": "stale", "expected_goal_version_id": "old"},
        )[0]
        == 409
    )
    gaps._authorizer = None
    command = {"command_id": "denied", "expected_goal_version_id": goal.version_id}
    assert invoke(host, path=path, method="POST", body=command)[0] == 403
    assert not model.requests
    assert invoke(host, path=path, method="POST", body={**command, "model_budget": 999})[0] == 400
    denied = GoalGapHttpApp(gaps, authenticate=lambda _: None, next_service=next_service)
    assert invoke(denied, path=path, method="POST", body=command)[0] == 401


def test_next_permission_failure_preserves_assessment_and_can_recover(next_core):
    _, model, reader, goal, gaps, next_service = next_core
    host = GoalGapHttpApp(gaps, authenticate=lambda _: reader, next_service=next_service)
    command = {"command_id": "partial", "expected_goal_version_id": goal.version_id}
    next_service._authorizer = None
    status, result = invoke(
        host, path=f"/goals/{goal.goal_id}/brief/refresh", method="POST", body=command
    )
    assert status == 200 and result["next_status"] == "not_authorized"
    assert gaps.get(reader, goal.goal_id).current_gap.brief is not None
    assert len(model.requests) == 2
    next_service._authorizer = lambda p, g: True
    status, completed = invoke(
        host, path=f"/goals/{goal.goal_id}/brief/refresh", method="POST", body=command
    )
    assert status == 200 and completed["next_status"] == "completed"
    assert len(model.requests) == 4


def test_revision_between_read_and_enqueue_requires_explicit_corrected_request(
    next_core,
    connection_factory,
    monkeypatch,
):
    runtime, model, reader, goal, gaps, next_service = next_core
    actor = register_object(
        runtime.objects, goal.tenant_id, "Founder", "founder", kind=ObjectKind.PERSON
    )
    declarations = GoalDeclarationService(
        connection_factory,
        authorizer=lambda p, owner: GoalDeclarationGrant(actor_object_id=actor.object_id),
    )
    original = gaps.refresh

    def revise_then_refresh(principal, goal_id, command_id, **kwargs):
        declarations.revise(
            principal,
            ReviseGoalRequest(
                command_id="intent-changed-before-enqueue",
                goal_id=goal_id,
                expected_version_id=goal.version_id,
                desired_state="Launch Atlas by October 15, 2026.",
            ),
        )
        return original(principal, goal_id, command_id, **kwargs)

    monkeypatch.setattr(gaps, "refresh", revise_then_refresh)
    host = GoalGapHttpApp(gaps, authenticate=lambda _: reader, next_service=next_service)
    path = f"/goals/{goal.goal_id}/brief/refresh"
    command = {"command_id": "old-intent", "expected_goal_version_id": goal.version_id}
    assert invoke(host, path=path, method="POST", body=command)[0] == 409
    assert not model.requests
    current = gaps.get(reader, goal.goal_id).goal
    assert current.version_id != goal.version_id
    monkeypatch.setattr(gaps, "refresh", original)
    status, result = invoke(
        host,
        path=path,
        method="POST",
        body={
            "command_id": "explicit-correction",
            "expected_goal_version_id": current.version_id,
        },
    )
    assert status == 200 and result["refresh"]["goal_version_id"] == current.version_id
    assert result["next_status"] == "completed" and len(model.requests) == 4
