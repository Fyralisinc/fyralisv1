"""Actual normalized source and governed identity path; scripted semantics, real database."""

import json

import pytest

from fyralis.answering import QuestionRequest
from fyralis.app import compose_runtime
from fyralis.foundation import RunId
from fyralis.providers import IdentityBatchDecisions, IdentityBatchLookup
from fyralis.retrieval import BootstrapMode, BootstrapRequest
from fyralis.semantic_loop import (
    BeliefReconciliationOutput,
    ReconciledBelief,
    ReconciledObject,
    SemanticExecutionConfig,
    reconciliation_request,
)
from fyralis.semantic_loop.goals import GoalUpdateCall
from scripts.qualify_goal_source_pilot import (
    PILOT_CAPABILITIES,
    pilot_config,
    run_source,
    stage_source,
)
from tests.goals.test_goal_core import SearchThenReportSources
from tests.support.app_identity_ingestion import NoModel


class SourceIdentityGoalModel(SearchThenReportSources):
    def __init__(self):
        super().__init__()
        self.shared_calls = 0

    def reconcile_identity_batch(
        self,
        request,
        sources,
        execute_search,
        apply_batch,
        lookup_batch,
        current_turn,
        **kwargs,
    ):
        self.shared_calls += 1
        initial = reconciliation_request(request, identity_pending=True)
        assert initial.trigger_evidence_handles
        lookup_batch(
            IdentityBatchLookup.model_validate_json(
                json.dumps(
                    {
                        "sources": [
                            {
                                "source": "S1",
                                "names": ["Rook Systems", "Project Atlas"],
                            }
                        ]
                    }
                )
            )
        )
        proposals = [
            {
                "action": "create",
                "mention": {
                    "text": name,
                    "quote": (
                        "Rook Systems is a continuing company"
                        if name == "Rook Systems"
                        else "Project Atlas, its continuing software delivery project"
                    ),
                },
                "targets": [],
                "support": [],
                "reason": "Explicit continuing company or delivery project.",
                "local_id": local_id,
                "name": name,
                "kind": kind,
            }
            for local_id, name, kind in (
                ("N1", "Rook Systems", "organization"),
                ("N2", "Project Atlas", "project"),
            )
        ]
        result = apply_batch(
            IdentityBatchDecisions.model_validate_json(
                json.dumps(
                    {
                        "sources": [{"source": "S1", "decisions": {"proposals": proposals}}],
                        "finish": True,
                    }
                )
            )
        )
        assert result["state_ready"], result
        turn = reconciliation_request(current_turn())
        owner = next(item.object for item in turn.objects if item.canonical_name == "Rook Systems")
        atlas = next(item.object for item in turn.objects if item.canonical_name == "Project Atlas")
        return BeliefReconciliationOutput(
            objects=(
                ReconciledObject(
                    object=atlas,
                    beliefs=(
                        ReconciledBelief(
                            belief=None,
                            topic="What is the current launch readiness?",
                            statement=(
                                "Project Atlas legal approval is complete, "
                                "but rollback readiness is unresolved."
                            ),
                            admission_path="direct_durable",
                            consequence="Separates legal approval from rollback readiness.",
                            basis_evidence_handles=turn.trigger_evidence_handles,
                        ),
                    ),
                ),
            ),
            goal_updates=(
                GoalUpdateCall(
                    operation="add",
                    owner=owner,
                    desired_state="Launch Project Atlas by September 30, 2026.",
                    grounded_objects=(owner, atlas),
                    basis_evidence=turn.trigger_evidence_handles,
                    reason="CEO-approved declaration establishes Rook Systems' pursuit.",
                ),
            ),
        )


@pytest.mark.parametrize("crash_after_state", (False, True))
def test_normalized_source_identity_goal_search_and_recovery(connection_factory, crash_after_state):
    model = SourceIdentityGoalModel()
    app = compose_runtime(
        connection_factory,
        model,
        identity_model=NoModel(),
        semantic_config=pilot_config(),
        normal_write_capabilities=PILOT_CAPABILITIES,
    )
    viewer, source_ids, raw, candidate = stage_source(app)
    assert candidate.content == raw.text
    with connection_factory() as connection:
        assert connection.execute("SELECT count(*) FROM objects.objects").fetchone() == (0,)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.goal_versions"
        ).fetchone() == (0,)
    seen = []

    def fault(point):
        if crash_after_state and point == "after_state_commit" and not seen:
            seen.append(point)
            raise RuntimeError("injected source pipeline crash after State and Goal commit")

    if crash_after_state:
        with pytest.raises(RuntimeError, match="source pipeline crash"):
            run_source(app, connection_factory, model, viewer, source_ids, fault=fault)
    result = run_source(app, connection_factory, model, viewer, source_ids, fault=fault)
    assert result.acknowledged
    assert result.batch.terminal_outcome.goal_receipt is not None
    assert result.batch.terminal_outcome.object_state_receipt is not None
    assert model.shared_calls == 1
    goal = result.batch.terminal_outcome.goal_receipt.versions[0]
    with connection_factory() as connection:
        assert connection.execute("SELECT count(*) FROM objects.objects").fetchone() == (2,)
        assert connection.execute(
            "SELECT count(*) FROM objects.identity_runs WHERE status='completed'"
        ).fetchone() == (1,)
    question = (
        "What changed for Rook Systems' Project Atlas launch pursuit? "
        "Use Search for original readiness Evidence."
    )
    answer = app.answering.ask(
        QuestionRequest(
            tenant_id=viewer.tenant_id,
            principal=viewer,
            question_run_id=RunId("source-pilot-question"),
            question=question,
            goal_id=goal.goal_id,
            config=SemanticExecutionConfig(
                bootstrap_max_characters=256,
                max_search_rounds=1,
                max_protocol_corrections=0,
                max_semantic_repairs=0,
            ),
        )
    )
    assert answer.searches == 1
    assert any(
        citation.evidence_id in source_ids
        for segment in answer.segments
        for citation in segment.citations
    )
    assert any(
        result.new_result_count > 0
        for request in model.requests
        for result in request.search_results
    )
    assert run_source(app, connection_factory, model, viewer, source_ids).replayed
    assert model.shared_calls == 1
    snapshot = app.retrieval.bootstrap(
        viewer.tenant_id,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("verify-final-goal"),
            question=question,
        ),
    ).snapshot
    assert (
        len(app.goals.load(viewer.tenant_id, viewer, snapshot, goal_ids=(goal.goal_id,)).goals) == 1
    )
