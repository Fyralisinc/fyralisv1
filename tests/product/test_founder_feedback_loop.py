"""Human feedback completes ordinary processing before shared attention changes.

All semantic responses are controlled; identity, State, worker publication and HTTP reads
use native services against a disposable database. No intake/publication rows are patched.
"""

import json
import traceback

import pytest
from pydantic import SecretStr

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import RunId
from fyralis.objects import ObjectKind
from fyralis.product import ProductGoalApiHttpApp
from fyralis.providers import IdentityBatchDecisions, IdentityBatchLookup
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    BeliefReconciliationOutput,
    GoalGapAnswerDetails,
    GoalGapBrief,
    GoalGapCondition,
    ReconciledBelief,
    ReconciledObject,
    SearchCall,
    SemanticTurnResponse,
    reconciliation_request,
)
from fyralis.semantic_loop.goal_gap import GoalGapIntervention
from fyralis_evaluation.goals.gap_cases import gap_config
from tests.goals.test_goal_store import scenario as scenario
from tests.product.test_goal_projections import TOKEN, invoke
from tests.retrieval.conftest import bind_objects, commit_evidence, register_object
from tests.support.app_identity_ingestion import NoModel
from tests.support.app_shared_identity_batch import CONFIG
from tests.support.semantic_loop_object_states import _start_run


class ProofRunner(SharedIdentityBatchRunner):
    failure = None

    def run(self, *args, **kwargs):
        try:
            return super().run(*args, **kwargs)
        except Exception:
            self.failure = traceback.format_exc()
            raise


class FeedbackIdentityModel:
    """Existing shared identity/apply + native State response."""

    def __init__(self, change_state=True):
        self.calls = 0
        self.change_state = change_state

    def reconcile_identity_batch(self, request, sources, search, apply, lookup, current, **kwargs):
        self.calls += 1
        assert len(sources) == 1
        found = lookup(
            IdentityBatchLookup.model_validate_json(
                json.dumps({"sources": [{"source": "S1", "names": ["Atlas"]}]})
            )
        )
        target = next(c for c in found["sources"][0]["candidates"] if c["name"] == "Atlas")

        def proposal(text):
            return IdentityBatchDecisions.model_validate_json(
                json.dumps(
                    {
                        "sources": [
                            {
                                "source": "S1",
                                "decisions": {
                                    "proposals": [
                                        {
                                            "action": "match",
                                            "mention": {"text": text, "quote": text},
                                            "targets": [target["object_id"]],
                                            "support": [],
                                            "reason": (
                                                "The response names the existing launch project."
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

        corrected = apply(proposal("Atlas"))
        assert corrected["state_ready"], corrected
        turn = reconciliation_request(current())
        project = next(o for o in turn.objects if o.canonical_name == "Atlas")
        trigger = next(e for e in turn.evidence if e.handle in turn.trigger_evidence_handles)
        assert trigger.author_object_handle is not None, turn.model_dump_json()
        assert any(
            o.object == trigger.author_object_handle and o.kind == "person"
            for o in turn.object_catalog
        ), turn.model_dump_json()
        if not self.change_state:
            return BeliefReconciliationOutput(
                objects=(), no_change_evidence_handles=turn.trigger_evidence_handles
            )
        prior = next(
            (b for b in project.beliefs if b.topic == "Who must confirm launch scope?"), None
        )
        return BeliefReconciliationOutput(
            objects=(
                ReconciledObject(
                    object=project.object,
                    beliefs=(
                        ReconciledBelief(
                            belief=prior.belief if prior else None,
                            topic=None if prior else "Who must confirm launch scope?",
                            statement="The authenticated reporter says: " + trigger.content,
                            admission_path="direct_durable",
                            consequence="Records the scope report without changing Goal intent.",
                            basis_evidence_handles=turn.trigger_evidence_handles,
                        ),
                    ),
                ),
            )
        )


class FeedbackGapModel:
    def __init__(self, require_state=True):
        self.calls = 0
        self.feedback_state_seen = []
        self.require_state = require_state
        self.expected_initial_feedback = None
        self.failure = None

    def deliberate(self, request):
        try:
            return self._deliberate(request)
        except Exception:
            self.failure = traceback.format_exc()
            raise

    def _deliberate(self, request):
        self.calls += 1
        if not request.search_results:
            if self.expected_initial_feedback is not None:
                assert any(
                    e.content == self.expected_initial_feedback
                    for e in request.context.visible_evidence
                ), "The exact processed human original must reach assessment before Search"
            return SemanticTurnResponse(
                calls=(SearchCall(questions=("Atlas scope confirmation",)),)
            )
        evidence = [
            *request.context.visible_evidence,
            *(e for page in request.search_results for e in page.results.visible_evidence),
        ]
        reports = [
            e
            for e in evidence
            if e.signal_type
            in {"human_goal_clarification.event.content", "human_feedback.event.content"}
        ]
        source = (
            next((e for e in reports if "Correction:" in e.content), reports[-1])
            if reports
            else next(e for e in evidence if "Atlas scope confirmation" in e.content)
        )
        resolved = bool(reports) and "Correction:" not in source.content
        if reports:
            states = [e.statement for o in request.object_local_states for e in o.entries]
            if self.require_state:
                assert any(source.content in statement for statement in states), states
            self.feedback_state_seen.append(source.content)
        people = {
            o.canonical_name: o.handle
            for o in (
                *request.context.resolved_objects,
                *(o for page in request.search_results for o in page.results.resolved_objects),
            )
        }
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(
                            text=source.content, factual=True, citation_handles=(source.handle,)
                        ),
                    ),
                    coverage_statement="Dated source reports; launch completion remains unknown.",
                    goal_gap=GoalGapAnswerDetails(
                        brief=GoalGapBrief(
                            title="Launch Atlas",
                            position=source.content,
                            basis_evidence=(source.handle,),
                        ),
                        conditions=(
                            GoalGapCondition(
                                label="Confirm launch scope",
                                summary=source.content,
                                status="satisfied" if resolved else "unknown",
                                basis_evidence=(source.handle,),
                                interventions=()
                                if resolved
                                else (
                                    GoalGapIntervention(
                                        person=people["Mara"],
                                        kind="confirm",
                                        reason="The scope report requires Mara's confirmation.",
                                        action="Confirm the Atlas launch scope with the team.",
                                        intended_effect="The team can proceed within agreed scope.",
                                        priority="next",
                                        priority_reason=(
                                            "Confirmation is missing; no urgency asserted."
                                        ),
                                        basis_evidence=(source.handle,),
                                    ),
                                ),
                            ),
                        ),
                    ),
                ),
            )
        )


@pytest.mark.parametrize("change_state", (True, False))
@pytest.mark.parametrize("report_api", ("clarification", "feedback"))
def test_clarification_native_processing_reassesses_removes_and_reopens_attention(
    scenario, connection_factory, tmp_path, change_state, monkeypatch, report_api
):
    from fyralis.app.goal_feedback import load_feedback_sources
    from fyralis.app.goal_feedback_maintenance import GoalFeedbackMaintenance

    tenant, viewer, _, _, goals, _, op, retrieval, registry, ledger = scenario
    actor = register_object(registry, tenant, "Mara", "feedback-mara", kind=ObjectKind.PERSON)
    owner = registry.get(tenant, op().owner_object_id, viewer)
    project = registry.get(tenant, op().grounded_object_ids[1], viewer)
    initial = commit_evidence(
        ledger,
        tenant,
        source="launch-scope-record",
        item="initial",
        content=(
            "Rook: Atlas scope confirmation is pending. Mara must confirm scope; "
            "no launch recorded."
        ),
    )
    bind_objects(registry, initial, (owner, project, actor), viewer)
    private_original = commit_evidence(
        ledger,
        tenant,
        source="private-feedback-original",
        item="hidden",
        content="Private source content cannot enter a public report's context.",
        compartments=frozenset({"ungranted-feedback-source"}),
    )
    model = FeedbackGapModel(require_state=change_state)
    identity = FeedbackIdentityModel(change_state=change_state)
    runtime = compose_runtime(
        connection_factory,
        model,
        identity_model=NoModel(),
        belief_reconciliation_model=identity,
        semantic_config=CONFIG,
        goal_gap_config=gap_config().model_copy(update={"bootstrap_max_characters": 16_000}),
        goal_gap_authorizer=lambda p, g: True,
        goal_gap_reader_authorizer=lambda p, g: True,
        goal_graph_reader_authorizer=lambda p, g: True,
        goal_gap_worker_authorizer=lambda p: True,
        goal_clarification_authorizer=lambda p, o: GoalDeclarationGrant(
            actor_object_id=actor.object_id
        ),
    )
    _start_run(retrieval, runtime.journal, tenant, viewer, initial, "feedback-goal")
    goal = goals.apply(
        tenant,
        RunId("feedback-goal"),
        viewer,
        (
            op(
                operation_evidence_ids=(initial.evidence_id,),
                supporting_evidence_ids=(initial.evidence_id,),
            ),
        ),
        expected_publication_sequence=0,
    ).versions[0]
    policy = GoalHostPolicy(
        principal=viewer,
        actor_object_id=actor.object_id,
        declaration_owner_object_ids=frozenset({owner.object_id}),
        clarification_owner_object_ids=frozenset({owner.object_id}),
        product_goal_owner_object_ids=frozenset({owner.object_id}),
    )
    http = ProductGoalApiHttpApp(runtime, bearer_secret=SecretStr(TOKEN), policy=policy)
    runner = ProofRunner(runtime, identity, CONFIG)
    maintenance = GoalFeedbackMaintenance(
        runtime,
        runner,
        owner_object_ids=frozenset({owner.object_id}),
        authorizer=lambda p, g: True,
    )

    def home():
        status, payload = invoke(http, path="/company/personal-goals")
        assert status == 200, payload
        return payload["core"]["items"]

    def ask():
        status, payload = invoke(
            http, path="/ask", method="POST", body={"question": "What needs me?"}
        )
        assert status == 200, payload
        return payload["visual_result"]["goal_ids"]

    assert maintenance.run_once(viewer).status == "idle"  # unrelated source backlog is preserved
    assert identity.calls == 0
    refreshed = runtime.goal_gap_worker.run_once(viewer, goal_ids=(goal.goal_id,))
    assert refreshed.processed == 1 and refreshed.failed == 0, (refreshed, model.failure)
    assert len(home()) == 1 and ask() == [goal.goal_id]
    receipts = []
    for index, text in enumerate(
        (
            "Atlas scope confirmation: I confirmed the scope with the team. "
            "Launch is not recorded.",
            "Correction: Atlas scope confirmation was withdrawn. Mara must confirm "
            "revised scope; launch is unknown.",
        )
    ):
        text += (
            f" Sources: {initial.evidence_id}, {private_original.evidence_id}, "
            "ev_00000000000000000000000000000000."
        )
        assessment = runtime.goal_gaps.get(viewer, goal.goal_id).current_gap
        record = runtime.goal_gaps._store.get_assessment(viewer, assessment.assessment_id)
        body = {
            "command_id": f"founder-response-{index}",
            "assessment_id": assessment.assessment_id,
            "goal_version_id": goal.version_id,
            "question_id": record.root_id,
            "response_text": text,
        }
        path = f"/goals/{goal.goal_id}/gap/clarifications"
        if report_api == "feedback":
            path = "/ask/feedback"
            body = {
                "command_id": f"founder-response-{index}",
                "text": text,
                "goal_id": goal.goal_id,
                "goal_version_id": goal.version_id,
                "kind": "correction" if index else "update",
            }
        mistaken = (
            body | {"goal_version_id": "old-goal-version"}
            if report_api == "feedback"
            else body | {"question_id": "unissued-question"}
        )
        if index == 0:
            grant = runtime.goal_clarifications._authorizer
            runtime.goal_clarifications._authorizer = None
            denied, safe = invoke(http, path=path, method="POST", body=mistaken)
            assert denied == 403 and safe == {
                "error": "feedback_denied" if report_api == "feedback" else "goal_gap_denied"
            }
            runtime.goal_clarifications._authorizer = grant
            rejected, feedback = invoke(http, path=path, method="POST", body=mistaken)
            assert rejected == 409 and (
                "Goal changed" if report_api == "feedback" else "Reopen the Goal"
            ) in str(feedback), feedback
        before_feedback = retrieval.freeze_snapshot(
            tenant, viewer, RunId(f"feedback-cutoff-{index}")
        )
        status, receipt = invoke(http, path=path, method="POST", body=body)
        assert status == 201, receipt
        assert invoke(http, path=path, method="POST", body=body) == (
            200,
            receipt | {"replayed": True},
        )
        original = runtime.evidence.get(tenant, receipt["evidence_id"], viewer)
        assert original.candidate.content == text
        assert original.candidate.author_locator == "person-object:" + str(actor.object_id)
        current_feedback = retrieval.freeze_snapshot(
            tenant, viewer, RunId(f"feedback-pending-{index}")
        )
        assert receipt["evidence_id"] not in load_feedback_sources(
            connection_factory, viewer, goal.goal_id, current_feedback
        )  # Saving alone cannot bypass native processing.
        with connection_factory() as connection:
            assert connection.execute(
                "SELECT status,identity_ready FROM evidence.route_outbox WHERE evidence_id=%s",
                (receipt["evidence_id"],),
            ).fetchone() == ("pending", False)
        # The later durable-return contract keeps the saved contribution visible while
        # explicitly withdrawing current guidance. Ask attention excludes stale requests.
        pending = home()
        assert len(pending) == 1 and ask() == []
        assert pending[0]["gap"]["freshness"] == "stale"
        assert pending[0]["latest_next"] is None
        assert {r["kind"] for r in pending[0]["relevance"]} == {"contribution"}
        assert (
            pending[0]["gap"]["clarification_replies"][0]["evidence_id"] == receipt["evidence_id"]
        )
        assert maintenance.run_once(viewer, goal_ids=("unselected-goal",)).status == "idle"
        other = viewer.model_copy(update={"principal_id": "another-principal"})
        assert maintenance.run_once(other, goal_ids=(goal.goal_id,)).status == "idle"
        public = viewer.model_copy(update={"compartments": frozenset()})
        assert maintenance.run_once(public, goal_ids=(goal.goal_id,)).status == "idle"
        denied = GoalFeedbackMaintenance(
            runtime,
            runner,
            owner_object_ids=frozenset({owner.object_id}),
            authorizer=lambda p, g: False,
        ).run_once(viewer, goal_ids=(goal.goal_id,))
        assert denied.status == "needs_attention" and denied.error == "feedback_scope_unavailable"
        wrong_owner = GoalFeedbackMaintenance(
            runtime,
            runner,
            owner_object_ids=frozenset({actor.object_id}),
            authorizer=lambda p, g: True,
        ).run_once(viewer, goal_ids=(goal.goal_id,))
        assert wrong_owner.status == "idle"
        assert identity.calls == index
        if index == 0:

            def after_publication(point):
                if point == "after_batch_receipt":
                    raise RuntimeError("interrupted before native acknowledgement")

            runner.fault = after_publication
            interrupted = maintenance.run_once(viewer, goal_ids=(goal.goal_id,), limit=1)
            assert interrupted.status == "failed" and interrupted.error == "RuntimeError", (
                interrupted,
                runner.failure,
            )
            assert identity.calls == 1
            # The batch is complete; the next ordinary poll finishes only acknowledgement.
            runner = ProofRunner(runtime, identity, CONFIG)
            maintenance = GoalFeedbackMaintenance(
                runtime,
                runner,
                owner_object_ids=frozenset({owner.object_id}),
                authorizer=lambda p, g: True,
            )
        if not change_state and index == 0:
            request_completed = maintenance._request_completed_refreshes
            calls = []

            def interrupted_scheduling(*args, calls=calls, request_completed=request_completed):
                calls.append(True)
                if len(calls) == 2:
                    raise RuntimeError("interrupted after acknowledgement before scheduling")
                return request_completed(*args)

            monkeypatch.setattr(maintenance, "_request_completed_refreshes", interrupted_scheduling)
            interrupted = maintenance.run_once(viewer, goal_ids=(goal.goal_id,), limit=1)
            assert interrupted.status == "needs_attention" and interrupted.processed == 1
            assert identity.calls == 1
            monkeypatch.setattr(maintenance, "_request_completed_refreshes", request_completed)
        processed = maintenance.run_once(viewer, goal_ids=(goal.goal_id,), limit=1)
        assert processed.status == "completed", (processed, runner.failure)
        assert processed.refreshes_requested == 1
        with connection_factory() as connection:
            assert connection.execute(
                "SELECT status FROM evidence.route_outbox WHERE evidence_id=%s",
                (receipt["evidence_id"],),
            ).fetchone() == ("published",)
        delivered = load_feedback_sources(
            connection_factory, viewer, goal.goal_id, current_feedback
        )
        assert receipt["evidence_id"] in delivered and initial.evidence_id in delivered
        assert private_original.evidence_id not in delivered
        assert "ev_00000000000000000000000000000000" not in delivered
        assert receipt["evidence_id"] not in load_feedback_sources(
            connection_factory, viewer, goal.goal_id, before_feedback
        )
        for unauthorized in (other, public):
            assert not load_feedback_sources(
                connection_factory, unauthorized, goal.goal_id, current_feedback
            )
        model.expected_initial_feedback = text
        refreshed = runtime.goal_gap_worker.run_once(viewer, goal_ids=(goal.goal_id,))
        assert refreshed.processed == 1 and refreshed.failed == 0, (refreshed, model.failure)
        after = runtime.goal_gaps.get(viewer, goal.goal_id)
        assert after.goal == goal
        assert receipt["evidence_id"] in after.current_gap.conditions[0].evidence_ids
        assert after.current_gap.conditions[0].status == ("satisfied" if index == 0 else "unknown")
        focus_status, focus = invoke(
            http, path=f"/goals/{goal.goal_id}/focus", query=b"context=brief"
        )
        assert (
            focus_status == 200 and focus["gap"]["assessment_id"] == after.current_gap.assessment_id
        )
        assert focus["gap"]["conditions"][0]["status"] == after.current_gap.conditions[0].status
        with connection_factory() as connection:
            assert connection.execute(
                "SELECT count(*) FROM semantic_runs.goal_gap_refreshes WHERE command_id=%s",
                (f"automatic:feedback:{receipt['evidence_id']}:{goal.goal_id}",),
            ).fetchone() == (1,)
        if processed.batch_ids:
            batch = runtime.assimilation_batches.get_batch(tenant, processed.batch_ids[0])
            assert (batch.terminal_outcome.object_state_receipt is not None) == change_state
            assert batch.terminal_outcome.goal_receipt is None
        assert runtime.evidence.get(tenant, receipt["evidence_id"], viewer) == original
        assert len(home()) == index and ask() == ([] if index == 0 else [goal.goal_id])
        before_idle = (identity.calls, model.calls)
        assert maintenance.run_once(viewer, goal_ids=(goal.goal_id,), limit=1).status == "idle"
        assert runtime.goal_gap_worker.run_once(viewer, goal_ids=(goal.goal_id,)).processed == 0
        assert (identity.calls, model.calls) == before_idle
        receipts.append(
            {
                "input": receipt,
                "processing": processed.model_dump(mode="json"),
                "assessment_id": after.current_gap.assessment_id,
                "condition_status": after.current_gap.conditions[0].status,
                "home_count": len(home()),
                "ask_goal_ids": ask(),
                "goal_version_unchanged": after.goal.version_id == goal.version_id,
            }
        )
    assert identity.calls == 2
    assert len(model.feedback_state_seen) == 2
    history = runtime.goal_gaps.history(viewer, goal.goal_id).assessments
    assert len(history) == 3
    assert [assessment.conditions[0].status for assessment in history] == [
        "unknown",
        "satisfied",
        "unknown",
    ]
    (tmp_path / "founder-feedback-cycle.json").write_text(
        json.dumps(receipts, default=str, indent=2)
    )


def test_committed_decision_ready_route_uses_same_native_feedback_processing(
    scenario, connection_factory
):
    from fyralis.app.decisions import DecisionCommitRequest
    from fyralis.app.goal_feedback_maintenance import GoalFeedbackMaintenance
    from tests.product.test_feedback_boundaries import decision_context

    service, viewer, actor, ledger = decision_context(scenario, connection_factory)
    model = FeedbackIdentityModel()
    runtime = compose_runtime(
        connection_factory,
        FeedbackGapModel(),
        identity_model=NoModel(),
        semantic_config=CONFIG,
        goal_gap_authorizer=lambda p, g: True,
    )
    owner = scenario[6]().owner_object_id
    interruptions = []

    def after_state(point):
        if point == "after_state_commit" and not interruptions:
            interruptions.append(point)
            raise RuntimeError("interrupted after native State commit")

    runner = ProofRunner(runtime, model, CONFIG, fault=after_state)
    maintenance = GoalFeedbackMaintenance(
        runtime,
        runner,
        owner_object_ids=frozenset({owner}),
        authorizer=lambda p, g: True,
    )
    command = DecisionCommitRequest(
        command_id="choose-for-feedback", expected_version=1, chosen_option_id="approve"
    )
    service.commit(viewer, "atlas-approval", command, actor_object_id=actor.object_id)
    receipt = service.committed_updates_for_goal(viewer, "atlas")[0]
    original = ledger.get(viewer.tenant_id, receipt["evidence_id"], viewer)
    assert "execution and effect on the goals are not established" in original.candidate.content
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT status,identity_ready FROM evidence.route_outbox WHERE evidence_id=%s",
            (receipt["evidence_id"],),
        ).fetchone() == ("pending", True)
    interrupted = maintenance.run_once(viewer, goal_ids=("atlas",), limit=1)
    assert interrupted.status == "failed" and model.calls == 1, (interrupted, runner.failure)
    held = maintenance.run_once(viewer, goal_ids=("atlas",), limit=1)
    assert held.status == "needs_attention"
    assert held.error == "existing_feedback_batch_requires_explicit_recovery"
    assert model.calls == 1  # polling cannot silently resume an unfinished or human-paused batch
    with connection_factory() as connection:
        event_id = connection.execute(
            "SELECT event_id FROM evidence.route_outbox WHERE evidence_id=%s",
            (receipt["evidence_id"],),
        ).fetchone()[0]
    # A test operator explicitly recovers the exact frozen native batch; no SQL receipt patching.
    recovered = runner.run(viewer, (receipt["evidence_id"],), route_event_ids=(event_id,))
    assert recovered.acknowledged and recovered.replayed
    batch = recovered.batch
    assert batch.terminal_outcome.object_state_receipt is not None
    assert batch.terminal_outcome.goal_receipt is None
    assert model.calls == 1
    scheduled = maintenance.run_once(viewer, goal_ids=("atlas",), limit=1)
    assert scheduled.status == "completed" and scheduled.refreshes_requested == 1
    assert maintenance.run_once(viewer, goal_ids=("atlas",), limit=1).status == "idle"
    assert model.calls == 1
    assert ledger.get(viewer.tenant_id, receipt["evidence_id"], viewer) == original


def test_bounded_completed_feedback_schedules_every_related_goal_before_reporting_done(
    scenario,
    connection_factory,
):
    from fyralis.app.decisions import DecisionCommitRequest, DecisionWriteRequest
    from fyralis.app.goal_feedback_maintenance import GoalFeedbackMaintenance
    from fyralis.semantic_loop import PostgresAuthorityBindingStore
    from tests.goals.test_decisions import binding, decision
    from tests.product.test_feedback_boundaries import decision_context

    service, viewer, actor, ledger = decision_context(scenario, connection_factory)
    tenant, _, sources, context, goals, start, op, retrieval, *_ = scenario
    second_context = start("second-related-goal")
    related = goals.apply(
        tenant,
        RunId("second-related-goal"),
        viewer,
        (
            op(goal_id="atlas-support", desired_state="Prepare Atlas release support."),
            op(goal_id="atlas-testing", desired_state="Verify Atlas release readiness.", ordinal=2),
        ),
        expected_publication_sequence=goals.load(
            tenant,
            viewer,
            second_context.snapshot,
        ).publication_sequence,
    ).versions
    second = related[0]
    ids = ("atlas", *(goal.goal_id for goal in related))
    PostgresAuthorityBindingStore(connection_factory).write(
        tenant,
        viewer,
        context.snapshot,
        command_id="authorize-related-goals",
        expected_version=0,
        binding=binding(
            binding_id="related-approval",
            subject_object_id=actor.object_id,
            target_goal_ids=ids,
            basis_evidence_ids=(sources[0].evidence_id,),
        ),
    )
    service.create(
        viewer,
        DecisionWriteRequest(
            command_id="request-related-goals",
            expected_version=0,
            decision=decision(
                decision_id="related-approval",
                authority_binding_id="related-approval",
                related_goal_ids=ids,
                basis_evidence_ids=(sources[0].evidence_id,),
            ),
        ),
    )
    service.commit(
        viewer,
        "related-approval",
        DecisionCommitRequest(
            command_id="choose-related-goals",
            expected_version=1,
            chosen_option_id="approve",
        ),
        actor_object_id=actor.object_id,
    )
    source = service.committed_updates_for_goal(viewer, second.goal_id)[0]["evidence_id"]
    original = ledger.get(tenant, source, viewer)

    class GapModel:
        calls = 0

        def deliberate(self, request):
            self.calls += 1
            if not request.search_results:
                return SemanticTurnResponse(
                    calls=(
                        SearchCall(
                            questions=("Prepare the declared release completion",),
                        ),
                    )
                )
            evidence = next(
                iter(
                    (
                        *request.context.visible_evidence,
                        *(
                            e
                            for result in request.search_results
                            for e in result.results.visible_evidence
                        ),
                    )
                )
            )
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text=evidence.content,
                                factual=True,
                                citation_handles=(evidence.handle,),
                            ),
                        ),
                        coverage_statement="Controlled source; completion is not established.",
                        goal_gap=GoalGapAnswerDetails(
                            brief=GoalGapBrief(
                                title="Prepare the declared release",
                                position="The original release is recorded; completion needs verification.",
                                basis_evidence=(evidence.handle,),
                            ),
                            conditions=(
                                GoalGapCondition(
                                    label="Completion",
                                    summary="Completion needs verification.",
                                    status="unknown",
                                    basis_evidence=(evidence.handle,),
                                ),
                            ),
                        ),
                    ),
                )
            )

    identity, gap_model = FeedbackIdentityModel(change_state=False), GapModel()
    runtime = compose_runtime(
        connection_factory,
        gap_model,
        identity_model=NoModel(),
        semantic_config=CONFIG,
        goal_gap_authorizer=lambda p, g: True,
        goal_gap_reader_authorizer=lambda p, g: True,
        goal_gap_worker_authorizer=lambda p: True,
    )
    feedback = GoalFeedbackMaintenance(
        runtime,
        SharedIdentityBatchRunner(runtime, identity, CONFIG),
        owner_object_ids=frozenset({second.owner_object_id}),
        authorizer=lambda p, g: True,
    )
    first = feedback.run_once(viewer, goal_ids=ids, limit=1)
    assert first.status == "pending" and first.pending, first
    assert first.processed == 1 and first.refreshes_requested == 1
    batch = runtime.assimilation_batches.get_batch(tenant, first.batch_ids[0])
    assert batch.terminal_outcome.disposition == "completed_no_change"
    bounded = feedback.run_once(viewer, goal_ids=ids, limit=1)
    assert bounded.status == "pending" and bounded.pending
    assert bounded.processed == 0 and bounded.refreshes_requested == 1
    resumed = feedback.run_once(viewer, goal_ids=ids, limit=1)
    assert resumed.status == "completed" and not resumed.pending
    assert resumed.processed == 0 and resumed.refreshes_requested == 1
    assert identity.calls == 1
    for goal_id in ids:
        with connection_factory() as connection:
            assert connection.execute(
                "SELECT count(*) FROM semantic_runs.goal_gap_refreshes WHERE command_id=%s",
                (f"automatic:feedback:{source}:{goal_id}",),
            ).fetchone() == (1,)
        maintained = runtime.goal_gap_worker.run_once(viewer, goal_ids=(goal_id,))
        assert maintained.processed == 1 and maintained.failed == 0, maintained
        assert runtime.goal_gaps.get(viewer, goal_id).current_gap.freshness == "current"
    assert feedback.run_once(viewer, goal_ids=ids, limit=1).status == "idle"
    assert runtime.goal_gap_worker.run_once(viewer, goal_ids=ids).processed == 0
    assert gap_model.calls == 6 and identity.calls == 1
    assert ledger.get(tenant, source, viewer) == original
    current = retrieval.freeze_snapshot(tenant, viewer, RunId("related-goals-final"))
    assert goals.load(tenant, viewer, current, goal_ids=ids[1:]).goals == related
