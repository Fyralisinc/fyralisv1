"""Native supervisor confirmation must not repeat a completed background/human fence."""

from datetime import timedelta

import pytest

from fyralis.app.source_activation_discord_gateway import DiscordManagedGatewayBindingProviderV1
from fyralis.app.source_activation_supervisor import SourceActivationSupervisorV1
from fyralis.connectors.http import SourceAuthenticationError
from tests.app.test_discord_gateway_ingestion_postgres import native
from tests.connectors.test_chat_native_transport import NOW


def provider(n, confirm):
    def forbidden(*args, **kwargs):
        raise AssertionError("Confirmation must not perform provider/Gateway work")

    return DiscordManagedGatewayBindingProviderV1(
        state=n.state,
        connect=n.source,
        load_current=n.current,
        load_lifecycle=lambda value: n.store.load(
            connector_installation_id=value.authority.connector_installation_id,
            installation_generation=value.authority.installation_generation,
        ),
        resolve_token=forbidden,
        confirm_projection=confirm,
        new_client=forbidden,
        credential_reference=n.installation.credential_reference,
        objects=n.objects,
        reader=n.objects,
        broker=n.raw_broker,
        backfill_start=NOW - timedelta(days=1),
        backfill_end=NOW,
        owner_id="confirm-race",
        limits=n.config.http_limits,
        now=lambda: NOW,
        dial=forbidden,
    )


@pytest.mark.postgres
@pytest.mark.parametrize("race", ["background_fence", "human_pause", "new_generation"])
def test_confirm_stage_fresh_native_fence_is_quiet_without_stale_write_or_progress(tmp_path, race):
    with native(tmp_path) as n:
        selected = n.selected
        identity = selected.authority.connector_installation_id
        generation = selected.authority.installation_generation
        before = n.store.load(
            connector_installation_id=identity, installation_generation=generation
        )
        sequence = len(before.receipts)
        calls = []

        def during_confirmation(value):
            calls.append(value)
            if race == "background_fence":
                source._notify_failure(
                    value,
                    SourceAuthenticationError(
                        "Gateway READY differs from reviewed application, bot or guild"
                    ),
                )
            else:
                fresh = n.store.load(
                    connector_installation_id=identity, installation_generation=generation
                )
                if race == "human_pause":
                    fresh.pause(installation_generation=generation)
                else:
                    fresh.disconnect(installation_generation=generation)
                    n.store.start_successor(
                        connector_installation_id=identity, predecessor_generation=generation
                    )
            # This is the same real current-source recheck performed by confirmation.
            source._current(value)

        source = provider(n, during_confirmation)
        raw_count, request_count = len(n.raw_broker.messages), len(n.requests)
        try:
            assert SourceActivationSupervisorV1(source).process_once() == 1
            fresh = n.store.load(
                connector_installation_id=identity, installation_generation=generation
            )
            assert len(fresh.receipts) == sequence + 1
            assert (
                fresh.snapshot.state.value
                == {
                    "background_fence": "action_required",
                    "human_pause": "paused",
                    "new_generation": "disconnected",
                }[race]
            )
            if race == "new_generation":
                assert (
                    n.store.load(
                        connector_installation_id=identity, installation_generation=generation + 1
                    ).snapshot.state.value
                    == "setup"
                )
            assert len(calls) == 1 and source.loop is None and not source.backfill_complete
            assert len(n.raw_broker.messages) == raw_count and len(n.requests) == request_count
            assert not source()
        finally:
            source.close()


@pytest.mark.postgres
def test_confirm_stage_current_active_fault_is_not_suppressed_and_supervisor_fences_once(tmp_path):
    with native(tmp_path) as n:
        failure = SourceAuthenticationError("synthetic current-active credential rejection")

        def fail(_):
            raise failure

        source = provider(n, fail)
        binding = source()[0]
        before = len(binding.lifecycle.receipts)
        with pytest.raises(SourceAuthenticationError) as caught:
            binding.confirm_credential_projection()
        assert caught.value is failure
        assert n.current() is not None
        raw_count, request_count = len(n.raw_broker.messages), len(n.requests)
        assert SourceActivationSupervisorV1(source).process_once() == 1
        fresh = n.store.load(
            connector_installation_id=n.selected.authority.connector_installation_id,
            installation_generation=n.selected.authority.installation_generation,
        )
        assert fresh.snapshot.state.value == "action_required" and len(fresh.receipts) == before + 1
        assert source.loop is None and not source.backfill_complete
        assert len(n.raw_broker.messages) == raw_count and len(n.requests) == request_count
        source.close()
