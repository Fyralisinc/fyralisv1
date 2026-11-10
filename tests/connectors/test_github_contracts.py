import hashlib
import json
from pathlib import Path
from typing import cast

import pytest
from pydantic import BaseModel, ValidationError

from fyralis.connectors.github import (
    GitHubActorKindV1,
    GitHubActorReferenceV1,
    GitHubCapabilityV1,
    GitHubInstallationAuthorityV1,
    GitHubPrimaryRepositoryClaimV1,
    GitHubRepositoryRelationshipV1,
    GitHubResourceKindV1,
    GitHubSecretReferenceV1,
    GitHubWorkRecordModeV1,
    GitHubWorkRecordV1,
)

FIXTURES = Path(__file__).parent / "fixtures" / "github" / "contracts_v1"


def _fixture(name: str) -> dict[str, object]:
    value = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    assert isinstance(value, dict)
    return value


def _parse[T: BaseModel](model: type[T], value: object) -> T:
    return model.model_validate_json(json.dumps(value), strict=True)


def test_installation_authority_is_closed_disabled_and_deterministically_ordered() -> None:
    value = _fixture("installation_authority.json")
    authority = _parse(GitHubInstallationAuthorityV1, value)

    assert authority.enabled is False
    assert authority.source_type == "github"
    assert authority.github_cloud_api_base_url == "https://api.github.com"
    assert authority.allowed_repository_ids == (501, 902)
    assert authority.enabled_capabilities == (
        GitHubCapabilityV1.CONTENTS,
        GitHubCapabilityV1.ISSUES,
        GitHubCapabilityV1.METADATA,
        GitHubCapabilityV1.PULL_REQUESTS,
    )
    assert "PRIVATE KEY" not in authority.model_dump_json()

    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        _parse(GitHubInstallationAuthorityV1, {**value, "token": "forbidden"})
    with pytest.raises(ValidationError):
        _parse(
            GitHubInstallationAuthorityV1,
            {**value, "github_cloud_api_base_url": "https://github.example.test/api/v3"},
        )
    with pytest.raises(ValidationError, match="unique"):
        _parse(GitHubInstallationAuthorityV1, {**value, "allowed_repository_ids": [501, 501]})


def test_secret_contract_is_a_reference_not_a_secret_value() -> None:
    reference = GitHubSecretReferenceV1(secret_id="vault://synthetic/github/app-key")

    assert reference.secret_id == "vault://synthetic/github/app-key"
    assert not hasattr(reference, "secret")
    assert not hasattr(reference, "value")


def test_work_record_freezes_source_identity_revision_and_primary_repository() -> None:
    value = _fixture("pull_request.json")
    record = _parse(GitHubWorkRecordV1, value)

    assert record.resource_kind is GitHubResourceKindV1.PULL_REQUEST
    assert record.record_mode is GitHubWorkRecordModeV1.MUTABLE_SNAPSHOT
    assert record.source_item_key == "pull-request/94001"
    assert record.primary_repository_claim == GitHubPrimaryRepositoryClaimV1(
        relationship=GitHubRepositoryRelationshipV1.PR_TARGETS_REPOSITORY,
        reference_value=501,
    )
    assert record.actor == GitHubActorReferenceV1(
        actor_kind=GitHubActorKindV1.USER,
        reference_value=78241,
    )
    assert record.source_attributes == (("base_ref", "main"), ("head_ref", "retry-policy"))

    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        _parse(GitHubWorkRecordV1, {**value, "raw_payload": {}})
    with pytest.raises(ValidationError, match="source item key"):
        _parse(GitHubWorkRecordV1, {**value, "source_item_key": "issue/94001"})
    with pytest.raises(ValidationError, match="primary Repository relationship"):
        primary_claim = cast(dict[str, object], value["primary_repository_claim"])
        _parse(
            GitHubWorkRecordV1,
            {
                **value,
                "primary_repository_claim": {
                    **primary_claim,
                    "relationship": "issue_belongs_to_repository",
                },
            },
        )


@pytest.mark.parametrize("provider_resource_id", ["0", "01", "١٢٣", "\uff11\uff12\uff13", "-1"])
def test_database_resource_identity_is_ascii_positive_and_canonical(
    provider_resource_id: str,
) -> None:
    value = _fixture("pull_request.json")
    with pytest.raises(ValidationError, match="positive ASCII decimal"):
        _parse(
            GitHubWorkRecordV1,
            {
                **value,
                "provider_resource_id": provider_resource_id,
                "source_item_key": f"pull-request/{provider_resource_id}",
            },
        )


def test_unicode_and_timezone_equivalence_are_normalized_without_losing_time() -> None:
    value = _fixture("pull_request.json")
    parsed = _parse(
        GitHubWorkRecordV1,
        {
            **value,
            "semantic_content": "Cafe\u0301 retry",
            "source_updated_at": "2026-09-16T10:05:00+05:45",
        },
    )

    assert parsed.semantic_content == "Café retry"
    assert parsed.source_updated_at == _parse(GitHubWorkRecordV1, value).source_updated_at

    with pytest.raises(ValidationError, match="updated time"):
        _parse(
            GitHubWorkRecordV1,
            {
                **value,
                "source_created_at": "2026-09-17T00:00:00Z",
                "source_updated_at": "2026-09-16T00:00:00Z",
            },
        )


def test_source_attribute_keys_cannot_collide_after_unicode_normalization() -> None:
    value = _fixture("pull_request.json")
    with pytest.raises(ValidationError, match="unique"):
        _parse(
            GitHubWorkRecordV1,
            {
                **value,
                "source_attributes": [["Cafe\u0301", "one"], ["Café", "two"]],
            },
        )


@pytest.mark.parametrize(
    "key", ["source_primary_reference_value", "source_primary_", "SOURCE_PRIMARY_x"]
)
def test_source_attributes_cannot_claim_the_trusted_primary_namespace(key: str) -> None:
    value = _fixture("pull_request.json")
    with pytest.raises(ValidationError, match="source_primary"):
        _parse(GitHubWorkRecordV1, {**value, "source_attributes": [[key, "forged"]]})


def test_commit_identity_and_event_mode_are_correlated() -> None:
    value = _fixture("pull_request.json")
    primary_claim = cast(dict[str, object], value["primary_repository_claim"])
    event = {
        **value,
        "resource_kind": "commit",
        "record_mode": "immutable_event",
        "provider_resource_id": "0123456789abcdef0123456789abcdef01234567",
        "source_item_key": "commit/0123456789abcdef0123456789abcdef01234567",
        "revision_key": "0123456789abcdef0123456789abcdef01234567",
        "primary_repository_claim": {
            **primary_claim,
            "relationship": "commit_belongs_to_repository",
        },
    }
    parsed = _parse(GitHubWorkRecordV1, event)
    assert parsed.record_mode is GitHubWorkRecordModeV1.IMMUTABLE_EVENT

    with pytest.raises(ValidationError, match="40-character lowercase commit SHA"):
        _parse(GitHubWorkRecordV1, {**event, "provider_resource_id": "not-a-commit"})
    with pytest.raises(ValidationError, match="record mode"):
        _parse(GitHubWorkRecordV1, {**event, "record_mode": "mutable_snapshot"})


def test_contract_fixtures_are_immutable_and_sanitized() -> None:
    manifest = _fixture("manifest.json")
    files = manifest["files"]
    assert isinstance(files, dict)
    for filename, expected_digest in files.items():
        assert isinstance(filename, str)
        assert isinstance(expected_digest, str)
        assert hashlib.sha256((FIXTURES / filename).read_bytes()).hexdigest() == expected_digest

    joined = b"".join((FIXTURES / name).read_bytes() for name in sorted(files))
    assert b"github.com/acme" not in joined
    assert b"api.github.com/repos/" not in joined
    assert b"PRIVATE KEY" not in joined
    assert b"ghp_" not in joined
    assert b"ghs_" not in joined
