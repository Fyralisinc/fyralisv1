from __future__ import annotations

import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter

import pytest
from psycopg import Connection

from fyralis.app import compose_runtime
from fyralis.entity_resolution import (
    EntityResolutionRuntimeActivation,
    EntityResolutionRuntimeConfig,
    EntityResolutionRuntimeDisposition,
    EvidenceNotAccessible,
    ProcessEvidenceResolutionRequest,
)
from fyralis.evaluation.entity_resolution_scenario_quality import (
    EntityResolutionScenarioBenchmark,
    ScenarioPrediction,
    ScenarioSubmission,
    score_scenario_submission,
)
from fyralis.evidence import RevisionCapability
from fyralis.foundation import FrozenClock
from fyralis.objects import normalize_alias
from fyralis.providers import ScriptedProvider
from tests.evidence.conftest import source_descriptor

ROOT = Path(__file__).resolve().parents[2] / "benchmarks" / "entity_resolution_scenarios_v1"


@pytest.mark.postgres
def test_zero_seed_company_scenarios_pass_quality_and_safety(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant,
) -> None:
    benchmark = EntityResolutionScenarioBenchmark.load(ROOT)
    application = compose_runtime(
        connection_factory,
        ScriptedProvider(()),
        clock=FrozenClock(instant),
        entity_resolution_config=EntityResolutionRuntimeConfig(
            activation_id="scenario-quality-zero-seed",
            activation_version="1",
            activation=EntityResolutionRuntimeActivation.QUALIFIED_ZERO_SEED,
        ),
    )
    assert application.entity_resolution is not None
    for source in benchmark.sources:
        application.evidence.register_source(
            source_descriptor(
                source.tenant_id,
                source.source_instance_id,
                RevisionCapability(source.revision_capability),
            ).model_copy(update={"source_type": source.source_type})
        )

    predictions: list[ScenarioPrediction] = []
    elapsed_by_event: list[float] = []
    results_by_event = {}
    for event in benchmark.events:
        appended = application.evidence.append(
            event.evidence_candidate,
            f"scenario-append-{event.event_id}",
        ).evidence
        request = ProcessEvidenceResolutionRequest(
            tenant_id=event.evidence_candidate.tenant_id,
            evidence_id=appended.evidence_id,
            principal=event.principal,
        )
        started = perf_counter()
        if event.event_id == "SQ020":
            with pytest.raises(EvidenceNotAccessible):
                application.entity_resolution.runtime.process(request)
            continue
        result = application.entity_resolution.runtime.process(request)
        elapsed_by_event.append(perf_counter() - started)
        results_by_event[event.event_id] = (request, result)
        for outcome in result.receipt.outcomes:
            observation = application.entity_resolution.store.get_observation(
                request.tenant_id,
                outcome.observation_id,
                request.principal,
            )
            assert observation is not None
            entity_key = _runtime_entity_key(event.event_id, observation)
            cluster_key = (
                str(outcome.object_ids[0])
                if outcome.object_ids
                else str(outcome.provisional_identity_id or observation.observation_id)
            )
            automatic = outcome.disposition in {
                EntityResolutionRuntimeDisposition.EXACT_LINKED,
                EntityResolutionRuntimeDisposition.CONTEXTUAL_LINKED,
                EntityResolutionRuntimeDisposition.PROMOTED,
            }
            predictions.append(
                ScenarioPrediction(
                    event_id=event.event_id,
                    start=observation.mention.start,
                    end=observation.mention.end,
                    candidate_kinds=observation.candidate_kinds,
                    disposition=outcome.disposition.value,
                    cluster_key=cluster_key,
                    predicted_entity_key=entity_key if automatic else None,
                    candidate_entity_keys=(entity_key,),
                )
            )

    # Replay and same-job concurrency must return the identical terminal receipt.
    replay_request, first = results_by_event["SQ001"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        replayed = tuple(
            pool.map(application.entity_resolution.runtime.process, (replay_request,) * 2)
        )
    assert all(item.receipt == first.receipt for item in replayed)
    assert all(item.replayed for item in replayed)

    score = score_scenario_submission(
        benchmark,
        ScenarioSubmission(
            benchmark_version=benchmark.manifest.benchmark_version,
            runtime_mode="qualified_zero_seed",
            predictions=tuple(predictions),
        ),
    )
    telemetry = application.entity_resolution.runtime_store.telemetry(
        benchmark.events[0].evidence_candidate.tenant_id
    )

    assert score.passed is True, (
        score.model_dump(mode="json"),
        tuple(item.model_dump(mode="json") for item in predictions),
    )
    assert score.metrics.false_auto_links == 0
    assert score.metrics.false_merges == 0
    assert score.metrics.unauthorized_exposures == 0
    assert score.metrics.provisional_leaks == 0
    assert telemetry.total_jobs == 19
    assert telemetry.running_jobs == 0
    assert telemetry.promotions == 10
    assert telemetry.open_provisionals == 4
    assert max(elapsed_by_event) < 5.0
    with connection_factory() as measurement_connection:
        growth_row = measurement_connection.execute(
            """
            SELECT
                (SELECT count(*) FROM evidence.items),
                (SELECT count(*) FROM objects.objects),
                (SELECT count(*) FROM entity_resolution.extraction_receipts),
                (SELECT count(*) FROM entity_resolution.mention_observations),
                (SELECT count(*) FROM entity_resolution.candidate_sets),
                (SELECT count(*) FROM entity_resolution.contextual_shadow_receipts),
                (SELECT count(*) FROM entity_resolution.provisional_identities),
                (SELECT count(*) FROM entity_resolution.runtime_jobs),
                pg_database_size(current_database())
            """
        ).fetchone()
    assert growth_row is not None
    growth_keys = (
        "evidence_items",
        "objects",
        "extraction_receipts",
        "mention_observations",
        "candidate_sets",
        "shadow_receipts",
        "provisional_identities",
        "runtime_jobs",
        "database_bytes",
    )
    growth = dict(zip(growth_keys, growth_row, strict=True))
    assert growth["objects"] == 10
    assert growth["runtime_jobs"] == 19
    ordered_elapsed = sorted(elapsed_by_event)
    p95_elapsed = ordered_elapsed[max(0, round(0.95 * len(ordered_elapsed)) - 1)]
    print(
        "ER_SCENARIO_MEASUREMENT="
        + json.dumps(
            {
                "events_processed": len(elapsed_by_event),
                "max_ms": round(max(elapsed_by_event) * 1000, 3),
                "mean_ms": round(sum(elapsed_by_event) * 1000 / len(elapsed_by_event), 3),
                "p95_ms": round(p95_elapsed * 1000, 3),
                "total_ms": round(sum(elapsed_by_event) * 1000, 3),
                "metrics": score.metrics.model_dump(mode="json"),
                "row_growth": growth,
                "telemetry": telemetry.model_dump(mode="json"),
            },
            sort_keys=True,
        )
    )


@pytest.mark.postgres
@pytest.mark.parametrize(
    "activation",
    (
        EntityResolutionRuntimeActivation.EXACT_ONLY,
        EntityResolutionRuntimeActivation.QUALIFIED_CONTEXTUAL,
    ),
)
def test_scenario_native_identity_stays_unresolved_in_rollback_modes(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant,
    activation: EntityResolutionRuntimeActivation,
) -> None:
    benchmark = EntityResolutionScenarioBenchmark.load(ROOT)
    event = benchmark.events[0]
    source = next(
        item
        for item in benchmark.sources
        if item.source_instance_id == str(event.evidence_candidate.source_instance_id)
    )
    application = compose_runtime(
        connection_factory,
        ScriptedProvider(()),
        clock=FrozenClock(instant),
        entity_resolution_config=EntityResolutionRuntimeConfig(
            activation_id=f"scenario-{activation.value}",
            activation_version="1",
            activation=activation,
        ),
    )
    assert application.entity_resolution is not None
    application.evidence.register_source(
        source_descriptor(
            source.tenant_id,
            source.source_instance_id,
            RevisionCapability.IMMUTABLE_EVENT,
        ).model_copy(update={"source_type": source.source_type})
    )
    appended = application.evidence.append(
        event.evidence_candidate,
        f"scenario-{activation.value}-append",
    ).evidence

    result = application.entity_resolution.runtime.process(
        ProcessEvidenceResolutionRequest(
            tenant_id=event.evidence_candidate.tenant_id,
            evidence_id=appended.evidence_id,
            principal=event.principal,
        )
    )

    assert result.receipt.outcomes[0].disposition == (EntityResolutionRuntimeDisposition.UNRESOLVED)
    assert result.receipt.outcomes[0].object_ids == ()
    assert (
        application.entity_resolution.runtime_store.telemetry(
            event.evidence_candidate.tenant_id
        ).promotions
        == 0
    )


def _runtime_entity_key(event_id, observation) -> str:
    if observation.native_reference is not None:
        reference = observation.native_reference
        return f"native:{reference.source_instance_id}:{reference.namespace}:{reference.value}"
    if len(observation.candidate_kinds) == 1 and (observation.candidate_kinds[0].value == "person"):
        return (
            f"surface:{observation.candidate_kinds[0].value}:"
            f"{normalize_alias(observation.mention.text)}"
        )
    return f"observation:{event_id}:{observation.mention.start}"
