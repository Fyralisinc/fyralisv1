"""Current, source-owned compatibility observations; never authorization or full-coverage proof."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.app.notion_installation_authority import notion_authority_digest_v1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionSnapshotV1,
    SourceConnectionStateV1,
)
from fyralis.connectors.notion.coverage import (
    UNSUPPORTED_BLOCK_TYPES,
    UNSUPPORTED_PROPERTY_TYPES,
    NotionCoverageIssueV1,
)
from fyralis.connectors.notion.managed_types import (
    ManagedNotionAuthorityV2,
    managed_notion_scope_ids_v2,
)
from fyralis.connectors.notion.types import (
    NotionDataSourceAuthorityV1,
    NotionInstallationAuthorityV1,
)
from fyralis.connectors.runtime import AcquisitionInstallationV1, RawCustodyReceiptV3
from fyralis.foundation import TenantId

ConnectionFactory = Callable[[], Connection[Any]]
Authority = ManagedNotionAuthorityV2 | NotionInstallationAuthorityV1 | NotionDataSourceAuthorityV1
UI_ISSUE_LIMIT = 50
_ALLOWED = {
    "block": UNSUPPORTED_BLOCK_TYPES,
    "property": UNSUPPORTED_PROPERTY_TYPES,
    "attachment": frozenset({"file"}),
}
_MAX_TYPES = sum(len(values) for values in _ALLOWED.values())


@dataclass(frozen=True, slots=True)
class NotionCoverageSummaryV1:
    observed_resource_count: int
    limited_resource_count: int
    limited_issue_count: int
    issues: tuple[NotionCoverageIssueV1, ...]
    truncated: bool
    latest_observed_at: datetime | None

    def __post_init__(self) -> None:
        if (
            any(
                type(value) is not int or value < 0
                for value in (
                    self.observed_resource_count,
                    self.limited_resource_count,
                    self.limited_issue_count,
                )
            )
            or self.limited_resource_count > self.observed_resource_count
            or self.limited_issue_count < self.limited_resource_count
            or not 0 <= len(self.issues) <= UI_ISSUE_LIMIT
            or len(self.issues) > self.limited_issue_count
            or self.truncated != (self.limited_issue_count > len(self.issues))
        ):
            raise ValueError("Notion coverage summary bounds are invalid")
        for issue in self.issues:
            _issues(issue.resource_id, (issue,))


class NotionCoverageAwaitingCapture(PermissionError):
    """Native setup activated, but acquisition has not registered its typed installation yet."""


class NotionCoverageConflict(ValueError):
    """The same observation time cannot assert conflicting custody or coverage truth."""


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _issues(resource: str, issues: tuple[NotionCoverageIssueV1, ...]) -> list[dict[str, str]]:
    values = set()
    for issue in issues:
        if (
            not isinstance(issue, NotionCoverageIssueV1)
            or issue.resource_id != resource
            or issue.surface not in _ALLOWED
            or issue.provider_type not in _ALLOWED[issue.surface]
        ):
            raise ValueError("Notion coverage issue is not an exact declared type")
        values.add((issue.surface, issue.provider_type))
    if len(values) > _MAX_TYPES:
        raise ValueError("Notion coverage issue bound exceeded")
    return [{"surface": surface, "provider_type": kind} for surface, kind in sorted(values)]


def _resource(resource: str, authority: Authority) -> tuple[str, str]:
    parts = resource.split("/")
    if len(parts) == 2 and parts[0] == "page":
        if parts[1] not in {page.page_id for page in getattr(authority, "selected_pages", ())}:
            raise PermissionError("Notion coverage page is outside approved authority")
        return resource + "/metadata", "notion_page_metadata"
    if len(parts) not in {2, 4} or parts[0] != "data_source":
        raise ValueError("Notion coverage resource identity is malformed")
    if parts[1] not in {
        item.data_source_id for item in getattr(authority, "selected_data_sources", ())
    }:
        raise PermissionError("Notion coverage data source is outside approved authority")
    if len(parts) == 2:
        return resource + "/query", "notion_data_source_query"
    if (
        parts[2] != "page"
        or not parts[3]
        or parts[3] in {page.page_id for page in getattr(authority, "selected_pages", ())}
    ):
        raise ValueError("Notion coverage row identity is malformed or overlaps selected pages")
    return resource + "/metadata", "notion_data_source_page_metadata"


class PostgresNotionCoverageStoreV1:
    def __init__(self, connect: ConnectionFactory, *, tenant_id: TenantId):
        self._connect = connect
        self._tenant = tenant_id

    def _authority(self, cursor: Any, installation: AcquisitionInstallationV1) -> Authority:
        if (
            installation.tenant_id != self._tenant
            or installation.source_type != "notion"
            or not installation.enabled
        ):
            raise PermissionError("Notion coverage tenant or source differs from runtime")
        cursor.execute(
            "SELECT native.source_type,"
            "native.authority_digest,native.credential_reference,native.enabled,native.paused,"
            "authority.authority_kind,authority.authority_payload,authority.authority_digest AS "
            "typed_digest "
            "FROM connector_runtime.ingestion_installations native "
            "LEFT JOIN connector_runtime.notion_installation_authorities authority "
            "ON authority.tenant_id=native.tenant_id AND "
            "authority.source_instance_id=native.source_instance_id "
            "AND authority.connector_installation_id=native.connector_installation_id "
            "AND authority.installation_generation=native.installation_generation "
            "WHERE native.tenant_id=%s AND native.source_instance_id=%s "
            "AND native.connector_installation_id=%s AND native.installation_generation=%s",
            (
                installation.tenant_id,
                installation.source_instance_id,
                installation.connector_installation_id,
                installation.installation_generation,
            ),
        )
        native = cursor.fetchone()
        if native is None:
            raise NotionCoverageAwaitingCapture("Notion coverage awaits registered acquisition")
        if (
            native["source_type"] != "notion"
            or not native["enabled"]
            or native["paused"]
            or native["authority_digest"] != installation.authority_digest
            or native["typed_digest"] != installation.authority_digest
            or native["credential_reference"] != installation.credential_reference
        ):
            raise PermissionError("Notion coverage native installation is not current")
        authority: Authority
        payload = json.dumps(native["authority_payload"])
        if native["authority_kind"] == "resources":
            authority = ManagedNotionAuthorityV2.model_validate_json(payload, strict=True)
        elif native["authority_kind"] == "pages":
            authority = NotionInstallationAuthorityV1.model_validate_json(payload, strict=True)
        elif native["authority_kind"] == "data_sources":
            authority = NotionDataSourceAuthorityV1.model_validate_json(payload, strict=True)
        else:
            raise ValueError("Notion coverage authority kind is invalid")
        if (
            not authority.enabled
            or notion_authority_digest_v1(authority) != installation.authority_digest
            or (
                authority.tenant_id,
                authority.source_instance_id,
                authority.connector_installation_id,
                authority.installation_generation,
            )
            != (
                installation.tenant_id,
                installation.source_instance_id,
                installation.connector_installation_id,
                installation.installation_generation,
            )
        ):
            raise PermissionError("Notion coverage typed authority differs from installation")
        cursor.execute(
            "SELECT installation_generation,snapshot FROM "
            "connector_runtime.source_connection_snapshots "
            "WHERE tenant_id=%s AND connector_installation_id=%s "
            "ORDER BY installation_generation DESC LIMIT 1",
            (installation.tenant_id, installation.connector_installation_id),
        )
        current = cursor.fetchone()
        if (
            current is None
            or current["installation_generation"] != installation.installation_generation
        ):
            raise PermissionError("Notion coverage generation is not current")
        snapshot = SourceConnectionSnapshotV1.model_validate_json(
            json.dumps(current["snapshot"]), strict=True
        )
        scopes = (
            managed_notion_scope_ids_v2(authority)
            if isinstance(authority, ManagedNotionAuthorityV2)
            else tuple(sorted(page.page_id for page in authority.selected_pages))
            if isinstance(authority, NotionInstallationAuthorityV1)
            else tuple(sorted(item.data_source_id for item in authority.selected_data_sources))
        )
        if (
            snapshot.state not in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
            or snapshot.authority_reference != authority.workspace_id
            or snapshot.selected_scope_ids != scopes
            or snapshot.secret_reference is None
            or snapshot.secret_reference.secret_id != installation.credential_reference
        ):
            raise PermissionError("Notion coverage native approval is unavailable")
        return authority

    def record(
        self,
        installation: AcquisitionInstallationV1,
        resource_id: str,
        closing_receipt: RawCustodyReceiptV3,
        issues: tuple[NotionCoverageIssueV1, ...],
    ) -> None:
        typed = _issues(resource_id, issues)
        key = (
            installation.tenant_id,
            installation.source_instance_id,
            installation.connector_installation_id,
            installation.installation_generation,
            resource_id,
        )
        if (
            closing_receipt.tenant_id,
            closing_receipt.source_instance_id,
            closing_receipt.connector_installation_id,
            closing_receipt.installation_generation,
        ) != key[:4]:
            raise PermissionError("Notion coverage receipt authority differs")
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            authority = self._authority(cursor, installation)
            expected_resource, expected_kind = _resource(resource_id, authority)
            if (closing_receipt.resource_id, closing_receipt.resource_kind) != (
                expected_resource,
                expected_kind,
            ):
                raise ValueError("Notion coverage requires its exact closing receipt")
            cursor.execute(
                "SELECT status,cycle_complete,receipt_payload,receipt_digest FROM "
                "connector_runtime.raw_capture_attempts "
                "WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s "
                "AND installation_generation=%s AND capture_id=%s",
                (*key[:4], closing_receipt.capture_id),
            )
            raw = cursor.fetchone()
            if (
                raw is None
                or raw["status"] != "complete"
                or raw["cycle_complete"] is not True
                or raw["receipt_payload"] is None
                or _digest(raw["receipt_payload"]) != raw["receipt_digest"]
                or RawCustodyReceiptV3.model_validate_json(
                    json.dumps(raw["receipt_payload"]), strict=True
                )
                != closing_receipt
            ):
                raise ValueError("Notion coverage lacks exact complete native custody")
            observation = _digest(
                {
                    "authority": installation.authority_digest,
                    "receipt": closing_receipt.model_dump(mode="json"),
                    "resource_id": resource_id,
                    "issues": typed,
                }
            )
            cursor.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (json.dumps(key),)
            )
            cursor.execute(
                "SELECT observed_at,observation_digest FROM "
                "connector_runtime.notion_resource_coverage_current "
                "WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s "
                "AND installation_generation=%s AND resource_id=%s FOR UPDATE",
                key,
            )
            prior = cursor.fetchone()
            if prior is not None:
                if prior["observed_at"] > closing_receipt.captured_at:
                    return
                if prior["observed_at"] == closing_receipt.captured_at:
                    if prior["observation_digest"] != observation:
                        raise NotionCoverageConflict(
                            "Notion coverage observation conflicts at the same time"
                        )
                    return
            if not typed and ("/page/" in resource_id or resource_id.startswith("page/")):
                parts = resource_id.split("/")
                document = (
                    "notion:page:" + parts[1]
                    if parts[0] == "page"
                    else "notion:data_source:" + parts[1] + ":page:" + parts[3]
                )
                cursor.execute(
                    "SELECT "
                    "count(*),bool_and(evidence.current_native_source_authority_valid("
                    "s.tenant_id,s.evidence_id)) "
                    "FROM evidence.document_heads h JOIN evidence.document_revision_sections s "
                    "ON s.tenant_id=h.tenant_id AND s.source_instance_id=h.source_instance_id "
                    "AND s.document_key=h.document_key AND s.revision_key=h.current_revision_key "
                    "WHERE h.tenant_id=%s AND h.source_instance_id=%s AND h.document_key=%s AND "
                    "h.is_active",
                    (key[0], key[1], document),
                )
                projected = cursor.fetchone()
                if (
                    projected is None
                    or projected["count"] == 0
                    or projected["bool_and"] is not True
                ):
                    raise ValueError(
                        "Notion coverage cannot clear before successful native projection"
                    )
            cursor.execute(
                "INSERT INTO connector_runtime.notion_resource_coverage_current "
                "(tenant_id,source_instance_id,connector_installation_id,installation_generation,resource_id,"
                "authority_digest,observation_capture_id,observed_at,"
                "observation_digest,outcome,issues) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                "ON CONFLICT "
                "(tenant_id,source_instance_id,connector_installation_id,"
                "installation_generation,resource_id) "
                "DO UPDATE SET "
                "authority_digest=EXCLUDED.authority_digest,observation_capture_id=EXCLUDED.observation_capture_id,"
                "observed_at=EXCLUDED.observed_at,observation_digest=EXCLUDED.observation_digest,"
                "outcome=EXCLUDED.outcome,issues=EXCLUDED.issues,recorded_at=clock_timestamp()",
                (
                    *key,
                    installation.authority_digest,
                    closing_receipt.capture_id,
                    closing_receipt.captured_at,
                    observation,
                    "coverage_limited" if typed else "supported",
                    Jsonb(typed),
                ),
            )
            self._authority(cursor, installation)

    def read_current(self, installation: AcquisitionInstallationV1) -> NotionCoverageSummaryV1:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            authority = self._authority(cursor, installation)
            key = (
                installation.tenant_id,
                installation.source_instance_id,
                installation.connector_installation_id,
                installation.installation_generation,
                installation.authority_digest,
            )
            cursor.execute(
                "SELECT count(*) AS observed,"
                "count(*) FILTER(WHERE outcome='coverage_limited') AS limited,"
                "COALESCE(sum(jsonb_array_length(issues)),0) AS issue_total,"
                "max(observed_at) AS latest FROM "
                "connector_runtime.notion_resource_coverage_current "
                "WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s "
                "AND installation_generation=%s AND authority_digest=%s",
                key,
            )
            counts = cursor.fetchone()
            if counts is None:
                raise RuntimeError("Notion coverage counts are unavailable")
            cursor.execute(
                "SELECT resource_id,issue FROM connector_runtime.notion_resource_coverage_current,"
                "LATERAL jsonb_array_elements(issues) AS issue "
                "WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s "
                "AND installation_generation=%s AND authority_digest=%s AND "
                "outcome='coverage_limited' "
                "ORDER BY observed_at DESC,resource_id,issue->>'surface',issue->>'provider_type' "
                "LIMIT %s",
                (*key, UI_ISSUE_LIMIT),
            )
            result = []
            seen = set()
            for row in cursor.fetchall():
                _resource(row["resource_id"], authority)
                value = row["issue"]
                if (
                    type(value) is not dict
                    or set(value) != {"surface", "provider_type"}
                    or value["surface"] not in _ALLOWED
                    or value["provider_type"] not in _ALLOWED[value["surface"]]
                ):
                    raise ValueError("Notion stored coverage type is invalid")
                pair = (row["resource_id"], value["surface"], value["provider_type"])
                if pair in seen:
                    raise ValueError("Notion stored coverage repeats an issue")
                seen.add(pair)
                result.append(
                    NotionCoverageIssueV1(
                        row["resource_id"], value["surface"], value["provider_type"], ""
                    )
                )
            self._authority(cursor, installation)
            return NotionCoverageSummaryV1(
                counts["observed"],
                counts["limited"],
                int(counts["issue_total"]),
                tuple(result),
                counts["issue_total"] > len(result),
                counts["latest"],
            )
