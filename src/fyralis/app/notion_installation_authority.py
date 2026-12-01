from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Literal, cast

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.connectors import NotionDataSourceAuthorityV1, NotionInstallationAuthorityV1
from fyralis.connectors.notion.managed_types import ManagedNotionAuthorityV2
from fyralis.ingestion import (
    AuthorityAssertionV1,
    TrustedNotionAuthorityV1,
    TrustedNotionResourceAccessV1,
    TrustedSourceAuthorityV1,
)

ConnectionFactory = Callable[[], Connection[Any]]
NotionAuthorityV1 = NotionInstallationAuthorityV1 | NotionDataSourceAuthorityV1
NotionAuthority = NotionAuthorityV1 | ManagedNotionAuthorityV2
NotionAuthorityKind = Literal["pages", "data_sources", "resources"]


class NotionAuthorityError(Exception):
    pass


class NotionAuthorityConflict(NotionAuthorityError):
    pass


class NotionAuthorityUnavailable(NotionAuthorityError):
    pass


def notion_authority_digest_v1(authority: NotionAuthority) -> str:
    kind, value = _validated(authority)
    encoded = _canonical_bytes({"authority": value, "authority_kind": kind})
    return hashlib.sha256(encoded).hexdigest()


def trusted_notion_authority_v1(authority: NotionAuthorityV1) -> TrustedNotionAuthorityV1:
    """Derive the narrower section-adapter authority from the persisted source contract."""

    _validated(authority)
    kind: Literal["pages", "data_sources"] = (
        "pages" if isinstance(authority, NotionInstallationAuthorityV1) else "data_sources"
    )
    if isinstance(authority, NotionInstallationAuthorityV1):
        resources = tuple(
            TrustedNotionResourceAccessV1(resource_id=item.page_id, access=item.access)
            for item in authority.selected_pages
        )
    else:
        resources = tuple(
            TrustedNotionResourceAccessV1(resource_id=item.data_source_id, access=item.access)
            for item in authority.selected_data_sources
        )
    return TrustedNotionAuthorityV1(
        installation=TrustedSourceAuthorityV1(
            active=authority.enabled,
            tenant_id=authority.tenant_id,
            source_instance_id=authority.source_instance_id,
            connector_installation_id=authority.connector_installation_id,
            installation_generation=authority.installation_generation,
            source_type="notion",
        ),
        workspace_id=authority.workspace_id,
        authority_kind=kind,
        allowed_resource_ids=tuple(item.resource_id for item in resources),
        accepted_resource_access=resources,
    )


class PostgresNotionInstallationAuthorityStore:
    """Immutable discriminated Notion authority with current-installation fencing."""

    def __init__(self, connect: ConnectionFactory) -> None:
        self._connect = connect

    def record(self, authority: NotionAuthority, *, recorded_at: datetime) -> None:
        kind, payload = _validated(authority)
        if recorded_at.tzinfo is None or recorded_at.utcoffset() is None:
            raise ValueError("Notion authority record clock must be timezone-aware")
        digest = hashlib.sha256(
            _canonical_bytes({"authority": payload, "authority_kind": kind})
        ).hexdigest()
        key = (
            authority.tenant_id,
            authority.source_instance_id,
            authority.connector_installation_id,
        )
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                "SELECT set_config('fyralis.tenant_id', %s, true)",
                (authority.tenant_id,),
            )
            cursor.execute(
                """
                SELECT installation_generation, source_type, authority_digest, enabled
                FROM connector_runtime.ingestion_installations
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s
                FOR SHARE
                """,
                key,
            )
            installation = cursor.fetchone()
            if installation is None:
                raise NotionAuthorityUnavailable("Notion installation is not registered")
            if (
                installation["source_type"] != "notion"
                or int(installation["installation_generation"]) != authority.installation_generation
                or str(installation["authority_digest"]) != digest
                or bool(installation["enabled"]) != authority.enabled
            ):
                raise NotionAuthorityConflict(
                    "Notion typed authority does not match the current installation generation"
                )
            cursor.execute(
                """
                INSERT INTO connector_runtime.notion_installation_authorities (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, authority_kind, authority_digest,
                    authority_payload, recorded_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation
                ) DO NOTHING
                """,
                (
                    *key,
                    authority.installation_generation,
                    kind,
                    digest,
                    Jsonb(payload),
                    recorded_at,
                ),
            )
            cursor.execute(
                """
                SELECT authority_kind, authority_digest, authority_payload
                FROM connector_runtime.notion_installation_authorities
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                """,
                (*key, authority.installation_generation),
            )
            stored = cursor.fetchone()
            assert stored is not None
            if (
                stored["authority_kind"] != kind
                or str(stored["authority_digest"]) != digest
                or _canonical_bytes(stored["authority_payload"]) != _canonical_bytes(payload)
            ):
                raise NotionAuthorityConflict(
                    "Notion authority generation already contains different authority"
                )

    def load(self, assertion: AuthorityAssertionV1) -> NotionAuthority:
        asserted = AuthorityAssertionV1.model_validate(
            assertion.model_dump(mode="python"), strict=True
        )
        if asserted.source_type != "notion":
            raise NotionAuthorityUnavailable("Notion authority assertion is unavailable")
        key = (
            asserted.tenant_id,
            asserted.source_instance_id,
            asserted.connector_installation_id,
        )
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                "SELECT set_config('fyralis.tenant_id', %s, true)",
                (asserted.tenant_id,),
            )
            cursor.execute(
                """
                SELECT authority.authority_kind, authority.authority_digest,
                       authority.authority_payload, installation.enabled,
                       installation.paused, installation.source_type,
                       installation.authority_digest AS installation_authority_digest
                FROM connector_runtime.notion_installation_authorities AS authority
                JOIN connector_runtime.ingestion_installations AS installation
                  ON installation.tenant_id = authority.tenant_id
                 AND installation.source_instance_id = authority.source_instance_id
                 AND installation.connector_installation_id = authority.connector_installation_id
                 AND installation.installation_generation = authority.installation_generation
                WHERE authority.tenant_id = %s AND authority.source_instance_id = %s
                  AND authority.connector_installation_id = %s
                  AND authority.installation_generation = %s
                """,
                (*key, asserted.installation_generation),
            )
            row = cursor.fetchone()
        if row is None or row["source_type"] != "notion":
            raise NotionAuthorityUnavailable("Notion authority assertion is unavailable")
        kind = cast(NotionAuthorityKind, row["authority_kind"])
        payload = row["authority_payload"]
        if kind not in {"pages", "data_sources", "resources"} or not isinstance(payload, dict):
            raise NotionAuthorityConflict("Notion authority kind or payload is malformed")
        digest = hashlib.sha256(
            _canonical_bytes({"authority": payload, "authority_kind": kind})
        ).hexdigest()
        if digest != row["authority_digest"] or digest != row["installation_authority_digest"]:
            raise NotionAuthorityConflict("Notion authority digest does not match its payload")
        model = (
            NotionInstallationAuthorityV1
            if kind == "pages"
            else NotionDataSourceAuthorityV1
            if kind == "data_sources"
            else ManagedNotionAuthorityV2
        )
        try:
            authority = model.model_validate_json(_canonical_bytes(payload), strict=True)
        except ValueError as error:
            raise NotionAuthorityConflict("Notion authority payload is invalid") from error
        if (
            authority.tenant_id != asserted.tenant_id
            or authority.source_instance_id != asserted.source_instance_id
            or authority.connector_installation_id != asserted.connector_installation_id
            or authority.installation_generation != asserted.installation_generation
        ):
            raise NotionAuthorityConflict("Notion authority payload does not match its storage key")
        active = authority.enabled and bool(row["enabled"]) and not bool(row["paused"])
        if active == authority.enabled:
            return authority
        return authority.model_copy(update={"enabled": active})

    def load_pages(self, assertion: AuthorityAssertionV1) -> NotionInstallationAuthorityV1:
        authority = self.load(assertion)
        if not isinstance(authority, NotionInstallationAuthorityV1):
            raise NotionAuthorityConflict("Notion authority kind is not pages")
        return authority

    def load_data_sources(self, assertion: AuthorityAssertionV1) -> NotionDataSourceAuthorityV1:
        authority = self.load(assertion)
        if not isinstance(authority, NotionDataSourceAuthorityV1):
            raise NotionAuthorityConflict("Notion authority kind is not data_sources")
        return authority


def _validated(authority: NotionAuthority) -> tuple[NotionAuthorityKind, dict[str, object]]:
    if isinstance(authority, NotionInstallationAuthorityV1):
        kind: NotionAuthorityKind = "pages"
        value: NotionAuthority = NotionInstallationAuthorityV1.model_validate(
            authority.model_dump(mode="python"), strict=True
        )
    elif isinstance(authority, NotionDataSourceAuthorityV1):
        kind = "data_sources"
        value = NotionDataSourceAuthorityV1.model_validate(
            authority.model_dump(mode="python"), strict=True
        )
    elif isinstance(authority, ManagedNotionAuthorityV2):
        kind = "resources"
        value = ManagedNotionAuthorityV2.model_validate(
            authority.model_dump(mode="python"), strict=True
        )
    else:
        raise TypeError("unsupported Notion authority type")
    return kind, cast(dict[str, object], _canonical_value(value.model_dump(mode="python")))


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(
        _canonical_value(value), ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def _canonical_value(value: object) -> object:
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat(timespec="microseconds")
    if isinstance(value, dict):
        return {str(key): _canonical_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_canonical_value(item) for item in value]
    if isinstance(value, (set, frozenset)):
        items = [_canonical_value(item) for item in value]
        return sorted(
            items,
            key=lambda item: json.dumps(
                item, ensure_ascii=False, sort_keys=True, separators=(",", ":")
            ),
        )
    return value
