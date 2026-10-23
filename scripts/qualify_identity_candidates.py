"""Compare the saved selector and current reader on one read-only company snapshot; no model."""

import argparse
import hashlib
import importlib.util
import json
import sys
import time
from pathlib import Path

import psycopg
from psycopg import sql

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import PrincipalContext
from fyralis.objects import IdentityReviewReader, ObjectRegistry


def save(path: Path, value: object) -> None:
    with path.open("x") as stream:
        json.dump(value, stream, indent=2, sort_keys=True, default=str)
        stream.write("\n")
    path.chmod(0o600)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", default="fyralis_alpen_20261001_cont241")
    parser.add_argument("--prior-bundle", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(mode=0o700, parents=True, exist_ok=False)
    spec = importlib.util.spec_from_file_location("identity_review_baseline", args.baseline)
    assert spec is not None and spec.loader is not None
    baseline = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = baseline
    spec.loader.exec_module(baseline)
    records = json.loads((args.prior_bundle / "frozen-read-ports.json").read_text())
    principal = PrincipalContext.model_validate_json(json.dumps(records["principal"]))
    probes = json.loads((args.prior_bundle / "candidate-selection-v1.json").read_text())
    paths = (
        args.baseline,
        Path(__file__),
        Path(sys.modules[IdentityReviewReader.__module__].__file__),
    )
    frozen = {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}
    save(args.out / "source-freeze.json", frozen)
    with psycopg.connect(
        dbname=args.database, options="-c default_transaction_read_only=on"
    ) as owner:
        owner.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        snapshot = owner.execute("SELECT pg_export_snapshot()").fetchone()[0]

        def connect():
            connection = psycopg.connect(
                dbname=args.database, options="-c default_transaction_read_only=on"
            )
            connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            connection.execute(sql.SQL("SET TRANSACTION SNAPSHOT {}").format(sql.Literal(snapshot)))
            return connection

        evidence = EvidenceLedger(connect)
        objects = ObjectRegistry(connect, evidence)
        readers = {
            "baseline": baseline.IdentityReviewReader(connect, evidence, objects),
            "candidate": IdentityReviewReader(connect, evidence, objects),
        }
        version = objects.object_registry_version(principal.tenant_id)
        counts = owner.execute(
            "SELECT (SELECT count(*) FROM objects.objects WHERE tenant_id=%s),"
            "(SELECT count(*) FROM evidence.items WHERE tenant_id=%s)",
            (str(principal.tenant_id), str(principal.tenant_id)),
        ).fetchone()
        results = []
        for ordinal, probe in enumerate(probes):
            measured = {}
            order = ("baseline", "candidate") if ordinal % 2 == 0 else ("candidate", "baseline")
            for name in order:
                started = time.monotonic()
                population = readers[name].read(
                    principal,
                    changed_after_version=version,
                    after_object_id=probe["objects"][0][:-1],
                )
                elapsed = time.monotonic() - started
                keys = {str(c.object_id) for c in population.candidates}
                assert len(keys) <= 8 and all(len(c.evidence) <= 2 for c in population.candidates)
                measured[name] = {
                    "both_offered": set(probe["objects"]) <= keys,
                    "seconds": elapsed,
                    "population": population.model_dump(mode="json"),
                }
            row = {
                "meaning": probe["meaning"],
                "objects": probe["objects"],
                "order": order,
                **measured,
            }
            save(args.out / f"probe-{ordinal + 1}.json", row)
            results.append(row)
            print(
                json.dumps(
                    {
                        "meaning": row["meaning"],
                        **{
                            name: {k: row[name][k] for k in ("both_offered", "seconds")}
                            for name in readers
                        },
                    }
                ),
                flush=True,
            )
        assert objects.object_registry_version(principal.tenant_id) == version
        assert all(hashlib.sha256(Path(p).read_bytes()).hexdigest() == h for p, h in frozen.items())
        save(
            args.out / "summary.json",
            {
                "database": args.database,
                "registry_version": version,
                "objects": counts[0],
                "evidence_records": counts[1],
                "same_exported_snapshot": True,
                "all_connections_read_only": True,
                "model_calls": 0,
                "canonical_writes": False,
                "frozen_source_unchanged": True,
                "original_activity": (
                    "Independent ingestion may continue; no live global-root invariance claim"
                ),
                "named_pair_presence": {
                    name: sum(row[name]["both_offered"] for row in results) for name in readers
                },
                "named_pair_count": len(results),
                "total_preparation_seconds": {
                    name: sum(row[name]["seconds"] for row in results) for name in readers
                },
                "duplicate_recall_and_semantic_accuracy": "not measured",
            },
        )


if __name__ == "__main__":
    main()
