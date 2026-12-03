"""Unique selected bases share one native preparation/acquisition without saved authority."""

import copy
from types import SimpleNamespace

import pytest

from fyralis.app import shared_identity_batch as batch
from fyralis.foundation import EvidenceId
from fyralis.providers.evidence_navigation import EvidenceNavigation
from tests.app.test_state_original_selection import _state, _world


def many_world(monkeypatch, count):
    session, control, work = _world(monkeypatch, 2)
    original = session.turn

    def current():
        turn = original()
        displayed = [*turn.object_local_states[0].entries]
        snapshot = session._context_preparation[1].state.object_state_snapshot
        records = [*snapshot.targets[0].current.active_entries]
        for index in range(1, count):
            token = f"belief-{index}"
            if control.get("hidden_belief") == token:
                continue
            handle = SimpleNamespace(token=token)
            displayed.append(SimpleNamespace(entry=handle, entry_version_id=f"v{index}"))
            records.append(
                SimpleNamespace(
                    handle=handle,
                    entry_version_id=f"v{index}",
                    statement=f"Answer {index}.",
                    full_support_evidence_ids=(
                        EvidenceId("source_record_0"),
                        EvidenceId(f"source_extra_{index}"),
                    ),
                )
            )
        turn.object_local_states[0].entries = tuple(displayed)
        snapshot.targets[0].current.active_entries = tuple(records)
        return turn

    session.turn = current
    session.turn()
    keys = (("belief", None), *((f"belief-{index}", None) for index in range(1, count)))
    return session, control, work, keys


@pytest.mark.parametrize("count", [1, 2, 4, 8])
def test_distinct_bases_union_acquisition_once_with_serial_output_parity(monkeypatch, count):
    serial, _, _, keys = many_world(monkeypatch, count)
    expected = tuple(serial.read_state_originals(*key) for key in keys)
    session, _, work, _ = many_world(monkeypatch, count)
    acquisitions = []
    original = session._acquire_read_evidence

    def acquire(identifiers):
        acquisitions.append(set(identifiers))
        return original(identifiers)

    session._acquire_read_evidence = acquire
    before = dict(work)
    actual = session.read_state_originals_many(keys)
    assert actual == expected
    assert len(acquisitions) == 1
    assert acquisitions[0] == {
        "source_record_0",
        "source_record_1",
        *(f"source_extra_{index}" for index in range(1, count)),
    }
    assert work["turns"] - before["turns"] == 2
    assert work["saves"] - before["saves"] == 1
    assert len(session.document_read_evidence_ids) == count + 1


@pytest.mark.parametrize("repeats", [1, 4, 8])
def test_native_navigation_duplicate_selections_keep_constant_work_and_exact_output(
    monkeypatch,
    repeats,
):
    session, _, work = _world(monkeypatch, 1)
    source = {"handle": "evidence:source_record_0", "content": "Exact original."}
    batches = []

    def acquire(reads):
        batches.append(reads)
        return session.read_state_originals_many(reads)

    nav = EvidenceNavigation(
        {"evidence": []},
        lambda: {"evidence": [source]},
        read_state_originals=lambda *_: pytest.fail("Native batch callback was bypassed"),
        read_state_originals_many=acquire,
    )
    before = dict(work)
    result = nav.read_selected([{"belief": "belief", "part": "full"}] * repeats)
    assert batches == [(("belief", None),)]
    assert work["turns"] - before["turns"] == 2
    assert work["saves"] - before["saves"] == 1
    assert len(result["reads"]) == 1
    selections = [result["state_sources"]] if repeats == 1 else result["state_sources"]
    assert len(selections) == repeats and all(row == selections[0] for row in selections)
    before = dict(work)
    replay = copy.deepcopy(result)
    for item in replay["reads"]:
        item["already_read"] = True
    assert nav.read_selected([{"belief": "belief", "part": "full"}] * repeats) == replay
    assert work["turns"] - before["turns"] == 2
    assert work["saves"] == before["saves"]


@pytest.mark.parametrize("failure", ["foreign", "hidden", "continuation", "acquisition"])
def test_group_failure_preserves_every_ledger_then_explicit_correction_completes(
    monkeypatch,
    failure,
):
    session, control, work, keys = many_world(monkeypatch, 3)
    bad = (*keys[:-1], ("foreign", None)) if failure == "foreign" else keys
    if failure == "hidden":
        control["hidden_belief"] = keys[-1][0]
    elif failure == "continuation":
        bad = (*keys[:-1], (keys[-1][0], "foreign-choice"))
    elif failure == "acquisition":
        control["acquisition_failure"] = True
    before = _state(session)
    with pytest.raises((ValueError, RuntimeError)):
        session.read_state_originals_many(bad)
    assert _state(session) == before
    if failure != "acquisition":
        assert work["saves"] == 0
    control.pop("hidden_belief", None)
    control["acquisition_failure"] = False
    accepted = session.read_state_originals_many(keys)
    assert len(accepted) == 3 and all(item["complete"] for item in accepted)
    assert len(session.document_read_evidence_ids) == 4
    # Mutating a duplicate returned header cannot change another result or its basis.
    repeated = session.read_state_originals_many((keys[0], keys[0]))
    untouched = copy.deepcopy(repeated[1])
    repeated[0]["evidence"].append("foreign")
    assert repeated[1] == untouched


def test_multiple_pages_of_one_basis_hash_full_support_once(monkeypatch):
    session, _, _ = _world(monkeypatch, 17)
    first = session.read_state_originals("belief")
    second = session.read_state_originals("belief", first["continuation"])
    calls = []
    original = batch._digest

    def digest(value):
        calls.append(value)
        return original(value)

    monkeypatch.setattr(batch, "_digest", digest)
    result = session.read_state_originals_many(
        (
            ("belief", None),
            ("belief", first["continuation"]),
            ("belief", second["continuation"]),
        )
    )
    assert sum("support" in value for value in calls) == 1
    assert [len(item["evidence"]) for item in result] == [8, 8, 1]
    assert len({handle for item in result for handle in item["evidence"]}) == 17
