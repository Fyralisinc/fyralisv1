"""Native unversioned identity continuity; knowledge and authority versions remain exact."""

import asyncio
import json
from types import SimpleNamespace

import pytest

from fyralis.foundation import EvidenceId, HandleKind, ObjectId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_cli import _parse_transport_response
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.retrieval import ContextObject, make_run_handle
from fyralis.semantic_loop.errors import SemanticHostDefect
from tests.providers.test_goal_context_pagination import connection
from tests.providers.test_goal_gap_answer import answer, metadata
from tests.providers.test_goal_gap_answer import request as gap_request
from tests.providers.test_goal_next_answer import raw
from tests.providers.test_goal_next_answer import request as next_request
from tests.support.native_mcp import client


class IdentityPort:
    def __init__(self, before, after, identities):
        self.value, self.after, self.identities = before, after, identities
        self.turn = SimpleNamespace(current_turn=lambda: self.value)
        self.completed = self.started = self.dispatched = False
        self.deferred = None
        self.accepted, self.checked = [], []
        self.denied = set()

    def start(self):
        self.started = True

    def authorize_original(self, item):
        return EvidenceId("same-source")

    def authorize_objects(self, items):
        tokens = tuple(item.handle.token for item in items)
        self.checked.append(tokens)
        if set(tokens) & self.denied:
            raise ValueError("Object identity is no longer authorized")
        return {token: self.identities[token] for token in tokens}

    def object_reference(self, object_id):
        return make_run_handle(
            self.value.context.tenant_id,
            self.value.context.snapshot,
            HandleKind.OBJECT,
            str(object_id),
        )

    def accept(self, response):
        self.accepted.append(response)
        self.completed, self.turn = True, None


def _boundary(*, after_kind="person", keep=True, after_id="person-id"):
    initial = gap_request()
    source = initial.context.visible_evidence[0]
    identities = {}

    def turn(base, scope):
        snapshot = base.context.snapshot.model_copy(update={"scope_id": scope})
        company = make_run_handle(base.context.tenant_id, snapshot, HandleKind.OBJECT, "company-id")
        person_id = "person-id" if scope == "before" else after_id
        person = make_run_handle(base.context.tenant_id, snapshot, HandleKind.OBJECT, person_id)
        identities.update(
            {
                company.token: ObjectId("company-id"),
                person.token: ObjectId(person_id),
            }
        )
        rows = (
            ContextObject(handle=company, canonical_name="Company", kind="organization"),
            ContextObject(
                handle=person,
                canonical_name="Maya",
                kind=("person" if scope == "before" else after_kind),
            ),
        )
        if scope != "before" and not keep:
            rows = rows[:1]
        return base.model_copy(
            update={
                "context": base.context.model_copy(
                    update={
                        "snapshot": snapshot,
                        "visible_evidence": (
                            source.model_copy(
                                update={
                                    "bound_object_handles": tuple(item.handle for item in rows),
                                }
                            ),
                        ),
                        "resolved_objects": rows,
                    }
                ),
                "model_evidence_handles": (source.handle,),
            }
        )

    before, after = turn(initial, "before"), turn(next_request(), "after")
    port = IdentityPort(before, after, identities)
    tools = CodexCliProvider(CodexCliConfig())._goal_reasoning_tools(port)
    return port, tools, before, after


@pytest.mark.parametrize("kind", ["question", "action", "goal"])
def test_sdk_prior_object_rebinds_to_same_current_identity_for_each_next_branch(kind):
    port, tools, _before, after = _boundary()

    async def actor(command, environment):
        async with client(command, environment) as sdk:
            first = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
            old = next(
                row["handle"]
                for row in first["record_catalog_delta"]["objects"]["upsert"]
                if row["canonical_name"] == "Company"
            )
            port.value = after
            current = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
            expected = after.context.resolved_objects[0].handle.token
            assert old != expected and current["object_reference_aliases"][old] == expected
            await sdk.call_tool("read_goal_source", {"source": "e1"})
            proposed = raw(kind)
            proposed["calls"][0]["segments"][0]["state_entry_version_ids"] = []
            item = proposed["calls"][0]["goal_next"]["recommendation"]
            field = {
                "question": "focus_objects",
                "action": "subject_handles",
                "goal": "owner_handle",
            }[kind]
            item[field] = old if kind == "goal" else [old]
            accepted = (
                await sdk.call_tool("submit_goal_reasoning", {"result": proposed})
            ).structured_content
            assert accepted["status"] == "completed", accepted

    with CodexSearchMcpServer(None, goal_reasoning_tools=tools) as server:
        asyncio.run(actor(*connection(server)))
    item = port.accepted[0].calls[0].goal_next.recommendation
    actual = (
        item.owner_handle
        if kind == "goal"
        else (item.focus_objects[0] if kind == "question" else item.subject_handles[0])
    )
    assert actual == after.context.resolved_objects[0].handle


def test_same_identity_person_alias_is_typed_and_permission_is_fresh_at_submission():
    port, tools, before, after = _boundary()
    tools["read_goal_reasoning"]({})
    old_person = before.context.resolved_objects[1].handle.token
    # Keep a Gap phase while changing its retrieval scope/identity tokens.
    port.value = after.model_copy(update={"allow_goal_gap": True, "goal_next_context": None})
    packet = tools["read_goal_reasoning"]({})
    current_person = after.context.resolved_objects[1].handle.token
    assert packet["object_reference_aliases"][old_person] == current_person
    tools["read_goal_source"]({"source": "e1", "offset": 0})
    details = metadata()
    details["supporting_inquiries"][0]["focus_objects"] = [
        before.context.resolved_objects[0].handle.token
    ]
    details["conditions"][0]["interventions"] = [
        {
            "person": old_person,
            "kind": "confirm",
            "reason": "Maya must confirm this condition.",
            "action": "Confirm the stated condition.",
            "intended_effect": "Clarify the condition.",
            "priority": "uncertain",
            "priority_reason": "No confirmed urgency.",
            "basis_evidence": ["e1"],
        }
    ]
    proposed = {"result": answer(details)}
    port.denied.add(current_person)
    for _ in range(4):
        with pytest.raises(ValueError, match="no longer authorized"):
            tools["submit_goal_reasoning"](proposed)
    assert not port.accepted
    port.denied.clear()
    assert tools["submit_goal_reasoning"](proposed)["status"] == "completed"
    accepted = port.accepted[0].calls[0].goal_gap
    assert accepted.conditions[0].interventions[0].person.token == current_person
    assert accepted.supporting_inquiries[0].focus_objects[0] == (
        after.context.resolved_objects[0].handle
    )


@pytest.mark.parametrize("mutation", ["removed", "kind", "unknown", "merged"])
def test_identity_alias_never_promotes_absent_wrong_kind_or_unissued_reference(mutation):
    port, tools, before, after = _boundary(
        after_kind="organization" if mutation == "kind" else "person",
        keep=mutation != "removed",
        after_id="merged-id" if mutation == "merged" else "person-id",
    )
    tools["read_goal_reasoning"]({})
    old = before.context.resolved_objects[1].handle.token
    port.value = after
    current = tools["read_goal_reasoning"]({})
    if mutation != "unknown":
        assert old not in current.get("object_reference_aliases", {})
    proposed = raw("question")
    proposed["calls"][0]["goal_next"]["recommendation"]["focus_objects"] = [
        "h_foreign_conversation" if mutation == "unknown" else old,
    ]
    rejected = tools["submit_goal_reasoning"]({"result": proposed})
    assert rejected["status"] == "rejected" and rejected["reference_issue"]["kind"] == "Object"
    assert not port.accepted


def test_object_aliases_do_not_rewrite_versioned_next_conditions():
    port, tools, before, after = _boundary()
    tools["read_goal_reasoning"]({})
    old = before.context.resolved_objects[0].handle.token
    port.value = after
    packet = tools["read_goal_reasoning"]({})
    proposed = raw("action")
    item = proposed["calls"][0]["goal_next"]["recommendation"]
    item["subject_handles"] = [old]
    item["target_condition_ids"] = [old]
    with pytest.raises(ValueError, match="condition_not_issued"):
        _parse_transport_response(
            after,
            json.dumps(proposed).encode(),
            object_aliases={old: after.context.resolved_objects[0].handle},
        )
    assert packet["object_reference_aliases"][old] == after.context.resolved_objects[0].handle.token


def test_unemitted_candidate_does_not_gain_identity_continuity_from_current_visibility():
    port, tools, before, after = _boundary()
    old = make_run_handle(
        before.context.tenant_id, before.context.snapshot, HandleKind.OBJECT, "hidden-id"
    )
    current = make_run_handle(
        after.context.tenant_id, after.context.snapshot, HandleKind.OBJECT, "hidden-id"
    )
    hidden = ContextObject(handle=old, canonical_name="Hidden candidate", kind="system")
    port.identities.update({old.token: ObjectId("hidden-id"), current.token: ObjectId("hidden-id")})
    port.value = before.model_copy(
        update={
            "context": before.context.model_copy(
                update={
                    "resolved_objects": (*before.context.resolved_objects, hidden),
                }
            )
        }
    )
    first = tools["read_goal_reasoning"]({})
    assert old.token not in {
        row["handle"] for row in first["record_catalog_delta"]["objects"]["upsert"]
    }
    # The same identity is now explicitly visible. Its undisclosed old candidate
    # pointer still never became an actually issued choice in this conversation.
    port.value = after.model_copy(
        update={
            "context": after.context.model_copy(
                update={
                    "resolved_objects": (
                        *after.context.resolved_objects,
                        hidden.model_copy(
                            update={
                                "handle": current,
                            }
                        ),
                    ),
                }
            )
        }
    )
    packet = tools["read_goal_reasoning"]({})
    assert old.token not in packet.get("object_reference_aliases", {})
    proposed = raw("question")
    proposed["calls"][0]["goal_next"]["recommendation"]["focus_objects"] = [old.token]
    rejected = tools["submit_goal_reasoning"]({"result": proposed})
    assert rejected["status"] == "rejected"
    assert rejected["reference_issue"]["supplied"] == [old.token]
    assert not port.accepted


def test_failed_packet_does_not_register_identity_choices_that_were_never_emitted():
    port, tools, before, after = _boundary()
    port.value = before.model_copy(update={"max_input_characters": 128})
    with pytest.raises(SemanticHostDefect, match=r"budget|limit"):
        tools["read_goal_reasoning"]({"view": "restore"})
    assert port.checked == []
    port.value = after
    packet = tools["read_goal_reasoning"]({})
    assert before.context.resolved_objects[0].handle.token not in packet.get(
        "object_reference_aliases", {}
    )
