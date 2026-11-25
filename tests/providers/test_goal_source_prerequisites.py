"""Native Goal source prerequisites follow factual use and supplied human corrections."""

import asyncio
from types import SimpleNamespace

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.foundation import EvidenceId, HandleKind, RunHandle
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from tests.providers.test_goal_gap_answer import answer, metadata, request


def _case(*, long_source=False):
    turn = request()
    base = turn.context.visible_evidence[0]
    content = (
        "Maya corrected nominal capacity from nine to ten units. Owen owns allocation "
        "confirmation; current availability is unconfirmed. "
        + "The paper record provides historical context, without a confirmed current allocation. "
        * 65
    )
    content = content.ljust(5_582, ".")
    if long_source:
        content *= 4
    records = tuple(
        base.model_copy(
            update={
                "handle": RunHandle(kind=HandleKind.EVIDENCE, token=token),
                "content": text,
                "signal_type": signal,
                "source_locator": "synthetic://goal-source/" + token,
            }
        )
        for token, text, signal in (
            ("e1", content, "architecture_decisions.adr.decision"),
            ("e_optional", "The cafeteria replaced its noticeboard.", None),
            (
                "e_human",
                "Maya says availability is still unconfirmed; Owen should confirm "
                "the current allocation.",
                "human_goal_assessment_feedback",
            ),
            (
                "e_condition",
                "Lot B allocation remains unconfirmed.",
                "architecture_decisions.adr.decision",
            ),
        )
    )
    turn = turn.model_copy(
        update={
            "context": turn.context.model_copy(update={"visible_evidence": records}),
            "model_evidence_handles": tuple(item.handle for item in records),
        }
    )
    value = metadata()
    value["brief"].update(
        position="Maya corrected nominal capacity to ten units. Owen must confirm allocation; "
        "current availability remains unknown."
    )
    value["conditions"][0].update(
        label="Lot B allocation",
        status="unknown",
        summary="Lot B allocation remains unconfirmed.",
        basis_evidence=["e_condition"],
    )
    value.update(
        supporting_inquiries=[], next_review_at=None, review_reason=None, review_basis_evidence=[]
    )
    output = answer(value)
    output["calls"][0]["segments"][0].update(
        text=value["brief"]["position"], state_entry_version_ids=[]
    )
    output["calls"][0]["segments"].append(
        {
            "text": "Lot B allocation remains unconfirmed.",
            "factual": True,
            "citation_handles": ["e_condition"],
            "state_entry_version_ids": [],
        }
    )
    return turn, output


class NativeSession:
    """The provider boundary's typed session port; canonical publication has separate gates."""

    def __init__(self, turn):
        self.turn = SimpleNamespace(current_turn=lambda: turn)
        self.completed = False
        self.dispatched = False
        self.accepted = []
        self.authorized = []
        self.revoked = set()

    def start(self):
        pass

    def authorize_original(self, item):
        if item.handle.token in self.revoked:
            raise ValueError("Original is no longer authorized")
        self.authorized.append(item.handle.token)
        return EvidenceId("canonical:" + item.source_locator)

    def accept(self, response):
        self.accepted.append(response)
        self.completed = True
        self.turn = None


@pytest.mark.parametrize(
    "mistake", [None, "partial", "human_omitted", "structured_only", "revoked"]
)
def test_native_goal_reads_only_relevant_support_and_human_feedback_before_accepting(mistake):
    turn, output = _case(long_source=mistake == "partial")
    omitted_segment = None
    if mistake == "structured_only":
        omitted_segment = output["calls"][0]["segments"].pop()
    native = NativeSession(turn)
    provider = CodexCliProvider(CodexCliConfig())
    tools = provider._goal_reasoning_tools(native)
    submissions = []
    pages = []

    async def drive(server):
        async with (
            httpx2.AsyncClient(headers={"Authorization": "Bearer " + server.token}) as http,
            streamable_http_client(server.url, http_client=http) as streams,
            ClientSession(*streams) as sdk,
        ):
            await sdk.initialize()
            issued = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
            assert {item["handle"] for item in issued["original_sources"]} == {
                "e1",
                "e_optional",
                "e_human",
                "e_condition",
            }
            assert [item["handle"] for item in issued["mandatory_original_sources"]] == ["e_human"]
            assert "not an unconditional full-read checklist" in issued["source_read_policy"]
            assert all(
                not item["complete"] and item["next_offset"] == 0
                for item in issued["original_sources"]
            )

            async def read(source, continuation=None, *, partial=False):
                while True:
                    response = await sdk.call_tool(
                        "read_goal_source", {"source": source, "continuation": continuation}
                    )
                    body = response.structured_content
                    assert not response.is_error and body.get("status") != "rejected", body
                    pages.append((source, body["offset"], body["next_offset"]))
                    continuation = body["continuation"]
                    if partial:
                        assert continuation is not None
                        return continuation
                    if continuation is None:
                        break
                return None

            if mistake == "revoked":
                native.revoked.add("e1")
                denied = await sdk.call_tool("read_goal_source", {"source": "e1"})
                assert denied.structured_content["status"] == "rejected"
                assert "authorized" in denied.structured_content["reason"]
                assert not native.accepted
                native.revoked.clear()
            next_continuation = await read("e1", partial=mistake == "partial")
            if mistake != "human_omitted":
                await read("e_human")
            if mistake != "structured_only":
                await read("e_condition")
            first = await sdk.call_tool("submit_goal_reasoning", {"result": output})
            submissions.append(first.structured_content)
            if mistake in {"partial", "human_omitted", "structured_only"}:
                assert first.structured_content["status"] == "rejected"
                expected = {
                    "partial": "e1",
                    "human_omitted": "e_human",
                    "structured_only": "e_condition",
                }[mistake]
                assert [
                    item["handle"] for item in first.structured_content["original_sources"]
                ] == [expected]
                assert "read_goal_source" in first.structured_content["reason"]
                assert not native.accepted and not native.completed
                await read(expected, next_continuation if mistake == "partial" else None)
                if omitted_segment is not None:
                    output["calls"][0]["segments"].append(omitted_segment)
                corrected = await sdk.call_tool("submit_goal_reasoning", {"result": output})
                submissions.append(corrected.structured_content)
            assert submissions[-1]["status"] == "completed"

    with CodexSearchMcpServer(None, goal_reasoning_tools=tools) as server:
        asyncio.run(drive(server))
    assert native.completed and len(native.accepted) == 1
    assert len(submissions) == (
        2 if mistake in {"partial", "human_omitted", "structured_only"} else 1
    )
    assert "e_optional" not in native.authorized
    assert {source for source, _, _ in pages} == {"e1", "e_human", "e_condition"}
    accepted = native.accepted[0].calls[0]
    assert "Maya corrected" in accepted.segments[0].text and "Owen" in accepted.segments[0].text
    assert "unknown" in accepted.segments[0].text
    assert accepted.goal_gap.conditions[0].status == "unknown"
    assert accepted.goal_gap.conditions[0].basis_evidence[0].token == "e_condition"
    if mistake is None:
        assert [(offset, following) for source, offset, following in pages if source == "e1"] == [
            (0, None)
        ]  # The live 5,582-character shape no longer needs an avoidable tail correction.


def test_unicode_goal_pages_have_bounded_delivery_visible_progress_and_reauthorize_each_page():
    import json

    turn, _ = _case()
    source = turn.context.visible_evidence[0].model_copy(update={"content": "🧱\\\n水" * 4_000})
    turn = turn.model_copy(
        update={
            "context": turn.context.model_copy(
                update={"visible_evidence": (source, *turn.context.visible_evidence[1:])}
            )
        }
    )
    native = NativeSession(turn)
    tools = CodexCliProvider(CodexCliConfig())._goal_reasoning_tools(native)
    tools["read_goal_reasoning"]({})
    first = tools["read_goal_source"]({"source": "e1", "offset": 0})
    assert len(json.dumps(first["content"]).encode()) <= 16_384
    assert 0 < first["next_offset"] < len(source.content)
    status = tools["read_goal_reasoning"]({})["original_sources"][0]
    assert status["read_through"] == status["next_offset"] == first["next_offset"]
    assert not status["complete"]
    native.revoked.add("e1")
    with pytest.raises(ValueError, match="authorized"):
        tools["read_goal_source"]({"source": "e1", "offset": first["next_offset"]})
    native.revoked.clear()
    chunks, offset = [first["content"]], first["next_offset"]
    while offset is not None:
        page = tools["read_goal_source"]({"source": "e1", "offset": offset})
        assert len(json.dumps(page["content"]).encode()) <= 16_384
        chunks.append(page["content"])
        offset = page["next_offset"]
    assert "".join(chunks) == source.content
    status = tools["read_goal_reasoning"]({})["original_sources"][0]
    assert status["complete"] and status["read_through"] == len(source.content)
    assert status["next_offset"] is None


@pytest.mark.parametrize(
    "basis",
    [
        "brief",
        "condition",
        "intervention",
        "review",
        "next",
        "execution",
        "immediate",
        "parent",
    ],
)
def test_every_typed_structured_basis_requires_its_original_before_metadata_can_be_accepted(basis):
    from fyralis.retrieval import ContextObject
    from tests.providers.test_goal_next_answer import raw as next_payload
    from tests.providers.test_goal_next_answer import request as next_request
    from tests.providers.test_goal_outcome_answer import payload as outcome_payload
    from tests.providers.test_goal_outcome_answer import turn as outcome_turn

    turn, output = _case()
    output["calls"][0]["segments"].pop()  # The probe's e_condition occurs only in metadata.
    call = output["calls"][0]
    gap = call["goal_gap"]
    gap["conditions"][0]["basis_evidence"] = ["e1"]
    if basis == "brief":
        gap["brief"]["basis_evidence"] = ["e_condition"]
    elif basis == "condition":
        gap["conditions"][0]["basis_evidence"] = ["e_condition"]
    elif basis == "review":
        gap.update(
            next_review_at="2026-10-02T00:00:00Z",
            review_reason="Dated allocation check.",
            review_basis_evidence=["e_condition"],
        )
    elif basis == "intervention":
        turn = turn.model_copy(
            update={
                "context": turn.context.model_copy(
                    update={
                        "resolved_objects": (
                            *turn.context.resolved_objects,
                            ContextObject(
                                handle=RunHandle(kind=HandleKind.OBJECT, token="object-person"),
                                kind="person",
                                canonical_name="Owen",
                            ),
                        ),
                    }
                )
            }
        )
        gap["conditions"][0]["interventions"] = [
            {
                "person": "object-person",
                "kind": "confirm",
                "reason": "Allocation is unknown.",
                "action": "Confirm Lot B allocation.",
                "intended_effect": "Establish availability.",
                "priority": "uncertain",
                "priority_reason": "No current ordering is established.",
                "basis_evidence": ["e_condition"],
            }
        ]
    else:
        call.pop("goal_gap")
        turn = turn.model_copy(update={"allow_goal_gap": False})
        if basis == "next":
            turn = turn.model_copy(update={"goal_next_context": next_request().goal_next_context})
            call["goal_next"] = next_payload()["calls"][0]["goal_next"]
            call["goal_next"]["recommendation"]["basis_evidence"] = ["e_condition"]
        else:
            turn = turn.model_copy(
                update={"goal_outcome_context": outcome_turn().goal_outcome_context}
            )
            call["goal_outcome"] = outcome_payload()["calls"][0]["goal_outcome"]
            if basis == "execution":
                call["goal_outcome"]["execution_basis"] = ["e_condition"]
            else:
                call["goal_outcome"][basis + "_effect"]["basis_evidence"] = ["e_condition"]
    native = NativeSession(turn)
    tools = CodexCliProvider(CodexCliConfig())._goal_reasoning_tools(native)
    tools["read_goal_reasoning"]({})
    for source in ("e1", "e_human"):
        offset = 0
        while offset is not None:
            offset = tools["read_goal_source"]({"source": source, "offset": offset})["next_offset"]
    refused = tools["submit_goal_reasoning"]({"result": output})
    assert refused["status"] == "rejected", refused
    assert [item["handle"] for item in refused["original_sources"]] == ["e_condition"]
    assert not native.accepted
    tools["read_goal_source"]({"source": "e_condition", "offset": 0})
    call["segments"].append(
        {
            "text": "Lot B allocation remains unconfirmed.",
            "factual": True,
            "citation_handles": ["e_condition"],
            "state_entry_version_ids": [],
        }
    )
    assert tools["submit_goal_reasoning"]({"result": output})["status"] == "completed"
    assert len(native.accepted) == 1 and "e_optional" not in native.authorized
