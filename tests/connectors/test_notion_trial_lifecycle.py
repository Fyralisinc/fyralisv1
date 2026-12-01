"""Current lifecycle capture and exact historical normalization, synthetic HTTP only."""

import hashlib
import json

import pytest
from pydantic import SecretStr, ValidationError

from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.notion import (
    NotionAcquisitionError,
    NotionClientV1,
    normalize_notion_capture_v1,
    normalize_notion_capture_v2,
)
from fyralis.connectors.runtime import TrialFileCustody, TrialObservationSpool
from fyralis.ingestion import (
    NotionDocumentObservationPayloadV2,
    deserialize_normalized_observation_v1,
    observation_identity_digest_v1,
    serialize_normalized_observation_v1,
)
from tests.support.connectors_notion_trial_acquisition import config, fixture
from tests.support.connectors_source_http import mock_source


def _capture(tmp_path, page, *, blocks=True):
    raw = page if isinstance(page, bytes) else json.dumps(page).encode()
    responses = [(200, {}, fixture("me.json")), (200, {}, raw)]
    if blocks:
        responses.extend(
            (200, {}, fixture(name))
            for name in ["blocks_page_1.json", "blocks_page_2.json", "nested_blocks.json"]
        )
    capture = TrialFileCustody(tmp_path / "capture")
    with mock_source(responses) as (base_url, requests):
        configuration = config(base_url)
        summary = NotionClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            sleep=lambda _: None,
        ).capture(capture)
    return capture, configuration, summary, requests


def test_v2_active_revision_retains_stable_page_identity_and_complete_raw_lineage(tmp_path):
    capture, configuration, _, _ = _capture(tmp_path, json.loads(fixture("page.json")))
    spool = TrialObservationSpool(tmp_path / "spool", capture.verify_sealed())
    summary = normalize_notion_capture_v2(capture, configuration, spool)
    spool.seal(skips=summary.skip_reasons, truncations=summary.truncation_reasons)
    value = spool.read_verified()[0]
    assert value.normalizer_version == "trial-notion-normalizer-v2"
    assert value.payload.kind == "notion_document_v2"
    assert value.payload.is_deleted is False
    assert "is_deleted" not in value.payload.model_dump(mode="json")
    assert value.provider_item_id == "page-root"
    assert value.immutable_event_id == "notion:page-root:2026-09-01T00:00:00.000000+00:00"
    assert value.provider_revision_id == "2026-09-01T00:00:00.000000+00:00"
    assert [block.text for block in value.payload.blocks] == [
        "Hello café",
        "Details",
        "Nested one",
        "Nested two",
    ]
    assert len(value.raw_objects) == 4
    wire = serialize_normalized_observation_v1(value)
    assert deserialize_normalized_observation_v1(wire) == value
    # Event identity still comes from the provider occurrence, not a new normalizer ID.
    old = deserialize_normalized_observation_v1(fixture("normalized-page-v1.json").rstrip(b"\n"))
    assert observation_identity_digest_v1(old) == observation_identity_digest_v1(value)


@pytest.mark.parametrize("marker", ["archived", "in_trash"])
def test_archived_metadata_is_captured_without_body_fetch_and_v2_stages_tombstone(tmp_path, marker):
    page = json.loads(fixture("page.json"))
    page[marker] = True
    page["last_edited_time"] = "2026-09-02T05:45:00.000+05:45"
    capture, configuration, acquired, requests = _capture(tmp_path, page, blocks=False)
    assert acquired.block_pages == 0 and acquired.blocks_seen == 0
    assert [path for path, _ in requests] == ["/v1/users/me", "/v1/pages/page-root"]
    assert capture.verify_sealed().resource_ids == ("identity", "page:page-root")
    spool = TrialObservationSpool(tmp_path / "spool", capture.verify_sealed())
    summary = normalize_notion_capture_v2(capture, configuration, spool)
    assert summary.staged == 1 and not summary.skip_reasons
    assert normalize_notion_capture_v2(capture, configuration, spool).duplicates == 1
    spool.seal(skips=summary.skip_reasons, truncations=summary.truncation_reasons)
    value = spool.read_verified()[0]
    assert value.payload.is_deleted and value.payload.blocks == ()
    assert value.payload.truncated is False
    assert value.provider_revision_id == "2026-09-02T00:00:00.000000+00:00"
    assert value.immutable_event_id == "notion:page-root:2026-09-02T00:00:00.000000+00:00"
    assert len(value.raw_objects) == 1
    assert serialize_normalized_observation_v1(value) == serialize_normalized_observation_v1(
        deserialize_normalized_observation_v1(serialize_normalized_observation_v1(value))
    )
    # The deliberate historical reader preserves old skip behavior on the same capture.
    legacy = TrialObservationSpool(tmp_path / "legacy-spool", capture.verify_sealed())
    legacy_summary = normalize_notion_capture_v1(capture, configuration, legacy)
    assert legacy_summary.staged == 0
    assert legacy_summary.skip_reasons == ("archived_or_trashed_page:1",)


def test_legacy_v1_normalizer_wire_is_exact_after_lifecycle_addition(tmp_path):
    capture, configuration, _, _ = _capture(tmp_path, fixture("page.json"))
    spool = TrialObservationSpool(tmp_path / "legacy-spool", capture.verify_sealed())
    summary = normalize_notion_capture_v1(capture, configuration, spool)
    spool.seal(skips=summary.skip_reasons, truncations=summary.truncation_reasons)
    value = spool.read_verified()[0]
    wire = fixture("normalized-page-v1.json").rstrip(b"\n")
    assert hashlib.sha256(wire).hexdigest() == (
        "24fe43fbe4305ad680dea455daab3ee296f643a85310553dbaaf87ac158ac1b2"
    )
    assert serialize_normalized_observation_v1(value) == wire
    assert serialize_normalized_observation_v1(deserialize_normalized_observation_v1(wire)) == wire
    assert value.payload.kind == "notion_document" and not hasattr(value.payload, "is_deleted")
    from scripts.run_source_trial import main

    manifest = spool.verified_manifest()
    configuration_path = tmp_path / "legacy-configuration.json"
    configuration_path.write_text(configuration.model_dump_json())
    assert (
        main(
            [
                "capture-normalize",
                "--source",
                "notion",
                "--configuration",
                str(configuration_path),
                "--capture-root",
                str(tmp_path / "capture"),
                "--spool-root",
                str(tmp_path / "legacy-spool"),
            ]
        )
        == 0
    )
    assert spool.verified_manifest() == manifest
    assert serialize_normalized_observation_v1(spool.read_verified()[0]) == wire


@pytest.mark.parametrize(
    "changes",
    [
        {"blocks": (), "is_deleted": False},
        {"blocks": (), "is_deleted": True, "truncated": True},
    ],
)
def test_v2_payload_cannot_turn_missing_body_or_truncation_into_deletion(changes):
    with pytest.raises(ValidationError):
        NotionDocumentObservationPayloadV2(
            **{"page_id": "page-root", "title": "Page", "truncated": False, **changes}
        )


@pytest.mark.parametrize("marker", ["archived", "in_trash"])
def test_malformed_lifecycle_cannot_skip_body_capture(tmp_path, marker):
    page = json.loads(fixture("page.json"))
    page[marker] = "false"
    with pytest.raises(NotionAcquisitionError, match="lifecycle"):
        _capture(tmp_path, page, blocks=False)


def test_current_command_creates_v2_then_preserves_sealed_spool_without_recapture(
    tmp_path, monkeypatch
):
    from scripts.run_source_trial import main

    monkeypatch.setenv("FYRALIS_NOTION_TOKEN", "synthetic")
    configuration_path = tmp_path / "configuration.json"
    responses = [
        (200, {}, fixture(name))
        for name in [
            "me.json",
            "page.json",
            "blocks_page_1.json",
            "blocks_page_2.json",
            "nested_blocks.json",
        ]
    ]
    with mock_source(responses) as (url, _):
        configuration_path.write_text(config(url).model_dump_json())
        arguments = [
            "capture-normalize",
            "--source",
            "notion",
            "--configuration",
            str(configuration_path),
            "--capture-root",
            str(tmp_path / "capture"),
            "--spool-root",
            str(tmp_path / "spool"),
        ]
        assert main(arguments) == 0
    custody = TrialFileCustody(tmp_path / "capture")
    spool = TrialObservationSpool(tmp_path / "spool", custody.verify_sealed())
    manifest = spool.verified_manifest()
    value = spool.read_verified()[0]
    assert value.normalizer_version == "trial-notion-normalizer-v2"
    assert isinstance(value.payload, NotionDocumentObservationPayloadV2)
    # No provider remains available; exact sealed artifacts are still used.
    assert main(arguments) == 0
    assert spool.verified_manifest() == manifest


def test_payload_version_cannot_be_relabelled_as_another_normalizer():
    original = deserialize_normalized_observation_v1(
        fixture("normalized-page-v1.json").rstrip(b"\n")
    )
    bad = original.model_dump(mode="json")
    bad["normalizer_version"] = "trial-notion-normalizer-v2"
    with pytest.raises(ValueError, match="contract"):
        deserialize_normalized_observation_v1(json.dumps(bad).encode())
    bad["payload"]["kind"] = "notion_document_v2"
    current = deserialize_normalized_observation_v1(json.dumps(bad).encode())
    bad["normalizer_version"] = "trial-notion-normalizer-v1"
    with pytest.raises(ValueError, match="contract"):
        deserialize_normalized_observation_v1(json.dumps(bad).encode())
    assert current.provider_revision_id == original.provider_revision_id
