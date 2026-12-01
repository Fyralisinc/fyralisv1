"""Local creation binding must not reinterpret ordinary issued State owners."""

import json
from types import SimpleNamespace as NS

import pytest

from fyralis.semantic_loop import resolve_initial_state


def test_mixed_existing_and_created_state_keeps_existing_decisions(monkeypatch):
    import fyralis.retrieval
    import fyralis.semantic_loop.belief_reconciliation as reconciliation

    monkeypatch.setattr(
        reconciliation,
        "reconciliation_request",
        lambda turn: NS(
            objects=[
                NS(object=NS(token="issued"), beliefs=["old"]),
                NS(object=NS(token="created"), beliefs=[]),
            ]
        ),
    )
    monkeypatch.setattr(fyralis.retrieval, "make_run_handle", lambda *args: NS(token="created"))
    existing = {"object": "issued", "beliefs": [{"belief": "old"}], "remove": ["other"]}
    payload = {
        "response": {
            "objects": [existing, {"object": "S1/N1", "beliefs": [{"belief": None}], "remove": []}],
            "open_investigations": [{"focus_objects": ["issued", "S1/N1"]}],
        }
    }
    turn = NS(context=NS(tenant_id="t", snapshot="s"))
    result = {"local_to_object_ids": {"S1": {"N1": "id"}}}
    bound = json.loads(resolve_initial_state(payload, result, turn))
    assert bound["response"]["objects"][0] == existing
    assert bound["response"]["objects"][1]["object"] == "created"
    assert bound["response"]["open_investigations"][0]["focus_objects"] == ["issued", "created"]


def test_unique_accepted_creation_binds_bare_initial_state_owner(monkeypatch):
    import fyralis.retrieval
    import fyralis.semantic_loop.belief_reconciliation as reconciliation

    monkeypatch.setattr(
        reconciliation,
        "reconciliation_request",
        lambda turn: NS(objects=[NS(object=NS(token="created"), beliefs=[])]),
    )
    monkeypatch.setattr(fyralis.retrieval, "make_run_handle", lambda *args: NS(token="created"))
    payload = {
        "response": {
            "objects": [
                {
                    "object": "h_swan_local",
                    "beliefs": [{"belief": None, "contextual_objects": ["h_swan_local"]}],
                    "remove": [],
                }
            ],
            "open_investigations": [],
        }
    }
    bound = json.loads(
        resolve_initial_state(
            payload,
            {"local_to_object_ids": {"S2": {"h_swan_local": "id"}}},
            NS(context=NS(tenant_id="t", snapshot="s")),
        )
    )
    assert bound["response"]["objects"][0]["object"] == "created"
    assert bound["response"]["objects"][0]["beliefs"][0]["contextual_objects"] == ["created"]


def test_bare_initial_state_owner_rejects_duplicate_local_creation_id(monkeypatch):
    import fyralis.retrieval
    import fyralis.semantic_loop.belief_reconciliation as reconciliation

    monkeypatch.setattr(
        reconciliation,
        "reconciliation_request",
        lambda turn: NS(
            objects=[
                NS(object=NS(token="first"), beliefs=[]),
                NS(object=NS(token="second"), beliefs=[]),
            ]
        ),
    )
    monkeypatch.setattr(fyralis.retrieval, "make_run_handle", lambda *args: NS(token=args[-1]))
    with pytest.raises(ValueError, match="accepted new Object"):
        resolve_initial_state(
            {
                "response": {
                    "objects": [{"object": "N1", "beliefs": [{"belief": None}], "remove": []}],
                    "open_investigations": [],
                }
            },
            {"local_to_object_ids": {"S1": {"N1": "first"}, "S2": {"N1": "second"}}},
            NS(context=NS(tenant_id="t", snapshot="s")),
        )


@pytest.mark.parametrize(
    "ref,beliefs,prior,remove",
    [
        ("S1/missing", [], [], []),
        ("h_unknown", [], [], []),
        ("S1/N1", ["existing"], [], []),
        ("S1/N1", [], [{"belief": "existing"}], []),
        ("S1/N1", [], [], ["existing"]),
    ],
)
def test_unissued_or_noninitial_local_state_remains_rejected(
    monkeypatch, ref, beliefs, prior, remove
):
    import fyralis.retrieval
    import fyralis.semantic_loop.belief_reconciliation as reconciliation

    monkeypatch.setattr(
        reconciliation,
        "reconciliation_request",
        lambda turn: NS(objects=[NS(object=NS(token="created"), beliefs=beliefs)]),
    )
    monkeypatch.setattr(fyralis.retrieval, "make_run_handle", lambda *args: NS(token="created"))
    with pytest.raises(ValueError):
        resolve_initial_state(
            {
                "response": {
                    "objects": [{"object": ref, "beliefs": prior, "remove": remove}],
                    "open_investigations": [],
                }
            },
            {"local_to_object_ids": {"S1": {"N1": "id"}}},
            NS(context=NS(tenant_id="t", snapshot="s")),
        )
