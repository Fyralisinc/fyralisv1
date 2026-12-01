"""Native positive app-admission regression; no model or company account."""

from fyralis.app.workflow_authoring import WorkflowCommand
from fyralis.execution import PreparationCommand
from tests.support.slack_jira_app import AskControl, SelectionControl, installed, message, values
from tests.support.slack_jira_control import Control
from tests.support.slack_jira_simulator import company
from tests.support.unfamiliar_work_journey import Api


def test_app_selects_installed_method_with_workspace_people_and_project_scope(
    connection_factory, tmp_path
):
    with company(tmp_path) as (_, url):
        s = installed(
            connection_factory,
            tmp_path / "workspace",
            url,
            Control(),
            AskControl(),
            SelectionControl(),
        )
        command = PreparationCommand(
            command_id="native-app-B",
            instruction=message("B"),
            outcome="Research INC-42 and create a useful sourced ticket",
            values=values("B"),
            context={"kind": "ask", "question_run_id": "native-app-B"},
        )
        first = s.service.begin(s.principal, command)
        assert first["phase"] == "drafting"
        current = s.service.command(
            s.principal,
            first["authoring_id"],
            WorkflowCommand(
                command_id="select-current-method",
                expected_revision=first["revision"],
                operation="advance",
                target_digest=first["review_digest"],
                payload={},
            ),
        )
        assert current["method"] is not None and current["trial_work_id"] is not None
        work = s.host.work.read_saved(s.principal, current["trial_work_id"])
        assert work.request.resource_ids == frozenset(values("B")["resources"])
        assert (
            work.request.capability_id == s.checkpoint["bindings"][1]["capability"]["capability_id"]
        )
        wrong = command.model_copy(
            update={
                "command_id": "unknown-project-B",
                "context": command.context.model_copy(
                    update={"question_run_id": "unknown-project-B"}
                ),
                "values": {"resources": ["case-B", "project:99", "UMINAR", "UMINAS", "100"]},
            }
        )
        first = s.service.begin(s.principal, wrong)
        denied = s.service.command(
            s.principal,
            first["authoring_id"],
            WorkflowCommand(
                command_id="unknown-project-select",
                expected_revision=first["revision"],
                operation="advance",
                target_digest=first["review_digest"],
                payload={},
            ),
        )
        assert denied["trial_work_id"] is None and denied["phase"] == "needs_input"


def test_app_ask_interprets_incident_work_without_fabricating_a_source(
    connection_factory, tmp_path
):
    class CountAsk(AskControl):
        def __init__(self):
            self.calls = 0

        def deliberate(self, request):
            self.calls += 1
            return super().deliberate(request)

    with company(tmp_path) as (_, url):
        model = CountAsk()
        s = installed(
            connection_factory, tmp_path / "workspace", url, Control(), model, SelectionControl()
        )
        api = Api(s)
        try:
            text = message("B")
            result = api.call(
                "POST",
                "/ask",
                {"request_id": "incident-work-app", "question": text, "message_text": text},
            )
            if result["status"] == "running":
                result = api.call("GET", "/ask/" + result["conversation_id"] + "/events")
            assert result["status"] == "completed", result
            assert result["message_receipt"]["workflow"] is not None
            before = model.calls
            text = "Quote the original description of INC-42."
            unavailable = api.call(
                "POST",
                "/ask",
                {"request_id": "explicit-source-app", "question": text, "message_text": text},
            )
            if unavailable["status"] == "running":
                unavailable = api.call("GET", "/ask/" + unavailable["conversation_id"] + "/events")
            assert unavailable["status"] == "failed" and model.calls == before
        finally:
            api.close()
