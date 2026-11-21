import hashlib
import json
import threading
from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError

from fyralis.connectors.http import (
    EnvironmentSecretReferenceV1,
    SourceHttpLimitsV1,
    SourceJsonResponseV1,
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


def test_notion_disabled_selection_probe_is_exact_and_bounded() -> None:
    blocks = json.dumps(
        {
            "object": "list",
            "results": [{"object": "block", "id": "block-a", "has_children": False}],
            "has_more": False,
            "next_cursor": None,
        }
    ).encode()
    with mock_source(
        [
            (200, {}, fixture("me.json")),
            (200, {}, fixture("page.json")),
            (200, {}, blocks),
        ]
    ) as (base_url, requests):
        count = NotionClientV1(
            config(base_url, enabled=False),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic-notion")),
            sleep=lambda _: None,
        ).probe_disabled_selection(item_limit=2)

    assert count == 1
    assert [path for path, _ in requests] == [
        "/v1/users/me",
        "/v1/pages/page-root",
        "/v1/blocks/page-root/children?page_size=2",
    ]


def test_notion_disabled_selection_probe_rejects_enabled_or_wrong_page() -> None:
    with pytest.raises(NotionAcquisitionError, match="requires a disabled"):
        NotionClientV1(
            config("http://127.0.0.1:7006"),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        ).probe_disabled_selection(item_limit=1)

    wrong_page = json.dumps({"id": "page-other"}).encode()
    with (
        mock_source([(200, {}, fixture("me.json")), (200, {}, wrong_page)]) as (
            base_url,
            _,
        ),
        pytest.raises(NotionAcquisitionError, match="different page"),
    ):
        NotionClientV1(
            config(base_url, enabled=False),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        ).probe_disabled_selection(item_limit=1)


def test_notion_contract_defaults_off_and_is_strict() -> None:
    disabled = config("http://127.0.0.1:7006", enabled=False)
    assert disabled.enabled is False
    with pytest.raises(ValidationError):
        config("http://127.0.0.1:7006", allowed_page_ids=frozenset())
    with pytest.raises(ValidationError):
        NotionTrialLimitsV1(max_depth=0)
    assert NotionTrialLimitsV1().acquisition_workers == 1
    with pytest.raises(ValidationError):
        NotionTrialLimitsV1(acquisition_workers=17)


def test_notion_capture_parallelizes_selected_roots_and_seals_in_canonical_order(
    tmp_path,
) -> None:
    configuration = config(
        "http://127.0.0.1:7006",
        allowed_page_ids=frozenset({"page-one", "page-two"}),
        limits=NotionTrialLimitsV1(acquisition_workers=2),
    )
    client = NotionClientV1(
        configuration,
        SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
    )
    pages_started = threading.Barrier(2, timeout=2)

    def response(value: object) -> SourceJsonResponseV1:
        raw = json.dumps(value, sort_keys=True).encode()
        return SourceJsonResponseV1(raw=raw, payload=json.loads(raw))

    def get(path: str, query: object = None) -> SourceJsonResponseV1:
        if path == "/v1/users/me":
            return response({"bot": {"workspace_id": "notion-workspace-synthetic"}})
        if path.startswith("/v1/pages/"):
            pages_started.wait()
            return response({"id": path.rsplit("/", 1)[1]})
        assert path.startswith("/v1/blocks/")
        return response({"results": [], "has_more": False, "next_cursor": None})

    client._http.get = get  # type: ignore[method-assign]
    custody = TrialFileCustody(tmp_path)
    summary = client.capture(custody)

    assert summary.pages == 2
    assert custody.verify_sealed().resource_ids == (
        "blocks:page-one",
        "blocks:page-two",
        "identity",
        "page:page-one",
        "page:page-two",
    )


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


def test_notion_default_worker_count_keeps_existing_digest_semantics() -> None:
    configuration = config("http://127.0.0.1:7006")
    legacy = configuration.model_dump(mode="json", exclude={"enabled"})
    legacy.pop("authorized_bot_id")
    legacy["limits"].pop("acquisition_workers")
    legacy["http_limits"].pop("minimum_request_interval_milliseconds")
    legacy["allowed_page_ids"] = sorted(configuration.allowed_page_ids)
    raw = json.dumps(legacy, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()

    assert notion_configuration_digest_v1(configuration) == hashlib.sha256(raw).hexdigest()
