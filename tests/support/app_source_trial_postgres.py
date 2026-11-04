"""Shared scenario builders; contains no test cases."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

from fyralis.connectors.runtime import (
    TrialCaptureAuthorityV1,
    TrialCaptureManifestV1,
    TrialObservationSpool,
)
from fyralis.ingestion import NormalizedObservationV1
from tests.support.ingestion_trial_observation import observation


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


def _spool(root: Path, values: tuple[NormalizedObservationV1, ...]) -> TrialObservationSpool:
    spool = TrialObservationSpool(root, _manifest(values[0], values[0].source_type))
    for value in values:
        spool.stage(value)
    spool.seal(skips=(), truncations=())
    return spool
