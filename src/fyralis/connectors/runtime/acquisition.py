from __future__ import annotations

import hashlib
import json
import secrets
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Annotated, Any, Literal, Protocol, cast

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import Field, SecretStr, field_validator, model_validator

from fyralis.connectors.runtime.custody import (
    AcquiredRawPage,
    RawBroker,
    RawObjectStore,
    capture_raw_page_v1,
    capture_raw_page_v2,
    capture_raw_page_v3,
)
from fyralis.connectors.runtime.types import (
    RawCaptureCommandV1,
    RawCaptureCommandV2,
    RawCaptureCommandV3,
    RawCustodyReceiptV1,
    RawCustodyReceiptV2,
    RawCustodyReceiptV3,
)
from fyralis.foundation import Contract, SourceInstanceId, TenantId

ConnectionFactory = Callable[[], Connection[Any]]
NonBlank = Annotated[str, Field(min_length=1, max_length=512, pattern=r"\S")]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
PositiveInteger = Annotated[int, Field(ge=1)]
NonNegativeInteger = Annotated[int, Field(ge=0)]
CursorValue = Annotated[str, Field(min_length=1, max_length=4096)]
_CURSOR_NOT_SUPPLIED = object()


class AcquisitionStateError(Exception):
    pass


class AcquisitionStateConflict(AcquisitionStateError):
    pass


class AcquisitionWindowUnavailable(AcquisitionStateConflict):
    """A valid aggregate family has not accumulated both of its durable boundaries yet."""


class AcquisitionLaneV1(StrEnum):
    LIVE = "live"
    BACKFILL = "backfill"


class AcquisitionInstallationV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    source_type: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")]
    authority_digest: Sha256Hex
    credential_reference: Annotated[str, Field(pattern=r"^secret://[^\s]{1,500}$")]
    enabled: bool
    max_concurrent_leases: Annotated[int, Field(ge=1, le=64)] = 2


class AcquisitionResourceV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    resource_id: NonBlank
    lane: AcquisitionLaneV1
    range_start: datetime | None = None
    range_end: datetime | None = None
    enabled: bool = True

    @field_validator("range_start", "range_end")
    @classmethod
    def range_is_aware(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("acquisition range must be timezone-aware")
        return value

    @model_validator(mode="after")
    def range_matches_lane(self) -> AcquisitionResourceV1:
        if self.lane == AcquisitionLaneV1.LIVE and (
            self.range_start is not None or self.range_end is not None
        ):
            raise ValueError("live acquisition cannot declare a historical range")
        if self.lane == AcquisitionLaneV1.BACKFILL and (
            self.range_start is None or self.range_end is None or self.range_start >= self.range_end
        ):
            raise ValueError("backfill acquisition requires an increasing bounded range")
        return self


class AcquisitionLeaseV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    resource_id: NonBlank
    lane: AcquisitionLaneV1
    owner_id: NonBlank
    lease_token: SecretStr
    fencing_token: PositiveInteger
    expires_at: datetime

    @field_validator("expires_at")
    @classmethod
    def expiry_is_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("lease expiry must be timezone-aware")
        return value


class AcquisitionCursorV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    resource_id: NonBlank
    lane: AcquisitionLaneV1
    cursor_value: CursorValue | None = None
    cursor_version: NonNegativeInteger
    cycle_complete: bool
    next_eligible_at: datetime

    @field_validator("next_eligible_at")
    @classmethod
    def eligibility_is_aware(cls, value: datetime) -> datetime:
        _require_aware(value, "next eligibility")
        return value


class AcquisitionCaptureAttemptV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    resource_id: NonBlank
    lane: AcquisitionLaneV1
    capture_id: Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]
    page_digest: Sha256Hex
    cursor_before: CursorValue | None = None
    cursor_after: CursorValue | None = None
    cursor_version_before: NonNegativeInteger
    cycle_complete: bool
    next_eligible_at: datetime
    command_digest: Sha256Hex
    status: Literal["prepared", "custody_recorded", "complete"]
    receipt: RawCustodyReceiptV1 | RawCustodyReceiptV2 | RawCustodyReceiptV3 | None = None
    provider_condition: Literal["sap_session_cleanup_required"] | None = None

    @field_validator("next_eligible_at")
    @classmethod
    def eligibility_is_aware(cls, value: datetime) -> datetime:
        _require_aware(value, "next eligibility")
        return value


class AcquisitionCaptureResultV1(Contract):
    attempt: AcquisitionCaptureAttemptV1
    receipt: RawCustodyReceiptV1 | RawCustodyReceiptV2 | RawCustodyReceiptV3
    cursor: AcquisitionCursorV1


class AcquisitionOperatorEventV1(Contract):
    event_id: PositiveInteger
    event_kind: Literal["pause", "resume", "cursor_reset"]
    operator_id: NonBlank
    reason: NonBlank
    resource_id: str | None = None
    lane: AcquisitionLaneV1 | None = None
    occurred_at: datetime

    @field_validator("occurred_at")
    @classmethod
    def occurrence_is_aware(cls, value: datetime) -> datetime:
        _require_aware(value, "operator occurrence")
        return value


class AcquisitionFaultHook(Protocol):
    def __call__(self, stage: str) -> None: ...


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def _lease_digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _command_values(
    command: RawCaptureCommandV1 | RawCaptureCommandV2 | RawCaptureCommandV3,
) -> dict[str, object]:
    return cast(dict[str, object], command.model_dump(mode="json"))


class _AcquisitionEffectIdentityV1(Protocol):
    @property
    def tenant_id(self) -> str: ...

    @property
    def source_instance_id(self) -> str: ...

    @property
    def connector_installation_id(self) -> str: ...


def _lock_acquisition_effects_v1(
    cursor: Any, identity: _AcquisitionEffectIdentityV1, *, exclusive: bool
) -> None:
    # Generation is deliberately excluded: a successor must fence the predecessor.
    key = (
        "acquisition-effects-v1:"
        + hashlib.sha256(
            _canonical_bytes(
                [
                    str(identity.tenant_id),
                    str(identity.source_instance_id),
                    identity.connector_installation_id,
                ]
            )
        ).hexdigest()
    )
    cursor.execute(
        "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))"
        if exclusive
        else "SELECT pg_advisory_xact_lock_shared(hashtextextended(%s, 0))",
        (key,),
    )


@contextmanager
def guard_acquisition_effects_v1(
    connect: ConnectionFactory,
    identity: _AcquisitionEffectIdentityV1,
    *,
    exclusive: bool = False,
) -> Iterator[None]:
    """Serialize effects and authority replacement without requiring row UPDATE grants.

    Acquire this guard before native row locks. Do not nest it on another connection:
    an intervening queued writer would wait for the outer shared guard indefinitely.
    """
    with connect() as connection, connection.transaction(), connection.cursor() as cursor:
        _lock_acquisition_effects_v1(cursor, identity, exclusive=exclusive)
        yield


def _paused_installation_token_v1(
    cursor: Any, expected: AcquisitionInstallationV1, current: dict[str, Any]
) -> tuple[int, str]:
    if not bool(current["paused"]) or any(
        current[name] != value for name, value in expected.model_dump(mode="python").items()
    ):
        raise AcquisitionStateConflict("paused predecessor authority differs")
    cursor.execute(
        "SELECT event_id FROM connector_runtime.ingestion_operator_events "
        "WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s "
        "AND installation_generation=%s ORDER BY event_id DESC LIMIT 1",
        (*_installation_key(expected), expected.installation_generation),
    )
    event = cursor.fetchone()
    if event is None:
        raise AcquisitionStateConflict("paused predecessor has no audited operator boundary")
    cursor.execute(
        "SELECT * FROM connector_runtime.ingestion_resources "
        "WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s "
        "AND installation_generation=%s ORDER BY resource_id,lane LIMIT 13",
        (*_installation_key(expected), expected.installation_generation),
    )
    resources = cursor.fetchall()
    if len(resources) > 12:
        raise AcquisitionStateConflict("paused predecessor exceeds twelve native resource aliases")

    def encode(value: object) -> str:
        if isinstance(value, datetime) and value.tzinfo is not None:
            return value.astimezone(UTC).isoformat()
        raise TypeError("unsupported native resource state")

    digest = hashlib.sha256(
        json.dumps(
            resources, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=encode
        ).encode()
    ).hexdigest()
    return int(event["event_id"]), digest


class PostgresAcquisitionState:
    def __init__(self, connect: Callable[[], AbstractContextManager[Connection[Any]]]) -> None:
        self._connect = connect

    def register_installation(
        self,
        installation: AcquisitionInstallationV1,
        *,
        now: datetime,
        expected_paused_predecessor: AcquisitionInstallationV1 | None = None,
        expected_operator_event_id: int | None = None,
        expected_resource_state_digest: str | None = None,
    ) -> None:
        _require_aware(now, "installation clock")
        supplied = (
            expected_paused_predecessor is not None,
            expected_operator_event_id is not None,
            expected_resource_state_digest is not None,
        )
        if any(supplied) and not all(supplied):
            raise ValueError("cutover predecessor preconditions must be supplied together")
        if expected_paused_predecessor is not None:
            expected_paused_predecessor = AcquisitionInstallationV1.model_validate(
                expected_paused_predecessor.model_dump(mode="python"), strict=True
            )
            installation = AcquisitionInstallationV1.model_validate(
                installation.model_dump(mode="python"), strict=True
            )
            if (
                type(expected_operator_event_id) is not int
                or expected_operator_event_id < 1
                or type(expected_resource_state_digest) is not str
                or len(expected_resource_state_digest) != 64
                or any(c not in "0123456789abcdef" for c in expected_resource_state_digest)
                or _installation_key(installation) != _installation_key(expected_paused_predecessor)
                or installation.installation_generation
                <= expected_paused_predecessor.installation_generation
                or installation.enabled is not False
            ):
                raise ValueError("cutover requires an exact disabled successor and native token")
        key = _installation_key(installation)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _lock_acquisition_effects_v1(cursor, installation, exclusive=True)
            cursor.execute(
                """
                SELECT * FROM connector_runtime.ingestion_installations
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s
                FOR UPDATE
                """,
                key,
            )
            current = cursor.fetchone()
            if expected_paused_predecessor is not None and (
                current is None
                or _paused_installation_token_v1(cursor, expected_paused_predecessor, current)
                != (expected_operator_event_id, expected_resource_state_digest)
            ):
                raise AcquisitionStateConflict("cutover predecessor native state changed")
            if current is None:
                cursor.execute(
                    """
                    INSERT INTO connector_runtime.ingestion_installations (
                        tenant_id, source_instance_id, connector_installation_id,
                        installation_generation, source_type, authority_digest,
                        credential_reference, enabled, paused, max_concurrent_leases,
                        rate_limited_until, updated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, false, %s, NULL, %s)
                    """,
                    (
                        *key,
                        installation.installation_generation,
                        installation.source_type,
                        installation.authority_digest,
                        installation.credential_reference,
                        installation.enabled,
                        installation.max_concurrent_leases,
                        now,
                    ),
                )
                return
            generation = int(current["installation_generation"])
            if installation.installation_generation < generation:
                raise AcquisitionStateConflict("installation generation cannot move backward")
            authority = (
                str(current["source_type"]),
                str(current["authority_digest"]),
                str(current["credential_reference"]),
                int(current["max_concurrent_leases"]),
            )
            proposed = (
                installation.source_type,
                installation.authority_digest,
                installation.credential_reference,
                installation.max_concurrent_leases,
            )
            if installation.installation_generation == generation and authority != proposed:
                raise AcquisitionStateConflict(
                    "installation authority changed without a new generation"
                )
            if installation.installation_generation == generation:
                cursor.execute(
                    """
                    UPDATE connector_runtime.ingestion_installations
                    SET enabled = %s, updated_at = %s
                    WHERE tenant_id = %s AND source_instance_id = %s
                      AND connector_installation_id = %s
                    """,
                    (installation.enabled, now, *key),
                )
            else:
                cursor.execute(
                    """
                    UPDATE connector_runtime.ingestion_installations
                    SET installation_generation = %s, source_type = %s,
                        authority_digest = %s, credential_reference = %s,
                        enabled = %s, paused = false, max_concurrent_leases = %s,
                        rate_limited_until = NULL, updated_at = %s
                    WHERE tenant_id = %s AND source_instance_id = %s
                      AND connector_installation_id = %s
                    """,
                    (
                        installation.installation_generation,
                        installation.source_type,
                        installation.authority_digest,
                        installation.credential_reference,
                        installation.enabled,
                        installation.max_concurrent_leases,
                        now,
                        *key,
                    ),
                )

    def paused_installation_state_v1(self, expected: AcquisitionInstallationV1) -> tuple[int, str]:
        """Read an audited paused boundary; activation must CAS it under its own lock.

        This read takes no advisory guard and grants no activation authority. A caller
        assessing quiescence holds its one exclusive effect guard and reads this token
        before and after inspection; the registrar owns the activation guard separately.
        """
        expected = AcquisitionInstallationV1.model_validate(
            expected.model_dump(mode="python"), strict=True
        )
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            current = self._current_installation(cursor, expected)
            return _paused_installation_token_v1(cursor, expected, current)

    def register_resource(self, resource: AcquisitionResourceV1, *, now: datetime) -> None:
        _require_aware(now, "resource clock")
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._current_installation(cursor, resource, now=now)
            key = _resource_key(resource)
            cursor.execute(
                """
                SELECT * FROM connector_runtime.ingestion_resources
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND resource_id = %s AND lane = %s
                FOR UPDATE
                """,
                key,
            )
            current = cursor.fetchone()
            if current is not None:
                actual = (
                    current["range_start"],
                    current["range_end"],
                    bool(current["enabled"]),
                )
                proposed = (resource.range_start, resource.range_end, resource.enabled)
                if actual != proposed:
                    raise AcquisitionStateConflict("acquisition resource changed in place")
                return
            cursor.execute(
                """
                INSERT INTO connector_runtime.ingestion_resources (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, resource_id, lane, range_start, range_end,
                    enabled, cursor_value, cursor_version, cycle_complete, next_eligible_at,
                    lease_fencing_token, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, NULL, 0, false, %s, 0, %s)
                """,
                (*key, resource.range_start, resource.range_end, resource.enabled, now, now),
            )

    def registered_resource(
        self,
        installation: AcquisitionInstallationV1,
        *,
        resource_id: str,
        lane: AcquisitionLaneV1,
    ) -> AcquisitionResourceV1 | None:
        """Return one exact durable resource without changing its window or cursor."""

        if not resource_id.strip() or len(resource_id) > 512:
            raise ValueError("acquisition resource ID is malformed")
        if not isinstance(lane, AcquisitionLaneV1):
            raise TypeError("acquisition resource lane is invalid")
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            self._current_installation(cursor, installation)
            cursor.execute(
                """
                SELECT * FROM connector_runtime.ingestion_resources
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND resource_id = %s AND lane = %s
                """,
                (
                    *_installation_key(installation),
                    installation.installation_generation,
                    resource_id,
                    lane.value,
                ),
            )
            row = cursor.fetchone()
            return None if row is None else _resource_from_row(row)

    def registered_resources(
        self, installation: AcquisitionInstallationV1
    ) -> tuple[AcquisitionResourceV1, ...]:
        """Return the exact durable resource set for one current generation."""

        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            self._current_installation(cursor, installation)
            cursor.execute(
                """
                SELECT * FROM connector_runtime.ingestion_resources
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                ORDER BY resource_id, lane
                """,
                (*_installation_key(installation), installation.installation_generation),
            )
            return tuple(_resource_from_row(row) for row in cursor.fetchall())

    def registered_resource_cursors(
        self, installation: AcquisitionInstallationV1
    ) -> tuple[AcquisitionCursorV1, ...]:
        """Read current resource cursor versions in one exact-generation metadata query."""
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            self._current_installation(cursor, installation)
            cursor.execute(
                """
                SELECT * FROM connector_runtime.ingestion_resources
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                ORDER BY resource_id, lane
                """,
                (*_installation_key(installation), installation.installation_generation),
            )
            return tuple(_cursor_from_row(row) for row in cursor.fetchall())

    def acquire_next_lease(
        self,
        installation: AcquisitionInstallationV1,
        *,
        owner_id: str,
        now: datetime,
        ttl: timedelta,
        resource_id: str | None = None,
    ) -> AcquisitionLeaseV1:
        _validate_lease_request(owner_id, now, ttl)
        if resource_id is not None and (not resource_id.strip() or len(resource_id) > 512):
            raise ValueError("lease resource ID is malformed")
        token = secrets.token_hex(32)
        expires_at = now + ttl
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            current = self._current_installation(cursor, installation, now=now, require_ready=True)
            cursor.execute(
                """
                SELECT count(*) AS active_count
                FROM connector_runtime.ingestion_resources
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND lease_expires_at > %s
                """,
                (*_installation_key(installation), installation.installation_generation, now),
            )
            count_row = cursor.fetchone()
            assert count_row is not None
            if int(count_row["active_count"]) >= int(current["max_concurrent_leases"]):
                raise AcquisitionStateConflict("installation lease concurrency limit reached")
            cursor.execute(
                """
                SELECT * FROM connector_runtime.ingestion_resources
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND enabled = true AND next_eligible_at <= %s
                  AND (%s::text IS NULL OR resource_id = %s)
                  AND (lane = 'live' OR cycle_complete = false)
                  AND (lease_expires_at IS NULL OR lease_expires_at <= %s)
                ORDER BY CASE lane WHEN 'live' THEN 0 ELSE 1 END,
                         next_eligible_at, resource_id
                FOR UPDATE SKIP LOCKED
                LIMIT 1
                """,
                (
                    *_installation_key(installation),
                    installation.installation_generation,
                    now,
                    resource_id,
                    resource_id,
                    now,
                ),
            )
            selected = cursor.fetchone()
            if selected is None:
                raise AcquisitionStateConflict("no acquisition resource is currently eligible")
            fence = int(selected["lease_fencing_token"]) + 1
            cursor.execute(
                """
                UPDATE connector_runtime.ingestion_resources
                SET lease_owner_id = %s, lease_token_digest = %s,
                    lease_fencing_token = %s, lease_expires_at = %s, updated_at = %s
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND resource_id = %s AND lane = %s
                """,
                (
                    owner_id,
                    _lease_digest(token),
                    fence,
                    expires_at,
                    now,
                    selected["tenant_id"],
                    selected["source_instance_id"],
                    selected["connector_installation_id"],
                    selected["installation_generation"],
                    selected["resource_id"],
                    selected["lane"],
                ),
            )
            return _lease_from_row(selected, owner_id, token, fence, expires_at)

    def wake_resource(
        self,
        installation: AcquisitionInstallationV1,
        resource: AcquisitionResourceV1,
        *,
        now: datetime,
    ) -> bool:
        """Make one exact resource eligible now without changing its cursor or authority."""

        _require_aware(now, "resource wake clock")
        _validate_authority(installation, resource)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._current_installation(cursor, installation, now=now, require_ready=True)
            cursor.execute(
                """
                SELECT * FROM connector_runtime.ingestion_resources
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND resource_id = %s AND lane = %s
                FOR UPDATE
                """,
                _resource_key(resource),
            )
            current = cursor.fetchone()
            if current is None:
                raise AcquisitionStateConflict("acquisition resource is not registered")
            if (
                current["range_start"] != resource.range_start
                or current["range_end"] != resource.range_end
                or bool(current["enabled"]) != resource.enabled
            ):
                raise AcquisitionStateConflict("acquisition resource changed in place")
            if current["next_eligible_at"] <= now:
                return False
            cursor.execute(
                """
                UPDATE connector_runtime.ingestion_resources
                SET next_eligible_at = %s, updated_at = %s
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND resource_id = %s AND lane = %s
                """,
                (now, now, *_resource_key(resource)),
            )
        return True

    @contextmanager
    def guard_leased_io(
        self,
        installation: AcquisitionInstallationV1,
        lease: AcquisitionLeaseV1,
        *,
        clock: Callable[[], datetime],
        cursor_before: str | None = None,
        cursor_version_before: int | None = None,
    ) -> Iterator[Callable[[], None]]:
        """Serialize external I/O against generation replacement and lease takeover.

        Only provider or custody I/O belongs inside this scope. Native state mutation
        methods use independent transactions and must run after these locks release.
        """
        _validate_authority(installation, lease)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._current_installation(cursor, installation)
            cursor.execute(
                "SELECT * FROM connector_runtime.ingestion_resources "
                "WHERE tenant_id=%s AND source_instance_id=%s "
                "AND connector_installation_id=%s AND installation_generation=%s "
                "AND resource_id=%s AND lane=%s FOR SHARE",
                _lease_key(lease),
            )
            row = cursor.fetchone()
            if row is None:
                raise AcquisitionStateConflict("lease resource is not registered")
            # The lock wait may itself exhaust the assignment's lifetime.
            now = clock()
            _require_aware(now, "guard clock")
            self._current_installation(cursor, installation, now=now, require_ready=True)
            self._assert_lease_row(row, lease, now=now)
            if row["lease_expires_at"] != lease.expires_at:
                raise AcquisitionStateConflict("guard lease expiry differs from native state")
            if cursor_version_before is not None and (
                row["cursor_value"] != cursor_before
                or int(row["cursor_version"]) != cursor_version_before
            ):
                raise AcquisitionStateConflict("guard cursor differs from native state")

            def check() -> None:
                fresh = clock()
                _require_aware(fresh, "guard clock")
                self._assert_lease_row(row, lease, now=fresh)

            yield check

    def assert_lease(
        self,
        installation: AcquisitionInstallationV1,
        lease: AcquisitionLeaseV1,
        *,
        now: datetime,
    ) -> AcquisitionCursorV1:
        _require_aware(now, "lease clock")
        _validate_authority(installation, lease)
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            self._current_installation(cursor, installation, now=now, require_ready=True)
            row = self._lease_row(cursor, lease, for_update=False)
            self._assert_lease_row(row, lease, now=now)
            return _cursor_from_row(row)

    def release_lease(
        self,
        installation: AcquisitionInstallationV1,
        lease: AcquisitionLeaseV1,
        *,
        now: datetime,
    ) -> None:
        _require_aware(now, "lease clock")
        _validate_authority(installation, lease)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._current_installation(cursor, installation, now=now)
            row = self._lease_row(cursor, lease, for_update=True)
            self._assert_lease_row(row, lease, now=now)
            cursor.execute(
                """
                UPDATE connector_runtime.ingestion_resources
                SET lease_owner_id = NULL, lease_token_digest = NULL,
                    lease_expires_at = NULL, updated_at = %s
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND resource_id = %s AND lane = %s
                """,
                (now, *_lease_key(lease)),
            )

    def renew_lease(
        self,
        installation: AcquisitionInstallationV1,
        lease: AcquisitionLeaseV1,
        *,
        now: datetime,
        ttl: timedelta,
    ) -> AcquisitionLeaseV1:
        _validate_lease_request(lease.owner_id, now, ttl)
        _validate_authority(installation, lease)
        expires_at = now + ttl
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._current_installation(cursor, installation, now=now, require_ready=True)
            row = self._lease_row(cursor, lease, for_update=True)
            self._assert_lease_row(row, lease, now=now)
            cursor.execute(
                """
                UPDATE connector_runtime.ingestion_resources
                SET lease_expires_at = %s, updated_at = %s
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND resource_id = %s AND lane = %s
                """,
                (expires_at, now, *_lease_key(lease)),
            )
        return lease.model_copy(update={"expires_at": expires_at})

    def reserve_sap_b1_provider_attempt(
        self,
        installation: AcquisitionInstallationV1,
        lease: AcquisitionLeaseV1,
        *,
        expected_cursor_version: int,
        now: datetime,
        start_new_cycle: bool = False,
    ) -> None:
        """One restart-safe SAP logical read slot; three physical contacts maximum.

        A failed slot requires explicit corrected successor generation, not synthetic reset.
        """
        if installation.source_type != "sap_b1":
            raise AcquisitionStateConflict("SAP provider budget requires SAP installation")
        _require_aware(now, "SAP provider attempt clock")
        _validate_authority(installation, lease)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._current_installation(cursor, installation, now=now, require_ready=True)
            row = self._lease_row(cursor, lease, for_update=True)
            self._assert_lease_row(row, lease, now=now)
            if (
                int(row["cursor_version"]) != expected_cursor_version
                or (
                    row["cycle_complete"]
                    and not (start_new_cycle and lease.lane is AcquisitionLaneV1.LIVE)
                )
                or (
                    start_new_cycle
                    and (not row["cycle_complete"] or lease.lane is not AcquisitionLaneV1.LIVE)
                )
            ):
                raise AcquisitionStateConflict("SAP provider attempt cursor changed")
            if int(row["provider_attempts_for_cursor"]) != 0:
                raise AcquisitionStateConflict(
                    "SAP read slot exhausted: correct configuration/credentials and approve successor generation"
                )
            cursor.execute(
                """UPDATE connector_runtime.ingestion_resources
                SET provider_attempts_for_cursor=1,updated_at=%s
                WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s
                  AND installation_generation=%s AND resource_id=%s AND lane=%s""",
                (now, *_lease_key(lease)),
            )

    def reserve_provider_attempt(
        self,
        installation: AcquisitionInstallationV1,
        lease: AcquisitionLeaseV1,
        *,
        expected_cursor_version: int,
        now: datetime,
        expected_cursor_before: object = _CURSOR_NOT_SUPPLIED,
        clock: Callable[[], datetime] | None = None,
    ) -> int:
        """Durably reserve at most three synthetic provider reads for this exact cursor."""
        guarded_assignment = expected_cursor_before is not _CURSOR_NOT_SUPPLIED
        if guarded_assignment != (clock is not None) or (
            guarded_assignment
            and expected_cursor_before is not None
            and not isinstance(expected_cursor_before, str)
        ):
            raise ValueError("assignment cursor and clock must be supplied together")
        self._require_erp_budget_installation(installation)
        _require_aware(now, "provider attempt clock")
        _validate_authority(installation, lease)

        def check_assignment(current: dict[str, Any], row: dict[str, Any]) -> datetime:
            assert clock is not None
            fresh = clock()
            _require_aware(fresh, "provider assignment clock")
            # Installation SHARE and resource UPDATE locks already exclude authority/lease edits.
            if not bool(current["enabled"]):
                raise AcquisitionStateConflict("installation is disabled")
            if bool(current["paused"]):
                raise AcquisitionStateConflict("installation is paused")
            until = current["rate_limited_until"]
            if until is not None and until > fresh:
                raise AcquisitionStateConflict("installation is rate limited")
            self._assert_lease_row(row, lease, now=fresh)
            if row["lease_expires_at"] != lease.expires_at:
                raise AcquisitionStateConflict("guard lease expiry differs from native state")
            if row["cursor_value"] != expected_cursor_before:
                raise AcquisitionStateConflict("guard cursor differs from native state")
            return fresh

        exhausted = False
        count = 0
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            current = self._current_installation(
                cursor, installation, now=now, require_ready=not guarded_assignment
            )
            row = self._lease_row(cursor, lease, for_update=True)
            if guarded_assignment:
                now = check_assignment(current, row)
            else:
                self._assert_lease_row(row, lease, now=now)
            if int(row["cursor_version"]) != expected_cursor_version or row["cycle_complete"]:
                raise AcquisitionStateConflict("synthetic provider attempt cursor changed")
            count = int(row["provider_attempts_for_cursor"])
            if count >= 3:
                exhausted = True
            else:
                count += 1
                cursor.execute(
                    """UPDATE connector_runtime.ingestion_resources
                    SET provider_attempts_for_cursor=%s,updated_at=%s
                    WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s
                      AND installation_generation=%s AND resource_id=%s AND lane=%s""",
                    (count, now, *_lease_key(lease)),
                )
        if exhausted:
            # Ordinary admissions remain SHARE-compatible with other resources' held
            # I/O guards. Only exhaustion takes UPDATE, then revalidates the exact
            # original cursor/fence/count before it may durably pause anything.
            with (
                self._connect() as connection,
                connection.transaction(),
                connection.cursor(row_factory=dict_row) as cursor,
            ):
                cursor.execute(
                    "SELECT 1 FROM connector_runtime.ingestion_installations WHERE tenant_id=%s "
                    "AND source_instance_id=%s AND connector_installation_id=%s FOR UPDATE",
                    _installation_key(installation),
                )
                current = self._current_installation(
                    cursor, installation, now=now, require_ready=not guarded_assignment, lock=False
                )
                row = self._lease_row(cursor, lease, for_update=True)
                if guarded_assignment:
                    now = check_assignment(current, row)
                else:
                    self._assert_lease_row(row, lease, now=now)
                if (
                    int(row["cursor_version"]) != expected_cursor_version
                    or row["cycle_complete"]
                    or int(row["provider_attempts_for_cursor"]) != 3
                ):
                    raise AcquisitionStateConflict("synthetic provider attempt cursor changed")
                cursor.execute(
                    "UPDATE connector_runtime.ingestion_installations SET paused=true,updated_at=%s "
                    "WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s",
                    (now, *_installation_key(installation)),
                )
                cursor.execute(
                    """UPDATE connector_runtime.ingestion_resources
                       SET lease_owner_id=NULL,lease_token_digest=NULL,lease_expires_at=NULL,
                           lease_fencing_token=lease_fencing_token+1,updated_at=%s
                       WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s
                         AND installation_generation=%s""",
                    (now, *_installation_key(installation), installation.installation_generation),
                )
                self._insert_operator_event(
                    cursor,
                    installation,
                    event_kind="pause",
                    operator_id="erp-synthetic-scheduler",
                    reason="synthetic_provider_attempt_budget_exhausted",
                    now=now,
                )
            raise AcquisitionStateConflict("synthetic provider attempt budget exhausted")
        return count

    def provider_attempt_count(
        self,
        installation: AcquisitionInstallationV1,
        lease: AcquisitionLeaseV1,
        *,
        now: datetime,
    ) -> int:
        self._require_erp_budget_installation(installation)
        _require_aware(now, "provider attempt clock")
        _validate_authority(installation, lease)
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            self._current_installation(cursor, installation)
            row = self._lease_row(cursor, lease, for_update=False)
            self._assert_lease_row(row, lease, now=now)
            return int(row["provider_attempts_for_cursor"])

    def apply_erp_provider_failure(
        self,
        installation: AcquisitionInstallationV1,
        lease: AcquisitionLeaseV1,
        *,
        expected_cursor_version: int,
        expected_attempt_count: int,
        next_eligible_at: datetime,
        action_required: bool,
        rate_limited: bool,
        reason: str,
        now: datetime,
    ) -> None:
        """Apply one current synthetic failure atomically; stale outcomes change nothing."""
        self._require_erp_budget_installation(installation)
        _validate_operator("erp-synthetic-scheduler", reason, now)
        _validate_authority(installation, lease)
        _require_aware(next_eligible_at, "provider failure eligibility")
        if not 1 <= expected_attempt_count <= 3 or next_eligible_at - now != timedelta(
            seconds=1 << (expected_attempt_count - 1)
        ):
            raise ValueError("synthetic provider failure delay does not match reserved ordinal")
        if expected_attempt_count == 3 and not action_required:
            raise ValueError("exhausted synthetic provider failures require operator action")
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                "SELECT 1 FROM connector_runtime.ingestion_installations WHERE tenant_id=%s "
                "AND source_instance_id=%s AND connector_installation_id=%s FOR UPDATE",
                _installation_key(installation),
            )
            self._current_installation(
                cursor, installation, now=now, require_ready=True, lock=False
            )
            row = self._lease_row(cursor, lease, for_update=True)
            self._assert_lease_row(row, lease, now=now)
            if (
                int(row["cursor_version"]) != expected_cursor_version
                or row["cycle_complete"]
                or int(row["provider_attempts_for_cursor"]) != expected_attempt_count
            ):
                raise AcquisitionStateConflict(
                    "synthetic provider failure no longer matches current cursor attempt"
                )
            cursor.execute(
                """UPDATE connector_runtime.ingestion_resources SET next_eligible_at=%s,updated_at=%s
                WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s
                  AND installation_generation=%s AND resource_id=%s AND lane=%s""",
                (next_eligible_at, now, *_lease_key(lease)),
            )
            if rate_limited:
                cursor.execute(
                    "UPDATE connector_runtime.ingestion_installations SET rate_limited_until=%s,updated_at=%s "
                    "WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s",
                    (next_eligible_at, now, *_installation_key(installation)),
                )
            if action_required:
                cursor.execute(
                    "UPDATE connector_runtime.ingestion_installations SET paused=true,updated_at=%s "
                    "WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s",
                    (now, *_installation_key(installation)),
                )
                cursor.execute(
                    """UPDATE connector_runtime.ingestion_resources
                    SET lease_owner_id=NULL,lease_token_digest=NULL,lease_expires_at=NULL,
                        lease_fencing_token=lease_fencing_token+1,updated_at=%s
                    WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s
                      AND installation_generation=%s""",
                    (now, *_installation_key(installation), installation.installation_generation),
                )
                self._insert_operator_event(
                    cursor,
                    installation,
                    event_kind="pause",
                    operator_id="erp-synthetic-scheduler",
                    reason=reason,
                    now=now,
                )

    def reset_erp_provider_attempt_budget(
        self,
        installation: AcquisitionInstallationV1,
        resource: AcquisitionResourceV1,
        *,
        operator_id: str,
        reason: str,
        now: datetime,
    ) -> None:
        """Explicit corrected synthetic work only; preserve cursor and eligibility deadlines."""
        self._require_erp_budget_installation(installation)
        _validate_operator(operator_id, reason, now)
        _validate_authority(installation, resource)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                "SELECT 1 FROM connector_runtime.ingestion_installations WHERE tenant_id=%s "
                "AND source_instance_id=%s AND connector_installation_id=%s FOR UPDATE",
                _installation_key(installation),
            )
            current = self._current_installation(cursor, installation, lock=False)
            if not current["paused"]:
                raise AcquisitionStateConflict("synthetic correction requires paused installation")
            self._resource_row(cursor, resource, for_update=True)
            cursor.execute(
                """UPDATE connector_runtime.ingestion_resources
                SET provider_attempts_for_cursor=0,updated_at=%s
                WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s
                  AND installation_generation=%s AND resource_id=%s AND lane=%s""",
                (now, *_resource_key(resource)),
            )
            cursor.execute(
                """UPDATE connector_runtime.ingestion_installations SET paused=false,updated_at=%s
                WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s""",
                (now, *_installation_key(installation)),
            )
            self._insert_operator_event(
                cursor,
                installation,
                event_kind="resume",
                operator_id=operator_id,
                reason=reason,
                now=now,
            )

    @staticmethod
    def _require_erp_budget_installation(installation: AcquisitionInstallationV1) -> None:
        if (
            installation.source_type != "erp_synthetic"
            or str(installation.tenant_id) not in {"synthetic_company_a", "synthetic_company_b"}
            or str(installation.source_instance_id) != f"erp_synthetic:{installation.tenant_id}"
        ):
            raise AcquisitionStateConflict(
                "provider attempt budget is only for fabricated ERP installations"
            )

    def defer_leased_resource(
        self,
        installation: AcquisitionInstallationV1,
        lease: AcquisitionLeaseV1,
        *,
        next_eligible_at: datetime,
        now: datetime,
    ) -> None:
        """Schedule a leased resource after its source-specific durable completion."""

        _require_aware(now, "resource deferral clock")
        _require_aware(next_eligible_at, "next eligibility")
        if next_eligible_at <= now:
            raise ValueError("next eligibility must be after the deferral clock")
        _validate_authority(installation, lease)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._current_installation(cursor, installation, now=now, require_ready=True)
            row = self._lease_row(cursor, lease, for_update=True)
            self._assert_lease_row(row, lease, now=now)
            cursor.execute(
                """
                UPDATE connector_runtime.ingestion_resources
                SET next_eligible_at = %s, updated_at = %s
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND resource_id = %s AND lane = %s
                """,
                (next_eligible_at, now, *_lease_key(lease)),
            )

    def set_resource_access(
        self,
        installation: AcquisitionInstallationV1,
        *,
        resource_bindings: tuple[tuple[str, AcquisitionLaneV1], ...],
        enabled: bool,
        operator_id: str,
        reason: str,
        now: datetime,
    ) -> None:
        """Audit an explicit access decision for existing bindings, without registering scope."""
        if not isinstance(operator_id, str) or not isinstance(reason, str):
            raise TypeError("operator and reason must be strings")
        _validate_operator(operator_id, reason, now)
        if type(enabled) is not bool:
            raise TypeError("resource access enabled must be a boolean")
        if not isinstance(resource_bindings, tuple) or not 1 <= len(resource_bindings) <= 3:
            raise ValueError("resource access requires one to three explicit bindings")
        for binding in resource_bindings:
            if (
                not isinstance(binding, tuple)
                or len(binding) != 2
                or not isinstance(binding[0], str)
                or not binding[0].strip()
                or len(binding[0]) > 512
                or not isinstance(binding[1], AcquisitionLaneV1)
            ):
                raise ValueError("resource access binding is malformed")
        if len(set(resource_bindings)) != len(resource_bindings):
            raise ValueError("resource access bindings must be unique")
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            if installation.source_type == "sap_b1":
                _lock_acquisition_effects_v1(cursor, installation, exclusive=True)
            # Serialize registration and operator decisions before locking resource rows.
            cursor.execute(
                """SELECT 1 FROM connector_runtime.ingestion_installations
                WHERE tenant_id=%s AND source_instance_id=%s
                  AND connector_installation_id=%s FOR UPDATE""",
                _installation_key(installation),
            )
            self._current_installation(cursor, installation, lock=False)
            predicates = " OR ".join("(resource_id=%s AND lane=%s)" for _ in resource_bindings)
            cursor.execute(
                """SELECT * FROM connector_runtime.ingestion_resources
                WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s
                  AND installation_generation=%s AND ("""
                + predicates
                + """ )
                ORDER BY resource_id,lane FOR UPDATE""",
                (
                    *_installation_key(installation),
                    installation.installation_generation,
                    *(value for name, lane in resource_bindings for value in (name, lane.value)),
                ),
            )
            rows = cursor.fetchall()
            if not rows:
                raise AcquisitionStateConflict("resource access requires an existing binding")
            for row in rows:
                if bool(row["enabled"]) == enabled:
                    continue
                resource = _resource_from_row(row)
                cursor.execute(
                    """UPDATE connector_runtime.ingestion_resources SET enabled=%s,
                    lease_owner_id=CASE WHEN %s THEN lease_owner_id ELSE NULL END,
                    lease_token_digest=CASE WHEN %s THEN lease_token_digest ELSE NULL END,
                    lease_expires_at=CASE WHEN %s THEN lease_expires_at ELSE NULL END,
                    lease_fencing_token=lease_fencing_token + CASE WHEN %s THEN 0 ELSE 1 END,
                    updated_at=%s WHERE tenant_id=%s AND source_instance_id=%s
                    AND connector_installation_id=%s AND installation_generation=%s
                    AND resource_id=%s AND lane=%s""",
                    (enabled, enabled, enabled, enabled, enabled, now, *_resource_key(resource)),
                )
                self._insert_operator_event(
                    cursor,
                    installation,
                    event_kind="resume" if enabled else "pause",
                    operator_id=operator_id,
                    reason=reason,
                    now=now,
                    resource=resource,
                )

    def set_paused(
        self,
        installation: AcquisitionInstallationV1,
        *,
        paused: bool,
        operator_id: str,
        reason: str,
        now: datetime,
    ) -> None:
        _validate_operator(operator_id, reason, now)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            if installation.source_type == "sap_b1":
                _lock_acquisition_effects_v1(cursor, installation, exclusive=True)
            current = self._current_installation(cursor, installation, now=now)
            if bool(current["paused"]) == paused:
                return
            cursor.execute(
                """
                UPDATE connector_runtime.ingestion_installations
                SET paused = %s, updated_at = %s
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s
                """,
                (paused, now, *_installation_key(installation)),
            )
            if paused:
                cursor.execute(
                    """
                    UPDATE connector_runtime.ingestion_resources
                    SET lease_owner_id = NULL, lease_token_digest = NULL,
                        lease_expires_at = NULL,
                        lease_fencing_token = lease_fencing_token + 1,
                        updated_at = %s
                    WHERE tenant_id = %s AND source_instance_id = %s
                      AND connector_installation_id = %s
                      AND installation_generation = %s
                    """,
                    (
                        now,
                        *_installation_key(installation),
                        installation.installation_generation,
                    ),
                )
            self._insert_operator_event(
                cursor,
                installation,
                event_kind="pause" if paused else "resume",
                operator_id=operator_id,
                reason=reason,
                now=now,
            )

    def set_rate_limited_until(
        self,
        installation: AcquisitionInstallationV1,
        *,
        until: datetime | None,
        now: datetime,
    ) -> None:
        _require_aware(now, "rate-limit clock")
        if until is not None:
            _require_aware(until, "rate-limit deadline")
            if until <= now:
                raise ValueError("rate-limit deadline must be in the future")
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._current_installation(cursor, installation, now=now)
            cursor.execute(
                """
                UPDATE connector_runtime.ingestion_installations
                SET rate_limited_until = %s, updated_at = %s
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s
                """,
                (until, now, *_installation_key(installation)),
            )

    def capture_status(
        self,
        installation: AcquisitionInstallationV1,
        resource: AcquisitionResourceV1,
        *,
        now: datetime,
    ) -> tuple[AcquisitionCursorV1, int]:
        """Read current capture progress under fresh installation/resource fences.

        A reserved provider slot may precede a refresh's first cursor advance.
        It is never safe to infer a complete current scan from the cursor alone.
        No lease, allowance, cursor or authority is changed by this read.
        """
        _require_aware(now, "capture status clock")
        _validate_authority(installation, resource)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._current_installation(cursor, installation, now=now, require_ready=True)
            row = self._resource_row(cursor, resource, for_update=True)
            if not bool(row["enabled"]):
                raise AcquisitionStateConflict("acquisition resource is disabled")
            if (
                not resource.enabled
                or row["range_start"] != resource.range_start
                or row["range_end"] != resource.range_end
            ):
                raise AcquisitionStateConflict("acquisition resource changed in place")
            return _cursor_from_row(row), int(row["provider_attempts_for_cursor"])

    def cursor(
        self,
        installation: AcquisitionInstallationV1,
        resource: AcquisitionResourceV1,
    ) -> AcquisitionCursorV1:
        _validate_authority(installation, resource)
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            self._current_installation(cursor, installation)
            row = self._resource_row(cursor, resource, for_update=False)
            return _cursor_from_row(row)

    def expire_leased_cursor(
        self,
        installation: AcquisitionInstallationV1,
        lease: AcquisitionLeaseV1,
        *,
        now: datetime,
    ) -> AcquisitionCursorV1:
        """Invalidate only one exactly leased opaque cursor after typed source expiry."""

        _require_aware(now, "cursor expiry clock")
        _validate_authority(installation, lease)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._current_installation(cursor, installation, now=now, require_ready=True)
            row = self._lease_row(cursor, lease, for_update=True)
            self._assert_lease_row(row, lease, now=now)
            cursor.execute(
                """
                UPDATE connector_runtime.ingestion_resources
                SET cursor_value = NULL, cursor_version = cursor_version + 1,
                    cycle_complete = false, next_eligible_at = %s, updated_at = %s
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND resource_id = %s AND lane = %s
                RETURNING *
                """,
                (now, now, *_lease_key(lease)),
            )
            updated = cursor.fetchone()
            assert updated is not None
            return _cursor_from_row(updated)

    def resource_for_lease(
        self,
        installation: AcquisitionInstallationV1,
        lease: AcquisitionLeaseV1,
        *,
        now: datetime,
    ) -> AcquisitionResourceV1:
        _require_aware(now, "lease clock")
        _validate_authority(installation, lease)
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            self._current_installation(cursor, installation, now=now, require_ready=True)
            row = self._lease_row(cursor, lease, for_update=False)
            self._assert_lease_row(row, lease, now=now)
            return _resource_from_row(row)

    def leased_resource_position(
        self,
        installation: AcquisitionInstallationV1,
        lease: AcquisitionLeaseV1,
        *,
        now: datetime,
    ) -> tuple[AcquisitionResourceV1, AcquisitionCursorV1]:
        """Read both views of one checked lease row using the caller's clock.

        External I/O still requires the separate fresh guarded boundary.
        """
        _require_aware(now, "lease clock")
        _validate_authority(installation, lease)
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            self._current_installation(cursor, installation, now=now, require_ready=True)
            row = self._lease_row(cursor, lease, for_update=False)
            self._assert_lease_row(row, lease, now=now)
            return _resource_from_row(row), _cursor_from_row(row)

    def cycle_page_count(
        self,
        installation: AcquisitionInstallationV1,
        resource: AcquisitionResourceV1,
    ) -> int:
        """Return completed pages since the most recent cycle-completing capture."""

        _validate_authority(installation, resource)
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            self._current_installation(cursor, installation)
            row = self._resource_row(cursor, resource, for_update=False)
            cursor.execute(
                """
                SELECT COALESCE(MAX(cursor_version_before + 1), 0) AS completed_version
                FROM connector_runtime.raw_capture_attempts
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND resource_id = %s AND lane = %s
                  AND status = 'complete' AND cycle_complete = true
                """,
                _resource_key(resource),
            )
            completed = cursor.fetchone()
        assert completed is not None
        return int(row["cursor_version"]) - int(completed["completed_version"])

    def cycle_attempt_history(
        self,
        installation: AcquisitionInstallationV1,
        resource: AcquisitionResourceV1,
        *,
        allow_audited_restart: bool = False,
    ) -> tuple[tuple[AcquisitionCaptureAttemptV1, ...], tuple[AcquisitionCaptureAttemptV1, ...]]:
        """Read the latest complete cycle and completed pages of the in-progress cycle.

        This does not reset a cursor or treat a partial cycle as a complete inventory. Consumers
        must verify referenced raw bytes and apply their source's existing cardinality ceilings.
        """
        _validate_authority(installation, resource)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._current_installation(cursor, installation)
            current = self._resource_row(cursor, resource, for_update=True)
            version = int(current["cursor_version"])
            cursor.execute(
                "SELECT cursor_version_before FROM connector_runtime.raw_capture_attempts "
                "WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s "
                "AND installation_generation=%s AND resource_id=%s AND lane=%s "
                "AND status='complete' AND cycle_complete=true AND cursor_version_before<%s "
                "ORDER BY cursor_version_before DESC LIMIT 2",
                (*_resource_key(resource), version),
            )
            terminals = tuple(int(row["cursor_version_before"]) for row in cursor.fetchall())
            terminal = terminals[0] if terminals else -1
            before = terminals[1] if len(terminals) > 1 else -1
            cursor.execute(
                "SELECT * FROM connector_runtime.raw_capture_attempts "
                "WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s "
                "AND installation_generation=%s AND resource_id=%s AND lane=%s "
                "AND status='complete' AND cursor_version_before>%s AND cursor_version_before<%s "
                "ORDER BY cursor_version_before",
                (*_resource_key(resource), before, version),
            )
            attempts = tuple(_attempt_from_row(row) for row in cursor.fetchall())
            expected = tuple(range(before + 1, version))
            actual = tuple(item.cursor_version_before for item in attempts)
            if actual != expected:
                # Native paused resets consume a cursor version without a capture. Account
                # for every gap using durable operator receipts; never excuse an unexplained gap.
                cursor.execute(
                    "SELECT count(DISTINCT cursor_version_before) AS captures "
                    "FROM connector_runtime.raw_capture_attempts WHERE tenant_id=%s "
                    "AND source_instance_id=%s AND connector_installation_id=%s "
                    "AND installation_generation=%s AND resource_id=%s AND lane=%s "
                    "AND status='complete' AND cursor_version_before<%s",
                    (*_resource_key(resource), version),
                )
                captured_row = cursor.fetchone()
                assert captured_row is not None
                captured = captured_row["captures"]
                cursor.execute(
                    "SELECT count(*) AS resets FROM connector_runtime.ingestion_operator_events "
                    "WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s "
                    "AND installation_generation=%s AND resource_id=%s AND lane=%s "
                    "AND event_kind='cursor_reset'",
                    _resource_key(resource),
                )
                reset_row = cursor.fetchone()
                assert reset_row is not None
                resets = reset_row["resets"]
                # Project enumeration has an existing explicitly paused restart contract.
                # A comment inventory cannot drop previously seen partial IDs at such a gap.
                if allow_audited_restart and resets > 0 and int(captured) + int(resets) == version:
                    suffix = []
                    next_version = version - 1
                    for item in reversed(attempts):
                        if item.cursor_version_before != next_version:
                            break
                        suffix.append(item)
                        next_version -= 1
                    attempts = tuple(reversed(suffix))
                    # Only this audited new enumeration suffix participates in its cycle budget.
                    before = next_version
                    terminal = max(
                        (item.cursor_version_before for item in attempts if item.cycle_complete),
                        default=-1,
                    )
                    expected = tuple(range(before + 1, version))
        if tuple(item.cursor_version_before for item in attempts) != expected or any(
            item.receipt is None for item in attempts
        ):
            raise AcquisitionStateConflict(
                "acquisition cycle history is not contiguous and durable"
            )
        previous = tuple(item for item in attempts if item.cursor_version_before <= terminal)
        active = tuple(item for item in attempts if item.cursor_version_before > terminal)
        if (previous and not previous[-1].cycle_complete) or any(
            item.cycle_complete for item in active
        ):
            raise AcquisitionStateConflict(
                "acquisition cycle history has inconsistent terminal fences"
            )
        return previous, active

    def completed_cycle_attempts(
        self,
        installation: AcquisitionInstallationV1,
        resource: AcquisitionResourceV1,
    ) -> tuple[AcquisitionCaptureAttemptV1, ...]:
        """Return the latest contiguous, durably complete resource cycle."""

        _validate_authority(installation, resource)
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            self._current_installation(cursor, installation)
            return self._completed_cycle_attempts(cursor, resource)

    def _completed_cycle_attempts(
        self, cursor: Any, resource: AcquisitionResourceV1
    ) -> tuple[AcquisitionCaptureAttemptV1, ...]:
        current = self._resource_row(cursor, resource, for_update=False)
        if not bool(current["cycle_complete"]) or int(current["cursor_version"]) < 1:
            raise AcquisitionStateConflict("resource has no complete cycle")
        return self._read_completed_cycle(cursor, resource, int(current["cursor_version"]) - 1)

    def _read_completed_cycle(
        self, cursor: Any, resource: AcquisitionResourceV1, terminal: int
    ) -> tuple[AcquisitionCaptureAttemptV1, ...]:
        cursor.execute(
            """
            SELECT COALESCE(MAX(cursor_version_before), -1) AS previous_terminal
            FROM connector_runtime.raw_capture_attempts
            WHERE tenant_id = %s AND source_instance_id = %s
              AND connector_installation_id = %s AND installation_generation = %s
              AND resource_id = %s AND lane = %s AND status = 'complete'
              AND cycle_complete = true AND cursor_version_before < %s
            """,
            (*_resource_key(resource), terminal),
        )
        previous_row = cursor.fetchone()
        assert previous_row is not None
        previous_terminal = int(previous_row["previous_terminal"])
        cursor.execute(
            """
            SELECT * FROM connector_runtime.raw_capture_attempts
            WHERE tenant_id = %s AND source_instance_id = %s
              AND connector_installation_id = %s AND installation_generation = %s
              AND resource_id = %s AND lane = %s AND status = 'complete'
              AND cursor_version_before > %s AND cursor_version_before <= %s
            ORDER BY cursor_version_before
            """,
            (*_resource_key(resource), previous_terminal, terminal),
        )
        attempts = tuple(_attempt_from_row(row) for row in cursor.fetchall())
        expected_versions = tuple(range(previous_terminal + 1, terminal + 1))
        if (
            tuple(item.cursor_version_before for item in attempts) != expected_versions
            or not attempts
            or not attempts[-1].cycle_complete
            or any(item.receipt is None for item in attempts)
        ):
            raise AcquisitionStateConflict("resource complete cycle is not contiguous and durable")
        return attempts

    def completed_current_member_attempts(
        self,
        installation: AcquisitionInstallationV1,
        *,
        cycle_resource_id: str,
        schema_resource_id: str,
        member_resource_prefix: str,
        closing_resource_id: str,
        closing_capture_id: str,
        lane: AcquisitionLaneV1 = AcquisitionLaneV1.LIVE,
    ) -> tuple[AcquisitionCaptureAttemptV1, ...]:
        """Read a current complete membership cycle and one closed member, not its peers.

        This never treats an unfinished latest cycle as complete, falls back to a previous
        member cycle, or supplies rows outside the exact member prefix. Source verification
        still owns schema, membership, graph closure, byte/page limits and provider revision.
        """
        if (
            type(lane) is not AcquisitionLaneV1
            or not cycle_resource_id.strip()
            or not schema_resource_id.strip()
            or not member_resource_prefix.endswith("/")
            or not closing_resource_id.startswith(member_resource_prefix)
        ):
            raise ValueError("acquisition member observation identity is malformed")
        key = (*_installation_key(installation), installation.installation_generation)
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            self._current_installation(cursor, installation, lock=False)
            closing = _attempt_from_row(
                self._attempt_row(cursor, installation, closing_capture_id, for_update=False)
            )
            if (
                closing.resource_id != closing_resource_id
                or closing.lane is not lane
                or closing.status != "complete"
                or not isinstance(closing.receipt, RawCustodyReceiptV3)
                or not closing.cycle_complete
            ):
                raise AcquisitionWindowUnavailable("acquisition member closing is not complete")

            def read_cycle(resource_id: str) -> tuple[AcquisitionCaptureAttemptV1, ...]:
                resource = AcquisitionResourceV1(
                    tenant_id=installation.tenant_id,
                    source_instance_id=installation.source_instance_id,
                    connector_installation_id=installation.connector_installation_id,
                    installation_generation=installation.installation_generation,
                    resource_id=resource_id,
                    lane=lane,
                )
                cursor.execute(
                    "SELECT * FROM connector_runtime.raw_capture_attempts "
                    "WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s "
                    "AND installation_generation=%s AND resource_id=%s AND lane=%s "
                    "ORDER BY cursor_version_before DESC LIMIT 1",
                    _resource_key(resource),
                )
                latest = cursor.fetchone()
                if latest is None or latest["status"] != "complete" or not latest["cycle_complete"]:
                    raise AcquisitionWindowUnavailable("acquisition member cycle is unfinished")
                attempts = self._read_completed_cycle(
                    cursor, resource, int(latest["cursor_version_before"])
                )
                if any(not isinstance(a.receipt, RawCustodyReceiptV3) for a in attempts):
                    raise AcquisitionStateConflict("acquisition member requires exact V3 receipts")
                return attempts

            query = read_cycle(cycle_resource_id)
            schema = read_cycle(schema_resource_id)
            opening = cast(RawCustodyReceiptV3, query[0].receipt)
            finish = closing.receipt
            partition = finish.broker_receipt.partition
            low, high = opening.broker_receipt.offset, finish.broker_receipt.offset
            if low >= high or any(
                cast(RawCustodyReceiptV3, a.receipt).broker_receipt.partition != partition
                or cast(RawCustodyReceiptV3, a.receipt).broker_receipt.offset > high
                for a in (*query, *schema)
            ):
                raise AcquisitionWindowUnavailable(
                    "acquisition member precedes its current inventory"
                )
            if any(
                cast(RawCustodyReceiptV3, a.receipt).broker_receipt.offset < low for a in schema
            ):
                raise AcquisitionWindowUnavailable("acquisition member lacks its current schema")
            cursor.execute(
                "SELECT DISTINCT resource_id FROM connector_runtime.raw_capture_attempts "
                "WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s "
                "AND installation_generation=%s AND lane=%s AND status='complete' "
                "AND LEFT(resource_id,LENGTH(%s))=%s "
                "AND (receipt_payload->'broker_receipt'->>'partition')::integer=%s "
                "AND (receipt_payload->'broker_receipt'->>'offset')::bigint BETWEEN %s AND %s "
                "ORDER BY resource_id",
                (
                    *key,
                    lane.value,
                    member_resource_prefix,
                    member_resource_prefix,
                    partition,
                    low,
                    high,
                ),
            )
            resource_ids = tuple(row["resource_id"] for row in cursor.fetchall())
            selected = [*query, *schema]
            for resource_id in resource_ids:
                attempts = read_cycle(resource_id)
                if any(
                    cast(RawCustodyReceiptV3, a.receipt).broker_receipt.partition != partition
                    or not low < cast(RawCustodyReceiptV3, a.receipt).broker_receipt.offset <= high
                    for a in attempts
                ):
                    raise AcquisitionWindowUnavailable(
                        "acquisition member has no current closed chain"
                    )
                selected.extend(attempts)
            if closing.capture_id not in {a.capture_id for a in selected}:
                raise AcquisitionWindowUnavailable("acquisition member closing was superseded")
            self._current_installation(cursor, installation, lock=False)
        return tuple(
            sorted(
                selected, key=lambda a: cast(RawCustodyReceiptV3, a.receipt).broker_receipt.offset
            )
        )

    def completed_attempts_between_latest_fences(
        self,
        installation: AcquisitionInstallationV1,
        *,
        resource_id_prefix: str,
        fence_resource_id: str,
        lane: AcquisitionLaneV1 = AcquisitionLaneV1.LIVE,
    ) -> tuple[AcquisitionCaptureAttemptV1, ...]:
        """Return one V3 family interval bounded by its two latest completed fences."""
        if type(lane) is not AcquisitionLaneV1:
            raise TypeError("acquisition family lane must be exact")
        if (
            not resource_id_prefix.strip()
            or not fence_resource_id.strip()
            or not fence_resource_id.startswith(resource_id_prefix)
        ):
            raise ValueError("acquisition family fence must be inside its resource prefix")
        key = (*_installation_key(installation), installation.installation_generation)
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            self._current_installation(cursor, installation, lock=False)
            cursor.execute(
                """
                SELECT * FROM connector_runtime.raw_capture_attempts
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND resource_id = %s AND lane = %s AND status = 'complete'
                  AND receipt_payload ->> 'schema_version' = 'raw-custody-receipt-v3'
                ORDER BY
                  (receipt_payload -> 'broker_receipt' ->> 'offset')::bigint DESC
                LIMIT 2
                """,
                (*key, fence_resource_id, lane.value),
            )
            fences = tuple(_attempt_from_row(row) for row in cursor.fetchall())
            if len(fences) != 2 or any(
                not isinstance(item.receipt, RawCustodyReceiptV3) for item in fences
            ):
                raise AcquisitionWindowUnavailable(
                    "acquisition family lacks two completed V3 fences"
                )
            newer_receipt = cast(RawCustodyReceiptV3, fences[0].receipt)
            older_receipt = cast(RawCustodyReceiptV3, fences[1].receipt)
            if (
                newer_receipt.broker_receipt.partition != older_receipt.broker_receipt.partition
                or newer_receipt.broker_receipt.offset <= older_receipt.broker_receipt.offset
            ):
                raise AcquisitionStateConflict(
                    "acquisition family fences do not define one ordered partition interval"
                )
            cursor.execute(
                """
                SELECT * FROM connector_runtime.raw_capture_attempts
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND LEFT(resource_id, LENGTH(%s)) = %s AND lane = %s
                  AND status = 'complete'
                  AND receipt_payload ->> 'schema_version' = 'raw-custody-receipt-v3'
                  AND (receipt_payload -> 'broker_receipt' ->> 'partition')::integer = %s
                  AND (receipt_payload -> 'broker_receipt' ->> 'offset')::bigint BETWEEN %s AND %s
                ORDER BY (receipt_payload -> 'broker_receipt' ->> 'offset')::bigint
                """,
                (
                    *key,
                    resource_id_prefix,
                    resource_id_prefix,
                    lane.value,
                    newer_receipt.broker_receipt.partition,
                    older_receipt.broker_receipt.offset,
                    newer_receipt.broker_receipt.offset,
                ),
            )
            attempts = tuple(_attempt_from_row(row) for row in cursor.fetchall())
        if (
            len(attempts) < 2
            or attempts[0].capture_id != fences[1].capture_id
            or attempts[-1].capture_id != fences[0].capture_id
            or any(not isinstance(item.receipt, RawCustodyReceiptV3) for item in attempts)
        ):
            raise AcquisitionStateConflict(
                "acquisition family interval is not bounded by its latest fences"
            )
        return attempts

    def completed_attempts_before_latest_cycle_start(
        self,
        installation: AcquisitionInstallationV1,
        *,
        resource_id_prefix: str,
        cycle_resource_id: str,
        lane: AcquisitionLaneV1 = AcquisitionLaneV1.LIVE,
    ) -> tuple[AcquisitionCaptureAttemptV1, ...]:
        """Return the family after the prior cycle start and before the newest one."""
        if type(lane) is not AcquisitionLaneV1:
            raise TypeError("acquisition family lane must be exact")
        if (
            not resource_id_prefix.strip()
            or not cycle_resource_id.strip()
            or not cycle_resource_id.startswith(resource_id_prefix)
        ):
            raise ValueError("acquisition family cycle must be inside its resource prefix")
        key = (*_installation_key(installation), installation.installation_generation)
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            self._current_installation(cursor, installation, lock=False)
            cursor.execute(
                """
                SELECT * FROM connector_runtime.raw_capture_attempts
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND resource_id = %s AND lane = %s AND status = 'complete'
                  AND cursor_before IS NULL
                  AND receipt_payload ->> 'schema_version' = 'raw-custody-receipt-v3'
                ORDER BY
                  (receipt_payload -> 'broker_receipt' ->> 'offset')::bigint DESC
                LIMIT 2
                """,
                (*key, cycle_resource_id, lane.value),
            )
            starts = tuple(_attempt_from_row(row) for row in cursor.fetchall())
            if len(starts) != 2 or any(
                not isinstance(item.receipt, RawCustodyReceiptV3) for item in starts
            ):
                raise AcquisitionWindowUnavailable("acquisition family lacks two V3 cycle starts")
            newer_receipt = cast(RawCustodyReceiptV3, starts[0].receipt)
            older_receipt = cast(RawCustodyReceiptV3, starts[1].receipt)
            if (
                newer_receipt.broker_receipt.partition != older_receipt.broker_receipt.partition
                or newer_receipt.broker_receipt.offset <= older_receipt.broker_receipt.offset
            ):
                raise AcquisitionStateConflict(
                    "acquisition family cycle starts do not share one ordered partition"
                )
            cursor.execute(
                """
                SELECT * FROM connector_runtime.raw_capture_attempts
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND LEFT(resource_id, LENGTH(%s)) = %s AND lane = %s
                  AND status = 'complete'
                  AND receipt_payload ->> 'schema_version' = 'raw-custody-receipt-v3'
                  AND (receipt_payload -> 'broker_receipt' ->> 'partition')::integer = %s
                  AND (receipt_payload -> 'broker_receipt' ->> 'offset')::bigint >= %s
                  AND (receipt_payload -> 'broker_receipt' ->> 'offset')::bigint < %s
                ORDER BY (receipt_payload -> 'broker_receipt' ->> 'offset')::bigint
                """,
                (
                    *key,
                    resource_id_prefix,
                    resource_id_prefix,
                    lane.value,
                    newer_receipt.broker_receipt.partition,
                    older_receipt.broker_receipt.offset,
                    newer_receipt.broker_receipt.offset,
                ),
            )
            attempts = tuple(_attempt_from_row(row) for row in cursor.fetchall())
        if (
            not attempts
            or attempts[0].capture_id != starts[1].capture_id
            or any(not isinstance(item.receipt, RawCustodyReceiptV3) for item in attempts)
            or not any(
                item.resource_id == cycle_resource_id and item.cycle_complete for item in attempts
            )
        ):
            raise AcquisitionStateConflict(
                "acquisition family prior cycle is not complete and durably bounded"
            )
        return attempts

    def prepare_capture(
        self,
        installation: AcquisitionInstallationV1,
        lease: AcquisitionLeaseV1,
        resource: AcquisitionResourceV1,
        command: RawCaptureCommandV1 | RawCaptureCommandV2 | RawCaptureCommandV3,
        *,
        page_digest: str,
        cursor_after: str | None,
        cycle_complete: bool,
        next_eligible_at: datetime,
        now: datetime,
        staged_response: bytes | None = None,
        provider_condition: Literal["sap_session_cleanup_required"] | None = None,
    ) -> AcquisitionCaptureAttemptV1:
        if provider_condition is not None and installation.source_type != "sap_b1":
            raise AcquisitionStateConflict("provider condition requires SAP installation")
        if staged_response is not None and (
            installation.source_type != "notion"
            or not isinstance(command, RawCaptureCommandV3)
            or not isinstance(staged_response, bytes)
            or len(staged_response) > 67_108_864
            or hashlib.sha256(staged_response).hexdigest() != page_digest
        ):
            raise AcquisitionStateConflict(
                "Notion staged response failed bounded digest validation"
            )
        _require_aware(now, "capture clock")
        _require_aware(next_eligible_at, "next eligibility")
        _validate_command(installation, lease, resource, command)
        command_values = _command_values(command)
        command_digest = hashlib.sha256(_canonical_bytes(command_values)).hexdigest()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._current_installation(cursor, installation, now=now, require_ready=True)
            row = self._lease_row(cursor, lease, for_update=True)
            self._assert_lease_row(row, lease, now=now)
            if _resource_key(resource) != _lease_key(lease):
                raise AcquisitionStateConflict("capture resource does not match lease")
            cursor.execute(
                """
                SELECT * FROM connector_runtime.raw_capture_attempts
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND capture_id = %s
                FOR UPDATE
                """,
                (
                    *_installation_key(installation),
                    installation.installation_generation,
                    command.capture_id,
                ),
            )
            existing = cursor.fetchone()
            expected = (
                resource.resource_id,
                resource.lane.value,
                page_digest,
                cursor_after,
                cycle_complete,
                next_eligible_at,
                command_digest,
                provider_condition,
            )
            if existing is not None:
                actual = (
                    str(existing["resource_id"]),
                    str(existing["lane"]),
                    str(existing["page_digest"]),
                    existing["cursor_after"],
                    bool(existing["cycle_complete"]),
                    existing["next_eligible_at"],
                    str(existing["command_digest"]),
                    existing["provider_condition"],
                )
                if actual != expected:
                    raise AcquisitionStateConflict(
                        "capture identity already has different content or cursor intent"
                    )
                return _attempt_from_row(existing)
            cursor.execute(
                """
                INSERT INTO connector_runtime.raw_capture_attempts (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, capture_id, resource_id, lane,
                    page_digest, cursor_before, cursor_after, cursor_version_before,
                    cycle_complete, next_eligible_at, command_digest, command_payload,
                    status, receipt_payload, receipt_digest, created_at, updated_at, provider_condition
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, 'prepared', NULL, NULL, %s, %s, %s
                )
                RETURNING *
                """,
                (
                    *_installation_key(installation),
                    installation.installation_generation,
                    command.capture_id,
                    resource.resource_id,
                    resource.lane.value,
                    page_digest,
                    row["cursor_value"],
                    cursor_after,
                    row["cursor_version"],
                    cycle_complete,
                    next_eligible_at,
                    command_digest,
                    Jsonb(command_values),
                    now,
                    now,
                    provider_condition,
                ),
            )
            created = cursor.fetchone()
            assert created is not None
            if staged_response is not None:
                cursor.execute(
                    "INSERT INTO connector_runtime.notion_capture_staging "
                    "(tenant_id,source_instance_id,connector_installation_id,"
                    "installation_generation,capture_id,page_digest,response_body) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                    (
                        *_installation_key(installation),
                        installation.installation_generation,
                        command.capture_id,
                        page_digest,
                        staged_response,
                    ),
                )
            return _attempt_from_row(created)

    def record_custody(
        self,
        installation: AcquisitionInstallationV1,
        lease: AcquisitionLeaseV1,
        command: RawCaptureCommandV1 | RawCaptureCommandV2 | RawCaptureCommandV3,
        receipt: RawCustodyReceiptV1 | RawCustodyReceiptV2 | RawCustodyReceiptV3,
        *,
        now: datetime,
    ) -> AcquisitionCaptureAttemptV1:
        _require_aware(now, "custody clock")
        _validate_command_authority(installation, command)
        _validate_authority(installation, lease)
        _validate_receipt(command, receipt)
        receipt_values = receipt.model_dump(mode="json")
        receipt_digest = hashlib.sha256(_canonical_bytes(receipt_values)).hexdigest()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._current_installation(cursor, installation, now=now, require_ready=True)
            lease_row = self._lease_row(cursor, lease, for_update=True)
            self._assert_lease_row(lease_row, lease, now=now)
            attempt = self._attempt_row(cursor, installation, command.capture_id, for_update=True)
            if attempt["receipt_payload"] is not None:
                if str(attempt["receipt_digest"]) != receipt_digest:
                    raise AcquisitionStateConflict("capture receipt conflicts with durable receipt")
                return _attempt_from_row(attempt)
            if str(attempt["page_digest"]) != receipt.page_digest:
                raise AcquisitionStateConflict("capture receipt page digest does not match attempt")
            if installation.source_type == "notion":
                cursor.execute(
                    "SELECT page_digest,octet_length(response_body) AS content_length "
                    "FROM connector_runtime.notion_capture_staging "
                    "WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s "
                    "AND installation_generation=%s AND capture_id=%s",
                    (
                        *_installation_key(installation),
                        installation.installation_generation,
                        command.capture_id,
                    ),
                )
                staged = cursor.fetchone()
                if staged is not None and (
                    staged["page_digest"] != receipt.page_digest
                    or staged["content_length"] != receipt.object_receipt.content_length
                ):
                    raise AcquisitionStateConflict(
                        "Notion custody receipt differs from staged original"
                    )
            cursor.execute(
                """
                UPDATE connector_runtime.raw_capture_attempts
                SET status = 'custody_recorded', receipt_payload = %s,
                    receipt_digest = %s, updated_at = %s
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND capture_id = %s
                RETURNING *
                """,
                (
                    Jsonb(receipt_values),
                    receipt_digest,
                    now,
                    *_installation_key(installation),
                    installation.installation_generation,
                    command.capture_id,
                ),
            )
            updated = cursor.fetchone()
            assert updated is not None
            if installation.source_type == "notion":
                cursor.execute(
                    "DELETE FROM connector_runtime.notion_capture_staging "
                    "WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s "
                    "AND installation_generation=%s AND capture_id=%s",
                    (
                        *_installation_key(installation),
                        installation.installation_generation,
                        command.capture_id,
                    ),
                )
            return _attempt_from_row(updated)

    def advance_cursor(
        self,
        installation: AcquisitionInstallationV1,
        lease: AcquisitionLeaseV1,
        capture_id: str,
        *,
        now: datetime,
    ) -> AcquisitionCaptureResultV1:
        _require_aware(now, "cursor clock")
        _validate_authority(installation, lease)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cleanup_required = False
            if installation.source_type == "sap_b1":
                cursor.execute(
                    "SELECT provider_condition FROM connector_runtime.raw_capture_attempts WHERE tenant_id=%s "
                    "AND source_instance_id=%s AND connector_installation_id=%s AND installation_generation=%s AND capture_id=%s",
                    (
                        *_installation_key(installation),
                        installation.installation_generation,
                        capture_id,
                    ),
                )
                condition_row = cursor.fetchone()
                cleanup_required = (
                    condition_row is not None
                    and condition_row["provider_condition"] == "sap_session_cleanup_required"
                )
            if cleanup_required:
                if installation.source_type != "sap_b1":
                    raise AcquisitionStateConflict("SAP capture condition source differs")
                _lock_acquisition_effects_v1(cursor, installation, exclusive=True)
                cursor.execute(
                    "SELECT 1 FROM connector_runtime.ingestion_installations WHERE tenant_id=%s "
                    "AND source_instance_id=%s AND connector_installation_id=%s FOR UPDATE",
                    _installation_key(installation),
                )
            self._current_installation(
                cursor, installation, now=now, require_ready=True, lock=not cleanup_required
            )
            resource_row = self._lease_row(cursor, lease, for_update=True)
            self._assert_lease_row(resource_row, lease, now=now)
            attempt_row = self._attempt_row(cursor, installation, capture_id, for_update=True)
            attempt = _attempt_from_row(attempt_row)
            if attempt.resource_id != lease.resource_id or attempt.lane != lease.lane:
                raise AcquisitionStateConflict("capture attempt does not belong to lease resource")
            if attempt.receipt is None:
                raise AcquisitionStateConflict(
                    "cursor cannot advance before durable custody receipt"
                )
            if attempt.status == "complete":
                return AcquisitionCaptureResultV1(
                    attempt=attempt,
                    receipt=attempt.receipt,
                    cursor=_cursor_from_row(resource_row),
                )
            if (
                resource_row["cursor_value"] != attempt.cursor_before
                or int(resource_row["cursor_version"]) != attempt.cursor_version_before
            ):
                raise AcquisitionStateConflict("cursor compare-and-swap version changed")
            cursor.execute(
                """
                UPDATE connector_runtime.ingestion_resources
                SET cursor_value = %s, cursor_version = cursor_version + 1,
                    cycle_complete = %s, next_eligible_at = %s, updated_at = %s,
                    provider_attempts_for_cursor = 0
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND resource_id = %s AND lane = %s
                RETURNING *
                """,
                (
                    attempt.cursor_after,
                    attempt.cycle_complete,
                    attempt.next_eligible_at,
                    now,
                    *_lease_key(lease),
                ),
            )
            updated_resource = cursor.fetchone()
            assert updated_resource is not None
            cursor.execute(
                """
                UPDATE connector_runtime.raw_capture_attempts
                SET status = 'complete', updated_at = %s
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND capture_id = %s
                RETURNING *
                """,
                (
                    now,
                    *_installation_key(installation),
                    installation.installation_generation,
                    capture_id,
                ),
            )
            updated_attempt = cursor.fetchone()
            assert updated_attempt is not None
            completed = _attempt_from_row(updated_attempt)
            if cleanup_required:
                cursor.execute(
                    "UPDATE connector_runtime.ingestion_installations SET paused=true,updated_at=%s "
                    "WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s",
                    (now, *_installation_key(installation)),
                )
                cursor.execute(
                    """UPDATE connector_runtime.ingestion_resources
                    SET lease_owner_id=NULL,lease_token_digest=NULL,lease_expires_at=NULL,
                        lease_fencing_token=lease_fencing_token+1,updated_at=%s
                    WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s
                      AND installation_generation=%s""",
                    (now, *_installation_key(installation), installation.installation_generation),
                )
                self._insert_operator_event(
                    cursor,
                    installation,
                    event_kind="pause",
                    operator_id="sap-b1-session-lifecycle",
                    reason="sap_session_cleanup_required",
                    now=now,
                )
            assert completed.receipt is not None
            return AcquisitionCaptureResultV1(
                attempt=completed,
                receipt=completed.receipt,
                cursor=_cursor_from_row(updated_resource),
            )

    def capture_attempt(
        self, installation: AcquisitionInstallationV1, capture_id: str
    ) -> AcquisitionCaptureAttemptV1:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            self._current_installation(cursor, installation)
            return _attempt_from_row(
                self._attempt_row(cursor, installation, capture_id, for_update=False)
            )

    def notion_staged_response(
        self, installation: AcquisitionInstallationV1, capture_id: str
    ) -> bytes | None:
        """Load accepted original bytes, never a replacement provider observation."""
        if installation.source_type != "notion":
            raise AcquisitionStateConflict("Notion staging requires a Notion installation")
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            self._current_installation(cursor, installation)
            attempt = self._attempt_row(cursor, installation, capture_id, for_update=False)
            cursor.execute(
                "SELECT page_digest,response_body FROM connector_runtime.notion_capture_staging "
                "WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s "
                "AND installation_generation=%s AND capture_id=%s",
                (
                    *_installation_key(installation),
                    installation.installation_generation,
                    capture_id,
                ),
            )
            row = cursor.fetchone()
        if row is None:
            return None
        raw = bytes(row["response_body"])
        if (
            row["page_digest"] != attempt["page_digest"]
            or hashlib.sha256(raw).hexdigest() != attempt["page_digest"]
        ):
            raise AcquisitionStateConflict("Notion staged response failed integrity verification")
        return raw

    def capture_command(
        self, installation: AcquisitionInstallationV1, capture_id: str
    ) -> RawCaptureCommandV1 | RawCaptureCommandV2 | RawCaptureCommandV3:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            self._current_installation(cursor, installation)
            row = self._attempt_row(cursor, installation, capture_id, for_update=False)
        return _capture_command_from_row(row)

    def reset_cursor(
        self,
        installation: AcquisitionInstallationV1,
        resource: AcquisitionResourceV1,
        *,
        expected_cursor_version: int,
        cursor_value: str | None,
        operator_id: str,
        reason: str,
        now: datetime,
    ) -> AcquisitionCursorV1:
        _validate_operator(operator_id, reason, now)
        _validate_authority(installation, resource)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            current = self._current_installation(cursor, installation, now=now)
            if not bool(current["paused"]):
                raise AcquisitionStateConflict("installation must be paused before cursor reset")
            row = self._resource_row(cursor, resource, for_update=True)
            if int(row["cursor_version"]) != expected_cursor_version:
                raise AcquisitionStateConflict("cursor reset version is stale")
            cursor.execute(
                """
                UPDATE connector_runtime.ingestion_resources
                SET cursor_value = %s, cursor_version = cursor_version + 1,
                    cycle_complete = false, next_eligible_at = %s, updated_at = %s
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND resource_id = %s AND lane = %s
                RETURNING *
                """,
                (cursor_value, now, now, *_resource_key(resource)),
            )
            updated = cursor.fetchone()
            assert updated is not None
            self._insert_operator_event(
                cursor,
                installation,
                event_kind="cursor_reset",
                operator_id=operator_id,
                reason=reason,
                now=now,
                resource=resource,
            )
            return _cursor_from_row(updated)

    def operator_events(
        self, installation: AcquisitionInstallationV1
    ) -> tuple[AcquisitionOperatorEventV1, ...]:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            self._current_installation(cursor, installation)
            cursor.execute(
                """
                SELECT event_id, event_kind, operator_id, reason, resource_id, lane,
                       occurred_at
                FROM connector_runtime.ingestion_operator_events
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                ORDER BY event_id
                """,
                (*_installation_key(installation), installation.installation_generation),
            )
            return tuple(_operator_event_from_row(row) for row in cursor.fetchall())

    def _current_installation(
        self,
        cursor: Any,
        value: AcquisitionInstallationV1 | AcquisitionResourceV1,
        *,
        now: datetime | None = None,
        require_ready: bool = False,
        lock: bool = True,
    ) -> dict[str, Any]:
        cursor.execute(
            """
            SELECT * FROM connector_runtime.ingestion_installations
            WHERE tenant_id = %s AND source_instance_id = %s
              AND connector_installation_id = %s
            """
            + (" FOR SHARE" if lock else ""),
            _installation_key(value),
        )
        row = cursor.fetchone()
        if row is None:
            raise AcquisitionStateConflict("acquisition installation is not registered")
        if int(row["installation_generation"]) != value.installation_generation:
            raise AcquisitionStateConflict("installation generation is no longer current")
        if isinstance(value, AcquisitionInstallationV1):
            expected = (
                value.source_type,
                value.authority_digest,
                value.credential_reference,
                value.max_concurrent_leases,
            )
            actual = (
                str(row["source_type"]),
                str(row["authority_digest"]),
                str(row["credential_reference"]),
                int(row["max_concurrent_leases"]),
            )
            if actual != expected:
                raise AcquisitionStateConflict("installation authority does not match registry")
        if require_ready:
            assert now is not None
            if not bool(row["enabled"]):
                raise AcquisitionStateConflict("installation is disabled")
            if bool(row["paused"]):
                raise AcquisitionStateConflict("installation is paused")
            until = row["rate_limited_until"]
            if until is not None and until > now:
                raise AcquisitionStateConflict("installation is rate limited")
        return cast(dict[str, Any], row)

    def _resource_row(
        self, cursor: Any, resource: AcquisitionResourceV1, *, for_update: bool
    ) -> dict[str, Any]:
        cursor.execute(
            """
            SELECT * FROM connector_runtime.ingestion_resources
            WHERE tenant_id = %s AND source_instance_id = %s
              AND connector_installation_id = %s AND installation_generation = %s
              AND resource_id = %s AND lane = %s
            """
            + (" FOR UPDATE" if for_update else ""),
            _resource_key(resource),
        )
        row = cursor.fetchone()
        if row is None:
            raise AcquisitionStateConflict("acquisition resource is not registered")
        return cast(dict[str, Any], row)

    def _lease_row(
        self, cursor: Any, lease: AcquisitionLeaseV1, *, for_update: bool
    ) -> dict[str, Any]:
        cursor.execute(
            """
            SELECT * FROM connector_runtime.ingestion_resources
            WHERE tenant_id = %s AND source_instance_id = %s
              AND connector_installation_id = %s AND installation_generation = %s
              AND resource_id = %s AND lane = %s
            """
            + (" FOR UPDATE" if for_update else ""),
            _lease_key(lease),
        )
        row = cursor.fetchone()
        if row is None:
            raise AcquisitionStateConflict("lease resource is not registered")
        return cast(dict[str, Any], row)

    def _assert_lease_row(
        self, row: dict[str, Any], lease: AcquisitionLeaseV1, *, now: datetime
    ) -> None:
        token = lease.lease_token.get_secret_value()
        if (
            not bool(row["enabled"])
            or row["lease_owner_id"] != lease.owner_id
            or row["lease_token_digest"] != _lease_digest(token)
            or int(row["lease_fencing_token"]) != lease.fencing_token
            or row["lease_expires_at"] is None
            or row["lease_expires_at"] <= now
        ):
            raise AcquisitionStateConflict("lease is stale, expired, or fenced")

    def _attempt_row(
        self,
        cursor: Any,
        installation: AcquisitionInstallationV1,
        capture_id: str,
        *,
        for_update: bool,
    ) -> dict[str, Any]:
        cursor.execute(
            """
            SELECT * FROM connector_runtime.raw_capture_attempts
            WHERE tenant_id = %s AND source_instance_id = %s
              AND connector_installation_id = %s AND installation_generation = %s
              AND capture_id = %s
            """
            + (" FOR UPDATE" if for_update else ""),
            (*_installation_key(installation), installation.installation_generation, capture_id),
        )
        row = cursor.fetchone()
        if row is None:
            raise AcquisitionStateConflict("capture attempt is not prepared")
        return cast(dict[str, Any], row)

    def _insert_operator_event(
        self,
        cursor: Any,
        installation: AcquisitionInstallationV1,
        *,
        event_kind: str,
        operator_id: str,
        reason: str,
        now: datetime,
        resource: AcquisitionResourceV1 | None = None,
    ) -> None:
        cursor.execute(
            """
            INSERT INTO connector_runtime.ingestion_operator_events (
                tenant_id, source_instance_id, connector_installation_id,
                installation_generation, event_kind, operator_id, reason,
                resource_id, lane, occurred_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                *_installation_key(installation),
                installation.installation_generation,
                event_kind,
                operator_id,
                reason,
                resource.resource_id if resource is not None else None,
                resource.lane.value if resource is not None else None,
                now,
            ),
        )


def capture_and_advance_raw_page_v1(
    state: PostgresAcquisitionState,
    installation: AcquisitionInstallationV1,
    lease: AcquisitionLeaseV1,
    command: RawCaptureCommandV1,
    page: AcquiredRawPage,
    *,
    cursor_after: str | None,
    cycle_complete: bool,
    next_eligible_at: datetime,
    objects: RawObjectStore,
    broker: RawBroker,
    now: datetime,
    after_stage: AcquisitionFaultHook | None = None,
) -> AcquisitionCaptureResultV1:
    observed_digest = hashlib.sha256(page.raw_response).hexdigest()
    if page.raw_digest != observed_digest:
        raise AcquisitionStateConflict("captured page digest does not match bytes")
    if page.installation_generation != command.installation_generation:
        raise AcquisitionStateConflict(
            "captured page installation generation does not match command"
        )
    resource = state.resource_for_lease(installation, lease, now=now)
    attempt = state.prepare_capture(
        installation,
        lease,
        resource,
        command,
        page_digest=page.raw_digest,
        cursor_after=cursor_after,
        cycle_complete=cycle_complete,
        next_eligible_at=next_eligible_at,
        now=now,
    )
    if attempt.status == "complete":
        assert attempt.receipt is not None
        return AcquisitionCaptureResultV1(
            attempt=attempt,
            receipt=attempt.receipt,
            cursor=state.cursor(installation, resource),
        )
    if attempt.receipt is None:
        receipt = capture_raw_page_v1(command, page, objects=objects, broker=broker)
        if after_stage is not None:
            after_stage("custody_confirmed")
        attempt = state.record_custody(installation, lease, command, receipt, now=now)
    if after_stage is not None:
        after_stage("receipt_persisted")
    return state.advance_cursor(installation, lease, command.capture_id, now=now)


def capture_and_advance_raw_page_v2(
    state: PostgresAcquisitionState,
    installation: AcquisitionInstallationV1,
    lease: AcquisitionLeaseV1,
    command: RawCaptureCommandV2,
    page: AcquiredRawPage,
    *,
    cursor_after: str | None,
    cycle_complete: bool,
    next_eligible_at: datetime,
    objects: RawObjectStore,
    broker: RawBroker,
    now: datetime,
    after_stage: AcquisitionFaultHook | None = None,
) -> AcquisitionCaptureResultV1:
    observed_digest = hashlib.sha256(page.raw_response).hexdigest()
    if page.raw_digest != observed_digest:
        raise AcquisitionStateConflict("captured page digest does not match bytes")
    if page.installation_generation != command.installation_generation:
        raise AcquisitionStateConflict(
            "captured page installation generation does not match command"
        )
    resource = state.resource_for_lease(installation, lease, now=now)
    attempt = state.prepare_capture(
        installation,
        lease,
        resource,
        command,
        page_digest=page.raw_digest,
        cursor_after=cursor_after,
        cycle_complete=cycle_complete,
        next_eligible_at=next_eligible_at,
        now=now,
    )
    if attempt.status == "complete":
        assert attempt.receipt is not None
        return AcquisitionCaptureResultV1(
            attempt=attempt,
            receipt=attempt.receipt,
            cursor=state.cursor(installation, resource),
        )
    if attempt.receipt is None:
        receipt = capture_raw_page_v2(command, page, objects=objects, broker=broker)
        if after_stage is not None:
            after_stage("custody_confirmed")
        attempt = state.record_custody(installation, lease, command, receipt, now=now)
    if after_stage is not None:
        after_stage("receipt_persisted")
    return state.advance_cursor(installation, lease, command.capture_id, now=now)


def capture_and_advance_raw_page_v3(
    state: PostgresAcquisitionState,
    installation: AcquisitionInstallationV1,
    lease: AcquisitionLeaseV1,
    command: RawCaptureCommandV3,
    page: AcquiredRawPage,
    *,
    cursor_after: str | None,
    cycle_complete: bool,
    next_eligible_at: datetime,
    objects: RawObjectStore,
    broker: RawBroker,
    now: datetime,
    after_stage: AcquisitionFaultHook | None = None,
) -> AcquisitionCaptureResultV1:
    observed_digest = hashlib.sha256(page.raw_response).hexdigest()
    if page.raw_digest != observed_digest:
        raise AcquisitionStateConflict("captured page digest does not match bytes")
    if page.installation_generation != command.installation_generation:
        raise AcquisitionStateConflict(
            "captured page installation generation does not match command"
        )
    resource = state.resource_for_lease(installation, lease, now=now)
    attempt = state.prepare_capture(
        installation,
        lease,
        resource,
        command,
        page_digest=page.raw_digest,
        cursor_after=cursor_after,
        cycle_complete=cycle_complete,
        next_eligible_at=next_eligible_at,
        now=now,
    )
    if attempt.status == "complete":
        assert attempt.receipt is not None
        return AcquisitionCaptureResultV1(
            attempt=attempt,
            receipt=attempt.receipt,
            cursor=state.cursor(installation, resource),
        )
    if attempt.receipt is None:
        receipt = capture_raw_page_v3(command, page, objects=objects, broker=broker)
        if after_stage is not None:
            after_stage("custody_confirmed")
        attempt = state.record_custody(installation, lease, command, receipt, now=now)
    if after_stage is not None:
        after_stage("receipt_persisted")
    return state.advance_cursor(installation, lease, command.capture_id, now=now)


def _require_aware(value: datetime, label: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{label} must be timezone-aware")


def _installation_key(
    value: AcquisitionInstallationV1 | AcquisitionResourceV1 | AcquisitionLeaseV1,
) -> tuple[str, str, str]:
    return (value.tenant_id, value.source_instance_id, value.connector_installation_id)


def _resource_key(
    value: AcquisitionResourceV1,
) -> tuple[str, str, str, int, str, str]:
    return (
        *_installation_key(value),
        value.installation_generation,
        value.resource_id,
        value.lane.value,
    )


def _lease_key(value: AcquisitionLeaseV1) -> tuple[str, str, str, int, str, str]:
    return (
        *_installation_key(value),
        value.installation_generation,
        value.resource_id,
        value.lane.value,
    )


def _validate_lease_request(owner_id: str, now: datetime, ttl: timedelta) -> None:
    _require_aware(now, "lease clock")
    if not owner_id.strip():
        raise ValueError("lease owner cannot be blank")
    if ttl <= timedelta(0) or ttl > timedelta(hours=1):
        raise ValueError("lease TTL must be positive and no greater than one hour")


def _validate_operator(operator_id: str, reason: str, now: datetime) -> None:
    _require_aware(now, "operator clock")
    if not operator_id.strip() or not reason.strip():
        raise ValueError("operator and reason cannot be blank")


def _validate_command(
    installation: AcquisitionInstallationV1,
    lease: AcquisitionLeaseV1,
    resource: AcquisitionResourceV1,
    command: RawCaptureCommandV1 | RawCaptureCommandV2 | RawCaptureCommandV3,
) -> None:
    _validate_command_authority(installation, command)
    _validate_authority(installation, lease)
    _validate_authority(installation, resource)
    if _resource_key(resource) != _lease_key(lease):
        raise AcquisitionStateConflict("capture resource does not match lease")
    if isinstance(command, (RawCaptureCommandV2, RawCaptureCommandV3)) and (
        command.resource_id != resource.resource_id
    ):
        raise AcquisitionStateConflict("capture command resource identity does not match lease")
    if command.stream_name != f"fyralis.v1.raw.{installation.source_type}":
        raise AcquisitionStateConflict("capture stream does not match source type")


def _validate_command_authority(
    installation: AcquisitionInstallationV1,
    command: RawCaptureCommandV1 | RawCaptureCommandV2 | RawCaptureCommandV3,
) -> None:
    authority = (
        command.tenant_id,
        command.source_instance_id,
        command.connector_installation_id,
        command.installation_generation,
    )
    expected = (
        installation.tenant_id,
        installation.source_instance_id,
        installation.connector_installation_id,
        installation.installation_generation,
    )
    if authority != expected:
        raise AcquisitionStateConflict("capture command authority does not match installation")


def _validate_authority(
    installation: AcquisitionInstallationV1,
    value: AcquisitionResourceV1 | AcquisitionLeaseV1,
) -> None:
    expected = (
        installation.tenant_id,
        installation.source_instance_id,
        installation.connector_installation_id,
        installation.installation_generation,
    )
    actual = (
        value.tenant_id,
        value.source_instance_id,
        value.connector_installation_id,
        value.installation_generation,
    )
    if actual != expected:
        raise AcquisitionStateConflict("resource or lease authority does not match installation")


def _validate_receipt(
    command: RawCaptureCommandV1 | RawCaptureCommandV2 | RawCaptureCommandV3,
    receipt: RawCustodyReceiptV1 | RawCustodyReceiptV2 | RawCustodyReceiptV3,
) -> None:
    fields = (
        "tenant_id",
        "source_instance_id",
        "connector_installation_id",
        "installation_generation",
        "capture_id",
        "ingress_kind",
        "stream_name",
    )
    if any(getattr(command, field) != getattr(receipt, field) for field in fields):
        raise AcquisitionStateConflict("custody receipt does not match capture command")
    if isinstance(command, RawCaptureCommandV3):
        if not isinstance(receipt, RawCustodyReceiptV3) or (
            command.resource_kind,
            command.resource_id,
            command.captured_at,
        ) != (receipt.resource_kind, receipt.resource_id, receipt.captured_at):
            raise AcquisitionStateConflict("custody receipt does not match capture resource")
    elif isinstance(command, RawCaptureCommandV2):
        if not isinstance(receipt, RawCustodyReceiptV2) or (
            command.resource_kind,
            command.resource_id,
        ) != (receipt.resource_kind, receipt.resource_id):
            raise AcquisitionStateConflict("custody receipt does not match capture resource")
    elif not isinstance(receipt, RawCustodyReceiptV1):
        raise AcquisitionStateConflict("custody receipt version does not match capture command")


def _lease_from_row(
    row: dict[str, Any], owner_id: str, token: str, fence: int, expires_at: datetime
) -> AcquisitionLeaseV1:
    return AcquisitionLeaseV1(
        tenant_id=TenantId(str(row["tenant_id"])),
        source_instance_id=SourceInstanceId(str(row["source_instance_id"])),
        connector_installation_id=str(row["connector_installation_id"]),
        installation_generation=int(row["installation_generation"]),
        resource_id=str(row["resource_id"]),
        lane=AcquisitionLaneV1(str(row["lane"])),
        owner_id=owner_id,
        lease_token=SecretStr(token),
        fencing_token=fence,
        expires_at=expires_at,
    )


def _resource_from_row(row: dict[str, Any]) -> AcquisitionResourceV1:
    return AcquisitionResourceV1(
        tenant_id=TenantId(str(row["tenant_id"])),
        source_instance_id=SourceInstanceId(str(row["source_instance_id"])),
        connector_installation_id=str(row["connector_installation_id"]),
        installation_generation=int(row["installation_generation"]),
        resource_id=str(row["resource_id"]),
        lane=AcquisitionLaneV1(str(row["lane"])),
        range_start=row["range_start"],
        range_end=row["range_end"],
        enabled=bool(row["enabled"]),
    )


def _cursor_from_row(row: dict[str, Any]) -> AcquisitionCursorV1:
    return AcquisitionCursorV1(
        tenant_id=TenantId(str(row["tenant_id"])),
        source_instance_id=SourceInstanceId(str(row["source_instance_id"])),
        connector_installation_id=str(row["connector_installation_id"]),
        installation_generation=int(row["installation_generation"]),
        resource_id=str(row["resource_id"]),
        lane=AcquisitionLaneV1(str(row["lane"])),
        cursor_value=row["cursor_value"],
        cursor_version=int(row["cursor_version"]),
        cycle_complete=bool(row["cycle_complete"]),
        next_eligible_at=row["next_eligible_at"],
    )


def _attempt_from_row(row: dict[str, Any]) -> AcquisitionCaptureAttemptV1:
    receipt_payload = row["receipt_payload"]
    receipt: RawCustodyReceiptV1 | RawCustodyReceiptV2 | RawCustodyReceiptV3 | None = None
    if receipt_payload is not None:
        version = receipt_payload.get("schema_version")
        if version == "raw-custody-receipt-v3":
            receipt = RawCustodyReceiptV3.model_validate_json(
                json.dumps(receipt_payload, sort_keys=True, separators=(",", ":")), strict=True
            )
        elif version == "raw-custody-receipt-v2":
            receipt = RawCustodyReceiptV2.model_validate(receipt_payload, strict=True)
        else:
            receipt = RawCustodyReceiptV1.model_validate(receipt_payload, strict=True)
    return AcquisitionCaptureAttemptV1(
        tenant_id=TenantId(str(row["tenant_id"])),
        source_instance_id=SourceInstanceId(str(row["source_instance_id"])),
        connector_installation_id=str(row["connector_installation_id"]),
        installation_generation=int(row["installation_generation"]),
        resource_id=str(row["resource_id"]),
        lane=AcquisitionLaneV1(str(row["lane"])),
        capture_id=str(row["capture_id"]),
        page_digest=str(row["page_digest"]),
        cursor_before=row["cursor_before"],
        cursor_after=row["cursor_after"],
        cursor_version_before=int(row["cursor_version_before"]),
        cycle_complete=bool(row["cycle_complete"]),
        next_eligible_at=row["next_eligible_at"],
        command_digest=str(row["command_digest"]),
        status=cast(Literal["prepared", "custody_recorded", "complete"], str(row["status"])),
        receipt=receipt,
        provider_condition=cast(
            Literal["sap_session_cleanup_required"] | None, row["provider_condition"]
        ),
    )


def _capture_command_from_row(
    row: dict[str, Any],
) -> RawCaptureCommandV1 | RawCaptureCommandV2 | RawCaptureCommandV3:
    payload = row["command_payload"]
    if not isinstance(payload, dict):
        raise AcquisitionStateConflict("capture command payload is malformed")
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    try:
        if "captured_at" in payload:
            return RawCaptureCommandV3.model_validate_json(encoded, strict=True)
        if "resource_kind" in payload:
            return RawCaptureCommandV2.model_validate_json(encoded, strict=True)
        return RawCaptureCommandV1.model_validate_json(encoded, strict=True)
    except ValueError as error:
        raise AcquisitionStateConflict("capture command payload is invalid") from error


def _operator_event_from_row(row: dict[str, Any]) -> AcquisitionOperatorEventV1:
    lane = row["lane"]
    return AcquisitionOperatorEventV1(
        event_id=int(row["event_id"]),
        event_kind=cast(Literal["pause", "resume", "cursor_reset"], str(row["event_kind"])),
        operator_id=str(row["operator_id"]),
        reason=str(row["reason"]),
        resource_id=row["resource_id"],
        lane=AcquisitionLaneV1(str(lane)) if lane is not None else None,
        occurred_at=row["occurred_at"],
    )
