#!/usr/bin/env python3
"""Run the provider-free GitHub code-embedding value preflight."""

import argparse
import hashlib
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from fyralis.evaluation.github_code_embedding_ablation import (
    CodeAblationCaseV1,
    CodeAblationDocumentV1,
    LocalCodeEmbeddingCandidateV1,
    evaluate_code_embedding_ablation_v1,
)

from fyralis.code_index import PythonStructuralAnalyzerV1

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_FIXTURE = ROOT / "tests/evaluation/fixtures/github_code_embedding_ablation_v1.json"


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, separators=(",", ":"), sort_keys=True).encode()
    ).hexdigest()


def _write_immutable(path: Path, receipt: dict[str, object]) -> None:
    rendered = json.dumps(receipt, indent=2, sort_keys=True) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8") as stream:
            stream.write(rendered)
    except FileExistsError:
        if path.read_text(encoding="utf-8") != rendered:
            raise RuntimeError(f"refusing to overwrite a differing receipt: {path}") from None


def _load_fixture(path: Path) -> tuple[dict[str, Any], bytes]:
    raw = path.read_bytes()
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("code embedding ablation fixture must be an object")
    if value.get("schema_version") != "github-code-embedding-ablation-v1":
        raise ValueError("unsupported code embedding ablation fixture version")
    return value, raw


def _documents(fixture: dict[str, Any], generation_id: str) -> tuple[CodeAblationDocumentV1, ...]:
    analyzer = PythonStructuralAnalyzerV1()
    documents: list[CodeAblationDocumentV1] = []
    for file_value in fixture["files"]:
        analysis = analyzer.analyze(
            generation_id,
            str(file_value["path"]),
            str(file_value["content"]).encode(),
        )
        if analysis.parse_error_digests:
            raise ValueError("ablation fixture contains invalid Python")
        chunks_by_span = {
            (item.path, item.start_line, item.end_line): item for item in analysis.chunks
        }
        for symbol in analysis.symbols:
            chunk = chunks_by_span[(symbol.path, symbol.start_line, symbol.end_line)]
            documents.append(
                CodeAblationDocumentV1(
                    document_id=chunk.chunk_id,
                    qualified_name=symbol.qualified_name,
                    text=chunk.text,
                )
            )
    return tuple(documents)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path, default=DEFAULT_FIXTURE)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--limit", type=int, default=1)
    args = parser.parse_args(argv)

    fixture, fixture_bytes = _load_fixture(args.fixture)
    fixture_digest = hashlib.sha256(fixture_bytes).hexdigest()
    generation_id = "gix_v1_" + fixture_digest
    documents = _documents(fixture, generation_id)
    cases = tuple(CodeAblationCaseV1.model_validate(item, strict=True) for item in fixture["cases"])
    report = evaluate_code_embedding_ablation_v1(documents, cases, limit=args.limit)
    replay = evaluate_code_embedding_ablation_v1(
        tuple(reversed(documents)), tuple(reversed(cases)), limit=args.limit
    )
    candidate = LocalCodeEmbeddingCandidateV1()
    body: dict[str, object] = {
        "schema_version": 1,
        "kind": "github_code_embedding_ablation_v1",
        "provider_free": True,
        "physical_model_calls": 0,
        "fixture_sha256": fixture_digest,
        "claim_boundary": fixture["claim_boundary"],
        "candidate_configuration": {
            "model_id": candidate.model_id,
            "model_digest": candidate.model_digest,
            "dimensions": candidate.dimensions,
        },
        "candidate_supply_chain": {
            "implementation": "Python standard-library alias and feature hashing",
            "new_dependencies": [],
            "existing_parser_dependencies": [
                "tree-sitter==0.25.2",
                "tree-sitter-python==0.25.0",
            ],
        },
        "report": report.model_dump(mode="json"),
        "candidate_value_observed": report.candidate_value_observed,
        "authorizes_runtime": False,
        "replay_verified": report == replay,
    }
    receipt = {**body, "receipt_digest": _digest(body)}
    _write_immutable(args.output, receipt)
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if report.candidate_value_observed and report == replay else 1


if __name__ == "__main__":
    raise SystemExit(main())
