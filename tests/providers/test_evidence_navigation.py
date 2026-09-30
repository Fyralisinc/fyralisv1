"""Automatic passage delivery shares its tool operation's fresh authorized view."""

import copy

import pytest

from fyralis.providers.evidence_navigation import EvidenceNavigation


def record(index=0):
    return {
        "handle": f"evidence-{index}",
        "content": ("Earlier context.\n\n" * 100)
        + f"needle {index} establishes the change.\n\n"
        + ("Later context.\n\n" * 100),
        "title": f"Source {index}",
        "references": [{"start": 0, "end": 7}],
    }


def test_automatic_passages_reuse_prepared_payload_across_read_groups():
    records = [record(index) for index in range(9)]
    prepared = {"evidence": records}
    delta = {"evidence": {"upsert": records}}
    original = copy.deepcopy(delta)

    def unexpected_current():
        raise AssertionError("automatic passage delivery must not prepare State again")

    automatic = EvidenceNavigation({}, unexpected_current)
    manual = EvidenceNavigation({}, lambda: prepared)
    automatic.questions = manual.questions = ("needle",)
    actual = automatic.project(delta, prepared=prepared, include_passages=True)
    expected = manual.project(delta, prepared=prepared)
    reads = []
    for item in expected["evidence"]["upsert"]:
        match = item["navigation"]["match_locations"][0]
        reads.append(
            {
                "evidence": item["handle"],
                "start": max(0, match["start"] - 500),
                "end": min(item["navigation"]["total_characters"], match["end"] + 1000),
            }
        )
    expected["source_reads"] = [
        page
        for offset in range(0, len(reads), 8)
        for page in manual.read(reads[offset : offset + 8])["reads"]
    ]
    assert actual == expected
    assert automatic.receipts == manual.receipts
    assert len(actual["source_reads"]) == 9
    assert delta == original
    repeated = automatic.project(delta, prepared=prepared, include_passages=True)
    assert all(item["already_read"] for item in repeated["source_reads"])
    assert automatic.receipts == manual.receipts


def test_public_reads_recheck_authority_even_for_already_delivered_ranges():
    source = record()
    current = {"evidence": [source]}
    calls = []

    def prepare():
        calls.append(True)
        return current

    navigation = EvidenceNavigation({}, prepare)
    navigation.project({"evidence": {"upsert": [source]}}, prepared=current)
    query = [{"evidence": source["handle"], "start": 0, "end": 20}]
    assert not navigation.read(query)["reads"][0]["already_read"]
    assert navigation.read(query)["reads"][0]["already_read"]
    assert len(calls) == 2
    current["evidence"] = []
    with pytest.raises(ValueError, match="not currently issued and authorized"):
        navigation.read(query)
    assert len(calls) == 3


def test_automatic_passages_only_read_the_prepared_authorized_sources():
    source = record()
    navigation = EvidenceNavigation({}, lambda: {"evidence": [source]})
    navigation.questions = ("needle",)
    with pytest.raises(ValueError, match="not currently issued and authorized"):
        navigation.project(
            {"evidence": {"upsert": [source]}},
            prepared={"evidence": []},
            include_passages=True,
        )
    assert navigation.receipts == []


def test_public_read_rejects_changed_revision_until_context_refreshes():
    source = record()
    current = {"evidence": [source]}
    navigation = EvidenceNavigation({}, lambda: current)
    navigation.project({"evidence": {"upsert": [source]}}, prepared=current)
    query = [{"evidence": source["handle"], "start": 0, "end": 20}]
    original = navigation.read(query)["reads"][0]
    revised = {**source, "content": "Revised context.\n\n" + source["content"]}
    current["evidence"] = [revised]
    with pytest.raises(ValueError, match="revision changed"):
        navigation.read(query)
    navigation.project({"evidence": {"upsert": [revised]}}, prepared=current)
    updated = navigation.read(query)["reads"][0]
    assert not updated["already_read"]
    assert updated["source_sha256"] != original["source_sha256"]
