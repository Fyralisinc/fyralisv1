from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError

from fyralis.connectors.http import (
    EnvironmentSecretReferenceV1,
    SourceHttpLimitsV1,
    SourceRuntimeCredentialV1,
)
from fyralis.connectors.notion import (
    NotionAcquisitionError,
    NotionClientV1,
    NotionInstallationConfigV1,
    NotionTrialLimitsV1,
    notion_configuration_digest_v1,
)
from fyralis.connectors.runtime import TrialFileCustody
from tests.connectors.test_source_http import mock_source

FIXTURES = Path(__file__).parent / "fixtures" / "notion" / "trial_v1"


def config(base_url: str, **changes: object) -> NotionInstallationConfigV1:
    values: dict[str, object] = {
        "tenant_id": "tenant-synthetic",
        "source_instance_id": "notion:synthetic",
        "connector_installation_id": "notion-installation-synthetic",
        "installation_generation": 2,
        "enabled": True,
        "base_url": base_url,
        "expected_workspace_identity": "notion-workspace-synthetic",
        "credential_reference": EnvironmentSecretReferenceV1(variable_name="FYRALIS_NOTION_TOKEN"),
        "allowed_page_ids": frozenset({"page-root"}),
        "notion_version": "2022-06-28",
        "http_limits": SourceHttpLimitsV1(),
        "limits": NotionTrialLimitsV1(),
    }
    values.update(changes)
    return NotionInstallationConfigV1.model_validate(values, strict=True)


def fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def test_notion_capture_reads_only_allowed_pages_and_recursive_paginated_blocks(tmp_path) -> None:
    responses = [
        (200, {}, fixture("me.json")),
        (200, {}, fixture("page.json")),
        (200, {}, fixture("blocks_page_1.json")),
        (200, {}, fixture("blocks_page_2.json")),
        (200, {}, fixture("nested_blocks.json")),
    ]
    with mock_source(responses) as (base_url, requests):
        summary = NotionClientV1(
            config(base_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic-notion")),
            sleep=lambda _: None,
        ).capture(TrialFileCustody(tmp_path))

    paths = [path for path, _ in requests]
    assert paths[:2] == ["/v1/users/me", "/v1/pages/page-root"]
    assert paths[2].startswith("/v1/blocks/page-root/children?")
    assert "start_cursor=blocks-next" in paths[3]
    assert paths[4].startswith("/v1/blocks/block-child/children?")
    assert summary.workspace_identity == "notion-workspace-synthetic"
    assert summary.pages == 1
    assert summary.block_pages == 3
    assert summary.blocks_seen == 4
    assert len(list((tmp_path / "raw").glob("*.json"))) == 5


def test_notion_rejects_workspace_mismatch_inaccessible_page_and_depth_bound(tmp_path) -> None:
    with (
        mock_source([(200, {}, fixture("me_wrong_workspace.json"))]) as (
            base_url,
            _,
        ),
        pytest.raises(NotionAcquisitionError, match="workspace identity"),
    ):
        NotionClientV1(
            config(base_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        ).capture(TrialFileCustody(tmp_path / "wrong-workspace"))

    with (
        mock_source([(200, {}, fixture("me.json")), (404, {}, b'{"object":"error"}')]) as (
            base_url,
            _,
        ),
        pytest.raises(NotionAcquisitionError, match="access or existence unknown"),
    ):
        NotionClientV1(
            config(base_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        ).capture(TrialFileCustody(tmp_path / "missing-page"))

    limits = NotionTrialLimitsV1(max_depth=1)
    responses = [
        (200, {}, fixture("me.json")),
        (200, {}, fixture("page.json")),
        (200, {}, fixture("blocks_page_1.json")),
        (200, {}, fixture("blocks_page_2.json")),
    ]
    with (
        mock_source(responses) as (base_url, _),
        pytest.raises(NotionAcquisitionError, match="depth bound"),
    ):
        NotionClientV1(
            config(base_url, limits=limits),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        ).capture(TrialFileCustody(tmp_path / "depth-bound"))


def test_notion_contract_defaults_off_and_is_strict() -> None:
    disabled = config("http://127.0.0.1:7006", enabled=False)
    assert disabled.enabled is False
    with pytest.raises(ValidationError):
        config("http://127.0.0.1:7006", allowed_page_ids=frozenset())
    with pytest.raises(ValidationError):
        NotionTrialLimitsV1(max_depth=0)


def test_notion_contract_canonicalizes_equivalent_page_uuid_spellings() -> None:
    compact = "3d270bc46e41800b95fdf7269997eb65"
    canonical = "3d270bc4-6e41-800b-95fd-f7269997eb65"

    selected = config(
        "http://127.0.0.1:7006",
        allowed_page_ids=frozenset({compact, canonical}),
    )
    canonical_only = config(
        "http://127.0.0.1:7006",
        allowed_page_ids=frozenset({canonical}),
    )

    assert selected.allowed_page_ids == frozenset({canonical})
    assert notion_configuration_digest_v1(selected) == notion_configuration_digest_v1(
        canonical_only
    )
