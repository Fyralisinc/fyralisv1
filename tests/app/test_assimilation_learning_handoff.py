"""Real Assimilation completion drives configured cadence and native saved Learning."""

import json

import pytest

from fyralis.app import compose_runtime
from fyralis.app.pilot_worker import PilotAutomationLoop
from fyralis.app.runtime_settings import AutomationSettings, RuntimeSettings, RuntimeSettingsService
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.providers import ScriptedProvider
from fyralis.retrieval import RetrievalSnapshot
from fyralis.semantic_loop import (
    LearningDiscoveryOutput,
    LearningProposal,
    LearningSeedProposal,
    ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
)
from fyralis.semantic_loop.errors import SemanticRunConflict
from fyralis_evaluation.learning_meaning_fixture import fixture_output
from tests.goals.test_unified_goal_reasoning import (
    postgres_database_url as postgres_database_url,
)
from tests.support.app_identity_ingestion import NoModel
from tests.support.app_shared_identity_batch import CONFIG, TwoSources, staged
from tests.support.semantic_loop_scientific_learning import ScientificModel

QUESTION = (
    "What test results establish cancellation-safe readiness for Project Lantern's milestone?"
)


class MilestoneLearning(ScientificModel):
    """Deterministic author; the database, cadence and publication are native."""

    def discover_learning(self, request):
        self.discovery_requests.append(request)
        return LearningDiscoveryOutput(
            seeds=(
                LearningSeedProposal(
                    ordinal=1,
                    hypothesis=QUESTION,
                    why_useful="A delivery date alone does not establish recovery readiness.",
                    focus_object_ids=tuple(sorted({e.object_id for e in request.frontier_entries})),
                    source_entry_version_ids=tuple(
                        sorted(e.entry_version_id for e in request.frontier_entries)
                    ),
                ),
            )
        )

    def _scientific_output(self, request):
        self.hypothesis_requests.append(request)
        return fixture_output(
            request,
            decision="investigation",
            basis_entry_version_ids=tuple(
                sorted(e.entry_version_id for t in request.trajectories for e in t.entries)
            ),
            grounding_trajectory_ids=tuple(t.trajectory_id for t in request.trajectories),
            proposal=LearningProposal(
                text=QUESTION,
                resolution_test=(
                    "An authorized dated cancellation-safety test result for the milestone."
                ),
            ),
            reason="The incoming milestone is explicit; successful recovery testing is unverified.",
        )


def test_real_assimilation_completion_reaches_cadence_learning_and_authorized_replay(
    connection_factory, tenant, tmp_path
):
    _, ids, principal = staged(
        connection_factory,
        tenant,
        (
            "Start Project Lantern, our continuing cancellation-safe recovery engine project.",
            "Project Lantern's delivery milestone is August 7.",
        ),
    )
    model = MilestoneLearning()
    settings = RuntimeSettingsService(
        tmp_path / "pilot.json",
        tenant,
        lambda caller: caller == principal,
        defaults=RuntimeSettings(
            automation=AutomationSettings(enabled=True, run_work=False, learning_every_batches=1)
        ),
    )

    def compose():
        return compose_runtime(
            connection_factory,
            ScriptedProvider(()),
            identity_model=NoModel(),
            scientific_learning_model=model,
            semantic_config=CONFIG,
            runtime_settings=settings,
        )

    app = compose()
    assert app.learning_worker.batches_per_learning == 1
    assert app.learning_worker.run_once(principal)["status"] == "not_due"
    assert model.discovery_requests == []
    source_model = TwoSources()
    source = SharedIdentityBatchRunner(app, source_model, app.config).run(principal, ids)
    assert source.acknowledged and source.batch.terminal_outcome.object_state_receipt
    new_ids = set()
    for update in source.batch.terminal_outcome.object_state_receipt.updates:
        state = app.object_states.load_version(
            tenant, principal, update.object_id, update.state_version
        )
        assert state is not None and state.state_version == 1
        assert state.effect_digest == update.effect_digest
        assert all(entry.formation_mode == "observed" for entry in state.active_entries)
        new_ids.update(entry.entry_version_id for entry in state.active_entries)
    assert new_ids
    records = []
    automation = PilotAutomationLoop(
        app,
        principal,
        settings.active.settings.automation,
        authorized=True,
        record=records.append,
    )
    result = automation.run_once()
    assert result["learning"]["status"] == "completed", result
    learned = result["learning"]
    assert learned["through_batch_count"] == 1
    assert new_ids <= {
        entry.entry_version_id for entry in model.discovery_requests[0].frontier_entries
    }
    outcome = learned["seed_outcomes"][0]
    assert outcome["disposition"] == "investigation"
    with connection_factory() as c:
        batch_ids = c.execute(
            "SELECT batch_ids FROM semantic_runs.background_learning_jobs "
            "WHERE tenant_id=%s AND job_id=%s",
            (str(tenant), learned["job_id"]),
        ).fetchone()[0]
        saved = c.execute(
            "SELECT response_json FROM semantic_runs.attempts "
            "WHERE tenant_id=%s AND semantic_run_id=%s AND status='completed' "
            "ORDER BY attempt_number DESC LIMIT 1",
            (str(tenant), outcome["seed_id"]),
        ).fetchone()[0]
    assert batch_ids == ["batch:" + source.batch.batch_id]
    assert new_ids <= {
        item["entry_version_id"]
        for case in saved["assessment"]["cases"]
        for item in case["observations"]
    }
    fresh = compose()
    inquiry_ids = tuple(outcome["investigation_ids"])
    current = fresh.investigations.read_current(principal, inquiry_ids)
    assert len(current) == 1 and current[0].status == "open" and current[0].question == QUESTION
    frontier = ScientificLearningFrontierRequest(
        tenant_id=tenant,
        principal=principal,
        learning_run_id=learned["learning_run_id"],
        learning_scope=learned["learning_scope"],
        observed_through_sequence=learned["observed_through_sequence"],
    )
    seed = ScientificLearningSeedRequest(
        tenant_id=tenant,
        principal=principal,
        learning_scope=learned["learning_scope"],
        snapshot=RetrievalSnapshot.model_validate_json(json.dumps(learned["snapshot"])),
        observed_through_sequence=learned["observed_through_sequence"],
    )
    completed = fresh.scientific_learning_loop.completed_input(frontier, seed)
    calls = len(model.discovery_requests), len(model.hypothesis_requests)
    assert SharedIdentityBatchRunner(fresh, source_model, fresh.config).run(principal, ids).replayed
    assert fresh.learning_worker.run_once(principal)["status"] == "not_due"
    assert calls == (len(model.discovery_requests), len(model.hypothesis_requests))
    assert source_model.calls == 1
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(ids[0])),
        )
    assert fresh.investigations.read_current(principal, inquiry_ids)[0].status == "unavailable"
    with pytest.raises((PermissionError, SemanticRunConflict)):
        fresh.scientific_learning_loop.authorize_completed_input(principal, completed)
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(ids[0])),
        )
    assert fresh.investigations.read_current(principal, inquiry_ids) == current
    fresh.scientific_learning_loop.authorize_completed_input(principal, completed)
    assert calls == (len(model.discovery_requests), len(model.hypothesis_requests))
