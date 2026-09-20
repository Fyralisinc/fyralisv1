from __future__ import annotations

import argparse
import hashlib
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
from fyralis.app.compose import RuntimeApplication
from fyralis.entity_resolution import (
    EntityResolutionRuntimeActivation,
    EntityResolutionRuntimeConfig,
    ProcessEvidenceResolutionRequest,
)
from fyralis.entity_resolution.scenario_ai import (
    ScenarioAIMentionExtractor,
    ScenarioAIReceipt,
    ScenarioAIRecord,
    resolve_scenario_with_luna,
)
from fyralis.evidence import EvidenceCandidate, EvidenceKind, RevisionCapability, SourceDescriptor
from fyralis.foundation import (
    AccessLabel,
    ObjectId,
    PrincipalContext,
    PrincipalId,
    SourceInstanceId,
    TenantId,
)
from fyralis.objects import AddAliasRequest, RegisterObjectRequest, ResolutionKind
from fyralis.providers import ScriptedProvider
from scripts.migrate import apply_migrations

ROOT = Path(__file__).resolve().parents[1]
RUNS_DIR = ROOT / "artifacts/entity_resolution/company-scenario-runs"
EXISTING_TENANT = "tenant-er-report-existing"
_CONTEXT_MARKER = re.compile(r"^Known people include\b", re.IGNORECASE)
_SLACK = re.compile(r"^Slack\s+(#[^:]+):\s*(.+)$", re.IGNORECASE)
_JIRA = re.compile(r"^Jira\s+([A-Z][A-Z0-9]+-\d+):\s*(.+)$", re.IGNORECASE)
_GITHUB = re.compile(r"^GitHub\s+([^:]+):\s*(.+)$", re.IGNORECASE)
_DOCUMENT = re.compile(r"^Document\s+([^:]+):\s*(.+)$", re.IGNORECASE)
_SIMPLE_SOURCE = re.compile(r"^(Slack|Jira|GitHub|Document):\s*(.+)$", re.IGNORECASE)


@dataclass(frozen=True)
class ScenarioRecord:
    source_type: str
    source_instance: str
    source_item: str
    content: str


@dataclass(frozen=True)
class ParsedScenario:
    records: tuple[ScenarioRecord, ...]
    evaluation_context: str


def parse_scenario_document(text: str) -> ParsedScenario:
    """Separate source Evidence from the pasted evaluation context and preserve native IDs."""

    records: list[ScenarioRecord] = []
    context: list[str] = []
    in_context = False
    for index, raw_block in enumerate(re.split(r"\n\s*\n", text.strip()), start=1):
        block = " ".join(line.strip() for line in raw_block.splitlines() if line.strip())
        if not block:
            continue
        if _CONTEXT_MARKER.match(block):
            in_context = True
        if in_context:
            context.append(block)
            continue
        slack = _SLACK.match(block)
        jira = _JIRA.match(block)
        github = _GITHUB.match(block)
        document = _DOCUMENT.match(block)
        simple = _SIMPLE_SOURCE.match(block)
        if slack is not None:
            records.append(
                ScenarioRecord(
                    "slack",
                    "slack",
                    f"{_safe_key(slack.group(1), 'channel')}-{index}",
                    slack.group(2),
                )
            )
        elif jira is not None:
            issue_key = jira.group(1).upper()
            records.append(
                ScenarioRecord("jira", "jira", issue_key, f"{issue_key}. {jira.group(2)}")
            )
        elif github is not None:
            heading = github.group(1).strip()
            records.append(
                ScenarioRecord(
                    "github",
                    "github",
                    f"{_safe_key(heading, 'github')}-{index}",
                    f"{heading}. {github.group(2)}",
                )
            )
        elif document is not None:
            filename = document.group(1).strip()
            records.append(
                ScenarioRecord(
                    "document",
                    "documents",
                    _safe_key(filename, f"document-{index}"),
                    f"{filename}. {document.group(2)}",
                )
            )
        elif simple is not None:
            source_type = simple.group(1).lower()
            records.append(
                ScenarioRecord(
                    source_type,
                    "documents" if source_type == "document" else source_type,
                    f"{source_type}-{index}",
                    simple.group(2),
                )
            )
        else:
            records.append(ScenarioRecord("document", "documents", f"document-{index}", block))
    if not records:
        raise ValueError("Scenario text must contain at least one non-empty record")
    if len(records) > 50:
        raise ValueError("A scenario run supports at most 50 records")
    return ParsedScenario(tuple(records), "\n\n".join(context))


def parse_scenario(text: str) -> tuple[ScenarioRecord, ...]:
    return parse_scenario_document(text).records


def _safe_key(value: str, fallback: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")
    return normalized[:80] or fallback


def _command_token(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:24]


def _cannot_link_pairs(evaluation_context: str) -> tuple[tuple[str, str], ...]:
    marker = "Potential non-equivalences include"
    start = evaluation_context.find(marker)
    if start < 0:
        return ()
    paragraph = evaluation_context[start:].split("\n\n", 1)[0]
    body = paragraph.removeprefix(marker).strip(" :.")
    pairs: list[tuple[str, str]] = []
    for clause in body.split(";"):
        if "!=" not in clause:
            continue
        left, right = clause.split("!=", 1)
        pairs.append((left.strip(" ."), right.strip(" .")))
    return tuple(pairs)


def _materialize_qualified_clusters(
    application: RuntimeApplication,
    tenant_id: TenantId,
    principal: PrincipalContext,
    ai_receipt: ScenarioAIReceipt,
) -> tuple[dict[str, Any], ...]:
    """Apply only conflict-free, independently supported clusters through ObjectRegistry."""
    materialized: list[dict[str, Any]] = []
    for cluster in ai_receipt.clusters:
        if cluster.state != "canonical":
            continue
        resolution = application.objects.resolve(tenant_id, cluster.canonical_name, principal)
        if resolution.kind == ResolutionKind.AMBIGUOUS:
            materialized.append(
                {
                    "cluster_key": cluster.cluster_key,
                    "status": "skipped_ambiguous_existing_identity",
                    "object_id": None,
                }
            )
            continue
        if resolution.kind == ResolutionKind.RESOLVED:
            object_id = ObjectId(resolution.object_handles[0].token)
            existing = application.objects.get(tenant_id, object_id, principal)
            if existing is None or existing.kind != cluster.object_kind:
                materialized.append(
                    {
                        "cluster_key": cluster.cluster_key,
                        "status": "skipped_kind_conflict",
                        "object_id": None,
                    }
                )
                continue
            status = "reused_existing"
        else:
            mutation = application.objects.register(
                RegisterObjectRequest(
                    tenant_id=tenant_id,
                    kind=cluster.object_kind,
                    canonical_name=cluster.canonical_name,
                ),
                f"scenario-ai-register:{_command_token(f'{cluster.object_kind}:{cluster.canonical_name}')}",
            )
            object_id = mutation.object.object_id
            status = "created"
        applied_aliases: list[str] = []
        skipped_aliases: list[str] = []
        for alias in cluster.aliases:
            alias_resolution = application.objects.resolve(tenant_id, alias, principal)
            if alias_resolution.kind == ResolutionKind.RESOLVED:
                if alias_resolution.object_handles[0].token == str(object_id):
                    applied_aliases.append(alias)
                else:
                    skipped_aliases.append(alias)
                continue
            if alias_resolution.kind == ResolutionKind.AMBIGUOUS:
                skipped_aliases.append(alias)
                continue
            application.objects.add_alias(
                AddAliasRequest(tenant_id=tenant_id, object_id=object_id, alias=alias),
                (f"scenario-ai-alias:{_command_token(str(object_id))}:{_command_token(alias)}"),
            )
            applied_aliases.append(alias)
        materialized.append(
            {
                "cluster_key": cluster.cluster_key,
                "status": status,
                "object_id": str(object_id),
                "applied_aliases": applied_aliases,
                "skipped_aliases": skipped_aliases,
            }
        )
    return tuple(materialized)


def run_scenario(
    database_url: str,
    scenario_text: str,
    state_mode: Literal["clean", "existing"],
    *,
    enable_ai: bool = True,
) -> dict[str, Any]:
    parsed = parse_scenario_document(scenario_text)
    records = parsed.records
    run_id = f"run-{datetime.now(UTC).strftime('%Y%m%dT%H%M%S')}-{uuid.uuid4().hex[:8]}"
    tenant_id = TenantId(
        EXISTING_TENANT if state_mode == "existing" else f"tenant-er-report-{uuid.uuid4().hex}"
    )
    with psycopg.connect(database_url) as connection:
        apply_migrations(connection)

    def connect() -> psycopg.Connection[tuple[object, ...]]:
        return psycopg.connect(database_url)

    ai_records = tuple(
        ScenarioAIRecord(
            record_id=index,
            source_type=record.source_type,
            source_instance=record.source_instance,
            source_item=record.source_item,
            content=record.content,
        )
        for index, record in enumerate(records, start=1)
    )
    ai_receipt = (
        resolve_scenario_with_luna(
            ai_records,
            cannot_link_pairs=_cannot_link_pairs(parsed.evaluation_context),
        )
        if enable_ai
        else None
    )
    generic_extractor = (
        ScenarioAIMentionExtractor(ai_records, ai_receipt) if ai_receipt is not None else None
    )
    application = compose_runtime(
        connect,
        ScriptedProvider(()),
        entity_resolution_config=EntityResolutionRuntimeConfig(
            activation_id="company-scenario-workbench",
            activation_version="1",
            activation=EntityResolutionRuntimeActivation.QUALIFIED_ZERO_SEED,
        ),
        entity_resolution_generic_extractor=generic_extractor,
    )
    assert application.entity_resolution is not None
    principal = PrincipalContext(
        tenant_id=tenant_id,
        principal_id=PrincipalId("er-report-user"),
        policy_version=1,
    )
    materialized_clusters = (
        ()
        if ai_receipt is None
        else _materialize_qualified_clusters(application, tenant_id, principal, ai_receipt)
    )
    source_instances: dict[str, SourceInstanceId] = {}
    for record in records:
        if record.source_instance in source_instances:
            continue
        source_id = SourceInstanceId(f"er-ui-{record.source_instance}")
        source_instances[record.source_instance] = source_id
        application.evidence.register_source(
            SourceDescriptor(
                tenant_id=tenant_id,
                source_instance_id=source_id,
                descriptor_version=1,
                source_type=record.source_type,
                semantic_role="company scenario evidence",
                authority_notes="user-supplied ER workbench scenario",
                freshness_notes="immutable scenario run record",
                revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            )
        )

    started_at = datetime.now(UTC)
    steps: list[dict[str, Any]] = []
    revision_counts: dict[tuple[str, str], int] = {}
    for sequence, record in enumerate(records, start=1):
        source_id = source_instances[record.source_instance]
        item_id = f"{run_id}-{record.source_item}"
        revision_key = (str(source_id), item_id)
        revision_order = revision_counts.get(revision_key, 0) + 1
        revision_counts[revision_key] = revision_order
        candidate = EvidenceCandidate(
            tenant_id=tenant_id,
            source_instance_id=source_id,
            source_item_key=item_id,
            revision_key=str(revision_order),
            revision_order=revision_order,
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
                "source_item": record.source_item,
                "content": record.content,
                "evidence_id": str(appended.evidence_id),
                "elapsed_ms": round((perf_counter() - step_started) * 1_000, 3),
                "outcomes": outcomes,
                "database_after_step": _counts(connect, tenant_id),
            }
        )

    final_tables = _final_tables(connect, tenant_id)
    runtime_mentions = sum(len(step["outcomes"]) for step in steps)
    runtime_resolved = sum(
        outcome["resolution_state"] == "resolved" for step in steps for outcome in step["outcomes"]
    )
    ai_clusters = () if ai_receipt is None else ai_receipt.clusters
    canonical_cluster_keys = {
        cluster.cluster_key for cluster in ai_clusters if cluster.state == "canonical"
    }
    receipt = {
        "report_version": "company-scenario-workbench-v2",
        "run_id": run_id,
        "created_at": datetime.now(UTC).isoformat(),
        "state_mode": state_mode,
        "tenant_id": str(tenant_id),
        "scenario_text": scenario_text,
        "evaluation_context": parsed.evaluation_context,
        "ai_resolution": (None if ai_receipt is None else ai_receipt.model_dump(mode="json")),
        "ai_materialization": materialized_clusters,
        "steps": steps,
        "final_tables": final_tables,
        "runtime_summary": {
            "mentions": runtime_mentions,
            "resolved_mentions": runtime_resolved,
            "ambiguous_mentions": runtime_mentions - runtime_resolved,
            "canonical_objects": len(final_tables["objects"]),
            "open_provisional_identities": sum(
                row["status"] == "open" for row in final_tables["provisional_identities"]
            ),
        },
        "summary": {
            "events": len(records),
            "mentions": runtime_mentions,
            "canonical_objects": len(final_tables["objects"]),
            "qualified_clusters": len(canonical_cluster_keys),
            "open_provisional_identities": sum(
                row["status"] == "open" for row in final_tables["provisional_identities"]
            ),
            "resolved_mentions": runtime_resolved,
            "ambiguous_mentions": runtime_mentions - runtime_resolved,
            "provider_calls": 0 if ai_receipt is None else ai_receipt.provider_calls,
            "excluded_context_blocks": (
                0
                if not parsed.evaluation_context
                else len(re.split(r"\n\s*\n", parsed.evaluation_context))
            ),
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
            "SELECT count(*) FROM entity_resolution.mention_observations WHERE tenant_id = %s"
        ),
        "candidate_sets": (
            "SELECT count(*) FROM entity_resolution.candidate_sets WHERE tenant_id = %s"
        ),
        "provisionals": (
            "SELECT count(*) FROM entity_resolution.provisional_identities WHERE tenant_id = %s"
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
