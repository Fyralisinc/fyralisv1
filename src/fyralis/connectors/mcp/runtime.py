from __future__ import annotations

import hashlib
import json
import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Annotated, Any, Literal, cast

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import AwareDatetime, Field, SecretStr, field_validator, model_validator

from fyralis.connectors.runtime import RawCustodyReceiptV3
from fyralis.foundation import Contract, SourceInstanceId, TenantId

ConnectionFactory = Callable[[], Connection[Any]]
NonBlank = Annotated[str, Field(min_length=1, max_length=1024, pattern=r"\S")]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
CaptureId = Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]
PositiveInteger = Annotated[int, Field(ge=1)]
NonNegativeInteger = Annotated[int, Field(ge=0)]


class McpCycleError(Exception):
    pass


class McpCycleConflict(McpCycleError):
    pass


class McpRetryExhausted(McpCycleConflict):
    pass


class McpSourceV1(StrEnum):
    AWS = "aws"
    FIGMA = "figma"
    GITHUB = "github"
    JIRA = "jira"
    MIRO = "miro"
    NOTION = "notion"
    SLACK = "slack"


class McpTerminalDispositionV1(StrEnum):
    OBSERVED = "observed"
    CAPPED = "capped"
    EXCLUDED = "excluded"
    INACCESSIBLE = "inaccessible"
    UNSUPPORTED = "unsupported"


class McpLanePolicyV1(Contract):
    """Source-owned cadence and retry bounds for one named acquisition lane."""

    lane: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")]
    changed_interval: timedelta
    stable_interval: timedelta
    incomplete_interval: timedelta
    max_retry_after: timedelta
    retry_limit: Annotated[int, Field(ge=0, le=100)]

    @field_validator(
        "changed_interval", "stable_interval", "incomplete_interval", "max_retry_after"
    )
    @classmethod
    def duration_is_positive(cls, value: timedelta) -> timedelta:
        if value <= timedelta(0):
            raise ValueError("MCP lane durations must be positive")
        return value

    @property
    def digest(self) -> str:
        return _digest(self.model_dump(mode="json"))


class McpCyclePlanV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    source: McpSourceV1
    authority_digest: Sha256Hex
    cycle_id: Sha256Hex
    opened_at: AwareDatetime
    lane_policy: McpLanePolicyV1
    resource_ids: Annotated[tuple[NonBlank, ...], Field(min_length=1)]
    reconciliation: bool

    @field_validator("resource_ids")
    @classmethod
    def resources_are_unique_and_sorted(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        if len(values) != len(set(values)):
            raise ValueError("MCP cycle resources must be unique")
        return tuple(sorted(values))

    @model_validator(mode="after")
    def cycle_identity_is_exact(self) -> McpCyclePlanV1:
        expected = mcp_cycle_id_v1(
            tenant_id=str(self.tenant_id),
            source_instance_id=str(self.source_instance_id),
            connector_installation_id=self.connector_installation_id,
            installation_generation=self.installation_generation,
            source=self.source,
            lane=self.lane_policy.lane,
            authority_digest=self.authority_digest,
            resource_ids=self.resource_ids,
            opened_at=self.opened_at,
        )
        if self.cycle_id != expected:
            raise ValueError("MCP cycle ID does not match its immutable plan")
        return self

    @property
    def plan_digest(self) -> str:
        return _digest(self.model_dump(mode="json"))


class McpCycleLeaseV1(Contract):
    cycle_id: Sha256Hex
    owner_id: NonBlank
    lease_token: SecretStr
    fencing_token: PositiveInteger
    expires_at: AwareDatetime


class McpRawCustodyReceiptV1(Contract):
    authority_digest: Sha256Hex
    custody: RawCustodyReceiptV3

    @property
    def receipt_digest(self) -> str:
        return _digest(self.custody.model_dump(mode="json"))


class McpPageCommitV1(Contract):
    resource_id: NonBlank
    custody: McpRawCustodyReceiptV1
    page_digest: Sha256Hex
    cursor_before: Annotated[str, Field(min_length=1, max_length=4096)] | None = None
    cursor_after: Annotated[str, Field(min_length=1, max_length=4096)] | None = None
    expected_cursor_version: NonNegativeInteger
    terminal_disposition: McpTerminalDispositionV1 | None = None
    disposition_detail: Annotated[str, Field(min_length=1, max_length=4096)] | None = None

    @model_validator(mode="after")
    def terminal_detail_is_explicit(self) -> McpPageCommitV1:
        if (
            self.terminal_disposition
            in {
                McpTerminalDispositionV1.CAPPED,
                McpTerminalDispositionV1.EXCLUDED,
                McpTerminalDispositionV1.INACCESSIBLE,
                McpTerminalDispositionV1.UNSUPPORTED,
            }
            and self.disposition_detail is None
        ):
            raise ValueError("non-observed terminal dispositions require a detail")
        if self.terminal_disposition is None and self.disposition_detail is not None:
            raise ValueError("non-terminal page cannot carry a disposition detail")
        return self

    @property
    def commit_digest(self) -> str:
        return _digest(self.model_dump(mode="json"))


class McpResourceCheckpointV1(Contract):
    resource_id: NonBlank
    cursor_value: Annotated[str, Field(min_length=1, max_length=4096)] | None = None
    cursor_version: NonNegativeInteger
    page_count: NonNegativeInteger
    terminal_disposition: McpTerminalDispositionV1 | None = None
    disposition_detail: str | None = None
    last_page_digest: Sha256Hex | None = None


class McpCycleDeferralV1(Contract):
    cycle_id: Sha256Hex
    retry_count: NonNegativeInteger
    next_eligible_at: AwareDatetime
    reason: Literal["rate_limit", "incomplete"]


class McpCoveredPageV1(Contract):
    capture_id: CaptureId
    page_digest: Sha256Hex
    custody_receipt_digest: Sha256Hex
    cursor_version_after: PositiveInteger


class McpCoveredResourceV1(Contract):
    resource_id: NonBlank
    disposition: McpTerminalDispositionV1
    disposition_detail: str | None = None
    final_cursor: str | None = None
    final_cursor_version: NonNegativeInteger
    pages: tuple[McpCoveredPageV1, ...]


class McpCoverageReceiptV1(Contract):
    schema_version: Literal["mcp-coverage-receipt-v1"] = "mcp-coverage-receipt-v1"
    cycle_id: Sha256Hex
    source: McpSourceV1
    lane: NonBlank
    authority_digest: Sha256Hex
    plan_digest: Sha256Hex
    complete_within_mcp_boundary: Literal[True] = True
    reconciliation_allowed: bool
    change_outcome: Literal["changed", "stable"]
    resources: tuple[McpCoveredResourceV1, ...]
    sealed_at: AwareDatetime
    next_eligible_at: AwareDatetime
    receipt_digest: Sha256Hex

    def canonical_payload(self) -> bytes:
        return _canonical_bytes(self.model_dump(mode="json", exclude={"receipt_digest"}))


def mcp_cycle_id_v1(
    *,
    tenant_id: str,
    source_instance_id: str,
    connector_installation_id: str,
    installation_generation: int,
    source: McpSourceV1,
    lane: str,
    authority_digest: str,
    resource_ids: tuple[str, ...],
    opened_at: datetime,
) -> str:
    if opened_at.tzinfo is None:
        raise ValueError("MCP cycle opening time must be timezone-aware")
    return _digest(
        {
            "tenant_id": tenant_id,
            "source_instance_id": source_instance_id,
            "connector_installation_id": connector_installation_id,
            "installation_generation": installation_generation,
            "source": source.value,
            "lane": lane,
            "authority_digest": authority_digest,
            "resource_ids": sorted(resource_ids),
            "opened_at": opened_at.isoformat(),
        }
    )


@dataclass
class _MemoryResource:
    cursor_value: str | None = None
    cursor_version: int = 0
    pages: list[McpCoveredPageV1] = field(default_factory=list)
    terminal_disposition: McpTerminalDispositionV1 | None = None
    disposition_detail: str | None = None
    last_page_digest: str | None = None

    def checkpoint(self, resource_id: str) -> McpResourceCheckpointV1:
        return McpResourceCheckpointV1(
            resource_id=resource_id,
            cursor_value=self.cursor_value,
            cursor_version=self.cursor_version,
            page_count=len(self.pages),
            terminal_disposition=self.terminal_disposition,
            disposition_detail=self.disposition_detail,
            last_page_digest=self.last_page_digest,
        )


@dataclass
class _MemoryCycle:
    plan: McpCyclePlanV1
    next_eligible_at: datetime
    resources: dict[str, _MemoryResource]
    captures: dict[str, tuple[str, McpResourceCheckpointV1]] = field(default_factory=dict)
    lease_token: str | None = None
    lease_owner: str | None = None
    lease_expires_at: datetime | None = None
    fencing_token: int = 0
    retry_count: int = 0
    receipt: McpCoverageReceiptV1 | None = None


class InMemoryMcpCycleStore:
    def __init__(self) -> None:
        self._cycles: dict[tuple[str, str, str], _MemoryCycle] = {}

    def start_cycle(self, plan: McpCyclePlanV1, *, now: datetime) -> None:
        _require_aware(now)
        if now < plan.opened_at:
            raise McpCycleConflict("MCP cycle cannot start before its opening time")
        key = _cycle_key(plan)
        current = self._cycles.get(key)
        if current is not None:
            _assert_plan(current.plan, plan)
            return
        lane_cycles = [cycle for cycle in self._cycles.values() if _same_lane(cycle.plan, plan)]
        running = [cycle for cycle in lane_cycles if cycle.receipt is None]
        if running:
            raise McpCycleConflict("MCP lane already has an incomplete cycle")
        predecessor = max(lane_cycles, key=lambda cycle: cycle.plan.opened_at, default=None)
        if predecessor is not None and predecessor.next_eligible_at > now:
            raise McpCycleConflict("MCP lane successor is not yet eligible")
        previous = (
            {resource.resource_id: resource for resource in predecessor.receipt.resources}
            if predecessor is not None and predecessor.receipt is not None
            else {}
        )
        self._cycles[key] = _MemoryCycle(
            plan=plan,
            next_eligible_at=now,
            resources={
                resource_id: _MemoryResource(
                    cursor_value=(
                        previous[resource_id].final_cursor if resource_id in previous else None
                    ),
                    cursor_version=(
                        previous[resource_id].final_cursor_version if resource_id in previous else 0
                    ),
                )
                for resource_id in plan.resource_ids
            },
        )

    def acquire_cycle(
        self,
        plan: McpCyclePlanV1,
        *,
        owner_id: str,
        now: datetime,
        ttl: timedelta,
    ) -> McpCycleLeaseV1:
        _validate_lease(owner_id, now, ttl)
        cycle = self._cycle(plan)
        if cycle.receipt is not None:
            raise McpCycleConflict("sealed MCP cycle cannot be leased")
        if cycle.next_eligible_at > now:
            raise McpCycleConflict("MCP cycle is not yet eligible")
        if cycle.lease_expires_at is not None and cycle.lease_expires_at > now:
            raise McpCycleConflict("MCP cycle already has an active lease")
        cycle.fencing_token += 1
        cycle.lease_token = secrets.token_hex(32)
        cycle.lease_owner = owner_id
        cycle.lease_expires_at = now + ttl
        return McpCycleLeaseV1(
            cycle_id=plan.cycle_id,
            owner_id=owner_id,
            lease_token=SecretStr(cycle.lease_token),
            fencing_token=cycle.fencing_token,
            expires_at=cycle.lease_expires_at,
        )

    def record_page(
        self,
        plan: McpCyclePlanV1,
        lease: McpCycleLeaseV1,
        page: McpPageCommitV1,
        *,
        now: datetime,
    ) -> McpResourceCheckpointV1:
        cycle = self._cycle(plan)
        self._assert_lease(cycle, lease, now)
        _validate_page(plan, page)
        existing = cycle.captures.get(page.custody.custody.capture_id)
        if existing is not None:
            if existing[0] != page.commit_digest:
                raise McpCycleConflict("MCP capture replay has conflicting bytes or metadata")
            return existing[1]
        resource = cycle.resources.get(page.resource_id)
        if resource is None:
            raise McpCycleConflict("MCP page resource is outside the cycle plan")
        _validate_cursor(resource.checkpoint(page.resource_id), page)
        resource.cursor_value = page.cursor_after
        resource.cursor_version += 1
        resource.last_page_digest = page.page_digest
        resource.terminal_disposition = page.terminal_disposition
        resource.disposition_detail = page.disposition_detail
        resource.pages.append(
            McpCoveredPageV1(
                capture_id=page.custody.custody.capture_id,
                page_digest=page.page_digest,
                custody_receipt_digest=page.custody.receipt_digest,
                cursor_version_after=resource.cursor_version,
            )
        )
        cycle.retry_count = 0
        checkpoint = resource.checkpoint(page.resource_id)
        cycle.captures[page.custody.custody.capture_id] = (page.commit_digest, checkpoint)
        return checkpoint

    def defer_rate_limit(
        self,
        plan: McpCyclePlanV1,
        lease: McpCycleLeaseV1,
        *,
        retry_after: timedelta,
        now: datetime,
    ) -> McpCycleDeferralV1:
        if retry_after < timedelta(0):
            raise ValueError("Retry-After cannot be negative")
        cycle = self._cycle(plan)
        self._assert_lease(cycle, lease, now)
        if cycle.retry_count >= plan.lane_policy.retry_limit:
            raise McpRetryExhausted("MCP cycle exhausted its rate-limit retry budget")
        cycle.retry_count += 1
        delay = min(retry_after, plan.lane_policy.max_retry_after)
        cycle.next_eligible_at = now + delay
        self._clear_lease(cycle)
        return McpCycleDeferralV1(
            cycle_id=plan.cycle_id,
            retry_count=cycle.retry_count,
            next_eligible_at=cycle.next_eligible_at,
            reason="rate_limit",
        )

    def defer_incomplete(
        self,
        plan: McpCyclePlanV1,
        lease: McpCycleLeaseV1,
        *,
        now: datetime,
    ) -> McpCycleDeferralV1:
        cycle = self._cycle(plan)
        self._assert_lease(cycle, lease, now)
        cycle.next_eligible_at = now + plan.lane_policy.incomplete_interval
        self._clear_lease(cycle)
        return McpCycleDeferralV1(
            cycle_id=plan.cycle_id,
            retry_count=cycle.retry_count,
            next_eligible_at=cycle.next_eligible_at,
            reason="incomplete",
        )

    def seal_cycle(
        self,
        plan: McpCyclePlanV1,
        lease: McpCycleLeaseV1,
        *,
        change_outcome: Literal["changed", "stable"],
        now: datetime,
    ) -> McpCoverageReceiptV1:
        cycle = self._cycle(plan)
        if cycle.receipt is not None:
            if cycle.receipt.change_outcome != change_outcome:
                raise McpCycleConflict("sealed MCP cycle change outcome is immutable")
            return cycle.receipt
        self._assert_lease(cycle, lease, now)
        receipt = _build_receipt(
            plan,
            {
                resource_id: resource.checkpoint(resource_id)
                for resource_id, resource in cycle.resources.items()
            },
            {
                resource_id: tuple(resource.pages)
                for resource_id, resource in cycle.resources.items()
            },
            change_outcome=change_outcome,
            now=now,
        )
        cycle.receipt = receipt
        cycle.next_eligible_at = receipt.next_eligible_at
        self._clear_lease(cycle)
        return receipt

    def _cycle(self, plan: McpCyclePlanV1) -> _MemoryCycle:
        current = self._cycles.get(_cycle_key(plan))
        if current is None:
            raise McpCycleConflict("MCP cycle is not registered")
        _assert_plan(current.plan, plan)
        return current

    @staticmethod
    def _assert_lease(cycle: _MemoryCycle, lease: McpCycleLeaseV1, now: datetime) -> None:
        _require_aware(now)
        if (
            lease.cycle_id != cycle.plan.cycle_id
            or cycle.lease_token != lease.lease_token.get_secret_value()
            or cycle.lease_owner != lease.owner_id
            or cycle.fencing_token != lease.fencing_token
            or cycle.lease_expires_at is None
            or cycle.lease_expires_at <= now
        ):
            raise McpCycleConflict("MCP cycle lease is stale or invalid")

    @staticmethod
    def _clear_lease(cycle: _MemoryCycle) -> None:
        cycle.lease_token = None
        cycle.lease_owner = None
        cycle.lease_expires_at = None


class PostgresMcpCycleStore:
    def __init__(self, connect: ConnectionFactory) -> None:
        self._connect = connect

    def start_cycle(self, plan: McpCyclePlanV1, *, now: datetime) -> None:
        _require_aware(now)
        if now < plan.opened_at:
            raise McpCycleConflict("MCP cycle cannot start before its opening time")
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT * FROM connector_runtime.mcp_cycles
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND source_type = %s AND authority_digest = %s AND lane = %s
                  AND cycle_id <> %s
                ORDER BY opened_at DESC
                FOR UPDATE
                """,
                (
                    str(plan.tenant_id),
                    str(plan.source_instance_id),
                    plan.connector_installation_id,
                    plan.installation_generation,
                    plan.source.value,
                    plan.authority_digest,
                    plan.lane_policy.lane,
                    plan.cycle_id,
                ),
            )
            predecessors = cursor.fetchall()
            if any(str(item["status"]) == "running" for item in predecessors):
                raise McpCycleConflict("MCP lane already has an incomplete cycle")
            predecessor = predecessors[0] if predecessors else None
            if predecessor is not None and predecessor["next_eligible_at"] > now:
                raise McpCycleConflict("MCP lane successor is not yet eligible")
            previous: dict[str, McpCoveredResourceV1] = {}
            if predecessor is not None:
                receipt = McpCoverageReceiptV1.model_validate_json(
                    json.dumps(predecessor["coverage_receipt"]), strict=True
                )
                previous = {resource.resource_id: resource for resource in receipt.resources}
            cursor.execute(
                """
                INSERT INTO connector_runtime.mcp_cycles (
                    tenant_id, source_instance_id, cycle_id, connector_installation_id,
                    installation_generation, source_type, authority_digest, lane,
                    plan_digest, plan_payload, opened_at, reconciliation, status,
                    next_eligible_at, retry_count, lease_fencing_token, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                          'running', %s, 0, 0, %s)
                ON CONFLICT (tenant_id, source_instance_id, cycle_id) DO NOTHING
                """,
                (
                    str(plan.tenant_id),
                    str(plan.source_instance_id),
                    plan.cycle_id,
                    plan.connector_installation_id,
                    plan.installation_generation,
                    plan.source.value,
                    plan.authority_digest,
                    plan.lane_policy.lane,
                    plan.plan_digest,
                    Jsonb(plan.model_dump(mode="json")),
                    plan.opened_at,
                    plan.reconciliation,
                    now,
                    now,
                ),
            )
            row = self._cycle_row(cursor, plan, for_update=True)
            self._assert_cycle_row(row, plan)
            for resource_id in plan.resource_ids:
                prior = previous.get(resource_id)
                cursor.execute(
                    """
                    INSERT INTO connector_runtime.mcp_cycle_resources (
                        tenant_id, source_instance_id, cycle_id, resource_id,
                        cursor_value, cursor_version, page_count, updated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, 0, %s)
                    ON CONFLICT (tenant_id, source_instance_id, cycle_id, resource_id)
                    DO NOTHING
                    """,
                    (
                        *_cycle_key(plan),
                        resource_id,
                        prior.final_cursor if prior is not None else None,
                        prior.final_cursor_version if prior is not None else 0,
                        now,
                    ),
                )
            cursor.execute(
                """
                SELECT resource_id FROM connector_runtime.mcp_cycle_resources
                WHERE tenant_id = %s AND source_instance_id = %s AND cycle_id = %s
                ORDER BY resource_id
                """,
                _cycle_key(plan),
            )
            if tuple(str(row["resource_id"]) for row in cursor.fetchall()) != plan.resource_ids:
                raise McpCycleConflict("MCP cycle resource set changed")

    def acquire_cycle(
        self,
        plan: McpCyclePlanV1,
        *,
        owner_id: str,
        now: datetime,
        ttl: timedelta,
    ) -> McpCycleLeaseV1:
        _validate_lease(owner_id, now, ttl)
        token = secrets.token_hex(32)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            row = self._cycle_row(cursor, plan, for_update=True)
            self._assert_cycle_row(row, plan)
            if str(row["status"]) != "running":
                raise McpCycleConflict("sealed MCP cycle cannot be leased")
            if row["next_eligible_at"] > now:
                raise McpCycleConflict("MCP cycle is not yet eligible")
            if row["lease_expires_at"] is not None and row["lease_expires_at"] > now:
                raise McpCycleConflict("MCP cycle already has an active lease")
            fence = int(row["lease_fencing_token"]) + 1
            expires = now + ttl
            cursor.execute(
                """
                UPDATE connector_runtime.mcp_cycles
                SET lease_owner_id = %s, lease_token_digest = %s,
                    lease_fencing_token = %s, lease_expires_at = %s, updated_at = %s
                WHERE tenant_id = %s AND source_instance_id = %s AND cycle_id = %s
                """,
                (
                    owner_id,
                    _secret_digest(token),
                    fence,
                    expires,
                    now,
                    *_cycle_key(plan),
                ),
            )
        return McpCycleLeaseV1(
            cycle_id=plan.cycle_id,
            owner_id=owner_id,
            lease_token=SecretStr(token),
            fencing_token=fence,
            expires_at=expires,
        )

    def record_page(
        self,
        plan: McpCyclePlanV1,
        lease: McpCycleLeaseV1,
        page: McpPageCommitV1,
        *,
        now: datetime,
    ) -> McpResourceCheckpointV1:
        _validate_page(plan, page)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cycle = self._cycle_row(cursor, plan, for_update=True)
            self._assert_cycle_row(cycle, plan)
            self._assert_lease_row(cycle, lease, now)
            cursor.execute(
                """
                SELECT commit_digest, checkpoint_payload
                FROM connector_runtime.mcp_cycle_pages
                WHERE tenant_id = %s AND source_instance_id = %s AND cycle_id = %s
                  AND capture_id = %s
                """,
                (*_cycle_key(plan), page.custody.custody.capture_id),
            )
            existing = cursor.fetchone()
            if existing is not None:
                if str(existing["commit_digest"]) != page.commit_digest:
                    raise McpCycleConflict("MCP capture replay has conflicting bytes or metadata")
                return McpResourceCheckpointV1.model_validate_json(
                    json.dumps(existing["checkpoint_payload"]), strict=True
                )
            cursor.execute(
                """
                SELECT * FROM connector_runtime.mcp_cycle_resources
                WHERE tenant_id = %s AND source_instance_id = %s AND cycle_id = %s
                  AND resource_id = %s
                FOR UPDATE
                """,
                (*_cycle_key(plan), page.resource_id),
            )
            resource_row = cursor.fetchone()
            if resource_row is None:
                raise McpCycleConflict("MCP page resource is outside the cycle plan")
            current = _checkpoint_from_row(resource_row)
            _validate_cursor(current, page)
            checkpoint = McpResourceCheckpointV1(
                resource_id=page.resource_id,
                cursor_value=page.cursor_after,
                cursor_version=current.cursor_version + 1,
                page_count=current.page_count + 1,
                terminal_disposition=page.terminal_disposition,
                disposition_detail=page.disposition_detail,
                last_page_digest=page.page_digest,
            )
            cursor.execute(
                """
                INSERT INTO connector_runtime.mcp_cycle_pages (
                    tenant_id, source_instance_id, cycle_id, capture_id, resource_id,
                    cursor_version_after, page_digest, custody_receipt_digest,
                    commit_digest, commit_payload, checkpoint_payload, recorded_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    *_cycle_key(plan),
                    page.custody.custody.capture_id,
                    page.resource_id,
                    checkpoint.cursor_version,
                    page.page_digest,
                    page.custody.receipt_digest,
                    page.commit_digest,
                    Jsonb(page.model_dump(mode="json")),
                    Jsonb(checkpoint.model_dump(mode="json")),
                    now,
                ),
            )
            cursor.execute(
                """
                UPDATE connector_runtime.mcp_cycle_resources
                SET cursor_value = %s, cursor_version = %s, page_count = %s,
                    terminal_disposition = %s, disposition_detail = %s,
                    last_page_digest = %s, updated_at = %s
                WHERE tenant_id = %s AND source_instance_id = %s AND cycle_id = %s
                  AND resource_id = %s
                """,
                (
                    checkpoint.cursor_value,
                    checkpoint.cursor_version,
                    checkpoint.page_count,
                    page.terminal_disposition.value if page.terminal_disposition else None,
                    page.disposition_detail,
                    page.page_digest,
                    now,
                    *_cycle_key(plan),
                    page.resource_id,
                ),
            )
            cursor.execute(
                """
                UPDATE connector_runtime.mcp_cycles SET retry_count = 0, updated_at = %s
                WHERE tenant_id = %s AND source_instance_id = %s AND cycle_id = %s
                """,
                (now, *_cycle_key(plan)),
            )
            return checkpoint

    def defer_rate_limit(
        self,
        plan: McpCyclePlanV1,
        lease: McpCycleLeaseV1,
        *,
        retry_after: timedelta,
        now: datetime,
    ) -> McpCycleDeferralV1:
        if retry_after < timedelta(0):
            raise ValueError("Retry-After cannot be negative")
        return self._defer(
            plan,
            lease,
            delay=min(retry_after, plan.lane_policy.max_retry_after),
            reason="rate_limit",
            now=now,
            count_retry=True,
        )

    def defer_incomplete(
        self,
        plan: McpCyclePlanV1,
        lease: McpCycleLeaseV1,
        *,
        now: datetime,
    ) -> McpCycleDeferralV1:
        return self._defer(
            plan,
            lease,
            delay=plan.lane_policy.incomplete_interval,
            reason="incomplete",
            now=now,
            count_retry=False,
        )

    def seal_cycle(
        self,
        plan: McpCyclePlanV1,
        lease: McpCycleLeaseV1,
        *,
        change_outcome: Literal["changed", "stable"],
        now: datetime,
    ) -> McpCoverageReceiptV1:
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cycle = self._cycle_row(cursor, plan, for_update=True)
            self._assert_cycle_row(cycle, plan)
            if cycle["coverage_receipt"] is not None:
                existing = McpCoverageReceiptV1.model_validate_json(
                    json.dumps(cycle["coverage_receipt"]), strict=True
                )
                if existing.change_outcome != change_outcome:
                    raise McpCycleConflict("sealed MCP cycle change outcome is immutable")
                return existing
            self._assert_lease_row(cycle, lease, now)
            cursor.execute(
                """
                SELECT * FROM connector_runtime.mcp_cycle_resources
                WHERE tenant_id = %s AND source_instance_id = %s AND cycle_id = %s
                ORDER BY resource_id
                FOR UPDATE
                """,
                _cycle_key(plan),
            )
            checkpoints = {
                str(row["resource_id"]): _checkpoint_from_row(row) for row in cursor.fetchall()
            }
            cursor.execute(
                """
                SELECT resource_id, capture_id, page_digest, custody_receipt_digest,
                       cursor_version_after
                FROM connector_runtime.mcp_cycle_pages
                WHERE tenant_id = %s AND source_instance_id = %s AND cycle_id = %s
                ORDER BY resource_id, cursor_version_after
                """,
                _cycle_key(plan),
            )
            pages: dict[str, list[McpCoveredPageV1]] = {
                resource_id: [] for resource_id in plan.resource_ids
            }
            for row in cursor.fetchall():
                pages[str(row["resource_id"])].append(
                    McpCoveredPageV1(
                        capture_id=str(row["capture_id"]),
                        page_digest=str(row["page_digest"]),
                        custody_receipt_digest=str(row["custody_receipt_digest"]),
                        cursor_version_after=int(row["cursor_version_after"]),
                    )
                )
            receipt = _build_receipt(
                plan,
                checkpoints,
                {key: tuple(value) for key, value in pages.items()},
                change_outcome=change_outcome,
                now=now,
            )
            cursor.execute(
                """
                UPDATE connector_runtime.mcp_cycles
                SET status = 'sealed', coverage_receipt = %s, coverage_receipt_digest = %s,
                    sealed_at = %s, next_eligible_at = %s,
                    lease_owner_id = NULL, lease_token_digest = NULL,
                    lease_expires_at = NULL, updated_at = %s
                WHERE tenant_id = %s AND source_instance_id = %s AND cycle_id = %s
                """,
                (
                    Jsonb(receipt.model_dump(mode="json")),
                    receipt.receipt_digest,
                    now,
                    receipt.next_eligible_at,
                    now,
                    *_cycle_key(plan),
                ),
            )
            return receipt

    def _defer(
        self,
        plan: McpCyclePlanV1,
        lease: McpCycleLeaseV1,
        *,
        delay: timedelta,
        reason: Literal["rate_limit", "incomplete"],
        now: datetime,
        count_retry: bool,
    ) -> McpCycleDeferralV1:
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cycle = self._cycle_row(cursor, plan, for_update=True)
            self._assert_cycle_row(cycle, plan)
            self._assert_lease_row(cycle, lease, now)
            retry_count = int(cycle["retry_count"])
            if count_retry:
                if retry_count >= plan.lane_policy.retry_limit:
                    raise McpRetryExhausted("MCP cycle exhausted its rate-limit retry budget")
                retry_count += 1
            eligible = now + delay
            cursor.execute(
                """
                UPDATE connector_runtime.mcp_cycles
                SET retry_count = %s, next_eligible_at = %s,
                    lease_owner_id = NULL, lease_token_digest = NULL,
                    lease_expires_at = NULL, updated_at = %s
                WHERE tenant_id = %s AND source_instance_id = %s AND cycle_id = %s
                """,
                (retry_count, eligible, now, *_cycle_key(plan)),
            )
            return McpCycleDeferralV1(
                cycle_id=plan.cycle_id,
                retry_count=retry_count,
                next_eligible_at=eligible,
                reason=reason,
            )

    @staticmethod
    def _cycle_row(cursor: Any, plan: McpCyclePlanV1, *, for_update: bool) -> dict[str, Any]:
        cursor.execute(
            """
            SELECT * FROM connector_runtime.mcp_cycles
            WHERE tenant_id = %s AND source_instance_id = %s AND cycle_id = %s
            """
            + (" FOR UPDATE" if for_update else ""),
            _cycle_key(plan),
        )
        row = cursor.fetchone()
        if row is None:
            raise McpCycleConflict("MCP cycle is not registered")
        return cast(dict[str, Any], row)

    @staticmethod
    def _assert_cycle_row(row: dict[str, Any], plan: McpCyclePlanV1) -> None:
        if str(row["plan_digest"]) != plan.plan_digest:
            raise McpCycleConflict("MCP cycle authority or plan changed")

    @staticmethod
    def _assert_lease_row(row: dict[str, Any], lease: McpCycleLeaseV1, now: datetime) -> None:
        _require_aware(now)
        if (
            str(row["cycle_id"]) != lease.cycle_id
            or row["lease_owner_id"] != lease.owner_id
            or row["lease_token_digest"] != _secret_digest(lease.lease_token.get_secret_value())
            or int(row["lease_fencing_token"]) != lease.fencing_token
            or row["lease_expires_at"] is None
            or row["lease_expires_at"] <= now
        ):
            raise McpCycleConflict("MCP cycle lease is stale or invalid")


def _build_receipt(
    plan: McpCyclePlanV1,
    checkpoints: dict[str, McpResourceCheckpointV1],
    pages: dict[str, tuple[McpCoveredPageV1, ...]],
    *,
    change_outcome: Literal["changed", "stable"],
    now: datetime,
) -> McpCoverageReceiptV1:
    _require_aware(now)
    if tuple(sorted(checkpoints)) != plan.resource_ids or any(
        checkpoint.terminal_disposition is None for checkpoint in checkpoints.values()
    ):
        raise McpCycleConflict("partial MCP cycle cannot seal or reconcile")
    resources = tuple(
        McpCoveredResourceV1(
            resource_id=resource_id,
            disposition=cast(
                McpTerminalDispositionV1, checkpoints[resource_id].terminal_disposition
            ),
            disposition_detail=checkpoints[resource_id].disposition_detail,
            final_cursor=checkpoints[resource_id].cursor_value,
            final_cursor_version=checkpoints[resource_id].cursor_version,
            pages=pages[resource_id],
        )
        for resource_id in plan.resource_ids
    )
    draft = McpCoverageReceiptV1(
        cycle_id=plan.cycle_id,
        source=plan.source,
        lane=plan.lane_policy.lane,
        authority_digest=plan.authority_digest,
        plan_digest=plan.plan_digest,
        complete_within_mcp_boundary=True,
        reconciliation_allowed=(
            plan.reconciliation
            and all(
                resource.disposition == McpTerminalDispositionV1.OBSERVED for resource in resources
            )
        ),
        change_outcome=change_outcome,
        resources=resources,
        sealed_at=now,
        next_eligible_at=now
        + (
            plan.lane_policy.changed_interval
            if change_outcome == "changed"
            else plan.lane_policy.stable_interval
        ),
        receipt_digest="0" * 64,
    )
    return draft.model_copy(
        update={"receipt_digest": hashlib.sha256(draft.canonical_payload()).hexdigest()}
    )


def _checkpoint_from_row(row: dict[str, Any]) -> McpResourceCheckpointV1:
    disposition = row["terminal_disposition"]
    return McpResourceCheckpointV1(
        resource_id=str(row["resource_id"]),
        cursor_value=str(row["cursor_value"]) if row["cursor_value"] is not None else None,
        cursor_version=int(row["cursor_version"]),
        page_count=int(row["page_count"]),
        terminal_disposition=(
            McpTerminalDispositionV1(str(disposition)) if disposition is not None else None
        ),
        disposition_detail=(
            str(row["disposition_detail"]) if row["disposition_detail"] is not None else None
        ),
        last_page_digest=(
            str(row["last_page_digest"]) if row["last_page_digest"] is not None else None
        ),
    )


def _validate_page(plan: McpCyclePlanV1, page: McpPageCommitV1) -> None:
    if page.custody.authority_digest != plan.authority_digest:
        raise McpCycleConflict("MCP custody authority changed before checkpoint advancement")
    custody = page.custody.custody
    if (
        str(custody.tenant_id),
        str(custody.source_instance_id),
        custody.connector_installation_id,
        custody.installation_generation,
        custody.resource_id,
        custody.stream_name,
    ) != (
        str(plan.tenant_id),
        str(plan.source_instance_id),
        plan.connector_installation_id,
        plan.installation_generation,
        page.resource_id,
        f"fyralis.v1.raw.{plan.source.value}",
    ):
        raise McpCycleConflict("MCP custody identity changed before checkpoint advancement")
    if custody.page_digest != page.page_digest:
        raise McpCycleConflict("MCP page bytes do not match the raw custody receipt")


def _validate_cursor(current: McpResourceCheckpointV1, page: McpPageCommitV1) -> None:
    if current.terminal_disposition is not None:
        raise McpCycleConflict("terminal MCP resource cannot advance")
    if (
        current.cursor_version != page.expected_cursor_version
        or current.cursor_value != page.cursor_before
    ):
        raise McpCycleConflict("MCP resource cursor conflict")


def _assert_plan(current: McpCyclePlanV1, proposed: McpCyclePlanV1) -> None:
    if current.plan_digest != proposed.plan_digest:
        raise McpCycleConflict("MCP cycle authority or plan changed")


def _validate_lease(owner_id: str, now: datetime, ttl: timedelta) -> None:
    _require_aware(now)
    if not owner_id.strip() or len(owner_id) > 1024:
        raise ValueError("MCP lease owner is malformed")
    if ttl <= timedelta(0):
        raise ValueError("MCP lease TTL must be positive")


def _require_aware(value: datetime) -> None:
    if value.tzinfo is None:
        raise ValueError("MCP runtime time must be timezone-aware")


def _cycle_key(plan: McpCyclePlanV1) -> tuple[str, str, str]:
    return str(plan.tenant_id), str(plan.source_instance_id), plan.cycle_id


def _same_lane(left: McpCyclePlanV1, right: McpCyclePlanV1) -> bool:
    return (
        left.tenant_id,
        left.source_instance_id,
        left.connector_installation_id,
        left.installation_generation,
        left.source,
        left.authority_digest,
        left.lane_policy.lane,
    ) == (
        right.tenant_id,
        right.source_instance_id,
        right.connector_installation_id,
        right.installation_generation,
        right.source,
        right.authority_digest,
        right.lane_policy.lane,
    )


def _secret_digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _jsonable(value: object) -> object:
    if isinstance(value, Contract):
        return value.model_dump(mode="json")
    if isinstance(value, tuple):
        return [_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, StrEnum):
        return value.value
    if isinstance(value, datetime):
        return value.isoformat()
    return value


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(
        _jsonable(value), ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()


def _digest(value: object) -> str:
    return hashlib.sha256(_canonical_bytes(value)).hexdigest()
