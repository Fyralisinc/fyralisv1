"""One live T001 anchoring check with prior source-driven decisions replayed as setup."""

import argparse
import hashlib
import json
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
    PrincipalContext,
    PrincipalId,
    SourceInstanceId,
    TenantId,
)
from fyralis.objects import IdentityOutput, IdentityService, ObjectRegistry
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis_evaluation.native_sources import parse_employee_directory
from scripts.migrate import apply_migrations

PRIOR = Path("artifacts/rook-identity/20260907T160812298556Z")


class RetainedModel:
    model_version = "retained-source-driven-harbor-v1"

    def identify(self, context):
        request = json.loads((PRIOR / "1-request.json").read_text())
        assert context.model_dump(mode="json") == request
        return IdentityOutput.model_validate_json((PRIOR / "1-response.json").read_text())


class LiveModel:
    def __init__(self, out):
        self.out = out
        self.calls = 0
        self.provider = CodexCliProvider(
            CodexCliConfig(timeout_seconds=240), diagnostic_sink=self.progress
        )
        self.model_version = self.provider.model_version

    def progress(self, event):
        with (self.out / "provider-progress.jsonl").open("a") as f:
            f.write(json.dumps(event) + "\n")

    def identify(self, context):
        if self.calls:
            raise RuntimeError("single live call cap exceeded")
        self.calls += 1
        (self.out / "request.json").write_text(context.model_dump_json(indent=2))
        try:
            output = self.provider.identify(context)
        except Exception as error:
            raw = getattr(error, "diagnostic_response_bytes", None)
            if raw is not None:
                (self.out / "rejected-response.json").write_bytes(raw)
            raise
        (self.out / "anchored-response.json").write_text(output.model_dump_json(indent=2))
        (self.out / "raw-response.json").write_text(output.model_response_json or "null")
        return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True)
    parser.parse_args()
    out = Path("artifacts/rook-identity-anchoring") / datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    out.mkdir(parents=True)
    source_rows = json.loads((PRIOR / "source-inputs.json").read_text())[:3]
    assert [r["record_id"] for r in source_rows] == ["N001", "N002", "T001"]
    # Verify the retained runtime sources against the frozen source-only allowlist.
    root = Path("benchmarks/rook_company_two_month_v1")
    frozen = {}
    for entry in json.loads((root / "runtime-inputs.json").read_text())["inputs"]:
        raw = (root / entry["path"]).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == entry["sha256"]
        frozen.update((r["record_id"], r) for r in map(json.loads, raw.decode().splitlines()))
    assert all(r == frozen[r["record_id"]] for r in source_rows)
    receipt = {
        "status": "running",
        "live_call_cap": 1,
        "timeout_seconds": 240,
        "retries": 0,
        "assimilation_calls": 0,
        "setup": "retained N001/N002 source-driven decisions",
    }
    paths = [
        Path(__file__),
        Path("src/fyralis/objects/discovery.py"),
        Path("src/fyralis/objects/identity_service.py"),
        Path("src/fyralis/providers/codex_cli.py"),
        Path("src/fyralis/app/identity_ingestion.py"),
        Path("migrations/manifest.json"),
        PRIOR / "1-request.json",
        PRIOR / "1-response.json",
        PRIOR / "source-inputs.json",
    ]
    receipt["sha256"] = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    (out / "preflight.json").write_text(json.dumps(receipt, indent=2))
    model = LiveModel(out)
    name = "fyralis_identity_anchor_" + uuid4().hex[:12]
    tenant = TenantId("rook-identity")
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))

    def connect():
        return psycopg.connect("postgresql:///" + name)

    try:
        with connect() as c:
            apply_migrations(c)
        ledger = EvidenceLedger(connect)
        objects = ObjectRegistry(connect, ledger)
        for source in {r["source"] for r in source_rows}:
            ledger.register_source(
                SourceDescriptor(
                    tenant_id=tenant,
                    source_instance_id=SourceInstanceId("rook:" + source),
                    descriptor_version=1,
                    source_type=source,
                    semantic_role="company source",
                    authority_notes="source-authored company material",
                    freshness_notes="release by availability",
                    revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
                )
            )
        setup = SourceIdentityIngestor(
            ledger,
            IdentityService(connect, ledger, objects, RetainedModel()),
            directory_source=SourceInstanceId("rook:notion"),
        )
        live = SourceIdentityIngestor(
            ledger,
            IdentityService(connect, ledger, objects, model),
            directory_source=SourceInstanceId("rook:notion"),
        )
        for row in source_rows:
            viewer = PrincipalContext(
                tenant_id=tenant,
                principal_id=PrincipalId("identity-pilot"),
                compartments=frozenset(row["required_compartments"]),
                policy_version=1,
            )
            candidate = EvidenceCandidate(
                tenant_id=tenant,
                source_instance_id=SourceInstanceId("rook:" + row["source"]),
                source_item_key=row["source_item_id"],
                revision_key=row["revision_id"],
                revision_order=int(row["revision_id"]),
                kind=EvidenceKind.MESSAGE,
                content=row["content"],
                source_created_at=datetime.fromisoformat(row["source_created_at"]),
                source_updated_at=datetime.fromisoformat(row["source_updated_at"]),
                author_locator=row["author_id"],
                source_locator=row["locator"],
                access=AccessLabel(tenant_id=tenant, required_compartments=viewer.compartments),
            )
            receipt["stage"] = row["record_id"]
            print(json.dumps({"stage": row["record_id"], "live_calls": model.calls}), flush=True)
            selected = live if row["record_id"] == "T001" else setup
            result = selected.ingest(
                candidate,
                viewer,
                "rook:" + row["record_id"],
                directory_entries=parse_employee_directory(candidate.content)
                if row["record_id"] == "N001"
                else None,
            )
            before = model.calls
            assert (
                selected.ingest(
                    candidate,
                    viewer,
                    "rook:" + row["record_id"],
                    directory_entries=parse_employee_directory(candidate.content)
                    if row["record_id"] == "N001"
                    else None,
                )
                == result
            )
            assert model.calls == before
            receipt[row["record_id"]] = result.identities.model_dump(mode="json")
        output = IdentityOutput.model_validate_json((out / "anchored-response.json").read_text())
        assert output.proposals or output.unanchored_mentions
        assert all(
            candidate.content[p.mention.start : p.mention.end] == p.mention.text
            for p in output.proposals
        )
        receipt.update(
            status="passed",
            exact_spans=len(output.proposals),
            unanchored_mentions=len(output.unanchored_mentions),
            replay_extra_calls=0,
        )
    except Exception as error:
        receipt.update(
            status="failed",
            error_type=type(error).__name__,
            error=str(error),
            diagnostics=getattr(error, "diagnostics", {}),
        )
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
                    rows = c.execute(
                        sql.SQL("SELECT * FROM objects.{}").format(sql.Identifier(table))
                    ).fetchall()
                    (out / (table + ".json")).write_text(json.dumps(rows, default=str, indent=2))
        except Exception as error:
            receipt["export_error"] = type(error).__name__
        with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
            admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))
        receipt.update(database_removed=True, live_calls=model.calls)
        (out / "receipt.json").write_text(json.dumps(receipt, indent=2))
        print(
            json.dumps(
                {
                    "artifact": str(out),
                    "status": receipt["status"],
                    "stage": receipt.get("stage"),
                    "live_calls": model.calls,
                    "error": receipt.get("error"),
                }
            )
        )
    return 0 if receipt["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
