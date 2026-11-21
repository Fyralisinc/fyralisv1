"""Unhinted native app admission and task-set isolation, without provider contacts."""

import json

import pytest

from fyralis.app.workflow_authoring import WorkflowCommand
from fyralis.execution import PreparationCommand
from tests.support.slack_jira_app import installed, values
from tests.support.slack_jira_simulator import company
from tests.support.slack_jira_unseen import (
    DOCUMENTS,
    EXISTING_ISSUE,
    MESSAGES,
    AskControl,
    Control,
    SelectionControl,
)
from tests.support.unfamiliar_work_journey import Api


def test_original_task_gate_cannot_open_an_unseen_allowance(tmp_path, monkeypatch):
    from scripts import qualify_slack_jira_app as app

    gate = app.AppGate(
        run_id="unseen",
        source_manifest={},
        checks={key: True for key in app.REQUIRED},
        native_probe={"task_set": "original"},
    )
    path = tmp_path / "original-gate.json"
    path.write_text(gate.model_dump_json())
    monkeypatch.setattr(app, "manifest", lambda static: {})
    with pytest.raises(ValueError, match="Foreign task-set"):
        app.run(tmp_path / "unseen", tmp_path, "unseen", gate=path, task_set="unseen-v1")
    assert not (tmp_path / "unseen" / "model-contacts.jsonl").exists()
    assert not (tmp_path / "allowance-opened.json").exists()


def test_unhinted_requests_preserve_fresh_inputs_and_native_selection(connection_factory, tmp_path):
    assert all(
        "method" not in text.lower() and "capability:" not in text and "binding" not in text.lower()
        for text in MESSAGES.values()
    )
    with company(tmp_path, existing_issue=EXISTING_ISSUE) as (state, url):
        s = installed(
            connection_factory,
            tmp_path / "files",
            url,
            Control(),
            AskControl(),
            SelectionControl(),
            documents=DOCUMENTS,
        )
        assert state["issues"]["100"] == EXISTING_ISSUE
        api = Api(s)
        try:
            result = api.call(
                "POST",
                "/ask",
                {
                    "request_id": "unhinted-api",
                    "question": MESSAGES["A"],
                    "message_text": MESSAGES["A"],
                },
            )
            if result["status"] == "running":
                result = api.call("GET", "/ask/" + result["conversation_id"] + "/events")
            assert result["status"] == "completed", result
            assert result["message_receipt"]["workflow"] is not None
        finally:
            api.close()
        for c in "ABC":
            command = PreparationCommand(
                command_id="unhinted-" + c,
                instruction=MESSAGES[c],
                outcome="Complete the request",
                values=values(c),
                context={"kind": "ask", "question_run_id": "unhinted-" + c},
            )
            assert command.selection is None
            initial = s.service.begin(s.principal, command)
            selected = s.service.command(
                s.principal,
                initial["authoring_id"],
                WorkflowCommand(
                    command_id="select-" + c,
                    expected_revision=initial["revision"],
                    operation="advance",
                    target_digest=initial["review_digest"],
                    payload={},
                ),
            )
            assert selected["trial_work_id"] and selected["method"]
            frame = s.host.work.read_saved(s.principal, selected["trial_work_id"])
            assert frame.request.resource_ids == frozenset(values(c)["resources"])
            if c != "A":
                refs = s.host.artifacts.index(s.principal, "case-" + c, 0, 100).artifacts
                assert {ref.artifact_id for ref in refs} == set(DOCUMENTS[c])
                for ref in refs:
                    assert (
                        s.host.artifacts.read(s.principal, ref).decode()
                        == DOCUMENTS[c][ref.artifact_id]
                    )
            journal = s.service.store.read(s.principal, initial["authoring_id"])
            assert MESSAGES[c] in json.dumps(journal.model_dump(mode="json"))
