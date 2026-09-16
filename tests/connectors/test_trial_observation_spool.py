import hashlib

import pytest

from fyralis.connectors.runtime import (
    TrialCaptureAuthorityV1,
    TrialCaptureManifestV1,
    TrialObservationSpool,
    TrialSpoolConflict,
)
from fyralis.ingestion import observation_identity_digest_v1
from tests.support.ingestion_trial_observation import observation


def authority() -> TrialCaptureAuthorityV1:
    return TrialCaptureAuthorityV1(
        tenant_id="tenant-caf\u00e9",
        source_instance_id="slack:synthetic",
        connector_installation_id="installation-synthetic",
        installation_generation=1,
        configuration_digest="c" * 64,
    )


def capture_manifest() -> TrialCaptureManifestV1:
    return TrialCaptureManifestV1(
        authority=authority(),
        source_type="slack",
        resource_ids=("history:C1",),
        receipt_digests=("a" * 64,),
        raw_object_digests=("b" * 64,),
        capture_digest="c" * 64,
    )


def observation_at(timestamp: str):
    base = observation()
    return base.model_copy(
        update={
            "provider_item_id": f"C1:{timestamp}",
            "provider_revision_id": timestamp,
            "immutable_event_id": f"slack:C1:{timestamp}:{timestamp}",
            "payload": base.payload.model_copy(update={"message_timestamp": timestamp}),
        }
    )


def test_spool_is_order_independent_replayable_and_raw_volatility_is_idempotent(tmp_path) -> None:
    first = observation_at("1704067202.000000")
    second = observation_at("1704067200.000000")
    volatile = first.model_copy(
        update={
            "raw_objects": tuple(
                item.model_copy(
                    update={
                        "object_key": "raw/" + "d" * 64 + ".json",
                        "content_digest": "d" * 64,
                    }
                )
                for item in first.raw_objects
            )
        }
    )
    spool = TrialObservationSpool(tmp_path / "one", capture_manifest())
    assert spool.stage(first) is True
    assert spool.stage(volatile) is False
    assert spool.stage(second) is True
    manifest = spool.seal(skips=("empty_message",), truncations=())

    other = TrialObservationSpool(tmp_path / "two", capture_manifest())
    other.stage(second)
    other.stage(first)
    other_manifest = other.seal(skips=("empty_message",), truncations=())

    assert manifest.record_identity_digests == tuple(sorted(manifest.record_identity_digests))
    assert manifest.spool_digest == other_manifest.spool_digest
    replayed = spool.read_verified()
    assert tuple(observation_identity_digest_v1(item) for item in replayed) == (
        manifest.record_identity_digests
    )
    assert {item.provider_item_id for item in replayed} == {
        "C1:1704067200.000000",
        "C1:1704067202.000000",
    }


def test_same_revision_different_normalized_content_conflicts_and_tamper_is_rejected(
    tmp_path,
) -> None:
    spool = TrialObservationSpool(tmp_path, capture_manifest())
    first = observation()
    spool.stage(first)
    with pytest.raises(TrialSpoolConflict, match="different normalized content"):
        spool.stage(
            first.model_copy(
                update={"payload": first.payload.model_copy(update={"text": "changed"})}
            )
        )
    manifest = spool.seal(skips=(), truncations=())
    spool_path = tmp_path / manifest.spool_filename
    spool_path.write_bytes(spool_path.read_bytes() + b"tamper")
    with pytest.raises(TrialSpoolConflict, match="digest"):
        spool.read_verified()


def test_spool_authority_and_seal_are_immutable(tmp_path) -> None:
    TrialObservationSpool(tmp_path, capture_manifest()).stage(observation())
    with pytest.raises(TrialSpoolConflict, match="authority"):
        TrialObservationSpool(
            tmp_path,
            capture_manifest().model_copy(
                update={"authority": authority().model_copy(update={"installation_generation": 2})}
            ),
        )
    with pytest.raises(TrialSpoolConflict, match="capture"):
        TrialObservationSpool(
            tmp_path,
            capture_manifest().model_copy(update={"capture_digest": "e" * 64}),
        )
    spool = TrialObservationSpool(tmp_path, capture_manifest())
    manifest = spool.seal(skips=(), truncations=())
    assert manifest.capture_digest == capture_manifest().capture_digest
    assert manifest.source_type == "slack"
    assert hashlib.sha256((tmp_path / manifest.spool_filename).read_bytes()).hexdigest() == (
        manifest.spool_digest
    )
    with pytest.raises(TrialSpoolConflict, match="sealed"):
        spool.stage(observation_at("1704067203.000000"))
