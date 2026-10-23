#!/usr/bin/env python3
"""Small live source-to-product demo for an automatically proposed Goal."""

import argparse
import asyncio
import hashlib
import json
import os
import subprocess
import time
import traceback
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from pydantic import SecretStr

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.product import ProductGoalApiHttpApp
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_transport import _run_process
from fyralis.providers.conversation_usage import ConversationBudget
from fyralis_evaluation.goals.gap_cases import gap_config
from fyralis_evaluation.goals.gap_story import PROCUREMENT, stage_update
from scripts.migrate import apply_migrations
from scripts.qualify_capability_learning import TRANSPORT_CONFIG
from scripts.qualify_goal_source_pilot import (
    PILOT_CAPABILITIES,
    pilot_config,
    run_source,
    stage_source,
)

TOKEN = "inferred-goal-demo-token-20260919"


def invoke(app: ProductGoalApiHttpApp, path: str, *, method: str = "GET", body=None):
    sent: list[dict[str, Any]] = []

    async def receive():
        return {"type": "http.request", "body": json.dumps(body or {}).encode()}

    async def send(message):
        sent.append(message)

    asyncio.run(
        app(
            {
                "type": "http",
                "path": path,
                "method": method,
                "query_string": b"",
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"authorization", ("Bearer " + TOKEN).encode()),
                ],
            },
            receive,
            send,
        )
    )
    return sent[0]["status"], json.loads(sent[1]["body"])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--receipts", type=Path, required=True)
    args = parser.parse_args()
    receipts = args.receipts.resolve()
    receipts.mkdir(parents=True, exist_ok=False)
    root = Path(__file__).resolve().parents[1]

    def save(name: str, value: object) -> None:
        if hasattr(value, "model_dump"):
            value = value.model_dump(mode="json")
        (receipts / name).write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")

    budget = ConversationBudget(calls=8, input_bytes=8_000_000, input_tokens=320_000)

    def event(value: dict[str, object]) -> None:
        budget.observe(value)
        with (receipts / "events.jsonl").open("a") as stream:
            stream.write(json.dumps(value, sort_keys=True) + "\n")

    def runner(command, prompt, workspace, timeout, environment=None, abort=None):
        command = (*command[:-1], *(v for item in TRANSPORT_CONFIG for v in ("-c", item)), "-")
        schema_path = Path(command[command.index("--output-schema") + 1])
        response_path = Path(command[command.index("--output-last-message") + 1])
        budget.begin_call(prompt, schema_path.read_bytes())
        ordinal = budget.snapshot()["physical_calls"]
        save(
            f"call-{ordinal:02d}-request.json",
            {
                "command": command,
                "prompt": prompt,
                "schema": json.loads(schema_path.read_text()),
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
                diagnostic_sink=event,
                abort=abort,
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
        finally:
            if response_path.exists():
                response = response_path.read_bytes()
                (receipts / f"call-{ordinal:02d}-response.json").write_bytes(response)
                budget.record_output(response)
            save("usage.json", budget.snapshot())

    frozen_paths = (
        root / "scripts/qualify_inferred_goal_full_demo.py",
        root / "scripts/qualify_goal_source_pilot.py",
        root / "fyralis_evaluation/goals/gap_story.py",
        root / "src/fyralis/app/shared_identity_batch.py",
        root / "src/fyralis/semantic_loop/runtime.py",
        root / "src/fyralis/providers/goal_wire.py",
        root / "src/fyralis/app/goal_gaps.py",
        root / "src/fyralis/app/goal_next.py",
        root / "src/fyralis/product/goals.py",
    )
    provenance = {}
    for path in frozen_paths:
        content = path.read_bytes()
        name = str(path.relative_to(root))
        provenance[name] = hashlib.sha256(content).hexdigest()
        saved = receipts / "runtime-source" / name
        saved.parent.mkdir(parents=True, exist_ok=True)
        saved.write_bytes(content)

    database = "fyralis_inferred_goal_demo_" + uuid.uuid4().hex[:12]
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
                runner=runner,
                tool_runner=runner,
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
        assimilation_batch_size=20,
        normal_write_capabilities=PILOT_CAPABILITIES,
        semantic_config=pilot_config(),
        goal_gap_config=gap_config(),
        goal_gap_authorizer=lambda principal, goal: True,
        goal_gap_reader_authorizer=lambda principal, goal: True,
        goal_next_authorizer=lambda principal, goal: True,
        goal_graph_reader_authorizer=lambda principal, goal: True,
        goal_gap_worker_authorizer=lambda principal: True,
    )
    save(
        "configuration.json",
        {
            "created_at": datetime.now(UTC).isoformat(),
            "database": database,
            "database_preserved": True,
            "model": "gpt-5.6-sol",
            "reasoning_effort": "medium",
            "hard_physical_call_limit": 8,
            "reported_input_token_limit": 320_000,
            "configured_assimilation_batch_size": app.assimilation.batch_target_size,
            "candidate_head": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=root, text=True
            ).strip(),
            "runtime_sha256": provenance,
            "boundary": (
                "One fresh normalized source, automatic identity and Goal/State assimilation, "
                "real Search-backed Gap and Next, authenticated product HTTP reads, crash "
                "recovery and exact replay. This is a small inferred-Goal slice, not broad-corpus "
                "or production qualification."
            ),
        },
    )

    viewer, source_ids, raw, normalized = stage_source(app)
    save(
        "source.json",
        {
            "raw": raw.model_dump(mode="json"),
            "normalized": normalized.model_dump(mode="json"),
            "evidence_ids": [str(value) for value in source_ids],
        },
    )
    seen: list[str] = []

    def fault(point: str) -> None:
        if point == "after_state_commit" and not seen:
            seen.append(point)
            raise RuntimeError("injected crash after automatic Goal and State commit")

    started = time.monotonic()
    try:
        try:
            run_source(app, connect, model, viewer, source_ids, fault=fault)
        except RuntimeError:
            if not seen:
                raise
        calls_before_recovery = budget.snapshot()["physical_calls"]
        recovered = run_source(app, connect, model, viewer, source_ids, fault=fault)
        recovery_calls = budget.snapshot()["physical_calls"] - calls_before_recovery
        save("source-result.json", recovered)
        terminal = recovered.batch.terminal_outcome
        if (
            terminal is None
            or terminal.goal_receipt is None
            or terminal.object_state_receipt is None
        ):
            raise ValueError("automatic assimilation did not publish both Goal and State")
        if len(terminal.goal_receipt.versions) != 1:
            raise ValueError("source did not publish exactly one Goal")
        goal = terminal.goal_receipt.versions[0]
        if goal.standing != "declared":
            raise ValueError("authoritative declared intent was not stored as declared")

        pending_id, pending_raw, pending_normalized = stage_update(
            app, viewer, content=PROCUREMENT, item="procurement"
        )
        save(
            "pending-search-source.json",
            {
                "evidence_id": str(pending_id),
                "raw": pending_raw.model_dump(mode="json"),
                "normalized": pending_normalized.model_dump(mode="json"),
                "assimilated": False,
            },
        )

        policy = GoalHostPolicy(
            principal=viewer,
            company_name="Rook Systems",
            refresh_owner_object_ids=frozenset({goal.owner_object_id}),
            next_owner_object_ids=frozenset({goal.owner_object_id}),
            product_goal_owner_object_ids=frozenset({goal.owner_object_id}),
        )
        host = ProductGoalApiHttpApp(app, bearer_secret=SecretStr(TOKEN), policy=policy)

        refresh_status, refresh = invoke(
            host,
            f"/goals/{goal.goal_id}/gap/refresh",
            method="POST",
            body={"command_id": "inferred-goal-demo-gap-v1"},
        )
        save("gap-refresh-http.json", {"status": refresh_status, "body": refresh})
        if refresh_status != 202:
            raise ValueError("product API did not queue Goal Gap refresh")
        worker = app.goal_gap_worker.run_once(viewer, max_refreshes=1)
        save("gap-worker.json", worker)
        if worker.processed != 1:
            raise ValueError("Goal Gap worker did not complete one refresh")

        focus_status, focus = invoke(host, f"/goals/{goal.goal_id}/focus")
        save("goal-focus-http.json", {"status": focus_status, "body": focus})
        if focus_status != 200 or focus["gap"]["freshness"] != "current":
            raise ValueError("product Goal Focus did not expose the current Gap")
        gap_answer = focus["gap"]["answer"]
        gap_citations = {
            citation["evidence_id"]
            for segment in gap_answer["segments"]
            for citation in segment["citations"]
        }
        if gap_answer["searches"] < 1 or str(pending_id) not in gap_citations:
            raise ValueError("Gap did not Search and cite the pending original source")

        next_status, next_body = invoke(
            host,
            f"/goals/{goal.goal_id}/next/resolve",
            method="POST",
            body={
                "command_id": "inferred-goal-demo-next-v1",
                "expected_goal_version_id": goal.version_id,
                "expected_gap_assessment_id": focus["gap"]["assessment_id"],
            },
        )
        save("goal-next-http.json", {"status": next_status, "body": next_body})
        if next_status != 200 or next_body["status"] != "completed":
            raise ValueError("product API did not complete Goal Next")
        next_details = next_body["answer"]["goal_next"]
        if next_details["status"] != "ready" or next_body["answer"]["searches"] < 1:
            raise ValueError("Goal Next did not produce a Search-backed recommendation")
        recommendation = next_details["recommendation"]
        inquiry_ids = {item["investigation_id"] for item in focus["gap"]["supporting_questions"]}
        if (
            recommendation["type"] != "question"
            or recommendation.get("reuse_investigation_id") not in inquiry_ids
        ):
            raise ValueError("Goal Next did not reuse the existing blocker inquiry as a Question")
        next_focus_status, next_focus = invoke(host, f"/goals/{goal.goal_id}/focus")
        save("goal-focus-with-next-http.json", {"status": next_focus_status, "body": next_focus})
        if (
            next_focus_status != 200
            or next_focus["latest_next"] is None
            or next_focus["latest_next"]["run_id"] != next_body["run_id"]
        ):
            raise ValueError("product Goal Focus did not expose the current Next")

        company_status, company = invoke(host, "/company/projection")
        save("company-projection-http.json", {"status": company_status, "body": company})
        projected_goal_ids = [item["goal_id"] for item in company["goal_index"]["goals"]]
        if company_status != 200 or projected_goal_ids != [goal.goal_id]:
            raise ValueError("frontend projection did not expose the automatically created Goal")
        if company["goal_index"]["goals"][0]["creation_method"] != "automatically_extracted":
            raise ValueError("product projection lost automatic Goal creation provenance")

        calls_before_replay = budget.snapshot()["physical_calls"]
        source_replay = run_source(app, connect, model, viewer, source_ids)
        replay_status, replay_next = invoke(
            host,
            f"/goals/{goal.goal_id}/next/resolve",
            method="POST",
            body={
                "command_id": "inferred-goal-demo-next-v1",
                "expected_goal_version_id": goal.version_id,
                "expected_gap_assessment_id": focus["gap"]["assessment_id"],
            },
        )
        replay_calls = budget.snapshot()["physical_calls"] - calls_before_replay
        save(
            "replay.json",
            {
                "source_replayed": source_replay.replayed,
                "next_status": replay_status,
                "next_replayed": replay_next.get("replayed"),
                "physical_calls": replay_calls,
            },
        )

        with connect() as connection:
            counts = {
                name: connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                for name, table in {
                    "evidence": "evidence.items",
                    "objects": "objects.objects",
                    "identity_runs": "objects.identity_runs",
                    "state_versions": "semantic_runs.object_local_state_entry_versions",
                    "goal_versions": "semantic_runs.goal_versions",
                    "gap_assessments": "semantic_runs.goal_gap_assessments",
                    "next_runs": "semantic_runs.goal_next_runs",
                }.items()
            }
            explicit_goal_evidence = connection.execute(
                "SELECT count(*) FROM evidence.source_descriptors WHERE tenant_id=%s "
                "AND source_type='human_goal_declaration'",
                (str(viewer.tenant_id),),
            ).fetchone()[0]
            state_statements = tuple(
                row[0]
                for row in connection.execute(
                    "SELECT statement FROM semantic_runs.object_local_state_entry_versions "
                    "WHERE tenant_id=%s AND operation<>'close' ORDER BY entry_version_id",
                    (str(viewer.tenant_id),),
                )
            )
        unsupported_nonoccurrence = tuple(
            statement
            for statement in state_statements
            if any(
                phrase in statement.casefold()
                for phrase in ("had not launched", "has not launched", "did not launch")
            )
        )
        if unsupported_nonoccurrence:
            raise ValueError("State converted missing launch observation into nonoccurrence")
        shared_batch = recovered.batch
        result = {
            "passed": bool(
                recovered.acknowledged
                and recovery_calls == 0
                and source_replay.replayed
                and replay_next.get("replayed")
                and replay_calls == 0
                and explicit_goal_evidence == 0
            ),
            "goal_creation_path": "automatic assimilation proposal from source",
            "stored_goal_standing": goal.standing,
            "explicit_goal_declaration_sources": explicit_goal_evidence,
            "goal_id": goal.goal_id,
            "desired_state": goal.desired_state,
            "state_and_goal_same_terminal_outcome": True,
            "state_avoids_unsupported_launch_nonoccurrence": True,
            "configured_assimilation_batch_size": app.assimilation.batch_target_size,
            "shared_identity_batch_members": len(shared_batch.members),
            "shared_identity_batch_target_size": shared_batch.target_size,
            "shared_identity_batch_note": (
                "Fresh unresolved identity uses its bounded shared-identity intake contract; "
                "the ordinary assimilation worker remains configured at 20."
            ),
            "gap_searches": gap_answer["searches"],
            "gap_cited_pending_source": str(pending_id) in gap_citations,
            "next_type": recommendation["type"],
            "next_reused_inquiry_id": recommendation["reuse_investigation_id"],
            "next_searches": next_body["answer"]["searches"],
            "product_projection_goal_count": len(company["goal_index"]["goals"]),
            "product_creation_method": company["goal_index"]["goals"][0]["creation_method"],
            "crash_recovery_calls": recovery_calls,
            "replay_calls": replay_calls,
            "counts": counts,
            "elapsed_seconds": time.monotonic() - started,
        }
    except Exception as error:
        result = {
            "passed": False,
            "type": type(error).__name__,
            "error": str(error),
            "elapsed_seconds": time.monotonic() - started,
        }
        save("failure.json", {**result, "traceback": traceback.format_exc()})

    save("results.json", result)
    save("usage.json", budget.snapshot())
    print(json.dumps(result, sort_keys=True), flush=True)
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
