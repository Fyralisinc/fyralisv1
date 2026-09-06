#!/usr/bin/env python3
"""One bounded live assimilation run over a retained input, without Learning."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import shutil
import traceback
import uuid
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg

from fyralis.app.companyyear import CompanyYearCorpusExecutor, CorpusExecutionConfig
from fyralis.app.companyyear_bundle import (
    append_model_call_record,
    dump_postgres_database,
    export_tenant_state,
    iter_execution_events,
    json_digest,
    tenant_table_counts,
    write_atomic_json,
    write_immutable_json,
)
from fyralis.evaluation import (
    CorpusPartition,
    EvaluationOnlyModelAdapter,
    LongHorizonMaterializedCorpus,
    LongHorizonSignal,
)
from fyralis.foundation import TenantId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import RunCapability, SemanticTurnRequest
from scripts import run_full_system_e2e_100 as full
from scripts.migrate import apply_migrations
from scripts.run_state_only_normal_live_canary import _ResponseRecorder

ROOT = Path(__file__).resolve().parents[1]
CALL_CAP = 50
RENDERED_PROMPT_LIMIT = 200_000


def _validate_signal_prefix(signals: tuple[LongHorizonSignal, ...], count: int) -> None:
    if (
        len(signals) < count
        or tuple(s.ordinal for s in signals) != tuple(range(1, len(signals) + 1))
        or any(s.role.value == "revision" for s in signals[:count])
    ):
        raise ValueError("input must contain the requested contiguous non-revision prefix")


class _RecordedProvider(_ResponseRecorder):
    """Retain the existing recorder while exposing real rendered sizes to the call cap."""

    def render_prompt(self, request: SemanticTurnRequest) -> str:
        return self._delegate.render_prompt(request)

    def render_payload(self, request: SemanticTurnRequest) -> dict[str, Any]:
        return self._delegate.render_payload(request)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authorize-live", action="store_true", required=True)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--run-root", type=Path, required=True)
    parser.add_argument("--signals", type=int, choices=(200, 500), default=200)
    args = parser.parse_args()
    environment = full._environment()
    if environment["git_dirty_paths"]:
        raise RuntimeError("live qualification requires a clean detached snapshot")
    started = datetime.now(UTC)
    execution_id = f"live-{started.strftime('%Y%m%dT%H%M%SZ')}"
    run_dir = args.run_root / execution_id
    run_dir.mkdir(parents=True, exist_ok=False)
    source_hashes = {
        str(path.relative_to(args.input)): full._file_digest(path)
        for path in sorted(args.input.rglob("*"))
        if path.is_file()
    }
    runtime_digest = json_digest(
        {
            "existing_runtime": full._runtime_digest(),
            "runner": full._file_digest(Path(__file__)),
            "recorder": full._file_digest(ROOT / "scripts/run_state_only_normal_live_canary.py"),
            "state_tools": full._file_digest(ROOT / "src/fyralis/semantic_loop/tools.py"),
            "belief_compiler": full._file_digest(
                ROOT / "src/fyralis/semantic_loop/belief_reconciliation.py"
            ),
        }
    )
    database = f"fyralis_assimilation_{args.signals}_{uuid.uuid4().hex[:12]}"
    database_url = f"postgresql:///{database}"
    state = None
    adapter = None
    created_database = False
    receipt: dict[str, Any] = {
        "kind": f"assimilation-only-pilot-{args.signals}-v2",
        "execution_id": execution_id,
        "started_at": started,
        "runtime_commit": full._git_commit(),
        "runtime_digest": runtime_digest,
        "environment": environment,
        "input_source": str(args.input.resolve()),
        "input_hashes": source_hashes,
        "database": database,
        "configuration": {
            "signals": args.signals,
            "batch_size": 20,
            "restart_after": 100,
            "model": "gpt-5.6-sol",
            "reasoning_effort": "medium",
            "timeout_seconds": 480,
            "semantic_call_cap": CALL_CAP,
            "rendered_prompt_character_limit": RENDERED_PROMPT_LIMIT,
            "learning_call_cap": 0,
            "learning_enabled": False,
            "revision_probes": 0,
            "question_probes": 0,
            "preflight": "operator_skipped",
        },
        "proof_boundary": "Synthetic assimilation only; semantic quality is separately reviewed. "
        "No Learning, revision probe, question, replay, full-system or production qualification.",
    }

    def connect() -> Any:
        return psycopg.connect(database_url)

    try:
        input_root = run_dir / "input"
        shutil.copytree(args.input, input_root)
        corpus = LongHorizonMaterializedCorpus.model_validate_json(
            (full.CORPUS_ROOT / "manifest.json").read_text()
        )
        company = next(c for c in corpus.companies if c.company.partition == CorpusPartition.OPEN)
        with gzip.open(input_root / company.signals.path, "rt") as stream:
            signals = tuple(LongHorizonSignal.model_validate_json(line) for line in stream)
        _validate_signal_prefix(signals, args.signals)
        contracts = {}
        for name in ("signals", "native_records", "entities", "sources"):
            template = getattr(company, name)
            path = input_root / template.path
            with gzip.open(path, "rt") as stream:
                count = sum(1 for _ in stream)
            contracts[name] = full._materialized_file(template, path, count)
        if contracts["native_records"].record_count != len(signals):
            raise RuntimeError("native input count must match retained signals")
        company = company.model_copy(
            update={
                **contracts,
                "metrics": company.metrics.model_copy(
                    update={
                        "signal_count": len(signals),
                        "native_record_count": len(signals),
                        "duplicate_count": sum(s.duplicate_of is not None for s in signals),
                        "revision_count": sum(s.role.value == "revision" for s in signals),
                        "role_counts": dict(Counter(s.role for s in signals)),
                        "signal_digest": contracts["signals"].uncompressed_sha256,
                        "native_record_digest": contracts["native_records"].uncompressed_sha256,
                    }
                ),
            }
        )
        corpus = corpus.model_copy(
            update={
                "companies": (company,),
                "total_signals": len(signals),
                "total_native_records": len(signals),
                "corpus_digest": json_digest(source_hashes),
            }
        )
        write_atomic_json(run_dir / "input-metadata.json", corpus.model_dump(mode="json"))
        full._create_database(database)
        created_database = True
        with connect() as connection:
            apply_migrations(connection)
        provider = CodexCliProvider(
            CodexCliConfig(model="gpt-5.6-sol", reasoning_effort="medium", timeout_seconds=480),
            diagnostic_sink=lambda event: full._append_jsonl(
                run_dir / "provider-progress.jsonl", event
            ),
        )
        adapter = EvaluationOnlyModelAdapter(
            _RecordedProvider(provider, run_dir / "model-responses.jsonl"),
            physical_call_limit=CALL_CAP,
            rendered_prompt_character_limit=RENDERED_PROMPT_LIMIT,
            record_sink=lambda record: append_model_call_record(
                run_dir / "semantic-model-calls.jsonl", record
            ),
        )
        config = CorpusExecutionConfig(
            assimilation_batch_size=20,
            provider_id=f"assimilation-only-pilot-{args.signals}-v2",
            model_version="gpt-5.6-sol",
            search_before_finalization=True,
            live_model_enabled=True,
            reasoning_effort="medium",
            provider_timeout_seconds=480,
            physical_call_limit=CALL_CAP,
            continue_after_semantic_failure=False,
        )
        for through in range(100, args.signals + 1, 100):
            executor = CompanyYearCorpusExecutor.compose(
                connect,
                config=config,
                model=adapter,
                normal_write_capabilities=frozenset(
                    {RunCapability.SEARCH, RunCapability.OBJECT_STATE}
                ),
                learning_model=None,
                scientific_learning_model=None,
            )
            if (
                executor.application.learning_loop is not None
                or executor.application.scientific_learning_loop is not None
            ):
                raise RuntimeError("Learning must be absent from this composition")
            state = executor.execute_runtime(
                input_root,
                corpus,
                company,
                (),
                runtime_digest=runtime_digest,
                database_identity=hashlib.sha256(database_url.encode()).hexdigest(),
                state_path=run_dir / "state.json",
                execution_id=execution_id,
                max_records=100,
                journal_path=run_dir / "events.jsonl",
            )
            if state.next_ordinal != through + 1:
                raise RuntimeError(f"execution did not stop after signal {through}")
            print(
                json.dumps({"completed_signals": through, "calls": len(adapter.records)}),
                flush=True,
            )
        assert state is not None
        batches = full._batch_proof(connect, state.tenant_id)
        counts = tenant_table_counts(connect, state.tenant_id)
        events = tuple(iter_execution_events(run_dir / "events.jsonl"))
        learning_counts = {
            k: v for k, v in counts.items() if "learning" in k or "investigation" in k
        }
        checks = {
            "exact_requested_assimilations": counts["evidence.items"] == args.signals
            and state.counters.assimilation_routes == args.signals
            and state.next_ordinal == args.signals + 1,
            "completed_true_20_batches": len(batches) == args.signals // 20
            and all(b["status"] == "complete" and b["member_count"] == 20 for b in batches),
            "no_reconciliation": state.counters.reconciliation_routes == 0,
            "no_learning_events": not any("learning" in e.event_type for e in events),
            "no_learning_rows": not any(learning_counts.values()),
            "all_provider_calls_succeeded": all(r.succeeded for r in adapter.records),
            "within_call_cap": len(adapter.records) <= CALL_CAP,
        }
        receipt.update(
            {
                "checks": checks,
                "passed": all(checks.values()),
                "batches": batches,
                "counts": counts,
                "learning_counts": learning_counts,
                "state": state.model_dump(mode="json"),
            }
        )
    except Exception as error:
        receipt.update(
            {
                "passed": False,
                "error_type": type(error).__name__,
                "error": str(error),
                "traceback": traceback.format_exc(),
            }
        )
    finally:
        receipt["semantic_calls"] = 0 if adapter is None else len(adapter.records)
        receipt["learning_calls"] = 0
        receipt["source_unchanged"] = all(
            full._file_digest(args.input / path) == digest for path, digest in source_hashes.items()
        )
        if not receipt["source_unchanged"]:
            receipt["passed"] = False
        if created_database:
            state_path = run_dir / "state.json"
            tenant = (
                str(state.tenant_id)
                if state is not None
                else (
                    json.loads(state_path.read_text())["tenant_id"] if state_path.exists() else None
                )
            )
            if tenant is not None:
                receipt["export"] = export_tenant_state(
                    connect, TenantId(tenant), run_dir / "tenant-state.jsonl.gz"
                ).model_dump(mode="json")
            receipt["dump"] = dump_postgres_database(
                database_url, run_dir / "database.dump"
            ).model_dump(mode="json")
        receipt["finished_at"] = datetime.now(UTC)
        receipt["wall_seconds"] = (datetime.now(UTC) - started).total_seconds()
        write_immutable_json(
            run_dir / ("receipt.json" if receipt.get("passed") else "failed-receipt.json"),
            receipt,
            json_digest(receipt),
        )
        print(
            json.dumps(
                {
                    "passed": receipt.get("passed"),
                    "run_dir": str(run_dir),
                    "calls": receipt["semantic_calls"],
                    "error": receipt.get("error"),
                }
            ),
            flush=True,
        )
    return 0 if receipt.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
