#!/usr/bin/env python3
"""Integrated source, discovery, inquiry and automatic Goal-gap refresh qualification."""

import json
import time
from datetime import UTC, datetime
from pathlib import Path

from fyralis_evaluation.goals.gap_cases import gap_config
from fyralis_evaluation.goals.gap_story import PROCUREMENT, RESOLUTION, stage_update
from scripts.qualify_goal_source_pilot import (
    PILOT_CAPABILITIES,
    PILOT_SOURCE,
    pilot_config,
    run_source,
    stage_source,
)


def prior_physical_calls(paths: list[Path], max_calls: int) -> int:
    """Count interrupted starts too; the integrated campaign retains its original cap."""
    total = sum(
        max(
            json.loads((path / "usage.json").read_text())["physical_calls"],
            len(tuple(path.glob("call-*-request.json"))),
        )
        for path in set(path.resolve() for path in paths)
    )
    if total + max_calls > 16:
        raise ValueError("Integrated campaign physical-call allowance exceeds remaining16")
    return total


def wait_for_first_gap_review(receipts: Path, assessment_id: str) -> None:
    """Evaluation-only human gate; never spend a follow-up call before explicit review."""
    decision_path = receipts / "first-gap-review.json"
    (receipts / "first-gap-review-request.json").write_text(
        json.dumps(
            {
                "assessment_id": assessment_id,
                "answer_file": "first-view.json",
                "decision_file": decision_path.name,
                "required_decision": {"assessment_id": assessment_id, "decision": "continue"},
            },
            indent=2,
        )
        + "\n"
    )
    print(f"Awaiting semantic review: {decision_path}", flush=True)
    deadline = time.monotonic() + 1800
    while not decision_path.exists():
        if time.monotonic() >= deadline:
            raise TimeoutError("First gap semantic review was not supplied within 30 minutes")
        time.sleep(1)
    decision = json.loads(decision_path.read_text())
    if decision != {"assessment_id": assessment_id, "decision": "continue"}:
        raise ValueError("First gap semantic review did not authorize continuation")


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

    from fyralis.app import compose_runtime
    from fyralis.providers import CodexCliConfig, CodexCliProvider
    from fyralis.providers.codex_transport import _run_process
    from fyralis.providers.conversation_usage import ConversationBudget
    from scripts.migrate import apply_migrations

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--receipts", type=Path, required=True)
    parser.add_argument("--max-calls", type=int, choices=range(1, 17), default=16)
    parser.add_argument("--prior-receipts", type=Path, action="append", default=[])
    args = parser.parse_args()
    args.receipts.mkdir(parents=True, exist_ok=False)
    root = Path(__file__).resolve().parents[1]

    def save(name, value):
        (args.receipts / name).write_text(json.dumps(value, sort_keys=True, indent=2) + "\n")

    prior_calls = prior_physical_calls(args.prior_receipts, args.max_calls)
    budget = ConversationBudget(calls=args.max_calls, input_bytes=16_000_000, input_tokens=900_000)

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

    frozen_paths = [
        *sorted((root / "src").rglob("*.py")),
        *sorted((root / "migrations").rglob("*.sql")),
        root / "scripts/qualify_goal_gap_integrated.py",
        root / "scripts/qualify_goal_source_pilot.py",
        root / "fyralis_evaluation/goals/gap_cases.py",
        root / "fyralis_evaluation/goals/gap_story.py",
    ]
    files = tuple(str(path.relative_to(root)) for path in frozen_paths)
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
    database = "fyralis_gap_integrated_" + uuid.uuid4().hex[:12]
    save(
        "configuration.json",
        {
            "created_at": datetime.now(UTC).isoformat(),
            "database": database,
            "database_preserved": True,
            "hard_physical_call_limit": args.max_calls,
            "prior_integrated_physical_calls": prior_calls,
            "integrated_campaign_call_limit": 16,
            "earlier_g1_physical_calls": 8,
            "overall_campaign_call_limit": 24,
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
        goal_gap_config=gap_config(),
        goal_gap_authorizer=lambda principal, goal: True,
        goal_gap_worker_authorizer=lambda principal: True,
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
    save(
        "frozen-story.json",
        {
            "declaration": PILOT_SOURCE,
            "procurement": PROCUREMENT,
            "resolution": RESOLUTION,
            "required": [
                "automatic identity and State/Goal",
                "pending original Evidence discovery",
                "typed supporting inquiry admission",
                "ordinary assimilation resolves inquiries",
                "targeted automatic refresh",
                "exact replay zero calls",
            ],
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
        omitted, pending_raw, pending_normalized = stage_update(
            app, viewer, content=PROCUREMENT, item="procurement"
        )
        save(
            "pending-original.json",
            {
                "raw": pending_raw.model_dump(mode="json"),
                "normalized": pending_normalized.model_dump(mode="json"),
                "evidence_id": str(omitted),
                "not_yet_assimilated": True,
            },
        )
        first_worker = app.goal_gap_worker.run_once(viewer, max_refreshes=1)
        save("first-worker.json", first_worker.model_dump(mode="json"))
        first_view = app.goal_gaps.get(viewer, goal.goal_id)
        save("first-view.json", first_view.model_dump(mode="json"))
        first_answer = first_view.current_gap.answer
        if first_answer is None or first_view.current_gap.freshness != "current":
            raise ValueError("Initial gap did not publish a current released answer")
        if not first_view.current_gap.supporting_questions:
            raise ValueError("Initial gap did not admit useful supporting inquiries")
        initial_request = model.question_requests[0]
        if "cobalt export certificate" in initial_request.model_dump_json():
            raise ValueError("Unexpected blocker leaked into initial question packet")
        discovered = any(
            "cobalt export certificate" in item.content
            for turn in model.question_requests
            for result in turn.search_results
            for item in result.results.visible_evidence
        )
        cited = any(
            c.evidence_id == omitted for segment in first_answer.segments for c in segment.citations
        )
        if not (first_answer.searches and discovered and cited):
            raise ValueError(
                "Actual Search did not discover and cite pending original Procurement Evidence"
            )
        wait_for_first_gap_review(args.receipts, first_view.current_gap.assessment_id)
        followup, followup_raw, followup_normalized = stage_update(
            app, viewer, content=RESOLUTION, item="resolution"
        )
        save(
            "resolution-original.json",
            {
                "raw": followup_raw.model_dump(mode="json"),
                "normalized": followup_normalized.model_dump(mode="json"),
                "evidence_id": str(followup),
            },
        )
        updated = run_source(app, connect, model, viewer, (omitted, followup))
        save("resolution-assimilation.json", updated.model_dump(mode="json"))
        if not updated.acknowledged:
            raise ValueError("Resolution source assimilation did not complete")
        terminal = updated.batch.terminal_outcome
        if (
            terminal is None
            or terminal.investigation_receipt is None
            or not terminal.investigation_receipt.resolved_investigation_ids
        ):
            raise ValueError("Ordinary assimilation did not resolve any supporting inquiry")
        second_worker = app.goal_gap_worker.run_once(viewer, max_refreshes=1)
        save("second-worker.json", second_worker.model_dump(mode="json"))
        final_view = app.goal_gaps.get(viewer, goal.goal_id)
        save("final-view.json", final_view.model_dump(mode="json"))
        if second_worker.invalidated < 1 or second_worker.processed != 1:
            raise ValueError("Canonical changes did not trigger targeted automatic refresh")
        if (
            final_view.current_gap.freshness != "current"
            or final_view.current_gap.assessment_id == first_view.current_gap.assessment_id
        ):
            raise ValueError("Automatic refresh did not publish a new current assessment")
        history = app.goal_gaps.history(viewer, goal.goal_id)
        save("history.json", history.model_dump(mode="json"))
        before_replay = budget.snapshot()["physical_calls"]
        with connect() as connection:
            final_refresh = connection.execute(
                "SELECT refresh_id FROM semantic_runs.goal_gap_refreshes "
                "WHERE tenant_id=%s AND assessment_id=%s AND status='completed'",
                (str(viewer.tenant_id), final_view.current_gap.assessment_id),
            ).fetchone()[0]
        app.goal_gaps.run_refresh(viewer, final_refresh)
        source_replay = run_source(app, connect, model, viewer, (omitted, followup))
        save("source-replay.json", source_replay.model_dump(mode="json"))
        with connect() as connection:
            counts = {
                name: connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                for name, table in {
                    "objects": "objects.objects",
                    "identity_runs": "objects.identity_runs",
                    "state_versions": "semantic_runs.object_local_state_entry_versions",
                    "goal_versions": "semantic_runs.goal_versions",
                    "assessments": "semantic_runs.goal_gap_assessments",
                    "inquiries": "semantic_runs.investigations",
                }.items()
            }
        summary = {
            "mechanical_gate_passed": bool(
                recovery_calls == 0
                and source_replay.replayed
                and budget.snapshot()["physical_calls"] == before_replay
            ),
            "injected_crash": seen,
            "recovery_physical_calls": recovery_calls,
            "initial_packet_omitted_unexpected_blocker": True,
            "actual_search_discovered_original": discovered,
            "initial_answer_cites_pending_original": cited,
            "first_supporting_inquiries": len(first_view.current_gap.supporting_questions),
            "resolved_inquiries": list(terminal.investigation_receipt.resolved_investigation_ids),
            "automatic_refreshes": second_worker.processed,
            "counts": counts,
            "replay_physical_calls": budget.snapshot()["physical_calls"] - before_replay,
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
    summary["source_drift"] = [
        name
        for name, values in provenance.items()
        if hashlib.sha256((root / name).read_bytes()).hexdigest() != values["runtime_sha256"]
    ]
    if summary["source_drift"]:
        summary["mechanical_gate_passed"] = False
    save("results.json", summary)
    save("usage.json", budget.snapshot())
    print(json.dumps(summary), flush=True)
    return 0 if summary["mechanical_gate_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
