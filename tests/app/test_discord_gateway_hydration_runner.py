"""Finite source-specific fairness across the existing second acquisition slot."""

from types import SimpleNamespace

import pytest

from fyralis.app.discord_gateway_hydration_runtime import DiscordGatewayAcquisitionRunnerV1
from fyralis.connectors.http import SourceAuthenticationError, SourceHttpUnavailable
from tests.connectors.test_chat_native_transport import NOW


@pytest.mark.parametrize("fault", [None, "transient", "authentication"])
def test_one_hydration_and_backfill_turn_preserves_transient_fairness_and_auth_fence(fault):
    calls = []

    def hydration(*, now):
        assert now == NOW
        calls.append("hydration")
        if fault == "transient":
            raise SourceHttpUnavailable("bounded retry", retry_after_seconds=0.5)
        if fault == "authentication":
            raise SourceAuthenticationError("current projection changed")

    def backfill(*, on_initial_backfill_complete):
        calls.append("backfill")
        on_initial_backfill_complete()

    runner = DiscordGatewayAcquisitionRunnerV1(
        hydration=SimpleNamespace(process_one=hydration),
        backfill=SimpleNamespace(process_once=backfill),
        now=lambda: NOW,
    )
    if fault is None:
        runner.process_once(on_initial_backfill_complete=lambda: calls.append("initial-complete"))
    else:
        with pytest.raises(
            SourceHttpUnavailable if fault == "transient" else SourceAuthenticationError
        ):
            runner.process_once(
                on_initial_backfill_complete=lambda: calls.append("initial-complete")
            )
    assert calls == (
        ["hydration"]
        if fault == "authentication"
        else ["hydration", "backfill", "initial-complete"]
    )
