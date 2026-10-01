"""Native defaults preserve source meaning and explicit exceptions across delivery."""

import copy
import json

from fyralis.providers.codex_cli import _native_joint_payload
from fyralis.providers.identity_wire import ReconciliationDelta
from fyralis.providers.native_joint_wire import compact_payload, expand
from tests.support.providers_question_review import fixture


def test_defaults_factor_only_repeated_values_and_do_not_mutate_input() -> None:
    original = {
        "object_catalog": [
            {"handle": "h_owner", "canonical_name": "Atlas", "aliases": []},
            {"handle": "h_other", "canonical_name": "Beacon", "aliases": ["Old Beacon"]},
        ],
        "objects": [
            {"object": "h_owner", "write_scope": "direct", "current_beliefs": []},
            {
                "object": "h_other",
                "write_scope": "visible_support_only",
                "current_beliefs": [
                    {
                        "belief": "state-1",
                        "formation_mode": "synthesized",
                        "current_answer": "Only if verified; the owner disputes readiness.",
                        "basis_quality_flags": ["disputed"],
                        "effective_at": None,
                    }
                ],
            },
        ],
        "evidence": [{"handle": "h_e1", "content": "Full\nsource", "quality_flags": []}],
        "goals": [{"handle": "h_g1", "close_reason": "unmet", "contextual_objects": []}],
    }
    frozen = copy.deepcopy(original)
    compact = compact_payload(original)
    assert original == frozen
    assert compact["objects"][0] == {"object": "h_owner"}
    assert compact["objects"][1]["write_scope"] == "visible_support_only"
    assert compact["objects"][1]["current_beliefs"][0] == {
        key: value
        for key, value in original["objects"][1]["current_beliefs"][0].items()
        if key != "effective_at"
    }
    assert compact["object_catalog"][1] == original["object_catalog"][1]
    assert compact["evidence"][0]["content"] == "Full\nsource"
    assert compact["goals"][0]["close_reason"] == "unmet"
    assert compact["field_defaults"]["objects"] == {"write_scope": "direct", "current_beliefs": []}


def test_native_payload_can_restore_every_default_without_semantic_inference() -> None:
    request, _ = fixture()
    native = _native_joint_payload(request)
    for owner, original in zip(native["objects"], request.objects, strict=True):
        defaults = native["field_defaults"]["objects"]
        restored = {**defaults, **owner}
        assert restored["write_scope"] == original.write_scope
        assert [row["current_answer"] for row in restored["current_beliefs"]] == [
            belief.statement for belief in original.beliefs
        ]
    assert [row["content"] for row in native["evidence"]] == [
        item.content for item in request.evidence
    ]


def test_delta_clears_stale_nondefault_metadata_and_delivers_new_state() -> None:
    initial = {
        "object_catalog": [{"handle": "h_owner", "aliases": ["Old"]}],
        "objects": [{"object": "h_owner", "write_scope": "direct", "current_beliefs": []}],
    }
    updated = copy.deepcopy(initial)
    updated["object_catalog"][0]["aliases"] = []
    updated["objects"][0].update(
        write_scope="affected_existing",
        current_beliefs=[{"belief": "state-1", "current_answer": "Supported answer"}],
    )
    delivery = ReconciliationDelta(compact_payload(initial))
    delta = delivery.update(compact_payload(updated))
    assert delta["object_catalog"]["upsert"] == [{"handle": "h_owner", "aliases": None}]
    assert delta["objects"]["upsert"] == [
        {
            "object": "h_owner",
            "write_scope": "affected_existing",
            "current_beliefs": {"remove": [], "upsert": updated["objects"][0]["current_beliefs"]},
        }
    ]
    assert "field_defaults" not in delta
    # Returning to an empty delivered view explicitly clears earlier text and scope.
    back = delivery.update(compact_payload(initial))
    assert back["objects"]["upsert"] == [
        {"object": "h_owner", "write_scope": None, "current_beliefs": None}
    ]


def test_compact_output_reconstructs_fixed_fields_and_accepts_saved_full_shape() -> None:
    full = {
        "identity_batch": {"sources": [], "finish": True},
        "response": {
            "objects": [
                {
                    "object": "h_owner",
                    "beliefs": [
                        {
                            "decision": "current",
                            "stable_question": "When?",
                            "current_answer": "Later",
                            "basis_evidence_handles": ["h_e1"],
                            "admission_path": "direct_durable",
                            "consequence": "Establishes timing",
                            "contextual_objects": [],
                        }
                    ],
                }
            ],
        },
    }
    compact = copy.deepcopy(full)
    del compact["identity_batch"]["finish"]
    del compact["response"]["objects"][0]["beliefs"][0]["decision"]
    assert expand(compact) == expand(full)
    assert len(json.dumps(compact)) < len(json.dumps(full))
    assert expand(expand(compact)) == expand(compact)
