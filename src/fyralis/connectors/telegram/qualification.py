from __future__ import annotations

import hashlib
import json
import os
import time
from collections.abc import Callable
from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.foundation import Contract

from .client import TelegramAcquisitionClientV1
from .process import ProviderFreeTelegramProcessTransportV1
from .types import TelegramInstallationConfigV1


class ProviderFreeTelegramOwnerQualificationReceiptV1(Contract):
    dialogs: Annotated[int, Field(ge=1)]
    history_requests: Annotated[int, Field(ge=1)]
    history_items: Annotated[int, Field(ge=0)]
    update_requests: Annotated[int, Field(ge=1)]
    update_items: Annotated[int, Field(ge=0)]
    process_starts: Annotated[int, Field(ge=1)]
    maximum_live_processes: Literal[1]
    response_bytes: Annotated[int, Field(ge=1)]
    duration_milliseconds: Annotated[int, Field(ge=0)]
    peak_process_rss_kib: Annotated[int, Field(ge=0)]
    maximum_process_open_files: Annotated[int, Field(ge=0)]
    retries: Literal[0]
    flood_waits: Literal[0]
    request_order_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    provider_access: Literal[False]
    official_tdlib_qualified: Literal[False]
    model_calls: Literal[0]
    ready_routes: Literal[0]

    @model_validator(mode="after")
    def counts_are_coherent(self) -> ProviderFreeTelegramOwnerQualificationReceiptV1:
        if self.history_requests != self.dialogs or self.process_starts != 2:
            raise ValueError("Telegram provider-free owner qualification coverage is incomplete")
        return self


def qualify_provider_free_telegram_owner_v1(
    configuration: TelegramInstallationConfigV1,
    transport_factory: Callable[[], ProviderFreeTelegramProcessTransportV1],
    *,
    restart_after_dialogs: int,
) -> ProviderFreeTelegramOwnerQualificationReceiptV1:
    """Exercise one-account fairness/restart without provider, credentials, Evidence or models."""

    current = TelegramInstallationConfigV1.model_validate(
        configuration.model_dump(mode="python"), strict=True
    )
    dialogs = tuple(sorted(item.chat_id for item in current.selected_dialogs))
    if not current.enabled or not 0 < restart_after_dialogs < len(dialogs):
        raise ValueError("Telegram provider-free owner qualification split is invalid")
    started = time.monotonic()
    update_cursor = None
    history_items = 0
    update_items = 0
    response_bytes = 0
    peak_rss = 0
    peak_open_files = 0
    order: list[tuple[str, str | int | None]] = []
    partitions = (dialogs[:restart_after_dialogs], dialogs[restart_after_dialogs:])
    for partition in partitions:
        transport = transport_factory()
        try:
            if transport.handshake.account_user_id != current.expected_account_user_id:
                raise ValueError("Telegram provider-free owner account identity changed")
            client = TelegramAcquisitionClientV1(
                current,
                transport,
                current_configuration=lambda: current,
            )
            order.append(("updates", update_cursor))
            updates = client.fetch_update_batch(cursor=update_cursor)
            update_cursor = updates.next_cursor
            update_items += updates.item_count
            for chat_id in partition:
                order.append(("history", chat_id))
                history_items += client.fetch_history_page(chat_id).item_count
            response_bytes += transport.response_bytes
            peak_rss = max(peak_rss, _process_rss_kib(transport.process_id))
            peak_open_files = max(peak_open_files, _process_open_files(transport.process_id))
        finally:
            transport.close()
    if update_cursor is not None:
        raise RuntimeError("Telegram provider-free update restart did not reach a terminal page")
    order_bytes = json.dumps(order, separators=(",", ":")).encode()
    return ProviderFreeTelegramOwnerQualificationReceiptV1(
        dialogs=len(dialogs),
        history_requests=len(dialogs),
        history_items=history_items,
        update_requests=2,
        update_items=update_items,
        process_starts=2,
        maximum_live_processes=1,
        response_bytes=response_bytes,
        duration_milliseconds=int((time.monotonic() - started) * 1_000),
        peak_process_rss_kib=peak_rss,
        maximum_process_open_files=peak_open_files,
        retries=0,
        flood_waits=0,
        request_order_sha256=hashlib.sha256(order_bytes).hexdigest(),
        provider_access=False,
        official_tdlib_qualified=False,
        model_calls=0,
        ready_routes=0,
    )


def _process_rss_kib(process_id: int) -> int:
    try:
        with open(f"/proc/{process_id}/status", encoding="utf-8") as handle:
            for entry in handle:
                if entry.startswith("VmRSS:"):
                    return int(entry.split()[1])
    except (OSError, ValueError, IndexError):
        return 0
    return 0


def _process_open_files(process_id: int) -> int:
    try:
        return len(os.listdir(f"/proc/{process_id}/fd"))
    except OSError:
        return 0
