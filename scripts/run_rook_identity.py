"""Source-only Rook identity pilot. No assimilation, State mutation, or evaluator catalog."""

import argparse
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg import sql

from fyralis.app import SourceIdentityIngestor
from fyralis.evidence import (
    EvidenceCandidate,
    EvidenceKind,
    EvidenceLedger,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import (
    AccessLabel,
    EvidenceId,
    PrincipalContext,
    PrincipalId,
    SourceInstanceId,
    TenantId,
)
from fyralis.objects import IdentityService, ObjectRegistry
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis_evaluation.native_sources import parse_employee_directory
from scripts.migrate import apply_migrations

_IDENTITY_TIMEOUT_SECONDS = 240.0
_IDENTITY_ADAPTER_VERSION = 3


def source_candidate(row, tenant):
    """Preserve source-native context in existing immutable Evidence attributes."""
    attributes = [("native_signal_type", "rook_fixture." + row["source"] + ".content")]
    attributes += [
        (key, row[key])
        for key in ("surface", "action", "parent_item_id", "predecessor_record_id")
        if row.get(key)
    ]
    if row["source"] == "jira" and row.get("surface"):
        attributes.append(("source_container", row["surface"]))
    return EvidenceCandidate(
        tenant_id=tenant,
        source_instance_id=SourceInstanceId("rook:" + row["source"]),
        source_item_key=row["source_item_id"],
        revision_key=row["revision_id"],
        revision_order=int(row["revision_id"]),
        kind={
            "notion": EvidenceKind.DOCUMENT,
            "jira": EvidenceKind.TICKET,
            "slack": EvidenceKind.MESSAGE,
            "standup": EvidenceKind.MESSAGE,
        }[row["source"]],
        content=row["content"],
        source_created_at=datetime.fromisoformat(row["source_created_at"]),
        source_updated_at=datetime.fromisoformat(row["source_updated_at"]),
        author_locator=row["author_id"],
        source_locator=row["locator"],
        attributes=tuple(attributes),
        access=AccessLabel(
            tenant_id=tenant, required_compartments=frozenset(row["required_compartments"])
        ),
    )


class RecordedModel:
    def __init__(self, directory, cap):
        self.provider = CodexCliProvider(
            CodexCliConfig(timeout_seconds=_IDENTITY_TIMEOUT_SECONDS),
            diagnostic_sink=self._diagnostic,
        )
        self.model_version = self.provider.model_version
        self.directory = directory
        self.cap = cap
        self.calls = 0

    def _diagnostic(self, event):
        with (self.directory / f"{self.calls}-progress.jsonl").open("a") as stream:
            stream.write(json.dumps(event, default=str) + "\n")

    def identify(self, context):
        if self.calls >= self.cap:
            raise RuntimeError("identity model call cap")
        self.calls += 1
        (self.directory / f"{self.calls}-request.json").write_text(context.model_dump_json())
        try:
            output = self.provider.identify(context)
        except Exception as error:
            raw = getattr(error, "diagnostic_response_bytes", None)
            if raw is not None:
                (self.directory / f"{self.calls}-rejected-response.json").write_bytes(raw)
            (self.directory / f"{self.calls}-failure.json").write_text(
                json.dumps(
                    {
                        "type": type(error).__name__,
                        "message": str(error),
                        "diagnostics": getattr(error, "diagnostics", None),
                    },
                    default=str,
                    indent=2,
                )
            )
            raise
        (self.directory / f"{self.calls}-response.json").write_text(output.model_dump_json())
        return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--limit", type=int, default=238)
    parser.add_argument("--resume", type=Path)
    args = parser.parse_args()
    if not 1 <= args.limit <= 238:
        parser.error("limit must be between 1 and 238")
    root = Path("benchmarks/rook_company_two_month_v1")
    allow = json.loads((root / "runtime-inputs.json").read_text())
    rows = []
    for entry in allow["inputs"]:
        path = root / entry["path"]
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != entry["sha256"]:
            raise RuntimeError("frozen source changed")
        rows.extend(json.loads(line) for line in raw.decode().splitlines())
    rows.sort(key=lambda r: (r["available_at"], r["source_updated_at"], r["record_id"]))
    rows = rows[: args.limit]
    checkpoint = None
    if args.resume:
        checkpoint = json.loads((args.resume / "checkpoint.json").read_text())
        if checkpoint.get("adapter_version") != _IDENTITY_ADAPTER_VERSION:
            raise RuntimeError(
                "older checkpoint uses different immutable Evidence metadata; preserve it "
                "and use its frozen runtime or a fresh qualification"
            )
        if checkpoint["limit"] != args.limit:
            parser.error("resume limit must match the original run")
        if json.loads((args.resume / "source-inputs.json").read_text()) != rows:
            raise RuntimeError("resume source inputs differ")
        if checkpoint.get("database_removed"):
            raise RuntimeError("completed run database already removed")
    run = args.resume or Path("artifacts/rook-identity") / datetime.now(UTC).strftime(
        "%Y%m%dT%H%M%S%fZ"
    )
    run.mkdir(parents=True, exist_ok=args.resume is not None)
    if not args.resume:
        (run / "source-inputs.json").write_text(json.dumps(rows, indent=2))
    out = run / ("attempt-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ"))
    out.mkdir()
    name = checkpoint["database"] if checkpoint else "fyralis_rook_identity_" + uuid4().hex[:12]
    if (
        not name.startswith("fyralis_rook_identity_")
        or not name.removeprefix("fyralis_rook_identity_").isalnum()
    ):
        raise RuntimeError("invalid owned database name")
    receipt = {
        "status": "running",
        "adapter_version": _IDENTITY_ADAPTER_VERSION,
        "limit": args.limit,
        "cap": args.limit,
        "retries": 0,
        "timeout_seconds": _IDENTITY_TIMEOUT_SECONDS,
        "assimilation_calls": 0,
        "records": checkpoint["records"] if checkpoint else [],
        "database": name,
        "run": str(run),
        "attempt": str(out),
        "prior_model_calls": checkpoint["total_model_calls"] if checkpoint else 0,
    }
    runtime_paths = sorted(
        {
            *Path("src/fyralis/objects").glob("*.py"),
            *Path("migrations/objects").glob("*.sql"),
            Path("migrations/evidence/008_identity_route_hold.sql"),
            Path("migrations/manifest.json"),
            Path(__file__),
            Path("src/fyralis/evidence/postgres.py"),
            Path("src/fyralis/app/identity_ingestion.py"),
            Path("src/fyralis/providers/codex_cli.py"),
        },
        key=str,
    )
    receipt["runtime_sha256"] = {
        str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in runtime_paths
    }
    (out / "preflight.json").write_text(json.dumps(receipt))
    model = RecordedModel(out, args.limit)
    tenant = TenantId("rook-identity")
    if not checkpoint:
        with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))

    def save_checkpoint():
        receipt["total_model_calls"] = receipt["prior_model_calls"] + model.calls
        temp = run / "checkpoint.tmp"
        temp.write_text(json.dumps(receipt, indent=2))
        temp.replace(run / "checkpoint.json")

    save_checkpoint()

    def connect():
        return psycopg.connect("postgresql:///" + name)

    try:
        with connect() as c:
            apply_migrations(c)
        evidence = EvidenceLedger(connect)
        registry = ObjectRegistry(connect, evidence)
        service = IdentityService(connect, evidence, registry, model)
        ingestor = SourceIdentityIngestor(
            evidence, service, directory_source=SourceInstanceId("rook:notion")
        )
        for source in {r["source"] for r in rows}:
            evidence.register_source(
                SourceDescriptor(
                    source_instance_id=SourceInstanceId("rook:" + source),
                    tenant_id=tenant,
                    descriptor_version=1,
                    source_type=source,
                    semantic_role="company source",
                    authority_notes="source-authored company material",
                    freshness_notes="release by availability",
                    revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
                )
            )
        observed = {}
        for index, row in enumerate(rows):
            if index < len(receipt["records"]):
                done = receipt["records"][index]
                if done["record_id"] != row["record_id"]:
                    raise RuntimeError("checkpoint prefix mismatch")
                observed[(row["source"], row["source_item_id"])] = EvidenceId(done["evidence_id"])
                continue
            identity_command = "rook:" + row["record_id"] + ":" + out.name
            principal = PrincipalContext(
                tenant_id=tenant,
                principal_id=PrincipalId("identity-pilot"),
                compartments=frozenset(row["required_compartments"]),
                policy_version=1,
            )
            candidate = source_candidate(row, tenant)
            parent = observed.get((row["source"], row.get("parent_item_id")))
            context = (parent,) if parent else ()
            directory = row["source"] == "notion" and row["source_item_id"] == "people-directory"
            receipt["stage"] = row["record_id"]
            print(
                json.dumps(
                    {
                        "stage": row["record_id"],
                        "completed": len(receipt["records"]),
                        "model_calls": model.calls,
                    }
                ),
                flush=True,
            )
            result = ingestor.ingest(
                candidate,
                principal,
                "rook:" + row["record_id"],
                context_ids=context,
                directory_entries=parse_employee_directory(candidate.content)
                if directory
                else None,
                identity_command_id=identity_command,
            )
            before = model.calls
            assert (
                ingestor.ingest(
                    candidate,
                    principal,
                    "rook:" + row["record_id"],
                    context_ids=context,
                    directory_entries=parse_employee_directory(candidate.content)
                    if directory
                    else None,
                    identity_command_id=identity_command,
                )
                == result
            )
            assert model.calls == before
            key = (row["source"], row["source_item_id"])
            observed[key] = result.evidence_id
            receipt["records"].append(
                {
                    "record_id": row["record_id"],
                    "evidence_id": str(result.evidence_id),
                    "identity_command_id": identity_command,
                    "model_version": model.model_version,
                    "result": result.identities.model_dump(mode="json"),
                    "replay_extra_calls": 0,
                    "reconsidered_evidence_ids": [str(key) for key, _ in result.reconsidered],
                }
            )
            save_checkpoint()
        with connect() as c:
            receipt["objects"] = c.execute("SELECT count(*) FROM objects.objects").fetchone()[0]
            receipt["bindings"] = c.execute(
                "SELECT count(*) FROM objects.evidence_binding_decisions"
            ).fetchone()[0]
            c.row_factory = psycopg.rows.dict_row
            for table in (
                "objects",
                "identity_runs",
                "evidence_binding_decisions",
                "contextual_binding_support",
            ):
                data = c.execute(
                    sql.SQL("SELECT * FROM objects.{}").format(sql.Identifier(table))
                ).fetchall()
                (out / (table + ".json")).write_text(json.dumps(data, default=str, indent=2))
        receipt["status"] = "completed"
    except KeyboardInterrupt:
        receipt.update(status="paused", pause_reason="user interrupt")
    except Exception as error:
        receipt.update(status="failed", error_type=type(error).__name__, error_message=str(error))
    finally:
        try:
            with connect() as c:
                c.row_factory = psycopg.rows.dict_row
                for table in (
                    "objects",
                    "identity_runs",
                    "evidence_binding_decisions",
                    "contextual_binding_support",
                ):
                    data = c.execute(
                        sql.SQL("SELECT * FROM objects.{}").format(sql.Identifier(table))
                    ).fetchall()
                    (out / (table + ".json")).write_text(json.dumps(data, default=str, indent=2))
        except Exception as export_error:
            receipt.update(status="failed", export_error_type=type(export_error).__name__)
        # A failure retains the owned database and prefix. Each resumed attempt has new receipts.
        receipt["database_removed"] = False
        if receipt["status"] == "completed" and "export_error_type" not in receipt:
            try:
                subprocess.run(
                    [
                        "pg_dump",
                        "--dbname",
                        "postgresql:///" + name,
                        "--file",
                        str(out / "database.sql"),
                    ],
                    check=True,
                )
                with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
                    admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))
                receipt["database_removed"] = True
            except Exception as cleanup_error:
                receipt.update(status="failed", cleanup_error=str(cleanup_error))
        receipt["model_calls"] = model.calls
        save_checkpoint()
        (out / "receipt.json").write_text(json.dumps(receipt, indent=2))
        print(
            json.dumps(
                {
                    "artifact": str(out),
                    "status": receipt["status"],
                    "completed": len(receipt["records"]),
                    "model_calls": model.calls,
                    "error": receipt.get("error_message"),
                    "database_removed": receipt["database_removed"],
                }
            )
        )
    return 0 if receipt["status"] == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
