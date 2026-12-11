import copy

import pytest

from fyralis.providers.evidence_navigation import EvidenceNavigation


def fixture():
    text = "Title café\n" + "Background.\n" * 200 + "Approval pending Security.\n"
    record = {"handle": "E1", "content": text, "source_item_key": "issue-1", "revision_key": "v1"}
    current = {"evidence": [record]}
    nav = EvidenceNavigation({"evidence": []}, lambda: current)
    nav.questions = ("Approval Security",)
    return nav, record, current


def test_preview_read_expand_and_preserve_original():
    nav, record, _ = fixture()
    original = copy.deepcopy(record)
    preview = nav.project({"evidence": {"upsert": [record]}})["evidence"]["upsert"][0]
    assert record == original
    assert preview["content"] is None and preview["partial_view"]
    match = preview["navigation"]["match_locations"][0]
    assert "pending Security" in match["preview"]
    assert nav.validate({"basis": ["E1"]})
    read = {"evidence": "E1", "start": match["start"], "end": match["end"]}
    result = nav.read([read])["reads"][0]
    assert result["passages"][0]["text"] == record["content"][read["start"] : read["end"]]
    assert result["source"]["revision_key"] == "v1"
    assert not nav.validate({"basis": ["E1"]})
    assert nav.read([read])["reads"][0]["already_read"]
    full = nav.read([{"evidence": "E1", "start": 0, "end": len(record["content"])}])
    assert full["reads"][0]["passages"] == [
        {"start": 0, "end": read["start"], "text": record["content"][: read["start"]]}
    ]
    assert len(nav.receipts) == 2


def test_initial_evidence_is_never_replaced_with_preview():
    nav, record, current = fixture()
    nav = EvidenceNavigation(current, lambda: current)
    assert nav.project({"evidence": {"upsert": [record]}})["evidence"]["upsert"][0] == record


def test_revocation_and_changed_content_reject_even_repeated_read():
    nav, record, current = fixture()
    nav.project({"evidence": {"upsert": [record]}})
    query = {"evidence": "E1", "start": 0, "end": 5}
    nav.read([query])
    current["evidence"] = []
    with pytest.raises(ValueError, match="authorized"):
        nav.read([query])
    current["evidence"] = [{**record, "content": "changed"}]
    with pytest.raises(ValueError, match="revision"):
        nav.read([query])


def test_batch_validates_all_ranges_before_recording_any_reads():
    nav, record, _ = fixture()
    nav.project({"evidence": {"upsert": [record]}})
    with pytest.raises(ValueError, match="range"):
        nav.read(
            [{"evidence": "E1", "start": 0, "end": 5}, {"evidence": "E1", "start": -1, "end": 2}]
        )
    assert nav.receipts == []


def test_overlong_end_is_capped_and_authorized_eof_is_normal():
    nav, record, _ = fixture()
    nav.project({"evidence": {"upsert": [record]}})
    result = nav.read([{"evidence": "E1", "start": 0, "end": 8000}])["reads"][0]
    assert result["requested"] == {"start": 0, "end": 8000}
    assert result["start"] == 0
    assert result["end"] == len(record["content"])
    assert result["passages"] == [
        {"start": 0, "end": len(record["content"]), "text": record["content"]}
    ]
    assert nav.receipts[-1]["end"] == len(record["content"])
    before = list(nav.receipts)
    eof = nav.read([{"evidence": "E1", "start": len(record["content"]), "end": 8000}])
    assert eof["reads"][0]["end_of_record"]
    assert eof["reads"][0]["passages"] == []
    assert nav.receipts == before


def test_partial_overlap_returns_only_unseen_original_ranges():
    nav, record, _ = fixture()
    nav.project({"evidence": {"upsert": [record]}})
    nav.read([{"evidence": "E1", "start": 11, "end": 23}])
    result = nav.read([{"evidence": "E1", "start": 5, "end": 25}])["reads"][0]
    assert result["passages"] == [
        {"start": 0, "end": 11, "text": record["content"][:11]},
        {"start": 23, "end": 35, "text": record["content"][23:35]},
    ]
    assert nav.read([{"evidence": "E1", "start": 5, "end": 25}])["reads"][0]["already_read"]


def test_refresh_changed_revision_clears_read_admission():
    nav, record, _ = fixture()
    nav.project({"evidence": {"upsert": [record]}})
    nav.read([{"evidence": "E1", "start": 0, "end": 5}])
    record["content"] += "New qualification."
    nav.project({"evidence": {"upsert": [record]}})
    assert nav.validate({"basis": ["E1"]})


def test_partial_dialogue_read_preserves_turn_and_offers_continuation():
    text = (
        "Alex: What if only three arrive?\n\nPramod: Five may be fine.\n"
        "Still not aligned.\n\nAlex: No answer yet."
    )
    record = {"handle": "E", "content": text}
    nav = EvidenceNavigation({"evidence": []}, lambda: {"evidence": [record]})
    end = text.index("three") + 2
    result = nav.read([{"evidence": "E", "start": 3, "end": end}])["reads"][0]
    assert result["requested"] == {"start": 3, "end": end}
    assert result["passages"][0]["text"] == text[: text.index("Pramod")]
    more = nav.read([{"evidence": "E", **result["continuation"]["after"]}])["reads"][0]
    assert more["passages"][0]["text"] == text[text.index("Pramod") :]
    assert more["continuation"]["after"] is None
    assert nav.read([{"evidence": "E", "start": 0, "end": len(text)}])["reads"][0]["already_read"]


def test_single_unbroken_paragraph_is_not_cut():
    text = "é" * 2500
    nav = EvidenceNavigation(
        {"evidence": []}, lambda: {"evidence": [{"handle": "E", "content": text}]}
    )
    result = nav.read([{"evidence": "E", "start": 9, "end": 15}])["reads"][0]
    assert result["passages"] == [{"start": 0, "end": len(text), "text": text}]


def test_issued_passage_selection_continues_and_retries_without_position_bookkeeping():
    nav, record, _ = fixture()
    preview = nav.project({"evidence": {"upsert": [record]}})["evidence"]["upsert"][0]
    choice = preview["navigation"]["match_locations"][0]["choice"]
    first = nav.read_selected([{"evidence": "E1", "part": "start"}])["reads"][0]
    next_choice = first["continuation"]["after"]
    assert isinstance(next_choice, str)
    second = nav.read_selected([{"evidence": "E1", "part": next_choice}])["reads"][0]
    receipts = list(nav.receipts)
    retry = nav.read_selected([{"evidence": "E1", "part": next_choice}])["reads"][0]
    assert retry["passages"] == second["passages"]
    assert nav.receipts == receipts
    selected = nav.read_selected([{"evidence": "E1", "part": choice}])["reads"][0]
    assert "Approval pending Security." in "".join(p["text"] for p in selected["passages"])
    assert record["content"] == fixture()[1]["content"]


def test_selected_passages_reauthorize_and_reject_foreign_stale_or_numeric_choices():
    nav, record, current = fixture()
    preview = nav.project({"evidence": {"upsert": [record]}})["evidence"]["upsert"][0]
    choice = preview["navigation"]["match_locations"][0]["choice"]
    with pytest.raises(ValueError, match="host-owned"):
        nav.read_selected([{"evidence": "E1", "start": 0, "end": 1}])
    with pytest.raises(ValueError, match="Unknown or foreign"):
        nav.read_selected([{"evidence": "E1", "part": "passage:not-issued"}])
    current["evidence"] = []
    with pytest.raises(ValueError, match="authorized"):
        nav.read_selected([{"evidence": "E1", "part": choice}])
    current["evidence"] = [{**record, "content": record["content"] + "\nnew revision"}]
    with pytest.raises(ValueError, match="revision"):
        nav.read_selected([{"evidence": "E1", "part": choice}])
    assert nav.receipts == []
    current["evidence"] = [record]
    assert nav.read_selected([{"evidence": "E1", "part": choice}])["reads"][0]["passages"]


def test_automatic_native_passage_delivery_also_issues_continuation_choices():
    body = "Approval context.\n\n" + "Earlier discussion.\n\n" * 180
    records = {"evidence": [{"handle": "h", "content": body}]}
    navigation = EvidenceNavigation({"evidence": []}, lambda: records)
    navigation.questions = ("Approval",)
    view = navigation.project({"evidence": {"upsert": records["evidence"]}}, include_passages=True)
    passage = view["source_reads"][0]
    choice = passage["continuation"]["after"]
    assert isinstance(choice, str)
    continued = navigation.read_selected([{"evidence": "h", "part": choice}])
    assert continued["reads"][0]["passages"]


def test_automatic_search_passages_share_one_fresh_acquisition():
    body = "Approval context.\n\n" + "Earlier discussion.\n\n" * 180
    records = [{"handle": f"E{i}", "content": body} for i in range(9)]
    available = {record["handle"]: record["content"] for record in records}
    acquisitions = []

    def acquire(handles):
        acquisitions.append(handles)
        return {h: available[h] for h in handles if h in available}

    navigation = EvidenceNavigation(
        {"evidence": []},
        lambda: {"evidence": records},
        read_contents=acquire,
    )
    navigation.questions = ("Approval",)
    view = navigation.project({"evidence": {"upsert": records}}, include_passages=True)
    assert acquisitions == [tuple(available)]
    assert [row["evidence"] for row in view["source_reads"]] == list(available)
    assert all(row["passages"] for row in view["source_reads"])
    assert all(row["continuation"]["after"] for row in view["source_reads"])

    choice = view["source_reads"][0]["continuation"]["after"]
    del available["E0"]
    with pytest.raises(ValueError, match="authorized"):
        navigation.read_selected([{"evidence": "E0", "part": choice}])
    available["E0"] = body
    assert navigation.read_selected([{"evidence": "E0", "part": choice}])["reads"][0]["passages"]
