from __future__ import annotations

import base64
import binascii
import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol

from pydantic import ValidationError

from fyralis.connectors.runtime import (
    AcquisitionCaptureAttemptV1,
    AcquisitionCaptureResultV1,
    AcquisitionInstallationV1,
    AcquisitionLaneV1,
    AcquisitionLeaseV1,
    AcquisitionResourceV1,
    AcquisitionStateConflict,
    PostgresAcquisitionState,
    RawBroker,
    RawCaptureCommandV3,
    RawObjectStore,
)

from .client import TelegramAcquisitionClientV1
from .custody import (
    capture_telegram_history_page_v1,
    capture_telegram_update_batch_v1,
    telegram_raw_page_bundle_v1,
)
from .errors import TelegramAcquisitionError
from .lifecycle import telegram_acquisition_installation_v1
from .types import (
    TelegramInstallationConfigV1,
    TelegramProcessMethodV1,
    TelegramRawPageResponseV1,
    TelegramRawResourcePageV1,
    telegram_authority_digest_v1,
)


class TelegramRawCustody(RawObjectStore, Protocol):
    def read(self, key: str) -> bytes: ...


def telegram_live_resources_v1(
    configuration: TelegramInstallationConfigV1,
) -> tuple[AcquisitionResourceV1, ...]:
    current = TelegramInstallationConfigV1.model_validate(
        configuration.model_dump(mode="python"), strict=True
    )
    authority = telegram_acquisition_installation_v1(current)
    resources = [_resource(authority, _updates_resource_id(current))]
    resources.extend(
        _resource(authority, _history_resource_id(current, item.chat_id))
        for item in current.selected_dialogs
    )
    return tuple(sorted(resources, key=lambda item: item.resource_id))


@dataclass
class TelegramGovernedAcquisitionWorker:
    """Custody-first one-account acquisition; downstream lifecycle owns semantic ordering."""

    state: PostgresAcquisitionState
    installation: AcquisitionInstallationV1
    configuration: TelegramInstallationConfigV1
    client: TelegramAcquisitionClientV1
    current_configuration: Callable[[], TelegramInstallationConfigV1]
    objects: TelegramRawCustody
    broker: RawBroker
    owner_id: str
    lease_ttl: timedelta = timedelta(minutes=5)
    update_poll_interval: timedelta = timedelta(seconds=5)
    history_poll_interval: timedelta = timedelta(minutes=15)
    after_stage: Callable[[str], None] | None = None

    def process_one(self, *, now: datetime) -> AcquisitionCaptureResultV1 | None:
        self._assert_runtime(now)
        lease = self._acquire_live_first(now)
        if lease is None:
            return None
        try:
            resource = self.state.resource_for_lease(self.installation, lease, now=now)
            cursor = self.state.cursor(self.installation, resource)
            capture_id = _capture_id(
                resource.resource_id, cursor.cursor_value, cursor.cursor_version
            )
            existing = self._capture_attempt(capture_id)
            resumed = self._resume_page(existing, resource)
            page = self._fetch(resource, cursor.cursor_value) if resumed is None else resumed
            bundle = telegram_raw_page_bundle_v1(self.configuration, page)
            if existing is None:
                command = _command(
                    self.installation, resource.resource_id, capture_id, page, captured_at=now
                )
            else:
                prepared = self.state.capture_command(self.installation, capture_id)
                if not isinstance(prepared, RawCaptureCommandV3):
                    raise TelegramAcquisitionError(
                        "prepared Telegram capture does not use V3 custody"
                    )
                command = prepared
            next_eligible = (
                existing.next_eligible_at
                if existing is not None
                else _next_eligible(
                    page,
                    now=now,
                    update_poll_interval=self.update_poll_interval,
                    history_poll_interval=self.history_poll_interval,
                )
            )
            attempt = self.state.prepare_capture(
                self.installation,
                lease,
                resource,
                command,
                page_digest=hashlib.sha256(bundle).hexdigest(),
                cursor_after=page.next_cursor,
                cycle_complete=page.complete,
                next_eligible_at=next_eligible,
                now=now,
            )
            if attempt.receipt is None:
                if self.after_stage is not None:
                    self.after_stage("capture_prepared")
                if page.method is TelegramProcessMethodV1.UPDATE_BATCH:
                    receipt = capture_telegram_update_batch_v1(
                        self.configuration,
                        page,
                        current_configuration=self.current_configuration,
                        objects=self.objects,
                        broker=self.broker,
                        captured_at=command.captured_at,
                        capture_id=capture_id,
                    )
                else:
                    receipt = capture_telegram_history_page_v1(
                        self.configuration,
                        page,
                        current_configuration=self.current_configuration,
                        objects=self.objects,
                        broker=self.broker,
                        captured_at=command.captured_at,
                        capture_id=capture_id,
                    )
                self.state.record_custody(
                    self.installation,
                    lease,
                    command,
                    receipt,
                    now=now,
                )
            if self.after_stage is not None:
                self.after_stage("custody_recorded")
            return self.state.advance_cursor(
                self.installation,
                lease,
                capture_id,
                now=now,
            )
        finally:
            self.state.release_lease(self.installation, lease, now=now)

    def _acquire_live_first(self, now: datetime) -> AcquisitionLeaseV1 | None:
        updates = _updates_resource_id(self.configuration)
        try:
            return self.state.acquire_next_lease(
                self.installation,
                owner_id=self.owner_id,
                now=now,
                ttl=self.lease_ttl,
                resource_id=updates,
            )
        except AcquisitionStateConflict as error:
            if str(error) != "no acquisition resource is currently eligible":
                raise
        try:
            return self.state.acquire_next_lease(
                self.installation,
                owner_id=self.owner_id,
                now=now,
                ttl=self.lease_ttl,
            )
        except AcquisitionStateConflict as error:
            if str(error) == "no acquisition resource is currently eligible":
                return None
            raise

    def _fetch(
        self, resource: AcquisitionResourceV1, cursor: str | None
    ) -> TelegramRawResourcePageV1:
        self._assert_current()
        if resource.resource_id == _updates_resource_id(self.configuration):
            page = self.client.fetch_update_batch(cursor=cursor)
        else:
            page = self.client.fetch_history_page(
                _history_chat_id(self.configuration, resource.resource_id),
                cursor=cursor,
            )
        self._assert_current()
        return page

    def _capture_attempt(self, capture_id: str) -> AcquisitionCaptureAttemptV1 | None:
        try:
            return self.state.capture_attempt(self.installation, capture_id)
        except AcquisitionStateConflict as error:
            if str(error) == "capture attempt is not prepared":
                return None
            raise

    def _resume_page(
        self,
        attempt: AcquisitionCaptureAttemptV1 | None,
        resource: AcquisitionResourceV1,
    ) -> TelegramRawResourcePageV1 | None:
        if attempt is None or attempt.receipt is None:
            return None
        bundle = self.objects.read(attempt.receipt.object_receipt.object_key)
        if (
            hashlib.sha256(bundle).hexdigest() != attempt.page_digest
            or len(bundle) != attempt.receipt.object_receipt.content_length
        ):
            raise TelegramAcquisitionError(
                "durable Telegram raw custody failed integrity verification"
            )
        page = _replay_page(bundle, self.configuration)
        expected_method = (
            TelegramProcessMethodV1.UPDATE_BATCH
            if resource.resource_id == _updates_resource_id(self.configuration)
            else TelegramProcessMethodV1.HISTORY_PAGE
        )
        if page.method is not expected_method:
            raise TelegramAcquisitionError("durable Telegram resource kind changed")
        if (
            expected_method is TelegramProcessMethodV1.HISTORY_PAGE
            and page.chat_id != _history_chat_id(self.configuration, resource.resource_id)
        ):
            raise TelegramAcquisitionError("durable Telegram history identity changed")
        return page

    def _assert_runtime(self, now: datetime) -> None:
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("Telegram acquisition clock must be timezone-aware")
        if (
            self.lease_ttl <= timedelta(0)
            or self.update_poll_interval <= timedelta(0)
            or self.history_poll_interval <= timedelta(0)
        ):
            raise ValueError("Telegram acquisition intervals must be positive")
        if telegram_acquisition_installation_v1(self.configuration) != self.installation:
            raise TelegramAcquisitionError("Telegram worker installation authority differs")
        self._assert_current()

    def _assert_current(self) -> None:
        if self.current_configuration() != self.configuration:
            raise TelegramAcquisitionError("Telegram installation authority changed during work")


def _resource(installation: AcquisitionInstallationV1, resource_id: str) -> AcquisitionResourceV1:
    return AcquisitionResourceV1(
        tenant_id=installation.tenant_id,
        source_instance_id=installation.source_instance_id,
        connector_installation_id=installation.connector_installation_id,
        installation_generation=installation.installation_generation,
        resource_id=resource_id,
        lane=AcquisitionLaneV1.LIVE,
    )


def _updates_resource_id(configuration: TelegramInstallationConfigV1) -> str:
    return f"account:{configuration.expected_account_user_id}:updates"


def _history_resource_id(configuration: TelegramInstallationConfigV1, chat_id: int) -> str:
    return f"account:{configuration.expected_account_user_id}:chat:{chat_id}:history"


def _history_chat_id(configuration: TelegramInstallationConfigV1, resource_id: str) -> int:
    prefix = f"account:{configuration.expected_account_user_id}:chat:"
    suffix = ":history"
    if not resource_id.startswith(prefix) or not resource_id.endswith(suffix):
        raise TelegramAcquisitionError("Telegram acquisition resource identity is invalid")
    try:
        chat_id = int(resource_id[len(prefix) : -len(suffix)])
    except ValueError as error:
        raise TelegramAcquisitionError(
            "Telegram acquisition resource identity is invalid"
        ) from error
    if chat_id not in {item.chat_id for item in configuration.selected_dialogs}:
        raise TelegramAcquisitionError("Telegram acquisition resource is not selected")
    return chat_id


def _capture_id(resource_id: str, cursor: str | None, version: int) -> str:
    return hashlib.sha256(
        json.dumps(
            [resource_id, cursor, version],
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()[:32]


def _next_eligible(
    page: TelegramRawResourcePageV1,
    *,
    now: datetime,
    update_poll_interval: timedelta,
    history_poll_interval: timedelta,
) -> datetime:
    if page.method is TelegramProcessMethodV1.UPDATE_BATCH:
        return now + update_poll_interval
    if not page.complete:
        return now
    return now + history_poll_interval


def _command(
    installation: AcquisitionInstallationV1,
    resource_id: str,
    capture_id: str,
    page: TelegramRawResourcePageV1,
    *,
    captured_at: datetime,
) -> RawCaptureCommandV3:
    return RawCaptureCommandV3(
        tenant_id=installation.tenant_id,
        source_instance_id=installation.source_instance_id,
        connector_installation_id=installation.connector_installation_id,
        installation_generation=installation.installation_generation,
        capture_id=capture_id,
        captured_at=captured_at,
        ingress_kind="telegram_process",
        resource_kind=(
            "telegram_update_batch"
            if page.method is TelegramProcessMethodV1.UPDATE_BATCH
            else "telegram_history_page"
        ),
        resource_id=resource_id,
        stream_name="fyralis.v1.raw.telegram",
    )


def _replay_page(
    bundle: bytes, configuration: TelegramInstallationConfigV1
) -> TelegramRawResourcePageV1:
    try:
        outer = _closed_json_object(bundle)
        if (
            type(outer) is not dict
            or set(outer)
            != {
                "account_user_id",
                "authority_digest",
                "chat_id",
                "complete",
                "custody_kind",
                "installation_generation",
                "next_cursor",
                "process_response_base64",
                "process_response_sha256",
                "request_cursor",
                "schema_version",
            }
            or outer.get("schema_version") != "telegram-raw-page-v1"
        ):
            raise ValueError("invalid Telegram raw bundle")
        process_raw = base64.b64decode(str(outer["process_response_base64"]), validate=True)
        if hashlib.sha256(process_raw).hexdigest() != outer["process_response_sha256"]:
            raise ValueError("Telegram process response digest changed")
        response = TelegramRawPageResponseV1.model_validate_json(process_raw, strict=True)
        page = response.to_page(
            installation_generation=configuration.installation_generation,
            raw_response=process_raw,
        )
    except (
        KeyError,
        ValueError,
        TypeError,
        ValidationError,
        json.JSONDecodeError,
        binascii.Error,
    ) as error:
        raise TelegramAcquisitionError("durable Telegram raw bundle is malformed") from error
    if (
        outer.get("authority_digest") != telegram_authority_digest_v1(configuration)
        or outer.get("account_user_id") != configuration.expected_account_user_id
        or outer.get("installation_generation") != configuration.installation_generation
        or outer.get("request_cursor") != page.request_cursor
        or outer.get("next_cursor") != page.next_cursor
        or outer.get("complete") != page.complete
        or outer.get("chat_id") != page.chat_id
        or outer.get("custody_kind")
        != ("updates" if page.method is TelegramProcessMethodV1.UPDATE_BATCH else "history")
        or (
            page.method is TelegramProcessMethodV1.UPDATE_BATCH
            and not set(page.chat_ids) <= {item.chat_id for item in configuration.selected_dialogs}
        )
    ):
        raise TelegramAcquisitionError("durable Telegram raw bundle authority changed")
    return page


def _closed_json_object(raw: bytes) -> dict[str, object]:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        value: dict[str, object] = {}
        for key, item in pairs:
            if key in value:
                raise ValueError("duplicate Telegram raw bundle field")
            value[key] = item
        return value

    value = json.loads(raw, object_pairs_hook=reject_duplicates)
    if type(value) is not dict:
        raise ValueError("Telegram raw bundle must be an object")
    return value
