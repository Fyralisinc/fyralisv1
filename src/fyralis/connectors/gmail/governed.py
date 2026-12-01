from __future__ import annotations

import base64
import binascii
import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal, Protocol
from urllib.parse import quote, unquote

from pydantic import ValidationError, model_validator

from fyralis.connectors.runtime import (
    AcquisitionCaptureResultV1,
    AcquisitionInstallationV1,
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    AcquisitionStateConflict,
    PostgresAcquisitionState,
    RawBroker,
    RawCaptureCommandV2,
    RawObjectStore,
    capture_raw_page_v2,
)
from fyralis.foundation import Contract

from .client import GmailReadOnlyClientV1
from .custody import capture_gmail_message_v1
from .errors import GmailAcquisitionError, GmailHistoryExpired
from .lifecycle import (
    GmailMailboxMutationV1,
    PostgresGmailMailboxState,
    classify_gmail_history_page_v1,
)
from .types import (
    GmailHistoryPageV1,
    GmailInstallationConfigV1,
    GmailMessagePageV1,
    gmail_authority_digest_v1,
)


class GmailRawCustody(RawObjectStore, Protocol):
    def read(self, key: str) -> bytes: ...


class GmailMailboxCycleItemV1(Contract):
    mailbox_address: str
    status: Literal["processed", "idle", "failed"]
    cursor_version: int | None = None
    error_kind: Literal["GmailAcquisitionError"] | None = None

    @model_validator(mode="after")
    def status_matches_details(self) -> GmailMailboxCycleItemV1:
        if self.status == "processed" and (
            self.cursor_version is None or self.error_kind is not None
        ):
            raise ValueError("processed Gmail mailbox cycle item requires a cursor")
        if self.status == "idle" and (
            self.cursor_version is not None or self.error_kind is not None
        ):
            raise ValueError("idle Gmail mailbox cycle item cannot carry work details")
        if self.status == "failed" and (self.cursor_version is not None or self.error_kind is None):
            raise ValueError("failed Gmail mailbox cycle item requires a typed error")
        return self


class GmailMailboxCycleReceiptV1(Contract):
    observed_at: datetime
    items: tuple[GmailMailboxCycleItemV1, ...]
    processed: int
    idle: int
    failed: int

    @model_validator(mode="after")
    def counts_match_items(self) -> GmailMailboxCycleReceiptV1:
        if self.observed_at.tzinfo is None or self.observed_at.utcoffset() is None:
            raise ValueError("Gmail mailbox cycle receipt clock must be timezone-aware")
        if (
            self.processed != sum(item.status == "processed" for item in self.items)
            or self.idle != sum(item.status == "idle" for item in self.items)
            or self.failed != sum(item.status == "failed" for item in self.items)
            or tuple(sorted(self.items, key=lambda item: item.mailbox_address)) != self.items
        ):
            raise ValueError("Gmail mailbox cycle receipt summary does not match items")
        return self


def process_gmail_mailbox_cycle_v1(
    workers: tuple[GmailGovernedAcquisitionWorker, ...],
    *,
    now: datetime,
    max_mailboxes: int,
) -> GmailMailboxCycleReceiptV1:
    """Give each supplied subject-bound mailbox one turn and isolate typed source failures."""

    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("Gmail mailbox cycle clock must be timezone-aware")
    if type(max_mailboxes) is not int or not 1 <= max_mailboxes <= 10_000:
        raise ValueError("Gmail mailbox cycle bound is invalid")
    if not workers or len(workers) > max_mailboxes:
        raise ValueError("Gmail mailbox cycle exceeds its explicit bound")
    mailboxes = [worker.client.credential_mailbox_address for worker in workers]
    if len(mailboxes) != len(set(mailboxes)):
        raise ValueError("Gmail mailbox cycle contains a duplicate credential subject")
    items: list[GmailMailboxCycleItemV1] = []
    for worker in workers:
        mailbox = worker.client.credential_mailbox_address
        try:
            result = worker.process_one(now=now)
        except GmailAcquisitionError:
            items.append(
                GmailMailboxCycleItemV1(
                    mailbox_address=mailbox,
                    status="failed",
                    error_kind="GmailAcquisitionError",
                )
            )
            continue
        items.append(
            GmailMailboxCycleItemV1(
                mailbox_address=mailbox,
                status="idle" if result is None else "processed",
                cursor_version=None if result is None else result.cursor.cursor_version,
            )
        )
    ordered = tuple(sorted(items, key=lambda item: item.mailbox_address))
    return GmailMailboxCycleReceiptV1(
        observed_at=now,
        items=ordered,
        processed=sum(item.status == "processed" for item in ordered),
        idle=sum(item.status == "idle" for item in ordered),
        failed=sum(item.status == "failed" for item in ordered),
    )


@dataclass(frozen=True)
class _SyncPosition:
    mode: Literal["full", "history"]
    start_history_id: str
    page_token: str | None


class _GmailDiscoveryPage:
    def __init__(
        self,
        page: GmailMessagePageV1 | GmailHistoryPageV1,
        configuration: GmailInstallationConfigV1,
        *,
        mailbox_address: str,
        position: _SyncPosition,
    ) -> None:
        self.installation_generation = configuration.installation_generation
        if type(page) is GmailMessagePageV1:
            kind = "messages"
        elif type(page) is GmailHistoryPageV1:
            kind = "history"
        else:
            raise TypeError("Gmail discovery custody requires an exact page contract")
        self.raw_response = _canonical_bytes(
            {
                "authority_sha256": gmail_authority_digest_v1(configuration),
                "installation_generation": configuration.installation_generation,
                "mailbox_address": mailbox_address,
                "page": page.model_dump(mode="json", exclude={"raw_response"}),
                "page_kind": kind,
                "page_token": position.page_token,
                "provider_response_base64": base64.b64encode(page.raw_response).decode(),
                "provider_response_sha256": hashlib.sha256(page.raw_response).hexdigest(),
                "schema_version": "gmail-discovery-page-v1",
                "start_history_id": position.start_history_id,
            }
        )
        self.raw_digest = hashlib.sha256(self.raw_response).hexdigest()


def gmail_mailbox_resource_v1(
    installation: AcquisitionInstallationV1, *, mailbox_address: str
) -> AcquisitionResourceV1:
    if installation.source_type != "gmail":
        raise ValueError("Gmail mailbox resource requires a Gmail installation")
    return AcquisitionResourceV1(
        tenant_id=installation.tenant_id,
        source_instance_id=installation.source_instance_id,
        connector_installation_id=installation.connector_installation_id,
        installation_generation=installation.installation_generation,
        resource_id=f"mailbox/{quote(mailbox_address, safe='')}",
        lane=AcquisitionLaneV1.LIVE,
    )


def gmail_mailbox_resources_v1(
    installation: AcquisitionInstallationV1,
    configuration: GmailInstallationConfigV1,
) -> tuple[AcquisitionResourceV1, ...]:
    _assert_installation(configuration, installation)
    return tuple(
        gmail_mailbox_resource_v1(installation, mailbox_address=item.email_address)
        for item in configuration.selected_mailboxes
    )


@dataclass
class GmailGovernedAcquisitionWorker:
    state: PostgresAcquisitionState
    mailbox_state: PostgresGmailMailboxState
    installation: AcquisitionInstallationV1
    configuration: GmailInstallationConfigV1
    client: GmailReadOnlyClientV1
    current_configuration: Callable[[], GmailInstallationConfigV1]
    objects: GmailRawCustody
    broker: RawBroker
    owner_id: str
    lease_ttl: timedelta = timedelta(minutes=5)
    live_poll_interval: timedelta = timedelta(minutes=5)
    failure_retry_interval: timedelta = timedelta(seconds=30)
    after_stage: Callable[[str], None] | None = None

    def process_one(self, *, now: datetime) -> AcquisitionCaptureResultV1 | None:
        self._assert_runtime(now)
        try:
            lease = self.state.acquire_next_lease(
                self.installation,
                owner_id=self.owner_id,
                now=now,
                ttl=self.lease_ttl,
                resource_id=(f"mailbox/{quote(self.client.credential_mailbox_address, safe='')}"),
            )
        except AcquisitionStateConflict as error:
            if str(error) == "no acquisition resource is currently eligible":
                return None
            raise
        try:
            resource = self.state.resource_for_lease(self.installation, lease, now=now)
            mailbox = _mailbox_from_resource(resource)
            cursor = self.state.cursor(self.installation, resource)
            if self.state.cycle_page_count(self.installation, resource) >= (
                self.configuration.limits.max_pages
            ):
                raise GmailAcquisitionError("Gmail sync page bound exhausted")
            capture_id = _capture_id(
                self.installation,
                resource,
                cursor.cursor_value,
                cursor.cursor_version,
            )
            resumed = self._resume_page(capture_id)
            if resumed is None:
                position, page = self._fetch_page(mailbox, cursor.cursor_value)
                next_eligible_at = _next_eligible(
                    page,
                    position,
                    now=now,
                    poll_interval=self.live_poll_interval,
                )
            else:
                position, page, next_eligible_at = resumed
            cursor_after, cycle_complete = _next_cursor(page, position)
            command = RawCaptureCommandV2(
                tenant_id=self.installation.tenant_id,
                source_instance_id=self.installation.source_instance_id,
                connector_installation_id=self.installation.connector_installation_id,
                installation_generation=self.installation.installation_generation,
                capture_id=capture_id,
                ingress_kind="gmail_poll",
                resource_kind="gmail_discovery_page",
                resource_id=resource.resource_id,
                stream_name="fyralis.v1.raw.gmail",
            )
            custody_page = _GmailDiscoveryPage(
                page,
                self.configuration,
                mailbox_address=mailbox,
                position=position,
            )
            attempt = self.state.prepare_capture(
                self.installation,
                lease,
                resource,
                command,
                page_digest=custody_page.raw_digest,
                cursor_after=cursor_after,
                cycle_complete=cycle_complete,
                next_eligible_at=next_eligible_at,
                now=now,
            )
            if attempt.receipt is None:
                receipt = capture_raw_page_v2(
                    command, custody_page, objects=self.objects, broker=self.broker
                )
                self.state.record_custody(self.installation, lease, command, receipt, now=now)
            if self.after_stage is not None:
                self.after_stage("discovery_custody_recorded")
            self._apply_page(mailbox, page, now=now)
            if self.after_stage is not None:
                self.after_stage("mutations_classified")
            self._assert_current_authority()
            return self.state.advance_cursor(self.installation, lease, command.capture_id, now=now)
        except GmailAcquisitionError:
            self.state.defer_leased_resource(
                self.installation,
                lease,
                next_eligible_at=now + self.failure_retry_interval,
                now=now,
            )
            raise
        finally:
            self.state.release_lease(self.installation, lease, now=now)

    def _fetch_page(
        self, mailbox: str, cursor_value: str | None
    ) -> tuple[_SyncPosition, GmailMessagePageV1 | GmailHistoryPageV1]:
        self._assert_current_authority()
        position = _decode_cursor(cursor_value)
        if position is None:
            profile = self.client.verify_mailbox(mailbox)
            position = _SyncPosition("full", profile.history_id, None)
        if position.mode == "full":
            page: GmailMessagePageV1 | GmailHistoryPageV1 = self.client.list_messages_page(
                mailbox, page_token=position.page_token
            )
        else:
            try:
                page = self.client.list_history_page(
                    mailbox,
                    start_history_id=position.start_history_id,
                    page_token=position.page_token,
                )
            except GmailHistoryExpired:
                profile = self.client.verify_mailbox(mailbox)
                position = _SyncPosition("full", profile.history_id, None)
                page = self.client.list_messages_page(mailbox)
        self._assert_current_authority()
        return position, page

    def _apply_page(
        self,
        mailbox: str,
        page: GmailMessagePageV1 | GmailHistoryPageV1,
        *,
        now: datetime,
    ) -> None:
        if isinstance(page, GmailMessagePageV1):
            hydration_basis: Literal["full_hydration", "history_hydration"] = "full_hydration"
            hydration_references = tuple(
                (item.message_id, item.thread_id) for item in page.messages
            )
            deletion_actions: tuple[tuple[str, str, str], ...] = ()
        else:
            hydration_basis = "history_hydration"
            actions = classify_gmail_history_page_v1(page)
            hydration_references = tuple(
                (item.message_id, item.thread_id) for item in actions if item.action == "hydrate"
            )
            deletion_actions = tuple(
                (item.message_id, item.thread_id, item.history_id)
                for item in actions
                if item.action == "delete"
            )
        for message_id, thread_id in hydration_references:
            result = capture_gmail_message_v1(
                self.configuration,
                mailbox,
                message_id,
                self.client,
                current_configuration=self.current_configuration,
                objects=self.objects,
                broker=self.broker,
            )
            if result.hydration.thread_id != thread_id:
                raise GmailAcquisitionError("Gmail hydration changed a message's thread identity")
            self.mailbox_state.apply(
                self.configuration,
                GmailMailboxMutationV1(
                    mailbox_address=mailbox,
                    message_id=result.hydration.message_id,
                    thread_id=result.hydration.thread_id,
                    history_id=result.hydration.history_id,
                    basis=hydration_basis,
                    lifecycle_state="active",
                    label_ids=_hydration_labels(result.hydration.provider_response),
                    custody_digest=result.receipt.object_receipt.content_digest,
                ),
                observed_at=now,
            )
        for message_id, thread_id, history_id in deletion_actions:
            self.mailbox_state.apply(
                self.configuration,
                GmailMailboxMutationV1(
                    mailbox_address=mailbox,
                    message_id=message_id,
                    thread_id=thread_id,
                    history_id=history_id,
                    basis="history_delete",
                    lifecycle_state="deleted",
                ),
                observed_at=now,
            )

    def _resume_page(
        self, capture_id: str
    ) -> (
        tuple[
            _SyncPosition,
            GmailMessagePageV1 | GmailHistoryPageV1,
            datetime,
        ]
        | None
    ):
        try:
            attempt = self.state.capture_attempt(self.installation, capture_id)
        except AcquisitionStateConflict as error:
            if str(error) == "capture attempt is not prepared":
                return None
            raise
        if attempt.receipt is None:
            return None
        try:
            raw = self.objects.read(attempt.receipt.object_receipt.object_key)
        except KeyError as error:
            raise GmailAcquisitionError("durable Gmail discovery custody is missing") from error
        if hashlib.sha256(raw).hexdigest() != attempt.page_digest:
            raise GmailAcquisitionError(
                "durable Gmail discovery custody failed integrity verification"
            )
        position, page = _decode_discovery_page(raw, self.configuration)
        return position, page, attempt.next_eligible_at

    def _assert_current_authority(self) -> None:
        if self.current_configuration() != self.configuration:
            raise GmailAcquisitionError("Gmail installation authority changed during acquisition")

    def _assert_runtime(self, now: datetime) -> None:
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("Gmail acquisition clock must be timezone-aware")
        if self.live_poll_interval <= timedelta(0) or self.failure_retry_interval <= timedelta(0):
            raise ValueError("Gmail acquisition intervals must be positive")
        _assert_installation(self.configuration, self.installation)
        if self.client.configuration != self.configuration:
            raise GmailAcquisitionError("Gmail client authority does not match worker authority")
        if self.client.credential_mailbox_address not in {
            item.email_address for item in self.configuration.selected_mailboxes
        }:
            raise GmailAcquisitionError("Gmail credential mailbox is not selected")
        if self.configuration.query is not None or self.configuration.label_ids:
            raise GmailAcquisitionError(
                "filtered Gmail lifecycle requires a separately qualified coverage policy"
            )


def _assert_installation(
    configuration: GmailInstallationConfigV1,
    installation: AcquisitionInstallationV1,
) -> None:
    expected = (
        configuration.tenant_id,
        configuration.source_instance_id,
        configuration.connector_installation_id,
        configuration.installation_generation,
        gmail_authority_digest_v1(configuration),
        configuration.enabled,
    )
    actual = (
        installation.tenant_id,
        installation.source_instance_id,
        installation.connector_installation_id,
        installation.installation_generation,
        installation.authority_digest,
        installation.enabled,
    )
    if installation.source_type != "gmail" or expected != actual or not configuration.enabled:
        raise GmailAcquisitionError("Gmail worker installation authority does not match")


def _mailbox_from_resource(resource: AcquisitionResourceV1) -> str:
    prefix = "mailbox/"
    if resource.lane is not AcquisitionLaneV1.LIVE or not resource.resource_id.startswith(prefix):
        raise GmailAcquisitionError("Gmail mailbox resource is malformed")
    mailbox = unquote(resource.resource_id[len(prefix) :])
    if not mailbox or quote(mailbox, safe="") != resource.resource_id[len(prefix) :]:
        raise GmailAcquisitionError("Gmail mailbox resource is malformed")
    return mailbox


def _next_cursor(
    page: GmailMessagePageV1 | GmailHistoryPageV1,
    position: _SyncPosition,
) -> tuple[str, bool]:
    if isinstance(page, GmailMessagePageV1):
        if page.next_page_token is not None:
            return _encode_cursor(
                _SyncPosition("full", position.start_history_id, page.next_page_token)
            ), False
        return _encode_cursor(_SyncPosition("history", position.start_history_id, None)), False
    if page.next_page_token is not None:
        return _encode_cursor(
            _SyncPosition("history", position.start_history_id, page.next_page_token)
        ), False
    return _encode_cursor(_SyncPosition("history", page.history_id, None)), True


def _next_eligible(
    page: GmailMessagePageV1 | GmailHistoryPageV1,
    position: _SyncPosition,
    *,
    now: datetime,
    poll_interval: timedelta,
) -> datetime:
    if (
        type(page) is GmailHistoryPageV1
        and page.next_page_token is None
        and position.mode == "history"
    ):
        return now + poll_interval
    return now + timedelta(microseconds=1)


def _encode_cursor(position: _SyncPosition) -> str:
    return json.dumps(
        {
            "mode": position.mode,
            "page_token": position.page_token,
            "schema_version": "gmail-sync-cursor-v1",
            "start_history_id": position.start_history_id,
        },
        sort_keys=True,
        separators=(",", ":"),
    )


def _decode_cursor(value: str | None) -> _SyncPosition | None:
    if value is None:
        return None
    try:
        item = json.loads(value)
        if type(item) is not dict or set(item) != {
            "mode",
            "page_token",
            "schema_version",
            "start_history_id",
        }:
            raise ValueError
        mode = item["mode"]
        token = item["page_token"]
        marker = item["start_history_id"]
        if (
            item["schema_version"] != "gmail-sync-cursor-v1"
            or mode not in {"full", "history"}
            or (token is not None and (type(token) is not str or not token))
            or type(marker) is not str
            or not marker.isascii()
            or not marker.isdigit()
        ):
            raise ValueError
    except (json.JSONDecodeError, TypeError, ValueError) as error:
        raise GmailAcquisitionError("malformed Gmail acquisition cursor") from error
    return _SyncPosition(mode, marker, token)


def _decode_discovery_page(
    raw: bytes,
    configuration: GmailInstallationConfigV1,
) -> tuple[_SyncPosition, GmailMessagePageV1 | GmailHistoryPageV1]:
    def unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate field")
            result[key] = value
        return result

    try:
        item = json.loads(raw, object_pairs_hook=unique)
        expected = {
            "authority_sha256",
            "installation_generation",
            "mailbox_address",
            "page",
            "page_kind",
            "page_token",
            "provider_response_base64",
            "provider_response_sha256",
            "schema_version",
            "start_history_id",
        }
        if type(item) is not dict or set(item) != expected:
            raise ValueError
        provider_raw = base64.b64decode(item["provider_response_base64"], validate=True)
        if (
            item["schema_version"] != "gmail-discovery-page-v1"
            or item["authority_sha256"] != gmail_authority_digest_v1(configuration)
            or item["installation_generation"] != configuration.installation_generation
            or hashlib.sha256(provider_raw).hexdigest() != item["provider_response_sha256"]
        ):
            raise ValueError
        position = _SyncPosition(
            item["page_kind"] if item["page_kind"] == "history" else "full",
            item["start_history_id"],
            item["page_token"],
        )
        if item["page_kind"] == "messages":
            page_payload = item["page"]
            if type(page_payload) is not dict or type(page_payload.get("messages")) is not list:
                raise ValueError
            page: GmailMessagePageV1 | GmailHistoryPageV1 = GmailMessagePageV1.model_validate(
                {
                    **page_payload,
                    "messages": tuple(page_payload["messages"]),
                    "raw_response": provider_raw,
                },
                strict=True,
            )
        elif item["page_kind"] == "history":
            history_payload = _restore_history_payload(item["page"])
            page = GmailHistoryPageV1.model_validate(
                {**history_payload, "raw_response": provider_raw}, strict=True
            )
        else:
            raise ValueError
        if position.mode == "full" and type(page) is not GmailMessagePageV1:
            raise ValueError
        if position.mode == "history" and type(page) is not GmailHistoryPageV1:
            raise ValueError
    except (binascii.Error, json.JSONDecodeError, TypeError, ValidationError, ValueError) as error:
        raise GmailAcquisitionError("invalid Gmail discovery custody") from error
    return position, page


def _restore_history_payload(value: object) -> dict[str, object]:
    if type(value) is not dict or type(value.get("records")) is not list:
        raise ValueError("invalid history payload")
    records: list[dict[str, object]] = []
    for raw_record in value["records"]:
        if type(raw_record) is not dict:
            raise ValueError("invalid history record")
        record = dict(raw_record)
        for key in ("messages_added", "messages_deleted"):
            if type(record.get(key)) is not list:
                raise ValueError("invalid history references")
            record[key] = tuple(record[key])
        for key in ("labels_added", "labels_removed"):
            changes = record.get(key)
            if type(changes) is not list:
                raise ValueError("invalid history labels")
            restored: list[dict[str, object]] = []
            for raw_change in changes:
                if type(raw_change) is not dict or type(raw_change.get("label_ids")) is not list:
                    raise ValueError("invalid history label change")
                restored.append({**raw_change, "label_ids": tuple(raw_change["label_ids"])})
            record[key] = tuple(restored)
        records.append(record)
    return {**value, "records": tuple(records)}


def _hydration_labels(raw: bytes) -> tuple[str, ...]:
    try:
        value = json.loads(raw)
        labels = value["labelIds"]
        if type(labels) is not list or any(type(item) is not str or not item for item in labels):
            raise ValueError
    except (json.JSONDecodeError, KeyError, TypeError, ValueError) as error:
        raise GmailAcquisitionError("Gmail hydration labels are malformed") from error
    return tuple(sorted(set(labels)))


def _capture_id(
    installation: AcquisitionInstallationV1,
    resource: AcquisitionResourceV1,
    cursor: str | None,
    cursor_version: int,
) -> str:
    return hashlib.sha256(
        _canonical_bytes(
            {
                "connector_installation_id": installation.connector_installation_id,
                "cursor": cursor,
                "cursor_version": cursor_version,
                "generation": installation.installation_generation,
                "resource_id": resource.resource_id,
                "source_instance_id": installation.source_instance_id,
                "tenant_id": installation.tenant_id,
            }
        )
    ).hexdigest()[:32]


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
