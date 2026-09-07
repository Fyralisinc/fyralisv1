"""Live dependency lifecycle probes with real State embeddings and immutable receipts."""

from __future__ import annotations

import argparse
import json
import subprocess
import traceback
import uuid
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg import sql

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import RunId, TenantId
from fyralis.memory import MemoryLedger
from fyralis.objects import ObjectRegistry
from fyralis.providers import OpenAIEmbeddingTransport
from fyralis.providers.codex_cli import _strict_output_schema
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

ROOT = story.ROOT / "artifacts/evaluation/dependency-live-embeddings-v1"
LIMIT = 48
EMBEDDING_LIMIT = 60
FIXTURE = story.ROOT / "benchmarks/dependency_live_embeddings_v1/cases.json"


class RecordedEmbeddings:
    model_id = OpenAIEmbeddingTransport.model_id
    model_digest = OpenAIEmbeddingTransport.model_digest
    dimensions = 512

    def __init__(self, run, live, replay_root=None):
        self.run, self.live, self.calls = run, live, 0
        self.provider = OpenAIEmbeddingTransport() if live else None
        self.retained_vectors = {}
        if not live and replay_root is not None:
            for path in sorted(replay_root.glob("embedding-*.json")):
                record = json.loads(path.read_text())
                if "vectors" in record:
                    self.retained_vectors.update(
                        zip(record["texts"], record["vectors"], strict=True)
                    )
            write(
                run / "preflight-vector-sources.json",
                {str(p): sha(p) for p in sorted(replay_root.glob("embedding-*.json"))},
            )

    def embed(self, texts):
        if not self.live and self.retained_vectors:
            return tuple(tuple(self.retained_vectors[text]) for text in texts)
        if not self.live or self.calls >= EMBEDDING_LIMIT:
            raise RuntimeError("Embedding call limit reached")
        self.calls += 1
        path = self.run / f"embedding-{self.calls:03}.json"
        record = {"texts": texts, "model": self.model_id, "dimensions": 512}
        write(path, record)
        vectors = self.provider.embed(texts)
        write(path, {**record, "vectors": vectors})
        return vectors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--output-root", type=Path, default=ROOT)
    parser.add_argument("--fixture", type=Path, default=FIXTURE)
    parser.add_argument("--max-search-rounds", type=int, default=1)
    parser.add_argument("--resume-initial-dump", type=Path)
    args = parser.parse_args()
    cases = tuple(json.loads(args.fixture.read_text()))
    if args.resume_initial_dump and len(cases) != 1:
        parser.error("checkpoint resume requires exactly one case")
    root = args.output_root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    digest = story.source_digest()
    runner_digest = (
        sha(Path(__file__)) + ":" + sha(args.fixture) + ":" + str(args.max_search_rounds)
    )
    if args.resume_initial_dump:
        runner_digest += ":" + sha(args.resume_initial_dump)
    if args.authorize_live:
        proof = json.loads((root / "preflight.json").read_text())
        assert (
            proof["runtime_digest"] == digest
            and proof["runner_digest"] == runner_digest
            and proof["preflight_passed"]
        )
        with (root / "live-started.json").open("x") as stream:
            json.dump({"cap": LIMIT, "embedding_cap": EMBEDDING_LIMIT}, stream)
    run = root / (
        ("live-" if args.authorize_live else "preflight-")
        + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    )
    run.mkdir()
    write(run / "cases.json", cases)
    (run / "runner.py").write_bytes(Path(__file__).read_bytes())
    embeddings = RecordedEmbeddings(
        run,
        args.authorize_live,
        args.resume_initial_dump.parent if args.resume_initial_dump else None,
    )
    db = "fyralis_dependency_live_" + uuid.uuid4().hex[:12]
    url = "postgresql:///" + db
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(db)))
    if args.resume_initial_dump:
        subprocess.run(
            [
                "pg_restore",
                "--exit-on-error",
                "--no-owner",
                "--dbname",
                url,
                str(args.resume_initial_dump),
            ],
            check=True,
            capture_output=True,
        )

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
                scope = str(request.context.snapshot.scope_id)
                write(run / (scope + "-request.json"), request.model_dump(mode="json"))
                write(run / (scope + "-schema.json"), _strict_output_schema(request))
                raise PreflightBoundary()
            if transport.calls - start >= 8:
                raise RuntimeError("Per-case eight-call cap exhausted")
            return super().call(kind, request, prompt, fn)

    model = Model(provider, provider, run / "model-calls.jsonl", args.authorize_live)
    outcomes = []
    preflight = not args.authorize_live
    try:
        for case in cases:
            start = transport.calls
            tenant = TenantId("varied-" + case["id"])
            viewer = principal(tenant)
            ledger = EvidenceLedger(connect)
            registry = ObjectRegistry(connect, ledger)
            memory = MemoryLedger(connect)
            retrieval = PostgresRetrieval(connect)
            store = PostgresObjectLocalStateStore(connect, embedding_transport=embeddings)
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
                evidence_hydrator=retrieval,
            )
            config = SemanticExecutionConfig(
                provider_id="codex-cli",
                model_version="gpt-5.6-sol",
                prompt_version=STATE_ONLY_PROMPT_VERSION,
                protocol_version=STATE_ONLY_PROTOCOL_VERSION,
                max_search_rounds=args.max_search_rounds,
                max_protocol_corrections=1,
                max_semantic_repairs=1,
                retrieval_version="retrieval-v1:state-discovery-v1:" + embeddings.model_digest,
            )
            record = {"case": case["id"], "steps": []}
            try:
                steps = (
                    ("initial", "change", "followup")
                    if "followup" in case
                    else ("initial", "change")
                )
                for day, step in enumerate(steps, start=1):
                    if step == "initial" and args.resume_initial_dump:
                        continue
                    source_time = datetime(2026, 9, day, tzinfo=UTC)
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
                        capabilities=frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE}),
                        context=context,
                        config=config,
                    )
                    try:
                        result = loop.run(req)
                    except PreflightBoundary:
                        record["steps"].append("input_preflight_passed")
                        continue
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
                    if args.authorize_live and str(result.disposition) != "completed_with_writes":
                        raise RuntimeError(
                            "State step did not complete: " + str(result.disposition)
                        )
                    before = (transport.calls, embeddings.calls)
                    assert loop.run(req).replayed and (transport.calls, embeddings.calls) == before
                    if args.authorize_live:
                        story.dump_postgres_database(url, run / (case["id"] + "-" + step + ".dump"))
                if transport.calls - start >= 8:
                    raise RuntimeError("Per-case eight-call cap reached before QA")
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
                    config=config.model_copy(update={"max_semantic_repairs": 1}),
                )
                try:
                    result = loop.run(req)
                except PreflightBoundary:
                    record["answer_disposition"] = "input_preflight_passed"
                else:
                    write(run / (case["id"] + "-answer.json"), result.model_dump(mode="json"))
                    record["answer_disposition"] = str(result.disposition)
                    before = (transport.calls, embeddings.calls)
                    assert loop.run(req).replayed and (transport.calls, embeddings.calls) == before
            except Exception as error:
                record["failure"] = dict(
                    type=type(error).__name__, error=str(error), traceback=traceback.format_exc()
                )
            record["physical_calls"] = transport.calls - start
            write(run / (case["id"] + "-receipt.json"), record)
            outcomes.append(record)
            print(json.dumps(record), flush=True)
    except PreflightBoundary:
        preflight = True
    finally:
        story.dump_postgres_database(url, run / "database.dump")
        receipt = dict(
            runtime_digest=digest,
            runner_digest=runner_digest,
            embedding_calls=embeddings.calls,
            embedding_cap=EMBEDDING_LIMIT,
            database=db,
            physical_calls=transport.calls,
            cap=LIMIT,
            preflight_passed=(
                preflight
                and len(list(run.glob("*-request.json")))
                == sum(4 if "followup" in case else 3 for case in cases)
                - (1 if args.resume_initial_dump else 0)
                and len(outcomes) == len(cases)
                and all("failure" not in row for row in outcomes)
            ),
            outcomes=outcomes,
            source_unchanged=story.source_digest() == digest,
            resumed_initial_dump=(
                {
                    "path": str(args.resume_initial_dump.resolve()),
                    "sha256": sha(args.resume_initial_dump),
                }
                if args.resume_initial_dump
                else None
            ),
            boundary="Small bound-source State integration; no connectors, batching or Learning.",
        )
        write(run / "receipt.json", receipt)
        if not args.authorize_live:
            write(root / "preflight.json", receipt)
        with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
            admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(db)))
        write(
            run / "manifest.json",
            {str(p.relative_to(run)): sha(p) for p in sorted(run.rglob("*")) if p.is_file()},
        )
    print(json.dumps(receipt), flush=True)
    return 0 if all("failure" not in r for r in outcomes) else 1


if __name__ == "__main__":
    raise SystemExit(main())
