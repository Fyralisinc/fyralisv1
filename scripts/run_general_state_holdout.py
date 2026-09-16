"""One frozen two-arm, twenty-trigger State assay; no Learning or automatic reruns."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import traceback
import uuid
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import psycopg
from psycopg import sql

from fyralis.evidence import Evidence, EvidenceLedger
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId, TenantId
from fyralis.objects import ObjectKind, ObjectRegistry, RegisterObjectRequest
from fyralis.providers import BudgetedModelAdapter, CodexCliConfig, CodexCliProvider
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import (
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    RunCapability,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticLoop,
    SemanticRunRequest,
    SemanticTurnRequest,
    SemanticTurnResponse,
    StateEntryAdd,
    TrustedAdmission,
    UpdateObjectStateCall,
    prompts,
)
from fyralis_evaluation.companyyear_bundle import (
    append_model_call_record,
    dump_postgres_database,
    export_tenant_state,
    file_digest,
    json_digest,
    model_call_summary,
    write_immutable_json,
)
from scripts import run_state_only_normal_live_canary as base
from scripts.run_assimilation_only_pilot_200 import _RecordedProvider

KIND = "general-state-holdout-v1"
ARMS = ("baseline", "generic")
CALL_CAP = 3
TRIGGER_COUNT = 20


def _save(path: Path, value: Any) -> None:
    write_immutable_json(path, value, json_digest(value))


def _load_core(root: Path, arm: str, freeze: dict[str, Any]) -> str:
    path = root / freeze[f"{arm}_module"]
    if file_digest(path) != freeze[f"{arm}_sha256"]:
        raise ValueError(f"{arm} prompt changed after freeze")
    spec = importlib.util.spec_from_file_location(f"holdout_{arm}", path)
    if spec is None or spec.loader is None:
        raise ValueError("cannot load frozen prompt module")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return str(module._STATE_ONLY_ASSIMILATION_CORE.rstrip())


def _arm_request(request: SemanticTurnRequest, core: str) -> SemanticTurnRequest:
    """Replace only the frozen core, leaving runtime Search and repair instructions intact."""
    current = prompts._STATE_ONLY_ASSIMILATION_CORE.rstrip()
    if not request.instructions.startswith(current):
        raise ValueError("expected current State-only instruction prefix")
    return request.model_copy(update={"instructions": core + request.instructions[len(current) :]})


class _InstructionArm:
    """Evaluation-only substitution, outside the cap/recorder so actual requests are measured."""

    def __init__(self, adapter: BudgetedModelAdapter, core: str, path: Path) -> None:
        self.adapter = adapter
        self.core = core
        self.path = path

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        submitted = _arm_request(request, self.core)
        base._append_jsonl(
            self.path,
            {
                "runtime_request_digest": json_digest(request.model_dump(mode="json")),
                "submitted_request_digest": json_digest(submitted.model_dump(mode="json")),
                "runtime_contract": prompts.STATE_ONLY_PROMPT_VERSION,
                "substituted_core_sha256": hashlib.sha256(self.core.encode()).hexdigest(),
            },
        )
        return self.adapter.deliberate(submitted)


def _config() -> SemanticExecutionConfig:
    return SemanticExecutionConfig(
        provider_id="codex-cli-general-state-holdout",
        model_version="gpt-5.6-sol",
        prompt_version=prompts.STATE_ONLY_PROMPT_VERSION,
        protocol_version=prompts.STATE_ONLY_PROTOCOL_VERSION,
        max_search_rounds=1,
        max_questions_per_search=1,
        max_protocol_corrections=1,
        max_semantic_repairs=1,
        max_actions_per_finalization=24,
        max_new_investigations_per_run=0,
        max_activated_investigations_per_run=0,
    )


def _seed_response(
    turn: SemanticTurnRequest,
    owner: str,
    entries: list[dict[str, str]],
) -> SemanticTurnResponse:
    target = next(item for item in turn.context.resolved_objects if item.canonical_name == owner)
    return SemanticTurnResponse(
        calls=(
            UpdateObjectStateCall(
                object=target.handle,
                add=tuple(
                    StateEntryAdd(
                        dimension=entry["dimension"],
                        statement=entry["statement"],
                        basis_evidence_handles=turn.context.trigger.evidence_handles,
                    )
                    for entry in entries
                ),
            ),
        )
    )


def _prepare(database_url: str, fixture: dict[str, Any], run_dir: Path) -> SemanticRunRequest:
    cases = fixture["cases"]
    if len(cases) != TRIGGER_COUNT or len({case["object"] for case in cases}) != TRIGGER_COUNT:
        raise ValueError("holdout requires exactly twenty distinct Objects/triggers")
    connect = base._connect_factory(database_url)
    tenant = TenantId(KIND)
    clock = FrozenClock(base.FROZEN_AT)
    viewer = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId(KIND),
        compartments=frozenset(),
        policy_version=1,
    )
    ledger = EvidenceLedger(connect, clock=clock)
    registry = ObjectRegistry(connect, ledger, clock=clock)
    retrieval = PostgresRetrieval(connect)
    store = PostgresObjectLocalStateStore(connect, clock=clock)
    journal = PostgresRunJournal(connect, clock=clock)
    config = _config()
    objects = {
        case["object"]: registry.register(
            RegisterObjectRequest(
                tenant_id=tenant,
                kind=ObjectKind.OTHER,
                canonical_name=case["object"],
            ),
            f"{KIND}-{case['object']}",
        ).object
        for case in cases
    }

    def commit(record: dict[str, Any], owner: str) -> Evidence:
        evidence = base._commit_evidence(
            ledger,
            tenant,
            record["source"],
            record["item"],
            record["content"],
            attributes=(("native_signal_type", record["signal_type"]),),
        )
        base._bind(registry, evidence, (objects[owner],), viewer)
        return evidence

    for case in cases:
        if "seed" not in case:
            continue
        evidence = commit(case["seed"], case["object"])

        def seed_model(
            turn: SemanticTurnRequest,
            seed_entries: list[dict[str, str]] = case["seed"]["entries"],
            owner: str = case["object"],
        ) -> SemanticTurnResponse:
            return _seed_response(turn, owner, seed_entries)

        seed_request = base._state_only_request(
            retrieval,
            viewer,
            f"{KIND}-seed-{case['object']}",
            (evidence,),
            config,
        )
        outcome = SemanticLoop(
            SimpleNamespace(deliberate=seed_model),
            retrieval,
            retrieval,
            TrustedAdmission(ledger, registry),
            None,
            journal,
            object_state_store=store,
        ).run(seed_request)
        if outcome.disposition != SemanticDisposition.COMPLETED_WITH_WRITES:
            raise RuntimeError(f"scripted seed failed: {case['object']}: {outcome}")
    triggers = tuple(commit(case["trigger"], case["object"]) for case in cases)
    request = base._state_only_request(
        retrieval,
        viewer,
        f"{KIND}-width-20",
        triggers,
        config,
    ).model_copy(
        update={
            "capabilities": frozenset({RunCapability.OBJECT_STATE, RunCapability.SEARCH}),
        }
    )
    _save(run_dir / "runtime-request.json", request.model_dump(mode="json"))
    _save(run_dir / "state-before.json", base._state_metrics(connect, tenant))
    return request


def _clone(source_database: str) -> tuple[str, str]:
    name = f"fyralis_state_holdout_{uuid.uuid4().hex[:12]}"
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(
            sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(
                sql.Identifier(name),
                sql.Identifier(source_database),
            )
        )
    return name, f"postgresql:///{name}"


def _preserve(database_url: str, run_dir: Path) -> dict[str, Any]:
    connect = base._connect_factory(database_url)
    _save(run_dir / "state-after.json", base._state_metrics(connect, TenantId(KIND)))
    export = export_tenant_state(connect, TenantId(KIND), run_dir / "tenant-state.jsonl.gz")
    dump = dump_postgres_database(database_url, run_dir / "database.dump")
    return {"export": export.model_dump(mode="json"), "dump": dump.model_dump(mode="json")}


def _run_arm(
    arm: str,
    core: str,
    source_database: str,
    request: SemanticRunRequest,
    run_dir: Path,
) -> dict[str, Any]:
    run_dir.mkdir()
    started = datetime.now(UTC)
    adapter = BudgetedModelAdapter(
        _RecordedProvider(
            CodexCliProvider(
                CodexCliConfig(
                    model="gpt-5.6-sol",
                    reasoning_effort="medium",
                    timeout_seconds=480,
                ),
                diagnostic_sink=lambda event: base._append_jsonl(
                    run_dir / "provider-progress.jsonl",
                    event,
                ),
            ),
            run_dir / "model-responses.jsonl",
        ),
        physical_call_limit=CALL_CAP,
        rendered_prompt_character_limit=100_000,
        record_sink=lambda record: append_model_call_record(run_dir / "model-calls.jsonl", record),
    )
    result: dict[str, Any] = {"arm": arm, "operational_pass": False}
    database_url = None
    try:
        database, database_url = _clone(source_database)
        result["database"] = database
        connect = base._connect_factory(database_url)
        before = base._state_metrics(connect, request.tenant_id)
        _save(run_dir / "state-before.json", before)
        clock = FrozenClock(base.FROZEN_AT)
        ledger = EvidenceLedger(connect, clock=clock)
        registry = ObjectRegistry(connect, ledger, clock=clock)
        retrieval = PostgresRetrieval(connect)
        print(
            json.dumps(
                {
                    "stage": "live",
                    "arm": arm,
                    "database": database,
                    "run_dir": str(run_dir),
                    "call_cap": CALL_CAP,
                }
            ),
            flush=True,
        )
        outcome = SemanticLoop(
            _InstructionArm(adapter, core, run_dir / "request-mapping.jsonl"),
            retrieval,
            retrieval,
            TrustedAdmission(ledger, registry),
            None,
            PostgresRunJournal(connect, clock=clock),
            object_state_store=PostgresObjectLocalStateStore(connect, clock=clock),
        ).run(request)
        after = base._state_metrics(connect, request.tenant_id)
        result.update(
            outcome=outcome.model_dump(mode="json"),
            operational_pass=(
                outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
                and after["propositions"] == after["memory_commits"] == after["investigations"] == 0
                and 0 < len(adapter.records) <= CALL_CAP
            ),
        )
    except Exception as error:
        result.update(
            error_type=type(error).__name__, error=str(error), traceback=traceback.format_exc()
        )
    finally:
        if database_url is not None:
            try:
                result["artifacts"] = _preserve(database_url, run_dir)
            except Exception as error:
                result.update(operational_pass=False, preservation_error=str(error))
        result.update(
            started_at=started.isoformat(),
            finished_at=datetime.now(UTC).isoformat(),
            physical_calls=len(adapter.records),
            physical_call_cap=CALL_CAP,
            model_calls=model_call_summary(adapter.records),
            database_retained=True,
            semantic_quality="Requires separate review against frozen private expectations.",
        )
        _save(run_dir / "receipt.json", result)
    print(
        json.dumps(
            {
                key: result.get(key)
                for key in (
                    "arm",
                    "operational_pass",
                    "physical_calls",
                    "error",
                )
            }
        ),
        flush=True,
    )
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authorize-live", action="store_true", required=True)
    parser.add_argument("--frozen-root", type=Path, required=True)
    args = parser.parse_args()
    root = args.frozen_root.resolve()
    freeze = json.loads((root / "prompt-freeze.json").read_text())
    if file_digest(Path(prompts.__file__)) != freeze["generic_sha256"]:
        raise ValueError("runtime prompt differs from pre-case freeze")
    cores = {arm: _load_core(root, arm, freeze) for arm in ARMS}
    fixture = json.loads((root / "fixture.json").read_text())
    # The live runner never reads private meaning expectations, only seals their file digest.
    hashes = {
        name: file_digest(root / name)
        for name in (
            "prompt-freeze.json",
            "fixture.json",
            "private-expectations.json",
            "baseline-prompts.py",
            "generic-prompts.py",
        )
    }
    runtime = base._runtime_manifest()
    if runtime["git_dirty"]:
        raise RuntimeError("live holdout requires a clean detached source snapshot")
    run_dir = root / "comparison-live-v1"
    run_dir.mkdir(exist_ok=False)  # One execution; never overwrite or automatically rerun.
    _save(
        run_dir / "manifest.json",
        {
            "kind": KIND,
            "runtime": runtime,
            "runner_sha256": file_digest(Path(__file__)),
            "frozen_hashes": hashes,
            "started_at": datetime.now(UTC).isoformat(),
            "arms": ARMS,
            "total_call_cap": len(ARMS) * CALL_CAP,
            "prior_setup_failure": "comparison-v1/receipt.json; zero provider calls, neither arm "
            "started. Corrected scripted owner selection only; frozen "
            "prompts/fixture/gold unchanged.",
            "boundary": "Same current runtime and cloned initial database; only submitted core "
            "instructions differ. Runtime journals retain v47 identity; "
            "request-mapping.jsonl records "
            "the actual substituted provider request. Exact binding, scripted historical State, "
            "one width-20 semantic scope per arm, not workflow/full-E2E/generalization proof.",
        },
    )
    result: dict[str, Any] = {"operational_pass": False, "arms": []}
    try:
        source_database, source_url = base._create_database()
        result["fixture_database"] = source_database
        request = _prepare(source_url, fixture, run_dir)
        result["fixture_artifacts"] = _preserve(source_url, run_dir)
        for arm in ARMS:
            result["arms"].append(
                _run_arm(
                    arm,
                    cores[arm],
                    source_database,
                    request,
                    run_dir / arm,
                )
            )
        result["operational_pass"] = all(arm["operational_pass"] for arm in result["arms"])
    except Exception as error:
        result.update(
            error_type=type(error).__name__, error=str(error), traceback=traceback.format_exc()
        )
    result["frozen_files_unchanged"] = all(
        file_digest(root / name) == sha for name, sha in hashes.items()
    )
    result["operational_pass"] &= result["frozen_files_unchanged"]
    result["physical_calls"] = sum(arm["physical_calls"] for arm in result["arms"])
    result["semantic_quality"] = "Pending manual review; no automatic semantic pass."
    _save(run_dir / "receipt.json", result)
    print(
        json.dumps(
            {
                "run_dir": str(run_dir),
                "operational_pass": result["operational_pass"],
                "physical_calls": result["physical_calls"],
                "error": result.get("error"),
            }
        ),
        flush=True,
    )
    return 0 if result["operational_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
