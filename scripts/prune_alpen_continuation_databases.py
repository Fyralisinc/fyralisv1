"""Prune superseded local Alpen continuation databases, keeping their run bundles."""

from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg import sql


@dataclass(frozen=True)
class Bundle:
    path: Path
    database: str
    source_database: str | None
    parent_manifest_sha256: str | None
    preparation_sha256: str | None
    manifest_sha256: str
    status: str


def _read_json(path: Path) -> dict:
    value = json.loads(path.read_text())
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object: {path}")
    return value


def _load_bundles(trial_root: Path) -> dict[str, Bundle]:
    bundles = {}
    for path in trial_root.glob("main-continuation-*"):
        manifest_path = path / "manifest.json"
        if not manifest_path.is_file():
            continue
        raw = manifest_path.read_bytes()
        manifest = json.loads(raw)
        progress = _read_json(path / "progress.json")
        database = manifest["database"]
        if database in bundles:
            raise ValueError(f"Multiple bundles name database {database}")
        bundles[database] = Bundle(
            path=path.resolve(),
            database=database,
            source_database=manifest.get("source_database"),
            parent_manifest_sha256=manifest.get("parent_manifest_sha256"),
            preparation_sha256=manifest.get("preparation_sha256"),
            manifest_sha256=hashlib.sha256(raw).hexdigest(),
            status=progress["status"],
        )
    return bundles


def _external_sources(trial_root: Path, chain_paths: set[Path]) -> set[str]:
    sources = set()
    for path in trial_root.iterdir():
        if not path.is_dir() or path.resolve() in chain_paths:
            continue
        for name in ("manifest.json", "preparation.json"):
            record = path / name
            if record.is_file():
                source = _read_json(record).get("source_database")
                if isinstance(source, str):
                    sources.add(source)
    return sources


def plan_prune(
    trial_root: Path,
    head_path: Path,
    existing: set[str],
    explicit_keep: set[str] | None = None,
) -> tuple[list[Bundle], dict[str, str]]:
    """Return verified ancestors to drop and the reasons other databases stay."""
    trial_root = trial_root.resolve()
    head_path = head_path.resolve()
    bundles = _load_bundles(trial_root)
    heads = [bundle for bundle in bundles.values() if bundle.path == head_path]
    if len(heads) != 1:
        raise ValueError(f"Head is not a continuation bundle under {trial_root}: {head_path}")
    head = heads[0]
    if head.database not in existing:
        raise ValueError(f"Head database is absent: {head.database}")

    chain = [head]
    seen = {head.database}
    while chain[-1].source_database in bundles:
        child = chain[-1]
        parent = bundles[child.source_database]
        if parent.database in seen:
            raise ValueError(f"Continuation cycle at {parent.database}")
        if child.parent_manifest_sha256 != parent.manifest_sha256:
            raise ValueError(f"Parent manifest hash mismatch for {child.database}")
        preparation_path = child.path / "preparation.json"
        preparation_raw = preparation_path.read_bytes()
        preparation = json.loads(preparation_raw)
        if preparation.get("source_database") != parent.database:
            raise ValueError(f"Preparation source mismatch for {child.database}")
        if child.preparation_sha256 and (
            hashlib.sha256(preparation_raw).hexdigest() != child.preparation_sha256
        ):
            raise ValueError(f"Preparation hash mismatch for {child.database}")
        if preparation.get("parent_manifest_sha256", parent.manifest_sha256) != (
            parent.manifest_sha256
        ):
            raise ValueError(f"Preparation parent mismatch for {child.database}")
        if preparation.get("database", child.database) != child.database:
            raise ValueError(f"Preparation target mismatch for {child.database}")
        if preparation.get("canonical_data_edits", 0) != 0 or (
            preparation.get("source_database_edits", 0) != 0
        ):
            raise ValueError(f"Preparation changed source data for {child.database}")
        chain.append(parent)
        seen.add(parent.database)

    keep = {head.database: "current head"}
    predecessor = next((bundle for bundle in chain[1:] if bundle.database in existing), None)
    if predecessor is not None:
        keep[predecessor.database] = "predecessor checkpoint"
    external = _external_sources(trial_root, {bundle.path for bundle in chain})
    for bundle in chain[1:]:
        if bundle.database in existing and bundle.database in external:
            keep[bundle.database] = "source for another run"
        if bundle.database in existing and bundle.status not in ("complete", "failed"):
            keep[bundle.database] = f"run status {bundle.status}"
        if (
            bundle.database in existing
            and bundle.status == "failed"
            and not (
                (bundle.path / "worker.log").is_file()
                or any(bundle.path.glob("batch-*/failure.json"))
            )
        ):
            keep[bundle.database] = "failed run has no saved failure receipt"
    for database in explicit_keep or set():
        if database not in existing:
            raise ValueError(f"Explicitly kept database is absent: {database}")
        keep[database] = "explicit checkpoint"

    candidates = [
        bundle
        for bundle in chain[1:]
        if bundle.database in existing and bundle.database not in keep
    ]
    return candidates, keep


def _database_catalog(connection: psycopg.Connection) -> dict[str, tuple[int, int]]:
    rows = connection.execute(
        "SELECT oid, datname, pg_database_size(oid) FROM pg_database"
    ).fetchall()
    return {name: (oid, size) for oid, name, size in rows}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trial-root", type=Path, required=True)
    parser.add_argument("--head-bundle", type=Path, required=True)
    parser.add_argument("--keep-database", action="append", default=[])
    parser.add_argument("--apply", action="store_true", help="Drop candidates; otherwise dry run")
    args = parser.parse_args()

    head_manifest_path = args.head_bundle / "manifest.json"
    head_manifest = head_manifest_path.read_bytes()
    head_manifest_sha256 = hashlib.sha256(head_manifest).hexdigest()
    head_database = json.loads(head_manifest)["database"]
    with psycopg.connect("dbname=postgres host=/tmp", autocommit=True) as connection:
        catalog = _database_catalog(connection)
        candidates, keep = plan_prune(
            args.trial_root, args.head_bundle, set(catalog), set(args.keep_database)
        )
        if hashlib.sha256(head_manifest_path.read_bytes()).hexdigest() != head_manifest_sha256:
            raise ValueError("Head manifest changed during planning")
        head_oid = catalog[head_database][0]
        candidates.sort(key=lambda bundle: catalog[bundle.database][1], reverse=True)
        estimated = sum(catalog[bundle.database][1] for bundle in candidates)
        print(f"Candidates: {len(candidates)} databases, {estimated / 2**30:.2f} GiB")
        print(f"Protected lineage databases: {len(keep)}")
        for database, reason in sorted(keep.items()):
            print(f"  keep {database}: {reason}")
        if not args.apply:
            print("Dry run. Pass --apply to drop the candidates.")
            return

        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        receipt_path = args.trial_root / f"continuation-retention-{stamp}.jsonl"
        with receipt_path.open("x") as receipt:
            receipt.write(
                json.dumps(
                    {
                        "type": "plan",
                        "head_bundle": str(args.head_bundle.resolve()),
                        "head_manifest_sha256": head_manifest_sha256,
                        "candidates": [bundle.database for bundle in candidates],
                        "protected": keep,
                    }
                )
                + "\n"
            )
            receipt.flush()
            counts = {"dropped": 0, "busy_or_changed": 0, "error": 0}
            for bundle in candidates:
                oid, size = catalog[bundle.database]
                current = connection.execute(
                    "SELECT oid FROM pg_database WHERE datname = %s", (bundle.database,)
                ).fetchone()
                current_head = connection.execute(
                    "SELECT oid FROM pg_database WHERE datname = %s", (head_database,)
                ).fetchone()
                busy = connection.execute(
                    "SELECT 1 FROM pg_stat_activity WHERE datid = %s LIMIT 1", (oid,)
                ).fetchone()
                if (
                    current != (oid,)
                    or current_head != (head_oid,)
                    or busy
                    or hashlib.sha256(head_manifest_path.read_bytes()).hexdigest()
                    != head_manifest_sha256
                    or _read_json(bundle.path / "progress.json")["status"] != bundle.status
                    or (
                        hashlib.sha256((bundle.path / "manifest.json").read_bytes()).hexdigest()
                        != bundle.manifest_sha256
                    )
                ):
                    status, detail = "busy_or_changed", "Database, connection or manifest changed"
                else:
                    try:
                        connection.execute(
                            sql.SQL("DROP DATABASE {}").format(sql.Identifier(bundle.database))
                        )
                        status, detail = "dropped", ""
                    except psycopg.Error as error:
                        status, detail = "error", str(error).splitlines()[0]
                counts[status] += 1
                receipt.write(
                    json.dumps(
                        {
                            "type": "database",
                            "database": bundle.database,
                            "oid": oid,
                            "size_bytes_before": size,
                            "status": status,
                            "detail": detail,
                        }
                    )
                    + "\n"
                )
                receipt.flush()
        print(f"Result: {counts}; receipt: {receipt_path}")


if __name__ == "__main__":
    main()
