#!/usr/bin/env python3
"""Ask a retrieval-backed question against a saved CompanyYear run bundle.

The default remains provider-free. Live model use requires explicit authorization and is bounded
per invocation.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Any

import psycopg
from psycopg import Connection

from fyralis.app.companyyear import (
    CompanyYearCorpusExecutor,
    CorpusExecutionConfig,
    CorpusExecutionState,
    MutableCorpusClock,
)
from fyralis.app.companyyear_bundle import (
    CompanyYearRunManifest,
    CorpusExecutionJournal,
    SavedCompanyQuestionReceipt,
    append_model_call_record,
    canonical_table_counts,
    diagnostic_report,
    model_call_summary,
    write_atomic_json,
    write_immutable_json,
)
from fyralis.evaluation import EvaluationOnlyModelAdapter
from fyralis.foundation import RunId
from fyralis.providers import CodexCliConfig, CodexCliProvider

QUERY_RENDERED_PROMPT_CHARACTER_LIMIT = 100_000


def main(argv: tuple[str, ...] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--question", required=True)
    parser.add_argument("--database-url")
    parser.add_argument("--question-id")
    parser.add_argument(
        "--compartment",
        action="append",
        default=None,
        help="repeat to restrict access; the default uses every compartment saved by the run",
    )
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--model")
    parser.add_argument(
        "--reasoning-effort",
        choices=("low", "medium", "high", "xhigh"),
    )
    parser.add_argument("--physical-call-limit", type=int)
    parser.add_argument("--timeout-seconds", type=float)
    args = parser.parse_args(argv)
    live_controls = (
        args.model,
        args.reasoning_effort,
        args.physical_call_limit,
        args.timeout_seconds,
    )
    if not args.authorize_live and any(item is not None for item in live_controls):
        parser.error("live model controls require --authorize-live")
    model_name = args.model or "gpt-5.6-sol"
    reasoning_effort = args.reasoning_effort or "medium"
    physical_call_limit = 8 if args.physical_call_limit is None else args.physical_call_limit
    timeout_seconds = 180.0 if args.timeout_seconds is None else args.timeout_seconds
    if args.authorize_live and physical_call_limit <= 0:
        parser.error("--physical-call-limit must be positive")
    if args.authorize_live and timeout_seconds <= 0:
        parser.error("--timeout-seconds must be positive")

    manifest_path = args.run_dir / "run.json"
    manifest = CompanyYearRunManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    database_url = args.database_url or manifest.database_url
    if not manifest.database_retained and args.database_url is None:
        parser.error(
            "the run database was not retained; restore database.dump and pass --database-url"
        )
    state = CorpusExecutionState.model_validate_json(
        Path(manifest.state_path).read_text(encoding="utf-8")
    )
    config = CorpusExecutionConfig.model_validate(manifest.configuration)
    compartments = (
        state.worker_compartments
        if args.compartment is None
        else tuple(dict.fromkeys(args.compartment))
    )
    question_identity: dict[str, object] = {
        "execution_id": state.execution_id,
        "next_ordinal": state.next_ordinal,
        "question": args.question,
        "compartments": compartments,
    }
    if args.authorize_live:
        question_identity["live_model"] = {
            "model": model_name,
            "reasoning_effort": reasoning_effort,
        }
    question_run_id = RunId(
        args.question_id
        or "companyyear-user-question-"
        + hashlib.sha256(json.dumps(question_identity, sort_keys=True).encode()).hexdigest()[:32]
    )

    def connect() -> Connection[Any]:
        return psycopg.connect(database_url)

    query_config = config
    model_adapter: EvaluationOnlyModelAdapter | None = None
    model_call_log: Path | None = None
    if args.authorize_live:
        query_config = config.model_copy(
            update={
                "provider_id": "codex-cli-companyyear-query-live",
                "model_version": model_name,
                "live_model_enabled": True,
                "reasoning_effort": reasoning_effort,
                "provider_timeout_seconds": timeout_seconds,
                "physical_call_limit": physical_call_limit,
            }
        )
        model_call_log = Path(manifest.query_directory) / (
            "model-calls-"
            f"{datetime.now(UTC).strftime('%Y%m%dT%H%M%S%fZ')}-"
            f"{str(question_run_id)[-12:]}.jsonl"
        )
        model_adapter = EvaluationOnlyModelAdapter(
            CodexCliProvider(
                CodexCliConfig(
                    model=model_name,
                    reasoning_effort=reasoning_effort,
                    timeout_seconds=timeout_seconds,
                )
            ),
            physical_call_limit=physical_call_limit,
            record_sink=lambda record: append_model_call_record(model_call_log, record),
            rendered_prompt_character_limit=QUERY_RENDERED_PROMPT_CHARACTER_LIMIT,
        )

    before = canonical_table_counts(connect, state.tenant_id)
    started = perf_counter()
    answer_payload: dict[str, Any] | None = None
    error_type: str | None = None
    error_message: str | None = None
    try:
        executor = CompanyYearCorpusExecutor.compose(
            connect,
            config=query_config,
            clock=MutableCorpusClock(state.updated_at),
            model=model_adapter,
        )
        answer = executor.ask_saved_question(
            state,
            args.question,
            principal_compartments=compartments,
            question_run_id=question_run_id,
        )
        answer_payload = answer.model_dump(mode="json")
    except Exception as error:
        error_type = type(error).__name__
        error_message = str(error)
    elapsed_ms = round((perf_counter() - started) * 1_000, 6)
    after = canonical_table_counts(connect, state.tenant_id)
    receipt = SavedCompanyQuestionReceipt(
        execution_id=state.execution_id,
        database_identity=manifest.database_identity,
        tenant_id=state.tenant_id,
        state_next_ordinal=state.next_ordinal,
        question_run_id=str(question_run_id),
        question=args.question,
        principal_compartments=compartments,
        answer=answer_payload,
        error_type=error_type,
        error_message=error_message,
        canonical_counts_before=before,
        canonical_counts_after=after,
        canonical_state_unchanged=before == after,
        provider_id=query_config.provider_id,
        model_version=query_config.model_version,
        elapsed_ms=elapsed_ms,
        asked_at=datetime.now(UTC),
        external_model_calls=0 if model_adapter is None else len(model_adapter.records),
        live_llm_tests_run=args.authorize_live,
    )
    receipt_path = args.receipt or (
        Path(manifest.query_directory)
        / f"question-{state.next_ordinal:06d}-{receipt.digest()[:12]}.json"
    )
    write_immutable_json(receipt_path, receipt, receipt.digest())
    journal = CorpusExecutionJournal(Path(manifest.event_log_path), state.execution_id)
    journal.append(
        "saved_state_question",
        "completed" if error_type is None else "failed",
        corpus_time=state.updated_at,
        details={
            "question_run_id": str(question_run_id),
            "question_digest": hashlib.sha256(args.question.encode()).hexdigest(),
            "principal_compartments": list(compartments),
            "answer_segment_count": (
                0 if answer_payload is None else len(answer_payload.get("segments", []))
            ),
            "semantic_calls": (
                0 if answer_payload is None else answer_payload.get("semantic_calls", 0)
            ),
            "searches": 0 if answer_payload is None else answer_payload.get("searches", 0),
            "canonical_state_unchanged": before == after,
            "receipt_path": str(receipt_path.resolve()),
            "error_type": error_type,
            "error_message": error_message,
            "live_model_authorized": args.authorize_live,
            "model_call_log": None if model_call_log is None else str(model_call_log.resolve()),
            "model_calls": (
                None if model_adapter is None else model_call_summary(model_adapter.records)
            ),
            "durations_ms": {"saved_state_question": elapsed_ms},
        },
    )
    analysis_path = Path(manifest.analysis_path)
    if analysis_path.exists():
        analysis = json.loads(analysis_path.read_text(encoding="utf-8"))
        table_rows = {} if manifest.portable_state is None else manifest.portable_state.table_rows
        analysis["diagnostics"] = diagnostic_report(
            Path(manifest.event_log_path),
            table_rows=table_rows,
        )
        analysis["updated_at"] = datetime.now(UTC).isoformat()
        write_atomic_json(analysis_path, analysis)
    if answer_payload is None:
        print(
            json.dumps(
                {
                    "status": "failed",
                    "error_type": error_type,
                    "error_message": error_message,
                    "receipt": str(receipt_path.resolve()),
                    "canonical_state_unchanged": before == after,
                    "physical_model_calls": (
                        0 if model_adapter is None else len(model_adapter.records)
                    ),
                    "model_call_log": (
                        None if model_call_log is None else str(model_call_log.resolve())
                    ),
                },
                indent=2,
                sort_keys=True,
            )
        )
        return 1
    print(answer_payload["rendered_text"])
    print(
        json.dumps(
            {
                "receipt": str(receipt_path.resolve()),
                "question_run_id": str(question_run_id),
                "semantic_calls": answer_payload["semantic_calls"],
                "searches": answer_payload["searches"],
                "replayed": answer_payload["replayed"],
                "canonical_state_unchanged": before == after,
                "physical_model_calls": 0 if model_adapter is None else len(model_adapter.records),
                "remaining_physical_calls": (
                    None if model_adapter is None else model_adapter.remaining_calls
                ),
                "model_call_log": (
                    None if model_call_log is None else str(model_call_log.resolve())
                ),
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
