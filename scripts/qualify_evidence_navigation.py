"""Offline delivery proof on saved Alpen Search; range choice is scripted, not a model result."""

import argparse
import hashlib
import json
from pathlib import Path

from fyralis.providers.evidence_navigation import EvidenceNavigation


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    events = [json.loads(line) for line in args.receipt.read_text().splitlines()]
    event = next(e for e in events if e.get("event") == "tool_result")
    records = [
        {**record, "handle": record["handle"]["token"]}
        for record in event["result"]["search"]["results"]["visible_evidence"]
    ]
    packet = {"evidence": records}
    navigation = EvidenceNavigation({"evidence": []}, lambda: packet)
    navigation.questions = tuple(event["questions"])
    previews = navigation.project({"evidence": {"upsert": records}})
    # Explicit saved-case oracle, not a general ranking algorithm or live-model choice.
    record = next(r for r in records if "Operator set composition" in r["content"])
    text = record["content"]
    anchor = text.index("Operator set composition")
    start = text.rfind("\n", 0, anchor) + 1
    end = text.find("\n", anchor)
    end = len(text) if end < 0 else end + 1
    read = navigation.read([{"evidence": record["handle"], "start": start, "end": end}])
    passage = read["reads"][0]["passages"][0]
    assert passage["text"] == text[passage["start"] : passage["end"]]
    start, end = read["reads"][0]["start"], read["reads"][0]["end"]
    assert "internal-only at launch, or external partners from day one?" in passage["text"]
    expanded = navigation.read(
        [
            {
                "evidence": record["handle"],
                "start": max(0, start - 350),
                "end": min(len(text), end + 350),
            }
        ]
    )
    assert all(p["end"] <= start or p["start"] >= end for p in expanded["reads"][0]["passages"])
    original_chars = sum(len(r["content"]) for r in records)
    preview_chars = sum(
        len(m["preview"])
        for r in previews["evidence"]["upsert"]
        for m in r["navigation"]["match_locations"]
    )
    read_chars = len(passage["text"]) + sum(
        len(p["text"]) for p in expanded["reads"][0]["passages"]
    )
    summary = {
        "qualification": "offline scripted range selection; no live model or DB writes",
        "receipt_sha256": hashlib.sha256(args.receipt.read_bytes()).hexdigest(),
        "records": len(records),
        "original_source_characters": original_chars,
        "preview_source_characters": preview_chars,
        "read_source_characters": read_chars,
        "source_character_reduction_percent": round(
            100 * (1 - (preview_chars + read_chars) / original_chars), 2
        ),
        "operator_uncertainty_preserved": True,
        "overlap_not_resent": True,
        "original_offsets_exact": True,
        "read_receipts": navigation.receipts,
        "limitations": [
            "Script chose the known operator-composition line",
            "Source characters exclude metadata and tool-schema overhead",
            "Search shortlist, ranking and existing budgets are unchanged",
            "No live quality, latency or token savings claim",
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
