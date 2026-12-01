"""Discord actual REST and native-role raw/canonical/current READY boundary."""

import json
from contextlib import contextmanager
from datetime import timedelta
from types import SimpleNamespace

import psycopg
import pytest
from psycopg.pq import TransactionStatus

from fyralis.app.database_access import bind_tenant_session
from fyralis.app.discord_gateway_ingestion import (
    PersistedDiscordGatewayRawNormalizerV1,
)
from fyralis.app.discord_gateway_runtime import DiscordGatewayRuntimeV1
from fyralis.app.discord_sourceauthority import (
    confirm_discord_selection_projection_v1,
    load_current_discord_selection_v1,
    resolve_discord_selection_credential_v1,
)
from fyralis.app.source_activation_discord import (
    DiscordGovernedRestWorkerV1,
    discord_acquisition_installation_v1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_discord_runtime import (
    compose_discord_source_onboarding_runtime_v1,
)
from fyralis.connectors.discord import DiscordOnboardingRestClientV1
from fyralis.connectors.http import SourceMalformedResponse
from fyralis.connectors.runtime import (
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawDeliveryV1,
    deserialize_raw_capture_message,
)
from fyralis.ingestion import deserialize_normalized_envelope
from tests.app.test_discord_gateway_core import ready
from tests.app.test_discord_gateway_runtime_postgres import attach, dispatch
from tests.app.test_source_onboarding_discord_runtime import (
    ENGINEERING,
    GUILD,
    ORIGIN,
    _config,
    _discovery_responses,
    _identity_responses,
    _message,
    _post,
    _project_token,
)
from tests.connectors.test_chat_native_transport import NOW
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_database_access_postgres import _disposable_database


@contextmanager
def native(tmp_path):
    with _disposable_database() as (dsn, roles, passwords):

        def connection(role):
            def connect():
                value = psycopg.connect(dsn, user=roles[role], password=passwords[role])
                assert value.info.transaction_status is TransactionStatus.IDLE
                bind_tenant_session(value, "tenant-atlas")
                assert value.info.transaction_status is TransactionStatus.IDLE
                return value

            return connect

        source = connection("source-runtime")
        canonical = connection("evidence-coordinator")
        authority = connection("identity-repair-redrive")
        for role in ("source-runtime", "evidence-coordinator", "identity-repair-redrive"):
            with connection(role)() as c:
                assert c.execute("SELECT current_user").fetchone() == (roles[role],)
        store = PostgresSourceConnectionStoreV1(source, tenant_id="tenant-atlas")
        state = PostgresAcquisitionState(source)
        raw = json.dumps([_message(timestamp=(NOW - timedelta(hours=1)).isoformat())]).encode()
        body = (200, {"Content-Type": "application/json"}, raw)
        responses = (
            _discovery_responses() + _identity_responses() + _identity_responses() + [body, body]
        )
        with mock_source(responses) as (base_url, requests):
            config = _config(tmp_path, base_url)
            runtime = compose_discord_source_onboarding_runtime_v1(
                config,
                tenant_id="tenant-atlas",
                origin=ORIGIN,
                store=store,
                patch_secret=_project_token(config.secret_mount_root),
            )
            app = runtime.mounted_app
            assert _post(app, "/connect", "csrf", bot_token="exact-reviewed-token").status == 303
            assert _post(app, "/guild", "csrf", guild_id=GUILD).status == 303
            assert _post(app, "/selection", "csrf", channel_id=[ENGINEERING]).status == 303
            assert _post(app, "/canary", "csrf").status == 303
            assert _post(app, "/ready", "csrf").status == 303
            assert _post(app, "/activate", "csrf").status == 303

            def current():
                return load_current_discord_selection_v1(
                    config, store=store, tenant_id="tenant-atlas"
                )

            selected = current()
            assert selected is not None

            def trusted():
                value = current()
                return None if value is None else value.trusted_authority()

            def confirm(value):
                confirm_discord_selection_projection_v1(
                    config, value, store=store, tenant_id="tenant-atlas"
                )

            def client(value, budget):
                return DiscordOnboardingRestClientV1(
                    resolve_discord_selection_credential_v1(
                        config, value, store=store, tenant_id="tenant-atlas"
                    ),
                    base_url=base_url,
                    request_budget=budget,
                    limits=config.http_limits,
                )

            objects, raw_broker = InMemoryRawObjectStore(), InMemoryRawBroker()
            installation = discord_acquisition_installation_v1(
                selected,
                credential_reference="secret://kubernetes/fyralis/discord-bot/bot-token",
                maximum_concurrent_leases=2,
            )
            state.register_installation(installation, now=NOW)
            resource = AcquisitionResourceV1(
                tenant_id=installation.tenant_id,
                source_instance_id=installation.source_instance_id,
                connector_installation_id=installation.connector_installation_id,
                installation_generation=installation.installation_generation,
                resource_id=ENGINEERING,
                lane=AcquisitionLaneV1.BACKFILL,
                range_start=NOW - timedelta(days=1),
                range_end=NOW,
            )
            state.register_resource(resource, now=NOW)
            worker = DiscordGovernedRestWorkerV1(
                state=state,
                selection=selected,
                load_current=current,
                credential_reference=installation.credential_reference,
                new_client=client,
                objects=objects,
                reader=objects,
                broker=raw_broker,
                owner_id="discord-native-ready",
                confirm_projection=confirm,
                maximum_concurrent_leases=2,
            )
            capture = worker.process_one(now=NOW)
            assert capture is not None and len(raw_broker.messages) == 1
            yield SimpleNamespace(**locals())


def gateway(n):
    value = DiscordGatewayRuntimeV1(
        state=n.state,
        selection=n.selected,
        load_current=n.current,
        resolve_token=lambda selected: __import__("pydantic").SecretStr("synthetic"),
        credential_reference=n.installation.credential_reference,
        objects=n.objects,
        reader=n.objects,
        broker=n.raw_broker,
        owner_id="gateway-ingestion",
        approved_privileged_intents=frozenset({"MESSAGE_CONTENT"}),
        remaining_session_starts=1,
        maximum_concurrent_leases=2,
        clock=lambda: NOW,
        heartbeat_jitter=lambda: 1.0,
    )
    value.start(now=NOW)
    attach(value)
    dispatch(value, ready(), 0.1)
    return value


def decode(n, raw_wire, *, connect=None, offset=1):
    message = deserialize_raw_capture_message(raw_wire)
    delivery = RawDeliveryV1(
        stream_name=message.stream_name, partition=0, offset=offset, message=raw_wire
    )
    outputs = PersistedDiscordGatewayRawNormalizerV1(
        read_connect=connect or n.source,
        load_current=n.current,
        credential_reference=n.installation.credential_reference,
    )(message, n.objects.read(message.object_key), delivery)
    return outputs


@pytest.mark.postgres
@pytest.mark.parametrize("role", ["source-runtime", "identity-repair-redrive"])
def test_gateway_original_complete_context_select_only_and_exact_correction(tmp_path, role):
    with native(tmp_path) as n:
        g = gateway(n)

        def readonly():
            connection = n.connection(role)()
            connection.execute("SET TRANSACTION READ ONLY")
            return connection

        # Read-only transactions also reject accidental FOR UPDATE / FOR SHARE replay locks.
        # READY and a full selected MESSAGE_CREATE are actual rawV3 provider JSON captures.
        assert len(decode(n, n.raw_broker.messages[-1], connect=readonly)) == 1
        message = {**_message(timestamp=(NOW - timedelta(hours=1)).isoformat()), "guild_id": GUILD}
        dispatch(g, {"op": 0, "t": "MESSAGE_CREATE", "s": 2, "d": message}, 0.2)
        wire = n.raw_broker.messages[-1]
        original = deserialize_raw_capture_message(wire)
        normalizer = PersistedDiscordGatewayRawNormalizerV1(
            read_connect=readonly,
            load_current=n.current,
            credential_reference=n.installation.credential_reference,
        )
        delivery = RawDeliveryV1(
            stream_name=original.stream_name, partition=0, offset=2, message=wire
        )
        for changed in (
            {"captured_at": original.captured_at + timedelta(microseconds=1)},
            {"installation_generation": 99},
            {"tenant_id": "foreign"},
        ):
            with pytest.raises(
                (PermissionError, ValueError, RuntimeError, SourceMalformedResponse)
            ):
                normalizer(
                    original.model_copy(update=changed),
                    n.objects.read(original.object_key),
                    delivery,
                )
        (output,) = normalizer(original, n.objects.read(original.object_key), delivery)
        snapshot = deserialize_normalized_envelope(output.payload).root
        assert snapshot.normalized_at == NOW + timedelta(seconds=0.2)
        assert snapshot.payload.content == message["content"]
        assert output.stream_name == "fyralis.v1.normalized.discord"
        # Corrupted durable witnesses never become substitute replay authority. Preserve and
        # restore this disposable fixture's original fields before exact-wire correction.
        key = (
            original.tenant_id,
            original.source_instance_id,
            original.connector_installation_id,
            original.installation_generation,
            original.capture_id,
        )
        where = (
            " WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s"
            " AND installation_generation=%s AND capture_id=%s"
        )
        with psycopg.connect(n.dsn) as c:
            saved = c.execute(
                "SELECT receipt_digest,cursor_before,status FROM "
                "connector_runtime.raw_capture_attempts" + where,
                key,
            ).fetchone()
        for column, value, expected in (
            ("receipt_digest", "0" * 64, saved[0]),
            ("cursor_before", None, saved[1]),
        ):
            with psycopg.connect(n.dsn) as c:
                c.execute(
                    "UPDATE connector_runtime.raw_capture_attempts SET " + column + "=%s" + where,
                    (value, *key),
                )
            with pytest.raises(SourceMalformedResponse):
                normalizer(original, n.objects.read(original.object_key), delivery)
            with psycopg.connect(n.dsn) as c:
                c.execute(
                    "UPDATE connector_runtime.raw_capture_attempts SET " + column + "=%s" + where,
                    (expected, *key),
                )
        assert normalizer(original, n.objects.read(original.object_key), delivery) == (output,)
        # A contradictory status-only regression is conservative availability containment:
        # immutable command/receipt/body remain exact, so HOLD; never publish or ACK it.
        from fyralis.app.raw_normalizer import (
            RawNormalizerRegistrationV1,
            RawNormalizerWorker,
            StaticRawNormalizerRegistry,
        )
        from fyralis.connectors.runtime import InMemoryNormalizationBroker

        class Retained:
            def __init__(self):
                self.commits = []

            def poll(self):
                return delivery if not self.commits else None

            def commit(self, receipt):
                self.commits.append(receipt)

            def retry_uncommitted(self, original):
                assert not self.commits and original == delivery

        consumer = Retained()
        broker = InMemoryNormalizationBroker()
        worker = RawNormalizerWorker(
            consumer=consumer,
            objects=n.objects,
            broker=broker,
            registry=StaticRawNormalizerRegistry(
                (
                    RawNormalizerRegistrationV1(
                        source="discord",
                        ingress_kinds=frozenset({"discord_gateway"}),
                        normalizer=normalizer,
                    ),
                )
            ),
        )
        with psycopg.connect(n.dsn) as c:
            c.execute(
                "UPDATE connector_runtime.raw_capture_attempts SET status='custody_recorded'"
                + where,
                key,
            )
        assert worker.process_one() is None
        assert not consumer.commits and not broker.messages
        with psycopg.connect(n.dsn) as c:
            c.execute(
                "UPDATE connector_runtime.raw_capture_attempts SET status=%s" + where,
                (saved[2], *key),
            )
        assert worker.process_one() is not None
        assert len(consumer.commits) == 1 and broker.messages == (output,)
        g.close(now=NOW + timedelta(seconds=1))


def canonical_boundary(n):
    from fyralis.app.discord_gateway_ingestion import DiscordGatewayLifecycleControlHandlerV2
    from fyralis.app.evidence_coordinator import StaticEvidenceCapabilityRegistry
    from tests.app import test_discord_native_prethink_postgres as p

    clock = p.FrozenClock(NOW + timedelta(minutes=2))
    ledger, reader = (
        p.EvidenceLedger(n.canonical, clock=clock),
        p.EvidenceLedger(n.authority, clock=clock),
    )
    descriptor = reader.register_source(
        p.SourceDescriptor(
            tenant_id=n.selected.authority.tenant_id,
            source_instance_id=n.selected.authority.source_instance_id,
            source_type="discord",
            descriptor_version=1,
            revision_capability=p.RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            semantic_role="selected channel message",
            authority_notes="native current exact selection",
            freshness_notes="REST plus original Gateway selected frame",
        )
    )
    coordinator = p.IngestionCoordinator(
        n.canonical, ledger, clock=clock.now, accepted_normalizer_version="discord-native-v2"
    )
    projector = p.ManagedNativeChatAuthorizationProjectorV2(n.authority, n.trusted)
    registration = p.EvidenceCapabilityRegistrationV1(
        source="discord",
        accepted_normalizer_version="discord-native-v2",
        authority_loader=lambda _: p.current_managed_chat_authority_v2(n.authority, n.trusted),
        descriptor_loader=lambda _: descriptor,
        coordinator=lambda delivery, grant, active_descriptor: (
            coordinator.coordinate_native_chat_v1(
                delivery, authority=grant, active_descriptor=active_descriptor
            )
        ),
        authority_observer=projector.observe,
    )
    registry = StaticEvidenceCapabilityRegistry((registration,))
    control = DiscordGatewayLifecycleControlHandlerV2(
        connect=n.authority,
        load_current=n.current,
        reader=n.objects,
        credential_reference=n.installation.credential_reference,
    )
    offsets = {"normalized": 0, "control": 0}

    def ingest(output):
        kind = "control" if ".control." in output.stream_name else "normalized"
        offset = offsets[kind]
        offsets[kind] += 1
        consumer = p._EvidenceConsumer(
            RawDeliveryV1(
                stream_name=output.stream_name, partition=0, offset=offset, message=output.payload
            )
        )
        outcome = p.EvidenceCoordinatorWorker(
            consumer=consumer,
            registry=registry,
            non_evidence_store=p.PostgresPipelineDeliveryStore(n.canonical, clock=clock.now),
            cluster_id="discord-gateway-native",
            control_handlers={"discord": control},
        ).process_one()
        assert len(consumer.commits) == 1
        return outcome

    prethink = p.ManagedSourcePreThinkWorker(
        n.authority,
        tenant_id="tenant-atlas",
        source_instance_id=n.selected.authority.source_instance_id,
        connector_installation_id=n.selected.authority.connector_installation_id,
        source_type="discord",
        clock=clock,
        load_chat_authority=n.trusted,
    )
    principal = p.PrincipalContext(
        tenant_id=n.selected.authority.tenant_id,
        principal_id=p.PrincipalId("discord-ingestion"),
        compartments=n.selected.trusted_authority()
        .accepted_references[0]
        .access.required_compartments,
        policy_version=1,
    )
    return SimpleNamespace(**locals())


@pytest.mark.postgres
def test_rest_then_gateway_same_body_is_one_canonical_digest_and_full_create_ready(tmp_path):
    from fyralis.app.source_activation_discord import (
        DISCORD_MANAGED_PRODUCER_VERSIONS,
        PersistedDiscordRestRawNormalizerV1,
    )

    with native(tmp_path) as n:
        b = canonical_boundary(n)
        wire = n.raw_broker.messages[0]
        raw = deserialize_raw_capture_message(wire)
        (output,) = PersistedDiscordRestRawNormalizerV1(
            state=n.state,
            load_current=n.current,
            producer_versions=DISCORD_MANAGED_PRODUCER_VERSIONS,
            credential_reference=n.installation.credential_reference,
            read_connect=n.source,
            maximum_concurrent_leases=2,
        )(
            raw,
            n.objects.read(raw.object_key),
            RawDeliveryV1(stream_name=raw.stream_name, partition=0, offset=0, message=wire),
        )
        assert b.ingest(output).outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
        assert b.prethink.process_one()["ready"] == 1
        with n.authority() as c:
            first = c.execute(
                "SELECT evidence_id,stable_payload_digest FROM evidence.items"
            ).fetchall()
        assert (
            len(first) == 1 and b.reader.get("tenant-atlas", first[0][0], b.principal) is not None
        )
        g = gateway(n)
        dispatch(
            g,
            {
                "op": 0,
                "t": "MESSAGE_CREATE",
                "s": 2,
                "d": {
                    **_message(timestamp=(NOW - timedelta(hours=1)).isoformat()),
                    "guild_id": GUILD,
                },
            },
            0.2,
        )
        (gateway_output,) = decode(n, n.raw_broker.messages[-1], offset=2)
        assert b.ingest(gateway_output).outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
        b.prethink.process_one()
        with n.authority() as c:
            assert (
                c.execute("SELECT evidence_id,stable_payload_digest FROM evidence.items").fetchall()
                == first
            )
        assert b.reader.get("tenant-atlas", first[0][0], b.principal) is not None
        # A different full selected creation reaches raw replay, sole writer and currentREADY.
        created = _message(timestamp=(NOW - timedelta(minutes=1)).isoformat())
        created["id"] = str(int(created["id"]) + 1)
        created["content"] = "A second selected Gateway message"
        dispatch(
            g, {"op": 0, "t": "MESSAGE_CREATE", "s": 3, "d": {**created, "guild_id": GUILD}}, 0.3
        )
        (full,) = decode(n, n.raw_broker.messages[-1], offset=3)
        assert b.ingest(full).outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
        assert b.prethink.process_one()["ready"] >= 1
        with n.authority() as c:
            ids = c.execute("SELECT evidence_id FROM evidence.items").fetchall()
        assert len(ids) == 2
        assert all(b.reader.get("tenant-atlas", row[0], b.principal) is not None for row in ids)
        g.close(now=NOW + timedelta(seconds=1))


def hydrate(n, message, at):
    from fyralis.app.discord_gateway_hydration import (
        DiscordMessageHydrationHttpV1,
        normalize_discord_hydration_body_v1,
    )
    from fyralis.connectors.runtime import RawCaptureCommandV3, capture_raw_page_v3

    # Actual bounded HTTP GET, exact bytes sealed before the pure SDK body adapter. This
    # exercises hydration semantics only: durable scheduling/trigger replay belongs elsewhere.
    n.responses.append((200, {"Content-Type": "application/json"}, json.dumps(message).encode()))
    http = DiscordMessageHydrationHttpV1(
        selection=n.selected,
        load_current=n.current,
        resolve_token=lambda selected: resolve_discord_selection_credential_v1(
            n.config, selected, store=n.store, tenant_id="tenant-atlas"
        ),
        limits=n.config.http_limits,
        base_url=n.base_url,
    )
    raw = http.fetch(channel_id=ENGINEERING, message_id=message["id"])
    command = RawCaptureCommandV3(
        tenant_id=n.selected.authority.tenant_id,
        source_instance_id=n.selected.authority.source_instance_id,
        connector_installation_id=n.selected.authority.connector_installation_id,
        installation_generation=n.selected.authority.installation_generation,
        capture_id=__import__("hashlib")
        .sha256(f"hydration-core/{message['id']}/{at}".encode())
        .hexdigest()[:32],
        captured_at=NOW + timedelta(seconds=at),
        ingress_kind="discord_hydration",
        resource_kind="channel_message",
        resource_id=f"hydration-core:{ENGINEERING}:{message['id']}",
        stream_name="fyralis.v1.raw.discord",
    )
    page = SimpleNamespace(
        installation_generation=command.installation_generation,
        raw_response=raw,
        raw_digest=__import__("hashlib").sha256(raw).hexdigest(),
    )
    capture_raw_page_v3(command, page, objects=n.objects, broker=n.raw_broker)
    wire = n.raw_broker.messages[-1]
    captured = deserialize_raw_capture_message(wire)
    delivery = RawDeliveryV1(
        stream_name=captured.stream_name,
        partition=0,
        offset=len(n.raw_broker.messages) - 1,
        message=wire,
    )
    (result,) = normalize_discord_hydration_body_v1(
        n.selected, captured, raw, delivery, channel_id=ENGINEERING, message_id=message["id"]
    )
    return result


@pytest.mark.postgres
def test_gateway_partial_retraction_then_fresh_full_body_restores_current_access(tmp_path):
    from fyralis.app.discord_gateway_ingestion import DiscordGatewayControlV2

    with native(tmp_path) as n:
        b = canonical_boundary(n)
        g = gateway(n)
        original = {**_message(timestamp=(NOW - timedelta(hours=1)).isoformat()), "guild_id": GUILD}
        dispatch(g, {"op": 0, "t": "MESSAGE_CREATE", "s": 2, "d": original}, 0.2)
        (full,) = decode(n, n.raw_broker.messages[-1], offset=2)
        assert b.ingest(full).outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
        assert b.prethink.process_one()["ready"] == 1
        with n.authority() as c:
            (evidence_id,) = c.execute("SELECT evidence_id FROM evidence.items").fetchone()
        assert b.reader.get("tenant-atlas", evidence_id, b.principal) is not None
        dispatch(
            g,
            {
                "op": 0,
                "t": "MESSAGE_UPDATE",
                "s": 3,
                "d": {
                    "id": original["id"],
                    "guild_id": GUILD,
                    "channel_id": ENGINEERING,
                    "content": "partial lacks full fields",
                },
            },
            0.3,
        )
        (partial,) = decode(n, n.raw_broker.messages[-1], offset=3)
        control = DiscordGatewayControlV2.model_validate_json(partial.payload, strict=True)
        assert control.captured_at == NOW + timedelta(seconds=0.3)
        forged = control.model_copy(
            update={"captured_at": control.captured_at + timedelta(microseconds=1)}
        )
        with pytest.raises(PermissionError, match="exact original"):
            b.control(forged.model_dump_json().encode())
        assert b.reader.get("tenant-atlas", evidence_id, b.principal) is not None
        # A full snapshot and restrictive observation may share the original microsecond.
        # The restrictive observation must win this tie, independently of topic ordering.
        assert b.ingest(hydrate(n, original, 0.3)).outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
        assert b.ingest(partial).outcome == "CONTROL_COMPLETE"
        assert b.reader.get("tenant-atlas", evidence_id, b.principal) is None
        # A previously accepted full snapshot has an older original observation clock;
        # replay cannot restore access after the later partial observation.
        assert b.ingest(full).outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
        assert b.reader.get("tenant-atlas", evidence_id, b.principal) is None
        with n.authority() as c:
            assert c.execute(
                "SELECT lifecycle_state FROM ingestion.item_lifecycle_heads"
            ).fetchone() == ("retracted",)
        refreshed = hydrate(n, original, 0.4)
        assert b.ingest(refreshed).outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
        b.prethink.process_one()
        assert b.reader.get("tenant-atlas", evidence_id, b.principal) is not None
        # Control and normalized topics may interleave. The exact older partial remains
        # terminal after a newer full hydration; its replay must not poison control intake.
        assert b.ingest(partial).outcome == "CONTROL_COMPLETE"
        assert b.reader.get("tenant-atlas", evidence_id, b.principal) is not None
        from fyralis.app.authorization import (
            AuthorizationCoordinator,
            ItemLifecycleAuthorizationV1,
            ScopeAuthorizationV1,
        )

        item_key = f"guild:{GUILD}:channel:{ENGINEERING}:message:{original['id']}"
        for sequence, event, at, data in (
            (4, "MESSAGE_DELETE", 0.5, {"id": original["id"]}),
            (5, "MESSAGE_DELETE_BULK", 0.7, {"ids": [original["id"]]}),
        ):
            dispatch(
                g,
                {
                    "op": 0,
                    "t": event,
                    "s": sequence,
                    "d": {"guild_id": GUILD, "channel_id": ENGINEERING, **data},
                },
                at,
            )
            (deletion,) = decode(
                n, n.raw_broker.messages[-1], offset=len(n.raw_broker.messages) - 1
            )
            assert b.ingest(deletion).outcome == "CONTROL_COMPLETE"
            assert b.reader.get("tenant-atlas", evidence_id, b.principal) is None
            assert (
                b.ingest(hydrate(n, original, at + 0.1)).outcome
                == "EVIDENCE_STORED_PENDING_GROUNDING"
            )
            with n.authority() as c:
                assert c.execute(
                    "SELECT lifecycle_state FROM ingestion.item_lifecycle_heads "
                    "WHERE source_item_key=%s",
                    (item_key,),
                ).fetchone() == ("deleted",)
        writer = AuthorizationCoordinator(n.authority)
        common = dict(
            tenant_id=n.selected.authority.tenant_id,
            source_instance_id=n.selected.authority.source_instance_id,
        )
        writer.record_item_lifecycle(
            ItemLifecycleAuthorizationV1(
                **common,
                source_item_key=item_key,
                authority_version=int(NOW.timestamp()) * 1000000 + 1000001,
                lifecycle_state="moved",
                destination_reference_namespace="source.item.key",
                destination_reference_value="reviewed-destination",
            )
        )
        assert b.ingest(hydrate(n, original, 1.1)).outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
        with n.authority() as c:
            assert c.execute(
                "SELECT lifecycle_state FROM ingestion.item_lifecycle_heads "
                "WHERE source_item_key=%s",
                (item_key,),
            ).fetchone() == ("moved",)
        writer.record_scope_access(
            ScopeAuthorizationV1(
                **common,
                scope_kind="primary",
                reference_namespace="discord.channel.identity.v1",
                reference_value=json.dumps([GUILD, ENGINEERING], separators=(",", ":")),
                authority_version=int(NOW.timestamp()) * 1000000 + 1200001,
                access_state="revoked",
                required_compartments=frozenset(),
                installation_generation=n.selected.authority.installation_generation,
            )
        )
        assert b.ingest(hydrate(n, original, 1.3)).outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
        with n.authority() as c:
            assert c.execute(
                "SELECT access_state FROM ingestion.scope_authorization_heads "
                "WHERE scope_kind='primary'"
            ).fetchone() == ("revoked",)
        assert b.reader.get("tenant-atlas", evidence_id, b.principal) is None
        g.close(now=NOW + timedelta(seconds=2))
