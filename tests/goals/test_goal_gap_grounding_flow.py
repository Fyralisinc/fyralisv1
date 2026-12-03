"""Current grounded field publication and provider-forbidden fresh-process readback."""

import json
import os
import subprocess
import sys

import pytest

from fyralis.answering import QuestionNotAnswered
from fyralis.answering.service import QuestionCoverageChanged
from fyralis.app import compose_runtime
from fyralis.foundation import RunId
from fyralis.objects import ObjectKind
from fyralis.retrieval import RetrievalError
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
from tests.goals.test_goal_store import scenario as scenario
from tests.retrieval.conftest import bind_objects, commit_evidence, register_object


class GroundedModel:
    def __init__(self):
        self.calls = 0

    def deliberate(self, turn):
        self.calls += 1
        if not turn.search_results:
            return SemanticTurnResponse(
                calls=(
                    SearchCall(
                        questions=(
                            "Atlas back-test cost 275 MB per evaluation",
                            "Anne led Atlas recruiting and described the interview stages",
                        )
                    ),
                )
            )
        contexts = (turn.context, *(x.results for x in turn.search_results))
        sources = {x.handle: x for c in contexts for x in c.visible_evidence}
        cost = next(x for x in sources.values() if "275 MB" in x.content)
        role = next(x for x in sources.values() if "Anne led" in x.content)
        person = next(x for c in contexts for x in c.resolved_objects if x.canonical_name == "Anne")
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(
                            text=cost.content, factual=True, citation_handles=(cost.handle,)
                        ),
                    ),
                    coverage_statement=(
                        "Reported cost and recruiting ownership; current staffing is unknown."
                    ),
                    goal_gap=GoalGapAnswerDetails(
                        brief=GoalGapBrief(
                            title="Launch Atlas",
                            position="Cost is reported; staffing remains unconfirmed.",
                            basis_evidence=(cost.handle,),
                        ),
                        conditions=(
                            GoalGapCondition(
                                label="Staffing and evaluation",
                                summary="Cost is reported; staffing remains unconfirmed.",
                                status="unknown",
                                basis_evidence=(cost.handle,),
                                interventions=(
                                    GoalGapIntervention(
                                        person=person.handle,
                                        kind="confirm",
                                        reason=role.content,
                                        action="Confirm the current recruiting handoff.",
                                        intended_effect="Clarify current staffing.",
                                        priority="uncertain",
                                        priority_reason="No current deadline is established.",
                                        basis_evidence=(role.handle,),
                                    ),
                                ),
                            ),
                        ),
                    ),
                ),
            )
        )


def test_current_gap_compiles_preserves_publishes_and_cold_replays(
    scenario,
    connection_factory,
    postgres_database_url,
    tmp_path,
):
    tenant, viewer, _, _, goals, _, operation, *_ = scenario
    goal = goals.apply(
        tenant, RunId("first"), viewer, (operation(),), expected_publication_sequence=0
    ).versions[0]
    model = GroundedModel()
    app = compose_runtime(
        connection_factory,
        model,
        goal_gap_authorizer=lambda p, g: True,
        goal_gap_reader_authorizer=lambda p, g: True,
        goal_gap_config=gap_config(),
    )
    owner = app.objects.get(tenant, goal.owner_object_id, viewer)
    person = register_object(app.objects, tenant, "Anne", "anne", kind=ObjectKind.PERSON)
    cost = commit_evidence(
        app.evidence,
        tenant,
        source="cost",
        item="1",
        content="Rook reports the Atlas back-test cost was 275 MB per evaluation.",
    )
    role = commit_evidence(
        app.evidence,
        tenant,
        source="role",
        item="1",
        content="For Rook, Anne led Atlas recruiting and described the interview stages.",
    )
    bind_objects(app.objects, cost, (owner,), viewer)
    bind_objects(app.objects, role, (owner, person), viewer)
    refresh = app.goal_gaps.request_refresh(viewer, goal.goal_id, "grounding-current")
    try:
        result = app.goal_gaps.run_refresh(viewer, refresh.refresh_id)
    except Exception:
        with connection_factory() as c:
            print(
                c.execute(
                    "SELECT terminal_outcome FROM semantic_runs.runs WHERE mode='question'"
                ).fetchall()
            )
        raise
    assert result.status == "completed" and model.calls == 2
    stored = app.goal_gaps._store.get_assessment(viewer, result.assessment_id)
    released = stored.released.answer
    assert len(released.segments) == 3
    assert released.segments[0].text == cost.candidate.content
    assert released.segments[1].text == released.goal_gap.brief.position
    assert released.segments[1].text == released.goal_gap.conditions[0].summary
    assert released.segments[-1].text == role.candidate.content
    assert released.segments[0].citations[0].evidence_id == cost.evidence_id
    assert released.segments[1].citations[0].evidence_id == cost.evidence_id
    assert released.segments[-1].citations[0].evidence_id == role.evidence_id
    assert released.goal_gap.conditions[0].status == "unknown"
    state = {
        "dsn": postgres_database_url,
        "principal": viewer.model_dump(mode="json"),
        "refresh_id": refresh.refresh_id,
        "assessment_id": result.assessment_id,
        "expected_answer": released.model_dump(mode="json"),
    }
    seed = tmp_path / "cold.json"
    seed.write_text(json.dumps(state))
    script = """
import json,sys,psycopg
from pathlib import Path
from fyralis.app import compose_runtime
from fyralis.foundation import PrincipalContext
from fyralis_evaluation.goals.gap_cases import gap_config
seed=json.loads(Path(sys.argv[1]).read_text())
class NoModel:
    def __getattr__(self,name):
        def fail(*a,**k):raise AssertionError('Provider forbidden: '+name)
        return fail
def connect():return psycopg.connect(seed['dsn'],options='-c default_transaction_read_only=on')
app=compose_runtime(
    connect,NoModel(),goal_gap_authorizer=lambda p,g:True,
    goal_gap_reader_authorizer=lambda p,g:True,goal_gap_config=gap_config())
principal=PrincipalContext.model_validate_json(json.dumps(seed['principal']))
r=app.goal_gaps.run_refresh(principal,seed['refresh_id'])
assert r.status=='completed' and r.assessment_id==seed['assessment_id']
answer=app.goal_gaps._store.get_assessment(principal,r.assessment_id).released.answer
assert answer.model_dump(mode='json')==seed['expected_answer']
print(json.dumps({'providers':0,'server_enforced_read_only':True,'answer_equal':True}))
"""
    replay = subprocess.run(
        [sys.executable, "-c", script, str(seed)],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert json.loads(replay.stdout) == {
        "providers": 0,
        "server_enforced_read_only": True,
        "answer_equal": True,
    }
    # The newly projected source retains the canonical fresh-authorization boundary.
    assert role.evidence_id in stored.released.receipt.evidence_ids
    with connection_factory() as c:
        original_acl = c.execute(
            "SELECT access_compartments FROM evidence.items WHERE evidence_id=%s",
            (str(role.evidence_id),),
        ).fetchone()[0]
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['hidden'] WHERE evidence_id=%s",
            (str(role.evidence_id),),
        )
    try:
        with pytest.raises((QuestionNotAnswered, QuestionCoverageChanged, RetrievalError)):
            app.answering.reauthorize(viewer, stored.released)
    finally:
        with connection_factory() as c:
            c.execute(
                "UPDATE evidence.items SET access_compartments=%s WHERE evidence_id=%s",
                (original_acl, str(role.evidence_id)),
            )
    app.answering.reauthorize(viewer, stored.released)
    assert model.calls == 2
