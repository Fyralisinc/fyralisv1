from pathlib import Path
from typing import cast

import pytest

from fyralis.app.notion_configuration import (
    notion_configuration_scope_ids_v1,
    parse_notion_configuration_v1,
    read_notion_configuration_v1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding import write_private_contract
from fyralis.app.source_onboarding_slack_notion_runtime import notion_runtime_generation_v1
from fyralis.app.source_poll_runtime_environment import load_current_notion_configuration_v1
from fyralis.connectors.notion.managed_types import ManagedNotionInstallationConfigV2
from fyralis.connectors.notion.types import NotionInstallationConfigV1
from tests.app.test_source_onboarding_slack_notion_runtime import configuration
from tests.connectors.test_notion_managed_acquisition import _config


def _legacy() -> NotionInstallationConfigV1:
    managed = _config("https://api.notion.com")
    return NotionInstallationConfigV1(
        tenant_id=managed.tenant_id,
        source_instance_id=managed.source_instance_id,
        connector_installation_id=managed.connector_installation_id,
        installation_generation=managed.installation_generation,
        enabled=True,
        base_url=managed.base_url,
        expected_workspace_identity=managed.expected_workspace_identity,
        authorized_bot_id=managed.authorized_bot_id,
        credential_reference=managed.credential_reference,
        allowed_page_ids=managed.allowed_page_ids,
        selected_pages=managed.selected_pages,
        notion_version="2022-06-28",
        http_limits=managed.http_limits,
        limits=managed.limits,
    )


def test_protected_parser_keeps_legacy_and_managed_versions_distinct(tmp_path: Path) -> None:
    legacy = _legacy()
    managed = _config("https://api.notion.com")
    for value in (legacy, managed):
        path = tmp_path / (type(value).__name__ + ".json")
        write_private_contract(path, value)
        loaded = read_notion_configuration_v1(path)
        assert type(loaded) is type(value)
        assert loaded == value
    assert notion_configuration_scope_ids_v1(legacy) == ("page-root",)
    assert notion_configuration_scope_ids_v1(managed) == (
        "data_source:data-source-atlas",
        "page:page-root",
    )
    invalid = managed.model_dump_json().replace("notion-managed-installation-v2", "future-v3")
    with pytest.raises(ValueError):
        parse_notion_configuration_v1(invalid.encode())


def test_managed_artifact_rejects_broad_permissions_and_symlink(tmp_path: Path) -> None:
    path = tmp_path / "managed.json"
    write_private_contract(path, _config("https://api.notion.com"))
    path.chmod(0o644)
    with pytest.raises(ValueError, match="protected"):
        read_notion_configuration_v1(path)
    path.chmod(0o600)
    link = tmp_path / "link.json"
    link.symlink_to(path)
    with pytest.raises(ValueError, match="unavailable"):
        read_notion_configuration_v1(link)


class LatestStore:
    def latest_generation(self, **_kwargs: object) -> int:
        return 5


def test_current_managed_successor_never_falls_back_to_legacy_floor(tmp_path: Path) -> None:
    settings = configuration(tmp_path).model_copy(update={"installation_generation": 4})
    floor = _legacy()
    write_private_contract(settings.activation_directory / "notion-installation.json", floor)
    successor = _config("https://api.notion.com").model_copy(
        update={"installation_generation": 5, "enabled": False}
    )
    selected = notion_runtime_generation_v1(settings, 5)
    disabled = selected.disabled_configuration_directory / "notion-installation.json"
    active = selected.activation_directory / "notion-installation.json"
    write_private_contract(disabled, successor)
    store = cast(PostgresSourceConnectionStoreV1, LatestStore())
    assert (
        load_current_notion_configuration_v1(settings, store=store, tenant_id=floor.tenant_id)
        is None
    )
    write_private_contract(active, successor.model_copy(update={"enabled": True}))
    current = load_current_notion_configuration_v1(settings, store=store, tenant_id=floor.tenant_id)
    assert isinstance(current, ManagedNotionInstallationConfigV2)
    assert current.scope_ids == successor.scope_ids
    active.unlink()
    assert (
        load_current_notion_configuration_v1(settings, store=store, tenant_id=floor.tenant_id)
        is None
    )


@pytest.mark.parametrize("field", ["source_instance_id", "expected_workspace_identity"])
def test_matching_successor_pair_cannot_change_floor_identity(tmp_path: Path, field: str) -> None:
    settings = configuration(tmp_path).model_copy(update={"installation_generation": 4})
    floor = _legacy()
    write_private_contract(settings.activation_directory / "notion-installation.json", floor)
    successor = _config("https://api.notion.com").model_copy(
        update={"installation_generation": 5, field: "foreign-identity"}
    )
    selected = notion_runtime_generation_v1(settings, 5)
    write_private_contract(
        selected.disabled_configuration_directory / "notion-installation.json",
        successor.model_copy(update={"enabled": False}),
    )
    write_private_contract(selected.activation_directory / "notion-installation.json", successor)
    with pytest.raises(PermissionError, match="reviewed authority"):
        load_current_notion_configuration_v1(
            settings,
            store=cast(PostgresSourceConnectionStoreV1, LatestStore()),
            tenant_id=floor.tenant_id,
        )
