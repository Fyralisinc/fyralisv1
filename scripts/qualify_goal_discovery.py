#!/usr/bin/env python3
"""Run G0 omitted-Evidence discovery on a fresh, preserved disposable PostgreSQL DB."""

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
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_transport import _run_process
from fyralis.providers.conversation_usage import ConversationBudget
from fyralis.semantic_loop import (
    SemanticExecutionConfig,
)
from fyralis_evaluation.goals.core import GoalQuestionCore
from fyralis_evaluation.goals.discovery import (
    DISCOVERY_CASE,
    DISCOVERY_MARKERS,
    DISCOVERY_QUESTION,
    DISCOVERY_SOURCE,
    discovery_config,
    seed_discovery,
)
from scripts.migrate import apply_migrations
from tests.retrieval.conftest import principal


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--receipts", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    args.receipts.mkdir(parents=True, exist_ok=False)

    def save(name, value):
        (args.receipts / name).write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")

    budget = ConversationBudget(calls=4, input_bytes=4_000_000, input_tokens=160_000)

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
        "src/fyralis/providers/codex_cli.py",
        "src/fyralis/semantic_loop/belief_reconciliation.py",
        "src/fyralis/semantic_loop/types.py",
        "src/fyralis/app/compose.py",
    )
    provenance = {}
    for name in files:
        baseline = subprocess.check_output(["git", "show", f"main:{name}"], cwd=root)
        current = (root / name).read_bytes()
        provenance[name] = {
            "main_sha256": hashlib.sha256(baseline).hexdigest(),
            "runtime_sha256": hashlib.sha256(current).hexdigest(),
            "matches_local_main": baseline == current,
        }
    if not all(item["matches_local_main"] for item in provenance.values()):
        raise RuntimeError("G0 requires current local-main prompt and compatible runtime")
    database = "fyralis_goal_discovery_" + uuid.uuid4().hex[:12]
    admin_dsn = os.environ.get("FYRALIS_TEST_ADMIN_DSN", "postgresql:///postgres")
    save(
        "configuration.json",
        {
            "created_at": datetime.now(UTC).isoformat(),
            "database": database,
            "database_preserved": True,
            "hard_physical_call_limit": 4,
            "model": "gpt-5.6-sol",
            "reasoning_effort": "medium",
            "local_main": subprocess.check_output(
                ["git", "rev-parse", "main"], cwd=root, text=True
            ).strip(),
            "provenance": provenance,
            "boundary": (
                "guided State and identity; actual authorized retrieval and Search; not ingestion"
            ),
            "judgment": (
                "mechanical execution below; semantic adjudication requires reading answers"
            ),
        },
    )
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
                CodexCliConfig(model="gpt-5.6-sol", reasoning_effort="medium", timeout_seconds=180),
                runner=run_process,
                tool_runner=run_process,
                mcp_event_sink=event,
                mcp_tool_result_sink=event,
            )
            self.requests = []

        def deliberate(self, request):
            self.requests.append(request)
            save(f"semantic-request-{len(self.requests):02d}.json", request.model_dump(mode="json"))
            if len(self.requests) == 1:
                assert all(marker not in request.model_dump_json() for marker in DISCOVERY_MARKERS)
            return super().deliberate(request)

    provider = RecordedProvider()
    app = compose_runtime(
        connect,
        provider,
        belief_reconciliation_model=provider,
        semantic_config=SemanticExecutionConfig(
            provider_id="codex-cli",
            model_version="gpt-5.6-sol:medium",
            max_search_rounds=2,
            max_protocol_corrections=0,
            max_semantic_repairs=0,
        ),
    )
    question_config = discovery_config()
    save(
        "semantic-config.json",
        {
            "composition": app.config.model_dump(mode="json"),
            "question": question_config.model_dump(mode="json"),
        },
    )
    goal, omitted, run_id = seed_discovery(app)
    save(
        "case.json",
        {
            "goal": goal.model_dump(mode="json"),
            "omitted_evidence_id": str(omitted),
            "omitted_source": DISCOVERY_SOURCE,
            "declaration": DISCOVERY_CASE.sources[0],
            "state_contains_only_declaration": True,
            "bootstrap_max_characters": 256,
        },
    )
    request = QuestionRequest(
        tenant_id=goal.tenant_id,
        principal=principal(goal.tenant_id),
        question_run_id=run_id,
        question=DISCOVERY_QUESTION,
        config=question_config,
    )
    started = time.monotonic()
    try:
        answer = GoalQuestionCore(app.answering, app.evidence, app.objects).ask(goal, request)
        save("answer.json", answer.model_dump(mode="json"))
        discovered = any(
            "checkpoint fencing" in item.content
            for request in provider.requests
            for result in request.search_results
            for item in result.results.visible_evidence
        )
        newly_retrieved = any(
            result.new_result_count > 0
            for request in provider.requests
            for result in request.search_results
        )
        cited = any(
            citation.evidence_id == omitted
            for segment in answer.segments
            for citation in segment.citations
        )
        result = {
            "answered": True,
            "searches": answer.searches,
            "semantic_calls": answer.semantic_calls,
            "initial_packet_omitted_required_evidence": True,
            "search_discovered_required_evidence": discovered,
            "search_new_result_count_positive": newly_retrieved,
            "answer_cites_discovered_evidence": cited,
            "mechanical_gate_passed": discovered and newly_retrieved and cited,
        }
    except Exception as error:
        result = {
            "answered": False,
            "error": str(error),
            "type": type(error).__name__,
            "mechanical_gate_passed": False,
        }
        save("failure.json", {**result, "traceback": traceback.format_exc()})
    result["elapsed_seconds"] = time.monotonic() - started
    save("results.json", result)
    save("usage.json", budget.snapshot())
    print(json.dumps(result), flush=True)
    return 0 if result["mechanical_gate_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
