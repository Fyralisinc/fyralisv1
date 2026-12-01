"""No live process: actual durable ledger plus injected transport."""

import json
import subprocess
from pathlib import Path

import pytest

from fyralis.providers.conversation_usage import ConversationAllowanceExceeded
from scripts.support.assimilation_fail_fast_control import (
    CaseDeadlineExceeded,
    WaveNativeCalls,
    close_wave,
    first_attempt_receipt,
    require_previous_cases,
)


def command(tmp_path):
    schema, response = tmp_path / "schema.json", tmp_path / "response.json"
    schema.write_text("{}")
    return ("fixture", "--output-schema", str(schema), "--output-last-message", str(response))


def test_wave_transport_reuses_accounting_and_stops_before_an_extra_contact(tmp_path):
    invocations = []

    def transport(cmd, prompt, workspace, timeout, **kwargs):
        invocations.append(timeout)
        Path(cmd[cmd.index("--output-last-message") + 1]).write_text('{"completed":true}')
        kwargs["diagnostic_sink"](
            {
                "event": "provider_completed",
                "usage": {"input_tokens": 600_000, "output_tokens": 3},
            }
        )
        return subprocess.CompletedProcess(cmd, 0)

    directory = tmp_path / "wave"
    calls = WaveNativeCalls(
        directory, wave="smoke", case_id="L1", verify=lambda: None, runner=transport
    )
    calls.invoke(command(tmp_path), "small source", tmp_path, 600)
    assert len(invocations) == 1 and 0 < invocations[0] <= 180
    assert calls.budget.snapshot()["physical_calls"] == 1
    calls.close()
    # The next case shares accounted tokens but has not spent its own author contact.
    next_case = WaveNativeCalls(
        directory, wave="smoke", case_id="L2", verify=lambda: None, runner=transport
    )
    try:
        with pytest.raises(ConversationAllowanceExceeded, match="reported-input"):
            next_case.invoke(command(tmp_path), "no extra dispatch", tmp_path, 600)
        assert len(invocations) == 1
    finally:
        next_case.close()
    closed = close_wave(directory, reason="test complete")
    assert closed["unused_calls_closed"] == 1
    with pytest.raises(ValueError, match="closed"):
        WaveNativeCalls(directory, wave="smoke", case_id="L2", verify=lambda: None)


@pytest.mark.parametrize("reason", ["deadline", "source"])
def test_control_failure_cannot_dispatch_a_model(tmp_path, reason):
    def forbidden(*args, **kwargs):
        pytest.fail("No provider contact")

    def verify():
        if reason == "source":
            raise RuntimeError("Frozen source changed")

    calls = WaveNativeCalls(
        tmp_path / "wave",
        wave="smoke",
        case_id="L1",
        verify=verify,
        deadline_seconds=0 if reason == "deadline" else 180,
        runner=forbidden,
    )
    try:
        with pytest.raises(CaseDeadlineExceeded if reason == "deadline" else RuntimeError):
            calls.invoke(command(tmp_path), "ordinary task", tmp_path, 600)
        assert calls.budget.snapshot()["physical_calls"] == 0
    finally:
        calls.close()


def test_case_order_requires_actual_source_adjudication(tmp_path):
    require_previous_cases(tmp_path, "L1")
    with pytest.raises(ValueError, match="L1"):
        require_previous_cases(tmp_path, "L2")
    prior = tmp_path / "cases/L1"
    prior.mkdir(parents=True)
    (prior / "adjudication.json").write_text(json.dumps({"status": "fail"}))
    with pytest.raises(ValueError, match="L1"):
        require_previous_cases(tmp_path, "L2")
    (prior / "adjudication.json").write_text(json.dumps({"status": "pass"}))
    require_previous_cases(tmp_path, "L2")


def test_frozen_candidate_and_independent_oracle_cannot_drift(tmp_path):
    from scripts.support.assimilation_fail_fast_control import file_sha, verify_frozen

    code = tmp_path / "runtime/src/fixture.py"
    code.parent.mkdir(parents=True)
    code.write_text("VALUE = 1\n")
    oracle = tmp_path / "oracles.json"
    oracle.write_text("{}")
    manifest = {"files": {"src/fixture.py": file_sha(code)}, "oracle_sha256": file_sha(oracle)}
    (tmp_path / "runtime-manifest.json").write_text(json.dumps(manifest))
    assert verify_frozen(tmp_path) == manifest
    oracle.write_text("changed expected answer")
    with pytest.raises(RuntimeError, match="oracle changed"):
        verify_frozen(tmp_path)
    oracle.write_text("{}")
    code.write_text("VALUE = 2\n")
    with pytest.raises(RuntimeError, match="candidate changed"):
        verify_frozen(tmp_path)


def test_one_author_contact_does_not_hide_native_repairs_or_removed_reviewer():
    stage = {"case_id": "L1", "event": "state_review_stage", "result": {"settled": True}}
    receipt = first_attempt_receipt([stage], case_id="L1")
    assert receipt["first_attempt_pass"] and not receipt["core_reviewer_called"]
    for extra in (
        {"case_id": "L1", "event": "state_review_amend", "result": {"settled": True}},
        {**stage, "result": {"canonical_feedback": {"code": "invalid"}}},
        {"case_id": "L1", "event": "tool_call_rejected", "error_code": "stage_invalid_arguments"},
        {"case_id": "L1", "event": "identity_rejected_result", "result": {"status": "rejected"}},
        {
            "case_id": "L1",
            "event": "core_goal_participation_submission",
            "arguments": {"complete": True, "gaps": []},
            "result": {"acknowledged": True},
        },
        {
            "case_id": "L1",
            "event": "process_started",
            "stage": "core-goal-participation-review-response.schema.json",
        },
    ):
        assert not first_attempt_receipt([stage, extra], case_id="L1")["first_attempt_pass"]
    assert not first_attempt_receipt([], case_id="L1")["first_attempt_pass"]
    other = {"case_id": "L2", "event": "state_review_amend"}
    assert first_attempt_receipt([stage, other], case_id="L1")["first_attempt_pass"]


def test_removed_reviewer_stage_cannot_spend_even_the_first_contact(tmp_path):
    calls = WaveNativeCalls(
        tmp_path / "wave",
        wave="smoke",
        case_id="L1",
        verify=lambda: None,
        runner=lambda *args, **kwargs: pytest.fail("No model transport"),
    )
    try:
        with pytest.raises(ValueError, match="review is retired"):
            calls.stage_preflight("core-goal-participation-review")
        assert calls.budget.snapshot()["physical_calls"] == 0
    finally:
        calls.close()


def test_live_entrypoint_requires_the_frozen_executable(tmp_path):
    from scripts.qualify_assimilation_fail_fast import assert_frozen_imports
    from scripts.support.assimilation_fail_fast_control import file_sha

    oracle = tmp_path / "oracles.json"
    oracle.write_text("{}")
    (tmp_path / "runtime-manifest.json").write_text(
        json.dumps({"files": {}, "oracle_sha256": file_sha(oracle)})
    )
    with pytest.raises(ValueError, match="frozen campaign entrypoint"):
        assert_frozen_imports(tmp_path)


def test_first_attempt_limit_prevents_paid_repair_without_resetting_wave(tmp_path):
    invoked = []

    def transport(cmd, prompt, workspace, timeout, **kwargs):
        invoked.append(prompt)
        Path(cmd[cmd.index("--output-last-message") + 1]).write_text('{"completed":true}')
        kwargs["diagnostic_sink"](
            {"event": "provider_completed", "usage": {"input_tokens": 10, "output_tokens": 1}}
        )
        return subprocess.CompletedProcess(cmd, 0)

    directory = tmp_path / "wave"
    calls = WaveNativeCalls(
        directory, wave="smoke", case_id="L1", verify=lambda: None, runner=transport
    )
    try:
        calls.stage_preflight("atomic-joint-batch")
        calls.invoke(command(tmp_path), "author", tmp_path, 600)
        with pytest.raises(ConversationAllowanceExceeded, match="no paid repair"):
            calls.invoke(command(tmp_path), "repair", tmp_path, 600)
        assert invoked == ["author"]
        assert calls.budget.snapshot()["physical_calls"] == 1
    finally:
        calls.close()
    # A separate case shares the durable wave; its own one-author count starts here.
    next_case = WaveNativeCalls(
        directory, wave="smoke", case_id="L2", verify=lambda: None, runner=transport
    )
    try:
        next_case.stage_preflight("atomic-joint-batch")
        next_case.invoke(command(tmp_path), "next author", tmp_path, 600)
        assert next_case.case_usage()["case_physical_calls"] == 1
        assert next_case.budget.snapshot()["physical_calls"] == 2
    finally:
        next_case.close()


@pytest.mark.parametrize(
    "semantic_pass,contacts,expected", [(True, 1, "pass"), (False, 1, "fail"), (True, 2, "fail")]
)
def test_author_only_publication_still_requires_manual_source_adjudication(
    tmp_path, monkeypatch, semantic_pass, contacts, expected
):
    from scripts import qualify_assimilation_fail_fast as campaign
    from scripts.support import assimilation_fail_fast_oracles as oracles

    monkeypatch.setattr(campaign, "assert_frozen_imports", lambda root: {})
    supplied = []

    def manual_receipt(case_id, judgments, **kwargs):
        supplied.append(judgments)
        assert kwargs["source_texts"] == {"source": "Original source meaning"}
        assert kwargs["published_texts"] == {"entry": "Published meaning"}
        return {"source_adjudication_pass": semantic_pass}

    monkeypatch.setattr(oracles, "semantic_receipt", manual_receipt)
    case = tmp_path / "cases/L1"
    case.mkdir(parents=True)
    wave = tmp_path / "waves/smoke"
    wave.mkdir(parents=True)
    files = {
        case / "outcome.json": {
            "status": "awaiting_source_adjudication",
            "usage": {"case_physical_calls": contacts},
            "first_attempt": {"first_attempt_pass": True},
            "published_accounts": {"entry": "Published meaning"},
        },
        case / "result.json": {
            "after": {
                "evidence.items": [{"evidence_id": "source", "content": "Original source meaning"}]
            }
        },
        case / "process-replay.json": {"canonical_unchanged": True, "provider_calls": 0},
        wave / "usage.json": {
            "in_flight_calls": 0,
            "physical_calls": contacts,
            "unknown_input_calls": 0,
        },
        wave / "allowance.json": {"calls": 2},
        tmp_path / "judgments.json": [{"source": "Human supplied original-source judgment"}],
    }
    for path, value in files.items():
        path.write_text(json.dumps(value))
    if expected == "fail":
        with pytest.raises(SystemExit):
            campaign.adjudicate(tmp_path, "L1", tmp_path / "judgments.json")
    else:
        campaign.adjudicate(tmp_path, "L1", tmp_path / "judgments.json")
    receipt = json.loads((case / "adjudication.json").read_text())
    assert receipt["status"] == expected
    assert supplied == [[{"source": "Human supplied original-source judgment"}]]
    assert "One native author contact" in receipt["first_attempt_limit"]


def test_reviewer_backed_campaign_is_refused_before_any_ledger_touch(tmp_path):
    directory = tmp_path / "old-wave"
    directory.mkdir()
    policy = directory / "campaign-policy.json"
    policy.write_text(json.dumps({"case_max_physical_calls": 2, "calls": 6}))
    before = {path.name: path.read_bytes() for path in directory.iterdir()}
    with pytest.raises(ValueError, match="fresh author-only root"):
        WaveNativeCalls(
            directory,
            wave="smoke",
            case_id="L1",
            verify=lambda: None,
            runner=lambda *args, **kwargs: pytest.fail("No transport authorized"),
        )
    assert {path.name: path.read_bytes() for path in directory.iterdir()} == before
