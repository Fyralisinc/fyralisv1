#!/usr/bin/env python3
"""Explicit synthetic source-to-identity-to-Goal pilot; no external account mutation."""

from datetime import UTC, datetime

from fyralis.app import SharedIdentityBatchRunner
from fyralis.connectors import SyntheticRawEvent, normalize_synthetic
from fyralis.evidence import EvidenceKind, RevisionCapability, SourceDescriptor
from fyralis.foundation import PrincipalContext, PrincipalId, SourceInstanceId, TenantId
from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    RunCapability,
    SemanticExecutionConfig,
)
from fyralis.workflows import SharedIdentitySessions

PILOT_SOURCE = (
    "September 16, 2026. Rook Systems is a continuing company and owns Project Atlas, "
    "its continuing software delivery project. This CEO-approved decision declares Rook "
    "Systems' goal: launch Project Atlas by September 30, 2026. Engineering's independent "
    "forecast is October 15 because checkpoint fencing failed in the rollback drill; "
    "a repeat drill is scheduled for October 2 with no passing result yet. Rook Systems "
    "Sales confirms its customer promise remains September 30 and has not been renegotiated. "
    "Legal approval is complete but does not waive rollback readiness. No actual launch "
    "or exception is approved. The target, forecast and customer promise remain independent."
)
PILOT_CAPABILITIES = frozenset(
    {RunCapability.SEARCH, RunCapability.OBJECT_STATE, RunCapability.GOAL}
)


def pilot_config():
    return SemanticExecutionConfig(
        provider_id="codex-cli",
        model_version="gpt-5.6-sol:medium",
        prompt_version=INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
        protocol_version=INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
        max_search_rounds=2,
        max_protocol_corrections=1,
        max_semantic_repairs=1,
        max_new_investigations_per_run=0,
    )


def stage_source(app, *, content=PILOT_SOURCE, source_created_at=datetime(2026, 9, 16, tzinfo=UTC)):
    tenant = TenantId("goal-source-pilot")
    source = SourceInstanceId("synthetic-ceo-decisions")
    viewer = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("goal-pilot"),
        policy_version=1,
    )
    app.evidence.register_source(
        SourceDescriptor(
            tenant_id=tenant,
            source_instance_id=source,
            descriptor_version=1,
            source_type="synthetic",
            semantic_role="CEO-approved company decision records",
            authority_notes="Synthetic record attributes the declaration to the company CEO.",
            freshness_notes="Frozen source pilot dated September 16, 2026.",
            revision_capability=RevisionCapability.IMMUTABLE_EVENT,
        )
    )
    raw = SyntheticRawEvent(
        tenant_id=tenant,
        source_instance_id=source,
        item_key="atlas-launch-decision",
        revision_key="1",
        kind=EvidenceKind.MESSAGE,
        text=content,
        author="rook-ceo",
        locator="synthetic://rook/decisions/atlas-launch",
        source_created_at=source_created_at,
        attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
    )
    candidate = normalize_synthetic(raw)
    inserted = app.evidence.append_for_identity(candidate, "goal-pilot-source")
    return viewer, (inserted.evidence.evidence_id,), raw, candidate


def run_source(app, connect, model, viewer, evidence_ids, fault=None):
    runner = SharedIdentityBatchRunner(
        app,
        SharedIdentitySessions(connect),
        model,
        app.config,
        fault=fault,
    )
    return runner.run(viewer, evidence_ids)


def main():
    import argparse
    import hashlib
    import json
    import os
    import subprocess
    import time
    import traceback
    import uuid
    from pathlib import Path

    import psycopg
    from psycopg import sql
    from psycopg.conninfo import make_conninfo

    from fyralis.answering import QuestionRequest
    from fyralis.app import compose_runtime
    from fyralis.foundation import RunId
    from fyralis.providers import CodexCliConfig, CodexCliProvider
    from fyralis.providers.codex_transport import _run_process
    from fyralis.providers.conversation_usage import ConversationBudget
    from scripts.migrate import apply_migrations

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--receipts", type=Path, required=True)
    parser.add_argument("--max-calls", type=int, choices=range(1, 9), default=8)
    args = parser.parse_args()
    args.receipts.mkdir(parents=True, exist_ok=False)
    root = Path(__file__).resolve().parents[1]

    def save(name, value):
        (args.receipts / name).write_text(json.dumps(value, sort_keys=True, indent=2) + "\n")

    budget = ConversationBudget(calls=args.max_calls, input_bytes=8_000_000, input_tokens=320_000)

    def event(value):
        budget.observe(value)
        with (args.receipts / "events.jsonl").open("a") as stream:
            stream.write(json.dumps(value, sort_keys=True) + "\n")

    def run_process(command, prompt, workspace, timeout, environment=None, abort=None):
        schema = Path(command[command.index("--output-schema") + 1])
        response = Path(command[command.index("--output-last-message") + 1])
        budget.begin_call(prompt, schema.read_bytes())
        ordinal = budget.snapshot()["physical_calls"]
        save(
            f"call-{ordinal:02d}-request.json",
            {
                "prompt": prompt,
                "schema": json.loads(schema.read_text()),
                "timeout_seconds": timeout,
            },
        )
        started = time.monotonic()
        try:
            result = _run_process(
                command,
                prompt,
                workspace,
                timeout,
                child_environment=environment,
                abort=abort,
                diagnostic_sink=event,
            )
            save(
                f"call-{ordinal:02d}-process.json",
                {
                    "returncode": result.returncode,
                    "stdout": result.stdout,
                    "stderr": result.stderr,
                    "elapsed_seconds": time.monotonic() - started,
                },
            )
            return result
        except Exception as error:
            save(
                f"call-{ordinal:02d}-error.json",
                {
                    "type": type(error).__name__,
                    "error": str(error),
                    "elapsed_seconds": time.monotonic() - started,
                },
            )
            raise
        finally:
            if response.exists():
                budget.record_output(response.read_bytes())
                (args.receipts / f"call-{ordinal:02d}-response.json").write_bytes(
                    response.read_bytes()
                )
            save("usage.json", budget.snapshot())

    files = (
        "src/fyralis/semantic_loop/prompts.py",
        "src/fyralis/semantic_loop/runtime.py",
        "src/fyralis/semantic_loop/types.py",
        "src/fyralis/providers/codex_cli.py",
        "src/fyralis/semantic_loop/belief_reconciliation.py",
        "src/fyralis/app/compose.py",
        "src/fyralis/app/shared_identity_batch.py",
        "src/fyralis/semantic_loop/goals.py",
        "src/fyralis/semantic_loop/goal_admission.py",
        "src/fyralis/semantic_loop/goal_store.py",
        "src/fyralis/answering/service.py",
        "src/fyralis/semantic_loop/goal_reading.py",
        "src/fyralis/providers/state_review_session.py",
        "src/fyralis/providers/goal_wire.py",
    )
    provenance = {}
    for name in files:
        current = (root / name).read_bytes()
        baseline = subprocess.run(
            ["git", "show", f"main:{name}"], cwd=root, capture_output=True, check=False
        )
        provenance[name] = {
            "runtime_sha256": hashlib.sha256(current).hexdigest(),
            "main_sha256": hashlib.sha256(baseline.stdout).hexdigest()
            if baseline.returncode == 0
            else None,
            "matches_main": baseline.returncode == 0 and baseline.stdout == current,
        }
        saved = args.receipts / "runtime-source" / name
        saved.parent.mkdir(parents=True, exist_ok=True)
        saved.write_bytes(current)
    database = "fyralis_goal_source_" + uuid.uuid4().hex[:12]
    save(
        "configuration.json",
        {
            "created_at": datetime.now(UTC).isoformat(),
            "database": database,
            "database_preserved": True,
            "hard_physical_call_limit": args.max_calls,
            "model": "gpt-5.6-sol",
            "reasoning_effort": "medium",
            "baseline_main": subprocess.check_output(
                ["git", "rev-parse", "main"], cwd=root, text=True
            ).strip(),
            "candidate_head": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=root, text=True
            ).strip(),
            "provenance": provenance,
            "provenance_deviation": (
                "Candidate includes intended Goal changes over current local main; "
                "not an unchanged-main quality claim. "
                "Exact loaded source, prompt and schema preserved."
            ),
            "boundary": (
                "Synthetic normalization, automatic identity and shared assimilation, "
                "selected Goal Search QA and injected crash recovery; no external account."
            ),
        },
    )
    admin_dsn = os.environ.get("FYRALIS_TEST_ADMIN_DSN", "postgresql:///postgres")
    with psycopg.connect(admin_dsn, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    dsn = make_conninfo(admin_dsn, dbname=database)

    def connect():
        return psycopg.connect(dsn)

    with connect() as connection:
        apply_migrations(connection)

    class RecordedProvider(CodexCliProvider):
        def __init__(self):
            super().__init__(
                CodexCliConfig(model="gpt-5.6-sol", reasoning_effort="medium", timeout_seconds=240),
                runner=run_process,
                tool_runner=run_process,
                mcp_event_sink=event,
                mcp_tool_result_sink=event,
            )
            self.question_requests = []

        def deliberate(self, request):
            self.question_requests.append(request)
            save(
                f"question-request-{len(self.question_requests):02d}.json",
                request.model_dump(mode="json"),
            )
            return super().deliberate(request)

    model = RecordedProvider()
    app = compose_runtime(
        connect,
        model,
        identity_model=model,
        belief_reconciliation_model=model,
        normal_write_capabilities=PILOT_CAPABILITIES,
        semantic_config=pilot_config(),
    )
    save("semantic-config.json", app.config.model_dump(mode="json"))
    viewer, evidence_ids, raw, candidate = stage_source(app)
    save(
        "source.json",
        {
            "raw": raw.model_dump(mode="json"),
            "normalized": candidate.model_dump(mode="json"),
            "evidence_ids": list(evidence_ids),
        },
    )
    seen = []

    def fault(point):
        if point == "after_state_commit" and not seen:
            seen.append(point)
            raise RuntimeError("injected source pilot crash after committed semantic result")

    started = time.monotonic()
    try:
        try:
            first = run_source(app, connect, model, viewer, evidence_ids, fault=fault)
            save("first-result.json", first.model_dump(mode="json"))
        except RuntimeError as error:
            if not seen:
                raise
            save(
                "injected-crash.json",
                {
                    "error": str(error),
                    "point": seen[0],
                    "physical_calls": budget.snapshot()["physical_calls"],
                },
            )
        calls_before_recovery = budget.snapshot()["physical_calls"]
        result = run_source(app, connect, model, viewer, evidence_ids, fault=fault)
        save("recovered-source-result.json", result.model_dump(mode="json"))
        recovery_calls = budget.snapshot()["physical_calls"] - calls_before_recovery
        terminal = result.batch.terminal_outcome
        if terminal is None or terminal.goal_receipt is None:
            raise ValueError("Automatic source assimilation did not admit a Goal")
        if terminal.object_state_receipt is None:
            raise ValueError("Automatic source assimilation did not establish independent State")
        if len(terminal.goal_receipt.versions) != 1:
            raise ValueError("Pilot source should establish one pursuit")
        goal = terminal.goal_receipt.versions[0]
        question_config = SemanticExecutionConfig(
            provider_id="codex-cli",
            model_version="gpt-5.6-sol:medium",
            bootstrap_max_characters=256,
            max_search_rounds=2,
            max_protocol_corrections=0,
            max_semantic_repairs=0,
        )
        request = QuestionRequest(
            tenant_id=viewer.tenant_id,
            principal=viewer,
            question_run_id=RunId("goal-source-pilot-question"),
            goal_id=goal.goal_id,
            question="What changed for this selected pursuit, and what remains unresolved? "
            "Use Search to inspect original Evidence for readiness, forecast and commitments.",
            config=question_config,
        )
        save("question.json", request.model_dump(mode="json"))
        answer = app.answering.ask(request)
        save("answer.json", answer.model_dump(mode="json"))
        before_replay = budget.snapshot()["physical_calls"]
        replay = app.answering.ask(
            request.model_copy(
                update={
                    "snapshot": answer.snapshot,
                    "goal_publication_sequence": answer.goal_publication_sequence,
                }
            )
        )
        save("question-replay.json", replay.model_dump(mode="json"))
        source_replay = run_source(app, connect, model, viewer, evidence_ids)
        save("source-replay.json", source_replay.model_dump(mode="json"))
        new_results = sum(
            item.new_result_count
            for turn in model.question_requests
            for item in turn.search_results
        )
        cited = any(
            citation.evidence_id in evidence_ids
            for segment in answer.segments
            for citation in segment.citations
        )
        with connect() as connection:
            counts = {
                name: connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                for name, table in {
                    "objects": "objects.objects",
                    "identity_runs": "objects.identity_runs",
                    "state_versions": "semantic_runs.object_local_state_entry_versions",
                    "goal_versions": "semantic_runs.goal_versions",
                }.items()
            }
        summary = {
            "mechanical_gate_passed": bool(
                result.acknowledged
                and recovery_calls == 0
                and answer.searches > 0
                and new_results > 0
                and cited
                and replay.replayed
                and source_replay.replayed
                and budget.snapshot()["physical_calls"] == before_replay
            ),
            "injected_crash": seen,
            "recovery_physical_calls": recovery_calls,
            "answer_searches": answer.searches,
            "question_search_new_results": new_results,
            "answer_cites_normalized_source": cited,
            "counts": counts,
            "elapsed_seconds": time.monotonic() - started,
        }
    except Exception as error:
        summary = {
            "mechanical_gate_passed": False,
            "type": type(error).__name__,
            "error": str(error),
            "elapsed_seconds": time.monotonic() - started,
        }
        save("failure.json", {**summary, "traceback": traceback.format_exc()})
    save("results.json", summary)
    save("usage.json", budget.snapshot())
    print(json.dumps(summary), flush=True)
    return 0 if summary["mechanical_gate_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
