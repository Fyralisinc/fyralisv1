import hashlib
from datetime import timedelta

import pytest

from fyralis.answering import QuestionRequest
from fyralis.app import compose_runtime
from fyralis.app.company_sources import company_source_status, import_company_sources
from fyralis.app.source_trial import (
    TrialImportLimitsV1,
    TrialLiveThinkControllerV1,
    TrialSourceImportError,
    TrialThinkControlsV1,
    TrialThinkPlannerV1,
)
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId, RunId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    AnswerCall,
    AnswerSegment,
    LearningDiscoveryOutput,
    NoChangeCall,
    SearchCall,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryEpistemicForm,
    StateEntryKeep,
    UpdateObjectStateCall,
)
from tests.support.app_jira_trial_import_postgres import _observation, _replace
from tests.support.app_jira_trial_import_postgres import _spool as jira_spool
from tests.support.app_source_trial_postgres import _slack_observation, _spool
from tests.support.ingestion_trial_adapter import notion_observation


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inputs(tmp_path):
    slack = _spool(tmp_path / "slack", tuple(_slack_observation(i) for i in range(10)))
    notion = _spool(tmp_path / "notion", (notion_observation(),))
    jira = jira_spool(
        tmp_path / "jira",
        tuple(
            _replace(_observation(name), tenant_id="tenant-café")
            for name in ("jira_issue.json", "jira_comment.json")
        ),
    )
    return slack, notion, jira


class SourceModel:
    def __init__(self):
        self.requests = []
        self.discovery_requests = []

    def deliberate(self, request):
        self.requests.append(request)
        if request.mode.value == "question":
            if not request.search_results:
                self.bootstrap_ids = {e.handle for e in request.context.visible_evidence}
                return SemanticTurnResponse(
                    calls=(
                        SearchCall(
                            questions=(
                                "What do Synthetic message records say?",
                                "What is the Café deployment status?",
                                "What is the Launch Timeline in October?",
                            )
                        ),
                    )
                )
            evidence = {
                e.handle: e
                for result in request.search_results
                for e in result.results.visible_evidence
            }
            self.discovered = set(evidence) - self.bootstrap_ids
            assert self.discovered
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=tuple(
                            AnswerSegment(
                                text=e.content, factual=True, citation_handles=(e.handle,)
                            )
                            for e in evidence.values()
                        ),
                        coverage_statement="Captured source snapshot.",
                    ),
                )
            )
        calls = []
        grouped = {}
        for evidence in request.context.visible_evidence:
            if evidence.handle not in request.context.trigger.evidence_handles:
                continue
            owner = next(
                (
                    o
                    for o in request.context.resolved_objects
                    if o.handle in evidence.bound_object_handles
                    and o.kind != "person"
                    and o.handle in request.object_state_target_handles
                ),
                None,
            )
            if owner is not None:
                grouped.setdefault(owner.handle, []).append(
                    StateEntryAdd(
                        dimension=f"source record {evidence.handle.token}",
                        statement=f"{owner.canonical_name}: {evidence.content}",
                        epistemic_form=StateEntryEpistemicForm.ATTRIBUTED_REPORT,
                        basis_evidence_handles=(evidence.handle,),
                    )
                )
        states = {state.object_handle: state for state in request.object_local_states}
        for owner in request.object_state_target_handles:
            entries = grouped.get(owner, [])
            state = states.get(owner)
            keep = tuple(
                StateEntryKeep(entry=e.entry, reason="Other captured records remain unchanged.")
                for e in (() if state is None else state.entries)
                if e.formation_mode == "observed"
                and e.presentation == "detailed"
                and state.write_scope in {"direct", "affected_existing", "referenced_close_only"}
            )
            if entries or keep:
                calls.append(UpdateObjectStateCall(object=owner, add=tuple(entries), keep=keep))
        return SemanticTurnResponse(calls=tuple(calls) or (NoChangeCall(reason="no targets"),))

    def run_learning_pass_with_tools(self, request, select, prepare):
        for seed_id in select(self.discover_learning(request)):
            question = prepare(seed_id)
            while True:
                output = self.test_learning_hypothesis(question.current())
                if output.decision != "search":
                    assert question.explain is not None
                    question.explain(output.reason)
                    question.submit(output)
                    break
                question.search(output.search_questions, rationale=output.reason)

    def discover_learning(self, request):
        self.discovery_requests.append(request)
        return LearningDiscoveryOutput(seeds=())


def test_three_sources_state_search_answer_learning_and_replay(
    connection_factory,
    instant,
    tmp_path,
):
    clock = FrozenClock(instant)
    spools = inputs(tmp_path)
    output = tmp_path / "import.json"
    limits = TrialImportLimitsV1(assimilation_batch_size=2)
    imported = import_company_sources(
        connection_factory, spools, output, limits=limits, clock=clock
    )
    replay = import_company_sources(
        connection_factory, tuple(reversed(spools)), output, limits=limits, clock=clock
    )
    assert imported == replay
    assert len(imported.source_instance_ids) == 3
    plan_path = tmp_path / "plan.json"
    plan = TrialThinkPlannerV1(connection_factory).freeze(
        output,
        sha(output),
        TrialThinkControlsV1(assimilation_batch_size=2, rendered_prompt_character_limit=100_000),
        plan_path,
    )
    assert set(e for b in plan.batches for e in b.evidence_ids) == set(imported.evidence_ids)
    with connection_factory() as connection:
        first_batch_sources = connection.execute(
            "SELECT DISTINCT source_instance_id FROM evidence.items "
            "WHERE tenant_id=%s AND evidence_id=ANY(%s)",
            (str(imported.tenant_id), list(plan.batches[0].evidence_ids)),
        ).fetchall()
    assert len(first_batch_sources) == 2
    tight_limit = plan.batches[0].mandatory_context_characters - 1
    assert tight_limit >= 256
    default_semantic = TrialThinkControlsV1().semantic_config
    native_semantic = default_semantic.model_copy(
        update={
            "prompt_version": INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
            "protocol_version": INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
        }
    )
    native_plan = TrialThinkPlannerV1(connection_factory).freeze(
        output,
        sha(output),
        TrialThinkControlsV1(
            assimilation_batch_size=2,
            rendered_prompt_character_limit=100_000,
            semantic_config=native_semantic,
        ),
        tmp_path / "native-plan.json",
    )
    assert native_plan.maximum_physical_calls_per_batch == 3
    tight_semantic = type(default_semantic).model_validate(
        default_semantic.model_dump() | {"bootstrap_max_characters": tight_limit}
    )
    tight_plan = TrialThinkPlannerV1(connection_factory).freeze(
        output,
        sha(output),
        TrialThinkControlsV1(
            assimilation_batch_size=2,
            rendered_prompt_character_limit=100_000,
            semantic_config=tight_semantic,
        ),
        tmp_path / "tight-plan.json",
    )
    assert len(tight_plan.batches[0].evidence_ids) < len(plan.batches[0].evidence_ids)
    assert all(batch.mandatory_context_characters <= tight_limit for batch in tight_plan.batches)
    mismatched_path = tmp_path / "mismatched-model-plan.json"
    mismatched_config = plan.controls.semantic_config.model_copy(
        update={"provider_id": "codex-cli-v1", "model_version": "another-model:medium"}
    )
    mismatched_plan = plan.model_copy(
        update={"controls": plan.controls.model_copy(update={"semantic_config": mismatched_config})}
    )
    mismatched_path.write_text(mismatched_plan.model_dump_json())
    with pytest.raises(TrialSourceImportError, match="differ from the frozen preflight"):
        TrialLiveThinkControllerV1(connection_factory, clock=clock, model=SourceModel()).run(
            mismatched_path,
            sha(mismatched_path),
            tmp_path / "mismatched-think.json",
            data_egress_acknowledged=True,
            acknowledged_physical_call_ceiling=mismatched_plan.physical_call_ceiling,
            batch_limit=1,
        )
    model = SourceModel()
    controller = TrialLiveThinkControllerV1(connection_factory, clock=clock, model=model)
    receipt = controller.run(
        plan_path,
        sha(plan_path),
        tmp_path / "think.json",
        data_egress_acknowledged=True,
        acknowledged_physical_call_ceiling=plan.physical_call_ceiling,
        batch_limit=5,
    )
    assert receipt.completed_batches == 5
    assert receipt.state_effect_count > 0
    # Existing composition and separate worker consume actual completed workflow receipts.
    app = compose_runtime(connection_factory, model, scientific_learning_model=model, clock=clock)
    principal = PrincipalContext(
        tenant_id=imported.tenant_id,
        principal_id=PrincipalId("source-trial-live-think"),
        policy_version=1,
    )
    learning = app.learning_worker.run_once(principal)
    assert learning["status"] == "completed", learning
    assert learning["through_batch_count"] == 5
    assert len(model.discovery_requests) == len(learning["passes"])
    assert len({r.learning_run_id for r in model.discovery_requests}) == len(learning["passes"])
    assert [r.learning_run_id for r in model.discovery_requests] == [
        p["learning_run_id"] for p in learning["passes"]
    ]
    assert app.learning_worker.run_once(principal)["status"] == "not_due"
    controller.run(
        plan_path,
        sha(plan_path),
        tmp_path / "resume.json",
        data_egress_acknowledged=True,
        acknowledged_physical_call_ceiling=plan.physical_call_ceiling,
    )
    status = company_source_status(connection_factory, plan, through_batch=len(plan.batches))
    assert status["routes"] == {"published": imported.evidence_count}
    assert status["trigger_scope"]["evidence"] == imported.evidence_count
    assert status["retrieval_context_support"]["current_state_entries_with_unprocessed_basis"] == 0
    assert status["model_requested_searches"]["total"] == 0
    with connection_factory() as c:
        assert (
            c.execute("SELECT count(*) FROM semantic_runs.object_local_state_effects").fetchone()[0]
            > 0
        )
    request = QuestionRequest(
        tenant_id=imported.tenant_id,
        principal=principal,
        question_run_id=RunId("company-question"),
        question="Summarize the captured evidence.",
    )
    answer = app.answering.ask(request)
    assert answer.searches == 1
    assert model.discovered
    locators = {
        citation.source_locator for segment in answer.segments for citation in segment.citations
    }
    assert any("slack" in (locator or "") for locator in locators)
    assert any("notion" in (locator or "") for locator in locators)
    assert any("jira" in (locator or "") or "atlassian" in (locator or "") for locator in locators)
    calls = len(model.requests)
    again = app.answering.ask(request)
    assert again.replayed and len(model.requests) == calls
    with pytest.raises(TrialSourceImportError, match="processing has started"):
        import_company_sources(connection_factory, spools, output, limits=limits, clock=clock)
    jira_requests = [
        r
        for r in model.requests
        if any("Jira status:" in e.content for e in r.context.visible_evidence)
    ]
    assert jira_requests
    assert "In Progress" in CodexCliProvider(CodexCliConfig()).render_prompt(jira_requests[0])


def test_frozen_batch_never_claims_unrelated_work_and_recovers_after_state_commit(
    connection_factory,
    instant,
    tmp_path,
):
    from fyralis.workflows import AssimilationEventConflict

    clock = FrozenClock(instant)
    spools = inputs(tmp_path)
    output = tmp_path / "import.json"
    imported = import_company_sources(
        connection_factory,
        spools,
        output,
        limits=TrialImportLimitsV1(assimilation_batch_size=2),
        clock=clock,
    )
    path = tmp_path / "plan.json"
    plan = TrialThinkPlannerV1(connection_factory).freeze(
        output,
        sha(output),
        TrialThinkControlsV1(assimilation_batch_size=2, rendered_prompt_character_limit=100_000),
        path,
    )
    principal = PrincipalContext(
        tenant_id=imported.tenant_id,
        principal_id=PrincipalId("source-trial-live-think"),
        policy_version=1,
    )
    model = SourceModel()

    class Crash:
        def hit(self, point):
            if point == "after_semantic_outcome":
                raise RuntimeError("injected crash after State commit")

    app = compose_runtime(
        connection_factory,
        model,
        clock=clock,
        assimilation_batch_size=2,
        assimilation_fault_injector=Crash(),
    )
    # Select a later batch, leaving earlier pending work alone.
    batch = plan.batches[1]
    with pytest.raises(RuntimeError, match="injected crash"):
        app.assimilation.run_frozen_batch(
            imported.tenant_id, principal, "first", batch.route_event_ids
        )
    calls = len(model.requests)
    with pytest.raises(AssimilationEventConflict):
        app.assimilation.run_frozen_batch(
            imported.tenant_id, principal, "busy", batch.route_event_ids
        )
    assert len(model.requests) == calls
    clock = FrozenClock(instant + app.workflow_lease_duration + timedelta(seconds=1))
    app = compose_runtime(connection_factory, model, clock=clock, assimilation_batch_size=2)
    recovered = app.assimilation.run_frozen_batch(
        imported.tenant_id, principal, "restart", tuple(reversed(batch.route_event_ids))
    )
    assert recovered.acknowledged and recovered.replayed
    assert len(model.requests) == calls
    with connection_factory() as c:
        pending = c.execute(
            "SELECT event_id FROM evidence.route_outbox WHERE status='pending'"
        ).fetchall()
    assert set(plan.batches[0].route_event_ids) <= {row[0] for row in pending}

    # A terminal failure is still a failure even if its outbox was acknowledged. The next
    # invocation must stop before any additional model work, rather than skipping that batch.
    with connection_factory() as c:
        c.execute(
            "UPDATE workflow_assimilation.batches SET status='failed' WHERE batch_id=%s",
            (recovered.batch.batch_id,),
        )
    with pytest.raises(TrialSourceImportError, match="terminal failed"):
        TrialLiveThinkControllerV1(connection_factory, clock=clock, model=model).run(
            path,
            sha(path),
            tmp_path / "failed-resume.json",
            data_egress_acknowledged=True,
            acknowledged_physical_call_ceiling=plan.physical_call_ceiling,
        )
    assert len(model.requests) == calls


def test_cross_tenant_inputs_fail_before_any_write(connection_factory, tmp_path):
    slack = _spool(tmp_path / "slack", (_slack_observation(1),))
    jira = jira_spool(tmp_path / "jira", (_observation("jira_issue.json"),))
    with pytest.raises(TrialSourceImportError, match="one tenant"):
        import_company_sources(
            connection_factory,
            (slack, jira),
            tmp_path / "import.json",
            limits=TrialImportLimitsV1(),
        )
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM evidence.items").fetchone() == (0,)


def test_combined_evidence_bound_fails_before_any_write(connection_factory, tmp_path):
    with pytest.raises(TrialSourceImportError, match="Evidence bound"):
        import_company_sources(
            connection_factory,
            inputs(tmp_path),
            tmp_path / "import.json",
            limits=TrialImportLimitsV1(max_evidence=2, cohort_size=2),
        )
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM evidence.items").fetchone() == (0,)
