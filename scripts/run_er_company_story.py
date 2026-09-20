from __future__ import annotations

import argparse
import json
from pathlib import Path
from time import perf_counter
from typing import Any

import psycopg
from psycopg.rows import dict_row

from fyralis.app import compose_runtime
from fyralis.entity_resolution import (
    EntityResolutionRuntimeActivation,
    EntityResolutionRuntimeConfig,
    ProcessEvidenceResolutionRequest,
)
from fyralis.evaluation.entity_resolution_scenario_quality import (
    EntityResolutionScenarioBenchmark,
)
from fyralis.evidence import RevisionCapability, SourceDescriptor
from fyralis.foundation import FrozenClock, SourceInstanceId
from fyralis.providers import ScriptedProvider
from scripts.migrate import apply_migrations

ROOT = Path(__file__).resolve().parents[1]
BENCHMARK = ROOT / "benchmarks/entity_resolution_scenarios_v2"
DEFAULT_OUTPUT = ROOT / "artifacts/entity_resolution/company-atlas-story-run-v1.json"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--database-url", required=True)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    receipt = run(args.database_url)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(receipt, indent=2, sort_keys=True, default=str) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(receipt["summary"], indent=2, sort_keys=True))


def run(database_url: str) -> dict[str, Any]:
    with psycopg.connect(database_url) as connection:
        apply_migrations(connection)

    def connect() -> psycopg.Connection[tuple[object, ...]]:
        return psycopg.connect(database_url)

    benchmark = EntityResolutionScenarioBenchmark.load(BENCHMARK)
    events = tuple(item for item in benchmark.events if item.scenario_id == "atlas-launch")
    oracle = {
        (item.event_id, item.start, item.end): item
        for item in benchmark.oracle.mentions
        if item.event_id in {event.event_id for event in events}
    }
    instant = events[0].evidence_candidate.source_created_at
    assert instant is not None
    application = compose_runtime(
        connect,
        ScriptedProvider(()),
        clock=FrozenClock(instant),
        entity_resolution_config=EntityResolutionRuntimeConfig(
            activation_id="company-atlas-story",
            activation_version="1",
            activation=EntityResolutionRuntimeActivation.QUALIFIED_ZERO_SEED,
        ),
    )
    assert application.entity_resolution is not None
    source_ids = {str(event.evidence_candidate.source_instance_id) for event in events}
    for source in benchmark.sources:
        if source.source_instance_id not in source_ids:
            continue
        application.evidence.register_source(
            SourceDescriptor(
                tenant_id=source.tenant_id,
                source_instance_id=SourceInstanceId(source.source_instance_id),
                descriptor_version=1,
                source_type=source.source_type,
                semantic_role="company collaboration evidence",
                authority_notes="frozen provider-free Atlas company scenario",
                freshness_notes="immutable scenario event",
                revision_capability=RevisionCapability(source.revision_capability),
            )
        )

    steps: list[dict[str, Any]] = []
    comparisons: list[dict[str, Any]] = []
    inputs: list[dict[str, Any]] = []
    for sequence, event in enumerate(events, start=1):
        appended = application.evidence.append(
            event.evidence_candidate,
            f"company-story-append-{event.event_id}",
        ).evidence
        request = ProcessEvidenceResolutionRequest(
            tenant_id=event.evidence_candidate.tenant_id,
            evidence_id=appended.evidence_id,
            principal=event.principal,
        )
        started = perf_counter()
        result = application.entity_resolution.runtime.process(request)
        elapsed_ms = round((perf_counter() - started) * 1_000, 3)
        input_item = {
            "sequence": sequence,
            "event_id": event.event_id,
            "source_type": next(
                source.source_type
                for source in benchmark.sources
                if source.source_instance_id == str(event.evidence_candidate.source_instance_id)
            ),
            "source_instance": str(event.evidence_candidate.source_instance_id),
            "content": event.evidence_candidate.content,
            "source_locator": event.evidence_candidate.source_locator,
            "recorded_evidence_id": str(appended.evidence_id),
        }
        inputs.append(input_item)
        outcomes = []
        for outcome in result.receipt.outcomes:
            observation = application.entity_resolution.store.get_observation(
                request.tenant_id,
                outcome.observation_id,
                request.principal,
            )
            assert observation is not None
            expected = oracle[(event.event_id, observation.mention.start, observation.mention.end)]
            actual_cluster = str(
                outcome.provisional_identity_id
                or (outcome.object_ids[0] if outcome.object_ids else outcome.observation_id)
            )
            actual = {
                "mention": observation.mention.text,
                "span": [observation.mention.start, observation.mention.end],
                "candidate_kinds": [item.value for item in observation.candidate_kinds],
                "extraction_method": observation.extraction_method.value,
                "native_reference": (
                    None
                    if observation.native_reference is None
                    else observation.native_reference.model_dump(mode="json")
                ),
                "disposition": outcome.disposition.value,
                "resolution_state": outcome.resolution_state.value,
                "object_ids": [str(item) for item in outcome.object_ids],
                "provisional_identity_id": (
                    None
                    if outcome.provisional_identity_id is None
                    else str(outcome.provisional_identity_id)
                ),
                "candidate_set_id": (
                    None if outcome.candidate_set_id is None else str(outcome.candidate_set_id)
                ),
                "cluster_key": actual_cluster,
            }
            outcomes.append(actual)
            comparisons.append(
                {
                    "event_id": event.event_id,
                    "source": input_item["source_type"],
                    "mention": observation.mention.text,
                    "expected_kind": expected.object_kind.value,
                    "actual_kinds": [item.value for item in observation.candidate_kinds],
                    "expected_dispositions": list(expected.allowed_dispositions),
                    "actual_disposition": outcome.disposition.value,
                    "expected_entity_key": expected.entity_key,
                    "actual_cluster_key": actual_cluster,
                    "pass": (
                        expected.object_kind in observation.candidate_kinds
                        and outcome.disposition.value in expected.allowed_dispositions
                    ),
                }
            )
        steps.append(
            {
                **input_item,
                "elapsed_ms": elapsed_ms,
                "replayed": result.replayed,
                "outcomes": outcomes,
                "database_after_step": _counts(connect),
            }
        )

    tenant_id = events[0].evidence_candidate.tenant_id
    telemetry = application.entity_resolution.runtime_store.telemetry(tenant_id)
    final_tables = _final_tables(connect)
    comparison_passes = sum(item["pass"] for item in comparisons)
    return {
        "report_version": "company-atlas-story-run-v1",
        "story": {
            "title": "The Atlas launch approval thread",
            "text": (
                "Maya coordinates the Atlas launch across the tools her company already uses. "
                "A Slack approval starts the thread, Jira marks ATLAS-42 ready, GitHub records "
                "Maya approving pull request 17, and two independently stored launch briefs say "
                "that Maya Chen approved Atlas. All five records discuss the same launch, but "
                "only source-native identifiers are authoritative across applications; repeated "
                "plain names must earn promotion through independent Evidence."
            ),
            "important_boundary": (
                "The scenario intentionally has no connector-verified bridge between Slack U100, "
                "GitHub gh-100, and the plain name Maya Chen. Conservative separation is expected."
            ),
        },
        "runtime": {
            "activation": "qualified_zero_seed",
            "promotion_mode": "legacy_v3",
            "provider_calls": 0,
            "started_from_empty_registry": True,
        },
        "inputs": inputs,
        "steps": steps,
        "comparison": comparisons,
        "final_tables": final_tables,
        "summary": {
            "events": len(events),
            "mentions": len(comparisons),
            "expected_actual_passes": comparison_passes,
            "expected_actual_failures": len(comparisons) - comparison_passes,
            "canonical_objects": len(final_tables["objects"]),
            "open_provisional_identities": sum(
                row["status"] == "open" for row in final_tables["provisional_identities"]
            ),
            "telemetry": telemetry.model_dump(mode="json"),
        },
    }


def _counts(connect: Any) -> dict[str, int]:
    with connect() as connection:
        row = connection.execute(
            """
            SELECT
                (SELECT count(*) FROM evidence.items),
                (SELECT count(*) FROM entity_resolution.mention_observations),
                (SELECT count(*) FROM entity_resolution.candidate_sets),
                (SELECT count(*) FROM entity_resolution.provisional_identities),
                (SELECT count(*) FROM objects.objects),
                (SELECT count(*) FROM objects.evidence_binding_decisions)
            """
        ).fetchone()
    assert row is not None
    return dict(
        zip(
            ("evidence", "mentions", "candidate_sets", "provisionals", "objects", "bindings"),
            row,
            strict=True,
        )
    )


def _final_tables(connect: Any) -> dict[str, list[dict[str, Any]]]:
    queries = {
        "objects": (
            "SELECT object_id, object_kind, canonical_name, object_version "
            "FROM objects.objects ORDER BY object_version"
        ),
        "source_references": (
            "SELECT object_id, source_instance_id, reference_namespace, reference_value "
            "FROM objects.object_source_refs ORDER BY source_instance_id, reference_namespace"
        ),
        "bindings": (
            "SELECT d.evidence_id, d.mention_text, d.resolution_kind, o.object_id "
            "FROM objects.evidence_binding_decisions d "
            "LEFT JOIN objects.evidence_binding_objects o USING (tenant_id, binding_id) "
            "ORDER BY d.binding_sequence"
        ),
        "provisional_identities": (
            "SELECT p.provisional_identity_id, p.candidate_kind, p.proposed_name, d.status, "
            "d.canonical_object_id FROM entity_resolution.provisional_identities p "
            "JOIN entity_resolution.current_provisional_identity_decisions d "
            "USING (tenant_id, provisional_identity_id) "
            "ORDER BY p.created_at, p.provisional_identity_id"
        ),
        "candidate_sets": (
            "SELECT observation_id, candidate_count, object_scan_truncated, candidates_json, "
            "hard_conflicts_json FROM entity_resolution.candidate_sets ORDER BY recorded_at"
        ),
    }
    result: dict[str, list[dict[str, Any]]] = {}
    with connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
        for name, query in queries.items():
            cursor.execute(query)
            result[name] = [dict(row) for row in cursor.fetchall()]
    return result


if __name__ == "__main__":
    main()
