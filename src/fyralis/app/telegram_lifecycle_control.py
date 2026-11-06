from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from pydantic import ValidationError

from fyralis.connectors.telegram.lifecycle import PostgresTelegramLifecycleState
from fyralis.connectors.telegram.transport import TelegramNativeControlV1
from fyralis.connectors.telegram.types import (
    TelegramInstallationConfigV1,
    telegram_authority_digest_v1,
)


class TelegramLifecycleControlHandlerV1:
    """Apply exact TDLib lifecycle controls before the broker offset is acknowledged."""

    def __init__(
        self,
        *,
        configuration: Callable[[], TelegramInstallationConfigV1],
        lifecycle: PostgresTelegramLifecycleState,
        clock: Callable[[], datetime],
    ) -> None:
        self._configuration = configuration
        self._lifecycle = lifecycle
        self._clock = clock

    def __call__(self, payload: bytes) -> None:
        try:
            control = TelegramNativeControlV1.model_validate_json(payload, strict=True)
        except ValidationError as error:
            raise ValueError("invalid Telegram lifecycle control") from error
        configuration = self._configuration()
        if control.authority_digest != telegram_authority_digest_v1(configuration):
            raise ValueError("Telegram lifecycle control authority is stale")
        observed_at = self._clock()
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("Telegram lifecycle control clock must be timezone-aware")
        for mutation in control.mutations:
            self._lifecycle.apply(configuration, mutation, observed_at=observed_at)


__all__ = ["TelegramLifecycleControlHandlerV1"]
