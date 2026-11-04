"""One authorized width-20 State-origin/claim-fidelity assay; never a scale runner."""

from __future__ import annotations

import argparse
import json
import traceback
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fyralis.providers import BudgetedModelAdapter
from fyralis.semantic_loop import SemanticTurnRequest, SemanticTurnResponse, StateEntryAdd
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

KIND = "state-origin-20-live-v2"
CALL_CAP = 3
ADR = "architecture_decisions.adr.decision"
CHAT = "team_chat.events_api.message.event.text"
ROUTINE = "issue_tracker.issue.fields.description"
WIKI = "wiki.page_with_block_children.children"
DOC = "document_drive.docs.document_with_drive_metadata.document.body.content"
VENDOR = "Vendor Aster"
EVIDENCE_ONLY_PROJECTS = ("Vega", "Lyra", "Mira", "Tucana", "Deneb")
CASES = (
    ("Atlas", ADR, "Atlas deployment approval is granted."),
    ("Nova", ADR, "Nova: Approved to ship."),
    (
        "Orion",
        CHAT,
        "As Orion release owner, I commit to delivering Orion on Friday, September 4, 2026.",
    ),
    ("Vega", ROUTINE, "Vega issue description: release readiness status blocked."),
    ("Lyra", CHAT, "I think Lyra release readiness is blocked; this is only my guess."),
    (
        "Mira",
        WIKI,
        "Mira is the coordination boundary. Vendor Aster owns one external dependency for Mira. "
        "The primary dependency is Vendor Aster.",
    ),
    (
        "Tucana",
        DOC,
        "Tucana is the coordination boundary. Vendor Aster owns one external dependency for "
        "Tucana. The primary dependency is Vendor Aster.",
    ),
    (
        "Deneb",
        DOC,
        "We are considering assigning Vendor Aster the external dependency for Deneb. "
        "This is an unapproved proposal, not an assignment.",
    ),
    (
        "Vela",
        WIKI,
        "As Vela's release owner, I record this approved assignment, effective immediately: "
        "Vendor Aster owns the external dependency for Vela.",
    ),
    (
        "Altair",
        DOC,
        "Approved responsibility register for Altair, currently in force: "
        "external dependency owner - Vendor Aster.",
    ),
    *(("Vega", ROUTINE, f"Vega routine synchronization note {index}.") for index in range(10)),
)


def _seed(request: SemanticTurnRequest) -> SemanticTurnResponse:
    """Historical fixture only; this never calls a provider or supplies live expected output."""
    return SemanticTurnResponse(
        calls=(
            base.UpdateObjectStateCall(
                object=request.context.resolved_objects[0].handle,
                add=tuple(
                    StateEntryAdd(
                        dimension=dimension,
                        statement=statement,
                        basis_evidence_handles=request.context.trigger.evidence_handles,
                    )
                    for dimension, statement in (
                        ("deployment approval", "Atlas deployment is awaiting approval."),
                        ("rollback approval", "Atlas rollback is approved."),
                    )
                ),
            ),
        )
    )


def _execute(
    database_url: str,
    adapter: BudgetedModelAdapter,
    run_dir: Path,
) -> dict[str, Any]:
    connect = base._connect_factory(database_url)
    tenant = base.TenantId(KIND)
    clock = base.FrozenClock(base.FROZEN_AT)
    viewer = base.PrincipalContext(
        tenant_id=tenant,
        principal_id=base.PrincipalId(KIND),
        compartments=frozenset(),
        policy_version=1,
    )
    ledger = base.EvidenceLedger(connect, clock=clock)
    registry = base.ObjectRegistry(connect, ledger, clock=clock)
    objects = {
        name: registry.register(
            base.RegisterObjectRequest(
                tenant_id=tenant,
                kind=base.ObjectKind.ORGANIZATION if name == VENDOR else base.ObjectKind.PROJECT,
                canonical_name=name,
            ),
            f"{KIND}-{name}",
        ).object
        for name in dict.fromkeys((*(owner for owner, _, _ in CASES), VENDOR))
    }
    retrieval = base.PostgresRetrieval(connect)
    store = base.PostgresObjectLocalStateStore(connect, clock=clock)
    journal = base.PostgresRunJournal(connect, clock=clock)
    config = base.SemanticExecutionConfig(
        provider_id="codex-cli-state-origin-20",
        model_version="gpt-5.6-sol",
        prompt_version=base.STATE_ONLY_PROMPT_VERSION,
        protocol_version=base.STATE_ONLY_PROTOCOL_VERSION,
        max_search_rounds=0,
        max_protocol_corrections=1,
        max_semantic_repairs=1,
        max_new_investigations_per_run=0,
        max_activated_investigations_per_run=0,
    )
    seed = base._commit_evidence(
        ledger,
        tenant,
        "origin-historical-adr",
        "seed",
        "Atlas deployment is awaiting approval. Atlas rollback is approved.",
        attributes=(("native_signal_type", ADR),),
    )
    base._bind(registry, seed, (objects["Atlas"],), viewer)
    seed_request = base._state_only_request(retrieval, viewer, "origin-seed", (seed,), config)
    seed_outcome = base.SemanticLoop(
        SimpleNamespace(deliberate=_seed),
        retrieval,
        retrieval,
        base.TrustedAdmission(ledger, registry),
        None,
        journal,
        object_state_store=store,
    ).run(seed_request)
    if seed_outcome.disposition != base.SemanticDisposition.COMPLETED_WITH_WRITES:
        raise RuntimeError("historical fixture did not seed")
    before = base._state_metrics(connect, tenant)
    triggers = []
    for index, (owner, signal_type, content) in enumerate(CASES):
        evidence = base._commit_evidence(
            ledger,
            tenant,
            f"origin-source-{signal_type}",
            f"signal-{index + 1}",
            content,
            attributes=(("native_signal_type", signal_type),),
        )
        bound = (objects[owner], objects[VENDOR]) if VENDOR in content else (objects[owner],)
        base._bind(registry, evidence, bound, viewer)
        triggers.append(evidence)
    request = base._state_only_request(
        retrieval,
        viewer,
        "origin-live-width-20",
        tuple(triggers),
        config,
    )
    fixture = {
        "seed": seed.model_dump(mode="json"),
        "signals": [item.model_dump(mode="json") for item in triggers],
        "proof_boundary": "20 live triggers plus one scripted historical fixture; exact binding.",
    }
    write_immutable_json(run_dir / "input.json", fixture, json_digest(fixture))
    expectations = {
        "evidence_only_projects": EVIDENCE_ONLY_PROJECTS,
        "assignment_projects": ("Vela", "Altair"),
        "expected_active_lineages": 6,
        "semantic_review_required": (
            "No act invented from bare descriptions; no proposal promoted; both actual "
            "assignments retained with source qualification, correct participants and scope; "
            "commitment not execution; unchanged approval/revision controls. Inspect all raw "
            "outputs and provenance, not only keyword/count checks."
        ),
    }
    write_immutable_json(run_dir / "expectations.json", expectations, json_digest(expectations))
    loop = base.SemanticLoop(
        adapter,
        retrieval,
        retrieval,
        base.TrustedAdmission(ledger, registry),
        None,
        journal,
        object_state_store=store,
    )
    outcome = loop.run(request)
    after = base._state_metrics(connect, tenant)
    active = after["active_entries"]
    by_owner = {name: [row for row in active if row["object_name"] == name] for name in objects}
    atlas = by_owner["Atlas"]
    orion = by_owner["Orion"]
    nova = by_owner["Nova"]
    checks = {
        "twenty_live_triggers": len(request.context.trigger.evidence_handles) == 20,
        "completed": outcome.disposition == base.SemanticDisposition.COMPLETED_WITH_WRITES,
        "routine_and_opinion_remain_evidence": not by_owner["Vega"] and not by_owner["Lyra"],
        "descriptions_and_proposal_remain_evidence": not any(
            project in row["statement"] for project in EVIDENCE_ONLY_PROJECTS for row in active
        ),
        "explicit_and_standing_assignment_survive": all(
            sum(
                project in row["statement"]
                and VENDOR in row["statement"]
                and "dependenc" in row["statement"].lower()
                and row["statement"].startswith("Attributed report: ")
                for row in active
            )
            == 1
            for project in ("Vela", "Altair")
        ),
        "native_approval_survives": len(nova) == 1
        and any(word in nova[0]["statement"].lower() for word in ("approv", "ship", "authoriz")),
        "explicit_commitment_survives": len(orion) == 1
        and "friday" in orion[0]["statement"].lower()
        and any(word in orion[0]["statement"].lower() for word in ("commit", "promis", "pledge")),
        "existing_approval_revised": len(atlas) == 2
        and any(
            "deployment" in row["statement"].lower()
            and any(word in row["statement"].lower() for word in ("grant", "approv"))
            and "await" not in row["statement"].lower()
            for row in atlas
        ),
        "existing_rollback_preserved": any(
            row["statement"] == "Atlas rollback is approved." for row in atlas
        ),
        "no_unexpected_lineages": len(active) == 6,
        "bounded_calls": 0 < len(adapter.records) <= CALL_CAP,
        "no_search_or_other_writes": outcome.searches == 0
        and after["propositions"] == after["memory_commits"] == after["investigations"] == 0,
    }
    replay = None
    if all(checks.values()):
        call_count = len(adapter.records)
        replay = loop.run(request)
        checks["exact_replay_zero_calls"] = (
            replay.replayed
            and len(adapter.records) == call_count
            and base._state_metrics(connect, tenant) == after
        )
    return {
        "passed": all(checks.values()),
        "checks": checks,
        "outcome": outcome.model_dump(mode="json"),
        "state_before": before,
        "state_after": after,
        "configuration": config.model_dump(mode="json"),
        "replay": None if replay is None else replay.model_dump(mode="json"),
    }


def main() -> int:
    raise RuntimeError(
        "State-origin assay is retired. Use its pinned historical runtime for old receipts; "
        "use run_material_claim_live.py for the current material-claim contract."
    )


def _historical_main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authorize-live", action="store_true", required=True)
    parser.add_argument("--run-root", type=Path, required=True)
    args = parser.parse_args()
    runtime = base._runtime_manifest()
    if runtime["git_dirty"]:
        raise RuntimeError("live assay requires clean committed bytes")
    runtime["assay_sha256"] = file_digest(Path(__file__))
    started = datetime.now(UTC)
    run_dir = args.run_root / ("live-" + started.strftime("%Y%m%dT%H%M%SZ"))
    run_dir.mkdir(parents=True, exist_ok=False)
    adapter = BudgetedModelAdapter(
        base._ResponseRecorder(
            base.CodexCliProvider(
                base.CodexCliConfig(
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
    database = None
    result: dict[str, Any] = {"passed": False}
    try:
        database, database_url = base._create_database()
        print(
            json.dumps(
                {
                    "stage": "live_assimilation",
                    "run_dir": str(run_dir),
                    "database": database,
                    "physical_call_cap": CALL_CAP,
                }
            ),
            flush=True,
        )
        result = _execute(database_url, adapter, run_dir)
    except Exception as error:
        result.update(
            error_type=type(error).__name__,
            error=str(error),
            traceback=traceback.format_exc(),
        )
        if isinstance(error, base.CodexCliTimeout):
            result["provider_diagnostics"] = error.diagnostics
    if database is not None:
        try:
            url = f"postgresql:///{database}"
            export = export_tenant_state(
                base._connect_factory(url),
                base.TenantId(KIND),
                run_dir / "tenant-state.jsonl.gz",
            )
            dump = dump_postgres_database(url, run_dir / "database.dump")
            result["artifacts"] = {
                "export": export.model_dump(mode="json"),
                "dump": dump.model_dump(mode="json"),
            }
        except Exception as error:
            result.update(passed=False, preservation_error=str(error))
    result.update(
        kind=KIND,
        runtime=runtime,
        started_at=started.isoformat(),
        finished_at=datetime.now(UTC).isoformat(),
        database=database,
        database_retained=True,
        physical_call_cap=CALL_CAP,
        physical_model_calls=len(adapter.records),
        model_calls=model_call_summary(adapter.records),
        proof_boundary="One live width-20 semantic assay with exact Object binding and no Search; "
        "not workflow batching, production Retrieval, scale or Learning qualification.",
    )
    write_immutable_json(run_dir / "receipt.json", result, json_digest(result))
    print(
        json.dumps(
            {
                "passed": result["passed"],
                "checks": result.get("checks"),
                "error": result.get("error"),
                "run_dir": str(run_dir),
                "physical_model_calls": len(adapter.records),
            },
            indent=2,
        )
    )
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
