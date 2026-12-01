"""Read current managed or preserved legacy Notion installation artifacts."""

from __future__ import annotations

import json
from pathlib import Path

from fyralis.connectors.notion.managed_types import ManagedNotionInstallationConfigV2
from fyralis.connectors.notion.types import NotionInstallationConfigV1

NotionInstallationConfiguration = NotionInstallationConfigV1 | ManagedNotionInstallationConfigV2


def parse_notion_configuration_v1(raw: bytes) -> NotionInstallationConfiguration:
    payload = json.loads(raw)
    if type(payload) is dict and payload.get("schema_version") == "notion-managed-installation-v2":
        return ManagedNotionInstallationConfigV2.model_validate_json(raw, strict=True)
    return NotionInstallationConfigV1.model_validate_json(raw, strict=True)


def read_notion_configuration_v1(path: Path) -> NotionInstallationConfiguration:
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        raise ValueError("Notion installation artifact is unavailable")
    stat = path.stat()
    if stat.st_mode & 0o077 or stat.st_size > 1_048_576:
        raise ValueError("Notion installation artifact is not protected")
    return parse_notion_configuration_v1(path.read_bytes())


def notion_configuration_scope_ids_v1(
    configuration: NotionInstallationConfiguration,
) -> tuple[str, ...]:
    if isinstance(configuration, ManagedNotionInstallationConfigV2):
        return configuration.scope_ids
    return tuple(sorted(configuration.allowed_page_ids))
