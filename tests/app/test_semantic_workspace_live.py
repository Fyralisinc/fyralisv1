"""Opt-in, isolated live-model canary for rebased company Assimilation."""

import json
import os
from pathlib import Path

import pytest

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.providers import CodexCliConfig
from fyralis.providers.company_trial import CompanyTrialProvider
from tests.retrieval.conftest import commit_evidence
from tests.support.app_shared_identity_batch import CONFIG, staged


@pytest.mark.skipif(
    os.getenv("FYRALIS_RUN_REBASED_LIVE") != "1",
    reason="explicit live-model canary only",
)
def test_rebased_live_model_creates_identity_and_state(connection_factory, tenant):
    mode = os.getenv("FYRALIS_REBASED_LIVE_MODE", "rebased")
    assert mode in {"native", "rebased"}
    artifact_dir = Path(os.environ["FYRALIS_REBASED_ARTIFACT_DIRECTORY"])
    artifact_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (
            "Project Lantern is our continuing cancellation-safe recovery project. "
            "Its delivery milestone is August 7.",
        ),
    )
    model = CompanyTrialProvider(
        CodexCliConfig(
            model="gpt-5.6-sol",
            reasoning_effort="medium",
            timeout_seconds=600,
        ),
        call_limit=12,
        character_limit=300_000,
        artifact_directory=artifact_dir / "calls",
    )
    runner = SharedIdentityBatchRunner(app, model, CONFIG, execution_mode=mode)
    result = runner.run(viewer, ids)
    with connection_factory() as conn:
        state_answers = [
            row[0]
            for row in conn.execute(
                "SELECT statement FROM semantic_runs.object_local_state_entry_versions "
                "ORDER BY entry_version"
            ).fetchall()
        ]
    receipt = {
        "execution_mode": mode,
        "acknowledged": result.acknowledged,
        "batch_status": str(result.batch.status),
        "model_calls": len(model.records),
        "reported_input_tokens": sum(r.reported_input_tokens or 0 for r in model.records),
        "reported_cached_input_tokens": sum(
            r.reported_cached_input_tokens or 0 for r in model.records
        ),
        "reported_output_tokens": sum(r.reported_output_tokens or 0 for r in model.records),
        "latency_milliseconds": sum(r.usage.latency_milliseconds for r in model.records),
        "has_state_receipt": bool(result.batch.terminal_outcome.object_state_receipt)
        if result.batch.terminal_outcome
        else False,
        "state_answers": state_answers,
    }
    (artifact_dir / "receipt.json").write_text(json.dumps(receipt, indent=2))
    assert result.acknowledged
    assert receipt["has_state_receipt"]
    assert len(state_answers) == 2
    assert any(
        "continuing cancellation-safe recovery project" in answer for answer in state_answers
    )
    assert any("August 7" in answer for answer in state_answers)
    assert runner.run(viewer, ids).replayed
    assert len(model.records) == receipt["model_calls"]


@pytest.mark.skipif(
    os.getenv("FYRALIS_REBASED_LIVE_SEARCH") != "1",
    reason="explicit live Search comparison only",
)
def test_rebased_live_model_searches_prior_evidence(connection_factory, tenant):
    mode = os.getenv("FYRALIS_REBASED_LIVE_MODE", "rebased")
    assert mode in {"native", "rebased"}
    artifact_dir = Path(os.environ["FYRALIS_REBASED_ARTIFACT_DIRECTORY"])
    artifact_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (
            "Project Lantern is our continuing cancellation-safe recovery project. "
            "Its August 7 delivery milestone depends on the cancellation-epoch ordering "
            "described in the earlier architecture decision; this update does not say whether "
            "that risk was resolved.",
        ),
    )
    commit_evidence(
        app.evidence,
        tenant,
        source="archive",
        item="cancellation-ordering-adr",
        content=(
            "Project Lantern cancellation-epoch ordering ADR: retry dispatch must check the "
            "cancellation epoch before enqueuing work. The ordering correction was completed "
            "on July 29, while the August 7 delivery milestone remains the separate target."
        ),
        attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
    )
    model = CompanyTrialProvider(
        CodexCliConfig(model="gpt-5.6-sol", reasoning_effort="medium", timeout_seconds=600),
        call_limit=12,
        character_limit=300_000,
        artifact_directory=artifact_dir / "calls",
    )
    runner = SharedIdentityBatchRunner(app, model, CONFIG, execution_mode=mode)
    result = runner.run(viewer, ids)
    saved = runner.sessions.load(tenant, result.batch.batch_id)
    assert saved is not None
    with connection_factory() as conn:
        answers = [
            row[0]
            for row in conn.execute(
                "SELECT statement FROM semantic_runs.object_local_state_entry_versions "
                "ORDER BY entry_version"
            ).fetchall()
        ]
    receipt = {
        "execution_mode": mode,
        "acknowledged": result.acknowledged,
        "batch_status": str(result.batch.status),
        "model_calls": len(model.records),
        "reported_input_tokens": sum(r.reported_input_tokens or 0 for r in model.records),
        "reported_cached_input_tokens": sum(
            r.reported_cached_input_tokens or 0 for r in model.records
        ),
        "reported_output_tokens": sum(r.reported_output_tokens or 0 for r in model.records),
        "latency_milliseconds": sum(r.usage.latency_milliseconds for r in model.records),
        "search_count": len(saved["searches"]),
        "state_answers": answers,
    }
    (artifact_dir / "receipt.json").write_text(json.dumps(receipt, indent=2))
    assert result.acknowledged
    assert runner.run(viewer, ids).replayed
    assert len(model.records) == receipt["model_calls"]
