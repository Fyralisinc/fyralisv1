from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta, timezone
from typing import Annotated, Any, Literal

from psycopg.rows import dict_row
from pydantic import Field, field_validator, model_validator

from fyralis.app.notion_installation_authority import (
    ConnectionFactory,
    NotionAuthority,
    notion_authority_digest_v1,
)
from fyralis.connectors import (
    NotionDataSourceAuthorityV1,
    NotionInstallationAuthorityV1,
    canonical_notion_object_id,
)
from fyralis.connectors.notion.managed_types import (
    ManagedNotionAuthorityV2,
    managed_notion_scope_ids_v2,
)
from fyralis.evidence import DocumentEntitlement, EntitlementCapability
from fyralis.foundation import Contract, PrincipalContext, PrincipalId, TenantId

NOTION_INGESTION_PRINCIPAL_V1 = PrincipalId("notion-ingestion")

NotionAuthorityKind = Literal["pages", "data_sources"]
PositiveInteger = Annotated[int, Field(ge=1)]
NonBlank = Annotated[str, Field(min_length=1, max_length=1024, pattern=r"\S")]


class NotionSingleOperatorAuthorizationError(Exception):
    pass


class NotionSingleOperatorAuthorizationConflict(NotionSingleOperatorAuthorizationError):
    pass


class NotionSingleOperatorAuthorizationUnavailable(NotionSingleOperatorAuthorizationError):
    pass


class NotionSingleOperatorAuthorizationV1(Contract):
    """One trusted local operator assignment for one selected Notion resource."""

    tenant_id: TenantId
    source_instance_id: NonBlank
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    authority_kind: NotionAuthorityKind
    resource_id: NonBlank
    principal_id: PrincipalId
    policy_version: PositiveInteger
    observed_at: datetime

    @field_validator("resource_id")
    @classmethod
    def canonical_resource_id(cls, value: str) -> str:
        return canonical_notion_object_id(value)

    @model_validator(mode="after")
    def aware_observation(self) -> NotionSingleOperatorAuthorizationV1:
        if self.observed_at.tzinfo is None or self.observed_at.utcoffset() is None:
            raise ValueError("Notion authorization observation time must be timezone-aware")
        return self


def notion_resource_compartment_v1(kind: NotionAuthorityKind, resource_id: str) -> str:
    canonical_id = canonical_notion_object_id(resource_id)
    prefix = "notion.page" if kind == "pages" else "notion.data_source"
    return f"{prefix}:{canonical_id}"


class PostgresNotionSingleOperatorAuthorizationStore:
    """Persist and reload the disabled-by-default single-operator Notion policy."""

    def __init__(self, connect: ConnectionFactory) -> None:
        self._connect = connect

    def record(
        self,
        authorization: NotionSingleOperatorAuthorizationV1,
        *,
        authority: NotionAuthority,
    ) -> None:
        if isinstance(authority, ManagedNotionAuthorityV2):
            raise NotionSingleOperatorAuthorizationConflict(
                "managed resource authorities require native service issuance"
            )
        if authorization.principal_id == NOTION_INGESTION_PRINCIPAL_V1:
            raise NotionSingleOperatorAuthorizationConflict(
                "reserved ingestion principal requires native approval issuance"
            )
        self._record(authorization, authority=authority, managed=False)

    def record_ingestion_service(
        self,
        authority: NotionInstallationAuthorityV1 | ManagedNotionAuthorityV2,
        *,
        observed_at: datetime,
    ) -> None:
        resources: list[tuple[NotionAuthorityKind, str]] = [
            ("pages", page.page_id) for page in authority.selected_pages
        ]
        if isinstance(authority, ManagedNotionAuthorityV2):
            resources.extend(
                ("data_sources", item.data_source_id) for item in authority.selected_data_sources
            )
        for kind, resource_id in resources:
            self._record(
                NotionSingleOperatorAuthorizationV1(
                    tenant_id=authority.tenant_id,
                    source_instance_id=authority.source_instance_id,
                    connector_installation_id=authority.connector_installation_id,
                    installation_generation=authority.installation_generation,
                    authority_kind=kind,
                    resource_id=resource_id,
                    principal_id=NOTION_INGESTION_PRINCIPAL_V1,
                    policy_version=1,
                    observed_at=observed_at,
                ),
                authority=authority,
                managed=True,
            )

    def _record(
        self,
        authorization: NotionSingleOperatorAuthorizationV1,
        *,
        authority: NotionAuthority,
        managed: bool,
    ) -> None:
        assigned = NotionSingleOperatorAuthorizationV1.model_validate(
            authorization.model_dump(mode="python"), strict=True
        )
        # PostgreSQL retains this instant, not the issuing process's textual UTC offset.
        assigned = assigned.model_copy(update={"observed_at": assigned.observed_at.astimezone(UTC)})
        trusted = self._matching_authority(assigned, authority)
        if managed:
            self._selected_access(trusted, assigned.authority_kind, assigned.resource_id)
        else:
            self._resource_access(trusted, assigned.authority_kind, assigned.resource_id)
        digest = _authorization_digest(assigned)
        key = (
            assigned.tenant_id,
            assigned.source_instance_id,
            assigned.connector_installation_id,
            assigned.installation_generation,
            assigned.authority_kind,
            assigned.resource_id,
        )
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                "SELECT set_config('fyralis.tenant_id', %s, true)",
                (assigned.tenant_id,),
            )
            cursor.execute(
                """
                SELECT installation.enabled, installation.paused, installation.source_type,
                       installation.authority_digest AS installation_digest,
                       authority.authority_kind, authority.authority_digest
                FROM connector_runtime.ingestion_installations AS installation
                JOIN connector_runtime.notion_installation_authorities AS authority
                  ON authority.tenant_id = installation.tenant_id
                 AND authority.source_instance_id = installation.source_instance_id
                 AND authority.connector_installation_id = installation.connector_installation_id
                 AND authority.installation_generation = installation.installation_generation
                WHERE installation.tenant_id = %s AND installation.source_instance_id = %s
                  AND installation.connector_installation_id = %s
                  AND installation.installation_generation = %s
                FOR SHARE OF installation
                """,
                key[:4],
            )
            current = cursor.fetchone()
            self._require_current_database_authority(current, trusted, assigned.authority_kind)
            if managed:
                self._require_managed_approval(cursor, trusted, lock=True)
                cursor.execute(
                    "SELECT principal_id,policy_version,observed_at "
                    "FROM connector_runtime.notion_single_operator_authorizations "
                    "WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s "
                    "AND installation_generation=%s AND authority_kind=%s AND resource_id=%s",
                    key,
                )
                previous = cursor.fetchone()
                if previous is not None:
                    if (
                        previous["principal_id"] != NOTION_INGESTION_PRINCIPAL_V1
                        or previous["policy_version"] != 1
                    ):
                        raise NotionSingleOperatorAuthorizationConflict(
                            "selected resource has a different explicit operator policy"
                        )
                    assigned = assigned.model_copy(
                        update={"observed_at": previous["observed_at"].astimezone(UTC)}
                    )
                    digest = _authorization_digest(assigned)
            cursor.execute(
                """
                INSERT INTO connector_runtime.notion_single_operator_authorizations (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, authority_kind, resource_id,
                    principal_id, policy_version, observed_at, authorization_digest
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, authority_kind, resource_id
                ) DO NOTHING
                """,
                (
                    *key,
                    assigned.principal_id,
                    assigned.policy_version,
                    assigned.observed_at,
                    digest,
                ),
            )
            cursor.execute(
                """
                SELECT principal_id, policy_version, observed_at, authorization_digest
                FROM connector_runtime.notion_single_operator_authorizations
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND authority_kind = %s AND resource_id = %s
                """,
                key,
            )
            stored = cursor.fetchone()
        assert stored is not None
        if (
            stored["principal_id"] != assigned.principal_id
            or int(stored["policy_version"]) != assigned.policy_version
            or stored["observed_at"].astimezone(UTC) != assigned.observed_at
        ):
            raise NotionSingleOperatorAuthorizationConflict(
                "Notion resource already has a different operator authorization"
            )
        if stored["authorization_digest"] != digest:
            _verified_assignment(assigned, stored["authorization_digest"])

    def load_page(
        self, authority: NotionInstallationAuthorityV1 | ManagedNotionAuthorityV2, page_id: str
    ) -> tuple[DocumentEntitlement, PrincipalContext]:
        assigned, access = self._load(authority, "pages", page_id)
        return self._entitlement(assigned, access), self._principal(assigned, access)

    def load_data_source(
        self, authority: NotionDataSourceAuthorityV1 | ManagedNotionAuthorityV2, data_source_id: str
    ) -> tuple[PrincipalContext, DocumentEntitlement]:
        assigned, access = self._load(authority, "data_sources", data_source_id)
        return self._principal(assigned, access), self._entitlement(assigned, access)

    def _load(
        self,
        authority: NotionAuthority,
        kind: NotionAuthorityKind,
        resource_id: str,
    ) -> tuple[NotionSingleOperatorAuthorizationV1, frozenset[str]]:
        canonical_id = canonical_notion_object_id(resource_id)
        if not authority.enabled:
            raise NotionSingleOperatorAuthorizationUnavailable(
                "Notion operator authorization is inactive or stale"
            )
        access = self._selected_access(authority, kind, canonical_id)
        key = (
            authority.tenant_id,
            authority.source_instance_id,
            authority.connector_installation_id,
            authority.installation_generation,
            kind,
            canonical_id,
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
                SELECT assignment.principal_id, assignment.policy_version,
                       assignment.observed_at, assignment.authorization_digest,
                       installation.enabled, installation.paused, installation.source_type,
                       installation.authority_digest AS installation_digest,
                       authority.authority_kind,
                       authority.authority_digest
                FROM connector_runtime.notion_single_operator_authorizations AS assignment
                JOIN connector_runtime.notion_installation_authorities AS authority
                  ON authority.tenant_id = assignment.tenant_id
                 AND authority.source_instance_id = assignment.source_instance_id
                 AND authority.connector_installation_id = assignment.connector_installation_id
                 AND authority.installation_generation = assignment.installation_generation
                JOIN connector_runtime.ingestion_installations AS installation
                  ON installation.tenant_id = authority.tenant_id
                 AND installation.source_instance_id = authority.source_instance_id
                 AND installation.connector_installation_id = authority.connector_installation_id
                 AND installation.installation_generation = authority.installation_generation
                WHERE assignment.tenant_id = %s AND assignment.source_instance_id = %s
                  AND assignment.connector_installation_id = %s
                  AND assignment.installation_generation = %s
                  AND assignment.authority_kind = %s AND assignment.resource_id = %s
                """,
                key,
            )
            row = cursor.fetchone()
            if row is not None:
                self._require_current_database_authority(row, authority, kind)
                if row["principal_id"] == NOTION_INGESTION_PRINCIPAL_V1:
                    self._require_managed_approval(cursor, authority)
                else:
                    self._resource_access(authority, kind, canonical_id)
        if row is None:
            raise NotionSingleOperatorAuthorizationUnavailable(
                "Notion selected resource has no current operator authorization"
            )
        self._require_current_database_authority(row, authority, kind)
        assigned = NotionSingleOperatorAuthorizationV1(
            tenant_id=authority.tenant_id,
            source_instance_id=authority.source_instance_id,
            connector_installation_id=authority.connector_installation_id,
            installation_generation=authority.installation_generation,
            authority_kind=kind,
            resource_id=canonical_id,
            principal_id=row["principal_id"],
            policy_version=int(row["policy_version"]),
            observed_at=row["observed_at"],
        )
        return _verified_assignment(assigned, row["authorization_digest"]), access

    def _matching_authority(
        self,
        assigned: NotionSingleOperatorAuthorizationV1,
        authority: NotionAuthority,
    ) -> NotionAuthority:
        expected_kind: NotionAuthorityKind = (
            assigned.authority_kind
            if isinstance(authority, ManagedNotionAuthorityV2)
            else "pages"
            if isinstance(authority, NotionInstallationAuthorityV1)
            else "data_sources"
        )
        if (
            assigned.authority_kind != expected_kind
            or assigned.tenant_id != authority.tenant_id
            or assigned.source_instance_id != authority.source_instance_id
            or assigned.connector_installation_id != authority.connector_installation_id
            or assigned.installation_generation != authority.installation_generation
        ):
            raise NotionSingleOperatorAuthorizationConflict(
                "Notion operator authorization does not match its authority"
            )
        if not authority.enabled:
            raise NotionSingleOperatorAuthorizationUnavailable(
                "Notion operator authorization authority is inactive or stale"
            )
        return authority

    @staticmethod
    def _require_current_database_authority(
        row: dict[str, object] | None,
        authority: NotionAuthority,
        kind: NotionAuthorityKind,
    ) -> None:
        digest = notion_authority_digest_v1(authority)
        if row is None:
            raise NotionSingleOperatorAuthorizationUnavailable(
                "Notion operator authorization authority is inactive or stale"
            )
        if not bool(row["enabled"]) or bool(row["paused"]):
            raise NotionSingleOperatorAuthorizationUnavailable(
                "Notion operator authorization is inactive or stale"
            )
        if (
            row["source_type"] != "notion"
            or row["authority_kind"]
            != ("resources" if isinstance(authority, ManagedNotionAuthorityV2) else kind)
            or row["installation_digest"] != digest
            or row["authority_digest"] != digest
        ):
            raise NotionSingleOperatorAuthorizationConflict(
                "Notion operator authorization authority digest or kind is stale"
            )

    @staticmethod
    def _selected_access(
        authority: NotionAuthority,
        kind: NotionAuthorityKind,
        resource_id: str,
    ) -> frozenset[str]:
        actual: frozenset[str] | None = None
        if kind == "pages" and isinstance(
            authority, (NotionInstallationAuthorityV1, ManagedNotionAuthorityV2)
        ):
            for page in authority.selected_pages:
                if page.page_id == resource_id:
                    actual = page.access.required_compartments
                    break
        elif kind == "data_sources" and isinstance(
            authority, (NotionDataSourceAuthorityV1, ManagedNotionAuthorityV2)
        ):
            for data_source in authority.selected_data_sources:
                if data_source.data_source_id == resource_id:
                    actual = data_source.access.required_compartments
                    break
        if actual is None:
            raise NotionSingleOperatorAuthorizationUnavailable(
                "Notion resource is not selected by current authority"
            )
        return actual

    @classmethod
    def _resource_access(
        cls, authority: NotionAuthority, kind: NotionAuthorityKind, resource_id: str
    ) -> frozenset[str]:
        actual = cls._selected_access(authority, kind, resource_id)
        expected = frozenset({notion_resource_compartment_v1(kind, resource_id)})
        if actual != expected:
            raise NotionSingleOperatorAuthorizationConflict(
                "Notion selected resource lacks its deterministic resource compartment"
            )
        return expected

    @staticmethod
    def _require_managed_approval(
        cursor: Any, authority: NotionAuthority, *, lock: bool = False
    ) -> None:
        cursor.execute(
            "SELECT installation_generation,snapshot "
            "FROM connector_runtime.source_connection_snapshots "
            "WHERE tenant_id=%s AND connector_installation_id=%s "
            "ORDER BY installation_generation DESC LIMIT 1" + (" FOR SHARE" if lock else ""),
            (authority.tenant_id, authority.connector_installation_id),
        )
        row = cursor.fetchone()
        selected = (
            managed_notion_scope_ids_v2(authority)
            if isinstance(authority, ManagedNotionAuthorityV2)
            else tuple(page.page_id for page in authority.selected_pages)
            if isinstance(authority, NotionInstallationAuthorityV1)
            else ()
        )
        snapshot = row["snapshot"] if row is not None else {}
        if (
            row is None
            or row["installation_generation"] != authority.installation_generation
            or snapshot.get("state") not in {"active", "healthy"}
            or snapshot.get("authority_reference") != authority.workspace_id
            or tuple(snapshot.get("selected_scope_ids", ())) != selected
        ):
            raise NotionSingleOperatorAuthorizationUnavailable(
                "Notion ingestion service requires exact current native approval"
            )

    @staticmethod
    def _principal(
        assigned: NotionSingleOperatorAuthorizationV1,
        access: frozenset[str],
    ) -> PrincipalContext:
        return PrincipalContext(
            tenant_id=assigned.tenant_id,
            principal_id=assigned.principal_id,
            compartments=access,
            policy_version=assigned.policy_version,
        )

    @staticmethod
    def _entitlement(
        assigned: NotionSingleOperatorAuthorizationV1,
        access: frozenset[str],
    ) -> DocumentEntitlement:
        if assigned.principal_id == NOTION_INGESTION_PRINCIPAL_V1:
            return DocumentEntitlement(
                capability=EntitlementCapability.FINE_GRAINED,
                allowed_principal_ids=(assigned.principal_id,),
                source_acl_version=f"notion-ingestion-service-v1:{assigned.installation_generation}:{assigned.policy_version}:{_authorization_digest(assigned)}",
                observed_at=assigned.observed_at,
            )
        acl_digest = hashlib.sha256(
            _canonical_bytes(
                {
                    "authorization": assigned.model_dump(mode="json"),
                    "required_compartments": sorted(access),
                }
            )
        ).hexdigest()
        return DocumentEntitlement(
            capability=EntitlementCapability.FINE_GRAINED,
            allowed_principal_ids=(assigned.principal_id,),
            source_acl_version=f"notion-single-operator-v1:{acl_digest}",
            observed_at=assigned.observed_at,
        )


def _verified_assignment(
    assigned: NotionSingleOperatorAuthorizationV1, expected_digest: str
) -> NotionSingleOperatorAuthorizationV1:
    instant = assigned.observed_at.astimezone(UTC)
    canonical = assigned.model_copy(update={"observed_at": instant})
    if _authorization_digest(canonical) == expected_digest:
        return canonical
    if _authorization_digest(assigned) == expected_digest:
        return assigned

    # Old receipts include an ISO minute offset not retained by timestamptz. Recover only a
    # spelling of the same instant and complete assignment that exactly matches the stored hash.
    # Most historical civil zones use a quarter-hour offset; try those first on the legacy path.
    for minutes in (*range(-1425, 1426, 15), *range(-1439, 1440)):
        if not minutes:
            continue
        zone = timezone(timedelta(minutes=minutes))
        try:
            timestamp = instant.astimezone(zone)
        except OverflowError:
            continue
        candidate = assigned.model_copy(update={"observed_at": timestamp})
        if _authorization_digest(candidate) == expected_digest:
            return candidate
    raise NotionSingleOperatorAuthorizationConflict(
        "Notion operator authorization digest does not match its payload"
    )


def _authorization_digest(authorization: NotionSingleOperatorAuthorizationV1) -> str:
    return hashlib.sha256(_canonical_bytes(authorization.model_dump(mode="json"))).hexdigest()


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


__all__ = [
    "NotionSingleOperatorAuthorizationConflict",
    "NotionSingleOperatorAuthorizationUnavailable",
    "NotionSingleOperatorAuthorizationV1",
    "PostgresNotionSingleOperatorAuthorizationStore",
    "notion_resource_compartment_v1",
]
