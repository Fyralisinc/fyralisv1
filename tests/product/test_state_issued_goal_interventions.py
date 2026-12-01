"""State-issued identities and original sources survive wire, publication and saved reads."""

import json

import pytest
from pydantic import SecretStr

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.foundation import HandleKind, RunId
from fyralis.objects import ObjectKind
from fyralis.product import ProductGoalApiHttpApp
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_cli import _parse_transport_call, _strict_output_schema
from fyralis.retrieval import PostgresRetrieval, make_run_handle
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    GoalGapAnswerDetails,
    GoalGapBrief,
    GoalGapCondition,
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    SearchCall,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.goal_gap import GoalGapIntervention
from fyralis.semantic_loop.object_states import make_object_local_state_support_mutation
from fyralis_evaluation.goals.gap_cases import gap_config
from tests.goals.test_goal_store import scenario as scenario
from tests.product.test_goal_projections import TOKEN, invoke
from tests.retrieval.conftest import bind_objects, commit_evidence, register_object
from tests.support.semantic_loop_object_states import _start_run
from tests.support.semantic_loop_state_discovery import seed


@pytest.mark.parametrize("corroborating", [False, True])
def test_state_issued_person_survives_saved_gap_reads(
    scenario, connection_factory, monkeypatch, corroborating
):
    tenant, viewer, _, _, store, _, op, _, registry, ledger = scenario
    person = register_object(registry, tenant, "Priya", "priya", kind=ObjectKind.PERSON)
    owner = registry.get(tenant, op().owner_object_id, viewer)
    evidence = commit_evidence(
        ledger,
        tenant,
        source="cobalt",
        item="1",
        content="Rook: Cobalt export launch requires Priya to confirm release scope.",
    )
    bind_objects(registry, evidence, (owner,), viewer)
    establishing_source = seed(
        connection_factory,
        ledger,
        registry,
        tenant,
        owner,
        "Rook launch Atlas requires Priya to confirm release scope.",
        viewer=viewer,
        participants=(person,),
    )
    state_source = establishing_source
    if corroborating:
        state_source = commit_evidence(
            ledger,
            tenant,
            source="independent-scope-report",
            item="1",
            content="Rook launch Atlas still requires Priya to confirm release scope.",
        )
        bind_objects(registry, state_source, (owner, person), viewer)
        context = _start_run(
            PostgresRetrieval(connection_factory),
            PostgresRunJournal(connection_factory),
            tenant,
            viewer,
            state_source,
            "scope-corroboration",
        )
        state_store = PostgresObjectLocalStateStore(connection_factory)
        target = state_store.load(tenant, viewer, context.snapshot, (owner.object_id,)).targets[0]
        support = make_object_local_state_support_mutation(
            operation_ordinal=1,
            object_id=owner.object_id,
            expected_object_version=target.object_version,
            entry_version_id=target.current.active_entries[0].entry_version_id,
            evidence_id=state_source.evidence_id,
            access_scope_digest=context.snapshot.access_scope_digest,
        )
        state_store.apply_effects(
            tenant, RunId("scope-corroboration"), viewer, (), supports=(support,)
        )
    # The Goal's initial original does not bind Priya. Her role is in native company State.
    _start_run(
        PostgresRetrieval(connection_factory),
        PostgresRunJournal(connection_factory),
        tenant,
        viewer,
        evidence,
        "cobalt-goal",
    )
    goal = store.apply(
        tenant,
        RunId("cobalt-goal"),
        viewer,
        (
            op(
                desired_state="Launch Cobalt export",
                operation_evidence_ids=(evidence.evidence_id,),
                supporting_evidence_ids=(evidence.evidence_id,),
            ),
        ),
        expected_publication_sequence=0,
    ).versions[0]

    class Model:
        calls = 0

        def __init__(self):
            self.feedback = []

        def deliberate(self, request):
            self.calls += 1
            if not request.search_results:
                return SemanticTurnResponse(calls=(SearchCall(questions=("Cobalt export",)),))
            p = next(o for o in request.context.resolved_objects if o.canonical_name == "Priya")
            source_handle = make_run_handle(
                tenant, request.context.snapshot, HandleKind.EVIDENCE, str(state_source.evidence_id)
            )
            establishing_handle = make_run_handle(
                tenant,
                request.context.snapshot,
                HandleKind.EVIDENCE,
                str(establishing_source.evidence_id),
            )
            assert source_handle not in request.model_evidence_handles
            assert any(
                source_handle
                in (
                    entry.corroborating_evidence_handles
                    if corroborating
                    else entry.supporting_evidence_handles
                )
                for state in request.object_local_states
                for entry in state.entries
            )
            entry_version = next(
                entry.entry_version_id
                for state in request.object_local_states
                for entry in state.entries
                if establishing_handle in entry.supporting_evidence_handles
            )
            if request.repair_scope is not None:
                self.feedback.extend(issue.code for issue in request.repair_scope.issues)
            provider = CodexCliProvider(CodexCliConfig())
            payload = provider.render_payload(request)
            assert any(
                o["handle"] == p.handle.token and o["canonical_name"] == "Priya"
                for o in payload["record_catalog"]["objects"]
            )
            assert source_handle.token in json.dumps(_strict_output_schema(request))
            call = AnswerCall(
                segments=(
                    AnswerSegment(
                        text=state_source.candidate.content,
                        factual=True,
                        citation_handles=tuple(dict.fromkeys((establishing_handle, source_handle))),
                        state_entry_version_ids=(entry_version,)
                        if request.repair_scope is not None
                        else (),
                    ),
                ),
                coverage_statement="Controlled original and company State.",
                goal_gap=GoalGapAnswerDetails(
                    brief=GoalGapBrief(
                        title="Launch Cobalt export",
                        position="Release scope awaits Priya's confirmation.",
                        basis_evidence=(source_handle,),
                    ),
                    conditions=(
                        GoalGapCondition(
                            label="Release scope",
                            summary="Scope awaits confirmation.",
                            status="blocked",
                            basis_evidence=(source_handle,),
                            interventions=(
                                GoalGapIntervention(
                                    person=p.handle,
                                    kind="confirm",
                                    reason="Priya is assigned the scope confirmation.",
                                    action="Confirm release scope.",
                                    intended_effect="Release proceeds with agreed scope.",
                                    priority="next",
                                    priority_reason="No deadline established.",
                                    basis_evidence=(source_handle,),
                                ),
                            ),
                        ),
                    ),
                ),
            )

            def wire(value):
                if isinstance(value, dict):
                    if set(value) == {"kind", "token"}:
                        return value["token"]
                    return {key: wire(item) for key, item in value.items()}
                if isinstance(value, list):
                    return [wire(item) for item in value]
                return value

            decoded = _parse_transport_call(request, "answer", wire(call.model_dump(mode="json")))
            assert decoded.goal_gap_rejection is None
            return SemanticTurnResponse(calls=(decoded,))

    model = Model()
    runtime = compose_runtime(
        connection_factory,
        model,
        goal_gap_config=gap_config().model_copy(
            update={"search_max_results": 1, "max_semantic_repairs": 1}
        ),
        goal_gap_authorizer=lambda p, g: True,
        goal_gap_reader_authorizer=lambda p, g: True,
        goal_graph_reader_authorizer=lambda p, g: True,
        goal_gap_worker_authorizer=lambda p: True,
    )
    errors = []
    original_refresh = runtime.goal_gaps.run_refresh

    def checked_refresh(*args, **kwargs):
        try:
            return original_refresh(*args, **kwargs)
        except Exception as error:
            errors.append(repr(error))
            raise

    monkeypatch.setattr(runtime.goal_gaps, "run_refresh", checked_refresh)
    result = runtime.goal_gap_worker.run_once(viewer, goal_ids=(goal.goal_id,))
    assert result.processed == 1 and result.failed == 0, (errors, model.feedback)
    assert "answer_state_basis_not_declared" in model.feedback
    view = runtime.goal_gaps.get(viewer, goal.goal_id)
    saved = runtime.goal_gaps._store.get_assessment(viewer, view.current_gap.assessment_id)
    receipt = saved.released.receipt
    handle = make_run_handle(
        tenant, receipt.inputs.exposure.snapshot, HandleKind.OBJECT, str(person.object_id)
    )
    assert handle not in {o.handle for o in receipt.inputs.exposure.objects}
    assert state_source.evidence_id not in {e.evidence_id for e in receipt.inputs.exposure.evidence}
    assert state_source.evidence_id in receipt.inputs.evidence_ids
    assert person.object_id in receipt.inputs.object_ids
    calls = model.calls
    gap = runtime.goal_gaps.get(viewer, goal.goal_id)
    assert gap.current_gap.brief.evidence_ids == (str(state_source.evidence_id),)
    assert gap.current_gap.conditions[0].evidence_ids == (str(state_source.evidence_id),)
    assert gap.current_gap.conditions[0].interventions[0].person_id == person.object_id
    assert (
        runtime.goal_gaps.history(viewer, goal.goal_id).assessments[0].conditions
        == gap.current_gap.conditions
    )
    app = ProductGoalApiHttpApp(
        runtime,
        bearer_secret=SecretStr(TOKEN),
        policy=GoalHostPolicy(
            principal=viewer,
            actor_object_id=person.object_id,
            product_goal_owner_object_ids=frozenset({owner.object_id}),
        ),
    )
    for path, method, body in (
        (f"/goals/{goal.goal_id}/focus", "GET", None),
        ("/company/personal-goals", "GET", None),
        ("/ask", "POST", {"question": "What needs me?"}),
        ("/ask", "POST", {"question": "Show saved assessment", "goal_id": goal.goal_id}),
    ):
        status, value = invoke(app, path=path, method=method, body=body)
        assert status == 200, value
        if path == "/company/personal-goals":
            assert value["core"]["items"][0]["goal"]["goal_id"] == goal.goal_id
        if body and body.get("question") == "Show saved assessment":
            assert value["summary_segment"]["text"] == "Release scope awaits Priya's confirmation."
            assert [c["evidence_id"] for c in value["summary_segment"]["citations"]] == [
                str(state_source.evidence_id)
            ]
            assert value["segments"] == [
                s.model_dump(mode="json") for s in gap.current_gap.answer.segments
            ]
            assert gap.current_gap.answer.rendered_text in value["answer"]
            assert "Saved assessment: current" in value["coverage_statement"]
    assert model.calls == calls
    # Revoke only State's original support, outside the initially exposed Object list.
    with connection_factory() as connection:
        prior = connection.execute(
            "SELECT access_compartments FROM evidence.items WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(state_source.evidence_id)),
        ).fetchone()[0]
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['restricted']::text[] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(state_source.evidence_id)),
        )
    assert runtime.goal_gaps.get(viewer, goal.goal_id).current_gap.freshness != "current"
    _, denied = invoke(
        app,
        path="/ask",
        method="POST",
        body={
            "question": "Show saved assessment",
            "goal_id": goal.goal_id,
        },
    )
    assert "summary_segment" not in denied
    assert "Release scope awaits Priya's confirmation." not in json.dumps(denied)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=%s "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (prior, str(tenant), str(state_source.evidence_id)),
        )
    assert runtime.goal_gaps.get(viewer, goal.goal_id).current_gap.freshness == "current"
    assert model.calls == calls
