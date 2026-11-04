#!/usr/bin/env python3
"""Bounded declared-Goal lifecycle screen: guided identities, real native Assimilation and QA."""

import argparse
import hashlib
import json
import os
import subprocess
import time
import traceback
import uuid
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from fyralis.answering import QuestionRequest
from fyralis.app import compose_runtime
from fyralis.foundation import RunId, TenantId
from fyralis.objects import ObjectKind
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_transport import _run_process
from fyralis.providers.conversation_usage import ConversationBudget
from fyralis.retrieval import BootstrapMode, BootstrapRequest
from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    RunCapability,
    RunMode,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticRunRequest,
)
from scripts.migrate import apply_migrations
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object

CAPABILITIES = frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE, RunCapability.GOAL})
STORY = (
    (
        "add",
        "2026-09-01",
        "Rook CEO declares Rook's continuing goal is to launch Atlas by "
        "September 30, 2026. Engineering forecasts October 15, 2026. Sales confirms a signed "
        "customer commitment to Acme: Atlas live by September 30; it is not renegotiated. "
        "Legal approval is pending. Rollback readiness is unverified.",
    ),
    (
        "revise",
        "2026-09-12",
        "Rook CEO revises the same Atlas launch goal from September 30 "
        "to October 15, 2026. This revises only Rook's internal target. "
        "Engineering still forecasts "
        "October 15. Sales confirms the Acme promise remains September 30 and has not been "
        "renegotiated. Legal approves launch. No rollback verification is recorded.",
    ),
    (
        "close",
        "2026-10-15",
        "Rook CEO confirms Atlas launched October 15, 2026 and explicitly "
        "closes Rook's launch pursuit as achieved. This report does not change the history: the "
        "original target and Acme promise were September 30. Sales has not renegotiated that "
        "promise. Legal approval remains complete.",
    ),
    (
        "reopen",
        "2026-10-16",
        "Rook CEO corrects yesterday's Atlas launch report: no launch "
        "occurred. The completion report was mistaken. The same Rook launch pursuit remains "
        "active and its October 15 target was missed, not revised again. The rollback drill "
        "failed and successful rollback verification remains required. Legal approval remains "
        "complete. Sales confirms the original Acme September 30 promise remains unrenegotiated.",
    ),
)


def run_lifecycle(app, save, *, ask=True, baseline=False):
    """Exercise supported public runtime; the test caller can supply a scripted provider."""
    tenant = TenantId("goal-lifecycle-baseline" if baseline else "goal-lifecycle-screen")
    viewer = principal(tenant)
    names = ("Rook", "Atlas", "Engineering", "Sales", "Acme")
    objects = {
        name: register_object(
            app.objects,
            tenant,
            name,
            "g3-" + name,
            kind=ObjectKind.PROJECT if name == "Atlas" else ObjectKind.ORGANIZATION,
        )
        for name in names
    }
    results, goal_id = [], None
    for ordinal, (expected, date, content) in enumerate(STORY[:2] if baseline else STORY, 1):
        evidence = commit_evidence(
            app.evidence,
            tenant,
            source="goal-lifecycle-screen",
            item=f"event-{ordinal}",
            content=f"{date}: {content}",
            source_created_at=datetime.fromisoformat(date).replace(tzinfo=UTC),
            attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
        )
        bind_objects(
            app.objects,
            evidence,
            tuple(obj for name, obj in objects.items() if name in content),
            viewer,
        )
        context = app.retrieval.bootstrap(
            tenant,
            viewer,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=RunId(f"goal-lifecycle-{ordinal}"),
                trigger_evidence_id=evidence.evidence_id,
            ),
        )
        request = SemanticRunRequest(
            tenant_id=tenant,
            principal=viewer,
            semantic_run_id=context.snapshot.scope_id,
            mode=RunMode.ASSIMILATE,
            capabilities=app.normal_write_capabilities,
            context=context,
            config=app.config,
        )
        save(f"step-{ordinal}-request.json", request.model_dump(mode="json"))
        started = time.monotonic()
        outcome = app.semantic_loop.run(request)
        save(f"step-{ordinal}-outcome.json", outcome.model_dump(mode="json"))
        if outcome.disposition != SemanticDisposition.COMPLETED_WITH_WRITES:
            raise AssertionError(f"step {ordinal}: {outcome.disposition}: {outcome.error_code}")
        version = None
        if not baseline:
            if outcome.goal_rejection is not None or outcome.goal_receipt is None:
                raise AssertionError(
                    f"step {ordinal}: Goal rejected or missing: {outcome.goal_rejection}"
                )
            versions = outcome.goal_receipt.versions
            if len(versions) != 1:
                raise AssertionError(f"step {ordinal}: expected exactly one continuing pursuit")
            version = versions[0]
            if version.operation != expected or version.version != ordinal:
                raise AssertionError(f"step {ordinal}: expected {expected} at version {ordinal}")
            if goal_id is not None and version.goal_id != goal_id:
                raise AssertionError("pursuit identity changed")
            goal_id = version.goal_id
        replay = app.semantic_loop.run(request)
        save(f"step-{ordinal}-replay.json", replay.model_dump(mode="json"))
        if not replay.replayed or replay.goal_receipt != outcome.goal_receipt:
            raise AssertionError("exact replay changed Goal effects")
        with app.goals._connect() as connection:
            rows = connection.execute(
                "SELECT to_jsonb(v) FROM semantic_runs.object_local_state_entry_versions AS v "
                "WHERE tenant_id=%s ORDER BY created_at, entry_version_id",
                (str(tenant),),
            ).fetchall()
        save(f"step-{ordinal}-state-history.json", [row[0] for row in rows])
        results.append(
            {
                "step": ordinal,
                "operation": expected,
                "goal_id": goal_id,
                "version": None if version is None else version.version,
                "state_written": outcome.object_state_receipt is not None,
                "elapsed_seconds": time.monotonic() - started,
            }
        )
        save("results.json", results)
    if ask and not baseline:
        answer = app.answering.ask(
            QuestionRequest(
                tenant_id=tenant,
                principal=viewer,
                question_run_id=RunId("goal-lifecycle-question"),
                goal_id=goal_id,
                question="For Rook's Atlas launch pursuit, what changed across its target "
                "revisions "
                "and corrected completion report, and what remains unresolved? "
                "Preserve the original "
                "Acme promise, distinguish Engineering's forecast, and cite original Evidence.",
                config=SemanticExecutionConfig(
                    provider_id="codex-cli",
                    model_version="gpt-5.6-sol:medium",
                    max_search_rounds=1,
                    max_protocol_corrections=0,
                    max_semantic_repairs=0,
                ),
            )
        )
        save("answer.json", answer.model_dump(mode="json"))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--receipts", type=Path, required=True)
    parser.add_argument("--prior-receipts", type=Path, action="append", default=[])
    parser.add_argument("--baseline-only", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    args.receipts.mkdir(parents=True, exist_ok=False)

    def save(name, value):
        (args.receipts / name).write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")

    prior_calls = sum(
        json.loads((path / "usage.json").read_text())["physical_calls"]
        for path in args.prior_receipts
    )
    remaining_calls = 16 - prior_calls
    if remaining_calls <= 0:
        raise RuntimeError("cumulative lifecycle call allowance already exhausted")
    input_token_limit = 200_000 if args.baseline_only else 500_000
    budget = ConversationBudget(
        calls=remaining_calls, input_bytes=12_000_000, input_tokens=input_token_limit
    )

    def event(value):
        budget.observe(value)
        with (args.receipts / "events.jsonl").open("a") as stream:
            stream.write(json.dumps(value, sort_keys=True) + "\n")

    def run_process(command, prompt, workspace, timeout, environment=None, abort=None):
        schema = Path(command[command.index("--output-schema") + 1]).read_bytes()
        response = Path(command[command.index("--output-last-message") + 1])
        budget.begin_call(prompt, schema)
        ordinal = budget.snapshot()["physical_calls"]
        save(
            f"call-{ordinal:02}-request.json",
            {
                "prompt": prompt,
                "schema": json.loads(schema),
                "timeout_seconds": timeout,
                "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                "schema_sha256": hashlib.sha256(schema).hexdigest(),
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
                f"call-{ordinal:02}-process.json",
                {
                    "returncode": result.returncode,
                    "stdout": result.stdout,
                    "stderr": result.stderr,
                    "elapsed_seconds": time.monotonic() - started,
                },
            )
            return result
        finally:
            if response.exists():
                budget.record_output(response.read_bytes())
                (args.receipts / f"call-{ordinal:02}-response.json").write_bytes(
                    response.read_bytes()
                )
            save("usage.json", budget.snapshot())

    database = "fyralis_goal_lifecycle_" + uuid.uuid4().hex[:12]
    admin_dsn = os.environ.get("FYRALIS_TEST_ADMIN_DSN", "postgresql:///postgres")
    files = [str(p.relative_to(root)) for p in (root / "src/fyralis").rglob("*.py")]
    provenance = {}
    for name in files:
        current = (root / name).read_bytes()
        previous = subprocess.run(["git", "show", f"main:{name}"], cwd=root, capture_output=True)
        provenance[name] = {
            "runtime_sha256": hashlib.sha256(current).hexdigest(),
            "main_sha256": hashlib.sha256(previous.stdout).hexdigest()
            if previous.returncode == 0
            else None,
            "matches_local_main": previous.returncode == 0 and previous.stdout == current,
        }
    save(
        "configuration.json",
        {
            "created_at": datetime.now(UTC).isoformat(),
            "database": database,
            "database_preserved": True,
            "hard_physical_call_limit": remaining_calls,
            "cumulative_physical_call_limit": 16,
            "prior_physical_calls": prior_calls,
            "baseline_only": args.baseline_only,
            "input_token_limit": input_token_limit,
            "prior_receipt_directories": [str(path) for path in args.prior_receipts],
            "local_main": subprocess.check_output(
                ["git", "rev-parse", "main"], cwd=root, text=True
            ).strip(),
            "branch": subprocess.check_output(
                ["git", "branch", "--show-current"], cwd=root, text=True
            ).strip(),
            "provenance": provenance,
            "goal_contract_version": "goal-v2",
            "boundary": "guided registered identities; real native State and Goal assimilation, "
            "lifecycle replay and Goal QA; paired no-Goal control for first two steps only; "
            "not source ingestion",
            "model": "gpt-5.6-sol",
            "reasoning_effort": "medium",
            "story": STORY,
        },
    )
    with psycopg.connect(admin_dsn, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    dsn = make_conninfo(admin_dsn, dbname=database)

    def connect():
        return psycopg.connect(dsn)

    with connect() as connection:
        apply_migrations(connection)
    provider = CodexCliProvider(
        CodexCliConfig(model="gpt-5.6-sol", reasoning_effort="medium", timeout_seconds=180),
        runner=run_process,
        tool_runner=run_process,
        mcp_event_sink=event,
        mcp_tool_result_sink=event,
    )
    app = compose_runtime(
        connect,
        provider,
        belief_reconciliation_model=provider,
        normal_write_capabilities=CAPABILITIES,
        semantic_config=SemanticExecutionConfig(
            provider_id="codex-cli",
            model_version="gpt-5.6-sol:medium",
            prompt_version=INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
            protocol_version=INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
            max_search_rounds=2,
            max_new_investigations_per_run=2,
            max_protocol_corrections=0,
            max_semantic_repairs=0,
        ),
    )
    save("semantic-config.json", app.config.model_dump(mode="json"))
    try:
        if not args.baseline_only:
            run_lifecycle(app, save)
        baseline_app = compose_runtime(
            connect,
            provider,
            belief_reconciliation_model=provider,
            normal_write_capabilities=CAPABILITIES - {RunCapability.GOAL},
            semantic_config=app.config,
        )
        run_lifecycle(
            baseline_app,
            lambda name, value: save("baseline-" + name, value),
            ask=False,
            baseline=True,
        )
        save(
            "completion.json",
            {
                "mechanical_lifecycle_passed": not args.baseline_only,
                "mechanical_baseline_passed": True,
                "semantic_adjudication": "required separately",
            },
        )
        return 0
    except Exception as error:
        save(
            "failure.json",
            {
                "type": type(error).__name__,
                "error": str(error),
                "traceback": traceback.format_exc(),
            },
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
