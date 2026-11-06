from __future__ import annotations

from datetime import timedelta

import pytest

from fyralis.app.telegram_lifecycle_control import TelegramLifecycleControlHandlerV1
from fyralis.connectors.telegram.lifecycle import (
    PostgresTelegramLifecycleState,
    TelegramLifecycleDimensionV1,
    TelegramLifecycleResourceV1,
)
from fyralis.connectors.telegram.transport import TelegramNativeControlV1
from fyralis.connectors.telegram.types import telegram_authority_digest_v1
from tests.connectors.test_telegram_lifecycle import NOW, _configuration, _mutation


def test_transport_control_applies_exact_lifecycle_before_completion(connection_factory) -> None:
    configuration = _configuration()
    lifecycle = PostgresTelegramLifecycleState(connection_factory)
    lifecycle.register_configuration(configuration, now=NOW)
    control = TelegramNativeControlV1(
        authority_digest=telegram_authority_digest_v1(configuration),
        raw_digest="a" * 64,
        mutations=(
            _mutation(
                TelegramLifecycleDimensionV1.EXISTENCE,
                "deleted",
                version=7,
            ),
        ),
    )
    handler = TelegramLifecycleControlHandlerV1(
        configuration=lambda: configuration,
        lifecycle=lifecycle,
        clock=lambda: NOW + timedelta(minutes=1),
    )

    handler(control.model_dump_json().encode())
    current = lifecycle.current(
        configuration,
        resource_kind=TelegramLifecycleResourceV1.MESSAGE,
        chat_id=-100103,
        resource_id=7002,
        dimension=TelegramLifecycleDimensionV1.EXISTENCE,
    )
    assert current is not None
    assert current.lifecycle_state == "deleted"
    assert current.collection_version == 7


def test_transport_control_rejects_stale_authority_before_lifecycle_write(
    connection_factory,
) -> None:
    configuration = _configuration()
    lifecycle = PostgresTelegramLifecycleState(connection_factory)
    lifecycle.register_configuration(configuration, now=NOW)
    handler = TelegramLifecycleControlHandlerV1(
        configuration=lambda: configuration,
        lifecycle=lifecycle,
        clock=lambda: NOW,
    )
    control = TelegramNativeControlV1(
        authority_digest="b" * 64,
        raw_digest="a" * 64,
        mutations=(_mutation(TelegramLifecycleDimensionV1.CONTENT, "current", version=1),),
    )

    with pytest.raises(ValueError, match="stale"):
        handler(control.model_dump_json().encode())
    assert (
        lifecycle.current(
            configuration,
            resource_kind=TelegramLifecycleResourceV1.MESSAGE,
            chat_id=-100103,
            resource_id=7002,
            dimension=TelegramLifecycleDimensionV1.CONTENT,
        )
        is None
    )
