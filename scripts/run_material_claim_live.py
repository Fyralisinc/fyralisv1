"""Bounded claim-fidelity assay; operational checks are not semantic qualification."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import traceback
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fyralis.app.companyyear_bundle import (
    append_model_call_record,
    dump_postgres_database,
    export_tenant_state,
    file_digest,
    json_digest,
    model_call_summary,
    write_immutable_json,
)
from fyralis.evaluation import EvaluationOnlyModelAdapter
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId, TenantId
from fyralis.objects import ObjectKind, ObjectRegistry, RegisterObjectRequest
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import (
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticLoop,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryEpistemicForm,
    TrustedAdmission,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.prompts import STATE_ONLY_PROMPT_VERSION, STATE_ONLY_PROTOCOL_VERSION
from scripts import run_state_only_normal_live_canary as base

KIND = "material-claim-fidelity-v2"
CALL_CAP = 6
FIXTURE = Path(__file__).resolve().parents[1] / "benchmarks/material_claim_v2/input.json"
REVIEW_SPEC = FIXTURE.with_name("review.json")
MANIFEST = FIXTURE.with_name("manifest.json")


def _save(path: Path, value: Any) -> None:
    write_immutable_json(path, value, json_digest(value))


def _execute_arm(
    database_url: str,
    adapter: EvaluationOnlyModelAdapter,
    fixture: dict[str, Any],
    arm: str,
    run_dir: Path,
) -> dict[str, Any]:
    connect = base._connect_factory(database_url)
    kind = fixture["kind"]
    tenant = TenantId(f"{kind}-{arm}")
    clock = FrozenClock(base.FROZEN_AT)
    viewer = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId(kind),
        compartments=frozenset(),
        policy_version=1,
    )
    ledger = EvidenceLedger(connect, clock=clock)
    registry = ObjectRegistry(connect, ledger, clock=clock)
    retrieval = PostgresRetrieval(connect)
    store = PostgresObjectLocalStateStore(connect, clock=clock)
    journal = PostgresRunJournal(connect, clock=clock)
    cases = fixture["cases"]
    names = {case["object"] for case in cases}
    for case in cases:
        names.update(case.get("objects", ()))
        names.update(re.findall(r"(?:Project|Customer|Vendor) [A-F0-9]{6}\b", case["content"]))
    objects = {
        name: registry.register(
            RegisterObjectRequest(
                tenant_id=tenant,
                kind=ObjectKind.OTHER,
                canonical_name=name,
            ),
            f"{kind}-{name}",
        ).object
        for name in sorted(names)
    }
    config = SemanticExecutionConfig(
        provider_id="codex-cli-material-claim",
        model_version="gpt-5.6-sol",
        prompt_version=STATE_ONLY_PROMPT_VERSION,
        protocol_version=STATE_ONLY_PROTOCOL_VERSION,
        max_search_rounds=0,
        max_protocol_corrections=1,
        max_semantic_repairs=1,
        max_actions_per_finalization=20,
        max_new_investigations_per_run=0,
        max_activated_investigations_per_run=0,
    )

    evidence_by_record: dict[str, str] = {}

    def commit(case: dict[str, Any], suffix: str, content: str) -> Any:
        # Evaluation labels must not reveal which records we expect the model to retain.
        source = "source-" + hashlib.sha256(case["source"].encode()).hexdigest()[:20]
        item = "record-" + hashlib.sha256(case["id"].encode()).hexdigest()[:20]
        evidence = base._commit_evidence(
            ledger,
            tenant,
            source,
            item + suffix,
            content,
            attributes=(("native_signal_type", case["signal_type"]),),
        )
        bound = tuple(obj for name, obj in objects.items() if name in content)
        base._bind(registry, evidence, bound, viewer)
        evidence_by_record[case["id"] + suffix] = str(evidence.evidence_id)
        return evidence

    if arm == "warm":
        for case in cases:
            if "seed" not in case:
                continue
            evidence = commit(case, "-seed", case["seed"].get("content", case["content"]))
            seed_request = base._state_only_request(
                retrieval,
                viewer,
                f"{kind}-seed-{case['id']}",
                (evidence,),
                config,
            )

            def seed_model(turn: Any, case: dict[str, Any] = case) -> Any:
                target = next(
                    obj
                    for obj in turn.context.resolved_objects
                    if obj.canonical_name == case["object"]
                )
                return SemanticTurnResponse(
                    calls=(
                        UpdateObjectStateCall(
                            object=target.handle,
                            add=(
                                StateEntryAdd(
                                    dimension=case["seed"]["dimension"],
                                    statement=case["seed"]["statement"],
                                    epistemic_form=StateEntryEpistemicForm.ATTRIBUTED_REPORT,
                                    basis_evidence_handles=turn.context.trigger.evidence_handles,
                                ),
                            ),
                        ),
                    )
                )

            seed_outcome = SemanticLoop(
                SimpleNamespace(deliberate=seed_model),
                retrieval,
                retrieval,
                TrustedAdmission(ledger, registry),
                None,
                journal,
                object_state_store=store,
            ).run(seed_request)
            if seed_outcome.disposition != SemanticDisposition.COMPLETED_WITH_WRITES:
                raise RuntimeError(f"seed failed: {case['id']}: {seed_outcome}")
    before = base._state_metrics(connect, tenant)
    evidence = tuple(commit(case, "-trigger", case["content"]) for case in cases)
    request = base._state_only_request(
        retrieval,
        viewer,
        f"{kind}-{arm}-width-20",
        evidence,
        config,
    )
    # Private expected outcomes and seed definitions are never supplied as instructions.
    _save(run_dir / f"{arm}-request.json", request.model_dump(mode="json"))
    loop = SemanticLoop(
        adapter,
        retrieval,
        retrieval,
        TrustedAdmission(ledger, registry),
        None,
        journal,
        object_state_store=store,
    )
    calls_before = len(adapter.records)
    outcome = loop.run(request)
    after = base._state_metrics(connect, tenant)
    checks = {
        "twenty_triggers": len(evidence) == 20,
        "completed": outcome.disposition
        in {
            SemanticDisposition.COMPLETED_WITH_WRITES,
            SemanticDisposition.COMPLETED_NO_CHANGE,
        },
        "no_learning": after["propositions"]
        == after["memory_commits"]
        == after["investigations"]
        == 0,
    }
    if checks["completed"]:
        count = len(adapter.records)
        replay = loop.run(request)
        checks["replay_zero_calls_unchanged_state"] = (
            replay.replayed
            and len(adapter.records) == count
            and base._state_metrics(connect, tenant) == after
        )
    export = export_tenant_state(connect, tenant, run_dir / f"{arm}-tenant-state.jsonl.gz")
    result = {
        "arm": arm,
        "checks": checks,
        "operational_pass": all(checks.values()),
        "semantic_pass": None,
        "semantic_review": "Pending separate review of every question, claim and omission.",
        "evidence_by_record": evidence_by_record,
        "physical_calls": len(adapter.records) - calls_before,
        "outcome": outcome.model_dump(mode="json"),
        "before": before,
        "after": after,
        "export": export.model_dump(mode="json"),
    }
    _save(run_dir / f"{arm}-result.json", result)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authorize-live", action="store_true", required=True)
    parser.add_argument("--run-root", type=Path, required=True)
    parser.add_argument("--call-limit", type=int, choices=range(1, CALL_CAP + 1), default=CALL_CAP)
    args = parser.parse_args()
    runtime = base._runtime_manifest()
    if runtime["git_dirty"]:
        raise RuntimeError("qualification requires clean committed source")
    fixture = json.loads(FIXTURE.read_text())
    if len(fixture["cases"]) != 20:
        raise ValueError("frozen fixture must contain twenty triggers")
    frozen_files = _verify_freeze()
    started = datetime.now(UTC)
    run_dir = args.run_root / ("live-" + started.strftime("%Y%m%dT%H%M%SZ"))
    run_dir.mkdir(parents=True, exist_ok=False)
    _save(
        run_dir / "freeze.json",
        {
            "fixture": fixture,
            "fixture_sha256": file_digest(FIXTURE),
            "runtime": runtime,
            "runner_sha256": file_digest(Path(__file__)),
            "frozen_files": frozen_files,
            "physical_call_cap": args.call_limit,
        },
    )
    # Review criteria are preserved as a separate artifact, never passed to _execute_arm.
    _save(run_dir / "review-spec.json", json.loads(REVIEW_SPEC.read_text()))
    adapter = EvaluationOnlyModelAdapter(
        base._ResponseRecorder(
            CodexCliProvider(
                CodexCliConfig(
                    model="gpt-5.6-sol",
                    reasoning_effort="medium",
                    timeout_seconds=240,
                ),
                diagnostic_sink=lambda event: base._append_jsonl(
                    run_dir / "provider-progress.jsonl",
                    event,
                ),
            ),
            run_dir / "model-responses.jsonl",
        ),
        physical_call_limit=args.call_limit,
        rendered_prompt_character_limit=100_000,
        record_sink=lambda record: append_model_call_record(run_dir / "model-calls.jsonl", record),
    )
    result: dict[str, Any] = {"kind": KIND, "arms": []}
    database = None
    try:
        database, url = base._create_database()
        for arm in ("cold", "warm"):
            print(
                json.dumps(
                    {
                        "stage": arm,
                        "run_dir": str(run_dir),
                        "database": database,
                        "physical_call_cap": args.call_limit,
                    }
                ),
                flush=True,
            )
            result["arms"].append(_execute_arm(url, adapter, fixture, arm, run_dir))
            if not result["arms"][-1]["operational_pass"]:
                break
    except Exception as error:
        result.update(
            error=str(error), error_type=type(error).__name__, traceback=traceback.format_exc()
        )
    finally:
        if database is not None:
            try:
                dump = dump_postgres_database(
                    f"postgresql:///{database}",
                    run_dir / "database.dump",
                )
                result["database_dump"] = dump.model_dump(mode="json")
            except Exception as error:
                result["preservation_error"] = str(error)
        result.update(
            database=database,
            database_retained=True,
            runtime=runtime,
            started_at=started.isoformat(),
            finished_at=datetime.now(UTC).isoformat(),
            physical_calls=len(adapter.records),
            physical_call_cap=args.call_limit,
            model_calls=model_call_summary(adapter.records),
            operational_pass=len(result["arms"]) == 2
            and all(arm["operational_pass"] for arm in result["arms"])
            and "error" not in result
            and "preservation_error" not in result,
            semantic_pass=None,
            semantic_review="Pending independent review against review-spec.json.",
            proof_boundary=fixture["proof_boundary"],
        )
        _save(run_dir / "receipt.json", result)
    print(
        json.dumps(
            {
                key: result.get(key)
                for key in (
                    "operational_pass",
                    "semantic_pass",
                    "physical_calls",
                    "error",
                    "preservation_error",
                )
            }
        ),
        flush=True,
    )
    return 0 if result["operational_pass"] else 1


def _verify_freeze() -> dict[str, str]:
    """Fail before creating a run/database/provider if the qualification policy or data drifted."""
    root = Path(__file__).resolve().parents[1]
    frozen: dict[str, str] = json.loads(MANIFEST.read_text())["sha256"]
    for name, digest in frozen.items():
        if file_digest(root / name) != digest:
            raise ValueError(f"qualification freeze changed: {name}")
    return frozen


if __name__ == "__main__":
    raise SystemExit(main())
