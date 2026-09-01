import json
from pathlib import Path
from typing import Any

from scripts.run_cloudflare_30_signal_retrieval_assay import _missing_fragments

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "retrieval" / "fixtures"
MANIFEST = FIXTURES / "cloudflare_30_signal_retrieval_v1.json"


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def test_cloudflare_manifest_is_sealed_coherent_and_reference_closed() -> None:
    manifest = _load(MANIFEST)
    signals = manifest["signals"]
    expected = manifest["expected"]
    assert isinstance(signals, list)
    assert isinstance(expected, dict)
    assert manifest["company"] == "Cloudflare, Inc."
    assert len(signals) == expected["signal_count"] == 30
    assert [item["ordinal"] for item in signals] == list(range(1, 31))
    assert len({item["signal_id"] for item in signals}) == 30
    assert sum(item["mode"] == "assimilate" for item in signals) == 25
    assert sum(item["mode"] == "question" for item in signals) == 5
    assert sum(item["action"]["tool"] == "replace" for item in signals) == 3
    assert sum(item["action"]["tool"] == "answer" for item in signals) == 5

    base_path = FIXTURES / str(manifest["base_corpus_fixture"])
    base = _load(base_path)
    documents = {
        item["document_id"]: item
        for item in base["documents"]
        if str(item["source_locator"]).startswith("https://")
    }
    assert len(documents) == 8
    introduced: set[str] = set()
    prior_current_meanings: set[str] = set()
    for signal in signals:
        introduced_document = signal.get("introduce_document_id")
        if introduced_document is not None:
            assert introduced_document in documents
            assert introduced_document not in introduced
            introduced.add(introduced_document)
        action = signal["action"]
        assert action["target_document_id"] in introduced
        pointer = signal["pointer"].casefold()
        assert signal["signal_id"].casefold() in pointer
        assert all(fragment.casefold() not in pointer for fragment in signal["sealed_fragments"])
        if action["tool"] == "remember":
            prior_current_meanings.add(action["meaning"])
        elif action["tool"] == "replace":
            targets = {
                meaning
                for meaning in prior_current_meanings
                if action["target_fragment"] in meaning
            }
            assert len(targets) == 1
            prior_current_meanings.difference_update(targets)
            prior_current_meanings.add(action["meaning"])

    assert introduced == set(documents)
    assert len(prior_current_meanings) == expected["final_current_propositions"] == 22
    assert expected["superseded_predecessors"] == 3
    assert expected["search_count"] == 30
    assert expected["scripted_semantic_calls"] == 60
    live_fragments = manifest["live_evaluation"]["required_current_fragments"]
    assimilation_ids = {item["signal_id"] for item in signals if item["mode"] == "assimilate"}
    assert set(live_fragments) == assimilation_ids
    for signal in signals:
        if signal["mode"] == "assimilate":
            assert not _missing_fragments(
                signal["action"]["meaning"],
                live_fragments[signal["signal_id"]],
            )


def test_manifest_and_post_signal_matrix_cover_all_retrieval_pathways() -> None:
    manifest = _load(MANIFEST)
    signals = manifest["signals"]
    expected = manifest["expected"]
    assert isinstance(signals, list)
    assert isinstance(expected, dict)
    signal_pathways = {tag for item in signals for tag in item["coverage_tags"]}
    assert signal_pathways == {
        "actor",
        "lexical",
        "lifecycle",
        "object",
        "provenance",
        "revision",
        "source",
        "time",
        "vector",
    }
    assert set(expected["required_pathways"]) == {*signal_pathways, "exact"}


def test_live_meaning_policy_accepts_supported_qualification_but_not_missing_facts() -> None:
    required = (
        "Cloudflare",
        "February 10, 2026",
        "total revenue",
        "$2,785.0 million",
        "$2,795.0 million",
    )
    qualified = (
        "Cloudflare's February 10, 2026 full-year outlook forecast total revenue of "
        "$2,785.0 million to $2,795.0 million; this was a management forecast, not actual "
        "results."
    )

    assert _missing_fragments(qualified, required) == ()
    assert _missing_fragments(
        "Cloudflare issued a February outlook for total revenue.", required
    ) == ("February 10, 2026", "$2,785.0 million", "$2,795.0 million")
