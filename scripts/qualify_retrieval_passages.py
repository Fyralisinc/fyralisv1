"""Offline passage experiment on already-authorized saved Search records; no runtime wiring."""

import argparse
import hashlib
import json
import re
from pathlib import Path

from fyralis.retrieval.execution import _lexical_websearch_query


def select_passages(content: str, question: str) -> list[dict[str, object]]:
    """Select two best paragraphs with neighbors; keep exact offsets, never synthesize text."""
    terms = set(re.findall(r'"([^"]+)"', _lexical_websearch_query(question)))
    paragraphs = list(re.finditer(r"\S[\s\S]*?(?=\n[ \t]*\n|\Z)", content))
    scores = [len(terms & set(re.findall(r"\w+", p.group().casefold()))) for p in paragraphs]
    ranked = sorted(range(len(paragraphs)), key=lambda i: (-scores[i], i))
    selected = set()
    for index in [i for i in ranked if scores[i]][:2]:
        selected.update(range(max(0, index - 1), min(len(paragraphs), index + 2)))
    spans: list[tuple[int, int]] = []
    for index in sorted(selected):
        start, end = paragraphs[index].span()
        if spans and not content[spans[-1][1] : start].strip():
            spans[-1] = (spans[-1][0], end)
        else:
            spans.append((start, end))
    return [{"start": start, "end": end, "text": content[start:end]} for start, end in spans]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    events = [json.loads(line) for line in args.receipt.read_text().splitlines()]
    searches = [event for event in events if event.get("event") == "tool_result"]
    results = []
    for event in searches:
        question = " ".join(event["questions"])
        records = []
        for record in event["result"]["search"]["results"]["visible_evidence"]:
            content = record["content"]
            passages = select_passages(content, question)
            records.append(
                {
                    "source": {
                        key: value
                        for key, value in record.items()
                        if key not in {"content", "references"}
                    },
                    "original_characters": len(content),
                    "selected_characters": sum(len(p["text"]) for p in passages),
                    "source_sha256": hashlib.sha256(content.encode()).hexdigest(),
                    "partial_view": True,
                    "passages": passages,
                }
            )
        results.append({"question": question, "records": records})
    args.output.write_text(json.dumps(results, indent=2) + "\n")
    print(
        json.dumps(
            {
                "searches": len(results),
                "original_characters": sum(
                    r["original_characters"] for s in results for r in s["records"]
                ),
                "selected_characters": sum(
                    r["selected_characters"] for s in results for r in s["records"]
                ),
            }
        )
    )


if __name__ == "__main__":
    main()
