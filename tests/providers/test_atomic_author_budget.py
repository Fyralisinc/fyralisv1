"""Atomic intake spends author contacts only; declared limits and other flows stay intact."""

import json
import subprocess
from pathlib import Path

import pytest

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.conversation_usage import (
    ConversationAllowanceExceeded,
    stage_contact_minimum,
)
from scripts.serve_company_preview import AskCalls


@pytest.mark.parametrize("goals", [False, True])
@pytest.mark.parametrize(
    "stage,correction,minimum",
    [
        ("atomic-joint-batch", False, 1),
        ("atomic-joint-batch", True, 2),
        ("atomic-joint-proposal-review", False, 1),
        ("atomic-joint-proposal-review", True, 1),
    ],
)
def test_atomic_minimum_tracks_author_and_optional_correcting_author(
    goals,
    stage,
    correction,
    minimum,
):
    assert stage_contact_minimum(stage, goals=goals, correction=correction) == minimum


def test_unrelated_personal_author_still_requires_its_independent_review():
    assert stage_contact_minimum("person-goals-prepare", goals=True, correction=True) == 2
    assert stage_contact_minimum("person-goals-review", goals=True, correction=True) == 1


@pytest.mark.parametrize("correction", [False, True])
def test_actual_provider_preflight_completes_with_exact_author_only_allowance(tmp_path, correction):
    prompts = []

    def transport(command, prompt, workspace, timeout, **kwargs):
        prompts.append(prompt)
        Path(command[command.index("--output-last-message") + 1]).write_text('{"kept":true}')
        kwargs["diagnostic_sink"]({"cli_event": "turn.completed", "usage": {"input_tokens": 0}})
        return subprocess.CompletedProcess(command, 0)

    allowance = 2 if correction else 1
    calls = AskCalls(tmp_path / "ledger", calls=allowance, runner=transport)
    provider = CodexCliProvider(
        CodexCliConfig(),
        runner=calls.invoke,
        tool_runner=calls.invoke,
        stage_preflight=lambda stage: calls.budget.require_calls(
            stage_contact_minimum(stage, goals=True, correction=correction),
            stage,
        ),
    )
    schema = {
        "type": "object",
        "properties": {"kept": {"const": True}},
        "required": ["kept"],
        "additionalProperties": False,
    }
    stages = ["atomic-joint-batch"] + (["atomic-joint-proposal-review"] if correction else [])
    for stage in stages:
        assert json.loads(
            provider._run_structured_stage(
                prompt="preserve the supported author decision",
                schema=schema,
                stage_slug=stage,
                response_label="atomic author",
            )
        ) == {"kept": True}
    assert len(prompts) == calls.budget.snapshot()["physical_calls"] == allowance
    assert calls.budget.snapshot()["unknown_input_calls"] == 0
    assert calls.budget.snapshot()["in_flight_calls"] == 0
    with pytest.raises(ConversationAllowanceExceeded):
        calls.budget.require_calls(1, "unrequested extra work")
    assert len(prompts) == allowance
    calls.close()


def test_explicit_correction_refuses_an_insufficient_existing_allowance_without_spending(tmp_path):
    calls = AskCalls(
        tmp_path / "ledger",
        calls=1,
        runner=lambda *args, **kwargs: pytest.fail("No transport authorized"),
    )
    with pytest.raises(ConversationAllowanceExceeded, match="requires at least 2"):
        calls.budget.require_calls(
            stage_contact_minimum(
                "atomic-joint-batch",
                goals=True,
                correction=True,
            ),
            "atomic-joint-batch",
        )
    assert calls.budget.snapshot()["physical_calls"] == 0
    assert not list(calls.directory.glob("call-*-request.json"))
    calls.close()
