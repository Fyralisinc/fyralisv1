from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import datetime
from typing import Any, cast

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.ingestion import AuthorityAssertionV1, TrustedJiraAuthorityV1

ConnectionFactory = Callable[[], Connection[Any]]


class JiraAuthorityError(Exception):
    pass


class JiraAuthorityConflict(JiraAuthorityError):
    pass


class JiraAuthorityUnavailable(JiraAuthorityError):
    pass


def jira_authority_digest_v1(authority: TrustedJiraAuthorityV1) -> str:
    value = TrustedJiraAuthorityV1.model_validate(authority.model_dump(mode="python"), strict=True)
    return hashlib.sha256(_canonical_bytes(value.model_dump(mode="python"))).hexdigest()


class PostgresJiraInstallationAuthorityStore:
    """Immutable typed Jira authority generations with current-installation fencing."""

    def __init__(self, connect: ConnectionFactory) -> None:
        self._connect = connect

    def record(self, authority: TrustedJiraAuthorityV1, *, recorded_at: datetime) -> None:
        value = TrustedJiraAuthorityV1.model_validate(
            authority.model_dump(mode="python"), strict=True
        )
        if recorded_at.tzinfo is None or recorded_at.utcoffset() is None:
            raise ValueError("Jira authority record clock must be timezone-aware")
        trusted = value.installation
        payload = cast(dict[str, object], _canonical_value(value.model_dump(mode="python")))
        digest = hashlib.sha256(_canonical_bytes(payload)).hexdigest()
        key = (
            trusted.tenant_id,
            trusted.source_instance_id,
            trusted.connector_installation_id,
        )
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute("SELECT set_config('fyralis.tenant_id', %s, true)", (trusted.tenant_id,))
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
                raise JiraAuthorityUnavailable("Jira installation is not registered")
            if (
                installation["source_type"] != "jira"
                or int(installation["installation_generation"]) != trusted.installation_generation
                or str(installation["authority_digest"]) != digest
                or bool(installation["enabled"]) != trusted.active
            ):
                raise JiraAuthorityConflict(
                    "Jira typed authority does not match the current installation generation"
                )
            cursor.execute(
                """
                INSERT INTO connector_runtime.jira_installation_authorities (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, authority_digest, authority_payload, recorded_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation
                ) DO NOTHING
                """,
                (
                    *key,
                    trusted.installation_generation,
                    digest,
                    Jsonb(payload),
                    recorded_at,
                ),
            )
            cursor.execute(
                """
                SELECT authority_digest, authority_payload
                FROM connector_runtime.jira_installation_authorities
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                """,
                (*key, trusted.installation_generation),
            )
            stored = cursor.fetchone()
            assert stored is not None
            if str(stored["authority_digest"]) != digest or _canonical_bytes(
                stored["authority_payload"]
            ) != _canonical_bytes(payload):
                raise JiraAuthorityConflict(
                    "Jira authority generation already contains different authority"
                )

    def load(self, assertion: AuthorityAssertionV1) -> TrustedJiraAuthorityV1:
        asserted = AuthorityAssertionV1.model_validate(
            assertion.model_dump(mode="python"), strict=True
        )
        if asserted.source_type != "jira":
            raise JiraAuthorityUnavailable("Jira authority assertion is unavailable")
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
                "SELECT set_config('fyralis.tenant_id', %s, true)", (asserted.tenant_id,)
            )
            cursor.execute(
                """
                SELECT authority.authority_digest AS typed_authority_digest,
                       authority.authority_payload,
                       installation.enabled, installation.paused,
                       installation.source_type,
                       installation.authority_digest AS installation_authority_digest
                FROM connector_runtime.jira_installation_authorities AS authority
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
        if row is None or row["source_type"] != "jira":
            raise JiraAuthorityUnavailable("Jira authority assertion is unavailable")
        payload = row["authority_payload"]
        if not isinstance(payload, dict):
            raise JiraAuthorityConflict("Jira authority payload is malformed")
        digest = hashlib.sha256(_canonical_bytes(payload)).hexdigest()
        if digest != row["typed_authority_digest"]:
            raise JiraAuthorityConflict("Jira authority digest does not match its payload")
        if digest != row["installation_authority_digest"]:
            raise JiraAuthorityConflict("Jira authority digest does not match installation")
        try:
            authority = TrustedJiraAuthorityV1.model_validate_json(
                _canonical_bytes(payload), strict=True
            )
        except ValueError as error:
            raise JiraAuthorityConflict("Jira authority payload is invalid") from error
        trusted = authority.installation
        if (
            trusted.tenant_id != asserted.tenant_id
            or trusted.source_instance_id != asserted.source_instance_id
            or trusted.connector_installation_id != asserted.connector_installation_id
            or trusted.installation_generation != asserted.installation_generation
            or trusted.source_type != asserted.source_type
        ):
            raise JiraAuthorityConflict("Jira authority payload does not match its storage key")
        active = trusted.active and bool(row["enabled"]) and not bool(row["paused"])
        if active == trusted.active:
            return authority
        return authority.model_copy(
            update={"installation": trusted.model_copy(update={"active": active})}
        )


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(
        _canonical_value(value), ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def _canonical_value(value: object) -> object:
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
