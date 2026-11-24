"""Raw fact features are stable; structural identity credit is pair-local."""

import copy

import pytest

from fyralis.foundation import ObjectId
from fyralis.semantic_loop import state_entry_routing as routing
from tests.semantic_loop.test_state_entry_routing import _candidate


def metadata(*names, owner="owner"):
    return (
        (
            routing.StateEntryRoutingObjectMetadata(
                object_id=ObjectId(owner),
                name=names[0],
                aliases=names[1:],
            ),
        )
        if names
        else ()
    )


def packed(scores):
    return routing._pack_scored_state_entries(scores, max_entries=4, max_characters=1000)


def test_unrelated_name_occurrence_never_retokenizes_or_rescores_fact(monkeypatch):
    entry = _candidate("old", owner="owner", statement="Approval remains pending")
    signal = routing.StateEntryRoutingSignal(signal_id="old", text="Approval")
    previous = routing._score_active_state_entries((entry,), signals=(signal,))
    original = copy.deepcopy(previous)
    text_calls, signal_calls = [], []
    tokenize, score = routing._tokens, routing._score_state_signal

    def tokens(text, pattern):
        text_calls.append(text)
        return tokenize(text, pattern)

    def counted(*args, **kwargs):
        signal_calls.append(args[0].signal_id)
        return score(*args, **kwargs)

    monkeypatch.setattr(routing, "_tokens", tokens)
    monkeypatch.setattr(routing, "_score_state_signal", counted)
    names = metadata("Approval", owner="unrelated")
    current = routing._score_active_state_entries(
        (entry,),
        signals=(signal,),
        object_metadata=names,
        previous=previous,
    )
    assert text_calls == signal_calls == []
    assert current.index is previous.index
    assert current.signals["old"] is previous.signals["old"]
    assert current.matches[entry.entry.entry_version_id]
    assert previous == original
    assert packed(current) == packed(
        routing._score_active_state_entries(
            (entry,),
            signals=(signal,),
            object_metadata=names,
        )
    )


@pytest.mark.parametrize(
    "statement,text,old_names,new_names",
    [
        ("Copper delivery", "Copper", (), ("Copper",)),
        ("İstanbul delivery", "İstanbul", (), ("istanbul",)),
        ("\u017fTR capacity", "\u017fTR", (), ("STR",)),
        ("Atlas Base delivery", "Atlas Base", ("Atlas",), ("Atlas", "Atlas Base")),
        ("Orchid delivery", "Orchid", ("Orchid",), ()),
    ],
)
def test_actual_identity_alias_change_keeps_raw_index_and_fresh_receipt(
    monkeypatch,
    statement,
    text,
    old_names,
    new_names,
):
    entry = _candidate("one", owner="owner", statement=statement)
    query = routing.StateEntryRoutingSignal(
        signal_id="one",
        text=text,
        object_ids=(ObjectId("owner"),),
    )
    previous = routing._score_active_state_entries(
        (entry,),
        signals=(query,),
        object_metadata=metadata(*old_names),
    )
    original = copy.deepcopy(previous)
    index = routing._index_state_entries
    calls = []

    def counted(*args, **kwargs):
        calls.append(True)
        return index(*args, **kwargs)

    monkeypatch.setattr(routing, "_index_state_entries", counted)
    current = routing._score_active_state_entries(
        (entry,),
        signals=(query,),
        object_metadata=metadata(*new_names),
        previous=previous,
    )
    assert calls == []
    assert current.index is previous.index
    assert current.signals["one"] is not previous.signals["one"]
    assert previous == original
    assert packed(current) == packed(
        routing._score_active_state_entries(
            (entry,),
            signals=(query,),
            object_metadata=metadata(*new_names),
        )
    )


def test_identity_credit_suppresses_only_duplicate_surface_overlap():
    entry = _candidate("one", owner="owner", statement="Copper capacity remains available")
    query = routing.StateEntryRoutingSignal(
        signal_id="one",
        text="Copper capacity",
        object_ids=(ObjectId("owner"),),
    )
    result = routing.route_active_state_entries(
        (entry,),
        signals=(query,),
        object_metadata=metadata("Copper"),
        max_entries=1,
        max_characters=1000,
    )
    assert {match.pathway for match in result.decisions[0].matches} == {"object", "lexical"}


def test_changed_identity_metadata_recomputes_only_signals_using_its_structural_path(monkeypatch):
    entry = _candidate("one", owner="owner", statement="Copper capacity")
    bound = routing.StateEntryRoutingSignal(
        signal_id="bound",
        text="Copper",
        object_ids=(ObjectId("owner"),),
    )
    other = routing.StateEntryRoutingSignal(signal_id="other", text="capacity")
    previous = routing._score_active_state_entries((entry,), signals=(bound, other))
    score, calls = routing._score_state_signal, []

    def counted(*args, **kwargs):
        calls.append(args[0].signal_id)
        return score(*args, **kwargs)

    monkeypatch.setattr(routing, "_score_state_signal", counted)
    current = routing._score_active_state_entries(
        (entry,),
        signals=(bound, other),
        object_metadata=metadata("Copper"),
        previous=previous,
    )
    assert calls == ["bound"]
    assert current.signals["other"] is previous.signals["other"]
    assert current.index is previous.index


def test_presentation_and_order_changes_reuse_features_but_deliver_current_records(monkeypatch):
    one = _candidate("one", statement="Copper delivery")
    two = _candidate("two", owner="other", statement="Copper capacity")
    query = routing.StateEntryRoutingSignal(signal_id="one", text="Copper")
    previous = routing._score_active_state_entries((one, two), signals=(query,))
    changed = one.model_copy(
        update={
            "entry": one.entry.model_copy(
                update={
                    "effective_at": one.entry.created_at,
                    "basis_quality_flags": ("newly refreshed presentation",),
                }
            )
        }
    )
    score, calls = routing._score_state_signal, []

    def counted(*args, **kwargs):
        calls.append(args[0].signal_id)
        return score(*args, **kwargs)

    monkeypatch.setattr(routing, "_score_state_signal", counted)
    current = routing._score_active_state_entries(
        (two, changed),
        signals=(query,),
        previous=previous,
    )
    assert calls == []
    assert current.index is previous.index
    assert current.versions[one.entry.entry_version_id] is changed
    assert packed(current) == packed(
        routing._score_active_state_entries(
            (two, changed),
            signals=(query,),
        )
    )


def test_identity_surfaces_are_prepared_once_across_entries_and_scope_growth(monkeypatch):
    entries = tuple(
        _candidate(str(i), owner="owner", statement=f"Copper control {i}") for i in range(40)
    )
    query = routing.StateEntryRoutingSignal(
        signal_id="one",
        text="Copper",
        object_ids=(ObjectId("owner"),),
    )
    tokens, calls = routing._tokens, []

    def counted(text, pattern):
        calls.append(text)
        return tokens(text, pattern)

    monkeypatch.setattr(routing, "_tokens", counted)
    previous = routing._score_active_state_entries(
        entries,
        signals=(query,),
        object_metadata=metadata("Copper"),
    )
    assert calls.count("Copper") == 2  # One signal and one distinct label surface.
    assert previous.identity_surfaces == {"Copper": frozenset({"copper"})}
    original = copy.deepcopy(previous)
    added = query.model_copy(update={"signal_id": "new", "text": "Copper capacity"})
    calls.clear()
    current = routing._score_active_state_entries(
        entries,
        signals=(query, added),
        object_metadata=metadata("Copper"),
        previous=previous,
    )
    assert calls == ["Copper capacity"]
    assert previous == original
    assert packed(current) == packed(
        routing._score_active_state_entries(
            entries,
            signals=(query, added),
            object_metadata=metadata("Copper"),
        )
    )
