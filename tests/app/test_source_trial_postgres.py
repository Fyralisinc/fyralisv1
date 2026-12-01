import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import perf_counter

import psycopg
import pytest
from psycopg import Connection

from fyralis.app.source_trial import (
    TrialActorLabelV1,
    TrialEntitySeedV1,
    TrialGroundingCatalogV1,
    TrialImportLimitsV1,
    TrialSourceImportError,
    TrialSourceImporterV1,
)
from fyralis.connectors.runtime import (
    TrialCaptureAuthorityV1,
    TrialCaptureManifestV1,
    TrialObservationSpool,
)
from fyralis.foundation import FrozenClock
from fyralis.ingestion import NormalizedObservationV1
from fyralis.objects import ObjectKind
from tests.ingestion.test_trial_adapter import notion_observation
from tests.ingestion.test_trial_observation import observation


def _manifest(value: NormalizedObservationV1, source_type: str) -> TrialCaptureManifestV1:
    authority = value.authority_assertion
    marker = (
        "c"
        if source_type == "slack"
        and authority.tenant_id == "tenant-café"
        and authority.source_instance_id != "slack:second"
        else "d"
        if source_type == "notion"
        else "e"
    )
    return TrialCaptureManifestV1(
        authority=TrialCaptureAuthorityV1(
            tenant_id=authority.tenant_id,
            source_instance_id=authority.source_instance_id,
            connector_installation_id=authority.connector_installation_id,
            installation_generation=authority.installation_generation,
            configuration_digest=marker * 64,
        ),
        source_type=source_type,
        resource_ids=(f"fixture:{source_type}",),
        receipt_digests=(marker * 64,),
        raw_object_digests=(marker * 64,),
        capture_digest=marker * 64,
    )


def _slack_observation(ordinal: int) -> NormalizedObservationV1:
    base = observation()
    timestamp = f"1704067{ordinal:03d}.000000"
    instant = datetime(2024, 1, 1, tzinfo=UTC) + timedelta(seconds=ordinal)
    return NormalizedObservationV1.model_validate(
        {
            **base.model_dump(mode="python"),
            "provider_item_id": f"C1:{timestamp}",
            "provider_revision_id": timestamp,
            "immutable_event_id": f"slack:C1:{timestamp}:{timestamp}",
            "payload": base.payload.model_copy(
                update={"message_timestamp": timestamp, "text": f"Synthetic message {ordinal}"}
            ),
            "source_created_at": instant,
            "source_updated_at": instant,
            "source_locator": f"slack://T1/C1/{timestamp}",
        },
        strict=True,
    )


def _large_notion_observation() -> NormalizedObservationV1:
    value = notion_observation()
    block = value.payload.blocks[-1].model_copy(update={"text": "x" * 9_000})
    return NormalizedObservationV1.model_validate(
        {
            **value.model_dump(mode="python"),
            "payload": value.payload.model_copy(update={"blocks": (block,)}),
        },
        strict=True,
    )


def _spool(root: Path, values: tuple[NormalizedObservationV1, ...]) -> TrialObservationSpool:
    spool = TrialObservationSpool(root, _manifest(values[0], values[0].source_type))
    for value in values:
        spool.stage(value)
    spool.seal(skips=(), truncations=())
    return spool


def _counts(postgres_database_url: str) -> dict[str, int]:
    queries = {
        "evidence": "SELECT count(*) FROM evidence.items",
        "objects": "SELECT count(*) FROM objects.objects",
        "bindings": "SELECT count(*) FROM objects.current_evidence_bindings",
        "routes": "SELECT count(*) FROM evidence.route_outbox",
        "document_routes": "SELECT count(*) FROM evidence.document_route_outbox",
    }
    with psycopg.connect(postgres_database_url) as connection:
        return {
            name: int(connection.execute(query).fetchone()[0])  # type: ignore[index]
            for name, query in queries.items()
        }


def test_trial_import_replays_with_exact_bindings_routes_and_content_free_receipt(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
    tmp_path: Path,
) -> None:
    slack = _spool(tmp_path / "slack", (_slack_observation(1), _slack_observation(2)))
    notion = _spool(tmp_path / "notion", (_large_notion_observation(),))
    importer = TrialSourceImporterV1(connection_factory, clock=FrozenClock(instant))
    limits = TrialImportLimitsV1(
        max_observations=10,
        max_evidence=20,
        cohort_size=3,
        assimilation_batch_size=2,
        import_workers=2,
    )

    first = importer.run((notion, slack), tmp_path / "first.json", limits=limits)
    first_counts = _counts(postgres_database_url)
    second = importer.run((slack, notion), tmp_path / "replay.json", limits=limits)

    assert first == second
    assert (tmp_path / "first.json").read_bytes() == (tmp_path / "replay.json").read_bytes()
    assert first.observation_count == 3
    assert first.evidence_count == 4
    assert first.schema_version == "trial-canonical-import-v2"
    assert first.object_count == 4
    assert first.binding_count == 8
    assert first.container_binding_count == 4
    assert first.actor_binding_count == 4
    assert first.entity_binding_count == 0
    assert first.released_document_routes == 1
    assert first.pending_routes == 4
    assert first.planned_batches == 2
    assert {item.source_type for item in first.source_summaries} == {"slack", "notion"}
    assert all(item.earliest_source_at <= item.latest_source_at for item in first.source_summaries)
    assert {item.source_type for item in first.cohort} == {"slack", "notion"}
    assert (
        first_counts
        == _counts(postgres_database_url)
        == {
            "evidence": 4,
            "objects": 4,
            "bindings": 8,
            "routes": 4,
            "document_routes": 1,
        }
    )
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT count(*) FROM objects.evidence_binding_decisions "
            "WHERE resolution_kind = 'resolved'"
        ).fetchone() == (8,)
        assert connection.execute(
            "SELECT count(*) FROM evidence.document_route_outbox WHERE status = 'published'"
        ).fetchone() == (1,)
    receipt_text = (tmp_path / "first.json").read_text(encoding="utf-8")
    assert "Synthetic message" not in receipt_text
    assert "xxxxxxxxxx" not in receipt_text
    assert json.loads(receipt_text)["corpus_digest"] == first.corpus_digest


def test_trial_import_preflights_bounds_before_writes_and_resumes_after_append(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
    tmp_path: Path,
) -> None:
    spool = _spool(tmp_path / "spool", (_slack_observation(1), _slack_observation(2)))
    importer = TrialSourceImporterV1(connection_factory, clock=FrozenClock(instant))
    malformed_actor = _slack_observation(4).model_copy(update={"author_locator": "external:U4"})
    with pytest.raises(TrialSourceImportError, match="author locator"):
        importer.run(
            (_spool(tmp_path / "malformed-actor", (malformed_actor,)),),
            tmp_path / "malformed-actor.json",
        )
    assert _counts(postgres_database_url)["objects"] == 0
    other_tenant = _slack_observation(3).model_copy(
        update={
            "authority_assertion": _slack_observation(3).authority_assertion.model_copy(
                update={"tenant_id": "tenant-other"}
            )
        }
    )
    other_spool = _spool(tmp_path / "other-tenant", (other_tenant,))
    with pytest.raises(TrialSourceImportError, match="cross tenants"):
        importer.run((spool, other_spool), tmp_path / "cross-tenant.json")
    assert _counts(postgres_database_url)["evidence"] == 0
    with pytest.raises(TrialSourceImportError, match="Evidence bound"):
        importer.run(
            (spool,),
            tmp_path / "bounded.json",
            limits=TrialImportLimitsV1(max_observations=10, max_evidence=1, cohort_size=1),
        )
    assert _counts(postgres_database_url)["evidence"] == 0

    def interrupt(stage: str) -> None:
        if stage == "evidence_appended":
            raise RuntimeError("injected stop")

    with pytest.raises(RuntimeError, match="injected stop"):
        TrialSourceImporterV1(
            connection_factory,
            clock=FrozenClock(instant),
            after_stage=interrupt,
        ).run((spool,), tmp_path / "interrupted.json")
    assert _counts(postgres_database_url)["evidence"] == 1

    receipt = importer.run((spool,), tmp_path / "resumed.json")
    assert receipt.evidence_count == 2
    assert receipt.binding_count == 4
    assert _counts(postgres_database_url)["evidence"] == 2


def test_trial_import_handles_a_bounded_large_synthetic_spool(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    spool = _spool(tmp_path / "large", tuple(_slack_observation(index) for index in range(200)))
    started = perf_counter()
    receipt = TrialSourceImporterV1(connection_factory, clock=FrozenClock(instant)).run(
        (spool,),
        tmp_path / "large-receipt.json",
        limits=TrialImportLimitsV1(
            max_observations=200,
            max_evidence=200,
            cohort_size=25,
            assimilation_batch_size=10,
            import_workers=8,
        ),
    )

    assert receipt.observation_count == 200
    assert receipt.evidence_count == 200
    assert receipt.binding_count == 400
    assert receipt.planned_batches == 20
    assert perf_counter() - started < 12


def test_trial_import_source_scopes_actors_and_exactly_binds_curated_entities(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
    tmp_path: Path,
) -> None:
    first = _slack_observation(1)
    first = first.model_copy(
        update={"payload": first.payload.model_copy(update={"text": "Maya owns Project Atlas."})}
    )
    second = _slack_observation(2)
    second = second.model_copy(
        update={
            "authority_assertion": second.authority_assertion.model_copy(
                update={
                    "source_instance_id": "slack:second",
                    "connector_installation_id": "installation-second",
                }
            ),
            "payload": second.payload.model_copy(update={"text": "Maya reviewed Project Atlas."}),
        }
    )
    catalog = TrialGroundingCatalogV1(
        actor_labels=(TrialActorLabelV1(author_locator="slack:user:U1", canonical_name="Maya"),),
        entities=(
            TrialEntitySeedV1(
                kind=ObjectKind.PROJECT,
                canonical_name="Project Atlas",
                aliases=("Atlas",),
            ),
        ),
    )

    receipt = TrialSourceImporterV1(connection_factory, clock=FrozenClock(instant)).run(
        (_spool(tmp_path / "first", (first,)), _spool(tmp_path / "second", (second,))),
        tmp_path / "receipt.json",
        grounding_catalog=catalog,
    )

    assert receipt.object_count == 5  # two channels, two source-scoped actors, one project
    assert receipt.container_binding_count == 2
    assert receipt.actor_binding_count == 2
    assert receipt.entity_binding_count == 2
    assert receipt.binding_count == 6
    assert receipt.grounding_catalog_digest == catalog.digest
    with psycopg.connect(postgres_database_url) as connection:
        actor_rows = connection.execute(
            """
            SELECT source_instance_id, object_id
            FROM objects.object_source_refs
            WHERE reference_namespace = 'slack.user.id'
            ORDER BY source_instance_id
            """
        ).fetchall()
        assert len(actor_rows) == 2
        assert actor_rows[0][1] != actor_rows[1][1]
        assert connection.execute(
            """
            SELECT count(*)
            FROM objects.evidence_binding_decisions
            WHERE resolver_version = 'trial-exact-catalog-v1'
              AND resolution_kind = 'resolved'
            """
        ).fetchone() == (2,)


def test_trial_import_abstains_when_curated_entity_alias_is_ambiguous(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    value = _slack_observation(1)
    value = value.model_copy(
        update={"payload": value.payload.model_copy(update={"text": "Atlas is delayed."})}
    )
    catalog = TrialGroundingCatalogV1(
        entities=(
            TrialEntitySeedV1(
                kind=ObjectKind.PROJECT,
                canonical_name="Project Atlas",
                aliases=("Atlas",),
            ),
            TrialEntitySeedV1(
                kind=ObjectKind.ORGANIZATION,
                canonical_name="Atlas Incorporated",
                aliases=("Atlas",),
            ),
        )
    )

    receipt = TrialSourceImporterV1(connection_factory, clock=FrozenClock(instant)).run(
        (_spool(tmp_path / "spool", (value,)),),
        tmp_path / "receipt.json",
        grounding_catalog=catalog,
    )

    assert receipt.entity_binding_count == 0
    assert receipt.binding_count == 2
