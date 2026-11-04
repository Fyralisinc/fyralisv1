import gzip
import json
from pathlib import Path

from scripts.build_changing_company_story import build
from scripts.evaluate_changing_company_story import evaluate


def test_frozen_corpus_rebuilds_and_routes_one_correction_outside_160_members(tmp_path):
    root = Path("benchmarks/changing_company_story_v1")
    for name in ("questions.json", "expectations.json"):
        (tmp_path / name).write_bytes((root / name).read_bytes())
    corpus, company = build(tmp_path)
    assert corpus.total_native_records == 161
    for item in (company.signals, company.native_records, company.sources, company.entities):
        assert (tmp_path / item.path).read_bytes() == (root / item.path).read_bytes()
    signals = [
        json.loads(line)
        for line in gzip.decompress((tmp_path / company.signals.path).read_bytes()).splitlines()
    ]
    revisions = [x for x in signals if x["predecessor_revision_key"]]
    assert len(revisions) == 1
    assert revisions[0]["ordinal"] == 101
    normal = [x for x in signals if not x["predecessor_revision_key"]]
    assert len(normal) == 160
    assert all(
        len({tuple(x["required_compartments"]) for x in normal[i : i + 20]}) == 1
        for i in range(0, 160, 20)
    )
    assert all(x["occurred_at"] <= x["arrived_at"] for x in signals)
    runtime = gzip.decompress((tmp_path / company.native_records.path).read_bytes()).decode()
    assert '"expected"' not in runtime and '"ground_truth"' not in runtime


def test_mechanical_evaluator_rejects_leak_and_ritual_search():
    handle = {"token": "evidence-new"}
    answer = {
        "id": "Q3",
        "question": "original record?",
        "compartments": [],
        "answered": True,
        "answer": {
            "rendered_text": "Measured three days.",
            "segments": [{"factual": True, "citations": [{"handle": handle}]}],
        },
    }
    request = {
        "context": {"trigger": {"question": "original record?"}, "visible_evidence": []},
        "search_results": [{"results": {"visible_evidence": [{"handle": handle}]}}],
    }
    call = {"event": "started", "stage": "question", "request": request}
    # The initial call precedes Search; the final call must cite a genuinely new result.
    initial = {
        "event": "started",
        "stage": "question",
        "request": {"context": request["context"], "search_results": []},
    }
    assert evaluate([answer], [initial, call])["mechanical_passed"]
    ritual = {
        **initial,
        "request": {
            "context": {
                "trigger": {"question": "original record?"},
                "visible_evidence": [{"handle": handle}],
            },
            "search_results": [],
        },
    }
    assert not evaluate([answer], [ritual, call])["mechanical_passed"]
    leak = {
        **answer,
        "id": "Q5-public",
        "answer": {**answer["answer"], "rendered_text": "February 14, ORBIT-PRIVATE-714"},
    }
    assert not evaluate([leak], [])["mechanical_passed"]
    unsupported = {
        **answer,
        "answer": {**answer["answer"], "segments": [{"factual": True, "citations": []}]},
    }
    assert not evaluate([unsupported], [initial, call])["mechanical_passed"]
