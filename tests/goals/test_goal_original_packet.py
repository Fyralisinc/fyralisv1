"""The same bounded mandatory originals traverse Gap, Next and Outcome."""

import pytest

from fyralis.app.goal_feedback import _original_packet_config
from fyralis.semantic_loop import SemanticExecutionConfig
from tests.goals.test_goal_outcome_service import outcomes as outcomes


@pytest.mark.parametrize(
    "bootstrap,search,rounds",
    [
        (20_000, 20_000, 0),
        (20_000, 20_000, 1),
        (20_000, 20_000, 2),
        (100_000, 20_000, 1),
        (99_999, 20_000, 2),
        (20_000, 256, 1),
        (20_000, 257, 1),
        (256, 256, 0),
        (256, 256, 2),
        (256, 100_000, 4),
    ],
)
def test_original_allocation_preserves_total_and_typed_limits(bootstrap, search, rounds):
    base = SemanticExecutionConfig(
        bootstrap_max_characters=bootstrap,
        search_max_characters=search,
        max_search_rounds=rounds,
        provider_id="preserved",
    )
    result = _original_packet_config(base, search_rounds=rounds)
    assert (
        result.bootstrap_max_characters + rounds * result.search_max_characters
        <= bootstrap + rounds * search
    )
    assert result.bootstrap_max_characters >= bootstrap and result.search_max_characters <= search
    assert result.provider_id == base.provider_id and result.model_version == base.model_version
    assert SemanticExecutionConfig.model_validate_json(result.model_dump_json()) == result
    if rounds == 0:
        assert result == base
    if (bootstrap, search, rounds) == (20_000, 20_000, 1):
        assert (result.bootstrap_max_characters, result.search_max_characters) == (30_000, 10_000)


@pytest.mark.parametrize("rounds", [0, 1, 2])
def test_phase_search_reduction_does_not_discard_original_input_capacity(rounds):
    base = SemanticExecutionConfig(
        bootstrap_max_characters=20_000, search_max_characters=20_000, max_search_rounds=2
    )
    result = _original_packet_config(base, search_rounds=rounds)
    assert result.max_search_rounds == rounds
    assert result.bootstrap_max_characters + rounds * result.search_max_characters == 60_000
    assert result.search_max_characters <= base.search_max_characters
    assert SemanticExecutionConfig.model_validate_json(result.model_dump_json()) == result


@pytest.mark.parametrize("extra_originals,search_rounds", [(0, 1), (11, 1), (30, 1), (0, 0)])
def test_large_required_packet_corrects_legacy_next_and_outcome_without_more_allowance(
    outcomes, monkeypatch, extra_originals, search_rounds, body_size=None, source_search=20_000
):
    from fyralis.answering import GoalNextAcceptRequest, GoalNextResolveRequest
    from fyralis.answering.goal_outcome_types import GoalOutcomeEvaluateRequest
    from fyralis.app import goal_next as next_module
    from fyralis.app import goal_outcomes as outcome_module
    from fyralis.semantic_loop import AnswerSegment
    from fyralis.semantic_loop.goal_assessment import (
        GoalAchievementAssessment,
        GoalAssessmentContext,
        GoalAssessmentSource,
    )
    from tests.retrieval.conftest import commit_evidence

    app, model, reader, goal, *_ = outcomes
    base_characters = 60_000 if extra_originals == 30 else 20_000
    large = extra_originals == 0 and search_rounds == 1
    config = SemanticExecutionConfig.model_validate(
        app.config.model_dump()
        | {
            "bootstrap_max_characters": base_characters,
            "max_search_rounds": search_rounds,
            "search_max_characters": source_search,
        }
    )
    for service in (app.goal_gaps, app.goal_next, app.goal_outcomes):
        service._config = config
    goal = app.goal_gaps.get(reader, goal.goal_id).goal
    body = "Atlas enterprise review: execution complete; conversion remains 18 percent. " + "x" * (
        body_size if body_size is not None else 22_000 if large else 100
    )
    original = commit_evidence(
        app.evidence, reader.tenant_id, source="mandatory-packet", item="full", content=body
    )
    extras = tuple(
        commit_evidence(
            app.evidence,
            reader.tenant_id,
            source="mandatory-packet",
            item=f"extra-{i}",
            content=f"Additional authorized original {i}: the result remains unchanged.",
        )
        for i in range(extra_originals)
    )
    step_extras = tuple(
        commit_evidence(
            app.evidence,
            reader.tenant_id,
            source="additional-step",
            item=str(i),
            content=f"Uniquestepref material original {i}: preserve this exact instruction.",
        )
        for i in range(8 if extra_originals == 30 else 0)
    )
    intent = tuple(dict.fromkeys((*goal.operation_evidence_ids, *goal.supporting_evidence_ids)))
    context = GoalAssessmentContext(
        pursuit_id="native-packet-fixture",
        goal_id=goal.goal_id,
        goal_version=goal.version_id,
        sources=(
            *(GoalAssessmentSource(evidence_id=e, role="goal_intent") for e in intent),
            GoalAssessmentSource(evidence_id=original.evidence_id, role="observation"),
            *(GoalAssessmentSource(evidence_id=e.evidence_id, role="observation") for e in extras),
        ),
    )
    app.goal_gaps.assessment_context_reader = lambda *args: context
    model.search_initially = bool(search_rounds)
    deliberate = model.deliberate
    delivered = []

    def verified(turn):
        source = next(
            e
            for e in turn.context.visible_evidence
            if e.source_locator == original.candidate.source_locator
        )
        assert source.content == body
        visible = {e.source_locator: e.content for e in turn.context.visible_evidence}
        assert all(visible.get(e.candidate.source_locator) == e.candidate.content for e in extras)
        assert turn.context.budget_report.max_results >= len(context.required_evidence_ids)
        phase = (
            "next" if turn.goal_next_context else "outcome" if turn.goal_outcome_context else "gap"
        )
        rounds = search_rounds if phase == "gap" else min(search_rounds, 1)
        budget = turn.context.budget_report
        assert budget.consumed_characters <= budget.max_characters
        assert (
            base_characters
            <= budget.max_characters
            <= base_characters + search_rounds * source_search
        )
        assert turn.remaining_search_rounds == max(0, rounds - len(turn.search_results))
        delivered.append(phase)
        if phase == "next" and step_extras and not turn.search_results:
            from fyralis.semantic_loop import SearchCall, SemanticTurnResponse

            model.requests.append(turn)
            return SemanticTurnResponse(calls=(SearchCall(questions=("Uniquestepref",)),))
        response = deliberate(turn)
        answer = response.calls[0]
        if phase == "next" and step_extras:
            found = {
                e.source_locator: e
                for result in turn.search_results
                for e in result.results.visible_evidence
            }
            basis = tuple(found[e.candidate.source_locator].handle for e in step_extras)
            answer = answer.model_copy(
                update={
                    "goal_next": answer.goal_next.model_copy(
                        update={
                            "recommendation": answer.goal_next.recommendation.model_copy(
                                update={"basis_evidence": basis}
                            )
                        }
                    ),
                    "segments": tuple(
                        AnswerSegment(
                            text=e.candidate.content,
                            factual=True,
                            citation_handles=(found[e.candidate.source_locator].handle,),
                        )
                        for e in step_extras
                    ),
                }
            )
            response = type(response).model_validate_json(
                response.model_copy(update={"calls": (answer,)}).model_dump_json()
            )
        if getattr(answer, "goal_gap", None) is not None:
            achievement = GoalAchievementAssessment(
                status="not_achieved",
                rationale="The supplied original still reports 18 percent conversion.",
                basis_evidence=(source.handle,),
            )
            answer = answer.model_copy(
                update={
                    "segments": (
                        *answer.segments,
                        AnswerSegment(
                            text="The supplied original reports 18 percent conversion.",
                            factual=True,
                            citation_handles=(source.handle,),
                        ),
                    ),
                    "goal_gap": answer.goal_gap.model_copy(update={"achievement": achievement}),
                }
            )
            response = type(response).model_validate_json(
                response.model_copy(update={"calls": (answer,)}).model_dump_json()
            )
        return response

    monkeypatch.setattr(model, "deliberate", verified)
    gap = app.goal_gaps.refresh(reader, goal.goal_id, "large-required-gap")
    assert gap.status == "completed"
    from scripts.goal_work_trial import preflight_question

    assessment = app.goal_gaps._store.get_assessment(reader, gap.assessment_id)
    before = len(model.requests)
    prepared = preflight_question(app.answering, assessment.released.receipt.request)
    assert len(model.requests) == before
    assert {e.source_locator for e in prepared.context.visible_evidence} >= {
        e.candidate.source_locator for e in (original, *extras)
    }
    assert app.goal_gaps._store.get_assessment(reader, gap.assessment_id) == assessment
    command = GoalNextResolveRequest(
        command_id="legacy-small-next",
        expected_goal_version_id=goal.version_id,
        expected_gap_assessment_id=gap.assessment_id,
    )
    if large:
        with monkeypatch.context() as legacy:
            legacy.setattr(next_module, "_original_packet_config", lambda config, **kwargs: config)
            proposal = app.goal_next.resolve(reader, goal.goal_id, command)
    else:
        proposal = app.goal_next.resolve(
            reader, goal.goal_id, command.model_copy(update={"command_id": "corrected-large-next"})
        )
    assert proposal.status == "completed"
    if step_extras:
        from types import SimpleNamespace

        from fyralis.app.goal_pursuit import GoalPursuitCoordinator
        from fyralis.providers.workflow_authoring import (
            WorkflowAuthoringRequest,
            WorkflowTeachingExample,
        )

        coordinator = GoalPursuitCoordinator()
        coordinator.runtime = app
        originals = coordinator.step_originals(reader, proposal.run_id)
        assert len(originals) == 39
        inputs = coordinator.intervention_original_inputs(
            reader, SimpleNamespace(next_run_id=proposal.run_id), originals
        )
        assert len(inputs) == 39 and {i.reference for i in inputs} == {
            str(e.evidence_id) for e in originals
        }
        authored = WorkflowAuthoringRequest(
            draft_id="native-source-envelope",
            provider_object_id=str(goal.owner_object_id),
            instruction=proposal.answer.goal_next.recommendation.statement,
            examples=tuple(
                WorkflowTeachingExample(
                    reference=str(e.evidence_id),
                    content=e.candidate.content,
                    description="Exact issued original",
                )
                for e in originals
            ),
            tools=(),
        )
        assert {e.reference: e.content for e in authored.examples} == {
            str(e.evidence_id): e.candidate.content for e in originals
        }
    accepted = app.goal_next.accept(
        reader,
        goal.goal_id,
        proposal.run_id,
        GoalNextAcceptRequest(
            command_id="accept-large-next",
            expected_goal_version_id=goal.version_id,
            expected_gap_assessment_id=gap.assessment_id,
            proposal_digest=proposal.proposal_digest,
        ),
    )
    eid = accepted.acceptance.expectation_id
    assert eid
    evaluate = GoalOutcomeEvaluateRequest(
        command_id="legacy-small-outcome",
        expected_assessment_id=None,
        source_evidence_ids=context.required_evidence_ids,
    )
    if large:
        with monkeypatch.context() as legacy:
            legacy.setattr(
                outcome_module, "_original_packet_config", lambda config, **kwargs: config
            )
            result = app.goal_outcomes.evaluate(reader, goal.goal_id, eid, evaluate)
    else:
        result = app.goal_outcomes.evaluate(
            reader,
            goal.goal_id,
            eid,
            evaluate.model_copy(update={"command_id": "corrected-large-outcome"}),
        )
    assert result.status == "completed"
    assert set(delivered) == {"gap", "next", "outcome"}


def test_shared_capacity_survives_gap_next_outcome_and_replay(outcomes, monkeypatch):
    test_large_required_packet_corrects_legacy_next_and_outcome_without_more_allowance(
        outcomes, monkeypatch, 0, 1, body_size=32_000
    )


def test_phase_reduction_delivers_large_original_through_gap_next_outcome(outcomes, monkeypatch):
    test_large_required_packet_corrects_legacy_next_and_outcome_without_more_allowance(
        outcomes, monkeypatch, 0, 2, body_size=50_000
    )


@pytest.mark.parametrize("revoked", [False, True])
def test_observation_selection_preserves_effects_cited_facts_and_latest_reads(revoked):
    import json
    from types import SimpleNamespace as S

    from fyralis.app.goal_pursuit import GoalPursuitCoordinator
    from fyralis.tools import ToolRef

    read = ToolRef(tool_id="read", version=1)
    write = ToolRef(tool_id="write", version=1)
    rows = {}

    def result(key, work, tool):
        rows[key] = S(
            candidate=S(
                source_instance_id="goal-work-results:" + work,
                content=json.dumps(
                    {
                        "work_id": work,
                        "goal_step": {"assessment_id": "before-" + work},
                        "result": {"tool": tool.model_dump(mode="json")},
                    }
                ),
            )
        )

    result("old-read", "first", read)
    result("cited-read", "first", read)
    result("old-write", "first", write)
    rows["approval"] = S(
        candidate=S(
            source_instance_id="goal-work-results:first",
            content=json.dumps({"work_id": "first", "kind": "native_goal_action_approval"}),
        )
    )
    result("unknown-effect", "first", ToolRef(tool_id="removed", version=1))
    result("latest-read-one", "last", read)
    result("latest-read-two", "last", read)
    rows["owner-choice"] = S(
        candidate=S(
            source_instance_id="fyralis:goal-pursuit-receipts:one",
            content=json.dumps({"kind": "native_goal_decision"}),
        )
    )
    originals = tuple(rows)
    state = S(observation_ids=originals, assessment_id="prior")
    prior = S(released=S(answer=S(segments=(S(citations=(S(evidence_id="cited-read"),)),))))

    def frozen_baseline(p, identifier):
        assert identifier == "before-last"
        return prior

    service = GoalPursuitCoordinator()
    service.host = S(bindings=(S(ref=read, effect="read"), S(ref=write, effect="write")))
    service.runtime = S(
        goal_gaps=S(_store=S(get_assessment=frozen_baseline)),
        evidence=S(get=lambda tenant, key, p: None if revoked and key == "old-read" else rows[key]),
    )
    principal = S(tenant_id="synthetic")
    if revoked:
        with pytest.raises(PermissionError, match="inaccessible"):
            service._observation_context_ids(principal, state)
    else:
        selected = (
            "cited-read",
            "old-write",
            "approval",
            "unknown-effect",
            "latest-read-one",
            "latest-read-two",
            "owner-choice",
        )
        assert service._observation_context_ids(principal, state) == selected
        state.assessment_id = "newly-published-assessment"
        assert service._observation_context_ids(principal, state) == selected
    assert state.observation_ids == originals


@pytest.mark.parametrize(
    "characters,completes,rounds",
    [
        pytest.param(32_000, True, 1, id="32000-True"),
        pytest.param(50_000, False, 1, id="50000-False"),
        pytest.param(32_000, False, 0, id="no-search-capacity"),
        pytest.param(50_000, True, 3, id="shared-three-rounds"),
    ],
)
def test_required_original_uses_shared_capacity_before_model_contact(
    outcomes, characters, completes, rounds
):
    from fyralis.answering import QuestionRequest
    from fyralis.answering.errors import QuestionNotAnswered
    from fyralis.foundation import RunId
    from scripts.goal_work_trial import preflight_question
    from tests.retrieval.conftest import commit_evidence

    app, model, reader, goal, *_ = outcomes
    original = commit_evidence(
        app.evidence,
        reader.tenant_id,
        source="required-capacity",
        item="full",
        content="Exact mandatory source: " + "x" * characters,
    )
    config = SemanticExecutionConfig(
        product_question=True,
        bootstrap_max_characters=30_000,
        max_search_rounds=rounds,
        search_max_characters=10_000,
    )
    request = QuestionRequest(
        tenant_id=reader.tenant_id,
        principal=reader,
        goal_id=goal.goal_id,
        question_run_id=RunId("shared-required-capacity"),
        question="Read the exact source.",
        context_evidence_ids=(original.evidence_id,),
        required_evidence_ids=(original.evidence_id,),
        config=config,
    )
    before = len(model.requests)
    if not completes:
        with pytest.raises(QuestionNotAnswered, match=r"capacity|exceed"):
            preflight_question(app.answering, request)
    else:
        prepared = preflight_question(app.answering, request)
        source = next(
            e
            for e in prepared.context.visible_evidence
            if e.source_locator == original.candidate.source_locator
        )
        assert source.content == original.candidate.content
        effective = prepared.config
        assert 30_000 < effective.bootstrap_max_characters <= 30_000 + rounds * 9_744
        assert 256 <= effective.search_max_characters < 10_000
        assert (
            effective.bootstrap_max_characters + rounds * effective.search_max_characters
            <= 30_000 + rounds * 10_000
        )
        assert prepared.context.budget_report.max_characters == effective.bootstrap_max_characters
        assert type(prepared).model_validate_json(prepared.model_dump_json()) == prepared
    assert len(model.requests) == before


def test_pooled_capacity_delivers_more_than_one_retrieval_page(outcomes, monkeypatch):
    test_large_required_packet_corrects_legacy_next_and_outcome_without_more_allowance(
        outcomes, monkeypatch, 0, 2, body_size=120_000, source_search=100_000
    )


def test_pooled_config_preserves_the_previous_maximum_total():
    from pydantic import ValidationError

    maximum = SemanticExecutionConfig(
        bootstrap_max_characters=100_000, search_max_characters=100_000, max_search_rounds=4
    )
    pooled = _original_packet_config(maximum, search_rounds=0)
    assert pooled.bootstrap_max_characters == 500_000
    assert SemanticExecutionConfig.model_validate_json(pooled.model_dump_json()) == pooled
    with pytest.raises(ValidationError):
        SemanticExecutionConfig(
            bootstrap_max_characters=100_001, search_max_characters=100_000, max_search_rounds=4
        )
