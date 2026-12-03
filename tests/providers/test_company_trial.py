import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest

from fyralis.providers import CodexCliConfig
from fyralis.providers.codex_cli import CodexCliProvider
from fyralis.providers.company_trial import CompanyTrialProvider
from fyralis.providers.model_budget import PhysicalCallLimitExceeded, RenderedPromptLimitExceeded
from fyralis.semantic_loop import RunCapability
from tests.support.providers_codex_cli import _request


def test_author_only_preflight_uses_remaining_contact_then_preserves_exhausted_spending(tmp_path):
    schema, output = tmp_path / "schema.json", tmp_path / "response.json"
    schema.write_text("{}")
    command = ("codex", "--output-schema", str(schema), "--output-last-message", str(output))
    calls = []

    def transport(*args, **kwargs):
        calls.append(True)
        output.write_text("{}")
        return subprocess.CompletedProcess(command, 0)

    model = CompanyTrialProvider(
        CodexCliConfig(), call_limit=2, character_limit=100, runner=transport
    )
    model._request = _request().model_copy(update={"capabilities": frozenset({RunCapability.GOAL})})
    model._preflight_stage("atomic-joint-batch")
    model._call(command, "first contact", tmp_path, 1)
    # Goal capability no longer invents an independent reviewer contact. One
    # remaining author contact is feasible; an exhausted grant is not.
    model._preflight_stage("atomic-joint-batch")
    model._call(command, "second contact", tmp_path, 1)
    before = tuple(model.records)
    with pytest.raises(PhysicalCallLimitExceeded, match="at least 1 remaining"):
        model._preflight_stage("atomic-joint-batch")
    assert tuple(model.records) == before and len(calls) == 2


@pytest.mark.parametrize(
    "stage,minimum",
    [
        ("atomic-joint-batch", 1),
        ("atomic-joint-proposal-review", 1),
        ("person-goals-prepare", 2),
    ],
)
def test_atomic_preflight_runs_before_transport_or_external_reservation(stage, minimum, tmp_path):
    reservations = []
    schema, output = tmp_path / "schema.json", tmp_path / "response.json"
    schema.write_text("{}")
    command = ("codex", "--output-schema", str(schema), "--output-last-message", str(output))

    def forbidden_transport(*args, **kwargs):
        pytest.fail("Infeasible native stage cannot dispatch")

    def priming_transport(*args, **kwargs):
        output.write_text("{}")
        return subprocess.CompletedProcess(command, 0)

    model = CompanyTrialProvider(
        CodexCliConfig(),
        call_limit=1,
        character_limit=100,
        runner=priming_transport,
        reserve_call=lambda: reservations.append(True),
    )
    model._request = _request().model_copy(update={"capabilities": frozenset({RunCapability.GOAL})})
    if minimum == 1:
        model._call(command, "spent permitted contact", tmp_path, 1)
    before = tuple(model.records), tuple(reservations)
    model._transport = forbidden_transport
    with pytest.raises(PhysicalCallLimitExceeded, match=f"at least {minimum} remaining"):
        model._run_structured_stage(
            prompt="infeasible", schema={}, stage_slug=stage, response_label="infeasible"
        )
    assert (tuple(model.records), tuple(reservations)) == before


def test_atomic_without_goals_keeps_single_contact_minimum():
    model = CompanyTrialProvider(CodexCliConfig(), call_limit=1, character_limit=100)
    model._request = _request().model_copy(update={"capabilities": frozenset()})
    model._preflight_stage("atomic-joint-batch")
    model._preflight_stage("atomic-joint-proposal-review")
    assert model.records == []


@pytest.mark.parametrize("failure", [KeyboardInterrupt, SystemExit])
def test_interruption_keeps_trial_charge_and_original_failure_label(tmp_path, failure):
    schema, output = tmp_path / "schema.json", tmp_path / "response.json"
    schema.write_text("{}")
    command = ("codex", "--output-schema", str(schema), "--output-last-message", str(output))
    reservations, saved = [], []

    def interrupted(*args, **kwargs):
        kwargs["diagnostic_sink"]({"cli_event": "turn.completed", "usage": {"input_tokens": 0}})
        output.write_text('{"checkpoint":"retained"}')
        raise failure("interrupted")

    model = CompanyTrialProvider(
        CodexCliConfig(),
        call_limit=1,
        character_limit=100,
        runner=interrupted,
        reserve_call=lambda: reservations.append(True),
        record_sink=saved.append,
    )
    model._request = _request()
    with pytest.raises(failure):
        model._call(command, "prompt", tmp_path, 1)
    assert reservations == [True] and saved == model.records
    assert len(saved) == 1 and saved[0].error_type == failure.__name__
    assert not saved[0].succeeded and saved[0].usage.physical_model_calls == 1
    assert saved[0].reported_input_tokens == 0 and saved[0].reported_output_tokens is None
    assert saved[0].token_counts_are_estimates
    assert saved[0].usage.output_characters == len(output.read_text())
    with pytest.raises(PhysicalCallLimitExceeded):
        model._call(command, "again", tmp_path, 1)
    assert reservations == [True]


@pytest.mark.parametrize("sink", [False, True])
@pytest.mark.parametrize("failure", [KeyboardInterrupt, RuntimeError, None])
def test_trial_receipt_fault_preserves_primary_and_inmemory_charge(
    tmp_path,
    monkeypatch,
    sink,
    failure,
):
    schema, output = tmp_path / "schema.json", tmp_path / "response.json"
    schema.write_text("{}")
    command = ("fixture", "--output-schema", str(schema), "--output-last-message", str(output))
    primary = failure("primary failure") if failure is not None else None

    def transport(*args, **kwargs):
        output.write_text("{}")
        if primary is not None:
            raise primary
        return subprocess.CompletedProcess(command, 0)

    def failed_sink(record):
        raise OSError("record disk unavailable")

    model = CompanyTrialProvider(
        CodexCliConfig(),
        call_limit=1,
        character_limit=100,
        runner=transport,
        record_sink=failed_sink if sink else None,
    )
    model._request = _request()
    if not sink:
        monkeypatch.setattr(
            model,
            "_save",
            lambda suffix, value: failed_sink(None) if suffix == "response.json" else None,
        )
    with pytest.raises(type(primary) if primary is not None else OSError) as caught:
        model._call(command, "prompt", tmp_path, 1)
    if primary is not None:
        assert caught.value is primary
        assert any("Call receipt also failed: OSError" in note for note in primary.__notes__)
    assert len(model.records) == 1 and model.records[0].usage.physical_model_calls == 1
    with pytest.raises(PhysicalCallLimitExceeded):
        model._call(command, "again", tmp_path, 1)


@pytest.mark.parametrize("call_limit", [1, 2])
def test_trial_context_survives_other_author_before_separate_review_contact(
    tmp_path,
    monkeypatch,
    call_limit,
):
    barrier = Barrier(2)
    observed = []

    def transport(command, prompt, workspace, timeout, **kwargs):
        observed.append((prompt, str(model._request.context.snapshot.scope_id)))
        Path(command[-1]).write_text("{}")
        return subprocess.CompletedProcess(command, 0)

    model = CompanyTrialProvider(
        CodexCliConfig(), call_limit=call_limit, character_limit=100, runner=transport
    )
    monkeypatch.setattr(
        CodexCliProvider, "propose_atomic_joint_batch", lambda self, request: request
    )
    base = _request()

    def author_then_review(name):
        request = base.model_copy(
            update={
                "context": base.context.model_copy(
                    update={"snapshot": base.context.snapshot.model_copy(update={"scope_id": name})}
                )
            }
        )
        assert model.propose_atomic_joint_batch(request) is request
        barrier.wait(timeout=5)
        schema, output = tmp_path / f"{name}-schema.json", tmp_path / f"{name}-response.json"
        schema.write_text("{}")
        try:
            model._call(
                ("fixture", "--output-schema", str(schema), "--output-last-message", str(output)),
                name,
                tmp_path,
                1,
            )
            return True
        except PhysicalCallLimitExceeded:
            return False

    with ThreadPoolExecutor(max_workers=2) as workers:
        futures = [workers.submit(author_then_review, name) for name in ("first", "second")]
        assert sum(future.result(timeout=5) for future in futures) == call_limit
    assert len(observed) == call_limit
    assert all(prompt == scope for prompt, scope in observed)
    assert {record.semantic_run_id for record in model.records} == {scope for _, scope in observed}
    assert [record.ordinal for record in model.records] == list(range(1, call_limit + 1))


def test_transport_counts_internal_stages_and_enforces_exact_envelope(tmp_path):
    schema = tmp_path / "schema.json"
    schema.write_text("{}")
    output = tmp_path / "response.json"
    command = ("codex", "--output-schema", str(schema), "--output-last-message", str(output))
    calls = []

    def run(command, prompt, workspace, timeout, **kwargs):
        calls.append(prompt)
        kwargs["diagnostic_sink"](
            {
                "cli_event": "turn.completed",
                "usage": {
                    "input_tokens": 42,
                    "cached_input_tokens": 20,
                    "output_tokens": 3,
                },
            }
        )
        Path(command[-1]).write_text("{}")
        return subprocess.CompletedProcess(command, 0)

    model = CompanyTrialProvider(CodexCliConfig(), call_limit=2, character_limit=12, runner=run)
    model._request = _request()
    with pytest.raises(RenderedPromptLimitExceeded):
        model._call(command, "x" * 11, tmp_path, 1)
    assert calls == [] and model.records == []
    model._call(command, "initial", tmp_path, 1)
    model._call(command, "repair", tmp_path, 1)
    with pytest.raises(PhysicalCallLimitExceeded):
        model._call(command, "third", tmp_path, 1)
    assert calls == ["initial", "repair"]
    assert [record.ordinal for record in model.records] == [1, 2]
    assert all(record.reported_input_tokens == 42 for record in model.records)
    assert all(record.reported_cached_input_tokens == 20 for record in model.records)
    assert all(not record.token_counts_are_estimates for record in model.records)


def test_private_review_trace_uses_existing_tool_receipt_hook(tmp_path):
    import json

    model = CompanyTrialProvider(
        CodexCliConfig(),
        call_limit=1,
        character_limit=100,
        artifact_directory=tmp_path / "private",
    )
    event = {
        "event": "state_review_stage",
        "arguments": {"submission": {"response": {"goal_updates": []}}},
        "result": {"settled": True},
    }
    assert model._mcp_tool_result_sink is not None
    model._mcp_tool_result_sink(event)
    path = tmp_path / "private" / "call-001-review.jsonl"
    assert json.loads(path.read_text()) == event
    assert path.stat().st_mode & 0o777 == 0o600
    plain = CompanyTrialProvider(CodexCliConfig(), call_limit=1, character_limit=100)
    assert plain._mcp_tool_result_sink is None


def test_atomic_joint_request_is_metered_and_missing_context_fails_before_transport(
    tmp_path, monkeypatch
):
    calls = []

    def run(*args, **kwargs):
        calls.append(args)
        return subprocess.CompletedProcess(args[0], 0)

    model = CompanyTrialProvider(CodexCliConfig(), call_limit=1, character_limit=100, runner=run)
    schema = tmp_path / "schema.json"
    schema.write_text("{}")
    output = tmp_path / "response.json"
    command = ("codex", "--output-schema", str(schema), "--output-last-message", str(output))
    with pytest.raises(RuntimeError, match="semantic request context is missing"):
        model._call(command, "prompt", tmp_path, 1)
    assert calls == [] and model.records == []

    request = _request()
    monkeypatch.setattr(
        CodexCliProvider,
        "propose_atomic_joint_batch",
        lambda self, received, *args, **kwargs: received,
    )
    assert model.propose_atomic_joint_batch(request) is request
    assert model._request is request
    monkeypatch.setattr(
        CodexCliProvider,
        "review_atomic_joint_proposal",
        lambda self, received, *args, **kwargs: received,
    )
    assert model.review_atomic_joint_proposal(request, {}, {}) is request
    assert model._request is request
