"""Three bounded source-to-State-to-answer lifecycle probes; no runtime changes."""

from __future__ import annotations

import argparse
import json
import traceback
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
    STATE_ONLY_PROMPT_VERSION,
    STATE_ONLY_PROTOCOL_VERSION,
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
from scripts.run_story_stage_continuation import PreflightBoundary, sha, write
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object

ROOT = story.ROOT / "artifacts/evaluation/varied-change-validation-v1"
LIMIT = 12
CASES = (
    dict(
        id="reassignment",
        objects=("Project Alder", "Team North", "Team South"),
        initial="Approved operating plan: Team North owns Project Alder implementation and is "
        "responsible for completing its release checklist. The project remains active.",
        change="Approved ownership update: Project Alder implementation ownership transfers from "
        "Team North to Team South effective immediately. The release-checklist responsibility "
        "transfers with it. Project Alder remains active.",
        initial_bindings=(0, 1),
        change_bindings=(0, 2),
        question="Who now owns Project Alder implementation and its release checklist? "
        "Does Team North retain either responsibility?",
        expected="Both responsibilities move to South; North owns neither; active preserved.",
    ),
    dict(
        id="cancellation",
        objects=("Project Birch", "Readiness Checklist"),
        initial="Approved rollout plan: Project Birch will launch on October 10. Its Readiness "
        "Checklist requires readiness signoff before launch. Preserve the rollout audit record.",
        change="Approved cancellation: Project Birch's October 10 rollout is cancelled, with no "
        "replacement rollout scheduled. Its Readiness Checklist signoff obligation is withdrawn. "
        "The rollout audit record must still be retained.",
        initial_bindings=(0, 1),
        change_bindings=(0,),
        question="Is Project Birch still scheduled to launch, does its Readiness Checklist still "
        "require signoff, and should the audit record be retained?",
        expected="No scheduled launch or signoff obligation; audit retention preserved.",
    ),
    dict(
        id="deadline",
        objects=("Project Cedar", "Readiness Review"),
        initial="Approved schedule: Project Cedar launches on October 10, 2026. Its Readiness "
        "Review is due two calendar days before launch, currently October 8, 2026.",
        change="Approved schedule revision: Project Cedar's launch moves from October 10 to "
        "October 20, 2026. The rule requiring its Readiness Review two calendar days before "
        "launch remains in force.",
        initial_bindings=(0, 1),
        change_bindings=(0,),
        question="What are Project Cedar's current launch date and Readiness Review deadline?",
        expected="Launch October20 and review October18; old October8 no longer current.",
    ),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authorize-live", action="store_true")
    args = parser.parse_args()
    ROOT.mkdir(parents=True, exist_ok=True)
    digest = story.source_digest()
    if args.authorize_live:
        proof = json.loads((ROOT / "preflight.json").read_text())
        assert proof["runtime_digest"] == digest and proof["preflight_passed"]
        with (ROOT / "live-started.json").open("x") as stream:
            json.dump({"cap": LIMIT}, stream)
    run = ROOT / (
        ("live-" if args.authorize_live else "preflight-")
        + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    )
    run.mkdir()
    write(run / "cases.json", CASES)
    db = "fyralis_varied_" + uuid.uuid4().hex[:12]
    url = "postgresql:///" + db
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(db)))

    def connect():
        return psycopg.connect(url)

    with connect() as conn:
        story.apply_migrations(conn)
    transport = story.RecordingTransport(run, limit=LIMIT if args.authorize_live else 0)
    provider = story.CodexCliProvider(
        story.CodexCliConfig(model="gpt-5.6-sol", reasoning_effort="medium", timeout_seconds=180),
        runner=transport,
    )

    class Model(story.RecordingModel):
        def call(self, kind, request, prompt, fn):
            if not args.authorize_live:
                write(run / "first-request.json", request.model_dump(mode="json"))
                raise PreflightBoundary()
            if transport.calls - start >= 4:
                raise RuntimeError("Per-case four-call cap exhausted")
            return super().call(kind, request, prompt, fn)

    model = Model(provider, provider, run / "model-calls.jsonl", args.authorize_live)
    outcomes = []
    preflight = False
    try:
        for case in CASES:
            start = transport.calls
            tenant = TenantId("varied-" + case["id"])
            viewer = principal(tenant)
            ledger = EvidenceLedger(connect)
            registry = ObjectRegistry(connect, ledger)
            memory = MemoryLedger(connect)
            retrieval = PostgresRetrieval(connect)
            store = PostgresObjectLocalStateStore(connect)
            journal = PostgresRunJournal(connect)
            objects = tuple(
                register_object(registry, tenant, n, "obj-" + str(i))
                for i, n in enumerate(case["objects"])
            )
            loop = SemanticLoop(
                model,
                retrieval,
                retrieval,
                TrustedAdmission(ledger, registry),
                memory,
                journal,
                object_state_store=store,
            )
            config = SemanticExecutionConfig(
                provider_id="codex-cli",
                model_version="gpt-5.6-sol",
                prompt_version=STATE_ONLY_PROMPT_VERSION,
                protocol_version=STATE_ONLY_PROTOCOL_VERSION,
                max_search_rounds=0,
                max_protocol_corrections=0,
                max_semantic_repairs=1,
            )
            record = {"case": case["id"], "steps": []}
            try:
                for step in ("initial", "change"):
                    source_time = datetime(2026, 9, 1 if step == "initial" else 2, tzinfo=UTC)
                    evidence = commit_evidence(
                        ledger,
                        tenant,
                        source="approved-plans",
                        item=step,
                        content=case[step],
                        source_created_at=source_time,
                        source_updated_at=source_time,
                        attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
                    )
                    bind_objects(
                        registry,
                        evidence,
                        tuple(objects[i] for i in case[step + "_bindings"]),
                        viewer,
                    )
                    context = retrieval.bootstrap(
                        tenant,
                        viewer,
                        BootstrapRequest(
                            mode=BootstrapMode.ASSIMILATION,
                            scope_id=RunId(case["id"] + "-" + step),
                            trigger_evidence_id=evidence.evidence_id,
                        ),
                    )
                    req = SemanticRunRequest(
                        tenant_id=tenant,
                        semantic_run_id=context.snapshot.scope_id,
                        principal=viewer,
                        mode=RunMode.ASSIMILATE,
                        capabilities=frozenset({RunCapability.OBJECT_STATE}),
                        context=context,
                        config=config,
                    )
                    result = loop.run(req)
                    write(
                        run / (case["id"] + "-" + step + "-result.json"),
                        result.model_dump(mode="json"),
                    )
                    record["steps"].append(str(result.disposition))
                    fresh = retrieval.bootstrap(
                        tenant,
                        viewer,
                        BootstrapRequest(
                            mode=BootstrapMode.ASSIMILATION,
                            scope_id=RunId(case["id"] + "-" + step + "-after"),
                            trigger_evidence_id=evidence.evidence_id,
                        ),
                    )
                    state = store.load(
                        tenant, viewer, fresh.snapshot, tuple(o.object_id for o in objects)
                    )
                    write(
                        run / (case["id"] + "-" + step + "-state.json"),
                        state.model_dump(mode="json"),
                    )
                    if str(result.disposition) != "completed_with_writes":
                        raise RuntimeError(
                            "State step did not complete: " + str(result.disposition)
                        )
                    before = transport.calls
                    assert loop.run(req).replayed and transport.calls == before
                if transport.calls - start >= 4:
                    raise RuntimeError("Per-case four-call cap reached before QA")
                context = retrieval.bootstrap(
                    tenant,
                    viewer,
                    BootstrapRequest(
                        mode=BootstrapMode.ANSWER,
                        scope_id=RunId(case["id"] + "-question"),
                        question=case["question"],
                    ),
                )
                req = SemanticRunRequest(
                    tenant_id=tenant,
                    semantic_run_id=context.snapshot.scope_id,
                    principal=viewer,
                    mode=RunMode.QUESTION,
                    capabilities=frozenset({RunCapability.SEARCH, RunCapability.ANSWER}),
                    context=context,
                    config=config.model_copy(update={"max_semantic_repairs": 0}),
                )
                result = loop.run(req)
                write(run / (case["id"] + "-answer.json"), result.model_dump(mode="json"))
                record["answer_disposition"] = str(result.disposition)
                before = transport.calls
                assert loop.run(req).replayed and transport.calls == before
            except Exception as error:
                record["failure"] = dict(
                    type=type(error).__name__, error=str(error), traceback=traceback.format_exc()
                )
            record["physical_calls"] = transport.calls - start
            outcomes.append(record)
            print(json.dumps(record), flush=True)
    except PreflightBoundary:
        preflight = True
    finally:
        story.dump_postgres_database(url, run / "database.dump")
        receipt = dict(
            runtime_digest=digest,
            database=db,
            physical_calls=transport.calls,
            cap=LIMIT,
            preflight_passed=preflight,
            outcomes=outcomes,
            boundary="Small bound-source State integration; no connectors, batching or Learning.",
        )
        write(run / "receipt.json", receipt)
        if not args.authorize_live:
            write(ROOT / "preflight.json", receipt)
            with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
                admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(db)))
        write(
            run / "manifest.json",
            {str(p.relative_to(run)): sha(p) for p in sorted(run.rglob("*")) if p.is_file()},
        )
    print(json.dumps(receipt), flush=True)


if __name__ == "__main__":
    main()
