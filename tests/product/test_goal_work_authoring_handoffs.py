"""Goal authoring carries rejected programs and exact reusable execution contracts."""

import json

import pytest

from fyralis.execution.workflow_authoring import WorkflowDraft
from fyralis.providers.workflow_authoring import WorkflowAuthoringProposal
from fyralis.semantic_loop import GoalNextAnswer
from fyralis.tools import canonical_json
from tests.execution.test_goal_completion import goal_company as goal_company
from tests.support.goal_work_loop import advance_until, install_world


@pytest.mark.parametrize("delivers_original", [False, True])
def test_pursuit_gap_search_continues_only_with_new_originals(
    goal_company, tmp_path, monkeypatch, delivers_original
):
    from fyralis.semantic_loop import AbstainCall, SearchCall, SemanticTurnResponse
    from fyralis.semantic_loop.types import SemanticPhase, SemanticToolName
    from tests.product.test_goal_work_boundary_recovery import read_assignment
    from tests.retrieval.conftest import commit_evidence

    # Explore before supplying an exact business observation. The native execution
    # assessment deliberately grants no search once a current original is pinned.
    runtime, host, p, goal, service, initial, model, _ = install_world(
        goal_company,
        tmp_path,
        pin_baseline=False,
    )
    runtime.goal_gaps._config = runtime.goal_gaps._config.model_copy(
        update={"max_search_rounds": 2}
    )
    first_need, next_need = "Current release observation RB500", "Original review number RV601"
    commit_evidence(
        runtime.evidence,
        p.tenant_id,
        source="release-register",
        item="RB500",
        content="Current release observation RB500. Manual review RV601 is required.",
    )
    retriever = runtime.answering._semantic_runner._retriever
    search = retriever.search
    searches = []

    def retrieve(tenant, principal, request):
        result = search(tenant, principal, request)
        searches.append(request.questions)
        if delivers_original:
            return result
        # Reproduce the captured shape with searched sources and omissions but no delivered rows.
        coverage = result.coverage_limitations.model_copy(
            update={
                "truncated": True,
                "omissions": ("selected_evidence_omitted_by_character_budget",),
                "searched_sources": (),
            }
        )
        return type(result).model_validate(
            result.model_dump()
            | {
                "coverage_limitations": coverage,
                "results": type(result.results).model_validate(
                    result.results.model_dump()
                    | {
                        "retrieval_coverage": coverage,
                        "evidence_candidates": (),
                        "visible_evidence": (),
                        "source_context": (),
                        "why_retrieved": (),
                    }
                ),
                "information_needs": tuple(
                    need.model_copy(update={"relevant_handles": ()})
                    for need in result.information_needs
                ),
                "result_count": 0,
                "why_retrieved": (),
                "searched_sources": (),
            }
        )

    def ask(need):
        return SemanticTurnResponse(calls=(SearchCall(questions=(need,)),))

    monkeypatch.setattr(retriever, "search", retrieve)
    deliberate = model.deliberate
    turns = []

    def assess(request):
        if not request.allow_goal_gap or request.goal_assessment_context is None or len(turns) >= 3:
            return deliberate(request)
        turns.append(request)
        if not request.search_results:
            return ask(first_need)
        if len(request.search_results) == 1:
            (result,) = request.search_results
            assert bool(result.results.visible_evidence) is delivers_original
            if delivers_original:
                assert SemanticToolName.SEARCH_MEMORY in request.allowed_tools
                return ask(next_need)
            assert result.truncated and result.new_result_count == 0
            if SemanticToolName.SEARCH_MEMORY in request.allowed_tools:
                return ask("Find the same RB500 observation again")
            return SemanticTurnResponse(
                calls=(
                    AbstainCall(
                        reason="No current original supports a business assessment.",
                    ),
                )
            )
        return deliberate(request)

    with monkeypatch.context() as patch:
        patch.setattr(model, "deliberate", assess)
        assessed = service.advance_pursuit(p, initial.pursuit_id)
    assert searches == ([(first_need,), (next_need,)] if delivers_original else [(first_need,)])
    if delivers_original:
        assert assessed.status == "active" and assessed.phase == "select", assessed.message
    else:
        assert assessed.status == "needs_attention" and assessed.assessment_id is None
        assert assessed.work_id is None
        from fyralis.foundation import SourceInstanceId

        head = runtime.evidence.head(p.tenant_id, SourceInstanceId("synthetic-crm"), "baseline")
        assert head is not None
        supplied = service.supply_pursuit_sources(
            p,
            assessed.pursuit_id,
            command_id="supply-current-observation",
            evidence_ids=(head.evidence_id,),
        )
        service.replan_pursuit(
            p,
            assessed.pursuit_id,
            command_id="resume-with-current-observation",
            expected_version=supplied.version,
        )
    assert len(turns) == (3 if delivers_original else 2)
    assert turns[-1].phase is SemanticPhase.FINALIZATION
    assert turns[-1].remaining_search_rounds == 0
    assert SemanticToolName.SEARCH_MEMORY not in turns[-1].allowed_tools

    observed = advance_until(service, p, initial.pursuit_id, "observe")
    assert host.work.read(p, observed.work_id).status == "completed"
    readback = commit_evidence(
        runtime.evidence,
        p.tenant_id,
        source="synthetic-crm",
        item="search-boundary-retest",
        content="Synthetic CRM original: conversion=26%; qualified population=100.",
    )
    service.supply_pursuit_sources(
        p,
        initial.pursuit_id,
        command_id="search-boundary-retest",
        evidence_ids=(readback.evidence_id,),
    )
    assert advance_until(service, p, initial.pursuit_id, "close").phase == "close"
    assert service.advance_pursuit(p, initial.pursuit_id).status == "achieved"
    assert runtime.goal_gaps.read_goal(p, goal.goal_id).close_reason == "achieved"
    assert read_assignment(service, p, initial.pursuit_id).observation.evidence_ids == (
        readback.evidence_id,
    )


def test_new_verifier_resumes_original_assignment_from_same_assessment(goal_company, tmp_path):
    from tests.product.test_goal_work_boundary_recovery import read_assignment
    from tests.retrieval.conftest import commit_evidence

    runtime, host, p, goal, service, initial, model, effects = install_world(goal_company, tmp_path)
    (exact,) = service.oneoff_profiles
    generic = exact.model_copy(
        update={"profile_id": "synthetic-list-completeness", "semantics": "Check list completion."}
    )
    service.oneoff_profiles = (generic,)

    def choose(request, source, answer):
        available = request.goal_next_context.operations.verification_profiles
        supported = any(profile.profile_id == exact.profile_id for profile in available)
        return answer if supported else GoalNextAnswer(status="no_next")

    model.recommendation = choose
    identifier = initial.pursuit_id

    def poll():
        service.maintain_pursuits(lambda tenant, actor: p)
        return service.read_pursuit(p, identifier)

    service.advance_pursuit(p, identifier)
    waiting = service.advance_pursuit(p, identifier)
    assert waiting.wait_reason == "no_supported_next" and waiting.assessment_id
    prior_calls = len(model.requests)
    assert model.requests[-1].goal_next_context.operations.oneoff_available
    assert poll() == poll() == waiting
    service.oneoff_profiles = ()
    assert poll() == poll() == waiting
    assert len(model.requests) == prior_calls

    paused = service.control_pursuit(
        p,
        identifier,
        command_id="pause-before-install",
        expected_version=waiting.version,
        kind="pause",
    )
    service.oneoff_profiles = (generic, exact)
    assert poll() == poll() == paused
    assert len(model.requests) == prior_calls
    service.control_pursuit(
        p,
        identifier,
        command_id="resume-after-install",
        expected_version=paused.version,
        kind="resume",
    )
    for _ in range(3):
        selected = poll()
        if selected.phase == "handoff":
            break
    assert selected.phase == "handoff", selected
    (selection,) = model.requests[prior_calls:]
    assert selection.goal_next_context.gap_assessment_id == waiting.assessment_id
    assert selected.allowance.model_limit == waiting.allowance.model_limit
    assert selected.allowance.unsettled == waiting.allowance.unsettled
    observed = advance_until(service, p, identifier, "observe")
    assert host.work.read(p, observed.work_id).status == "completed"
    assert len(json.loads(effects.read_text())) == 1
    readback = commit_evidence(
        runtime.evidence,
        p.tenant_id,
        source="synthetic-crm",
        item="late-verifier-retest",
        content="Synthetic CRM original: conversion=26%; qualified population=100.",
    )
    service.supply_pursuit_sources(
        p,
        identifier,
        command_id="late-verifier-retest",
        evidence_ids=(readback.evidence_id,),
    )
    assert advance_until(service, p, identifier, "close").phase == "close"
    assert service.advance_pursuit(p, identifier).status == "achieved"
    assert runtime.goal_gaps.read_goal(p, goal.goal_id).close_reason == "achieved"
    final = read_assignment(service, p, identifier)
    assert final.assignment.status == "achieved"
    assert final.observation.evidence_ids == (readback.evidence_id,)


def test_one_off_authoring_receives_only_scoped_checks_and_no_invented_values(
    goal_company, tmp_path, monkeypatch
):
    from fyralis.tools import ToolRef

    _, host, p, goal, service, initial, model, _ = install_world(goal_company, tmp_path)
    (supported,) = service.oneoff_profiles
    service.oneoff_profiles = (
        supported,
        supported.model_copy(update={"semantics": "A different check."}),
    )
    ambiguous = service.operation_context(p, goal)
    assert not ambiguous.oneoff_available and ambiguous.verification_profiles == ()
    service.oneoff_profiles = (supported,)
    service.oneoff_profiles += (
        supported.model_copy(
            update={
                "profile_id": "unavailable-tool",
                "tool": ToolRef(tool_id="absent.read", version=1),
            }
        ),
        supported.model_copy(
            update={
                "profile_id": "unavailable-dependency",
                "required_profiles": ("unavailable-tool",),
            }
        ),
    )
    propose = model.propose
    requests = []

    def record(request):
        requests.append(request)
        return propose(request)

    monkeypatch.setattr(model, "propose", record)
    observed = advance_until(service, p, initial.pursuit_id, "observe")
    assert host.work.read(p, observed.work_id).status == "completed"
    (written,) = requests
    assert written.values == {}
    assert json.loads(written.verification_profiles_json) == [supported.model_dump(mode="json")]
    (selection,) = (r.goal_next_context for r in model.requests if r.goal_next_context)
    assert [check.profile_id for check in selection.operations.verification_profiles] == [
        supported.profile_id
    ]


def test_undeclared_proposal_value_corrects_before_work_adoption(
    goal_company, tmp_path, monkeypatch
):
    runtime, host, p, _, service, initial, model, effects = install_world(goal_company, tmp_path)
    from tests.product.test_goal_work_boundary_recovery import read_assignment
    from tests.retrieval.conftest import commit_evidence

    propose = model.propose
    requests = []

    def with_undeclared_value(request):
        requests.append(request)
        if len(requests) == 1:
            answer = propose(request)
            return answer.model_copy(
                update={"values": {**answer.values, "unlisted_workspace": "company-files"}}
            )
        assert len(requests) == 2
        assert request.current_draft is not None
        assert "unlisted_workspace" in "\n".join(request.compiler_feedback)
        assert "workspace" in "\n".join(request.compiler_feedback)
        before = read_assignment(service, p, initial.pursuit_id)
        assert before.active_work_id is None and before.jobs == ()
        assert json.loads(effects.read_text()) == {}
        return propose(request)

    monkeypatch.setattr(model, "propose", with_undeclared_value)
    observed = advance_until(service, p, initial.pursuit_id, "observe")
    assert observed.status == "active", observed.message
    assert observed.work_id and len(requests) == 2
    assert host.work.read(p, observed.work_id).status == "completed"
    assert len(json.loads(effects.read_text())) == 1
    readback = commit_evidence(
        runtime.evidence,
        p.tenant_id,
        source="synthetic-crm",
        item="independent-named-input-retest",
        content="Synthetic CRM original: conversion=26%; qualified population=100; independent retest.",
    )
    service.supply_pursuit_sources(
        p,
        initial.pursuit_id,
        command_id="named-input-retest",
        evidence_ids=(readback.evidence_id,),
    )
    assert advance_until(service, p, initial.pursuit_id, "close").phase == "close"
    assert service.advance_pursuit(p, initial.pursuit_id).status == "achieved"
    final = read_assignment(service, p, initial.pursuit_id)
    assert final.assignment.status == "achieved"
    assert final.observation.evidence_ids == (readback.evidence_id,)


def test_combined_feedback_corrects_the_reissued_draft_and_completes_same_goal(
    goal_company, tmp_path, monkeypatch
):
    _, host, p, _, service, initial, model, effects = install_world(goal_company, tmp_path)
    original = model.propose
    requests = []
    rejected = []

    def propose(request):
        requests.append(request)
        if len(requests) == 1:
            raw = original(request).draft.model_dump(mode="json")
            raw["digest"] = ""
            raw["name"] = "Preserve this unrelated reviewed nuance"
            raw["outcome"]["description"] = "Guarantee the parent business target"
            raw["context"]["sources"].append({"reference": "instruction", "kind": "instruction"})
            raw["method"]["rules"].append(
                {
                    "key": "parent-guarantee",
                    "description": "Guarantee conversion exceeds 25%.",
                    "enforcement": "unsupported",
                    "target": "parent-benefit",
                    "explanation": "The bounded intervention cannot guarantee this.",
                }
            )
            draft = WorkflowDraft.model_validate_json(canonical_json(raw))
            rejected.append(draft)
        else:
            assert len(requests) == 2
            feedback = "\n".join(request.compiler_feedback)
            assert "copy the exact requested instruction" in feedback
            assert "unissued source" in feedback
            assert "unsupported_rule" in feedback and "Guarantee conversion" in feedback
            assert "unchecked_rule" in feedback
            assert request.current_draft is not None
            assert request.current_draft.name == rejected[0].name
            assert request.current_draft.digest != rejected[0].digest
            assert request.current_draft.draft_id == request.draft_id != rejected[0].draft_id
            sources = request.current_draft.context.sources
            assert sources[0].reference == request.draft_id
            assert sources[1].reference == "instruction"  # Never legitimize an unissued alias.
            raw = request.current_draft.model_dump(mode="json")
            raw["digest"] = ""
            raw["outcome"]["description"] = request.instruction
            raw["context"]["sources"] = raw["context"]["sources"][:1]
            raw["method"]["rules"] = raw["method"]["rules"][:-1]
            draft = WorkflowDraft.model_validate_json(canonical_json(raw))
        return WorkflowAuthoringProposal(
            kind="draft",
            draft=draft,
            explanation="Native bounded correction",
            values=request.values,
        )

    monkeypatch.setattr(model, "propose", propose)
    state = advance_until(service, p, initial.pursuit_id, "observe")
    assert state.status == "active", state.message
    assert host.work.read(p, state.work_id).status == "completed"
    assert len(requests) == 2 and len(json.loads(effects.read_text())) == 1
    prior = service.pursuits.receipt(p, initial.pursuit_id, requests[0].draft_id, "proposal_result")
    assert prior["draft"] == rejected[0].model_dump(mode="json")
    full = service.pursuits.receipt(
        p, initial.pursuit_id, requests[0].draft_id, "proposal_feedback"
    )
    assert tuple(full["feedback"]) == requests[1].compiler_feedback
    assert service.read_pursuit(p, initial.pursuit_id).allowance == state.allowance
