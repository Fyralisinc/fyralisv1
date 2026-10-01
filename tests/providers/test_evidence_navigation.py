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


def test_narrow_read_accepts_visible_goal_support_and_still_rechecks_access():
    support = "goal-support"
    source = {"handle": "search-source", "content": "A Search-issued source. " * 120}
    available = {
        source["handle"]: source["content"],
        support: "An independently issued Goal support document.",
    }
    requests = []

    def narrow(handles):
        requests.append(handles)
        return {handle: available[handle] for handle in handles if handle in available}

    navigation = EvidenceNavigation(
        {}, lambda: pytest.fail("narrow read must not prepare context"), read_contents=narrow
    )
    prepared = {
        "evidence": [source],
        "goal_lookup_definitions": [{"handle": "goal-1", "basis_evidence": [support]}],
    }
    navigation.project({"evidence": {"upsert": [source]}}, prepared=prepared)
    query = [{"evidence": support, "start": 0, "end": 100}]
    mixed = [{"evidence": source["handle"], "start": 0, "end": 100}, *query]
    result = navigation.read(mixed)["reads"]
    assert [row["passages"][0]["text"] for row in result] == [
        available[source["handle"]],
        available[support],
    ]
    assert all(row["source_sha256"] for row in result)
    assert requests == [(source["handle"], support)]
    with pytest.raises(ValueError, match="not currently issued"):
        navigation.read([{**query[0], "evidence": "unissued"}])
    assert len(requests) == 1
    del available[support]
    with pytest.raises(ValueError, match="not currently issued"):
        navigation.read(query)
    assert len(requests) == 2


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


@pytest.mark.parametrize("start,end", [(-1, 20), (20, 20), (20, 10), (True, 40), (0, 1.5)])
def test_range_rejection_has_authorized_bounds_without_claiming_document_complete(start, end):
    from fyralis.providers.evidence_navigation import EvidenceReadError

    source = {
        "handle": "section-one",
        "content": "x" * 3621,
        "document_key": "page",
        "section_ordinal": 1,
        "section_count": 3,
    }
    nav = EvidenceNavigation({"evidence": [source]}, lambda: {"evidence": [source]})
    with pytest.raises(EvidenceReadError) as caught:
        nav.read([{"evidence": "section-one", "start": start, "end": end}])
    feedback = caught.value.feedback
    assert feedback["path"] == "/reads/0"
    assert feedback["total_characters"] == 3621
    assert feedback["section_count"] == 3
    assert feedback["already_fully_delivered"] is True
    assert "read_document_sections" in feedback["next_action"]
    assert nav.receipts == []


def test_mixed_range_rejection_does_not_mark_valid_prefix_as_read():
    source = record()
    nav = EvidenceNavigation({}, lambda: {"evidence": [source]})
    nav.project({"evidence": {"upsert": [source]}}, prepared={"evidence": [source]})
    with pytest.raises(ValueError):
        nav.read(
            [
                {"evidence": source["handle"], "start": 0, "end": 50},
                {"evidence": source["handle"], "start": -1, "end": 100001},
            ]
        )
    assert nav.receipts == []
    assert not nav.read([{"evidence": source["handle"], "start": 0, "end": 500000}])["reads"][0][
        "already_read"
    ]


def test_full_document_section_read_delivers_long_text_without_preview():
    source = record()
    nav = EvidenceNavigation({}, lambda: {"evidence": [source]})
    result = nav.project(
        {"evidence": {"upsert": [source]}},
        prepared={"evidence": [source]},
        full_handles={source["handle"]},
    )
    assert result["evidence"]["upsert"][0]["content"] == source["content"]
    assert "partial_view" not in result["evidence"]["upsert"][0]
    assert nav.read([{"evidence": source["handle"], "start": 0, "end": 999999}])["reads"][0][
        "already_read"
    ]


def test_explicit_document_read_upgrades_previously_issued_unchanged_preview():
    source = record()
    prepared = {"evidence": [source]}
    nav = EvidenceNavigation({}, lambda: prepared)
    assert nav.project({"evidence": {"upsert": [source]}}, prepared=prepared)["evidence"]["upsert"][
        0
    ]["partial_view"]
    full = nav.project({}, prepared=prepared, full_handles={source["handle"]})
    assert full["evidence"]["upsert"][0]["content"] == source["content"]
    assert nav.validate({"basis": [source["handle"]]}) == ()
    assert nav.project({}, prepared=prepared, full_handles={source["handle"]}) == {}


@pytest.mark.parametrize("fully_delivered", [False, True])
@pytest.mark.parametrize("start", [3621, 4200, 6500])
def test_past_end_is_empty_and_does_not_grant_read_credit(fully_delivered, start):
    source = {
        "handle": "section",
        "content": "x" * 3621,
        "document_key": "doc",
        "section_ordinal": 1,
        "section_count": 3,
    }
    nav = EvidenceNavigation(
        {"evidence": [source]} if fully_delivered else {}, lambda: {"evidence": [source]}
    )
    if not fully_delivered:
        nav.project({"evidence": {"upsert": [source]}}, prepared={"evidence": [source]})
    result = nav.read([{"evidence": "section", "start": start, "end": 12000}])["reads"][0]
    assert result["end_of_record"] and result["passages"] == []
    assert result["start"] == result["end"] == 3621
    assert result["already_fully_delivered"] == fully_delivered
    assert result["requested"] == {"start": start, "end": 12000}
    assert result["source"]["section_count"] == 3
    assert nav.receipts == []
    assert bool(nav.validate({"basis_evidence": ["section"]})) == (not fully_delivered)
    if not fully_delivered:
        mixed = nav.read(
            [
                {"evidence": "section", "start": start, "end": 12000},
                {"evidence": "section", "start": 0, "end": 300},
            ]
        )["reads"]
        assert mixed[0]["end_of_record"] and mixed[1]["passages"]
        assert len(nav.receipts) == 1
