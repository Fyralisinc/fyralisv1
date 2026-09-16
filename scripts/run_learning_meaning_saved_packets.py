"""Real Scientific Learning provider contract over three immutable story contexts; no writes."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop.scientific_learning import LearningHypothesisRequest
from scripts.run_changing_company_story import RecordingTransport


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--authorize-live", action="store_true")
    args = parser.parse_args()
    if not args.authorize_live:
        raise SystemExit("Live authorization required")
    root = Path("artifacts/evaluation/learning-meaning-saved-packets-v1") / datetime.now(
        UTC
    ).strftime("live-%Y%m%dT%H%M%SZ")
    root.mkdir(parents=True, exist_ok=False)
    rows = [json.loads(line) for line in args.source.read_text().splitlines()]
    selected = [r for r in rows if r.get("event") == "started" and r.get("ordinal") in (10, 26, 46)]
    assert len(selected) == 3
    (root / "freeze.json").write_text(
        json.dumps(
            {
                "source": str(args.source.resolve()),
                "source_sha256": hashlib.sha256(args.source.read_bytes()).hexdigest(),
                "ordinals": [r["ordinal"] for r in selected],
                "scope": (
                    "production Learning renderer, schema and reference validation; "
                    "no Search execution or database writes"
                ),
            },
            indent=2,
        )
    )
    provider = CodexCliProvider(
        CodexCliConfig(timeout_seconds=300), runner=RecordingTransport(root, limit=3)
    )
    for row in selected:
        request = LearningHypothesisRequest.model_validate_json(
            json.dumps(row["request"]), strict=False
        )
        (root / f"call-{row['ordinal']}-request.json").write_text(request.model_dump_json(indent=2))
        try:
            output = provider.test_learning_hypothesis(request)
            result = {"status": "completed", "output": output.model_dump(mode="json")}
        except Exception as error:
            result = {"status": "failed", "error": repr(error)}
        (root / f"call-{row['ordinal']}-result.json").write_text(json.dumps(result, indent=2))
        print(json.dumps({"ordinal": row["ordinal"], "status": result["status"]}), flush=True)
    (root / "manifest.json").write_text(
        json.dumps(
            {
                str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(root.rglob("*"))
                if p.is_file()
            },
            indent=2,
        )
    )
    print(root, flush=True)


if __name__ == "__main__":
    main()
