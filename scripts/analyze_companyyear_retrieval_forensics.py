#!/usr/bin/env python3
"""Classify a hidden CompanyYear Retrieval funnel with zero provider calls or database writes."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from fyralis_evaluation.retrieval_forensics import (
    RetrievalForensicLabel,
    RetrievalForensicTrace,
    analyze_retrieval_forensics,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--labels", type=Path, required=True)
    parser.add_argument("--traces", type=Path, required=True)
    parser.add_argument("--source-run", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    source = json.loads(args.source_run.read_text(encoding="utf-8"))
    labels = tuple(
        RetrievalForensicLabel.model_validate_json(json.dumps(item))
        for item in _json_items(args.labels)
    )
    traces = tuple(
        RetrievalForensicTrace.model_validate_json(json.dumps(item))
        for item in _json_items(args.traces)
    )
    report = analyze_retrieval_forensics(labels, traces)
    reversed_report = analyze_retrieval_forensics(tuple(reversed(labels)), tuple(reversed(traces)))
    if reversed_report.body_digest != report.body_digest:
        raise RuntimeError("reversed forensic replay changed the canonical body digest")
    receipt = {
        "schema_version": 1,
        "kind": "companyyear-retrieval-forensics-v1",
        "source_execution": {
            key: source.get(key)
            for key in (
                "execution_id",
                "runtime_digest",
                "configuration_digest",
                "database_identity",
                "corpus_digest",
                "tenant_id",
            )
        },
        "labels_sha256": _file_digest(args.labels),
        "traces_sha256": _file_digest(args.traces),
        "reversed_order_replay_verified": True,
        "reconstruction_boundary": (
            "The analyzer consumes explicit stage traces. Historical raw stages that were "
            "redacted by the ordinary journal must carry a typed unavailable reason; they are "
            "never reconstructed or invented by this command."
        ),
        "report": report.model_dump(mode="json"),
    }
    _write_immutable(args.output, receipt)
    return 0


def _json_items(path: Path) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list) or not all(isinstance(item, dict) for item in payload):
        raise ValueError(f"{path} must contain one JSON array of objects")
    return payload


def _file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_immutable(path: Path, payload: dict[str, object]) -> None:
    rendered = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8") as stream:
            stream.write(rendered)
    except FileExistsError:
        if path.read_text(encoding="utf-8") != rendered:
            raise RuntimeError(
                f"refusing to overwrite differing forensic receipt: {path}"
            ) from None


if __name__ == "__main__":
    raise SystemExit(main())
