"""Controlled native-reference boundary proofs; canonical full-flow proof is separate.

The port represents an already-authorized current turn. It supplies the independent
canonical-identity/permission oracle; it does not simulate canonical publication.
"""

import asyncio
from types import SimpleNamespace

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.foundation import EvidenceId, HandleKind, RunHandle
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.semantic_loop.errors import SemanticHostDefect
from tests.providers.test_native_goal_hardening import saved_next


class OriginalPort:
    def __init__(self, turn, identities):
        self.value = turn
        self.identities = identities
        self.denied = set()
        self.authorizations = []
        self.dispatched = False
        self.completed = False
        self.deferred = None
        self.accepted = []
        self.turn = SimpleNamespace(current_turn=lambda: self.value)

    def start(self):
        pass

    def authorize_original(self, item):
        token = item.handle.token
        self.authorizations.append((token, token not in self.denied))
        if token in self.denied:
            raise ValueError("Original Evidence is no longer authorized")
        return self.identities[token]

    def accept(self, response):
        self.accepted.append(response)
        self.completed = True
        self.turn = None


def boundary(*, body=None, mutation=None):
    _, turn, _ = saved_next()
    first = turn.context.visible_evidence[0]
    if body is not None:
        first = first.model_copy(update={"content": body, "references": ()})
    before = turn.model_copy(
        update={
            "context": turn.context.model_copy(update={"visible_evidence": (first,)}),
            "object_local_states": (),
            "question_state_entry_version_ids": (),
            "search_results": (),
            "model_evidence_handles": (first.handle,),
        }
    )
    current = first.model_copy(
        update={
            "handle": RunHandle(kind=HandleKind.EVIDENCE, token="h_current_original"),
        }
    )
    canonical = EvidenceId("same-immutable-original")
    if mutation == "body":
        current = current.model_copy(
            update={
                "content": first.content + " A later qualification is required.",
                "references": (),
            }
        )
    if mutation == "revision":
        current = current.model_copy(update={"revision_key": "next-revision"})
    after = before.model_copy(
        update={
            "model_evidence_handles": (current.handle,),
            "context": before.context.model_copy(
                update={
                    "snapshot": before.context.snapshot.model_copy(
                        update={"scope_id": "next-scope"}
                    ),
                    "visible_evidence": (current,),
                }
            ),
        }
    )
    identities = {first.handle.token: canonical, current.handle.token: canonical}
    if mutation in {"identity", "revision"}:
        identities[current.handle.token] = EvidenceId("another-immutable-original")
    port = OriginalPort(before, identities)
    tools = CodexCliProvider(CodexCliConfig(executable="/providers-disabled/codex"))
    return port, tools._goal_reasoning_tools(port), after


def issued(packet):
    assert len(packet["original_sources"]) == 1
    return packet["original_sources"][0]


def read_all(tools, card):
    while card["next_offset"] is not None:
        card = tools["read_goal_source"](
            {
                "source": card["handle"],
                "offset": card["next_offset"],
            }
        )
    assert card["complete"]
    return card


def proposal(packet, source):
    """Use only issued model-visible object choices and a known source handle."""
    objects = packet["record_catalog_delta"].get("objects", {}).get("upsert", [])
    focus = objects[0]["handle"] if objects else None
    return {
        "result": {
            "calls": [
                {
                    "tool": "answer",
                    "segments": [
                        {
                            "text": "Only the supplied dated observation is established.",
                            "factual": True,
                            "citation_handles": [source],
                            "state_entry_version_ids": [],
                        }
                    ],
                    "coverage_statement": "Only the supplied original; later outcomes are unknown.",
                    "goal_next": {
                        "status": "ready",
                        "recommendation": {
                            "type": "question",
                            "purpose": "factual",
                            "question": "Which later observation resolves this prerequisite?",
                            "rationale": "The original establishes an unresolved prerequisite.",
                            "materiality": "A later resolution changes the next commitment.",
                            "resolution_need": "A dated original confirming resolution.",
                            "focus_objects": [] if focus is None else [focus],
                            "basis_evidence": [source],
                            "reviewed_investigation_ids": [],
                            "reuse_investigation_id": None,
                            "novelty_reason": "No matching inquiry was supplied.",
                            "decision_request": None,
                        },
                    },
                }
            ]
        }
    }


def test_known_original_survives_scope_change_without_another_read_and_decodes_current_identity():
    port, tools, after = boundary()
    first = tools["read_goal_reasoning"]({"view": "restore"})
    old = issued(first)["handle"]
    read_all(tools, issued(first))
    port.value = after
    next_packet = tools["read_goal_reasoning"]({"view": "restore"})
    card = issued(next_packet)
    assert card["complete"] and card["next_offset"] is None
    assert next_packet["evidence_reference_aliases"][old] == card["handle"]
    accepted = tools["submit_goal_reasoning"](proposal(next_packet, old))
    assert accepted == {"status": "completed"}
    (call,) = port.accepted[0].calls
    assert call.segments[0].citation_handles[0].token == card["handle"]
    assert call.goal_next.recommendation.basis_evidence[0].token == card["handle"]


@pytest.mark.parametrize("mutation", ["identity", "body", "revision"])
def test_changed_or_foreign_source_does_not_inherit_prior_read_then_current_source_can_complete(
    mutation,
):
    port, tools, after = boundary(mutation=mutation)
    first = tools["read_goal_reasoning"]({"view": "restore"})
    old = issued(first)["handle"]
    read_all(tools, issued(first))
    port.value = after
    next_packet = tools["read_goal_reasoning"]({"view": "restore"})
    card = issued(next_packet)
    assert not card["complete"] and card["next_offset"] == 0
    assert old not in next_packet.get("evidence_reference_aliases", {})
    rejected = tools["submit_goal_reasoning"](proposal(next_packet, old))
    assert rejected["status"] == "rejected"
    assert rejected["reference_issue"]["kind"] == "Evidence"
    read_all(tools, card)
    assert tools["submit_goal_reasoning"](proposal(next_packet, card["handle"])) == {
        "status": "completed",
    }


def test_partial_read_carries_exact_cursor_but_cannot_publish_until_finished():
    port, tools, after = boundary(body="A bounded original. " * 2000)
    first = tools["read_goal_reasoning"]({"view": "restore"})
    old = issued(first)["handle"]
    page = tools["read_goal_source"]({"source": old, "offset": 0})
    assert not page["complete"] and page["next_offset"] > 0
    port.value = after
    next_packet = tools["read_goal_reasoning"]({"view": "restore"})
    card = issued(next_packet)
    assert card["next_offset"] == page["next_offset"]
    response = tools["submit_goal_reasoning"](proposal(next_packet, old))
    assert response["status"] == "rejected"
    assert "Read these supplied originals" in response["reason"]
    while card["next_offset"] is not None:
        card = tools["read_goal_source"]({"source": old, "offset": card["next_offset"]})
    assert tools["submit_goal_reasoning"](proposal(next_packet, old)) == {"status": "completed"}


def test_unread_old_reference_is_not_an_alias_then_explicit_read_and_correction_complete():
    port, tools, after = boundary()
    first = tools["read_goal_reasoning"]({"view": "restore"})
    old = issued(first)["handle"]
    port.value = after
    next_packet = tools["read_goal_reasoning"]({"view": "restore"})
    assert "evidence_reference_aliases" not in next_packet
    denied = tools["submit_goal_reasoning"](proposal(next_packet, old))
    assert denied["status"] == "rejected"
    assert denied["reference_issue"]["supplied"] == [old]
    card = issued(next_packet)
    read_all(tools, card)
    assert tools["submit_goal_reasoning"](proposal(next_packet, card["handle"])) == {
        "status": "completed",
    }


def test_alias_publication_checks_fresh_authority_after_delivery_then_restoration_completes():
    port, tools, after = boundary()
    first = tools["read_goal_reasoning"]({"view": "restore"})
    old = issued(first)["handle"]
    read_all(tools, issued(first))
    port.value = after
    next_packet = tools["read_goal_reasoning"]({"view": "restore"})
    current = issued(next_packet)["handle"]
    port.denied.add(current)
    with pytest.raises(ValueError, match="no longer authorized"):
        tools["submit_goal_reasoning"](proposal(next_packet, old))
    assert port.accepted == []
    assert port.authorizations[-1] == (current, False)
    port.denied.clear()
    assert tools["submit_goal_reasoning"](proposal(next_packet, old)) == {"status": "completed"}
    assert port.authorizations[-1] == (current, True)


def test_failed_packet_cannot_commit_an_unvalidated_alias_binding():
    port, tools, after = boundary()
    first = tools["read_goal_reasoning"]({"view": "restore"})
    old = issued(first)["handle"]
    read_all(tools, issued(first))
    port.value = after.model_copy(update={"max_input_characters": 128})
    with pytest.raises(SemanticHostDefect, match=r"budget|limit"):
        tools["read_goal_reasoning"]({"view": "restore"})
    current = after.context.visible_evidence[0].handle.token
    original_id = port.identities[current]
    port.identities[current] = EvidenceId("different-current-binding")
    port.value = after
    packet = tools["read_goal_reasoning"]({"view": "restore"})
    assert not issued(packet)["complete"]
    assert old not in packet.get("evidence_reference_aliases", {})
    port.identities[current] = original_id
    restored = tools["read_goal_reasoning"]({"view": "restore"})
    assert issued(restored)["complete"]
    assert restored["evidence_reference_aliases"][old] == current
    assert tools["submit_goal_reasoning"](proposal(restored, old)) == {"status": "completed"}


def test_sdk_revoked_alias_gets_feedback_then_restored_authority_completes():
    """Actual MCP encoding/feedback; the port alone controls the external authority state."""
    port, tools, after = boundary()

    async def interaction(server):
        async with (
            httpx2.AsyncClient(headers={"Authorization": "Bearer " + server.token}) as http,
            streamable_http_client(server.url, http_client=http) as streams,
            ClientSession(*streams) as sdk,
        ):
            await sdk.initialize()
            first = (
                await sdk.call_tool("read_goal_reasoning", {"view": "restore"})
            ).structured_content
            card = issued(first)
            old = card["handle"]
            while card["continuation"] is not None:
                card = (
                    await sdk.call_tool(
                        "read_goal_source",
                        {
                            "source": old,
                            "continuation": card["continuation"],
                        },
                    )
                ).structured_content
            assert card["complete"]
            # Fixture/world transition, not hidden information used to author a request.
            port.value = after
            packet = (
                await sdk.call_tool("read_goal_reasoning", {"view": "restore"})
            ).structured_content
            current = issued(packet)["handle"]
            assert packet["evidence_reference_aliases"][old] == current
            authored = proposal(packet, old)
            port.denied.add(current)
            denied = (await sdk.call_tool("submit_goal_reasoning", authored)).structured_content
            assert denied["status"] == "rejected"
            assert "no longer authorized" in denied["reason"]
            assert port.accepted == []
            port.denied.clear()
            restored = (await sdk.call_tool("submit_goal_reasoning", authored)).structured_content
            assert restored == {"status": "completed"}
            assert port.accepted[0].calls[0].segments[0].citation_handles[0].token == current

    with CodexSearchMcpServer(None, goal_reasoning_tools=tools) as server:
        asyncio.run(interaction(server))


def two_originals():
    """Independent sources in one current scope; the second needs several pages."""
    port, tools, _ = boundary()
    first = port.value.context.visible_evidence[0]
    second = first.model_copy(
        update={
            "handle": RunHandle(kind=HandleKind.EVIDENCE, token="h_independent_paged_original"),
            "content": "Independent currently authorized original. " * 1600,
            "references": (),
        }
    )
    port.identities[second.handle.token] = EvidenceId("independent-paged-original")
    port.value = port.value.model_copy(
        update={
            "context": port.value.context.model_copy(update={"visible_evidence": (first, second)}),
            "model_evidence_handles": (first.handle, second.handle),
        }
    )
    packet = tools["read_goal_reasoning"]({"view": "restore"})
    catalog = {row["handle"]: row for row in packet["record_catalog_delta"]["evidence"]["upsert"]}
    cards = packet["original_sources"]
    paged = next(
        card
        for card in cards
        if catalog[card["handle"]]["preview"].startswith(
            "Independent currently authorized original."
        )
    )
    unrelated = next(card for card in cards if card["handle"] != paged["handle"])
    return port, tools, packet, unrelated, paged


def test_source_pages_authorize_only_requested_original_despite_unrelated_revocation():
    port, tools, _, unrelated, paged = two_originals()
    read_all(tools, unrelated)
    token = paged["handle"]
    port.authorizations.clear()
    page = tools["read_goal_source"]({"source": token, "offset": 0})
    assert port.authorizations == [(token, True)]
    assert page["next_offset"] is not None
    port.denied.add(unrelated["handle"])
    port.authorizations.clear()
    page = tools["read_goal_source"]({"source": token, "offset": page["next_offset"]})
    assert port.authorizations == [(token, True)]
    assert page["next_offset"] is not None
    port.denied.add(token)
    port.authorizations.clear()
    cursor = page["next_offset"]
    with pytest.raises(ValueError, match="no longer authorized"):
        tools["read_goal_source"]({"source": token, "offset": cursor})
    assert port.authorizations == [(token, False)]
    port.denied.clear()
    while page["next_offset"] is not None:
        port.authorizations.clear()
        page = tools["read_goal_source"]({"source": token, "offset": page["next_offset"]})
        assert port.authorizations == [(token, True)]
    assert page["complete"]
    # No publication was attempted with revoked uncited input; its canonical input
    # closure remains the separate writer/release owner's requirement.
    assert port.accepted == []


def test_submit_authorizes_required_support_only_and_cited_revocation_corrects():
    port, tools, packet, unrelated, cited = two_originals()
    read_all(tools, unrelated)
    read_all(tools, cited)
    authored = proposal(packet, cited["handle"])
    token = cited["handle"]
    port.denied.add(token)
    port.authorizations.clear()
    with pytest.raises(ValueError, match="no longer authorized"):
        tools["submit_goal_reasoning"](authored)
    assert port.authorizations == [(token, False)]
    assert port.accepted == []
    port.denied.clear()
    port.authorizations.clear()
    assert tools["submit_goal_reasoning"](authored) == {"status": "completed"}
    assert port.authorizations == [(token, True)]
    assert len(port.accepted) == 1
