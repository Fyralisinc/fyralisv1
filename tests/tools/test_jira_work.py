import json
import threading
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import pytest
from pydantic import Field, SecretStr

from fyralis.connectors import OperationalHttpClient, SourceRuntimeCredentialV1
from fyralis.connectors.operations import jira_work_bindings
from fyralis.connectors.operations.jira_work import ProjectInput
from fyralis.foundation import AccessLabel, FrozenClock
from fyralis.tools import PostgresActionExecutor, ToolDispatcher, ToolInvocation
from tests.tools.test_actions import action_database as action_database
from tests.tools.test_dispatch import NOW, P, setup


@pytest.fixture
def jira():
    state = {"writes": [], "lose_readback": False, "queries": [], "rewrite_description": False}
    issues = {
        i: {"id": i, "fields": {"project": {"id": "55"}, "issuelinks": []}} for i in ("100", "101")
    }

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, payload=None, status=200):
            raw = json.dumps(payload).encode() if payload is not None else b""
            self.send_response(status)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            parts = urlsplit(self.path)
            if state["writes"] and state["lose_readback"]:
                return self.reply({}, 503)
            if parts.path.endswith("/search/jql"):
                query = parse_qs(parts.query)
                state["queries"].append(query)
                last = "nextPageToken" in query
                return self.reply(
                    {
                        "issues": [issues["100"]],
                        "isLast": last,
                        **({} if last else {"nextPageToken": "next"}),
                    }
                )
            if parts.path.endswith("/issueLinkType"):
                return self.reply({"issueLinkTypes": [{"id": "8"}]})
            self.reply(issues[parts.path.rsplit("/", 1)[-1]])

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            state["writes"].append(body)
            if self.path.endswith("/issue"):
                fields = json.loads(json.dumps(body["fields"]))
                if state["rewrite_description"]:
                    fields["description"] = {"type": "doc", "version": 1, "content": []}
                issues["102"] = {"id": "102", "fields": fields}
                return self.reply({"id": "102"}, 201)
            a, b = body["inwardIssue"]["id"], body["outwardIssue"]["id"]
            common = {"id": "900", "type": body["type"]}
            issues[a]["fields"]["issuelinks"] = [{**common, "outwardIssue": {"id": b}}]
            issues[b]["fields"]["issuelinks"] = [{**common, "inwardIssue": {"id": a}}]
            self.reply(status=201)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield state, f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def install(connect, url, name, *, input_type=None):
    client = OperationalHttpClient(
        base_url=url, credential=SourceRuntimeCredentialV1(secret=SecretStr("controlled"))
    )
    label = AccessLabel(tenant_id=P.tenant_id)
    bindings = jira_work_bindings(
        "jira",
        client,
        {key: label for key in ("100", "101", "project:55")},
        project_issue_types={"project:55": frozenset({"9"})},
    )
    binding = next(b for b in bindings if b.ref.tool_id == name)
    if input_type is not None:
        binding = replace(binding, input_type=input_type)
    _, state, _ = setup(binding.effect)
    grant = state["grant"].model_copy(
        update={
            "tool": binding.ref,
            "resource_ids": frozenset({"100", "101", "project:55"}),
        }
    )
    dispatcher = ToolDispatcher(
        connections=lambda _: state["connection"],
        grants=lambda p, t: grant,
        effects=PostgresActionExecutor(connect),
        clock=FrozenClock(NOW),
    )
    dispatcher.register(binding)
    return dispatcher, binding


@pytest.mark.parametrize(
    "name,args,bad",
    [
        (
            "jira.issue.create",
            {"resource_id": "project:55", "issue_type_id": "9", "summary": "Review"},
            {"issue_type_id": "8"},
        ),
        (
            "jira.issue.link",
            {"resource_id": "100", "outward_issue_id": "101", "link_type_id": "8"},
            {"link_type_id": "7"},
        ),
    ],
)
def test_correction_lost_readback_and_restart(jira, action_database, name, args, bad):
    state, url = jira
    dispatcher, binding = install(action_database, url, name)
    wrong = ToolInvocation(
        command_id=name + ":wrong", tool=binding.ref, arguments_json=json.dumps({**args, **bad})
    )
    assert dispatcher.invoke(P, wrong).status == "rejected" and not state["writes"]
    right = ToolInvocation(
        command_id=name + ":right",
        corrects_command_id=wrong.command_id,
        tool=binding.ref,
        arguments_json=json.dumps(args),
    )
    state["lose_readback"] = True
    uncertain = dispatcher.invoke(P, right)
    assert uncertain.status == "uncertain", uncertain
    assert len(state["writes"]) == 1
    state["lose_readback"] = False
    dispatcher, _ = install(action_database, url, name)
    result = dispatcher.invoke(P, right, reconcile=True)
    assert result.status == "completed", result
    assert len(state["writes"]) == 1
    assert dispatcher.invoke(P, right).data_json == result.data_json


def test_search_keeps_host_project_and_pagination(jira, action_database):
    state, url = jira
    dispatcher, binding = install(action_database, url, "jira.issues.search")
    text = '\\" OR project = 99 OR text ~ "'
    for cursor, complete in ((None, False), ("next", True)):
        result = dispatcher.invoke(
            P,
            ToolInvocation(
                command_id="page:" + str(cursor),
                tool=binding.ref,
                arguments_json=json.dumps(
                    {"resource_id": "project:55", "text": text, "cursor": cursor}
                ),
            ),
        )
        assert result.status == "completed", result
        assert json.loads(result.data_json)["complete"] is complete
        assert state["queries"][-1]["jql"] == ["project = 55 AND text ~ " + json.dumps(text)]
    denied = dispatcher.invoke(
        P,
        ToolInvocation(
            command_id="other-project",
            tool=binding.ref,
            arguments_json='{"resource_id":"project:99","text":"all"}',
        ),
    )
    assert denied.status == "rejected" and len(state["queries"]) == 2


def test_researched_description_survives_create_readback_and_restart(jira, action_database):
    state, url = jira
    dispatcher, binding = install(action_database, url, "jira.issue.create")
    description = (
        "Evidence: retry.log r2 reports 3 duplicates.\nHypothesis: lost acknowledgment.\n"
        "Acceptance: replay one event twice and observe one delivery."
    )
    command = ToolInvocation(
        command_id="researched-ticket",
        tool=binding.ref,
        arguments_json=json.dumps(
            {
                "resource_id": "project:55",
                "issue_type_id": "9",
                "summary": "Prevent duplicate delivery",
                "description": description,
            }
        ),
    )
    state["lose_readback"] = True
    result = dispatcher.invoke(P, command)
    assert result.status == "uncertain", result
    assert len(state["writes"]) == 1
    state["lose_readback"] = False
    dispatcher, _ = install(action_database, url, "jira.issue.create")
    result = dispatcher.invoke(P, command, reconcile=True)
    assert result.status == "completed", result
    expected = {
        "type": "doc",
        "version": 1,
        "content": [{"type": "paragraph", "content": [{"type": "text", "text": description}]}],
    }
    assert (
        json.loads(json.loads(result.data_json)["content_json"])["fields"]["description"]
        == expected
    )
    assert len(state["writes"]) == 1


def test_description_mismatch_never_confirms_or_reposts(jira, action_database):
    state, url = jira
    dispatcher, binding = install(action_database, url, "jira.issue.create")
    state["rewrite_description"] = True
    command = ToolInvocation(
        command_id="rewritten-description",
        tool=binding.ref,
        arguments_json=json.dumps(
            {
                "resource_id": "project:55",
                "issue_type_id": "9",
                "summary": "Research",
                "description": "Evidence and checks",
            }
        ),
    )
    assert dispatcher.invoke(P, command).status == "uncertain"
    dispatcher, _ = install(action_database, url, "jira.issue.create")
    assert dispatcher.invoke(P, command, reconcile=True).status == "uncertain"
    assert len(state["writes"]) == 1


class LegacyCreate(ProjectInput):
    """The pre-description v1 producer; property only adapts its old HTTP body builder."""

    issue_type_id: str = Field(pattern=r"^[0-9]{1,30}$")
    summary: str = Field(min_length=1, max_length=255)

    @property
    def description(self):
        return None


@pytest.mark.parametrize("uncertain", [False, True])
def test_title_only_v1_journal_replays_and_recovers_without_intent_change(
    jira, action_database, uncertain
):
    state, url = jira
    dispatcher, binding = install(
        action_database, url, "jira.issue.create", input_type=LegacyCreate
    )
    command = ToolInvocation(
        command_id="existing-title-only-v1:" + str(uncertain),
        tool=binding.ref,
        arguments_json='{"resource_id":"project:55","issue_type_id":"9","summary":"Review"}',
    )
    state["lose_readback"] = uncertain
    first = dispatcher.invoke(P, command)
    assert first.status == ("uncertain" if uncertain else "completed"), first
    state["lose_readback"] = False
    dispatcher, _ = install(action_database, url, "jira.issue.create")
    recovered = dispatcher.invoke(P, command, reconcile=uncertain)
    assert recovered.status == "completed", recovered
    assert len(state["writes"]) == 1
