"""Bounded TDLib deletion slices through actual RawV3/native control/current roles."""

from __future__ import annotations

import base64
import copy
import hashlib
import json
from datetime import timedelta

import pytest

from fyralis.app.authorization import AuthorizationCoordinator
from fyralis.app.raw_normalizer import (
    RawNormalizerRegistrationV1,
    RawNormalizerWorker,
    StaticRawNormalizerRegistry,
)
from fyralis.app.telegram_managed_lifecycle import TelegramManagedLifecycleControlHandlerV2
from fyralis.connectors.runtime import (
    InMemoryNormalizationBroker,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    RawCaptureCommandV3,
    RawDeliveryV1,
    capture_raw_page_v3,
)
from fyralis.connectors.telegram.custody import telegram_raw_page_bundle_v1
from fyralis.connectors.telegram.managed import (
    TelegramManagedControlV2,
    TelegramManagedRawNormalizerV2,
)
from fyralis.connectors.telegram.types import TelegramRawPageResponseV1
from tests.app.test_jira_v3_ingestion_capability import _RawConsumer
from tests.app.test_telegram_managed_native import VERSIONS
from tests.app.test_telegram_native_prethink_postgres import _exercise_telegram_native_boundary
from tests.connectors.test_chat_native_transport import Page
from tests.connectors.test_telegram_update_batch_bounds import (
    CountingTDLib,
    acquisition,
    deletion,
    payload,
)


@pytest.mark.postgres
def test_split_original_delete_all_existing_items_rawv3_current_denial_and_idempotent_replay(
    tmp_path, monkeypatch
):
    def exercise(
        *,
        capture,
        provider,
        ready,
        clock,
        configuration,
        authority,
        evidence,
        reader,
        publication,
        principal,
        load_chat,
        control_wires,
    ):
        body = provider["messages"][0]
        provider["messages"] = [
            dict(copy.deepcopy(body), id=identity) for identity in (7002, 7003, 7004)
        ]
        clock._instant += timedelta(seconds=10)
        capture()
        ready(3)
        with authority() as c:
            rows = c.execute(
                "SELECT e.evidence_id,e.attributes,w.route_event_id FROM evidence.items e "
                "JOIN ingestion.grounding_readiness_work w USING (tenant_id,evidence_id) "
                "WHERE e.tenant_id=%s AND e.source_instance_id=%s",
                (configuration.tenant_id, configuration.source_instance_id),
            ).fetchall()
        identities = {
            int(dict(attributes)["telegram_message_id"]): (identity, route)
            for identity, attributes, route in rows
        }
        assert set(identities) == {7002, 7003, 7004}

        def current(message, allowed):
            identity, route = identities[message]
            assert (reader.get(configuration.tenant_id, identity, principal) is not None) is allowed
            assert bool(reader.get_many(configuration.tenant_id, (identity,), principal)) is allowed
            assert (
                bool(reader.visible_ids(configuration.tenant_id, (identity,), principal)) is allowed
            )
            assert (
                AuthorizationCoordinator(authority, clock=clock).route_is_currently_authorized(
                    tenant_id=configuration.tenant_id, route_event_id=route, principal=principal
                )
                is allowed
            )

        for message in identities:
            current(message, True)
        # A stricter local cap exercises slicing without increasing any installed allowance.
        bounded = configuration.model_copy(
            update={"limits": configuration.limits.model_copy(update={"max_updates_per_batch": 2})}
        )
        original = deletion(7002, 7003, 7004, 7004)
        client = CountingTDLib(updates=[original, None])
        api = acquisition(client, bounded)
        handler = TelegramManagedLifecycleControlHandlerV2(
            authority, load_chat, journal_connect=evidence
        )
        cursor = None
        deleted = set()
        controls = []
        for index in range(2):
            page = api.fetch_update_batch(cursor=cursor)
            provider_page = payload(page)
            batch = [item["resource_id"] for item in provider_page["events"]]
            assert batch == ([7002, 7003] if index == 0 else [7004])
            assert provider_page["messages"] == []
            assert (
                provider_page["native_responses"][0]["raw_sha256"]
                == hashlib.sha256(original.raw).hexdigest()
            )
            for message in batch:
                current(message, True)
            if index == 0:
                forged = copy.deepcopy(provider_page)
                forged["events"][0]["resource_id"] = 999
                provider_raw = json.dumps(forged, sort_keys=True, separators=(",", ":")).encode()
                original_response = TelegramRawPageResponseV1.model_validate_json(page.raw_response)
                altered = original_response.model_copy(
                    update={
                        "provider_payload_base64": base64.b64encode(provider_raw).decode(),
                        "provider_payload_sha256": hashlib.sha256(provider_raw).hexdigest(),
                    }
                )
                altered_raw = altered.model_dump_json().encode()
                forged_page = altered.to_page(
                    installation_generation=configuration.installation_generation,
                    raw_response=altered_raw,
                )
                bad_bundle = telegram_raw_page_bundle_v1(configuration, forged_page)
                objects, raw_broker, normalized = (
                    InMemoryRawObjectStore(),
                    InMemoryRawBroker(),
                    InMemoryNormalizationBroker(),
                )
                capture_raw_page_v3(
                    RawCaptureCommandV3(
                        tenant_id=configuration.tenant_id,
                        source_instance_id=configuration.source_instance_id,
                        connector_installation_id=configuration.connector_installation_id,
                        installation_generation=configuration.installation_generation,
                        capture_id="f" * 32,
                        ingress_kind="telegram_process",
                        resource_kind="telegram_update_batch",
                        resource_id=f"account:{configuration.expected_account_user_id}:updates",
                        stream_name="fyralis.v1.raw.telegram",
                        captured_at=clock.now(),
                    ),
                    Page(configuration.installation_generation, bad_bundle),
                    objects=objects,
                    broker=raw_broker,
                )
                consumer = _RawConsumer(
                    RawDeliveryV1(
                        stream_name="fyralis.v1.raw.telegram",
                        partition=0,
                        offset=99,
                        message=raw_broker.messages[0],
                    )
                )
                RawNormalizerWorker(
                    consumer=consumer,
                    objects=objects,
                    broker=normalized,
                    registry=StaticRawNormalizerRegistry(
                        (
                            RawNormalizerRegistrationV1(
                                source="telegram",
                                ingress_kinds=frozenset({"telegram_process"}),
                                normalizer=TelegramManagedRawNormalizerV2(
                                    configuration, producer_versions=VERSIONS
                                ),
                            ),
                        )
                    ),
                ).process_one()
                assert consumer.commits and len(normalized.messages) == 1
                assert normalized.messages[0].kind.value == "dlq"
                for message in identities:
                    current(message, True)
            clock._instant += timedelta(seconds=10)
            capture(page_override=page, control_handler=handler)
            controls.append(control_wires[-1])
            decoded = TelegramManagedControlV2.model_validate_json(controls[-1])
            assert [m.resource_id for m in decoded.mutations] == batch
            deleted.update(batch)
            for message in identities:
                current(message, message not in deleted)
            cursor = page.next_cursor
        assert cursor is None and client.polls == 1
        with authority() as c:
            before = c.execute(
                "SELECT count(*) FROM ingestion.item_lifecycle_transitions "
                "WHERE tenant_id=%s AND source_instance_id=%s AND lifecycle_state='deleted'",
                (configuration.tenant_id, configuration.source_instance_id),
            ).fetchone()
        for control in controls:
            handler(control)
        with authority() as c:
            after = c.execute(
                "SELECT count(*) FROM ingestion.item_lifecycle_transitions "
                "WHERE tenant_id=%s AND source_instance_id=%s AND lifecycle_state='deleted'",
                (configuration.tenant_id, configuration.source_instance_id),
            ).fetchone()
        assert before == after == (3,)
        assert (
            publication.claim_outbox(
                configuration.tenant_id, "deleted-slices", 10, clock.now() + timedelta(minutes=1)
            )
            == ()
        )
        assert (
            publication.claim_outbox_events(
                configuration.tenant_id,
                tuple(route for _, route in identities.values()),
                "deleted-slices",
                clock.now() + timedelta(minutes=1),
            )
            == ()
        )

    _exercise_telegram_native_boundary(tmp_path, monkeypatch, update_recovery_hook=exercise)
