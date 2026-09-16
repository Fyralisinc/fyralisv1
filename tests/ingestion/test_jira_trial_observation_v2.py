import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import pytest

from fyralis.connectors.runtime import (
    JiraTrialObservationSpoolV2,
    TrialCaptureAuthorityV1,
    TrialCaptureManifestV1,
    TrialSpoolConflict,
)
from fyralis.ingestion import (
    JiraCommentObservationPayloadV2,
    JiraIssueObservationPayloadV2,
    NormalizedObservationV2,
    deserialize_normalized_observation,
    observation_identity_digest_v2,
    serialize_normalized_observation_v2,
)

FIXTURES = Path(__file__).parent / "fixtures" / "jira" / "trial_observation_v2"


def _bytes(name: str) -> bytes:
    return (FIXTURES / name).read_bytes().rstrip(b"\n")


def _capture() -> TrialCaptureManifestV1:
    return TrialCaptureManifestV1(
        authority=TrialCaptureAuthorityV1(
            tenant_id="tenant-synthetic",
            source_instance_id="jira:synthetic",
            connector_installation_id="installation-synthetic",
            installation_generation=7,
            configuration_digest="c" * 64,
        ),
        source_type="jira",
        resource_ids=("comments:20001", "identity", "issues:10001"),
        receipt_digests=("d" * 64,),
        raw_object_digests=("a" * 64, "b" * 64),
        capture_digest="e" * 64,
    )


def test_jira_v2_golden_issue_and_comment_wires_are_strict_and_deterministic() -> None:
    issue = deserialize_normalized_observation(_bytes("jira_issue.json"))
    comment = deserialize_normalized_observation(_bytes("jira_comment.json"))

    assert isinstance(issue, NormalizedObservationV2)
    assert isinstance(issue.payload, JiraIssueObservationPayloadV2)
    assert isinstance(comment, NormalizedObservationV2)
    assert isinstance(comment.payload, JiraCommentObservationPayloadV2)
    assert serialize_normalized_observation_v2(issue) == _bytes("jira_issue.json")
    assert serialize_normalized_observation_v2(comment) == _bytes("jira_comment.json")
    assert issue.payload.labels == ("deployment", "safety")


def test_jira_v2_canonicalizes_unicode_timezones_attributes_and_labels() -> None:
    fixture = json.loads(_bytes("jira_issue.json"))
    fixture["container_claim"]["display_name"] = "Safety Cafe\u0301"
    fixture["payload"]["summary"] = "Cafe\u0301 deployment"
    fixture["payload"]["labels"] = ["safety", "deployment"]
    fixture["attributes"] = list(reversed(fixture["attributes"]))
    fixture["source_created_at"] = "2026-08-30T15:45:00+05:45"
    fixture["payload"]["created_at"] = "2026-08-30T15:45:00+05:45"
    value = NormalizedObservationV2.model_validate_json(json.dumps(fixture), strict=True)
    wire = serialize_normalized_observation_v2(value)

    assert "Safety Café" in wire.decode()
    assert b"2026-08-30T10:00:00.000000+00:00" in wire
    assert value.payload.labels == ("deployment", "safety")
    assert value.attributes == tuple(sorted(value.attributes))


def test_version_dispatch_rejects_unknown_fields_versions_and_source_shape() -> None:
    fixture = json.loads(_bytes("jira_issue.json"))
    fixture["unexpected"] = True
    with pytest.raises(ValueError, match="invalid normalized observation"):
        deserialize_normalized_observation(json.dumps(fixture).encode())
    fixture.pop("unexpected")
    fixture["schema_version"] = 99
    with pytest.raises(ValueError, match="unsupported normalized observation"):
        deserialize_normalized_observation(json.dumps(fixture).encode())
    fixture["schema_version"] = 2
    fixture["source_type"] = "slack"
    with pytest.raises(ValueError, match="invalid normalized observation"):
        deserialize_normalized_observation(json.dumps(fixture).encode())


def test_v2_identity_excludes_raw_volatility_and_spool_conflicts_on_semantic_change(
    tmp_path: Path,
) -> None:
    value = deserialize_normalized_observation(_bytes("jira_issue.json"))
    assert isinstance(value, NormalizedObservationV2)
    raw_changed = value.model_copy(
        update={
            "raw_objects": tuple(
                item.model_copy(
                    update={
                        "content_digest": "f" * 64,
                        "object_key": f"raw/{'f' * 64}.json",
                    }
                )
                for item in value.raw_objects
            )
        }
    )
    assert observation_identity_digest_v2(value) == observation_identity_digest_v2(raw_changed)

    spool = JiraTrialObservationSpoolV2(tmp_path, _capture())
    assert spool.stage(value) is True
    assert spool.stage(raw_changed) is False
    with pytest.raises(TrialSpoolConflict, match="different normalized content"):
        spool.stage(
            value.model_copy(
                update={
                    "payload": value.payload.model_copy(update={"description": "different content"})
                }
            )
        )
    manifest = spool.seal(skips=(), truncations=())
    assert manifest.source_type == "jira"
    assert manifest.spool_filename == "observations-v2.spool"
    assert hashlib.sha256((tmp_path / manifest.spool_filename).read_bytes()).hexdigest() == (
        manifest.spool_digest
    )
    assert spool.read_verified() == (value,)


def test_jira_v2_comment_revision_is_timezone_aware() -> None:
    value = deserialize_normalized_observation(_bytes("jira_comment.json"))
    assert isinstance(value, NormalizedObservationV2)
    assert value.source_updated_at == datetime.fromisoformat("2026-08-31T22:00:00+00:00")


def test_jira_v2_preserves_a_comment_whose_provider_author_is_null() -> None:
    fixture = json.loads(_bytes("jira_comment.json"))
    fixture["payload"]["author"] = None
    fixture["author_locator"] = None

    value = NormalizedObservationV2.model_validate_json(json.dumps(fixture), strict=True)

    assert isinstance(value.payload, JiraCommentObservationPayloadV2)
    assert value.payload.author is None
    assert value.author_locator is None
    assert deserialize_normalized_observation(serialize_normalized_observation_v2(value)) == value

    fixture["author_locator"] = "jira:user:invented"
    with pytest.raises(ValueError, match="anonymous Jira comment"):
        NormalizedObservationV2.model_validate_json(json.dumps(fixture), strict=True)


def test_v2_spool_concurrent_duplicate_staging_has_one_winner(tmp_path: Path) -> None:
    value = deserialize_normalized_observation(_bytes("jira_issue.json"))
    assert isinstance(value, NormalizedObservationV2)
    spool = JiraTrialObservationSpoolV2(tmp_path, _capture())

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = tuple(pool.map(lambda _: spool.stage(value), range(24)))

    assert results.count(True) == 1
    assert results.count(False) == 23


def test_v2_spool_detects_tampering(tmp_path: Path) -> None:
    value = deserialize_normalized_observation(_bytes("jira_issue.json"))
    assert isinstance(value, NormalizedObservationV2)
    spool = JiraTrialObservationSpoolV2(tmp_path, _capture())
    spool.stage(value)
    manifest = spool.seal(skips=(), truncations=())
    (tmp_path / manifest.spool_filename).write_bytes(b"tampered")

    with pytest.raises(TrialSpoolConflict, match="digest"):
        spool.read_verified()
