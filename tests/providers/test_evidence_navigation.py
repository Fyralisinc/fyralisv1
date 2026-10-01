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


def test_narrow_public_reads_fetch_only_requested_issued_text_each_time():
    source, other = record(), record(1)
    current = {"evidence": [source, other]}
    available = {item["handle"]: item["content"] for item in current["evidence"]}
    requests = []

    def narrow(handles):
        requests.append(handles)
        return {handle: available[handle] for handle in handles if handle in available}

    navigation = EvidenceNavigation(
        {},
        lambda: pytest.fail("narrow read must not prepare State or Goals"),
        read_contents=narrow,
    )
    navigation.project({"evidence": {"upsert": [source, other]}}, prepared=current)
    query = [{"evidence": source["handle"], "start": 0, "end": 20}]
    assert not navigation.read(query)["reads"][0]["already_read"]
    assert navigation.read(query)["reads"][0]["already_read"]
    assert requests == [(source["handle"],), (source["handle"],)]
    with pytest.raises(ValueError, match="not currently issued"):
        navigation.read([{**query[0], "evidence": "never-issued"}])
    assert len(requests) == 2
    del available[source["handle"]]
    with pytest.raises(ValueError, match="not currently issued"):
        navigation.read(query)
    assert len(requests) == 3


def test_narrow_read_rechecks_even_full_source_revision():
    source = record()
    content = source["content"]
    navigation = EvidenceNavigation(
        {"evidence": [source]},
        lambda: pytest.fail("full preparation"),
        read_contents=lambda handles: {handle: content for handle in handles},
    )
    query = [{"evidence": source["handle"], "start": 0, "end": 20}]
    assert navigation.read(query)["reads"][0]["already_read"]
    content = "Changed record. " + content
    with pytest.raises(ValueError, match="revision changed"):
        navigation.read(query)


def test_semantic_passage_selection_batches_sources_and_preserves_surrounding_text():
    question = "When can customers enter the service?"
    distraction = ("When can customers enter the service? Unrelated sales chatter. " * 20) + "\n\n"
    relevant = "The doors open to everyone on Friday, following Thursday's access approval. "
    content = distraction + relevant * 16 + "\n\n" + ("Unrelated meeting notes. " * 70)
    records = [{**record(i), "content": content} for i in range(2)]
    batches = []

    def embed(texts):
        batches.append(texts)
        return tuple(
            ((1.0, 0.0) if text == question or relevant in text else (0.0, 1.0)) + (0.0,) * 510
            for text in texts
        )

    navigation = EvidenceNavigation({}, lambda: pytest.fail("extra read"), passage_vectors=embed)
    navigation.questions = (question,)
    result = navigation.project(
        {"evidence": {"upsert": records}}, prepared={"evidence": records}, include_passages=True
    )
    assert len(batches) == 1
    assert len(batches[0]) == len(set(batches[0]))
    assert max(map(len, batches[0])) <= 1600
    for item in result["evidence"]["upsert"]:
        assert item["navigation"]["selection"] == "semantic"
        selected = item["navigation"]["match_locations"][0]
        assert relevant in content[selected["start"] : selected["end"]]
    assert len(result["source_reads"]) == 2
    for read in result["source_reads"]:
        assert relevant in "".join(p["text"] for p in read["passages"])
        assert (
            read["start"]
            < result["evidence"]["upsert"][0]["navigation"]["match_locations"][0]["start"]
        )
