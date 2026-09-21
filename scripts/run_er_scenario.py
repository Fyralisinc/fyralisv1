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
    AmbiguityDispatchPolicy,
    CodexLunaEntityResolutionAdjudicator,
    EntityResolutionRuntimeActivation,
    EntityResolutionRuntimeConfig,
    ProcessEvidenceResolutionRequest,
    PromotionAssessmentMode,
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

    adjudicator = CodexLunaEntityResolutionAdjudicator() if enable_ai else None
    application = compose_runtime(
        connect,
        ScriptedProvider(()),
        entity_resolution_config=EntityResolutionRuntimeConfig(
            activation_id="company-scenario-workbench",
            activation_version="1",
            activation=EntityResolutionRuntimeActivation.QUALIFIED_ZERO_SEED,
            promotion_assessment_mode=PromotionAssessmentMode.CSEP_SHADOW,
        ),
        entity_resolution_adjudicator=adjudicator,
        entity_resolution_ambiguity_policy=AmbiguityDispatchPolicy(
            policy_id="production-bounded-isolated-ambiguity",
            policy_version="1",
            minimum_pending_count=8,
            maximum_oldest_age_seconds=300,
            maximum_batch_size=16,
        ),
    )
    assert application.entity_resolution is not None
    principal = PrincipalContext(
        tenant_id=tenant_id,
        principal_id=PrincipalId("er-report-user"),
        policy_version=1,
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

    dispatch_reports: list[dict[str, Any]] = []
    if application.entity_resolution.ambiguity_dispatcher is not None:
        while True:
            report = application.entity_resolution.ambiguity_dispatcher.dispatch_due(
                tenant_id,
                principal,
                force=True,
            )
            dispatch_reports.append(report.model_dump(mode="json"))
            application.entity_resolution.ambiguity_effects.route_pending(
                tenant_id,
                principal,
            )
            if report.attempted == 0:
                break

    final_tables = _final_tables(connect, tenant_id)
    resolution_rows = _resolution_rows(connect, tenant_id)
    final_counts = _counts(connect, tenant_id)
    runtime_mentions = len(resolution_rows)
    runtime_resolved = sum(row["resolution_state"] == "resolved" for row in resolution_rows)
    provider_calls = final_counts["llm_calls"]
    promoted = [
        row for row in final_tables["provisional_identities"] if row["status"] == "promoted"
    ]
    categories: dict[str, int] = {}
    for row in final_tables["objects"]:
        categories[row["object_kind"]] = categories.get(row["object_kind"], 0) + 1
    receipt = {
        "report_version": "production-er-qualification-v3",
        "run_id": run_id,
        "created_at": datetime.now(UTC).isoformat(),
        "state_mode": state_mode,
        "tenant_id": str(tenant_id),
        "scenario_text": scenario_text,
        "evaluation_context": parsed.evaluation_context,
        "llm": {
            "enabled": enable_ai,
            "model_id": None if adjudicator is None else adjudicator.model_id,
            "provider_calls": provider_calls,
            "csep_assessments": final_counts["csep_assessments"],
            "dispatch_reports": dispatch_reports,
        },
        "steps": steps,
        "resolution_rows": resolution_rows,
        "final_tables": final_tables,
        "runtime_summary": {
            "mentions": runtime_mentions,
            "resolved_mentions": runtime_resolved,
            "ambiguous_mentions": runtime_mentions - runtime_resolved,
            "canonical_objects": len(final_tables["objects"]),
            "canonical_object_categories": categories,
            "provisional_identities": len(final_tables["provisional_identities"]),
            "promoted_provisional_identities": len(promoted),
            "ambiguous_objects": runtime_mentions - runtime_resolved,
            "csep_assessments": final_counts["csep_assessments"],
            "open_provisional_identities": sum(
                row["status"] == "open" for row in final_tables["provisional_identities"]
            ),
        },
        "summary": {
            "events": len(records),
            "mentions": runtime_mentions,
            "canonical_objects": len(final_tables["objects"]),
            "canonical_object_categories": categories,
            "provisional_identities": len(final_tables["provisional_identities"]),
            "promoted_provisional_identities": len(promoted),
            "ambiguous_objects": runtime_mentions - runtime_resolved,
            "open_provisional_identities": sum(
                row["status"] == "open" for row in final_tables["provisional_identities"]
            ),
            "resolved_mentions": runtime_resolved,
            "ambiguous_mentions": runtime_mentions - runtime_resolved,
            "provider_calls": provider_calls,
            "csep_assessments": final_counts["csep_assessments"],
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
        "llm_calls": (
            "SELECT count(*) FROM entity_resolution.ambiguity_attempts aa "
            "JOIN entity_resolution.ambiguity_cases ac USING (tenant_id, ambiguity_case_id) "
            "WHERE aa.tenant_id = %s AND NOT ac.has_hard_conflict "
            "AND ac.candidate_search_complete"
        ),
        "csep_assessments": (
            "SELECT count(*) FROM entity_resolution.promotion_assessments WHERE tenant_id = %s"
        ),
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
        "aliases": (
            "SELECT object_id, alias, normalized_alias FROM objects.current_object_aliases "
            "WHERE tenant_id = %s ORDER BY object_id, normalized_alias"
        ),
        "source_references": (
            "SELECT object_id, source_instance_id, reference_namespace, reference_value "
            "FROM objects.object_source_refs WHERE tenant_id = %s "
            "ORDER BY source_instance_id, reference_namespace"
        ),
        "provisional_identities": (
            "SELECT p.provisional_identity_id, p.candidate_kind, p.proposed_name, "
            "d.status, d.canonical_object_id, d.resolution_operation_id, "
            "coalesce(stats.observation_count, 0) AS observation_count, "
            "coalesce(stats.evidence_count, 0) AS evidence_count, "
            "coalesce(stats.source_instance_count, 0) AS source_instance_count, "
            "op.authorization_basis, op.promotion_assessment_id "
            "FROM entity_resolution.provisional_identities p "
            "JOIN entity_resolution.current_provisional_identity_decisions d "
            "USING (tenant_id, provisional_identity_id) "
            "LEFT JOIN entity_resolution.provisional_resolution_operations op "
            "ON op.tenant_id = d.tenant_id "
            "AND op.resolution_operation_id = d.resolution_operation_id "
            "LEFT JOIN LATERAL ("
            "SELECT count(*) AS observation_count, "
            "count(DISTINCT po.evidence_id) AS evidence_count, "
            "count(DISTINCT ei.source_instance_id) AS source_instance_count "
            "FROM entity_resolution.provisional_identity_observations po "
            "JOIN evidence.items ei USING (tenant_id, evidence_id) "
            "WHERE po.tenant_id = p.tenant_id "
            "AND po.provisional_identity_id = p.provisional_identity_id"
            ") stats ON true WHERE p.tenant_id = %s "
            "ORDER BY p.created_at, p.provisional_identity_id"
        ),
        "promotion_assessments": (
            "SELECT assessment_id, provisional_identity_id, mode, decision, reason_codes, "
            "cohesion_lower_micro_nats, effective_root_numerator, effective_root_denominator, "
            "source_diversity_numerator, source_diversity_denominator, assessment_digest "
            "FROM entity_resolution.promotion_assessments WHERE tenant_id = %s "
            "ORDER BY recorded_at, assessment_id"
        ),
    }
    result: dict[str, list[dict[str, Any]]] = {}
    with connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
        for name, query in queries.items():
            cursor.execute(query, (tenant_id,))
            result[name] = [dict(row) for row in cursor.fetchall()]
    return result


def _resolution_rows(connect: Any, tenant_id: TenantId) -> list[dict[str, Any]]:
    query = """
        SELECT mo.observation_id, mo.evidence_id, sd.source_type, ei.source_item_key,
               mo.mention_text, mo.candidate_kinds, mo.extraction_method,
               CASE WHEN bd.resolution_kind = 'resolved'
                         OR effect.result_json->>'state' = 'resolved'
                    THEN 'resolved' ELSE 'ambiguous' END
                   AS resolution_state,
               bd.binding_id, bd.resolution_basis, obj.object_id, obj.canonical_name,
               obj.object_kind, provisional.provisional_identity_id,
               provisional.proposed_name AS provisional_name,
               provisional.status AS provisional_status,
               ambiguity.ambiguity_case_id, ambiguity.reasons AS ambiguity_reasons,
               ambiguity.candidate_references_json AS ambiguity_candidates,
               effect.result_json AS ambiguity_effect
        FROM entity_resolution.mention_observations mo
        JOIN evidence.items ei
          ON ei.tenant_id = mo.tenant_id AND ei.evidence_id = mo.evidence_id
        JOIN evidence.source_descriptors sd
          ON sd.tenant_id = ei.tenant_id
         AND sd.source_instance_id = ei.source_instance_id
         AND sd.descriptor_version = ei.source_descriptor_version
        LEFT JOIN objects.current_evidence_bindings ceb
          ON ceb.tenant_id = mo.tenant_id AND ceb.evidence_id = mo.evidence_id
         AND ceb.mention_start = mo.mention_start AND ceb.mention_end = mo.mention_end
        LEFT JOIN objects.evidence_binding_decisions bd
          ON bd.tenant_id = ceb.tenant_id AND bd.binding_id = ceb.binding_id
        LEFT JOIN objects.evidence_binding_objects bo
          ON bo.tenant_id = bd.tenant_id AND bo.binding_id = bd.binding_id AND bo.ordinal = 0
        LEFT JOIN objects.objects obj
          ON obj.tenant_id = bo.tenant_id AND obj.object_id = bo.object_id
        LEFT JOIN LATERAL (
            SELECT p.provisional_identity_id, p.proposed_name, d.status
            FROM entity_resolution.provisional_identity_observations po
            JOIN entity_resolution.provisional_identities p
              ON p.tenant_id = po.tenant_id
             AND p.provisional_identity_id = po.provisional_identity_id
            JOIN entity_resolution.current_provisional_identity_decisions d
              ON d.tenant_id = p.tenant_id
             AND d.provisional_identity_id = p.provisional_identity_id
            WHERE po.tenant_id = mo.tenant_id AND po.observation_id = mo.observation_id
            ORDER BY po.recorded_at DESC LIMIT 1
        ) provisional ON true
        LEFT JOIN LATERAL (
            SELECT ac.ambiguity_case_id, ac.reasons, ac.candidate_references_json
            FROM entity_resolution.ambiguity_cases ac
            WHERE ac.tenant_id = mo.tenant_id AND ac.observation_id = mo.observation_id
            ORDER BY ac.created_at DESC LIMIT 1
        ) ambiguity ON true
        LEFT JOIN entity_resolution.ambiguity_effects effect
          ON effect.tenant_id = mo.tenant_id
         AND effect.ambiguity_case_id = ambiguity.ambiguity_case_id
        WHERE mo.tenant_id = %s
        ORDER BY ei.evidence_sequence, mo.ordinal
    """
    with connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(query, (tenant_id,))
        return [dict(row) for row in cursor.fetchall()]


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
