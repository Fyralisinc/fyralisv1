#!/usr/bin/env python3
"""Score the preserved CompanyYear run against provider-hidden selectivity labels."""

import argparse
import gzip
import hashlib
import json
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from fyralis.evaluation.investigation_selectivity import (
    ActivationObservation,
    DiscoveryObservation,
    MemoryObservation,
    SelectivityCost,
    evaluate_investigation_selectivity,
    load_selectivity_manifest,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RUN = (
    ROOT / "artifacts/evaluation/companyyear-executions" / "open-live-frontier-v9-cap1000-20260813"
)
DEFAULT_CORPUS = ROOT / "artifacts/evaluation/phase9-long-horizon-v3"
DEFAULT_MANIFEST = ROOT / "src/fyralis/evaluation/investigation_selectivity_cases.json"
DEFAULT_OUTPUT = ROOT / "artifacts/evaluation/investigation-selectivity-v9-baseline-v1.json"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-dir", type=Path, default=DEFAULT_RUN)
    parser.add_argument("--corpus-dir", type=Path, default=DEFAULT_CORPUS)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)

    manifest = load_selectivity_manifest(args.manifest)
    traces = _runtime_traces(args.run_dir / "events.jsonl")
    signals = _signals(
        args.corpus_dir / "runtime/open-signals.jsonl.gz",
        end_ordinal=manifest.memory_region.end_ordinal,
    )
    proposition_basis = _proposition_basis(traces)
    memory = tuple(
        _memory_observation(
            ordinal,
            traces[ordinal],
            signals[ordinal],
            manifest.memory_region.role_expectations,
            proposition_basis,
        )
        for ordinal in range(
            manifest.memory_region.start_ordinal,
            manifest.memory_region.end_ordinal + 1,
        )
    )
    activations = tuple(
        _activation_observation(case.case_id, case.ordinal, traces[case.ordinal])
        for case in manifest.activation_cases
    )
    discoveries = tuple(
        DiscoveryObservation(
            case_id=case.case_id,
            evaluated=not case.purpose_built,
            relationship_exposed=False,
        )
        for case in manifest.discovery_cases
    )
    analysis = json.loads((args.run_dir / "analysis.json").read_text(encoding="utf-8"))
    model_calls = analysis["model_calls"]
    run = json.loads((args.run_dir / "run.json").read_text(encoding="utf-8"))
    receipt_path = Path(run["last_receipt_path"])
    runtime_receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    checkpoint_scores = runtime_receipt["checkpoints"]
    cost = SelectivityCost(
        physical_model_calls=int(model_calls["physical_calls"]),
        rendered_prompt_characters=int(model_calls["rendered_prompt_characters"]),
        latency_milliseconds=int(model_calls["usage"]["latency_milliseconds"]),
        checkpoint_questions=len(checkpoint_scores),
        checkpoint_answers_passed=sum(
            question["passed"]
            for checkpoint in checkpoint_scores
            for question in checkpoint["questions"]
        ),
    )
    report = evaluate_investigation_selectivity(
        manifest,
        activations=activations,
        memory=memory,
        discoveries=discoveries,
        cost=cost,
    )
    reversed_report = evaluate_investigation_selectivity(
        manifest,
        activations=tuple(reversed(activations)),
        memory=tuple(reversed(memory)),
        discoveries=tuple(reversed(discoveries)),
        cost=cost,
    )
    if reversed_report != report:
        raise RuntimeError("selectivity assay changed under reversed input order")
    body: dict[str, object] = {
        "schema_version": 1,
        "assay": "investigation-selectivity-v1",
        "source_execution_id": analysis["execution_id"],
        "source_hashes": {
            "events.jsonl": _file_hash(args.run_dir / "events.jsonl"),
            "model-calls.jsonl": _file_hash(args.run_dir / "model-calls.jsonl"),
            "analysis.json": _file_hash(args.run_dir / "analysis.json"),
            "hidden_manifest": _file_hash(args.manifest),
        },
        "report": report.model_dump(mode="json"),
        "replay_verified": True,
        "claim_boundary": (
            f"This receipt scores preserved behavior from {analysis['execution_id']} against "
            "provider-hidden selectivity labels. The purpose-built convergence case is "
            "deliberately unevaluated; generating this receipt makes no model call and does not "
            "repair or re-run the source execution."
        ),
    }
    receipt = {**body, "receipt_digest": _canonical_digest(body)}
    _write_immutable(args.output, receipt)
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0


def _runtime_traces(path: Path) -> dict[int, dict[str, Any]]:
    result: dict[int, dict[str, Any]] = {}
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            payload = json.loads(line)
            if payload.get("event_type") != "runtime_trace":
                continue
            ordinal = payload.get("ordinal")
            details = payload.get("details")
            if not isinstance(ordinal, int) or not isinstance(details, dict):
                continue
            result[ordinal] = details
    return result


def _signals(path: Path, *, end_ordinal: int) -> dict[int, dict[str, Any]]:
    result: dict[int, dict[str, Any]] = {}
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        for line in stream:
            payload = json.loads(line)
            ordinal = int(payload["ordinal"])
            if ordinal > end_ordinal:
                break
            result[ordinal] = payload
    return result


def _proposition_basis(traces: dict[int, dict[str, Any]]) -> dict[str, frozenset[str]]:
    basis: dict[str, set[str]] = defaultdict(set)
    for details in traces.values():
        evidence_id = details.get("evidence_id")
        if not isinstance(evidence_id, str):
            continue
        for link in details.get("evidence_propositions", []):
            if not isinstance(link, dict) or link.get("role") != "basis":
                continue
            proposition_id = link.get("proposition_id")
            if isinstance(proposition_id, str):
                basis[proposition_id].add(evidence_id)
    return {key: frozenset(value) for key, value in basis.items()}


def _memory_observation(
    ordinal: int,
    trace: dict[str, Any],
    signal: dict[str, Any],
    role_expectations: dict[str, object],
    proposition_basis: dict[str, frozenset[str]],
) -> MemoryObservation:
    role = signal["role"]
    expected = role_expectations.get(role)
    if expected is None:
        raise ValueError(f"hidden manifest has no expectation for role {role!r}")
    proposition_ids = {
        item["proposition_id"]
        for item in trace.get("evidence_propositions", [])
        if isinstance(item, dict)
        and item.get("role") == "basis"
        and isinstance(item.get("proposition_id"), str)
    }
    return MemoryObservation(
        ordinal=ordinal,
        expected=expected,
        canonical_actions=len(proposition_ids),
        source_local_copies=sum(len(proposition_basis[item]) == 1 for item in proposition_ids),
        multi_evidence_holdings=sum(len(proposition_basis[item]) >= 2 for item in proposition_ids),
    )


def _activation_observation(
    case_id: str, ordinal: int, trace: dict[str, Any]
) -> ActivationObservation:
    evidence_id = trace.get("evidence_id")
    activated = False
    searches = 0
    memory_actions = 0
    made_progress = False
    for run in trace.get("semantic_runs", []):
        if not isinstance(run, dict):
            continue
        context = run.get("investigation_context")
        records = context.get("records", []) if isinstance(context, dict) else []
        matched = any(
            isinstance(record, dict) and evidence_id in record.get("matching_evidence_ids", [])
            for record in records
        )
        if not matched:
            continue
        activated = True
        searches += int(run.get("search_count", 0))
        terminal = run.get("terminal_outcome")
        if isinstance(terminal, dict):
            receipt = terminal.get("investigation_receipt")
            if isinstance(receipt, dict):
                made_progress = made_progress or bool(
                    receipt.get("resolved_investigation_ids")
                    or receipt.get("rejected_investigation_ids")
                )
            commit = terminal.get("memory_commit")
            if isinstance(commit, dict):
                memory_actions += len(trace.get("memory_actions", []))
    return ActivationObservation(
        case_id=case_id,
        activated=activated,
        made_progress=made_progress,
        searches=searches,
        memory_actions=memory_actions,
    )


def _canonical_digest(value: object) -> str:
    rendered = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(rendered.encode()).hexdigest()


def _file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_immutable(path: Path, receipt: dict[str, object]) -> None:
    rendered = json.dumps(receipt, indent=2, sort_keys=True) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8") as stream:
            stream.write(rendered)
    except FileExistsError:
        if path.read_text(encoding="utf-8") != rendered:
            raise RuntimeError(f"refusing to overwrite a differing receipt: {path}") from None


if __name__ == "__main__":
    raise SystemExit(main())
