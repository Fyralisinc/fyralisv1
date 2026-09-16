"""Run only blocked varied-case questions on a final State dump clone, within original cap."""

import json
import subprocess
import uuid
from datetime import UTC, datetime

import psycopg
from psycopg import sql

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import RunId, TenantId
from fyralis.memory import MemoryLedger
from fyralis.objects import ObjectRegistry
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticExecutionConfig,
    SemanticLoop,
    SemanticRunRequest,
    TrustedAdmission,
)
from scripts import run_changing_company_story as story
from scripts.postgres_tools import required_executable
from scripts.run_story_stage_continuation import sha, verify, write
from scripts.run_varied_change_validation import CASES, LIMIT, ROOT
from tests.retrieval.conftest import principal


def main():
    source = ROOT / "live-20260907T040433Z"
    source_hash = verify(source)
    prior = json.loads((source / "receipt.json").read_text())
    assert len(prior["outcomes"]) == 3
    assert all(
        x["steps"] == ["completed_with_writes", "completed_with_writes"] for x in prior["outcomes"]
    )
    remaining = LIMIT - prior["physical_calls"]
    assert remaining >= 3
    with (ROOT / "question-recovery-started.json").open("x") as f:
        json.dump({"remaining": remaining}, f)
    run = ROOT / ("question-recovery-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ"))
    run.mkdir()
    db = "fyralis_varied_qa_" + uuid.uuid4().hex[:12]
    url = "postgresql:///" + db
    with psycopg.connect("postgresql:///postgres", autocommit=True) as c:
        c.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(db)))
    subprocess.run(
        [
            required_executable("pg_restore"),
            "--exit-on-error",
            "--no-owner",
            "--dbname",
            url,
            str(source / "database.dump"),
        ],
        check=True,
    )

    def connect():
        return psycopg.connect(url)

    before = {
        case["id"]: story.inspect_database(connect, TenantId("varied-" + case["id"]))
        for case in CASES
    }
    transport = story.RecordingTransport(run, limit=remaining)
    provider = story.CodexCliProvider(
        story.CodexCliConfig(model="gpt-5.6-sol", reasoning_effort="medium", timeout_seconds=180),
        runner=transport,
    )
    model = story.RecordingModel(provider, provider, run / "model-calls.jsonl", True)
    results = []
    try:
        requests = []
        for case in CASES:
            tenant = TenantId("varied-" + case["id"])
            viewer = principal(tenant)
            retrieval = PostgresRetrieval(connect)
            ctx = retrieval.bootstrap(
                tenant,
                viewer,
                BootstrapRequest(
                    mode=BootstrapMode.ANSWER,
                    scope_id=RunId(case["id"] + "-recovery-question"),
                    question=case["question"],
                ),
            )
            req = SemanticRunRequest(
                tenant_id=tenant,
                semantic_run_id=ctx.snapshot.scope_id,
                principal=viewer,
                mode=RunMode.QUESTION,
                capabilities=frozenset({RunCapability.SEARCH, RunCapability.ANSWER}),
                context=ctx,
                config=SemanticExecutionConfig(
                    max_search_rounds=0, max_protocol_corrections=0, max_semantic_repairs=0
                ),
            )
            requests.append((case, req))
        write(
            run / "preflight.json",
            {"all_question_requests_valid": True, "physical_calls": transport.calls},
        )
        assert transport.calls == 0
        for case, req in requests:
            ledger = EvidenceLedger(connect)
            registry = ObjectRegistry(connect, ledger)
            retrieval = PostgresRetrieval(connect)
            loop = SemanticLoop(
                model,
                retrieval,
                retrieval,
                TrustedAdmission(ledger, registry),
                MemoryLedger(connect),
                PostgresRunJournal(connect),
                object_state_store=PostgresObjectLocalStateStore(connect),
            )
            result = loop.run(req)
            write(run / (case["id"] + "-answer.json"), result.model_dump(mode="json"))
            calls = transport.calls
            assert loop.run(req).replayed and transport.calls == calls
            results.append(
                {
                    "case": case["id"],
                    "disposition": str(result.disposition),
                    "replay_call_free": True,
                }
            )
    finally:
        after = {
            case["id"]: story.inspect_database(connect, TenantId("varied-" + case["id"]))
            for case in CASES
        }
        story.dump_postgres_database(url, run / "database.dump")
        write(
            run / "receipt.json",
            {
                "database": db,
                "prior_calls": prior["physical_calls"],
                "new_calls": transport.calls,
                "cap": LIMIT,
                "results": results,
                "state_unchanged": before == after,
                "source_unchanged": verify(source) == source_hash,
            },
        )
        write(
            run / "manifest.json",
            {str(p.relative_to(run)): sha(p) for p in run.rglob("*") if p.is_file()},
        )
    print(run, results, flush=True)


if __name__ == "__main__":
    main()
