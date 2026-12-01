"""Scripted source-to-Learning-to-advisory proof; no live model or company database."""

import pytest

from fyralis.answering import QuestionRequest
from fyralis.answering.errors import QuestionAnsweringError
from fyralis.app import compose_runtime
from fyralis.app.goal_declarations import CreateGoalRequest, GoalDeclarationGrant
from fyralis.app.source_trial import (
    TrialImportLimitsV1,
    TrialLiveThinkControllerV1,
    TrialSourceImporterV1,
    TrialThinkControlsV1,
    TrialThinkPlannerV1,
)
from fyralis.foundation import FrozenClock, ObjectId, PrincipalContext, PrincipalId, RunId
from fyralis.retrieval import RetrievalError
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    CapabilityAssessment,
    LearningDiscoveryOutput,
    LearningHypothesisOutput,
    LearningProposal,
    LearningSeedProposal,
    SearchCall,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.capabilities import CapabilityReview
from fyralis.semantic_loop.learning_assessment import LearningObservation
from tests.app.test_company_sources import SourceModel, sha
from tests.support.app_source_trial_postgres import _slack_observation, _spool
from tests.support.semantic_loop_learning_assessment import assessment, case


class CapabilityModel(SourceModel):
    def __init__(self):
        super().__init__()
        self.hypotheses = []
        self.ratings_seen = []

    def discover_learning(self, request):
        self.discovery_requests.append(request)
        self.owner = request.frontier_entries[0].object_id
        target = next(iter(request.active_synthesized_entries), None)
        return LearningDiscoveryOutput(
            seeds=(
                LearningSeedProposal(
                    ordinal=1,
                    hypothesis="Can this deployment channel reliably route release notices?",
                    why_useful="Separate demonstrated delivery from current availability.",
                    focus_object_ids=(self.owner,),
                    target_entry_version_id=None if target is None else target.entry_version_id,
                    source_entry_version_ids=tuple(
                        e.entry_version_id
                        for e in request.frontier_entries
                        if e.object_id == self.owner
                    )[:12],
                ),
            )
        )

    def test_learning_hypothesis(self, request):
        self.hypotheses.append(request)
        if not request.search_rounds:
            return LearningHypothesisOutput(
                decision="search",
                reason="Inspect later delivery limitations before assessing reliability.",
                search_questions=("Deployment channel C1 unavailable delivery failures",),
            )
        entries = {
            e.entry_version_id: e
            for history in request.trajectories
            for e in history.entries
            if "delivered release" in e.statement
        }
        selected = sorted(entries.values(), key=lambda e: e.entry_version_id)[:2]
        assert len(selected) == 2
        target = next(
            (
                e
                for e in request.active_synthesized_entries
                if e.entry_version_id == request.target_entry_version_id
            ),
            None,
        )
        assessed = [case(entry=e.entry_version_id, quote=e.statement) for e in selected]
        if target is not None:
            assert target.capability.confidence == "medium"
            changed = {
                e.entry_version_id: e
                for h in request.trajectories
                for e in h.entries
                if e.entry_version_id in request.maintenance_source_entry_version_ids
                or "Delivery audit" in e.statement
            }
            # Audits describe one access-repair period, not ten independent failures.
            from fyralis.semantic_loop.learning_assessment import (
                LearningAssessedCase,
            )

            assessed.append(
                LearningAssessedCase(
                    scope="Delivery during the access-repair period",
                    observations=tuple(
                        LearningObservation(entry_version_id=e.entry_version_id, quote=e.statement)
                        for e in changed.values()
                        if e not in selected
                    ),
                    grounding=False,
                    falsification_test=True,
                    counterexample=True,
                )
            )
        return LearningHypothesisOutput(
            decision="learned_belief",
            reason="Two distinct release notices were delivered; current availability is separate.",
            capability_review=CapabilityReview(
                disposition="not_supported",
                reason=(
                    "These deliveries support a reliability estimate; the fixture does not "
                    "establish a callable program's inputs, steps or completion contract."
                ),
                observations=tuple(
                    LearningObservation(entry_version_id=e.entry_version_id, quote=e.statement)
                    for e in selected
                ),
            ),
            assessment=assessment(
                assessed,
                claim_change="new" if target is None else "narrowed",
                owner_object_id=self.owner,
            ).model_copy(
                update={
                    "comparison_unit": "One numbered release notice delivery",
                    "case_separation": "The records identify different numbered releases.",
                    "owner_reason": "The observed delivery channel owns this scoped ability.",
                }
            ),
            proposal=LearningProposal(
                dimension="How reliably can this deployment channel route release notices?",
                text=(
                    "The deployment channel has repeatedly delivered release notices; "
                    "broader delivery guarantees remain unestablished."
                ),
                target_entry_version_id=None if target is None else target.entry_version_id,
                capability=CapabilityAssessment(
                    strength="moderate", confidence="medium" if target is None else "low"
                ),
            ),
        )

    def deliberate(self, request):
        if request.mode.value != "question":
            return super().deliberate(request)
        self.requests.append(request)
        ratings = [
            e.capability
            for s in request.object_local_states
            for e in s.entries
            if e.capability is not None
        ]
        assert ratings, "Capability must arrive through real State discovery."
        self.ratings_seen.extend(ratings)
        if not request.search_results:
            return SemanticTurnResponse(
                calls=(
                    SearchCall(
                        questions=(
                            "Deployment channel C1 delivered release",
                            "Deployment channel C1 unavailable",
                        )
                    ),
                )
            )
        evidence = {e.handle: e for e in request.context.visible_evidence}
        evidence.update(
            {e.handle: e for r in request.search_results for e in r.results.visible_evidence}
        )
        delivered = [e for e in evidence.values() if "delivered release" in e.content]
        blocked = [e for e in evidence.values() if "unavailable" in e.content]
        assert delivered and blocked
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(
                            text=(
                                "The channel has demonstrated delivery of release notices, "
                                "but is currently "
                                "unavailable while access is repaired. "
                                "This does not establish inability to deliver."
                            ),
                            factual=True,
                            citation_handles=(delivered[0].handle, blocked[0].handle),
                        ),
                    ),
                    coverage_statement="Captured notices and access limitation.",
                ),
            )
        )


def test_sources_learning_goal_advisory_and_replay(
    connection_factory, instant, tmp_path, monkeypatch
):
    clock = FrozenClock(instant)
    observations = []
    for i in range(20):
        observation = _slack_observation(i)
        text = (
            (
                f"Delivery audit {i}: deployment channel C1 release notice delivery "
                "was delayed during access repair."
            )
            if i >= 10
            else "Deployment channel C1 is currently unavailable while access is repaired."
            if i == 9
            else (
                f"Deployment channel C1 delivered release {i} notice "
                "to responders within one minute."
            )
        )
        observations.append(
            observation.model_copy(
                update={"payload": observation.payload.model_copy(update={"text": text})}
            )
        )
    spool = _spool(tmp_path / "source", tuple(observations[:10]))
    imported_path = tmp_path / "import.json"
    imported = TrialSourceImporterV1(connection_factory, clock=clock).run(
        (spool,),
        imported_path,
        limits=TrialImportLimitsV1(assimilation_batch_size=2),
    )
    with connection_factory() as connection:
        contents = connection.execute("SELECT content FROM evidence.items").fetchall()
    assert len(contents) == 10
    assert not any("Delivery audit" in row[0] for row in contents)
    plan_path = tmp_path / "plan.json"
    plan = TrialThinkPlannerV1(connection_factory).freeze(
        imported_path,
        sha(imported_path),
        TrialThinkControlsV1(assimilation_batch_size=2, rendered_prompt_character_limit=100_000),
        plan_path,
    )
    model = CapabilityModel()
    controller = TrialLiveThinkControllerV1(connection_factory, clock=clock, model=model)
    ingestion = controller.run(
        plan_path,
        sha(plan_path),
        tmp_path / "think.json",
        data_egress_acknowledged=True,
        acknowledged_physical_call_ceiling=plan.physical_call_ceiling,
        batch_limit=5,
    )
    assert ingestion.completed_batches == 5
    with connection_factory() as connection:
        actor = ObjectId(
            connection.execute(
                "SELECT object_id FROM objects.objects "
                "WHERE tenant_id=%s AND object_kind='person' LIMIT 1",
                (str(imported.tenant_id),),
            ).fetchone()[0]
        )
    app = compose_runtime(
        connection_factory,
        model,
        scientific_learning_model=model,
        clock=clock,
        goal_declaration_authorizer=lambda principal, owner: (
            GoalDeclarationGrant(
                actor_object_id=actor,
                required_compartments=principal.compartments,
            )
            if owner == actor
            else None
        ),
    )
    principal = PrincipalContext(
        tenant_id=imported.tenant_id,
        principal_id=PrincipalId("source-trial-live-think"),
        policy_version=1,
    )
    learning = app.learning_worker.run_once(principal)
    assert learning["status"] == "completed", learning
    assert learning["through_batch_count"] == 5
    assert any(r.search_rounds for r in model.hypotheses)
    assert app.learning_worker.run_once(principal)["status"] == "not_due"
    with connection_factory() as connection:
        rated = connection.execute(
            "SELECT capability FROM semantic_runs.object_local_state_entry_versions "
            "WHERE capability IS NOT NULL"
        ).fetchall()
    assert rated == [({"strength": "moderate", "confidence": "medium"},)]
    goal = app.goal_declarations.create(
        principal,
        CreateGoalRequest(
            command_id="release-notices-goal",
            owner_object_id=actor,
            desired_state="Ensure release notices reach responders promptly.",
        ),
    )
    request = QuestionRequest(
        tenant_id=imported.tenant_id,
        principal=principal,
        question_run_id=RunId("capability-advisory"),
        goal_id=goal.goal.goal_id,
        question="Which deployment channel can route release notices and is it currently usable?",
    )
    released = app.answering.ask_with_receipt(request)
    assert released.answer.searches == 1
    assert released.receipt.state_entry_ids
    assert len(released.answer.segments[0].citations) == 2
    assert model.ratings_seen[0].strength == "moderate"
    calls = len(model.requests)
    replay = app.answering.ask(request)
    assert replay.replayed and len(model.requests) == calls
    app.answering.reauthorize(principal, released)

    # Introduce contrary Evidence only after the initial capability/advisory/replay.
    later_spool = _spool(tmp_path / "later-source", tuple(observations[10:]))
    later_import_path = tmp_path / "later-import.json"
    TrialSourceImporterV1(connection_factory, clock=clock).run(
        (later_spool,),
        later_import_path,
        limits=TrialImportLimitsV1(assimilation_batch_size=2),
    )
    plan_path = tmp_path / "later-plan.json"
    plan = TrialThinkPlannerV1(connection_factory).freeze(
        later_import_path,
        sha(later_import_path),
        TrialThinkControlsV1(assimilation_batch_size=2, rendered_prompt_character_limit=100_000),
        plan_path,
    )
    assert plan.evidence_count == 10 and len(plan.batches) == 5
    controller.run(
        plan_path,
        sha(plan_path),
        tmp_path / "later-think.json",
        data_egress_acknowledged=True,
        acknowledged_physical_call_ceiling=plan.physical_call_ceiling,
    )
    maintenance = app.learning_worker.run_once(principal)
    assert maintenance["status"] == "completed", maintenance
    assert maintenance["through_batch_count"] == 10
    with connection_factory() as connection:
        versions = connection.execute(
            "SELECT statement,capability,entry_version,predecessor_version_id "
            "FROM semantic_runs.object_local_state_entry_versions "
            "WHERE capability IS NOT NULL ORDER BY entry_version"
        ).fetchall()
    assert len(versions) == 2, [
        (o.get("disposition"), o.get("reason"), o.get("admission_receipt"))
        for o in maintenance.get("seed_outcomes", [])
    ]
    assert versions[0][0] == versions[1][0]
    assert [v[1]["confidence"] for v in versions] == ["medium", "low"]
    assert versions[1][2] == 2 and versions[1][3] is not None
    current = app.answering.ask_with_receipt(
        request.model_copy(
            update={
                "question_run_id": RunId("capability-advisory-current"),
            }
        )
    )
    assert model.ratings_seen[-1].confidence == "low"
    app.answering.reauthorize(principal, current)
    assert app.learning_worker.run_once(principal)["status"] == "not_due"

    # An uncited model-visible source is still part of the saved release's authority.
    cited = {c.evidence_id for segment in current.answer.segments for c in segment.citations}
    hidden = next(e for e in current.receipt.evidence_ids if e not in cited)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['revoked'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(principal.tenant_id), str(hidden)),
        )
    assert app.evidence.get(principal.tenant_id, hidden, principal) is None
    calls = len(model.requests)
    with pytest.raises((QuestionAnsweringError, RetrievalError)):
        app.answering.reauthorize(principal, current)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments='{}' "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(principal.tenant_id), str(hidden)),
        )
    app.answering.reauthorize(principal, current)
    assert len(model.requests) == calls
