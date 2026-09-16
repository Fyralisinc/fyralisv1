"""Bounded source-to-persisted-State trajectories; gold never enters the runtime."""

from __future__ import annotations

import argparse
import hashlib
import json
import uuid
from datetime import datetime
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import PrincipalContext, PrincipalId, RunId, TenantId
from fyralis.memory import MemoryLedger
from fyralis.objects import ObjectRegistry
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval, RetrievalBudget
from fyralis.semantic_loop import (
    PostgresInvestigationStore,
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticLoop,
    SemanticRunRequest,
    TrustedAdmission,
)
from fyralis.semantic_loop.prompts import STATE_ONLY_PROMPT_VERSION, STATE_ONLY_PROTOCOL_VERSION
from fyralis_evaluation.companyyear import MutableCorpusClock
from scripts.migrate import apply_migrations
from scripts.prepare_rook_demo import STAGE
from scripts.rook_demo_inputs import append_fixed
from scripts.run_changing_company_story import RecordingTransport

ROOT = Path(__file__).resolve().parents[1]
BENCHMARK = ROOT / "benchmarks/state_question_continuity_v1"


def write(path, value):
    path.write_text(json.dumps(value, indent=2, default=str) + "\n")


def load_scenario(name, benchmark=BENCHMARK):
    manifest = json.loads((benchmark / "manifest.json").read_text())
    for relative, expected in manifest["files"].items():
        if hashlib.sha256((benchmark / relative).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Frozen fixture changed: {relative}")
    # Never load evaluator expectations into the model or a source projection.
    rows = {r["record_id"]: r for r in json.loads((benchmark / "sources.json").read_text())}
    scenario = json.loads((benchmark / "scenarios.json").read_text())[name]
    return rows, scenario


def state_snapshot(connect, tenant):
    with connect() as c, c.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            """WITH heads AS (
                    SELECT DISTINCT ON (object_id, access_scope_digest) *
                    FROM semantic_runs.object_local_state_effects WHERE tenant_id=%s
                    ORDER BY object_id,access_scope_digest,state_version DESC
                ) SELECT v.*,o.canonical_name AS owner FROM heads h
                JOIN semantic_runs.object_local_state_entry_versions v
                  ON v.tenant_id=h.tenant_id AND v.entry_version_id=ANY(h.active_entry_version_ids)
                JOIN objects.objects o ON o.tenant_id=v.tenant_id AND o.object_id=v.object_id
                ORDER BY o.canonical_name,v.dimension""",
            (str(tenant),),
        )
        return cursor.fetchall()


def run_trajectory(connect, provider, rows, scenario, *, tenant, output, extra_bindings=()):
    clock = MutableCorpusClock(
        datetime.fromisoformat(rows[scenario["identity_setup"][0]]["available_at"])
    )
    ledger = EvidenceLedger(connect, clock=clock)
    registry = ObjectRegistry(connect, ledger, clock=clock)
    retrieval = PostgresRetrieval(connect)
    store = PostgresObjectLocalStateStore(connect, clock=clock)
    viewer = PrincipalContext(
        tenant_id=tenant, principal_id=PrincipalId("question-continuity"), policy_version=1
    )
    catalog = json.loads((STAGE / "identities.json").read_text())
    bindings = {b["record_id"]: b for b in json.loads((STAGE / "bindings.json").read_text())}
    for binding in extra_bindings:
        if binding["record_id"] in bindings:
            raise ValueError("Control binding cannot override an original Rook binding")
        bindings[binding["record_id"]] = binding

    def ingest(ids):
        evidence = []
        for key in ids:
            row = rows[key]
            clock.advance_to(datetime.fromisoformat(row["available_at"]))
            result, _ = append_fixed(
                row,
                bindings[key],
                catalog,
                tenant=tenant,
                evidence=ledger,
                registry=registry,
                now=clock.now(),
            )
            evidence.append(result.evidence.evidence_id)
        return tuple(evidence)

    ingest(scenario["identity_setup"])
    loop = SemanticLoop(
        provider,
        retrieval,
        retrieval,
        TrustedAdmission(ledger, registry),
        MemoryLedger(connect, clock=clock),
        PostgresRunJournal(connect, clock=clock),
        object_state_store=store,
        investigation_store=PostgresInvestigationStore(connect, clock=clock),
    )
    results = []
    for ordinal, ids in enumerate(scenario["steps"], 1):
        evidence_ids = ingest(ids)
        scope = RunId(f"continuity-{ordinal}")
        context = retrieval.bootstrap(
            tenant,
            viewer,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=scope,
                trigger_evidence_ids=evidence_ids,
                budget=RetrievalBudget(max_characters=100_000),
            ),
        )
        request = SemanticRunRequest(
            tenant_id=tenant,
            semantic_run_id=scope,
            principal=viewer,
            mode=RunMode.ASSIMILATE,
            capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.SEARCH}),
            context=context,
            config=SemanticExecutionConfig(
                provider_id="question-continuity",
                model_version="gpt-5.6-sol",
                prompt_version=STATE_ONLY_PROMPT_VERSION,
                protocol_version=STATE_ONLY_PROTOCOL_VERSION,
                bootstrap_max_characters=100_000,
                max_actions_per_finalization=64,
                max_search_rounds=1,
                search_max_characters=100_000,
            ),
        )
        outcome = loop.run(request)
        result = dict(
            step=ordinal,
            sources=ids,
            outcome=outcome.model_dump(mode="json"),
            state=state_snapshot(connect, tenant),
        )
        write(output / f"step-{ordinal:02}.json", result)
        results.append(result)
        print(
            json.dumps(
                dict(
                    step=ordinal,
                    disposition=outcome.disposition,
                    error=outcome.error_code,
                    entries=len(result["state"]),
                )
            ),
            flush=True,
        )
        if outcome.disposition not in {
            SemanticDisposition.COMPLETED_WITH_WRITES,
            SemanticDisposition.COMPLETED_NO_CHANGE,
            SemanticDisposition.COMPLETED_WITH_INVESTIGATIONS,
        }:
            raise RuntimeError(f"Mandatory transition failed: {outcome.error_code}")
        replay = loop.run(request)
        if not replay.replayed:
            raise RuntimeError("Trajectory replay did not reuse its terminal receipt")
        write(output / f"replay-{ordinal:02}.json", replay.model_dump(mode="json"))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", default="central")
    parser.add_argument("--benchmark", type=Path, default=BENCHMARK)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--max-calls", type=int, default=16)
    args = parser.parse_args()
    rows, scenario = load_scenario(args.scenario, args.benchmark)
    if not args.authorize_live:
        print(json.dumps(dict(scenario=scenario, records=len(rows), model_calls=0)))
        return
    if args.max_calls < 1:
        parser.error("A positive physical call cap is required")
    args.output.mkdir(parents=True, exist_ok=False)
    database = "fyralis_question_continuity_" + uuid.uuid4().hex[:12]
    tenant = TenantId(args.output.name)
    transport = RecordingTransport(args.output, limit=args.max_calls)
    provider = CodexCliProvider(
        CodexCliConfig(model="gpt-5.6-sol", reasoning_effort="medium", timeout_seconds=300),
        runner=transport,
    )
    runtime_module = Path(__import__("fyralis.semantic_loop.prompts", fromlist=["x"]).__file__)
    runtime_root = runtime_module.parents[2]
    runtime_hashes = {
        str(p.relative_to(runtime_root)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(runtime_root.rglob("*"))
        if p.is_file() and p.suffix in {".py", ".md", ".json"}
    }
    write(
        args.output / "frozen.json",
        dict(
            database=database,
            tenant=str(tenant),
            scenario=args.scenario,
            prompt=STATE_ONLY_PROMPT_VERSION,
            protocol=STATE_ONLY_PROTOCOL_VERSION,
            max_calls=args.max_calls,
            source_manifest=json.loads((args.benchmark / "manifest.json").read_text()),
            runtime_module=str(runtime_module),
            runtime_hashes=runtime_hashes,
            runner_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        ),
    )
    (args.output / "runner.py").write_bytes(Path(__file__).read_bytes())
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))

    def connect():
        return psycopg.connect("postgresql:///" + database)

    with connect() as connection:
        apply_migrations(connection)
    try:
        binding_path = args.benchmark / "bindings.json"
        run_trajectory(
            connect,
            provider,
            rows,
            scenario,
            tenant=tenant,
            output=args.output,
            extra_bindings=json.loads(binding_path.read_text()) if binding_path.exists() else (),
        )
    except Exception as error:
        write(
            args.output / "result.json",
            dict(completed=False, error=repr(error), calls=transport.calls),
        )
        raise
    write(args.output / "result.json", dict(completed=True, calls=transport.calls))


if __name__ == "__main__":
    main()
