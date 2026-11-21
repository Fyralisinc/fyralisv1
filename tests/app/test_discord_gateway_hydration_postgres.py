"""Durable selected partial-update hydration under existing native roles."""

import json
from datetime import timedelta

import pytest

from fyralis.app.discord_gateway_hydration import DiscordMessageHydrationHttpV1
from fyralis.app.discord_gateway_hydration_runtime import (
    DiscordGovernedHydrationWorkerV1,
    PersistedDiscordHydrationRawNormalizerV1,
)
from fyralis.app.discord_gateway_runtime import DiscordGatewayRuntimeV1
from fyralis.app.discord_sourceauthority import resolve_discord_selection_credential_v1
from fyralis.connectors.http import SourceAuthenticationError, SourceHttpUnavailable
from fyralis.connectors.runtime import (
    NormalizationRejected,
    PostgresAcquisitionState,
    RawDeliveryV1,
    deserialize_raw_capture_message,
)
from tests.app.test_discord_gateway_core import ready
from tests.app.test_discord_gateway_ingestion_postgres import canonical_boundary, decode, native
from tests.app.test_discord_gateway_runtime_postgres import attach, dispatch
from tests.app.test_source_onboarding_discord_runtime import ENGINEERING, GUILD, _message
from tests.connectors.test_chat_native_transport import NOW


def source_worker(n, owner="gateway-hydration-source"):
    worker = DiscordGatewayRuntimeV1(
        state=n.state,
        selection=n.selected,
        load_current=n.current,
        resolve_token=lambda selection: resolve_discord_selection_credential_v1(
            n.config, selection, store=n.store, tenant_id="tenant-atlas"
        ),
        credential_reference=n.installation.credential_reference,
        objects=n.objects,
        reader=n.objects,
        broker=n.raw_broker,
        owner_id=owner,
        maximum_concurrent_leases=2,
        remaining_session_starts=1,
        approved_privileged_intents=frozenset({"MESSAGE_CONTENT"}),
        clock=lambda: NOW,
        heartbeat_jitter=lambda: 1.0,
    )
    return worker


def gateway(n):
    worker = source_worker(n)
    worker.start(now=NOW)
    attach(worker)
    dispatch(worker, ready(), 0.1)
    return worker


def hydration(n, owner="hydration"):
    return DiscordGovernedHydrationWorkerV1(
        state=PostgresAcquisitionState(n.source),
        connect=n.source,
        selection=n.selected,
        load_current=n.current,
        confirm_projection=n.confirm,
        new_http=lambda selection: DiscordMessageHydrationHttpV1(
            selection=selection,
            load_current=n.current,
            resolve_token=lambda current: resolve_discord_selection_credential_v1(
                n.config, current, store=n.store, tenant_id="tenant-atlas"
            ),
            limits=n.config.http_limits,
            base_url=n.base_url,
        ),
        credential_reference=n.installation.credential_reference,
        objects=n.objects,
        reader=n.objects,
        broker=n.raw_broker,
        owner_id=owner,
        clock=lambda: NOW,
    )


@pytest.mark.postgres
def test_selected_partial_update_has_durable_hydration_resource_before_cursor_can_complete(
    tmp_path,
):
    with native(tmp_path) as n:
        worker = gateway(n)
        dispatch(
            worker,
            {
                "op": 0,
                "t": "MESSAGE_UPDATE",
                "s": 2,
                "d": {"id": "300000000000000001", "guild_id": GUILD, "channel_id": ENGINEERING},
            },
            0.2,
        )
        message = deserialize_raw_capture_message(n.raw_broker.messages[-1])
        expected = f"discord-hydrate:{ENGINEERING}:300000000000000001:{message.capture_id}"
        resources = n.state.registered_resources(n.installation)
        assert any(resource.resource_id == expected for resource in resources)


@pytest.mark.postgres
@pytest.mark.parametrize("get_fault", ["seal_before_prepare", "publish_before_confirm"])
def test_partial_trigger_and_hydration_recover_original_context_to_same_native_ready(
    tmp_path, get_fault
):
    with native(tmp_path) as n:
        b = canonical_boundary(n)
        source = gateway(n)
        original = _message(timestamp=(NOW - timedelta(hours=1)).isoformat(), guild_id=GUILD)
        dispatch(source, {"op": 0, "s": 2, "t": "MESSAGE_CREATE", "d": original}, 0.2)
        (full,) = decode(n, n.raw_broker.messages[-1], offset=2)
        assert b.ingest(full).outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
        assert b.prethink.process_one()["ready"] == 1
        with n.authority() as c:
            (evidence_id,) = c.execute("SELECT evidence_id FROM evidence.items").fetchone()

        original_advance = n.state.advance_cursor
        fail_cursor = [True]

        def advance(*args, **kwargs):
            if fail_cursor[0]:
                fail_cursor[0] = False
                raise SourceHttpUnavailable("synthetic receipt-before-cursor failure")
            return original_advance(*args, **kwargs)

        n.state.advance_cursor = advance
        with pytest.raises(SourceHttpUnavailable, match="receipt-before-cursor"):
            dispatch(
                source,
                {
                    "op": 0,
                    "s": 3,
                    "t": "MESSAGE_UPDATE",
                    "d": {"guild_id": GUILD, "channel_id": ENGINEERING, "id": original["id"]},
                },
                0.3,
            )
        trigger_wire = n.raw_broker.messages[-1]
        trigger = deserialize_raw_capture_message(trigger_wire)
        expected = f"discord-hydrate:{ENGINEERING}:{original['id']}:{trigger.capture_id}"
        resource = next(
            value
            for value in n.state.registered_resources(n.installation)
            if value.resource_id == expected
        )
        assert (
            n.state.capture_attempt(n.installation, trigger.capture_id).status == "custody_recorded"
        )
        with pytest.raises(SourceHttpUnavailable):
            decode(n, trigger_wire, connect=n.authority, offset=3)
        calls = len(n.requests)
        assert hydration(n).process_one(now=NOW + timedelta(seconds=0.4)) is None
        assert len(n.requests) == calls
        # Pod loss: a fresh guild owner restores the original sealed partial, not
        # a new provider dispatch or a relabeled observation clock.
        cold_source = source_worker(n, "replacement-gateway")
        core = cold_source.start(now=NOW + timedelta(minutes=2))
        assert core.resume_state.cursor.sequence == 3
        assert n.state.capture_attempt(n.installation, trigger.capture_id).status == "complete"
        (partial,) = decode(n, trigger_wire, connect=n.authority, offset=3)
        assert b.ingest(partial).outcome == "CONTROL_COMPLETE"
        assert b.reader.get("tenant-atlas", evidence_id, b.principal) is None

        n.responses.append(
            (200, {"Content-Type": "application/json"}, json.dumps(original).encode())
        )
        fault = [True]
        original_put, original_publish = n.objects.put_if_absent, n.raw_broker.publish_confirmed

        def put(key, raw, digest):
            result = original_put(key, raw, digest)
            if (
                get_fault == "seal_before_prepare"
                and fault[0]
                and b'"discord-selected-hydration-capture-v1"' in raw
            ):
                fault[0] = False
                raise RuntimeError("synthetic hydration seal-before-prepare crash")
            return result

        def publish(**kwargs):
            result = original_publish(**kwargs)
            message = deserialize_raw_capture_message(kwargs["message"])
            if (
                get_fault == "publish_before_confirm"
                and fault[0]
                and message.ingress_kind == "discord_hydration"
            ):
                fault[0] = False
                raise RuntimeError("synthetic hydration publish-before-confirm crash")
            return result

        n.objects.put_if_absent, n.raw_broker.publish_confirmed = put, publish
        with pytest.raises(RuntimeError, match="synthetic hydration"):
            hydration(n).process_one(now=NOW + timedelta(minutes=2, seconds=0.1))
        assert len(n.requests) == calls + 1
        if get_fault == "publish_before_confirm":
            pending_wire = n.raw_broker.messages[-1]
            pending = deserialize_raw_capture_message(pending_wire)
            with pytest.raises(SourceHttpUnavailable, match="pending"):
                PersistedDiscordHydrationRawNormalizerV1(
                    read_connect=n.authority,
                    load_current=n.current,
                    reader=n.objects,
                    credential_reference=n.installation.credential_reference,
                )(
                    pending,
                    n.objects.read(pending.object_key),
                    RawDeliveryV1(
                        stream_name=pending.stream_name, partition=0, offset=4, message=pending_wire
                    ),
                )
            forged = pending.model_copy(
                update={"captured_at": pending.captured_at + timedelta(microseconds=1)}
            )
            forged_wire = json.dumps(
                forged.model_dump(mode="json"),
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
            ).encode()
            with pytest.raises(NormalizationRejected):
                PersistedDiscordHydrationRawNormalizerV1(
                    read_connect=n.authority,
                    load_current=n.current,
                    reader=n.objects,
                    credential_reference=n.installation.credential_reference,
                )(
                    forged,
                    n.objects.read(pending.object_key),
                    RawDeliveryV1(
                        stream_name=pending.stream_name, partition=0, offset=4, message=forged_wire
                    ),
                )
        recovered = hydration(n, "replacement-hydration").process_one(
            now=NOW + timedelta(minutes=2, seconds=2)
        )
        assert recovered is not None
        assert recovered.receipt.captured_at == NOW + timedelta(minutes=2, seconds=0.1)
        assert len(n.requests) == calls + 1
        assert n.requests[-1][0] == f"/channels/{ENGINEERING}/messages/{original['id']}"
        assert n.state.cursor(n.installation, resource).cycle_complete
        assert n.state.cursor(n.installation, resource).next_eligible_at.year == 9999

        get_wire = n.raw_broker.messages[-1]
        captured = deserialize_raw_capture_message(get_wire)
        delivery = RawDeliveryV1(
            stream_name=captured.stream_name, partition=0, offset=4, message=get_wire
        )
        outputs = []
        for connect in (n.source, n.authority):
            (output,) = PersistedDiscordHydrationRawNormalizerV1(
                read_connect=connect,
                load_current=n.current,
                reader=n.objects,
                credential_reference=n.installation.credential_reference,
            )(captured, n.objects.read(captured.object_key), delivery)
            outputs.append(output)
        assert outputs[0].payload == outputs[1].payload
        assert b.ingest(outputs[0]).outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
        b.prethink.process_one()
        assert b.reader.get("tenant-atlas", evidence_id, b.principal) is not None
        with n.authority() as c:
            assert c.execute("SELECT count(*) FROM evidence.items").fetchone() == (1,)
        assert hydration(n).process_one(now=NOW + timedelta(minutes=3)) is None
        assert len(n.requests) == calls + 1
        lifecycle = n.store.load(
            connector_installation_id=n.selected.authority.connector_installation_id,
            installation_generation=n.selected.authority.installation_generation,
        )
        lifecycle.pause(installation_generation=n.selected.authority.installation_generation)
        assert b.reader.get("tenant-atlas", evidence_id, b.principal) is None
        with pytest.raises(SourceAuthenticationError, match="selection"):
            hydration(n).process_one(now=NOW + timedelta(minutes=3, seconds=1))
        assert len(n.requests) == calls + 1
