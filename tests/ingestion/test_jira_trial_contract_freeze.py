import hashlib
import json
from pathlib import Path
from typing import Any

FIXTURES = Path(__file__).parent / "fixtures" / "jira" / "trial_observation_v2"
ROOT = Path(__file__).resolve().parents[2]

EXPECTED_CASE_OUTCOMES = {
    "accepted_comment": "emit_jira_comment",
    "accepted_issue": "emit_jira_issue",
    "agile_metadata": "defer_and_count",
    "attachment": "defer_and_count",
    "blank_comment_body": "skip_empty_comment",
    "comment_403_or_404": "access_or_existence_unknown",
    "custom_field": "defer_and_count",
    "duplicate_delivery_same_bytes": "resume_existing_outcome",
    "issue_403_or_404": "access_or_existence_unknown",
    "issue_key_renamed": "same_issue_object_new_revision",
    "issue_moved_in_scope": "same_issue_object_new_project_claim_revision",
    "issue_moved_out_of_scope": "exclude_and_count",
    "issue_changelog": "defer_and_count",
    "jira_data_center": "unsupported_provider",
    "jira_product_discovery_field": "defer_and_count",
    "malformed_required_field": "reject_capture_resource",
    "missing_issue_description": "emit_summary_only_issue",
    "restricted_comment": "exclude_and_count",
    "same_revision_different_content": "conflict",
    "unknown_adf_node": "skip_record_and_count",
    "unknown_observation_field": "reject_observation",
    "unknown_observation_version": "reject_observation",
    "worklog": "defer_and_count",
    "write_api_request": "reject_operation",
}

EXPECTED_REQUIRED_FIELDS = {
    "common": [
        "attributes",
        "author_locator",
        "authority_assertion",
        "container_claim",
        "immutable_event_id",
        "normalizer_version",
        "payload",
        "provider_item_id",
        "provider_revision_id",
        "raw_objects",
        "schema_version",
        "source_created_at",
        "source_locator",
        "source_type",
        "source_updated_at",
        "subject_claim",
    ],
    "jira_comment": [
        "author",
        "body",
        "comment_id",
        "created_at",
        "issue_id",
        "issue_key",
        "kind",
        "project_id",
        "truncated",
        "updated_at",
        "visibility",
    ],
    "jira_issue": [
        "assignee",
        "created_at",
        "description",
        "issue_id",
        "issue_key",
        "issue_type",
        "kind",
        "labels",
        "priority",
        "project_id",
        "reporter",
        "status",
        "status_category",
        "summary",
        "truncated",
        "updated_at",
    ],
    "jira_user": ["account_id", "display_name"],
}


def _json(name: str) -> dict[str, Any]:
    def reject_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate fixture field: {key}")
            result[key] = value
        return result

    return json.loads(
        (FIXTURES / name).read_text(encoding="utf-8"), object_pairs_hook=reject_duplicates
    )


def test_jira_trial_v2_fixture_files_are_immutable_and_sanitized() -> None:
    manifest = _json("manifest.json")
    expected_files = {
        "contract_matrix.json",
        "expected_import_receipt_v3.json",
        "jira_comment.json",
        "jira_issue.json",
    }

    assert manifest["schema_version"] == "jira-trial-contract-fixtures-v1"
    assert set(manifest["files"]) == expected_files
    for name, expected_digest in manifest["files"].items():
        raw = (FIXTURES / name).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == expected_digest
        lowered = raw.lower()
        assert b"atlassian.net" not in lowered
        assert b"authorization" not in lowered
        assert b"api_token" not in lowered
        assert b"xox" not in lowered


def test_jira_issue_and_comment_contract_shapes_freeze_exact_source_identities() -> None:
    issue = _json("jira_issue.json")
    comment = _json("jira_comment.json")
    common_fields = set(EXPECTED_REQUIRED_FIELDS["common"])

    assert set(issue) == common_fields
    assert set(comment) == common_fields
    for value in (issue, comment):
        assert value["schema_version"] == 2
        assert value["source_type"] == "jira"
        assert value["authority_assertion"] == {
            "connector_installation_id": "installation-synthetic",
            "installation_generation": 7,
            "source_instance_id": "jira:synthetic",
            "tenant_id": "tenant-synthetic",
        }
        assert value["container_claim"] == {
            "claim_kind": "source_container",
            "display_name": "Safety Platform",
            "object_kind": "project",
            "reference_namespace": "jira.project.id",
            "reference_value": "10001",
        }
        assert value["subject_claim"] == {
            "claim_kind": "source_subject",
            "display_name": "SAFE-1 Café deployment",
            "object_kind": "other",
            "reference_namespace": "jira.issue.id",
            "reference_value": "20001",
        }
        assert value["attributes"] == sorted(value["attributes"])
        assert all(
            not key.startswith(("trial_", "source_primary_"))
            for key, _ in value["attributes"]
        )

    assert issue["provider_item_id"] == "jira:issue:20001"
    assert issue["immutable_event_id"].startswith("jira:issue:20001:")
    assert issue["payload"]["kind"] == "jira_issue"
    assert set(issue["payload"]) == set(EXPECTED_REQUIRED_FIELDS["jira_issue"])
    assert set(issue["payload"]["reporter"]) == set(EXPECTED_REQUIRED_FIELDS["jira_user"])
    assert set(issue["payload"]["assignee"]) == set(EXPECTED_REQUIRED_FIELDS["jira_user"])
    assert issue["payload"]["issue_id"] == "20001"
    assert issue["payload"]["project_id"] == "10001"
    assert issue["author_locator"] is None

    assert comment["provider_item_id"] == "jira:comment:30001"
    assert comment["immutable_event_id"].startswith("jira:comment:30001:")
    assert comment["payload"]["kind"] == "jira_comment"
    assert set(comment["payload"]) == set(EXPECTED_REQUIRED_FIELDS["jira_comment"])
    assert set(comment["payload"]["author"]) == set(EXPECTED_REQUIRED_FIELDS["jira_user"])
    assert comment["payload"]["comment_id"] == "30001"
    assert comment["payload"]["issue_id"] == "20001"
    assert comment["author_locator"] == "jira:user:account-commenter"


def test_jira_contract_matrix_assigns_one_explicit_outcome_to_every_frozen_case() -> None:
    matrix = _json("contract_matrix.json")
    cases = matrix["cases"]

    assert matrix["schema_version"] == "jira-trial-contract-matrix-v1"
    assert matrix["required_fields"] == EXPECTED_REQUIRED_FIELDS
    assert len(cases) == len({case["case_id"] for case in cases})
    assert {case["case_id"]: case["outcome"] for case in cases} == EXPECTED_CASE_OUTCOMES
    assert all(case["stage"] in {"capture", "normalize", "import"} for case in cases)
    assert all(case["reason"] for case in cases)


def test_jira_import_receipt_snapshot_balances_issue_comment_and_grounding_counts() -> None:
    receipt = _json("expected_import_receipt_v3.json")

    assert receipt["schema_version"] == "trial-canonical-import-v3"
    assert receipt["source_type"] == "jira"
    assert receipt["observation_count"] == 2
    assert receipt["issue_observation_count"] == 1
    assert receipt["comment_observation_count"] == 1
    assert receipt["evidence_count"] == 2
    assert receipt["pending_routes"] == receipt["evidence_count"]
    assert receipt["container_binding_count"] == receipt["evidence_count"]
    assert receipt["issue_binding_count"] == receipt["evidence_count"]
    assert receipt["binding_count"] == sum(
        receipt[name]
        for name in (
            "container_binding_count",
            "issue_binding_count",
            "actor_binding_count",
            "entity_binding_count",
        )
    )
    assert receipt["restricted_comment_count"] == 1
    assert receipt["deferred_content_count"] == 3


def test_historical_slack_and_notion_fixture_manifests_remain_byte_identical() -> None:
    locked = {
        "tests/ingestion/fixtures/trial_observation_v1/manifest.json": (
            "163c68dab8e463f404f39489b136b6e47139bd10feb014ce67dfcc58b5bb847a"
        ),
        "tests/connectors/fixtures/notion/trial_v1/manifest.json": (
            "f6f99c183c0f3b8d164afc35e2f03fd8c9b982d5d11c96ed02533ac99fb8750a"
        ),
    }

    assert {
        name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in locked
    } == locked
