"""Independent reconstruction of initial-only native membership/default packing."""

import copy
import json

from fyralis.providers.codex_cli import _atomic_joint_prompt, _native_joint_payload
from fyralis.providers.identity_wire import ReconciliationDelta
from fyralis.providers.native_joint_wire import compact_initial_packet
from fyralis.semantic_loop import (
    ObjectLocalStateEntryHandle,
    ObjectLocalStateLifecycle,
    ReconciliationBeliefContext,
)
from tests.providers.test_precise_context_delivery import apply_objects
from tests.support.providers_question_review import fixture


def restore_initial(packet, source_cards):
    """Decode only the model-facing instructions; no production inverse is reused."""
    packet = copy.deepcopy(packet)
    defaults = packet.pop("identity_source_defaults", {})
    if "objects" in packet:
        packet["objects"] = [
            {"object": row} if isinstance(row, str) else row for row in packet["objects"]
        ]
    return packet, [{**copy.deepcopy(defaults), **copy.deepcopy(row)} for row in source_cards]


def source_cards():
    first = {
        "source": "S1",
        "protocol": "compact-v1",
        "trigger": {"evidence_id": "e1", "text_from_evidence": "h_e1"},
        "context": [],
        "accepted": False,
        "pending_decisions": None,
        "pending_issue": None,
        "withdrawal_reason": None,
        "accepted_local_references": [],
        "initial_exact_lookup_complete": False,
        "initial_exact_candidates": ["S1/C1", "S1/C2"],
        "initial_affiliation_candidates": [],
        "candidate_links": [
            {"selector": "S1/C1", "object": "h_owner"},
            {"selector": "S1/C2", "object": "h_other"},
        ],
    }
    second = {
        **copy.deepcopy(first),
        "source": "S2",
        "trigger": {"evidence_id": "e2", "author_candidate": "S2/C1"},
        "accepted": True,
        "pending_decisions": {"proposals": [{"decision_key": "I1", "action": "match"}]},
        "pending_issue": {"code": "missing_context"},
        "withdrawal_reason": "Replaced interpretation",
        "accepted_local_references": ["S2/N1"],
        "initial_exact_lookup_complete": True,
        "initial_exact_candidates": [],
        "initial_affiliation_candidates": ["S2/C1"],
        "context": [{"evidence_id": "prior", "text": "Prior source with uncertainty."}],
        "candidate_links": [{"selector": "S2/C1", "object": "h_other"}],
    }
    return [first, second]


def test_initial_packet_round_trip_retains_scopes_definitions_order_and_source_decisions():
    payload = {
        "objects": [
            {"object": "h_owner"},
            {"object": "h_read_only", "write_scope": "visible_support_only"},
            {
                "object": "h_other",
                "current_beliefs": [{"belief": "b1", "current_answer": "Maybe; unverified."}],
            },
            {"object": "h_future_field", "new_metadata": []},
        ],
        "object_catalog": [
            {"handle": "h_owner", "kind": "person", "canonical_name": "Mina"},
            {
                "handle": "h_other",
                "kind": "organization",
                "canonical_name": "Cedar",
                "aliases": ["Cedar Ops"],
            },
        ],
        "field_defaults": {"objects": {"write_scope": "direct", "current_beliefs": []}},
        "required_state_review_entry_handles": ["b1"],
        "evidence": [{"handle": "h_e1", "content": "Exact source\nwith uncertainty."}],
    }
    sources = source_cards()
    frozen = copy.deepcopy((payload, sources))
    packed, cards = compact_initial_packet(payload, sources)
    assert packed["objects"][0] == "h_owner"
    assert packed["objects"][1:] == payload["objects"][1:]
    assert packed["object_catalog"] == payload["object_catalog"]
    assert cards[0]["candidate_links"] == sources[0]["candidate_links"]
    assert "accepted" not in cards[0]
    assert cards[1]["accepted"] is True
    assert cards[1]["pending_decisions"] == sources[1]["pending_decisions"]
    assert restore_initial(packed, cards) == frozen
    assert (payload, sources) == frozen
    cards[1]["context"][0]["text"] = "Modified copy"
    assert sources == frozen[1]


def test_source_defaults_do_not_invent_absent_metadata_or_change_empty_inputs():
    sources = source_cards()
    sources[1].pop("pending_issue")
    packed, cards = compact_initial_packet({"objects": []}, sources)
    assert "pending_issue" not in packed["identity_source_defaults"]
    assert "pending_issue" not in cards[1]
    assert restore_initial(packed, cards) == ({"objects": []}, sources)
    assert compact_initial_packet({}, []) == ({}, [])
    assert compact_initial_packet({"objects": []}, []) == ({"objects": []}, [])


def test_rendered_native_prompt_reconstructs_exact_initial_context_and_accepts_later_deltas():
    full, _ = fixture()
    full = full.model_copy(
        update={
            "objects": tuple(
                owner.model_copy(
                    update={
                        "beliefs": (
                            ReconciliationBeliefContext(
                                belief=ObjectLocalStateEntryHandle(token=f"state-{index}"),
                                topic="Delivery timing",
                                lifecycle=ObjectLocalStateLifecycle.CONTINUOUS,
                                statement="Planned for August.",
                                basis_evidence_handles=(full.evidence[0].handle,),
                            ),
                        )
                    }
                )
                for index, owner in enumerate(full.objects)
            )
        }
    )
    initial = full.model_copy(
        update={
            "objects": tuple(owner.model_copy(update={"beliefs": ()}) for owner in full.objects)
        }
    )
    sources = source_cards()
    before = initial.model_dump_json()
    host_initial = _native_joint_payload(initial)
    prompt = _atomic_joint_prompt(
        initial,
        sources,
        goal_lookup_enabled=False,
        investigation_lookup_enabled=False,
        repair_feedback=None,
    )
    rendered = json.JSONDecoder().raw_decode(
        prompt.split("BELIEF_RECONCILIATION_REQUEST_JSON_BEGIN\n", 1)[1]
    )[0]
    cards = json.JSONDecoder().raw_decode(prompt.split("identity_sources=", 1)[1])[0]
    restored, restored_sources = restore_initial(rendered, cards)
    assert restored == host_initial
    assert restored_sources == sources
    assert initial.model_dump_json() == before
    assert rendered["objects"]
    assert all(isinstance(row, str) for row in rendered["objects"])
    assert all(isinstance(row, dict) for row in host_initial["objects"])
    assert "initial identity_sources cards only" in prompt
    assert "Later tool results and context_delta keep their declared formats" in prompt
    # The host still tracks ordinary rows; the normal delta updates the restored
    # initial view when an empty owner receives State, without another wire branch.
    full_payload = _native_joint_payload(full)
    delivery = ReconciliationDelta(host_initial)
    delta = delivery.update(full_payload)
    assert delta["objects"]["upsert"]
    assert apply_objects(restored, delta) == full_payload
    assert "identity_source_defaults" not in delta
    assert delivery.update(full_payload) == {}
