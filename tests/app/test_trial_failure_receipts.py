"""Actual trial controller + charged adapter failure, with no DB/provider dispatch."""

import hashlib
from types import SimpleNamespace

import pytest

from fyralis.app import source_trial as trial
from fyralis.providers import PhysicalCallLimitExceeded
from fyralis.semantic_loop import SemanticTurnRequest


@pytest.mark.parametrize("failure", [RuntimeError, KeyboardInterrupt, SystemExit])
@pytest.mark.parametrize("receipt_fails", [False, True])
def test_trial_primary_failure_and_charge_survive_failure_receipt(
    tmp_path, monkeypatch, failure, receipt_fails
):
    plan = trial.TrialThinkPreflightV2(
        schema_version="trial-think-preflight-v2",
        tenant_id="trial-fault",
        corpus_digest="a" * 64,
        import_receipt_digest="b" * 64,
        evidence_count=1,
        binding_count=1,
        pending_route_count=1,
        controls=trial.TrialThinkControlsV1(),
        batches=(
            trial.TrialThinkBatchPlanV2(
                ordinal=1,
                route_event_ids=("event",),
                evidence_ids=("evidence",),
                trigger_characters=1,
                trigger_utf8_bytes=1,
                mandatory_context_characters=1,
            ),
        ),
        maximum_physical_calls_per_batch=1,
        physical_call_ceiling=1,
        maximum_rendered_prompt_characters=60000,
        estimated_input_token_ceiling=15000,
        membership_digest="c" * 64,
    )
    path = tmp_path / "preflight.json"
    path.write_text(plan.model_dump_json())
    primary = failure("controlled provider interruption")
    adapters = []

    class Provider:
        def deliberate(self, request):
            raise primary

    def composed(connect, model, **kwargs):
        adapters.append(model)

        def batch(*args):
            return model.deliberate(SemanticTurnRequest.model_construct())

        return SimpleNamespace(assimilation=SimpleNamespace(run_frozen_batch=batch))

    def forbidden_connect():
        raise AssertionError("No database access is required for this failure boundary")

    monkeypatch.setattr(trial, "compose_runtime", composed)
    monkeypatch.setattr(trial, "_pending_think_batches", lambda *a, **k: plan.batches)
    if receipt_fails:

        def fail_receipt(*args):
            raise OSError("controlled receipt disk failure")

        monkeypatch.setattr(trial, "_atomic_receipt", fail_receipt)
    controller = trial.TrialLiveThinkControllerV1(forbidden_connect, model=Provider())
    with pytest.raises(failure) as raised:
        controller.run(
            path,
            hashlib.sha256(path.read_bytes()).hexdigest(),
            tmp_path / "run.json",
            data_egress_acknowledged=True,
            acknowledged_physical_call_ceiling=1,
        )
    assert raised.value is primary
    adapter = adapters[0]
    assert len(adapter.records) == 1 and adapter.remaining_calls == 0
    assert adapter.records[0].error_type == failure.__name__
    with pytest.raises(PhysicalCallLimitExceeded):
        adapter.deliberate(SemanticTurnRequest.model_construct())
    if receipt_fails:
        assert any("OSError" in note for note in primary.__notes__)
    else:
        saved = trial.TrialThinkFailureReceiptV1.model_validate_json(
            (tmp_path / "run.failure.json").read_bytes()
        )
        assert saved.error_type == failure.__name__ and len(saved.calls) == 1
