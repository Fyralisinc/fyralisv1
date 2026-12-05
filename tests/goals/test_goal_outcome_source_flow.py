"""Real source discovery, State, acceptance and feedback; deterministic model decisions."""

import json

import pytest

from fyralis.answering import GoalNextAcceptRequest, GoalNextResolveRequest
from fyralis.answering.goal_outcome_types import (
    GoalOutcomeObservationRequest,
)
from fyralis.app import SharedIdentityBatchRunner, compose_runtime
from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.app.goal_feedback_maintenance import GoalFeedbackMaintenance
from fyralis.retrieval import PostgresRetrieval
from fyralis.objects import ObjectKind
from fyralis.providers import IdentityBatchDecisions, IdentityBatchLookup
from fyralis.semantic_loop import (
    BeliefReconciliationOutput,
    ReconciledBelief,
    ReconciledObject,
    reconciliation_request,
)
from fyralis_evaluation.goals.gap_cases import gap_config
from scripts.qualify_goal_source_pilot import (
    PILOT_CAPABILITIES,
    pilot_config,
    run_source,
    stage_source,
)
from tests.goals.test_goal_outcome_core import OutcomeModel
from tests.goals.test_goal_source_pilot import SourceIdentityGoalModel
from tests.retrieval.conftest import register_object
from tests.support.app_identity_ingestion import NoModel


class SourceOutcomeModel(SourceIdentityGoalModel):
    def reconcile_identity_batch(
        self, request, sources, execute_search, apply_batch, lookup_batch, current_turn, **kwargs
    ):
        initial = reconciliation_request(request, identity_pending=True)
        if not any(
            marker in initial.model_dump_json()
            for marker in ("outcome audit", "October 30 Atlas", "Atlas audit correction")
        ):
            return super().reconcile_identity_batch(
                request, sources, execute_search, apply_batch, lookup_batch, current_turn, **kwargs
            )
        self.shared_calls += 1
        found = lookup_batch(
            IdentityBatchLookup.model_validate_json(
                json.dumps({"sources": [{"source": "S1", "names": ["Project Atlas"]}]})
            )
        )
        target = next(c for c in found["sources"][0]["candidates"] if c["name"] == "Project Atlas")
        result = apply_batch(
            IdentityBatchDecisions.model_validate_json(
                json.dumps(
                    {
                        "sources": [
                            {
                                "source": "S1",
                                "decisions": {
                                    "proposals": [
                                        {
                                            "action": "match",
                                            "mention": {
                                                "text": "Project Atlas",
                                                "quote": "Project Atlas",
                                            },
                                            "targets": [target["object_id"]],
                                            "support": [],
                                            "reason": (
                                                "The report names the existing delivery project."
                                            ),
                                        }
                                    ]
                                },
                            }
                        ],
                        "finish": True,
                    }
                )
            )
        )
        assert result["state_ready"], result
        turn = reconciliation_request(current_turn())
        atlas_context = next(o for o in turn.objects if o.canonical_name == "Project Atlas")
        atlas = atlas_context.object
        correction = any(
            "audit correction" in e.content
            for e in turn.evidence
            if e.handle in turn.trigger_evidence_handles
        )
        prior = next(
            (
                b
                for b in atlas_context.beliefs
                if b.topic
                in {"What was the rollout outcome?", "What is the current launch readiness?"}
            ),
            None,
        )
        return BeliefReconciliationOutput(
            objects=(
                ReconciledObject(
                    object=atlas,
                    beliefs=(
                        ReconciledBelief(
                            belief=prior.belief if prior else None,
                            topic=None if prior else "What was the rollout outcome?",
                            statement=(
                                "The reporter withdrew the measurements and says "
                                "rollout completion is unknown."
                            )
                            if correction
                            else (
                                "The reporter says Project Atlas rollout completed and "
                                "conversion remained 18 percent."
                            ),
                            admission_path="direct_durable",
                            consequence=(
                                "Records the report without asserting capability or revising "
                                "intent."
                            ),
                            basis_evidence_handles=turn.trigger_evidence_handles,
                        ),
                    ),
                ),
            )
        )


@pytest.mark.parametrize("empty_outcome_bootstrap", [False, True])
def test_source_to_outcome_feedback_and_recovery(
    connection_factory, monkeypatch, empty_outcome_bootstrap
):
    identity, model = SourceOutcomeModel(), OutcomeModel()
    app = compose_runtime(
        connection_factory,
        model,
        identity_model=NoModel(),
        belief_reconciliation_model=identity,
        semantic_config=pilot_config(),
        assimilation_batch_size=20,
        normal_write_capabilities=PILOT_CAPABILITIES,
        goal_gap_config=gap_config(),
        goal_gap_authorizer=lambda p, g: True,
        goal_next_authorizer=lambda p, g: True,
        goal_outcome_authorizer=lambda p, g: True,
        goal_gap_worker_authorizer=lambda p: True,
    )
    viewer, ids, _, _ = stage_source(app)
    source = run_source(app, connection_factory, identity, viewer, ids)
    goal = source.batch.terminal_outcome.goal_receipt.versions[0]
    gap = app.goal_gaps.refresh(viewer, goal.goal_id, "initial-gap")
    draft = app.goal_next.resolve(
        viewer,
        goal.goal_id,
        GoalNextResolveRequest(
            command_id="draft",
            expected_goal_version_id=gap.goal_version_id,
            expected_gap_assessment_id=gap.assessment_id,
        ),
    )
    accepted = app.goal_next.accept(
        viewer,
        goal.goal_id,
        draft.run_id,
        GoalNextAcceptRequest(
            command_id="accept",
            expected_goal_version_id=gap.goal_version_id,
            expected_gap_assessment_id=gap.assessment_id,
            proposal_digest=draft.proposal_digest,
        ),
    )
    eid = accepted.acceptance.expectation_id
    actor = register_object(app.objects, goal.tenant_id, "Mara", "reporter", kind=ObjectKind.PERSON)
    app.goal_outcomes._observation_authorizer = lambda p, o: GoalDeclarationGrant(
        actor_object_id=actor.object_id
    )
    bootstrap_retrieval = PostgresRetrieval.bootstrap

    def bootstrap(self, tenant_id, principal, request, **kwargs):
        assert not request.scope_id.startswith("goal-outcome-observation:")
        if request.scope_id.startswith("goal-outcome:"):
            assert request.snapshot is not None, "Evaluation preparation only needs a snapshot"
        return bootstrap_retrieval(self, tenant_id, principal, request, **kwargs)

    monkeypatch.setattr(PostgresRetrieval, "bootstrap", bootstrap)
    report = app.goal_outcomes.observe(
        viewer,
        goal.goal_id,
        eid,
        GoalOutcomeObservationRequest(
            command_id="report",
            expected_assessment_id=None,
            text=(
                "October 30 Atlas audit. Project Atlas rollout completed, "
                "deployment fell to 6 days, and conversion remained 18 "
                "percent across 100 opportunities. Pricing and qualification "
                "were unchanged."
            ),
        ),
    )
    if empty_outcome_bootstrap:
        app.goal_outcomes._config = app.goal_outcomes._config.model_copy(
            update={"bootstrap_max_characters": 100_000}
        )
        bootstrap = app.retrieval.bootstrap
        deliberate = model.deliberate

        def no_outcome_recall(*args, **kwargs):
            context = bootstrap(*args, **kwargs)
            if str(context.snapshot.scope_id).startswith("goal-outcome:"):
                context = context.model_copy(
                    update={
                        "visible_evidence": (),
                        "source_context": (),
                        "resolved_objects": (),
                        "current_propositions": (),
                        "historical_predecessors": (),
                        "directly_affected_propositions": (),
                        "counterevidence_candidates": (),
                        "why_retrieved": (),
                        "retrieval_coverage": context.retrieval_coverage.model_copy(
                            update={"searched_sources": ()}
                        ),
                        "budget_report": context.budget_report.model_copy(
                            update={
                                "consumed_results": 0,
                                "consumed_characters": 0,
                            }
                        ),
                    }
                )
            return context

        def require_supplied_observation(turn):
            if turn.goal_outcome_context is not None:
                assert any(
                    "October 30 Atlas" in e.content or "Atlas audit correction" in e.content
                    for e in turn.context.visible_evidence
                ), "The exact native observation must arrive before optional keyword Search"
            return deliberate(turn)

        monkeypatch.setattr(app.retrieval, "bootstrap", no_outcome_recall)
        monkeypatch.setattr(model, "deliberate", require_supplied_observation)
    before = len(model.requests)
    assert app.goal_outcomes.maintain(viewer) == (0, 0)
    assert len(model.requests) == before  # Human report still awaits identity admission.
    crashes = []

    def crash(point):
        if point == "after_state_commit" and not crashes:
            crashes.append(point)
            raise RuntimeError("injected outcome assimilation interruption")

    with pytest.raises(RuntimeError, match="outcome assimilation"):
        run_source(app, connection_factory, identity, viewer, (report["evidence_id"],), fault=crash)
    recovered = run_source(
        app, connection_factory, identity, viewer, (report["evidence_id"],), fault=crash
    )
    assert recovered.acknowledged and recovered.batch.terminal_outcome.object_state_receipt
    assert identity.shared_calls == 2
    maintained = app.goal_gap_worker.run_once(
        viewer, goal_ids=(goal.goal_id,), maintain_outcomes=True
    )
    assert (maintained.outcome_processed, maintained.outcome_failed, maintained.processed) == (
        1,
        0,
        1,
    )
    assessed = app.goal_outcomes.read(viewer, goal.goal_id, eid).latest_assessment
    command = app.goal_outcomes._store.frozen(
        app.goal_outcomes._store.assessment(viewer, assessed.assessment_id)
    ).command
    assert assessed.status == "completed", assessed
    from fyralis.app.goal_feedback import load_feedback_sources

    assessed_snapshot = app.goal_outcomes._store.frozen(
        app.goal_outcomes._store.assessment(viewer, assessed.assessment_id)
    ).question.snapshot
    own_sources = load_feedback_sources(
        connection_factory, viewer, goal.goal_id, assessed_snapshot, expectation_id=eid
    )
    assert report["evidence_id"] in own_sources
    assert (
        load_feedback_sources(
            connection_factory,
            viewer,
            goal.goal_id,
            assessed_snapshot,
            expectation_id=eid + ":another-expectation",
        )
        == ()
    )
    assert assessed.answer.goal_outcome.parent_effect.status == "not_supported"
    assert report["evidence_id"] in {
        c.evidence_id for s in assessed.answer.segments for c in s.citations
    }
    gap = app.goal_gaps.refresh(viewer, goal.goal_id, "feedback-gap")
    following = app.goal_next.resolve(
        viewer,
        goal.goal_id,
        GoalNextResolveRequest(
            command_id="following",
            expected_goal_version_id=gap.goal_version_id,
            expected_gap_assessment_id=gap.assessment_id,
        ),
    )
    assert following.answer.goal_next.recommendation.type == "question"
    before = len(model.requests)
    assert app.goal_outcomes.evaluate(viewer, goal.goal_id, eid, command).replayed
    assert len(model.requests) == before
    assert all(r.search_results for r in model.requests[1::2])
    assert any(r.goal_feedback_context and r.goal_feedback_context.episodes for r in model.requests)

    frozen = app.goal_outcomes.read(viewer, goal.goal_id, eid).expectation
    corrected = app.goal_outcomes.observe(
        viewer,
        goal.goal_id,
        eid,
        GoalOutcomeObservationRequest(
            command_id="corrected-report",
            expected_assessment_id=assessed.assessment_id,
            corrects_evidence_id=report["evidence_id"],
            text=(
                "October 30 Atlas audit correction for Project Atlas: the previous measurements "
                "were a draft, not an audit. They are withdrawn; "
                "no completion record is available. "
                "Actual execution and conversion are unknown."
            ),
        ),
    )
    before = len(model.requests)
    assert app.goal_outcomes.maintain(viewer) == (0, 0)
    assert len(model.requests) == before
    feedback = GoalFeedbackMaintenance(
        app,
        SharedIdentityBatchRunner(app, identity, app.config),
        owner_object_ids=frozenset({goal.owner_object_id}),
        authorizer=lambda p, g: True,
    )
    corrected_source = feedback.run_once(viewer, goal_ids=(goal.goal_id,))
    assert corrected_source.status == "completed" and corrected_source.evidence_ids == (
        corrected["evidence_id"],
    ), corrected_source
    assert feedback.run_once(viewer, goal_ids=(goal.goal_id,)).status == "idle"
    maintained = app.goal_gap_worker.run_once(
        viewer, goal_ids=(goal.goal_id,), maintain_outcomes=True
    )
    assert (maintained.outcome_processed, maintained.outcome_failed, maintained.processed) == (
        1,
        0,
        1,
    )
    revised = app.goal_outcomes.read(viewer, goal.goal_id, eid).latest_assessment
    assert revised.status == "completed", revised
    assert revised.answer.goal_outcome.parent_effect.status == "inconclusive"
    assert corrected["evidence_id"] in {
        c.evidence_id for s in revised.answer.segments for c in s.citations
    }
    view = app.goal_outcomes.read(viewer, goal.goal_id, eid)
    assert view.status == "open" and view.expectation == frozen
    assert (
        app.goal_outcomes.read_evaluation(
            viewer, goal.goal_id, eid, assessed.assessment_id
        ).freshness
        == "historical"
    )
    assert len(app.goal_outcomes.history(viewer, goal.goal_id, eid)["items"]) == 2
