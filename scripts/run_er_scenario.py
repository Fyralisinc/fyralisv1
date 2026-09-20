from __future__ import annotations

import argparse
import json
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import psycopg
from psycopg.rows import dict_row

from fyralis.app import compose_runtime
from fyralis.entity_resolution import (
    EntityResolutionRuntimeActivation,
    EntityResolutionRuntimeConfig,
    ProcessEvidenceResolutionRequest,
)
from fyralis.evidence import EvidenceCandidate, EvidenceKind, RevisionCapability, SourceDescriptor
from fyralis.foundation import (
    AccessLabel,
    PrincipalContext,
    PrincipalId,
    SourceInstanceId,
    TenantId,
)
from fyralis.providers import ScriptedProvider
from scripts.migrate import apply_migrations

ROOT = Path(__file__).resolve().parents[1]
RUNS_DIR = ROOT / "artifacts/entity_resolution/company-scenario-runs"
EXISTING_TENANT = "tenant-er-report-existing"
_SOURCE_LINE = re.compile(
    r"^(slack|jira|github|document)(?:\s+([a-zA-Z0-9_-]+))?\s*:\s*(.+)$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ScenarioRecord:
    source_type: str
    source_label: str
    content: str


def parse_scenario(text: str) -> tuple[ScenarioRecord, ...]:
    """Parse one source-labelled record per line; unlabeled paragraphs become documents."""

    records: list[ScenarioRecord] = []
    for index, raw_block in enumerate(
        re.split(
            r"\n\s*\n|\n(?=(?:Slack|Jira|GitHub|Document)(?:\s+[A-Za-z0-9_-]+)?\s*:)", text.strip()
        ),
        start=1,
    ):
        block = " ".join(line.strip() for line in raw_block.splitlines() if line.strip())
        if not block:
            continue
        match = _SOURCE_LINE.match(block)
        if match is None:
            records.append(ScenarioRecord("document", f"document-{index}", block))
            continue
        source_type = match.group(1).lower()
        label = (
            match.group(2) or (f"document-{index}" if source_type == "document" else "default")
        ).lower()
        records.append(ScenarioRecord(source_type, label, match.group(3).strip()))
    if not records:
        raise ValueError("Scenario text must contain at least one non-empty record")
    if len(records) > 50:
        raise ValueError("A scenario run supports at most 50 records")
    return tuple(records)


def run_scenario(
    database_url: str,
    scenario_text: str,
    state_mode: Literal["clean", "existing"],
) -> dict[str, Any]:
    records = parse_scenario(scenario_text)
    run_id = f"run-{datetime.now(UTC).strftime('%Y%m%dT%H%M%S')}-{uuid.uuid4().hex[:8]}"
    tenant_id = TenantId(
        EXISTING_TENANT if state_mode == "existing" else f"tenant-er-report-{uuid.uuid4().hex}"
    )
    with psycopg.connect(database_url) as connection:
        apply_migrations(connection)

    def connect() -> psycopg.Connection[tuple[object, ...]]:
        return psycopg.connect(database_url)

    application = compose_runtime(
        connect,
        ScriptedProvider(()),
        entity_resolution_config=EntityResolutionRuntimeConfig(
            activation_id="company-scenario-workbench",
            activation_version="1",
            activation=EntityResolutionRuntimeActivation.QUALIFIED_ZERO_SEED,
        ),
    )
    assert application.entity_resolution is not None
    principal = PrincipalContext(
        tenant_id=tenant_id,
        principal_id=PrincipalId("er-report-user"),
        policy_version=1,
    )
    source_instances: dict[tuple[str, str], SourceInstanceId] = {}
    for record in records:
        key = (record.source_type, record.source_label)
        if key in source_instances:
            continue
        source_id = SourceInstanceId(f"er-ui-{record.source_type}-{record.source_label}")
        source_instances[key] = source_id
        application.evidence.register_source(
            SourceDescriptor(
                tenant_id=tenant_id,
                source_instance_id=source_id,
                descriptor_version=1,
                source_type=record.source_type,
                semantic_role="company scenario evidence",
                authority_notes="user-supplied ER workbench scenario",
                freshness_notes="immutable scenario run record",
                revision_capability=RevisionCapability.IMMUTABLE_EVENT,
            )
        )

    started_at = datetime.now(UTC)
    steps: list[dict[str, Any]] = []
    for sequence, record in enumerate(records, start=1):
        source_id = source_instances[(record.source_type, record.source_label)]
        item_id = f"{run_id}-{sequence}"
        candidate = EvidenceCandidate(
            tenant_id=tenant_id,
            source_instance_id=source_id,
            source_item_key=item_id,
            revision_key="1",
            kind=_evidence_kind(record.source_type),
            content=record.content,
            source_created_at=started_at + timedelta(seconds=sequence),
            source_updated_at=started_at + timedelta(seconds=sequence),
            source_locator=f"scenario://{run_id}/{sequence}",
            access=AccessLabel(tenant_id=tenant_id),
        )
        appended = application.evidence.append(candidate, f"{run_id}-append-{sequence}").evidence
        request = ProcessEvidenceResolutionRequest(
            tenant_id=tenant_id,
            evidence_id=appended.evidence_id,
            principal=principal,
        )
        step_started = perf_counter()
        result = application.entity_resolution.runtime.process(request)
        outcomes: list[dict[str, Any]] = []
        for outcome in result.receipt.outcomes:
            observation = application.entity_resolution.store.get_observation(
                tenant_id, outcome.observation_id, principal
            )
            assert observation is not None
            outcomes.append(
                {
                    "mention": observation.mention.text,
                    "span": [observation.mention.start, observation.mention.end],
                    "candidate_kinds": [item.value for item in observation.candidate_kinds],
                    "extraction_method": observation.extraction_method.value,
                    "native_reference": None
                    if observation.native_reference is None
                    else observation.native_reference.model_dump(mode="json"),
                    "disposition": outcome.disposition.value,
                    "resolution_state": outcome.resolution_state.value,
                    "object_ids": [str(item) for item in outcome.object_ids],
                    "provisional_identity_id": None
                    if outcome.provisional_identity_id is None
                    else str(outcome.provisional_identity_id),
                }
            )
        steps.append(
            {
                "sequence": sequence,
                "source_type": record.source_type,
                "source_instance": str(source_id),
                "content": record.content,
                "evidence_id": str(appended.evidence_id),
                "elapsed_ms": round((perf_counter() - step_started) * 1_000, 3),
                "outcomes": outcomes,
                "database_after_step": _counts(connect, tenant_id),
            }
        )

    final_tables = _final_tables(connect, tenant_id)
    receipt = {
        "report_version": "company-scenario-workbench-v1",
        "run_id": run_id,
        "created_at": datetime.now(UTC).isoformat(),
        "state_mode": state_mode,
        "tenant_id": str(tenant_id),
        "scenario_text": scenario_text,
        "steps": steps,
        "final_tables": final_tables,
        "summary": {
            "events": len(records),
            "mentions": sum(len(step["outcomes"]) for step in steps),
            "canonical_objects": len(final_tables["objects"]),
            "open_provisional_identities": sum(
                row["status"] == "open" for row in final_tables["provisional_identities"]
            ),
            "resolved_mentions": sum(
                outcome["resolution_state"] == "resolved"
                for step in steps
                for outcome in step["outcomes"]
            ),
            "ambiguous_mentions": sum(
                outcome["resolution_state"] == "ambiguous"
                for step in steps
                for outcome in step["outcomes"]
            ),
            "provider_calls": 0,
        },
    }
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    (RUNS_DIR / f"{run_id}.json").write_text(
        json.dumps(receipt, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8"
    )
    return receipt


def list_runs(limit: int = 20) -> list[dict[str, Any]]:
    if not RUNS_DIR.exists():
        return []
    receipts: list[dict[str, Any]] = []
    for path in sorted(RUNS_DIR.glob("run-*.json"), reverse=True)[:limit]:
        receipts.append(json.loads(path.read_text(encoding="utf-8")))
    return receipts


def _evidence_kind(source_type: str) -> EvidenceKind:
    return {
        "slack": EvidenceKind.MESSAGE,
        "jira": EvidenceKind.TICKET,
        "github": EvidenceKind.MESSAGE,
        "document": EvidenceKind.DOCUMENT,
    }[source_type]


def _counts(connect: Any, tenant_id: TenantId) -> dict[str, int]:
    queries = {
        "evidence": "SELECT count(*) FROM evidence.items WHERE tenant_id = %s",
        "mentions": (
            "SELECT count(*) FROM entity_resolution.mention_observations "
            "WHERE tenant_id = %s"
        ),
        "candidate_sets": (
            "SELECT count(*) FROM entity_resolution.candidate_sets WHERE tenant_id = %s"
        ),
        "provisionals": (
            "SELECT count(*) FROM entity_resolution.provisional_identities "
            "WHERE tenant_id = %s"
        ),
        "objects": "SELECT count(*) FROM objects.objects WHERE tenant_id = %s",
        "bindings": "SELECT count(*) FROM objects.evidence_binding_decisions WHERE tenant_id = %s",
    }
    with connect() as connection:
        return {
            name: int(connection.execute(query, (tenant_id,)).fetchone()[0])
            for name, query in queries.items()
        }


def _final_tables(connect: Any, tenant_id: TenantId) -> dict[str, list[dict[str, Any]]]:
    queries = {
        "objects": (
            "SELECT object_id, object_kind, canonical_name, object_version "
            "FROM objects.objects WHERE tenant_id = %s ORDER BY object_version"
        ),
        "source_references": (
            "SELECT object_id, source_instance_id, reference_namespace, reference_value "
            "FROM objects.object_source_refs WHERE tenant_id = %s "
            "ORDER BY source_instance_id, reference_namespace"
        ),
        "provisional_identities": (
            "SELECT p.provisional_identity_id, p.candidate_kind, p.proposed_name, "
            "d.status, d.canonical_object_id "
            "FROM entity_resolution.provisional_identities p "
            "JOIN entity_resolution.current_provisional_identity_decisions d "
            "USING (tenant_id, provisional_identity_id) WHERE p.tenant_id = %s "
            "ORDER BY p.created_at, p.provisional_identity_id"
        ),
    }
    result: dict[str, list[dict[str, Any]]] = {}
    with connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
        for name, query in queries.items():
            cursor.execute(query, (tenant_id,))
            result[name] = [dict(row) for row in cursor.fetchall()]
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--database-url", required=True)
    parser.add_argument("--scenario-file", type=Path, required=True)
    parser.add_argument("--state-mode", choices=("clean", "existing"), default="clean")
    args = parser.parse_args()
    print(
        json.dumps(
            run_scenario(args.database_url, args.scenario_file.read_text(), args.state_mode),
            default=str,
        )
    )


if __name__ == "__main__":
    main()
