"""Disabled, provider-free lifecycle supervisor for admitted Go analyzer sessions.

This module does not acquire snapshots, launch deployed workers, or compose a runtime. It owns at
most one injected local session and preserves the navigation core's authority checks.
"""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from fyralis.code_index.go_definition_navigation import (
    GoDefinitionLocationV1,
    GoDefinitionNavigationServiceV1,
    GoDefinitionQueryV1,
    GoDefinitionSessionV1,
    GoDefinitionSnapshotAdmissionV1,
    GoDefinitionSnapshotIdentityV1,
    go_definition_session_cache_key_v1,
    validate_go_definition_authority_v1,
    validate_go_definition_generation_v1,
    validate_go_definition_snapshot_admission_v1,
)
from fyralis.code_index.types import CodeIndexAuthorityV1, CodeIndexGenerationIdentityV1

GO_DEFINITION_MAX_RESIDENT_WORKSPACES_V1 = 1
GO_DEFINITION_SESSION_IDLE_SECONDS_V1 = 300.0


class ManagedGoDefinitionSessionV1(GoDefinitionSessionV1, Protocol):
    def close(self) -> None: ...


class GoDefinitionSessionCapacityError(RuntimeError):
    """The single resident workspace is still serving another immutable snapshot."""


@dataclass
class _ResidentSession:
    identity: CodeIndexGenerationIdentityV1
    snapshot: GoDefinitionSnapshotIdentityV1
    session: ManagedGoDefinitionSessionV1
    service: GoDefinitionNavigationServiceV1
    leases: int
    last_used: float
    retire_when_idle: bool = False


class GoDefinitionSessionSupervisorV1:
    """Own one exact-snapshot session with bounded reuse and fail-closed retirement."""

    def __init__(
        self,
        *,
        authority_reader: Callable[[CodeIndexGenerationIdentityV1], CodeIndexAuthorityV1],
        admission_reader: Callable[
            [CodeIndexGenerationIdentityV1], GoDefinitionSnapshotAdmissionV1
        ],
        session_factory: Callable[
            [GoDefinitionSnapshotIdentityV1, str], ManagedGoDefinitionSessionV1
        ],
        monotonic_clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._authority_reader = authority_reader
        self._admission_reader = admission_reader
        self._session_factory = session_factory
        self._clock = monotonic_clock
        self._lock = threading.RLock()
        self._resident: _ResidentSession | None = None
        self._closed = False

    @property
    def resident_session_count(self) -> int:
        with self._lock:
            return int(self._resident is not None)

    def navigate(
        self,
        *,
        identity: CodeIndexGenerationIdentityV1,
        query: GoDefinitionQueryV1,
    ) -> GoDefinitionLocationV1 | None:
        identity = validate_go_definition_generation_v1(identity)
        with self._lock:
            if self._closed:
                raise RuntimeError("Go definition session supervisor is closed")
            snapshot = self._validate_current_access(identity)
            resident = self._lease_or_create(identity, snapshot)

        failure: BaseException | None = None
        try:
            result = resident.service.navigate(identity=identity, query=query)
            with self._lock:
                if self._closed:
                    raise RuntimeError("Go definition session supervisor is closed")
                self._validate_current_access(identity, expected=snapshot)
            return result
        except BaseException as error:
            failure = error
            raise
        finally:
            self._release(resident, failure=failure)

    def reap_idle(self) -> int:
        with self._lock:
            resident = self._resident
            if resident is None or resident.leases:
                return 0
            if self._clock() - resident.last_used < GO_DEFINITION_SESSION_IDLE_SECONDS_V1:
                return 0
            self._close_resident(resident)
            return 1

    def reconcile_authority(self) -> int:
        """Retire a resident session whose source authority or admission is no longer current."""

        with self._lock:
            resident = self._resident
            if resident is None:
                return 0
            try:
                self._validate_current_access(resident.identity, expected=resident.snapshot)
            except Exception:
                resident.retire_when_idle = True
            if resident.retire_when_idle and not resident.leases:
                self._close_resident(resident)
                return 1
            return 0

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            resident = self._resident
            if resident is None:
                return
            resident.retire_when_idle = True
            if not resident.leases:
                self._close_resident(resident)

    def _validate_current_access(
        self,
        identity: CodeIndexGenerationIdentityV1,
        *,
        expected: GoDefinitionSnapshotIdentityV1 | None = None,
    ) -> GoDefinitionSnapshotIdentityV1:
        validate_go_definition_authority_v1(identity, self._authority_reader(identity))
        return validate_go_definition_snapshot_admission_v1(
            identity,
            self._admission_reader(identity),
            expected=expected,
        )

    def _lease_or_create(
        self,
        identity: CodeIndexGenerationIdentityV1,
        snapshot: GoDefinitionSnapshotIdentityV1,
    ) -> _ResidentSession:
        resident = self._resident
        if (
            resident is not None
            and resident.identity == identity
            and resident.snapshot == snapshot
            and not resident.retire_when_idle
        ):
            resident.leases += 1
            return resident
        if resident is not None:
            if resident.leases:
                raise GoDefinitionSessionCapacityError(
                    "resident workspace is busy with a different immutable snapshot"
                )
            self._close_resident(resident)

        cache_key = go_definition_session_cache_key_v1(snapshot)
        session = self._session_factory(snapshot, cache_key)
        close = getattr(session, "close", None)
        if not callable(close):
            raise TypeError("managed Go definition session must provide close()")
        if session.cache_key_sha256 != cache_key:
            close()
            raise ValueError("language-server session cache identity does not match generation")
        service = GoDefinitionNavigationServiceV1(
            session=session,
            authority_reader=lambda: self._authority_reader(identity),
            admission_reader=lambda: self._admission_reader(identity),
        )
        resident = _ResidentSession(
            identity=identity,
            snapshot=snapshot,
            session=session,
            service=service,
            leases=1,
            last_used=self._clock(),
        )
        self._resident = resident
        return resident

    def _release(self, resident: _ResidentSession, *, failure: BaseException | None) -> None:
        with self._lock:
            resident.leases -= 1
            resident.last_used = self._clock()
            if isinstance(failure, (PermissionError, RuntimeError, TimeoutError)):
                resident.retire_when_idle = True
            try:
                self._validate_current_access(resident.identity, expected=resident.snapshot)
            except Exception:
                resident.retire_when_idle = True
            if resident.session.cache_key_sha256 != go_definition_session_cache_key_v1(
                resident.snapshot
            ):
                resident.retire_when_idle = True
            if resident.retire_when_idle and not resident.leases and self._resident is resident:
                self._close_resident(resident)

    def _close_resident(self, resident: _ResidentSession) -> None:
        if self._resident is resident:
            self._resident = None
        resident.session.close()
