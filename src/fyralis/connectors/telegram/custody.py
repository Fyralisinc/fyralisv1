from __future__ import annotations

import base64
import hashlib
import json
from collections.abc import Callable
from typing import Literal

from fyralis.connectors.runtime import (
    RawBroker,
    RawCaptureCommandV2,
    RawCustodyReceiptV2,
    RawObjectStore,
    capture_raw_page_v2,
)

from .errors import TelegramAcquisitionError
from .types import (
    TelegramDialogPageV1,
    TelegramInstallationConfigV1,
    TelegramProcessMethodV1,
    TelegramRawResourcePageV1,
    telegram_authority_digest_v1,
)

_CustodyKind = Literal["dialog_inventory", "history", "updates"]
_Page = TelegramDialogPageV1 | TelegramRawResourcePageV1


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


class _TelegramCustodyPage:
    def __init__(
        self,
        configuration: TelegramInstallationConfigV1,
        page: _Page,
        *,
        custody_kind: _CustodyKind,
        chat_id: int | None,
    ) -> None:
        self.installation_generation = page.installation_generation
        response_digest = hashlib.sha256(page.raw_response).hexdigest()
        self.raw_response = _canonical_bytes(
            {
                "account_user_id": page.account_user_id,
                "authority_digest": telegram_authority_digest_v1(configuration),
                "chat_id": chat_id,
                "complete": page.complete,
                "custody_kind": custody_kind,
                "installation_generation": page.installation_generation,
                "next_cursor": page.next_cursor,
                "process_response_base64": base64.b64encode(page.raw_response).decode(),
                "process_response_sha256": response_digest,
                "request_cursor": page.request_cursor,
                "schema_version": "telegram-raw-page-v1",
            }
        )
        self.raw_digest = hashlib.sha256(self.raw_response).hexdigest()


def capture_telegram_dialog_page_v1(
    configuration: TelegramInstallationConfigV1,
    page: TelegramDialogPageV1,
    *,
    current_configuration: Callable[[], TelegramInstallationConfigV1],
    objects: RawObjectStore,
    broker: RawBroker,
) -> RawCustodyReceiptV2:
    if type(page) is not TelegramDialogPageV1:
        raise TypeError("Telegram dialog custody requires a dialog page")
    return _capture_page(
        configuration,
        page,
        custody_kind="dialog_inventory",
        chat_id=None,
        current_configuration=current_configuration,
        objects=objects,
        broker=broker,
    )


def capture_telegram_history_page_v1(
    configuration: TelegramInstallationConfigV1,
    page: TelegramRawResourcePageV1,
    *,
    current_configuration: Callable[[], TelegramInstallationConfigV1],
    objects: RawObjectStore,
    broker: RawBroker,
) -> RawCustodyReceiptV2:
    if (
        type(page) is not TelegramRawResourcePageV1
        or page.method is not TelegramProcessMethodV1.HISTORY_PAGE
    ):
        raise TypeError("Telegram history custody requires a history page")
    return _capture_page(
        configuration,
        page,
        custody_kind="history",
        chat_id=page.chat_id,
        current_configuration=current_configuration,
        objects=objects,
        broker=broker,
    )


def capture_telegram_update_batch_v1(
    configuration: TelegramInstallationConfigV1,
    page: TelegramRawResourcePageV1,
    *,
    current_configuration: Callable[[], TelegramInstallationConfigV1],
    objects: RawObjectStore,
    broker: RawBroker,
) -> RawCustodyReceiptV2:
    if (
        type(page) is not TelegramRawResourcePageV1
        or page.method is not TelegramProcessMethodV1.UPDATE_BATCH
    ):
        raise TypeError("Telegram update custody requires an update batch")
    return _capture_page(
        configuration,
        page,
        custody_kind="updates",
        chat_id=None,
        current_configuration=current_configuration,
        objects=objects,
        broker=broker,
    )


def _capture_page(
    configuration: TelegramInstallationConfigV1,
    page: _Page,
    *,
    custody_kind: _CustodyKind,
    chat_id: int | None,
    current_configuration: Callable[[], TelegramInstallationConfigV1],
    objects: RawObjectStore,
    broker: RawBroker,
) -> RawCustodyReceiptV2:
    if not configuration.enabled:
        raise TelegramAcquisitionError("Telegram connector is disabled")
    if page.installation_generation != configuration.installation_generation:
        raise TelegramAcquisitionError(
            "Telegram page installation generation does not match capture authority"
        )
    if page.account_user_id != configuration.expected_account_user_id:
        raise TelegramAcquisitionError("Telegram page account identity does not match authority")
    if hashlib.sha256(page.raw_response).hexdigest() != page.raw_digest:
        raise TelegramAcquisitionError("Telegram page digest does not match exact process bytes")
    selected = {item.chat_id for item in configuration.selected_dialogs}
    if custody_kind == "history" and chat_id not in selected:
        raise TelegramAcquisitionError("Telegram history dialog is not selected")
    if (
        custody_kind == "updates"
        and isinstance(page, TelegramRawResourcePageV1)
        and not set(page.chat_ids) <= selected
    ):
        raise TelegramAcquisitionError("Telegram update batch contains an unselected dialog")
    _assert_current(configuration, current_configuration)

    resource_id = {
        "dialog_inventory": f"account:{page.account_user_id}:dialogs",
        "history": f"account:{page.account_user_id}:chat:{chat_id}:history",
        "updates": f"account:{page.account_user_id}:updates",
    }[custody_kind]
    capture_basis = {
        "request_cursor": page.request_cursor,
        "resource_id": resource_id,
    }
    capture_digest = hashlib.sha256(_canonical_bytes(capture_basis)).hexdigest()
    custody_page = _TelegramCustodyPage(
        configuration,
        page,
        custody_kind=custody_kind,
        chat_id=chat_id,
    )
    _assert_current(configuration, current_configuration)
    receipt = capture_raw_page_v2(
        RawCaptureCommandV2(
            tenant_id=configuration.tenant_id,
            source_instance_id=configuration.source_instance_id,
            connector_installation_id=configuration.connector_installation_id,
            installation_generation=configuration.installation_generation,
            capture_id=capture_digest[:32],
            ingress_kind="telegram_process",
            resource_kind={
                "dialog_inventory": "telegram_dialog_inventory_page",
                "history": "telegram_history_page",
                "updates": "telegram_update_batch",
            }[custody_kind],
            resource_id=resource_id,
            stream_name="fyralis.v1.raw.telegram",
        ),
        custody_page,
        objects=objects,
        broker=broker,
    )
    _assert_current(configuration, current_configuration)
    return receipt


def _assert_current(
    configuration: TelegramInstallationConfigV1,
    current_configuration: Callable[[], TelegramInstallationConfigV1],
) -> None:
    if current_configuration() != configuration:
        raise TelegramAcquisitionError("Telegram installation authority changed during capture")
