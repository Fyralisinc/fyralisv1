"""Shared assessment -> native correction -> saved actor read, without participant repair."""

import json
from datetime import UTC, datetime

from pydantic import SecretStr

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.foundation import RunId
from fyralis.objects import ObjectKind
from fyralis.product import ProductGoalApiHttpApp
from fyralis.providers.codex_cli import _parse_transport_response, _strict_output_schema
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    GoalGapAnswerDetails,
    GoalGapBrief,
    GoalGapCondition,
    SearchCall,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.goal_gap import GoalGapIntervention
from fyralis_evaluation.goals.gap_cases import gap_config
from tests.goals.test_goal_gap_worker import drain
from tests.goals.test_goal_store import scenario as scenario
from tests.product.test_goal_projections import TOKEN, invoke
from tests.retrieval.conftest import bind_objects, commit_evidence, register_object
from tests.support.answer_basis import authored_answer
from tests.support.semantic_loop_object_states import _start_run


def test_shared_interventions_reach_each_person_without_goal_tags_and_recover(
    scenario, connection_factory, tmp_path, monkeypatch
):
    tenant, viewer, _, _, store, _, op, retrieval, registry, ledger = scenario
    people = [
        register_object(registry, tenant, name, name.lower(), kind=ObjectKind.PERSON)
        for name in ("Priya", "Alex", "Morgan")
    ]
    owner = registry.get(tenant, op().owner_object_id, viewer)
    evidence = commit_evidence(
        ledger,
        tenant,
        source="launch-need",
        item="1",
        content=(
            "Rook: Atlas is waiting for Priya to confirm the launch scope "
            "and Alex to supply the certificate. "
            "Morgan attended; no task was assigned to Morgan."
        ),
    )
    bind_objects(registry, evidence, (owner, *people), viewer)

    class Model:
        calls = 0
        resolved = False

        def __init__(self):
            self.feedback = []
            self.answers = 0
            self.wire_rejections = []

        def deliberate(self, request):
            self.calls += 1
            if request.repair_scope:
                self.feedback.extend(i.code for i in request.repair_scope.issues)
            if not request.search_results:
                return SemanticTurnResponse(
                    calls=(
                        SearchCall(
                            questions=(
                                "All launch prerequisites complete"
                                if self.resolved
                                else "Atlas launch prerequisites Priya Alex",
                            )
                        ),
                    )
                )
            self.answers += 1
            sources = [
                *request.context.visible_evidence,
                *(e for r in request.search_results for e in r.results.visible_evidence),
            ]
            source = next(
                e
                for e in sources
                if ("All launch prerequisites" if self.resolved else "Atlas is waiting")
                in e.content
            )
            objects = {
                o.canonical_name: o.handle.token
                for o in (
                    *request.context.resolved_objects,
                    *(
                        o
                        for result in request.search_results
                        for o in result.results.resolved_objects
                    ),
                )
            }
            interventions = (
                []
                if self.resolved
                else [
                    {
                        "person": objects["Rook"] if self.answers == 1 else objects[name],
                        "kind": "act",
                        "reason": reason,
                        "action": action,
                        "intended_effect": "Release prerequisites can be met.",
                        "priority": "next",
                        "priority_reason": "Outstanding prerequisite; deadline unknown.",
                        "basis_evidence": [source.handle.token],
                    }
                    for name, reason, action in (
                        (
                            "Priya",
                            "Launch scope awaits Priya's confirmation.",
                            "Confirm the launch scope.",
                        ),
                        (
                            "Alex",
                            "The certificate is assigned to Alex.",
                            "Supply the required certificate.",
                        ),
                    )
                ]
            )
            # First proposal uses one issued non-Person, then corrects on real native feedback.
            if self.answers == 1:
                interventions = interventions[:1]
            content = source.content
            raw = {
                "calls": [
                    {
                        "tool": "answer",
                        "segments": [
                            {
                                "text": content,
                                "factual": True,
                                "citation_handles": [source.handle.token],
                            }
                        ],
                        "coverage_statement": "Controlled original records.",
                        "goal_gap": {
                            "brief": {
                                "title": "Launch Atlas",
                                "position": content,
                                "basis_evidence": [source.handle.token],
                            },
                            "conditions": [
                                {
                                    "label": "Launch prerequisites",
                                    "summary": content,
                                    "status": "satisfied" if self.resolved else "blocked",
                                    "basis_evidence": [source.handle.token],
                                    "interventions": interventions,
                                }
                            ],
                            "supporting_inquiries": [],
                            "next_review_at": None,
                            "review_reason": None,
                            "review_basis_evidence": [],
                        },
                    }
                ]
            }
            response = _parse_transport_response(
                request, json.dumps(authored_answer(raw, _strict_output_schema(request))).encode()
            )
            if self.answers == 1:
                # Wrong-kind wire references are contained before typed Goal admission.
                call = response.calls[0]
                assert call.goal_gap is None and call.segments[0].text == content
                self.wire_rejections.append(call.goal_gap_rejection)
            return response

    model = Model()
    runtime = compose_runtime(
        connection_factory,
        model,
        goal_gap_config=gap_config().model_copy(
            update={"max_semantic_repairs": 1, "bootstrap_max_characters": 30000}
        ),
        goal_gap_authorizer=lambda p, g: True,
        goal_gap_reader_authorizer=lambda p, g: True,
        goal_graph_reader_authorizer=lambda p, g: True,
        goal_gap_worker_authorizer=lambda p: True,
    )
    _start_run(retrieval, runtime.journal, tenant, viewer, evidence, "intervention-goal")
    goal = store.apply(
        tenant,
        RunId("intervention-goal"),
        viewer,
        (
            op(
                operation_evidence_ids=(evidence.evidence_id,),
                supporting_evidence_ids=(evidence.evidence_id,),
                standing="inferred",
            ),
        ),
        expected_publication_sequence=0,
    ).versions[0]
    owners = frozenset({goal.owner_object_id})

    def app(person):
        return ProductGoalApiHttpApp(
            runtime,
            bearer_secret=SecretStr(TOKEN),
            policy=GoalHostPolicy(
                principal=viewer,
                actor_object_id=person.object_id,
                product_goal_owner_object_ids=owners,
            ),
        )

    def personal(person):
        status, value = invoke(app(person), path="/company/personal-goals")
        assert status == 200, value
        return value["core"]["items"]

    assert personal(people[0]) == []
    result = runtime.goal_gap_worker.run_once(viewer, goal_ids=(goal.goal_id,))
    assert result.processed == 1 and result.failed == 0, result
    assert model.feedback == ["goal_gap_invalid"]
    assert len(model.wire_rejections) == 1
    assert len(model.wire_rejections[0].proposal_digest) == 64
    for person in people[:2]:
        items = personal(person)
        assert len(items) == 1 and items[0]["goal"]["standing"] == "inferred"
        assert items[0]["relevance"] == [
            {
                "kind": "intervention",
                "related_goal_id": None,
                "relation_type": None,
                "rationale": None,
            }
        ]
        needs = items[0]["gap"]["conditions"][0]["interventions"]
        mine = next(i for i in needs if i["person_id"] == person.object_id)
        assert mine["action"] and mine["reason"] and mine["intended_effect"]
        calls = model.calls
        ask_status, ask = invoke(
            app(person), path="/ask", method="POST", body={"question": "What needs me?"}
        )
        assert ask_status == 200, ask
        assert ask["visual_result"]["goal_ids"] == [goal.goal_id]
        assert ask["visual_result"]["reasons"][0]["reasons"] == [mine["reason"]]
        assert ask["visual_result"]["assessment_coverage_available"] is True
        assert "assessment_coverage" not in ask["visual_result"]
        status, coverage = invoke(app(person), path="/company/assessment-coverage")
        assert status == 200 and coverage["assessed_goals"] == 1
        assert model.calls == calls
    # Preserve native HTTP payloads for the controlled Home consumer check.
    for name, path in (
        ("personal", "/company/personal-goals"),
        ("focus", f"/goals/{goal.goal_id}/focus"),
        ("evidence", f"/evidence/{evidence.evidence_id}"),
    ):
        status, payload = invoke(app(people[0]), path=path)
        assert status == 200, payload
        (tmp_path / f"{name}.json").write_text(json.dumps(payload))
    assert personal(people[2]) == []
    assert (
        invoke(
            app(people[2]), path="/ask", method="POST", body={"question": "What needs attention?"}
        )[1]["visual_result"]["goal_ids"]
        == []
    )
    previous_authorizer = runtime.goal_gaps._reader_authorizer
    runtime.goal_gaps._reader_authorizer = lambda p, g: False
    assert personal(people[0]) == []
    runtime.goal_gaps._reader_authorizer = previous_authorizer
    calls = model.calls
    assert personal(people[0]) and model.calls == calls
    assert runtime.goal_gaps.get(viewer, goal.goal_id).goal == goal
    assert invoke(app(people[0]), path="/company/personal-goals", token="bad")[0] == 401
    update = commit_evidence(
        ledger,
        tenant,
        source="launch-done",
        item="1",
        content=(
            "Rook: All launch prerequisites are complete. Priya confirmed scope; "
            "Alex supplied the certificate. Morgan observed."
        ),
    )
    bind_objects(registry, update, (owner, *people), viewer)
    drain(runtime.goal_gap_worker._router, viewer)

    historical_reads = []
    reauthorize_saved = runtime.answering.reauthorize_saved

    def track_history(*args, **kwargs):
        historical_reads.append(args[1].receipt.request.goal_id)
        return reauthorize_saved(*args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(runtime.answering, "reauthorize_saved", track_history)
        assert personal(people[0]) == []
        assert historical_reads == []
    model.resolved = True
    result = runtime.goal_gap_worker.run_once(viewer, goal_ids=(goal.goal_id,))
    assert result.processed == 1 and result.failed == 0, result
    assert personal(people[0]) == personal(people[1]) == []
    assert runtime.goal_gaps.get(viewer, goal.goal_id).goal == goal
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM semantic_runs.person_goal_views").fetchone()[0] == 0


def test_latest_progress_and_required_counterpart_survive_delegated_assessment(
    scenario, connection_factory, monkeypatch
):
    tenant, viewer, _, _, store, _, op, retrieval, registry, ledger = scenario
    people = {
        name: register_object(registry, tenant, name, "counterpart-" + name, kind=ObjectKind.PERSON)
        for name in ("Priya", "Alex", "Morgan")
    }
    owner = registry.get(tenant, op().owner_object_id, viewer)
    early = commit_evidence(
        ledger,
        tenant,
        source="counterpart-early",
        item="1",
        source_created_at=datetime(2026, 8, 1, tzinfo=UTC),
        content=(
            "Rook: Atlas rollout must be ready. Priya owns delivery. "
            "Alex sponsors it. Morgan observes."
        ),
    )
    later = commit_evidence(
        ledger,
        tenant,
        source="counterpart-later",
        item="1",
        source_created_at=datetime(2026, 9, 17, tzinfo=UTC),
        content=(
            "Rook: On September17 Atlas pilot is running. Priya owns delivery. Alex asks Priya to "
            "confirm his proposed approval and escalation boundary with him. Morgan observes."
        ),
    )
    for evidence in (early, later):
        bind_objects(registry, evidence, (owner, *people.values()), viewer)

    class Model:
        calls = 0
        delegated = False

        def deliberate(self, request):
            self.calls += 1
            sources = [
                *request.context.visible_evidence,
                *(e for page in request.search_results for e in page.results.visible_evidence),
            ]
            marker = (
                "All remaining release decisions" if self.delegated else "Atlas pilot is running"
            )
            source = next((e for e in sources if marker in e.content), None)
            if source is None:
                return SemanticTurnResponse(calls=(SearchCall(questions=(marker,)),))
            objects = {o.canonical_name: o.handle for o in request.context.resolved_objects}
            for page in request.search_results:
                objects.update({o.canonical_name: o.handle for o in page.results.resolved_objects})
            actors = ("Priya",) if self.delegated else ("Priya", "Alex")
            actions = {
                "Priya": "Finish the remaining readiness checks."
                if self.delegated
                else "Confirm the approval and escalation boundary with Alex.",
                "Alex": "Clarify your proposed approval and escalation boundary with Priya.",
            }
            brief = (
                "On September18 the pilot is running and authority is clarified; Priya owns the "
                "remaining readiness checks."
                if self.delegated
                else "On September17 the pilot is running; Priya and Alex need to confirm the "
                "approval and escalation boundary."
            )
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text=source.content, factual=True, citation_handles=(source.handle,)
                            ),
                        ),
                        coverage_statement="Controlled dated reports; no current urgency asserted.",
                        goal_gap=GoalGapAnswerDetails(
                            brief=GoalGapBrief(
                                title="Complete Atlas rollout",
                                position=brief,
                                basis_evidence=(source.handle,),
                            ),
                            conditions=(
                                GoalGapCondition(
                                    label="Rollout readiness",
                                    summary=brief,
                                    status="unknown",
                                    basis_evidence=(source.handle,),
                                    interventions=tuple(
                                        GoalGapIntervention(
                                            person=objects[name],
                                            kind="act" if self.delegated else "confirm",
                                            reason=(
                                                "The later report delegates all remaining "
                                                "release decisions to Priya."
                                                if self.delegated
                                                else "The report explicitly requires this "
                                                "person's input to clarify the proposed boundary "
                                                "while Priya retains delivery ownership."
                                            ),
                                            action=actions[name],
                                            intended_effect="Clarify who can advance the rollout.",
                                            priority="next",
                                            priority_reason=(
                                                "Dated report; no present deadline established."
                                            ),
                                            basis_evidence=(source.handle,),
                                        )
                                        for name in actors
                                    ),
                                ),
                            ),
                        ),
                    ),
                )
            )

    model = Model()
    runtime = compose_runtime(
        connection_factory,
        model,
        goal_gap_config=gap_config(),
        goal_gap_authorizer=lambda p, g: True,
        goal_gap_reader_authorizer=lambda p, g: True,
        goal_graph_reader_authorizer=lambda p, g: True,
        goal_gap_worker_authorizer=lambda p: True,
    )
    _start_run(retrieval, runtime.journal, tenant, viewer, early, "counterpart-goal")
    goal = store.apply(
        tenant,
        RunId("counterpart-goal"),
        viewer,
        (
            op(
                desired_state="Atlas rollout is ready.",
                operation_evidence_ids=(early.evidence_id,),
                supporting_evidence_ids=(early.evidence_id,),
                standing="inferred",
            ),
        ),
        expected_publication_sequence=0,
    ).versions[0]

    def app(name):
        return ProductGoalApiHttpApp(
            runtime,
            bearer_secret=SecretStr(TOKEN),
            policy=GoalHostPolicy(
                principal=viewer,
                actor_object_id=people[name].object_id,
                product_goal_owner_object_ids=frozenset({goal.owner_object_id}),
            ),
        )

    refreshed = runtime.goal_gap_worker.run_once(viewer, goal_ids=(goal.goal_id,))
    assert refreshed.processed == 1 and refreshed.failed == 0
    for name in ("Priya", "Alex"):
        status, value = invoke(app(name), path="/company/personal-goals")
        assert status == 200 and len(value["core"]["items"]) == 1
        saved = value["core"]["items"][0]["gap"]
        assert "September17" in saved["brief"]["position"]
        assert "pilot is running" in saved["conditions"][0]["summary"]
        assert later.evidence_id in saved["conditions"][0]["evidence_ids"]
        assert invoke(app(name), path="/ask", method="POST", body={"question": "What needs me?"})[
            1
        ]["visual_result"]["goal_ids"] == [goal.goal_id]
    unrelated_reads = []
    get_gap = runtime.goal_gaps.get

    def record_gap_read(*args, **kwargs):
        unrelated_reads.append(args[1])
        return get_gap(*args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(runtime.goal_gaps, "get", record_gap_read)
        assert invoke(app("Morgan"), path="/company/personal-goals")[1]["core"]["items"] == []
    # A witness to the source is not a candidate for another person's intervention.
    # Avoid the expensive reauthorization without changing the positive/denied paths.
    assert unrelated_reads == []
    with monkeypatch.context() as patch:
        patch.setattr(runtime.goal_gaps, "_reader_authorizer", lambda p, g: False)
        assert invoke(app("Priya"), path="/company/personal-goals")[1]["core"]["items"] == []
    # The candidate shortcut never replaces fresh authorization, and restored
    # authority makes the same issued intervention usable again.
    assert len(invoke(app("Priya"), path="/company/personal-goals")[1]["core"]["items"]) == 1
    delegated = commit_evidence(
        ledger,
        tenant,
        source="counterpart-delegated",
        item="1",
        source_created_at=datetime(2026, 9, 18, tzinfo=UTC),
        content=(
            "Rook: On September18 Alex clarified the authority boundary. "
            "All remaining release decisions are delegated to Priya. "
            "The Atlas pilot is running; Priya will finish readiness checks. Morgan observes."
        ),
    )
    bind_objects(registry, delegated, (owner, *people.values()), viewer)
    drain(runtime.goal_gap_worker._router, viewer)
    model.delegated = True
    refreshed = runtime.goal_gap_worker.run_once(viewer, goal_ids=(goal.goal_id,))
    assert refreshed.processed == 1 and refreshed.failed == 0
    assert invoke(app("Alex"), path="/company/personal-goals")[1]["core"]["items"] == []
    assert len(invoke(app("Priya"), path="/company/personal-goals")[1]["core"]["items"]) == 1
