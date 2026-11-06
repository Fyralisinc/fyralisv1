"""Persisted Learning provenance through native Goal correction/publication and cold reads."""

import json
import os
import subprocess
import sys
from contextlib import closing, nullcontext
from unittest.mock import patch

import pytest

from fyralis.answering import GoalNextDenied, QuestionNotAnswered
from fyralis.app import compose_runtime
from fyralis.app.goal_reasoning import GoalReasoningSession, goal_update_steps
from fyralis.foundation import HandleKind, RunHandle, RunId
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import AnswerCall, SemanticRunConflict
from fyralis_evaluation.goals.gap_cases import gap_config
from tests.goals.test_goal_connection_flow import publish_state
from tests.goals.test_goal_next_maintenance import maintained as maintained
from tests.goals.test_unified_goal_reasoning import postgres_database_url as postgres_database_url
from tests.retrieval.conftest import commit_evidence
from tests.semantic_loop.test_learning_publication_prerequisites import _publication
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


class PersistedResearch(ScientificModel):
    """Use the ordinary host conversation, including original-source pagination."""

    def __init__(self, source):
        super().__init__()
        self.source = source
        self.contexts = []

    def run_learning_pass_with_tools(self, discovery, select, prepare, **options):
        for seed_id in select(self.discover_learning(discovery)):
            question = prepare(seed_id)
            offset = 0
            while offset is not None:
                page = question.read_source(self.source, offset)
                offset = page["next_offset"]
            context = question.current()
            assert len(context.source_read_pages) == 2
            publication = _publication(context).model_copy(update={"command_id": seed_id})
            change = publication.changes[0]
            publication = publication.model_copy(
                update={
                    "changes": (
                        change.model_copy(
                            update={
                                "provider_object_id": next(
                                    o.object_id
                                    for o in context.owner_candidates
                                    if o.is_company_fallback
                                ),
                                "definition": change.definition.model_copy(
                                    update={
                                        "name": "Describe bounded readiness "
                                        + str(len(self.contexts) + 1),
                                    }
                                ),
                            }
                        ),
                    )
                }
            )
            question.explain("Report the recorded work; execution and reliability remain unknown.")
            question.publish_capabilities(publication.model_dump(mode="json"))
            question.submit(self.test_learning_hypothesis(question.current()))
            self.contexts.append(question.current())


def run_goals(app, model, reader, goal, reference, command):
    refresh = app.goal_gaps.request_refresh(reader, goal.goal_id, command)
    repairs = []
    injected = False
    with closing(
        GoalReasoningSession(
            app.answering,
            app.semantic_loop,
            goal_update_steps(
                app.goal_gaps,
                app.goal_next,
                reader,
                (refresh.refresh_id,),
                learning_inputs=lambda: (reference,),
            ),
        )
    ) as session:
        while session.turn is not None:
            # An external author wait is a new authority boundary, not a memo lifetime.
            assert app.answering.capability_reader._authorized.get() is None
            request = session.turn.current_turn()
            if request.repair_scope is not None:
                repairs.extend(issue.code for issue in request.repair_scope.issues)
            model.uncited_basis = False
            response = model.deliberate(request)
            if (
                not injected
                and request.goal_next_context is not None
                and isinstance(response.calls[0], AnswerCall)
            ):
                injected = True
                call = response.calls[0]
                response = response.model_copy(
                    update={
                        "calls": (
                            call.model_copy(
                                update={
                                    "segments": (
                                        call.segments[0].model_copy(
                                            update={
                                                "citation_handles": (
                                                    RunHandle(
                                                        kind=HandleKind.EVIDENCE,
                                                        token="h_" + "0" * 24,
                                                    ),
                                                )
                                            }
                                        ),
                                        *call.segments[1:],
                                    ),
                                }
                            ),
                        )
                    }
                )
            session.accept(response)
        assert session.completed and session.result[0]["gap"]["status"] == "completed"
        assert session.result[0]["next"]["status"] == "completed"
        assert app.answering.capability_reader._authorized.get() is None
        assert injected
        return session.result[0], repairs


def test_persisted_learning_callbacks_check_unique_provenance_correct_publish_and_cold(
    maintained, connection_factory, instant, tmp_path, record_property
):
    app, goal_model, reader, goal = maintained
    source = "jira://offline/CALLBACK-19"
    originals = [
        commit_evidence(
            app.evidence,
            reader.tenant_id,
            source="callback-source",
            item=str(index),
            locator=source if index == 0 else f"{source}/comment/{index:03}",
            content=f"Bounded callback research record {index}; execution remains unverified.",
        )
        for index in range(9)
    ]
    model = PersistedResearch(source)
    loop, frontier, seed = _runtime(
        connection_factory,
        instant,
        app.evidence,
        app.objects,
        reader.tenant_id,
        model,
    )
    assert seed.principal == reader
    # Preserve actual composition wiring for native Goal reads. Both readers authorize the
    # persisted journals through the same Goal reader; no fabricated reference or publication.
    app = compose_runtime(
        connection_factory,
        goal_model,
        scientific_learning_model=model,
        goal_gap_config=gap_config().model_copy(
            update={
                "bootstrap_max_characters": 60_000,
                "max_semantic_repairs": 1,
            }
        ),
        goal_gap_authorizer=lambda p, g: True,
        goal_graph_reader_authorizer=lambda p, g: True,
        goal_next_authorizer=lambda p, g: True,
        goal_gap_worker_authorizer=lambda p: True,
    )
    loop = app.scientific_learning_loop
    seed = seed.model_copy(update={"fallback_owner_object_id": goal.owner_object_id})
    proofs = []
    owner = app.objects.get(reader.tenant_id, goal.owner_object_id, reader)
    for index in (1, 2):
        publish_state(
            app,
            reader,
            owner,
            "Rook reports the cobalt export certificate remains unissued; "
            f"delivery is unknown (update {index}).",
            index,
        )
        current = frontier.model_copy(
            update={
                "learning_run_id": RunId(f"callback-persisted-{index}"),
                "max_meaningful_transitions": 64,
            }
        )
        snapshot = app.retrieval.freeze_snapshot(reader.tenant_id, reader, current.learning_run_id)
        request = seed.model_copy(update={"snapshot": snapshot})
        outcome = loop.run_pass_with_tools(current, request)
        assert outcome.status == "completed" and len(outcome.outcomes) == 1
        reference = loop.completed_input(current, request)
        result, repairs = run_goals(
            app, goal_model, reader, goal, reference, f"callback-persisted-goal-{index}"
        )
        assert repairs and any("evidence" in code or "citation" in code for code in repairs), (
            repairs
        )
        proofs.append((current, request, outcome, result))
    assert len(model.contexts) == 2
    assert model.contexts[1].capability_context
    assert model.contexts[1].goal_context.authorization_inputs
    assert "callback-persisted-1" in {
        reference["learning_run_id"]
        for value in model.contexts[1].goal_context.authorization_inputs
        for reference in value.get("learning_run_inputs", ())
    }
    assert len({p.source_scope_id for p in model.contexts[1].source_read_pages}) == 1
    with app.connect() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.capability_publications"
        ).fetchone() == (2,)
        database = connection.info.dbname
    latest = proofs[-1][-1]["next"]
    store = app.answering.capability_reader
    resolver = PostgresRetrieval._resolve_source_read
    with (
        patch.object(
            loop, "_authorize_learning_contexts", wraps=loop._authorize_learning_contexts
        ) as bases,
        patch.object(
            PostgresRetrieval, "_resolve_source_read", autospec=True, side_effect=resolver
        ) as sources,
    ):
        ready = app.goal_next.read(reader, goal.goal_id, latest["run_id"])
    assert ready.status == "completed" and ready.freshness == "current"
    publication_bases = [c for c in bases.call_args_list if c.args[0].seed_id is not None]
    assert len(publication_bases) == 2
    assert sources.call_count == 2  # one scope at each of the two pinned snapshots, not four pages
    assert len({c.args[0].seed_id for c in publication_bases}) == 2
    assert store._authorized.get() is None
    with (
        patch.object(app.answering, "authorization_boundary", side_effect=nullcontext),
        patch.object(
            loop, "_authorize_learning_contexts", wraps=loop._authorize_learning_contexts
        ) as repeated,
    ):
        assert app.goal_next.read(reader, goal.goal_id, latest["run_id"]) == ready
    with pytest.raises(AssertionError):
        assert sum(c.args[0].seed_id is not None for c in repeated.call_args_list) <= 2
    record_property(
        "callback_work_bound",
        json.dumps(
            {
                "unique_publication_bases": len(publication_bases),
                "source_scope_resolutions": sources.call_count,
                "counterfactual_repeated_bases": sum(
                    c.args[0].seed_id is not None for c in repeated.call_args_list
                ),
            }
        ),
    )

    # This source was observed by Learning but is not a Goal citation. A second public read
    # must still check it freshly, fail on withdrawal, and succeed again after explicit repair.
    assert originals[-1].evidence_id not in {
        citation.evidence_id for segment in ready.answer.segments for citation in segment.citations
    }
    with app.connect() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] WHERE evidence_id=%s",
            (originals[-1].evidence_id,),
        )
    with pytest.raises(
        (GoalNextDenied, QuestionNotAnswered, SemanticRunConflict),
        match=r"authorized|accessible|unavailable|visibility",
    ):
        app.goal_next.read(reader, goal.goal_id, latest["run_id"])
    assert store._authorized.get() is None
    with app.connect() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] WHERE evidence_id=%s",
            (originals[-1].evidence_id,),
        )
    assert app.goal_next.read(reader, goal.goal_id, latest["run_id"]) == ready

    receipt = tmp_path / "callback-cold.json"
    receipt.write_text(
        json.dumps(
            {
                "database": database,
                "principal": reader.model_dump(mode="json"),
                "instant": instant.isoformat(),
                "goal_id": goal.goal_id,
                "next": ready.model_dump(mode="json"),
                "passes": [
                    {
                        "frontier": f.model_dump(mode="json"),
                        "seed": s.model_dump(mode="json"),
                        "outcome": o.model_dump(mode="json"),
                    }
                    for f, s, o, _ in proofs
                ],
            }
        )
    )
    script = tmp_path / "callback-cold.py"
    script.write_text("""import json,sys,psycopg
from fyralis.app import compose_runtime
from fyralis.foundation import PrincipalContext
from fyralis.semantic_loop.scientific_learning import (
    ScientificLearningFrontierRequest,ScientificLearningSeedRequest)
from fyralis_evaluation.goals.gap_cases import gap_config
from scripts.qualify_learning_saved_flow import ReplayCursor,SQL_PROOF,fingerprints
d=json.load(open(sys.argv[1]))
def connect():
    # Saved frontier recovery owns one native row lock. ReplayCursor forbids all data/DDL writes.
    return psycopg.connect(dbname=d['database'],cursor_factory=ReplayCursor)
class NoProvider:
    def __getattr__(self,name):
        def fail(*a,**k):raise AssertionError('No provider: '+name)
        return fail
app=compose_runtime(connect,NoProvider(),scientific_learning_model=NoProvider(),goal_gap_config=gap_config(),
    goal_gap_authorizer=lambda p,g:True,goal_graph_reader_authorizer=lambda p,g:True,
    goal_next_authorizer=lambda p,g:True,goal_gap_worker_authorizer=lambda p:True)
p=PrincipalContext.model_validate_json(json.dumps(d['principal']))
before=fingerprints(connect)
for row in d['passes']:
    result=app.scientific_learning_loop.run_pass_with_tools(
        ScientificLearningFrontierRequest.model_validate_json(json.dumps(row['frontier'])),
        ScientificLearningSeedRequest.model_validate_json(json.dumps(row['seed'])))
    assert result.replayed
    assert result.model_dump(mode='json')['outcomes']==row['outcome']['outcomes']
next_result=app.goal_next.read(p,d['goal_id'],d['next']['run_id'])
assert next_result.model_dump(mode='json')==d['next']
assert fingerprints(connect)==before
assert SQL_PROOF.get('write_attempts',0)==0
print(json.dumps({'passed':True,'providers':0,'unchanged_scopes':len(before),'sql':dict(SQL_PROOF)}))
""")
    cold = subprocess.run(
        [sys.executable, str(script), str(receipt)],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": "src:."},
    )
    assert cold.returncode == 0, cold.stderr
    result = json.loads(cold.stdout.splitlines()[-1])
    assert result["passed"] and result["providers"] == 0 and result["unchanged_scopes"] >= 140
    record_property("persisted_callback_native_cold", json.dumps(result))
