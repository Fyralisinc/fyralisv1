"""Current views share native inquiry progress; historical receipts remain exact."""

import json
import os
import subprocess
import sys
from pathlib import Path

from psycopg.rows import dict_row

from fyralis.answering import GoalNextResolveRequest
from fyralis.app.goal_declarations import (
    CreateGoalRequest,
    GoalDeclarationGrant,
    GoalDeclarationService,
)
from fyralis.foundation import EvidenceId, RunId
from fyralis.objects import ObjectKind
from fyralis.semantic_loop import (
    InvestigationDecisionEffect,
    InvestigationDisposition,
    InvestigationOpenEffect,
    PostgresInvestigationStore,
    normalize_investigation_question,
)
from tests.goals.test_goal_next_maintenance import maintained as maintained
from tests.retrieval.conftest import register_object
from tests.support.semantic_loop_object_states import _start_run

QUESTION = "When will the certificate be issued?"
OLD = "Issuer confirmation."
NEED = "Confirm the remaining lab prerequisite and its delivery window."
ACCOUNT = "An authored progress report narrows the remaining prerequisite."


def prepare_current_case(app, model, reader, goal):
    """Use native publication and Goal writers, never fabricated saved read responses."""
    with app.connect() as c:
        source = c.execute(
            "SELECT evidence_id FROM evidence.items WHERE tenant_id=%s "
            "AND source_item_key='readiness' ORDER BY evidence_sequence DESC LIMIT 1",
            (str(reader.tenant_id),),
        ).fetchone()[0]
    _start_run(
        app.retrieval,
        app.journal,
        reader.tenant_id,
        reader,
        app.evidence.get(reader.tenant_id, EvidenceId(source), reader),
        "current-view-opening",
    )
    store = PostgresInvestigationStore(app.connect)
    opening = InvestigationOpenEffect(
        effect_ordinal=1,
        question=QUESTION,
        normalized_question=normalize_investigation_question(QUESTION),
        materiality="Certificate absence blocks launch.",
        resolution_need=OLD,
        focus_object_ids=(goal.owner_object_id,),
        seed_evidence_ids=(EvidenceId(source),),
        input_evidence_ids=(EvidenceId(source),),
        input_object_ids=(goal.owner_object_id,),
        access_compartments=(),
        novelty_reason="No equivalent native inquiry exists.",
    )
    written = store.apply_effects(
        reader.tenant_id,
        RunId("current-view-opening"),
        (opening,),
        (),
        max_open=100,
        inactivity_window=100,
        principal=reader,
    )
    identifier = written.opened_investigation_ids[0]
    actor = register_object(
        app.objects, reader.tenant_id, "Pilot author", "current-view-actor", kind=ObjectKind.PERSON
    )
    declarations = GoalDeclarationService(
        app.connect, authorizer=lambda p, o: GoalDeclarationGrant(actor_object_id=actor.object_id)
    )
    other = declarations.create(
        reader,
        CreateGoalRequest(
            command_id="current-view-other-goal",
            owner_object_id=goal.owner_object_id,
            desired_state="Atlas has an agreed certificate-dependent launch window.",
        ),
    ).goal

    runs = []
    for index, g in enumerate((goal, other)):
        gap = app.goal_gaps.refresh(reader, g.goal_id, f"current-gap-{index}")
        command = GoalNextResolveRequest(
            command_id=f"current-next-{index}",
            expected_goal_version_id=g.version_id,
            expected_gap_assessment_id=gap.assessment_id,
        )
        resolved = app.goal_next.resolve(reader, g.goal_id, command)
        assert resolved.status == "completed", resolved.model_dump(mode="json")
        runs.append((g, resolved))
    return identifier, source, opening, runs


def progress_case(app, reader, identifier, source, opening):
    with app.connect() as c:
        sequence = c.execute(
            "SELECT last_evaluated_evidence_sequence FROM semantic_runs.investigations "
            "WHERE investigation_id=%s",
            (identifier,),
        ).fetchone()[0]
    _start_run(
        app.retrieval,
        app.journal,
        reader.tenant_id,
        reader,
        app.evidence.get(reader.tenant_id, EvidenceId(source), reader),
        "current-view-progress",
    )
    return PostgresInvestigationStore(app.connect).apply_effects(
        reader.tenant_id,
        RunId("current-view-progress"),
        (
            opening.model_copy(
                update={
                    "reviewed_investigation_ids": (identifier,),
                    "reuse_investigation_id": identifier,
                    "novelty_reason": None,
                }
            ),
        ),
        (
            InvestigationDecisionEffect(
                effect_ordinal=2,
                investigation_id=identifier,
                disposition=InvestigationDisposition.KEEP_OPEN,
                reason=ACCOUNT,
                evidence_ids=(EvidenceId(source),),
                matched_evidence_sequence=sequence,
                working_state=ACCOUNT,
                next_needed=NEED,
            ),
        ),
        max_open=100,
        inactivity_window=100,
        principal=reader,
    )


def rows(connect, table):
    with connect() as c, c.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT * FROM " + table + " ORDER BY 1,2")
        return cur.fetchall()


def test_two_goals_share_current_progress_and_keep_history_through_restart(maintained):
    app, model, reader, goal = maintained
    identifier, source, opening, runs = prepare_current_case(app, model, reader, goal)
    frozen = {
        t: rows(app.connect, t)
        for t in (
            "semantic_runs.goal_gap_assessments",
            "semantic_runs.goal_next_runs",
            "evidence.items",
            "semantic_runs.goal_versions",
        )
    }
    calls = len(model.requests)
    progress_case(app, reader, identifier, source, opening)
    for g, nxt in runs:
        current = app.goal_next.read(reader, g.goal_id, nxt.run_id)
        view = getattr(current, "current_inquiry", None)
        assert view is not None, "Current Next must expose canonical inquiry progress"
        assert view.next_needed == NEED and view.working_state == ACCOUNT
        assert current.answer.goal_next.recommendation.resolution_need == OLD
        assert current.proposal_digest == nxt.proposal_digest
        gap = app.goal_gaps.get(reader, g.goal_id).current_gap
        assert gap.supporting_questions[0].current.next_needed == NEED
        assert (
            app.goal_gaps.history(reader, g.goal_id).assessments[0].supporting_questions[0].current
            is None
        )
    import pytest

    from fyralis.answering import PostgresGoalGapStore
    from fyralis.app.learning_goals import GoalLearningReader
    from fyralis.answering import QuestionInputsChanged

    context = GoalLearningReader(
        app.connect,
        app.retrieval,
        app.goals,
        app.answering,
        gap_authorizer=lambda p, g: True,
        next_authorizer=lambda p, g: True,
    ).load(reader, (goal.owner_object_id,))
    assert len(context.goals) == 2
    for lead in context.goals:
        assert lead.next_proposal["current_inquiry"]["next_needed"] == NEED
        assert "resolution_need" not in lead.next_proposal["recommendation"]
    saved = (
        PostgresGoalGapStore(app.connect)
        .get_assessment(reader, runs[0][1].gap_assessment_id)
        .released
    )
    with pytest.raises(QuestionInputsChanged, match="question inquiry input changed"):
        app.answering.reauthorize(reader, saved)
    app.answering.reauthorize(reader, saved, require_current_coverage=False)
    assert frozen == {t: rows(app.connect, t) for t in frozen}
    assert len(model.requests) == calls
    with app.connect() as connection:
        dsn = connection.info.dsn
    payload = {
        "reader": reader.model_dump(mode="json"),
        "runs": [(g.goal_id, n.run_id) for g, n in runs],
        "dsn": dsn,
        "need": NEED,
    }
    # A fresh process opens the same native rows with provider dispatch forbidden.
    script = """import json,sys,psycopg
from fyralis.app import compose_runtime
from fyralis.foundation import PrincipalContext
from fyralis_evaluation.goals.gap_cases import gap_config
class Forbidden:
 def deliberate(self,*a,**k):raise AssertionError('provider forbidden on restart')
d=json.loads(sys.stdin.read());connect=lambda:psycopg.connect(d['dsn'])
app=compose_runtime(connect,Forbidden(),goal_gap_config=gap_config(),
 goal_gap_authorizer=lambda p,g:True,goal_next_authorizer=lambda p,g:True)
p=PrincipalContext.model_validate_json(json.dumps(d['reader']))
for gid,rid in d['runs']:
 assert app.goal_next.read(p,gid,rid).current_inquiry.next_needed==d['need']
 assert app.goal_gaps.get(p,gid).current_gap.supporting_questions[0].current.next_needed==d['need']
print('native restart current/history pass')
"""
    completed = subprocess.run(
        [sys.executable, "-c", script],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        timeout=45,
        check=False,
        env={
            **os.environ,
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONPATH": os.pathsep.join(
                (
                    str(Path(__file__).resolve().parents[2] / "src"),
                    str(Path(__file__).resolve().parents[2]),
                )
            ),
        },
    )
    assert completed.returncode == 0, completed.stderr
    assert "restart current/history pass" in completed.stdout


def test_current_inquiry_checks_support_identity_tenant_and_closure(maintained):
    app, model, reader, goal = maintained
    identifier, source, opening, runs = prepare_current_case(app, model, reader, goal)
    progress_case(app, reader, identifier, source, opening)
    from fyralis.app.learning_goals import GoalLearningReader

    learning = GoalLearningReader(
        app.connect,
        app.retrieval,
        app.goals,
        app.answering,
        gap_authorizer=lambda p, g: True,
        next_authorizer=lambda p, g: True,
    )
    context = learning.load(reader, (goal.owner_object_id,))
    assert context is not None and all(g.next_proposal for g in context.goals)
    store = PostgresInvestigationStore(app.connect)
    assert store.read_current(reader, (identifier, identifier))[0].next_needed == NEED
    assert len(store.read_current(reader, (identifier, identifier))) == 1
    assert (
        store.read_current(
            reader.model_copy(update={"tenant_id": "another-tenant"}), (identifier,)
        )[0].status
        == "unavailable"
    )
    with app.connect() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['private'] WHERE evidence_id=%s",
            (source,),
        )
    hidden = store.read_current(reader, (identifier,))[0]
    assert hidden.status == "unavailable" and hidden.question is None and hidden.next_needed is None
    # Historical reads must still lose access when original support is revoked.
    import pytest

    from fyralis.answering import PostgresGoalGapStore, QuestionAnsweringError
    from fyralis.retrieval import RetrievalError
    from fyralis.semantic_loop import SemanticRunConflict

    saved = (
        PostgresGoalGapStore(app.connect)
        .get_assessment(reader, runs[0][1].gap_assessment_id)
        .released
    )
    with pytest.raises((QuestionAnsweringError, RetrievalError, SemanticRunConflict)):
        app.answering.reauthorize(reader, saved, require_current_coverage=False)
    assert app.goal_gaps.get(reader, goal.goal_id).current_gap.freshness == "unavailable"
    with app.connect() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] WHERE evidence_id=%s",
            (source,),
        )
    assert store.read_current(reader, (identifier,))[0].next_needed == NEED
    # A current writer identity with private defining evidence must not leak via old receipts.
    from tests.retrieval.conftest import commit_evidence

    private = commit_evidence(
        app.evidence,
        reader.tenant_id,
        source="current-identity",
        item="private",
        content="Private defining record for this test reviewer.",
        compartments=frozenset({"identity-private"}),
    )
    person = register_object(
        app.objects,
        reader.tenant_id,
        "Restricted writer",
        "current-private-writer",
        kind=ObjectKind.PERSON,
    )
    with app.connect() as c:
        original_ids = c.execute(
            "SELECT input_object_ids FROM semantic_runs.investigations WHERE investigation_id=%s",
            (identifier,),
        ).fetchone()[0]
        c.execute(
            "INSERT INTO objects.identity_definition_support(tenant_id,object_id,evidence_ids) "
            "VALUES(%s,%s,%s)",
            (str(reader.tenant_id), str(person.object_id), [str(private.evidence_id)]),
        )
        c.execute(
            "UPDATE semantic_runs.investigations SET input_object_ids=%s WHERE investigation_id=%s",
            ([*original_ids, str(person.object_id)], identifier),
        )
    assert store.read_current(reader, (identifier,))[0].status == "unavailable"
    with pytest.raises(PermissionError, match="inquiry inputs"):
        learning.authorize(reader, context)
    with app.connect() as c:
        c.execute(
            "UPDATE semantic_runs.investigations SET input_object_ids=%s WHERE investigation_id=%s",
            (original_ids, identifier),
        )
    assert store.read_current(reader, (identifier,))[0].next_needed == NEED
    learning.authorize(reader, context)
    with app.connect() as c:
        sequence = c.execute(
            "SELECT last_evaluated_evidence_sequence FROM semantic_runs.investigations "
            "WHERE investigation_id=%s",
            (identifier,),
        ).fetchone()[0]
    _start_run(
        app.retrieval,
        app.journal,
        reader.tenant_id,
        reader,
        app.evidence.get(reader.tenant_id, EvidenceId(source), reader),
        "current-view-reject",
    )
    store.apply_effects(
        reader.tenant_id,
        RunId("current-view-reject"),
        (),
        (
            InvestigationDecisionEffect(
                effect_ordinal=1,
                investigation_id=identifier,
                disposition=InvestigationDisposition.REJECTED,
                reason="Authored closure for this synthetic inquiry.",
                evidence_ids=(EvidenceId(source),),
                matched_evidence_sequence=sequence,
            ),
        ),
        max_open=100,
        inactivity_window=100,
        principal=reader,
    )
    closed = store.read_current(reader, (identifier,))[0]
    assert closed.status == "rejected" and closed.next_needed is None
    learning.authorize_completed(reader, context)
    # A non-Goal report changes coverage too. Keep an authorized linked assessment
    # visibly stale; never confuse an updated inquiry with revoked historical access.
    from fyralis.answering import QuestionCoverageChanged
    from tests.goals.test_goal_gap_worker import drain
    from tests.retrieval.conftest import bind_objects

    report = commit_evidence(
        app.evidence,
        reader.tenant_id,
        source="capability-report",
        item="new",
        content="Atlas capability report from a person, outside the Goal reply path.",
    )
    project = app.objects.get(reader.tenant_id, goal.grounded_object_ids[-1], reader)
    bind_objects(app.objects, report, (project,), reader)
    drain(app.goal_gap_worker._router, reader)
    with pytest.raises(QuestionCoverageChanged):
        app.answering.reauthorize(reader, saved)
    linked = app.goal_gaps.get(reader, goal.goal_id).current_gap
    assert linked.freshness == "stale"
    assert not linked.supporting_questions
    assert linked.inquiry_admission.questions[0].current.status == "rejected"
    assert app.goal_gaps.history(reader, goal.goal_id).assessments
