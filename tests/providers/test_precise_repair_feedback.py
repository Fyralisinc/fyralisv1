"""Safe feedback and stop controls through the real local MCP/process boundary."""

import asyncio
import copy
import json
import sys
from types import SimpleNamespace

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.providers.codex_transport import _run_process
from fyralis.providers.goal_wire import parse, parse_lookup_payload
from fyralis.semantic_loop.errors import (
    LocalProposalRepairError,
    QualificationToolStop,
    ToolRejection,
)
from tests.providers.shared_identity_fixture import SharedFixture
from tests.providers.test_goal_reconciliation import request, update
from tests.support.providers_shared_identity_core import final


async def invoke(server, name, arguments):
    async with (
        httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as client,
        streamable_http_client(server.url, http_client=client) as streams,
        ClientSession(*streams) as session,
    ):
        await session.initialize()
        return await session.call_tool(name, arguments)


@pytest.mark.parametrize("code", ["search_budget_exhausted", "duplicate_search_question"])
def test_expected_search_failure_preserves_public_reason_and_action(code):
    def search(_):
        raise ToolRejection(code, "Public constraint", "Public next step", "/questions")

    with CodexSearchMcpServer(search) as server:
        result = asyncio.run(invoke(server, "search_memory", {"questions": ["What changed?"]}))
    text = " ".join(item.text for item in result.content if item.type == "text")
    if code == "search_budget_exhausted":
        assert not result.is_error
        assert result.structured_content["code"] == code
        assert result.structured_content["message"] == "Public constraint"
        assert result.structured_content["next_action"] == "Public next step"
        assert "No Search rounds remain" in text
    else:
        assert code in text and "Public constraint" in text and "Public next step" in text


def test_bad_tool_arguments_identify_missing_and_extra_fields():
    with CodexSearchMcpServer(lambda _: None) as server:
        result = asyncio.run(invoke(server, "search_memory", {"question": "What changed?"}))
    payload = json.loads(result.content[0].text)
    assert payload["missing_fields"] == ["questions"]
    assert payload["unexpected_fields"] == ["question"]


@pytest.mark.parametrize(
    "case", ["search", "arguments", "structured", "state_admission", "evidence", "evidence_schema"]
)
def test_qualification_kills_provider_before_rejected_tool_returns(tmp_path, case):
    def search(_):
        raise ToolRejection("search_question_budget_exhausted", "Too many questions", "Revise")

    kwargs = {}
    name, arguments = "search_memory", {"questions": ["What changed?"]}
    if case == "arguments":
        arguments = {"question": "What changed?"}
    if case == "structured":
        kwargs["lookup_goals"] = lambda _: {"status": "rejected", "reason": "bad cursor"}
        name, arguments = "lookup_goals", {"query": {"owner": "h_owner"}}
    if case == "state_admission":
        kwargs["state_review_tools"] = {
            "stage": lambda _: {
                "settled": False,
                "admission_errors": ["unissued Evidence handle"],
                "repair_digest": "saved-proposal",
            }
        }
        name, arguments = "stage_state_changes", {"submission": {"response": {}}}
    if case in {"evidence", "evidence_schema"}:
        from fyralis.providers.evidence_navigation import EvidenceNavigation

        source = {
            "handle": "h_section",
            "content": "x" * 3621,
            "document_key": "page",
            "section_ordinal": 1,
            "section_count": 3,
        }
        kwargs["evidence_navigation"] = EvidenceNavigation(
            {"evidence": [source]}, lambda: {"evidence": [source]}
        )
        kwargs["state_review_tools"] = {"stage": lambda _: {}}
        name, arguments = (
            "read_evidence",
            {"reads": [{"evidence": "h_section", "start": -1, "end": 16000}]},
        )
        if case == "evidence_schema":
            arguments = {"reads": "bad-shape"}
    events, receipts = [], []
    marker = tmp_path / "received-response"
    with CodexSearchMcpServer(
        search,
        stop_on_rejection=True,
        event_sink=events.append,
        tool_result_sink=receipts.append,
        **kwargs,
    ) as server:
        code = f"""
import asyncio, os
from pathlib import Path
from tests.providers.test_precise_repair_feedback import invoke
from types import SimpleNamespace
async def run():
    server = SimpleNamespace(token=os.environ['TEST_TOKEN'], url=os.environ['TEST_URL'])
    await invoke(server, {name!r}, {arguments!r})
    Path({str(marker)!r}).touch()
asyncio.run(run())
"""
        with pytest.raises(QualificationToolStop):
            _run_process(
                (sys.executable, "-c", code),
                "",
                tmp_path,
                15,
                child_environment={
                    "TEST_TOKEN": server.token,
                    "TEST_URL": server.url,
                    "PYTHONPATH": str(__import__("pathlib").Path.cwd())
                    + "/src:"
                    + str(__import__("pathlib").Path.cwd()),
                },
                abort=server.raise_if_host_defect,
            )
        assert not marker.exists()
    assert not marker.exists()
    starts = [r for r in receipts if r["event"] == "tool_request_started"]
    ends = [r for r in receipts if r["event"] == "tool_request_finished"]
    assert len(starts) == len(ends) == 1
    assert starts[0]["arguments"] == arguments
    assert ends[0]["status"] == "rejected"
    assert ends[0]["tool_request_id"] == starts[0]["tool_request_id"]
    assert len([e for e in events if e["event"] == "tool_call_rejected"]) == 1
    assert all("arguments" not in e and "result" not in e for e in events)
    if case == "evidence":
        assert ends[0]["result"]["code"] == "evidence_range_out_of_bounds"
        assert ends[0]["result"]["total_characters"] == 3621
        assert ends[0]["result"]["section_count"] == 3
    if case == "arguments":
        assert ends[0]["result"]["missing_fields"] == ["questions"]


def test_spent_search_allowance_guides_same_provider_call_to_finish(tmp_path):
    calls = 0

    def search(_):
        nonlocal calls
        calls += 1
        if calls == 1:
            return SimpleNamespace(model_dump=lambda **_: {"remaining_search_rounds": 0})
        raise ToolRejection(
            "search_budget_exhausted",
            "No Search rounds remain.",
            "Finish using issued context; do not retry Search.",
        )

    events, receipts = [], []
    marker = tmp_path / "continued-after-exhaustion"
    with CodexSearchMcpServer(
        search,
        stop_on_rejection=True,
        event_sink=events.append,
        tool_result_sink=receipts.append,
    ) as server:
        code = f"""
import asyncio, os
from pathlib import Path
from tests.providers.test_precise_repair_feedback import invoke
from types import SimpleNamespace
async def run():
    server = SimpleNamespace(token=os.environ['TEST_TOKEN'], url=os.environ['TEST_URL'])
    first = await invoke(server, 'search_memory', {{'questions': ['first?']}})
    assert 'No Search rounds remain' in first.content[0].text
    second = await invoke(server, 'search_memory', {{'questions': ['again?']}})
    assert not second.is_error
    assert second.structured_content['status'] == 'exhausted'
    assert second.structured_content['remaining_search_rounds'] == 0
    Path({str(marker)!r}).touch()
asyncio.run(run())
"""
        _run_process(
            (sys.executable, "-c", code),
            "",
            tmp_path,
            15,
            child_environment={
                "TEST_TOKEN": server.token,
                "TEST_URL": server.url,
                "PYTHONPATH": str(__import__("pathlib").Path.cwd())
                + "/src:"
                + str(__import__("pathlib").Path.cwd()),
            },
            abort=server.raise_if_host_defect,
        )
        server.raise_if_host_defect()
    assert marker.exists()
    assert calls == 2
    assert not any(item["event"] == "qualification_stopped" for item in events)
    assert any(item["event"] == "search_allowance_exhausted" for item in events)
    assert [item["status"] for item in receipts if item["event"] == "tool_request_finished"] == [
        "completed",
        "completed",
    ]


@pytest.mark.parametrize(
    "field,value",
    [("owner", "h_unissued"), ("basis_evidence", ["h_unissued"]), ("desired_state", "")],
)
def test_goal_feedback_names_row_and_field(field, value):
    row = {**update(), field: value}
    _, rejection = parse(request(), [update(), row])
    assert rejection is not None and rejection.issues
    issue = rejection.issues[0]
    assert issue.path.startswith("/response/goal_updates/1")
    assert issue.message and issue.next_action


def test_goal_lookup_feedback_names_query_and_field():
    with pytest.raises(ValueError, match="/queries/1: /owner"):
        parse_lookup_payload(
            request(), {"queries": [{"owner": update()["owner"]}, {"owner": "bad"}]}
        )


@pytest.mark.parametrize(
    "field,value,label",
    [
        ("belief", "unissued-belief", "belief"),
        ("basis_evidence_handles", ["h_unissued"], "Evidence"),
        ("contextual_objects", ["h_unissued"], "Object"),
    ],
)
def test_state_handle_feedback_preserves_original_row_before_owner_grouping(field, value, label):
    from fyralis.app.shared_identity_batch import _validation_targets
    from fyralis.providers.codex_cli import _parse_belief_reconciliation_response
    from fyralis.semantic_loop import JointResponsePathError
    from tests.providers.test_goal_reconciliation import envelope

    payload = envelope(state=True)
    owner = payload["response"]["objects"][0]
    owner["beliefs"][0][field] = value
    # Parser groups repeated owners, but repair must address the original second row.
    payload["response"]["objects"].insert(
        0, {"object": owner["object"], "beliefs": [], "remove": []}
    )
    original = copy.deepcopy(payload)
    with pytest.raises(JointResponsePathError) as caught:
        _parse_belief_reconciliation_response(request(), json.dumps(payload).encode())
    error = caught.value
    row = "/response/objects/1/beliefs/0"
    assert error.path == row and error.kind == "state_belief"
    assert f"{row}/{field}" in str(error)
    assert f"issued {label} handle" in str(error)
    assert _validation_targets(error, payload) == [{"path": row, "kind": "state_belief"}]
    assert payload == original


def test_unknown_state_owner_has_only_owner_field_repair_scope():
    from fyralis.app.shared_identity_batch import _validation_targets
    from fyralis.providers.codex_cli import _parse_belief_reconciliation_response
    from fyralis.semantic_loop import JointResponsePathError
    from tests.providers.test_goal_reconciliation import envelope

    payload = envelope(state=True)
    payload["response"]["objects"][0]["object"] = "h_unissued"
    with pytest.raises(JointResponsePathError) as caught:
        _parse_belief_reconciliation_response(request(), json.dumps(payload).encode())
    assert _validation_targets(caught.value, payload) == [
        {"path": "/response/objects/0/object", "kind": "object_owner"}
    ]


def test_invalid_local_edit_is_not_a_request_for_full_repair():
    provider = CodexCliProvider(CodexCliConfig())
    previous = {"identity_batch": None, **final("N1")}
    original = copy.deepcopy(previous)
    feedback = {
        "code": "joint_response_invalid",
        "targets": [{"path": "/response/objects/0/object", "kind": "object_owner"}],
    }
    provider._run_structured_stage = lambda **_: json.dumps(
        {
            "full_repair_required": True,
            "edits": [{"path": "/response/objects/0/object", "replacement": "S1/N1"}],
        }
    )
    with pytest.raises(LocalProposalRepairError, match="cannot also contain edits"):
        provider.review_atomic_joint_proposal(SharedFixture().turn, previous, feedback)
    assert previous == original
    provider._run_structured_stage = lambda **_: json.dumps(
        {"full_repair_required": True, "edits": []}
    )
    assert provider.review_atomic_joint_proposal(SharedFixture().turn, previous, feedback) is None


def test_tool_metrics_report_wire_size_without_source_content():
    events = []

    def search(_):
        return SimpleNamespace(model_dump=lambda **_: {"private_source_text": "do not log this"})

    with CodexSearchMcpServer(search, event_sink=events.append) as server:
        asyncio.run(invoke(server, "search_memory", {"questions": ["test?"]}))
    event = next(item for item in events if item["event"] == "tool_operation")
    assert event["wall_seconds"] >= 0 and event["structured_bytes"] > 0
    assert "do not log this" not in json.dumps(event)


def test_phase_measurement_records_failed_intervals_without_masking_error():
    from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner

    runner = object.__new__(SharedIdentityBatchRunner)
    events = []
    runner.phase_sink = events.append
    with pytest.raises(ValueError, match="failure"), runner.measure("admission_validation"):
        raise ValueError("failure")
    assert events[0]["succeeded"] is False
    assert events[0]["wall_seconds"] >= 0
    assert events[0]["timing"] == "inclusive"

    def broken(_):
        raise RuntimeError("telemetry unavailable")

    runner.phase_sink = broken
    with runner.measure("context_preparation"):
        pass


def test_past_end_does_not_stop_qualification_or_drop_valid_sibling():
    from fyralis.providers.evidence_navigation import EvidenceNavigation

    source = {"handle": "section", "content": "x" * 3621, "document_key": "doc"}
    nav = EvidenceNavigation({}, lambda: {"evidence": [source]})
    nav.project({"evidence": {"upsert": [source]}}, prepared={"evidence": [source]})
    events, receipts = [], []
    with CodexSearchMcpServer(
        lambda _: None,
        evidence_navigation=nav,
        state_review_tools={"stage": lambda _: {}},
        stop_on_rejection=True,
        event_sink=events.append,
        tool_result_sink=receipts.append,
    ) as server:
        result = asyncio.run(
            invoke(
                server,
                "read_evidence",
                {
                    "reads": [
                        {"evidence": "section", "start": 4200, "end": 12000},
                        {"evidence": "section", "start": 0, "end": 300},
                    ]
                },
            )
        )
        server.raise_if_host_defect()
    payload = result.structured_content
    assert payload["reads"][0]["end_of_record"]
    assert payload["reads"][1]["passages"]
    assert not any(e["event"] == "tool_call_rejected" for e in events)
    terminal = [r for r in receipts if r["event"] == "tool_request_finished"]
    assert len(terminal) == 1 and terminal[0]["status"] == "completed"
