#!/usr/bin/env python3
"""Small bounded real-model assimilation campaign; no Alpen activity here.

Execute init only after provider-free fixture/mechanics proofs. Execute run/replay/adjudicate
from the frozen copy. Every paid run requires --authorize-live and preceding source judgments.
"""

from __future__ import annotations

import argparse
import importlib
import json
import shutil
import traceback
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg
from psycopg import sql

from scripts.support.assimilation_fail_fast_control import (
    CAMPAIGN_FLOW,
    MAX_CASE_CONTACTS,
    WAVES,
    WaveNativeCalls,
    close_wave,
    file_sha,
    first_attempt_receipt,
    require_previous_cases,
    save_new,
    verify_frozen,
)

CASES = ("L1", "L2", "L3", "L4", "L5", "L6")


def now() -> str:
    return datetime.now(UTC).isoformat()


def load(path: Path) -> Any:
    return json.loads(path.read_text())


def execution_counts(connect: Any) -> dict[str, int]:
    with connect() as connection:
        names = connection.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema='tool_execution' "
            "AND table_type='BASE TABLE' ORDER BY table_name"
        ).fetchall()
        return {
            name: connection.execute(
                sql.SQL("SELECT count(*) FROM tool_execution.{}").format(sql.Identifier(name))
            ).fetchone()[0]
            for (name,) in names
        }


def connect_owned(root: Path) -> psycopg.Connection[tuple[Any, ...]]:
    metadata = load(root / "database.json")
    connection = psycopg.connect(dbname=metadata["database"])
    try:
        actual = connection.execute(
            "SELECT current_database(),oid FROM pg_database WHERE datname=current_database()"
        ).fetchone()
        if actual != (metadata["database"], metadata["oid"]):
            raise ValueError("Owned qualification database identity changed")
        connection.commit()
    except BaseException:
        connection.close()
        raise
    return connection


def freeze(source: Path, root: Path) -> dict[str, Any]:
    files: list[Path] = []
    for prefix in ("src", "scripts", "migrations"):
        files.extend(
            p
            for p in (source / prefix).rglob("*")
            if p.is_file() and "__pycache__" not in p.parts and p.suffix not in {".pyc", ".pyo"}
        )
    files.extend(source / n for n in ("AGENTS.md", "pyproject.toml", "uv.lock"))
    manifest = {}
    for path in sorted(files):
        relative = path.relative_to(source)
        target = root / "runtime" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
        manifest[str(relative)] = file_sha(target)
    oracle = source / "tests/fixtures/assimilation_fail_fast/oracles.json"
    shutil.copyfile(oracle, root / "oracles.json")
    result = {
        "at_utc": now(),
        "source": str(source),
        "files": manifest,
        "oracle_sha256": file_sha(root / "oracles.json"),
    }
    save_new(root / "runtime-manifest.json", result)
    return result


def assert_frozen_imports(root: Path) -> dict[str, str]:
    verify_frozen(root)
    if not Path(__file__).resolve().is_relative_to((root / "runtime").resolve()):
        raise ValueError("Execute the frozen campaign entrypoint")
    paths = {}
    for name in (
        "fyralis.providers.codex_cli",
        "fyralis.app.shared_identity_batch",
        "fyralis.semantic_loop.runtime",
        "scripts.support.assimilation_fail_fast_cases",
        "scripts.support.assimilation_fail_fast_control",
        "scripts.support.assimilation_fail_fast_oracles",
        "scripts.serve_company_preview",
    ):
        filename = importlib.import_module(name).__file__
        assert filename is not None
        path = Path(filename).resolve()
        if not path.is_relative_to((root / "runtime").resolve()):
            raise ValueError("Run the frozen entrypoint with frozen PYTHONPATH: " + str(path))
        paths[name] = str(path)
    return paths


def init(root: Path, source: Path) -> None:
    from scripts.migrate import apply_migrations
    from scripts.support.assimilation_fail_fast_cases import prepare_case

    if root.exists():
        raise ValueError("Use a fresh qualification root; preserve previous receipts")
    root.mkdir(mode=0o700, parents=True)
    campaign_id = uuid.uuid4().hex[:12]
    freeze(source, root)
    policy = {
        "at_utc": now(),
        "human_authority": "Explicit live authorization required; author-only qualification",
        "production_flow": CAMPAIGN_FLOW,
        "semantic_adjudication": "Independent source adjudication outside production",
        "model": "gpt-6-sol",
        "reasoning_effort": "high",
        "case_deadline_seconds": 180,
        "waves": WAVES,
        "company_api_bindings": [],
        "external_embeddings": "disabled",
        "original_alpen_and_closed_allowances_untouched": True,
        "automatic_retry": False,
        "total_max_physical_calls": len(CASES) * MAX_CASE_CONTACTS,
        "case_max_physical_calls": MAX_CASE_CONTACTS,
        "reserved_wave_allowance_calls": sum(v["calls"] for v in WAVES.values()),
        "alpen": (
            "Separate fresh conditional qualification only after all6 source-adjudicated passes"
        ),
    }
    save_new(root / "authorization.json", policy)
    database = "fyralis_assim_fail_fast_" + campaign_id
    with psycopg.connect(dbname="postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
        oid_row = admin.execute(
            "SELECT oid FROM pg_database WHERE datname=%s", (database,)
        ).fetchone()
        assert oid_row is not None
        oid = oid_row[0]
    save_new(
        root / "database.json",
        {
            "database": database,
            "oid": oid,
            "campaign_id": campaign_id,
            "why": "Small synthetic cases; no full company copy",
            "retire_after": "Compact receipts, no consumers, exactOID/zero clients",
        },
    )

    def connect() -> psycopg.Connection[tuple[Any, ...]]:
        return connect_owned(root)

    with connect() as connection:
        apply_migrations(connection)
    receipts = {}
    for case_id in CASES:
        prepared = prepare_case(connect, case_id, root / "cases" / case_id, campaign_id=campaign_id)
        receipts[case_id] = {
            "fixture_sha256": prepared.fixture_sha256,
            "sources": len(prepared.source_ids),
        }
    counts = execution_counts(connect)
    if any(counts.values()):
        raise AssertionError("Company execution tables must be empty")
    save_new(
        root / "preparation.json",
        {"at_utc": now(), "cases": receipts, "execution_counts": counts, "model_calls": 0},
    )
    print(json.dumps({"status": "prepared", "root": str(root), "database": database, "oid": oid}))


def run(root: Path, case_id: str, authorize: bool) -> None:
    from scripts.support.assimilation_fail_fast_cases import load_case, read_case, run_case
    from scripts.support.assimilation_fail_fast_oracles import account_index, structural_receipt

    if not authorize:
        raise ValueError("Real native dispatch requires --authorize-live")
    imports = assert_frozen_imports(root)
    preparation = load(root / "preparation.json")
    if set(preparation["cases"]) != set(CASES) or preparation["model_calls"]:
        raise ValueError("All six no-model fixture preflights must pass")
    gate = load(root / "gate-approval.json")
    if not gate["mechanical_passed"] or gate["manifest_sha256"] != file_sha(
        root / "runtime-manifest.json"
    ):
        raise ValueError("Current candidate mechanical gate is not approved")
    for name, digest in gate["receipts"].items():
        if file_sha(Path(name)) != digest:
            raise ValueError("Mechanical gate receipt changed")
    require_previous_cases(root, case_id)
    case_dir = root / "cases" / case_id
    if (case_dir / "dispatch.json").exists():
        raise ValueError("Case was dispatched; do not automatically retry")
    wave = "smoke" if case_id in WAVES["smoke"]["cases"] else "breadth"
    policy = load(root / "authorization.json")
    if policy.get("production_flow") != CAMPAIGN_FLOW:
        raise ValueError(
            "Preserve older reviewer-backed qualification; use a fresh author-only root"
        )
    prepared = load_case(case_dir / "case.json")

    def connect() -> psycopg.Connection[tuple[Any, ...]]:
        return connect_owned(root)

    calls = WaveNativeCalls(
        root / "waves" / wave,
        wave=wave,
        case_id=case_id,
        verify=lambda: verify_frozen(root),
        deadline_seconds=policy["case_deadline_seconds"],
    )
    save_new(
        case_dir / "dispatch.json",
        {
            "at_utc": now(),
            "imports": imports,
            "wave": wave,
            "oracle_sha256": file_sha(root / "oracles.json"),
        },
    )
    outcome: dict[str, Any] = {"case_id": case_id, "started_utc": now()}
    try:
        model = calls.model(model=policy["model"], effort=policy["reasoning_effort"])
        value = run_case(connect, model, prepared)
        structural = structural_receipt(
            case_id,
            value.before,
            value.after,
            objects=prepared.objects,
            goals=prepared.goals,
            inquiry_id=prepared.inquiry_id,
            oracle_path=root / "oracles.json",
        )
        counts = execution_counts(connect)
        if any(counts.values()):
            raise AssertionError("Company execution must remain disabled")
        outcome.update(
            status="awaiting_source_adjudication",
            acknowledged=value.acknowledged,
            replay_unchanged=value.replay_unchanged,
            replay_calls=value.replay_calls,
            structural=structural,
            execution_counts=counts,
            published_accounts=account_index(value.after),
        )
        if not structural["structural_pass"]:
            outcome["status"] = "structural_failed"
    except BaseException as error:
        outcome.update(
            status="failed",
            error_type=type(error).__name__,
            error=str(error),
            traceback=traceback.format_exc(),
        )
        try:
            save_new(case_dir / "failure-readback.json", read_case(connect, prepared))
            with connect() as connection:
                rows = connection.execute(
                    "SELECT to_jsonb(t) FROM workflow_assimilation.shared_identity_sessions t "
                    "WHERE tenant_id=%s",
                    (str(prepared.tenant_id),),
                ).fetchall()
            save_new(case_dir / "failure-drafts.json", [r[0] for r in rows])
        except BaseException as custody_error:
            outcome["custody_error"] = repr(custody_error)
    finally:
        outcome["usage"] = calls.case_usage()
        event_path = calls.directory / "events.jsonl"
        outcome["first_attempt"] = first_attempt_receipt(
            [json.loads(line) for line in event_path.read_text().splitlines()]
            if event_path.exists()
            else [],
            case_id=case_id,
        )
        outcome["completed_utc"] = now()
        calls.close()
        save_new(case_dir / "outcome.json", outcome)
        if outcome["status"] in {"failed", "structural_failed"}:
            close_wave(root / "waves" / wave, reason="First failing case: " + case_id)
    print(
        json.dumps(
            {k: v for k, v in outcome.items() if k not in {"published_accounts", "traceback"}}
        )
    )
    if outcome["status"] != "awaiting_source_adjudication":
        raise SystemExit(1)


def replay(root: Path, case_id: str) -> None:
    from scripts.support.assimilation_fail_fast_cases import cold_replay_case, load_case

    imports = assert_frozen_imports(root)
    result = cold_replay_case(
        lambda: connect_owned(root), load_case(root / "cases" / case_id / "case.json")
    )
    result["imports"] = imports
    save_new(root / "cases" / case_id / "process-replay.json", result)
    print(json.dumps(result))


def adjudicate(root: Path, case_id: str, path: Path) -> None:
    from scripts.support.assimilation_fail_fast_oracles import semantic_receipt

    assert_frozen_imports(root)
    case_dir = root / "cases" / case_id
    outcome = load(case_dir / "outcome.json")
    if outcome["status"] != "awaiting_source_adjudication":
        raise ValueError("A mechanically failed case cannot be made green by adjudication")
    replay_result = load(case_dir / "process-replay.json")
    if not replay_result["canonical_unchanged"] or replay_result["provider_calls"]:
        raise ValueError("Fresh-process provider-forbidden replay must pass")
    result = load(case_dir / "result.json")
    sources = {row["evidence_id"]: row["content"] for row in result["after"]["evidence.items"]}
    semantic = semantic_receipt(
        case_id,
        load(path),
        source_texts=sources,
        published_texts=outcome["published_accounts"],
        oracle_path=root / "oracles.json",
    )
    calls = outcome["usage"]["case_physical_calls"]
    status = (
        "pass"
        if semantic["source_adjudication_pass"]
        and calls == MAX_CASE_CONTACTS
        and outcome["first_attempt"]["first_attempt_pass"]
        else "fail"
    )
    receipt = {
        "at_utc": now(),
        "case_id": case_id,
        "status": status,
        "semantic": semantic,
        "case_physical_calls": calls,
        "first_attempt": outcome["first_attempt"],
        "first_attempt_limit": (
            "One native author contact; source adjudication/recovery are separate"
        ),
        "production_flow": CAMPAIGN_FLOW,
    }
    save_new(case_dir / "adjudication.json", receipt)
    wave = "smoke" if case_id in ("L1", "L2") else "breadth"
    if status != "pass" or case_id in ("L2", "L6"):
        close_wave(
            root / "waves" / wave,
            reason="Wave complete" if status == "pass" else "Semantic/first-attempt failure",
        )
    print(json.dumps(receipt))
    if status != "pass":
        raise SystemExit(1)


def retire(root: Path) -> None:
    metadata = load(root / "database.json")
    for directory in (root / "waves").glob("*") if (root / "waves").exists() else ():
        if not (directory / "closed.json").exists():
            close_wave(directory, reason="Qualification closed")
    # Full result/readback/canonical/source and draft files are the compact custody.
    artifacts = {
        str(p.relative_to(root)): file_sha(p)
        for p in root.rglob("*")
        if p.is_file() and "runtime" not in p.parts and p.name != "host.lock"
    }
    with psycopg.connect(dbname="postgres", autocommit=True) as admin:
        actual = admin.execute(
            "SELECT oid FROM pg_database WHERE datname=%s", (metadata["database"],)
        ).fetchone()
        if actual != (metadata["oid"],):
            raise ValueError("Owned database identity changed")
        clients = admin.execute(
            "SELECT pid FROM pg_stat_activity WHERE datid=%s", (metadata["oid"],)
        ).fetchall()
        if clients:
            raise ValueError("Preserve active clients; no forced disconnect")
        before = shutil.disk_usage("/System/Volumes/Data").free
        admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(metadata["database"])))
        absent = (
            admin.execute(
                "SELECT oid FROM pg_database WHERE datname=%s", (metadata["database"],)
            ).fetchone()
            is None
        )
    save_new(
        root / "database-closeout.json",
        {
            **metadata,
            "at_utc": now(),
            "clients_before": clients,
            "final_absent": absent,
            "compact_custody": artifacts,
            "free_bytes_before": before,
            "free_bytes_after": shutil.disk_usage("/System/Volumes/Data").free,
        },
    )
    if not absent:
        raise AssertionError("Owned target still exists")
    print(json.dumps({"retired": metadata["database"], "oid": metadata["oid"]}))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("init", "run", "replay", "adjudicate", "retire"))
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--case", choices=CASES)
    parser.add_argument("--judgments", type=Path)
    parser.add_argument("--authorize-live", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    if args.action == "init":
        init(root, Path(__file__).resolve().parents[1])
    elif args.action == "retire":
        retire(root)
    else:
        if not args.case:
            parser.error("--case is required")
        if args.action == "run":
            run(root, args.case, args.authorize_live)
        elif args.action == "replay":
            replay(root, args.case)
        else:
            if args.judgments is None:
                parser.error("--judgments is required")
            adjudicate(root, args.case, args.judgments)


if __name__ == "__main__":
    main()
