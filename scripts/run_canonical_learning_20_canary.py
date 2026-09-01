#!/usr/bin/env python3
"""Run one genuine width-20 natural-ingestion batch through canonical State and Learning."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from fyralis.evaluation.native_sources import emit_native_record
from fyralis.semantic_loop import SemanticTurnRequest, SemanticTurnResponse, UpdateObjectStateCall
from scripts import run_full_system_e2e_100 as full

ROOT = Path(__file__).resolve().parents[1]
KIND = "canonical-learning-20-live-v1"
ARTIFACT_ROOT = ROOT / "artifacts" / "evaluation" / KIND
RUN_ROOT = ARTIFACT_ROOT / "runs"
PREFLIGHT = ARTIFACT_ROOT / "provider-free-preflight-v1.json"
SIGNAL_COUNT = 20
BATCH_SIZE = 20
SEMANTIC_CALL_LIMIT = 8

_BaseProviderFreeSemanticModel = full._ProviderFreeSemanticModel


class _CanonicalProviderFreeSemanticModel(_BaseProviderFreeSemanticModel):
    """Keep the structural control on the same canonical-owner shape required from live State."""

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        response = super().deliberate(request)
        vendor_handles = {
            item.handle
            for item in request.context.resolved_objects
            if item.canonical_name.startswith("Vendor ")
        }
        calls = tuple(
            call
            for call in response.calls
            if not isinstance(call, UpdateObjectStateCall) or call.object not in vendor_handles
        )
        return response if calls == response.calls else response.model_copy(update={"calls": calls})


def _materialize_runtime_slice(
    source_root: Path,
    source_corpus: Any,
    source_company: Any,
    output_root: Path,
) -> tuple[Path, Any, Any, tuple[Any, ...], Any]:
    routines: list[tuple[Any, Any]] = []
    revisions: list[tuple[Any, Any]] = []
    relational_by_vendor: dict[str, list[tuple[Any, Any]]] = {}
    native_path = source_root / source_company.native_records.path
    signal_path = source_root / source_company.signals.path
    with (
        full.gzip.open(native_path, "rt", encoding="utf-8") as native_stream,
        full.gzip.open(signal_path, "rt", encoding="utf-8") as signal_stream,
    ):
        for native_line, signal_line in zip(native_stream, signal_stream, strict=True):
            native = full.NativeSourceRecord.model_validate_json(native_line)
            signal = full.LongHorizonSignal.model_validate_json(signal_line)
            if native.delivery_id != signal.signal_id:
                raise RuntimeError("native and normalized source streams diverged")
            if signal.role.value == "revision":
                revisions.append((native, signal))
                continue
            projects = tuple(
                item for item in signal.entity_ids if item.startswith("project-")
            )
            vendors = tuple(item for item in signal.entity_ids if item.startswith("vendor-"))
            if (
                signal.role.value == "long_document"
                and not signal.required_compartments
                and len(projects) == 1
                and len(vendors) == 1
                and " is the coordination boundary" in signal.content
                and " owns one external dependency" in signal.content
                and "The primary dependency is Vendor " in signal.content
            ):
                relational_by_vendor.setdefault(vendors[0], []).append((native, signal))
            elif (
                signal.role.value == "routine"
                and signal.duplicate_of is None
                and signal.predecessor_revision_key is None
            ):
                routines.append((native, signal))

    selected_relational = next(
        (
            tuple(items[:3])
            for _, items in sorted(relational_by_vendor.items())
            if len({
                entity_id
                for _, signal in items[:3]
                for entity_id in signal.entity_ids
                if entity_id.startswith("project-")
            })
            == 3
        ),
        None,
    )
    if selected_relational is None:
        raise RuntimeError("source corpus lacks a three-Project shared-Vendor cohort")

    revision_by_predecessor = {
        revision.supersedes_signal_id: (native, revision) for native, revision in revisions
    }
    accessible = next(
        pair
        for pair in routines
        if not pair[1].required_compartments and full._PROJECT_STATUS.search(pair[1].content)
    )
    restricted = next(
        pair
        for pair in routines
        if pair[1].required_compartments and full._PROJECT_STATUS.search(pair[1].content)
    )
    predecessor = next(
        pair for pair in routines if pair[1].signal_id in revision_by_predecessor
    )
    selected_routines: dict[str, tuple[Any, Any]] = {
        pair[1].signal_id: pair for pair in (accessible, restricted, predecessor)
    }
    for pair in routines:
        selected_routines.setdefault(pair[1].signal_id, pair)
        if len(selected_routines) == SIGNAL_COUNT - 3:
            break
    if len(selected_routines) != SIGNAL_COUNT - 3:
        raise RuntimeError("source corpus lacks seventeen eligible routine records")

    compact_relational: list[tuple[Any, Any]] = []
    for _native, signal in selected_relational:
        project_match = full.re.search(
            r"\b(Project [A-F0-9]{6}) is the coordination boundary", signal.content
        )
        vendor_match = full.re.search(
            r"The primary dependency is (Vendor [A-F0-9]{6})", signal.content
        )
        if project_match is None or vendor_match is None:
            raise RuntimeError("relational source record lacks its explicit named relation")
        project = project_match.group(1)
        vendor = vendor_match.group(1)
        content = (
            f"{project} is the coordination boundary. "
            f"{vendor} owns one external dependency for {project}. "
            f"The primary dependency is {vendor}."
        )
        compact_signal = signal.model_copy(update={"content": content})
        compact_native = emit_native_record(compact_signal.native_intent(), {})
        compact_relational.append((compact_native, compact_signal))

    initial_pairs = sorted(
        (*selected_routines.values(), *compact_relational),
        key=lambda pair: (pair[1].arrived_at, pair[1].occurred_at, pair[1].signal_id),
    )
    normalized_initial = tuple(
        signal.model_copy(update={"ordinal": ordinal})
        for ordinal, (_, signal) in enumerate(initial_pairs, start=1)
    )
    selected_native = {
        signal.signal_id: native for native, signal in initial_pairs
    }
    normalized_native = tuple(selected_native[signal.signal_id] for signal in normalized_initial)
    selected_ids = {signal.signal_id for signal in normalized_initial}
    revision_native, revision = next(
        pair for pair in revisions if pair[1].supersedes_signal_id in selected_ids
    )
    final_arrival = max(signal.arrived_at for signal in normalized_initial)
    revision_arrival = max(revision.arrived_at, final_arrival + full.timedelta(minutes=1))
    normalized_revision = revision.model_copy(
        update={"ordinal": SIGNAL_COUNT + 1, "arrived_at": revision_arrival}
    )
    normalized_revision_native = revision_native.model_copy(update={"arrived_at": revision_arrival})

    for source_file in (source_company.sources, source_company.entities):
        destination = output_root / source_file.path
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source_root / source_file.path, destination)
    native_output = output_root / source_company.native_records.path
    signal_output = output_root / source_company.signals.path
    full._write_gzip_models(native_output, (*normalized_native, normalized_revision_native))
    full._write_gzip_models(signal_output, (*normalized_initial, normalized_revision))
    native_contract = full._materialized_file(
        source_company.native_records, native_output, SIGNAL_COUNT + 1
    )
    signal_contract = full._materialized_file(
        source_company.signals, signal_output, SIGNAL_COUNT + 1
    )
    metrics = source_company.metrics.model_copy(
        update={
            "signal_count": SIGNAL_COUNT + 1,
            "native_record_count": SIGNAL_COUNT + 1,
            "duplicate_count": 0,
            "revision_count": 1,
            "role_counts": {"routine": 17, "long_document": 3, "revision": 1},
            "signal_digest": signal_contract.uncompressed_sha256,
            "native_record_digest": native_contract.uncompressed_sha256,
        }
    )
    company = source_company.model_copy(
        update={"metrics": metrics, "native_records": native_contract, "signals": signal_contract}
    )
    corpus_digest = full.json_digest(
        {
            "source_corpus_digest": source_corpus.corpus_digest,
            "signal_digest": signal_contract.uncompressed_sha256,
            "native_record_digest": native_contract.uncompressed_sha256,
        }
    )
    corpus = source_corpus.model_copy(
        update={
            "companies": (company,),
            "total_signals": SIGNAL_COUNT + 1,
            "total_native_records": SIGNAL_COUNT + 1,
            "corpus_digest": corpus_digest,
        }
    )
    return output_root, corpus, company, normalized_initial, normalized_revision


def _configure_runner() -> None:
    full.KIND = KIND
    full.ARTIFACT_ROOT = ARTIFACT_ROOT
    full.RUN_ROOT = RUN_ROOT
    full.PREFLIGHT = PREFLIGHT
    full.SIGNAL_COUNT = SIGNAL_COUNT
    full.BATCH_SIZE = BATCH_SIZE
    full.RESTART_AFTER = SIGNAL_COUNT
    full.EXPECTED_BATCH_COUNT = 1
    full.SEMANTIC_CALL_LIMIT = SEMANTIC_CALL_LIMIT
    full.TOTAL_CALL_LIMIT = SEMANTIC_CALL_LIMIT + full.LEARNING_CALL_LIMIT
    full._ProviderFreeSemanticModel = _CanonicalProviderFreeSemanticModel
    full._materialize_runtime_slice = _materialize_runtime_slice
    full._RUNTIME_PATHS = (*full._RUNTIME_PATHS, "scripts/run_canonical_learning_20_canary.py")


def main(argv: tuple[str, ...] | None = None) -> int:
    _configure_runner()
    return full.main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
