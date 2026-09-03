import hashlib
import json
import secrets
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta

from pydantic import ValidationError

from fyralis.connectors.jira.errors import JiraCheckpointConflict
from fyralis.connectors.jira.types import (
    JiraCheckpointV1,
    JiraInstallationConfigV1,
    JiraLeaseV1,
    JiraSearchPageV1,
    JiraSyntheticCaptureAcknowledgementV1,
)
from fyralis.connectors.runtime import RawCustodyReceiptV1


@dataclass
class _InstallationState:
    generation: int
    authority_digest: str
    checkpoint: JiraCheckpointV1
    lease: JiraLeaseV1 | None


class InMemoryJiraAcquisitionState:
    """Process-local PR 2A test state. This is deliberately not durable custody."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._states: dict[tuple[str, str, str], _InstallationState] = {}

    @staticmethod
    def _key(configuration: JiraInstallationConfigV1) -> tuple[str, str, str]:
        return (
            configuration.tenant_id,
            configuration.source_instance_id,
            configuration.connector_installation_id,
        )

    @staticmethod
    def _authority_digest(configuration: JiraInstallationConfigV1) -> str:
        payload = configuration.model_dump(mode="json")
        del payload["enabled"]
        canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()

    def activate_installation(self, configuration: JiraInstallationConfigV1) -> None:
        key = self._key(configuration)
        authority_digest = self._authority_digest(configuration)
        with self._lock:
            current = self._states.get(key)
            if current is not None and configuration.installation_generation < current.generation:
                raise JiraCheckpointConflict("installation generation cannot move backward")
            if current is None:
                checkpoint = JiraCheckpointV1(
                    installation_generation=configuration.installation_generation,
                    next_page_token=None,
                    page_ordinal=0,
                    cycle_complete=False,
                    last_page_digest=None,
                )
                self._states[key] = _InstallationState(
                    generation=configuration.installation_generation,
                    authority_digest=authority_digest,
                    checkpoint=checkpoint,
                    lease=None,
                )
            elif configuration.installation_generation > current.generation:
                current.generation = configuration.installation_generation
                current.authority_digest = authority_digest
                current.checkpoint = current.checkpoint.model_copy(
                    update={"installation_generation": configuration.installation_generation}
                )
                current.lease = None
            elif current.authority_digest != authority_digest:
                raise JiraCheckpointConflict(
                    "installation authority configuration changed without a new generation"
                )

    def _current(self, configuration: JiraInstallationConfigV1) -> _InstallationState:
        current = self._states.get(self._key(configuration))
        if current is None:
            raise JiraCheckpointConflict("installation is not activated")
        if current.generation != configuration.installation_generation:
            raise JiraCheckpointConflict("installation generation is stale")
        if current.authority_digest != self._authority_digest(configuration):
            raise JiraCheckpointConflict(
                "installation authority configuration changed without a new generation"
            )
        return current

    def checkpoint(self, configuration: JiraInstallationConfigV1) -> JiraCheckpointV1:
        with self._lock:
            return self._current(configuration).checkpoint

    def acquire_lease(
        self,
        configuration: JiraInstallationConfigV1,
        *,
        owner_id: str,
        now: datetime,
        ttl: timedelta,
    ) -> JiraLeaseV1:
        if now.tzinfo is None:
            raise ValueError("lease clock must be timezone-aware")
        if ttl <= timedelta(0) or ttl > timedelta(minutes=5):
            raise ValueError("lease TTL must be positive and at most five minutes")
        with self._lock:
            current = self._current(configuration)
            if current.lease is not None and current.lease.expires_at > now:
                raise JiraCheckpointConflict("installation is already owned")
            lease = JiraLeaseV1(
                owner_id=owner_id,
                token=secrets.token_hex(16),
                installation_generation=configuration.installation_generation,
                expires_at=now + ttl,
            )
            current.lease = lease
            return lease

    def assert_lease(
        self,
        configuration: JiraInstallationConfigV1,
        *,
        lease: JiraLeaseV1,
        now: datetime,
    ) -> JiraCheckpointV1:
        with self._lock:
            current = self._current(configuration)
            self._assert_current_lease(current, lease=lease, now=now)
            return current.checkpoint

    def commit_synthetic_capture(
        self,
        configuration: JiraInstallationConfigV1,
        *,
        lease: JiraLeaseV1,
        page: JiraSearchPageV1,
        acknowledgement: JiraSyntheticCaptureAcknowledgementV1,
        now: datetime,
    ) -> JiraCheckpointV1:
        with self._lock:
            current = self._current(configuration)
            if acknowledgement.page_digest != page.raw_digest:
                raise JiraCheckpointConflict("synthetic capture digest does not match page")
            return self._commit_captured_page(
                current,
                lease=lease,
                page=page,
                acknowledged_digest=acknowledgement.page_digest,
                now=now,
            )

    def commit_raw_custody(
        self,
        configuration: JiraInstallationConfigV1,
        *,
        lease: JiraLeaseV1,
        page: JiraSearchPageV1,
        receipt: RawCustodyReceiptV1,
        now: datetime,
    ) -> JiraCheckpointV1:
        if hashlib.sha256(page.raw_response).hexdigest() != page.raw_digest:
            raise JiraCheckpointConflict("acquired page digest does not match bytes")
        try:
            verified = RawCustodyReceiptV1.model_validate(
                receipt.model_dump(mode="python"), strict=True
            )
        except ValidationError as error:
            raise JiraCheckpointConflict("raw custody receipt is invalid") from error
        expected = (
            configuration.tenant_id,
            configuration.source_instance_id,
            configuration.connector_installation_id,
            configuration.installation_generation,
            page.raw_digest,
        )
        actual = (
            verified.tenant_id,
            verified.source_instance_id,
            verified.connector_installation_id,
            verified.installation_generation,
            verified.page_digest,
        )
        if actual != expected:
            raise JiraCheckpointConflict("raw custody receipt does not match acquisition authority")
        with self._lock:
            current = self._current(configuration)
            return self._commit_captured_page(
                current,
                lease=lease,
                page=page,
                acknowledged_digest=verified.page_digest,
                now=now,
            )

    def _commit_captured_page(
        self,
        current: _InstallationState,
        *,
        lease: JiraLeaseV1,
        page: JiraSearchPageV1,
        acknowledged_digest: str,
        now: datetime,
    ) -> JiraCheckpointV1:
        self._assert_current_lease(current, lease=lease, now=now)
        checkpoint = current.checkpoint
        if page.installation_generation != current.generation:
            raise JiraCheckpointConflict("page installation generation is stale")
        if (
            checkpoint.last_page_digest == page.raw_digest
            and acknowledged_digest == page.raw_digest
        ):
            return checkpoint
        if page.request_cursor != checkpoint.next_page_token:
            raise JiraCheckpointConflict("page request cursor does not match checkpoint")
        updated = JiraCheckpointV1(
            installation_generation=current.generation,
            next_page_token=page.next_page_token,
            page_ordinal=checkpoint.page_ordinal + 1,
            cycle_complete=page.is_last,
            last_page_digest=page.raw_digest,
        )
        current.checkpoint = updated
        return updated

    @staticmethod
    def _assert_current_lease(
        current: _InstallationState, *, lease: JiraLeaseV1, now: datetime
    ) -> None:
        if lease.installation_generation != current.generation:
            raise JiraCheckpointConflict("lease installation generation is stale")
        if current.lease is None or current.lease.token != lease.token:
            raise JiraCheckpointConflict("lease is not current")
        if lease.expires_at <= now:
            raise JiraCheckpointConflict("lease is expired")
