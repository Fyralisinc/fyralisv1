from __future__ import annotations

import base64
import hashlib
from datetime import UTC, datetime

import pytest

from fyralis.connectors.telegram import (
    PostgresTelegramLifecycleState,
    TelegramLifecycleDimensionV1,
    TelegramLifecycleMutationV1,
    TelegramLifecycleResourceV1,
    TelegramNormalizationError,
    classify_telegram_inert_result_v1,
    classify_telegram_message_page_v1,
    normalize_telegram_lifecycle_updates_v1,
    normalize_telegram_raw_page_v1,
    telegram_authority_digest_v1,
)
from fyralis.connectors.telegram.errors import TelegramAcquisitionError
from tests.connectors.test_telegram_normalization import (
    _bundle,
    _canonical,
    _configuration,
    _provider,
)

NOW = datetime(2026, 10, 29, 18, 0, tzinfo=UTC)


def _lifecycle_bundle(
    events: list[dict[str, object]], *, messages: list[object] | None = None
) -> bytes:
    configuration = _configuration()
    provider: dict[str, object] = {
        "events": events,
        "schema_version": "telegram-selected-lifecycle-page-v1",
        "transport_sequence": "updates:lifecycle:31",
    }
    if messages is not None:
        provider.update(
            {
                "messages": messages,
                "native_responses": [],
                "schema_version": "telegram-selected-native-page-v2",
            }
        )
    provider_raw = _canonical(provider)
    process = {
        "account_user_id": configuration.expected_account_user_id,
        "chat_id": None,
        "chat_ids": sorted({int(item["chat_id"]) for item in events}),
        "complete": True,
        "item_count": len(events) + len(messages or []),
        "method": "update_batch",
        "next_cursor": None,
        "protocol_version": 1,
        "provider_payload_base64": base64.b64encode(provider_raw).decode(),
        "provider_payload_sha256": hashlib.sha256(provider_raw).hexdigest(),
        "request_cursor": "updates:30",
    }
    process_raw = _canonical(process)
    return _canonical(
        {
            "account_user_id": configuration.expected_account_user_id,
            "authority_digest": telegram_authority_digest_v1(configuration),
            "chat_id": None,
            "complete": True,
            "custody_kind": "updates",
            "installation_generation": configuration.installation_generation,
            "next_cursor": None,
            "process_response_base64": base64.b64encode(process_raw).decode(),
            "process_response_sha256": hashlib.sha256(process_raw).hexdigest(),
            "request_cursor": "updates:30",
            "schema_version": "telegram-raw-page-v1",
        }
    )


def test_native_update_page_can_carry_messages_and_exact_lifecycle_controls() -> None:
    event = {
        "chat_id": -100103,
        "dimension": "existence",
        "lifecycle_state": "deleted",
        "related_chat_id": None,
        "resource_id": 7999,
        "resource_kind": "message",
    }
    messages = _provider()["messages"]
    assert isinstance(messages, list)
    bundle = _lifecycle_bundle([event], messages=messages)

    dossier = normalize_telegram_raw_page_v1(bundle, _configuration())
    mutations = normalize_telegram_lifecycle_updates_v1(
        bundle, _configuration(), collection_version=31
    )

    assert len(dossier.messages) == 3
    assert len(mutations) == 1
    assert mutations[0].resource_id == 7999


def _mutation(
    dimension: TelegramLifecycleDimensionV1,
    state: str,
    *,
    version: int,
    digest: str = "a" * 64,
    resource: TelegramLifecycleResourceV1 = TelegramLifecycleResourceV1.MESSAGE,
    resource_id: int = 7002,
    related_chat_id: int | None = None,
) -> TelegramLifecycleMutationV1:
    return TelegramLifecycleMutationV1(
        account_user_id=900000001,
        resource_kind=resource,
        chat_id=-100103,
        resource_id=resource_id,
        dimension=dimension,
        collection_version=version,
        lifecycle_state=state,
        basis="exact_update",
        fact_digest=digest,
        related_chat_id=related_chat_id,
    )


def test_message_page_classifies_independent_domains_without_inferring_absence() -> None:
    configuration = _configuration()
    dossier = normalize_telegram_raw_page_v1(_bundle(), configuration)

    mutations = classify_telegram_message_page_v1(dossier, configuration, collection_version=11)

    message = dossier.messages[1]
    indexed = {(item.resource_kind, item.resource_id, item.dimension): item for item in mutations}
    assert (
        indexed[
            (
                TelegramLifecycleResourceV1.MESSAGE,
                7002,
                TelegramLifecycleDimensionV1.CONTENT,
            )
        ].fact_digest
        == message.content_revision_sha256
    )
    assert (
        indexed[
            (
                TelegramLifecycleResourceV1.MESSAGE,
                7002,
                TelegramLifecycleDimensionV1.RELATIONSHIP,
            )
        ].fact_digest
        == message.relationship_revision_sha256
    )
    assert (
        indexed[
            (
                TelegramLifecycleResourceV1.MESSAGE,
                7002,
                TelegramLifecycleDimensionV1.INTERACTION,
            )
        ].fact_digest
        == message.interaction_revision_sha256
    )
    assert (
        indexed[
            (
                TelegramLifecycleResourceV1.DIALOG,
                -100103,
                TelegramLifecycleDimensionV1.ACCESS,
            )
        ].lifecycle_state
        == "active"
    )
    assert not any(item.lifecycle_state in {"deleted", "revoked"} for item in mutations)

    assert classify_telegram_inert_result_v1("collection_absence") == ()
    assert classify_telegram_inert_result_v1("ambiguous_provider_error") == ()


def test_history_live_overlap_and_text_edits_preserve_unaffected_lifecycle_domains() -> None:
    configuration = _configuration()
    first = normalize_telegram_raw_page_v1(_bundle(), configuration)
    volatile = _provider()
    volatile["transport_sequence"] = "updates:synthetic:999"
    second = normalize_telegram_raw_page_v1(_bundle(volatile, method="update_batch"), configuration)

    first_facts = classify_telegram_message_page_v1(first, configuration, collection_version=30)
    second_facts = classify_telegram_message_page_v1(second, configuration, collection_version=30)
    assert first_facts == second_facts

    edited_payload = _provider()
    edited_payload["messages"][0]["text"] = "Café launch links revised runbook"
    edited = normalize_telegram_raw_page_v1(_bundle(edited_payload), configuration)
    edited_facts = classify_telegram_message_page_v1(edited, configuration, collection_version=30)
    before = {(item.resource_id, item.dimension): item.fact_digest for item in first_facts}
    after = {(item.resource_id, item.dimension): item.fact_digest for item in edited_facts}
    assert (
        before[(7002, TelegramLifecycleDimensionV1.CONTENT)]
        != after[(7002, TelegramLifecycleDimensionV1.CONTENT)]
    )
    assert (
        before[(7002, TelegramLifecycleDimensionV1.RELATIONSHIP)]
        == after[(7002, TelegramLifecycleDimensionV1.RELATIONSHIP)]
    )
    assert (
        before[(7002, TelegramLifecycleDimensionV1.INTERACTION)]
        == after[(7002, TelegramLifecycleDimensionV1.INTERACTION)]
    )
    assert (
        before[(7002, TelegramLifecycleDimensionV1.MEDIA)]
        == after[(7002, TelegramLifecycleDimensionV1.MEDIA)]
    )


def test_dimension_contract_covers_delete_migration_topic_media_and_rejects_bad_pairs() -> None:
    deleted = _mutation(TelegramLifecycleDimensionV1.EXISTENCE, "deleted", version=12)
    migrated = _mutation(
        TelegramLifecycleDimensionV1.MIGRATION,
        "migrated",
        version=13,
        resource=TelegramLifecycleResourceV1.DIALOG,
        resource_id=-100103,
        related_chat_id=-100203,
    )
    closed = _mutation(
        TelegramLifecycleDimensionV1.STATE,
        "closed",
        version=14,
        resource=TelegramLifecycleResourceV1.TOPIC,
        resource_id=6900,
    )
    unavailable = _mutation(
        TelegramLifecycleDimensionV1.MEDIA,
        "unavailable",
        version=15,
    )
    alias = _mutation(
        TelegramLifecycleDimensionV1.ALIAS,
        "current",
        version=16,
        resource=TelegramLifecycleResourceV1.DIALOG,
        resource_id=-100103,
    )

    assert deleted.lifecycle_state == "deleted"
    assert migrated.related_chat_id == -100203
    assert closed.lifecycle_state == "closed"
    assert unavailable.lifecycle_state == "unavailable"
    assert alias.lifecycle_state == "current"
    with pytest.raises(ValueError, match="resource and dimension"):
        _mutation(
            TelegramLifecycleDimensionV1.ACCESS,
            "revoked",
            version=17,
            resource=TelegramLifecycleResourceV1.MESSAGE,
        )


def test_exact_custodied_control_updates_classify_without_guessing_deletion() -> None:
    events = [
        {
            "chat_id": -100103,
            "dimension": "existence",
            "lifecycle_state": "deleted",
            "related_chat_id": None,
            "resource_id": 7002,
            "resource_kind": "message",
        },
        {
            "chat_id": -100103,
            "dimension": "migration",
            "lifecycle_state": "migrated",
            "related_chat_id": -100203,
            "resource_id": -100103,
            "resource_kind": "dialog",
        },
    ]

    mutations = normalize_telegram_lifecycle_updates_v1(
        _lifecycle_bundle(events), _configuration(), collection_version=31
    )

    assert [(item.dimension, item.lifecycle_state) for item in mutations] == [
        (TelegramLifecycleDimensionV1.MIGRATION, "migrated"),
        (TelegramLifecycleDimensionV1.EXISTENCE, "deleted"),
    ]
    assert all(item.basis == "exact_update" for item in mutations)

    changed = list(events)
    changed[0] = {**changed[0], "unexpected": True}
    with pytest.raises(TelegramNormalizationError, match="fields"):
        normalize_telegram_lifecycle_updates_v1(
            _lifecycle_bundle(changed), _configuration(), collection_version=31
        )


def test_lifecycle_heads_are_independent_monotonic_idempotent_and_generation_fenced(
    connection_factory,
) -> None:
    configuration = _configuration()
    store = PostgresTelegramLifecycleState(connection_factory)
    store.register_configuration(configuration, now=NOW)

    content = _mutation(TelegramLifecycleDimensionV1.CONTENT, "current", version=3)
    interaction = _mutation(
        TelegramLifecycleDimensionV1.INTERACTION,
        "current",
        version=3,
        digest="b" * 64,
    )
    first = store.apply(configuration, content, observed_at=NOW)
    replay = store.apply(configuration, content, observed_at=NOW)
    store.apply(configuration, interaction, observed_at=NOW)
    stale = store.apply(
        configuration,
        _mutation(TelegramLifecycleDimensionV1.CONTENT, "current", version=2),
        observed_at=NOW,
    )

    assert first.changed is True
    assert replay.changed is False
    assert stale.changed is False
    assert stale.current == first.current
    assert (
        store.current(
            configuration,
            resource_kind=TelegramLifecycleResourceV1.MESSAGE,
            chat_id=-100103,
            resource_id=7002,
            dimension=TelegramLifecycleDimensionV1.INTERACTION,
        )
        is not None
    )
    with pytest.raises(TelegramAcquisitionError, match="same collection version"):
        store.apply(
            configuration,
            _mutation(
                TelegramLifecycleDimensionV1.CONTENT,
                "current",
                version=3,
                digest="c" * 64,
            ),
            observed_at=NOW,
        )

    replacement = configuration.model_copy(update={"installation_generation": 8})
    store.register_configuration(replacement, now=NOW)
    with pytest.raises(TelegramAcquisitionError, match="authority is not current"):
        store.apply(
            configuration,
            _mutation(TelegramLifecycleDimensionV1.CONTENT, "current", version=4),
            observed_at=NOW,
        )


def test_exact_restrictive_facts_drive_message_snapshot_while_closed_topic_is_retained(
    connection_factory,
) -> None:
    configuration = _configuration()
    dossier = normalize_telegram_raw_page_v1(_bundle(), configuration)
    store = PostgresTelegramLifecycleState(connection_factory)
    store.register_configuration(configuration, now=NOW)
    for mutation in classify_telegram_message_page_v1(
        dossier, configuration, collection_version=20
    ):
        store.apply(configuration, mutation, observed_at=NOW)
    store.apply(
        configuration,
        _mutation(
            TelegramLifecycleDimensionV1.STATE,
            "closed",
            version=21,
            resource=TelegramLifecycleResourceV1.TOPIC,
            resource_id=6900,
        ),
        observed_at=NOW,
    )

    closed = store.message_access_snapshot(
        configuration, chat_id=-100103, message_id=7002, topic_root_message_id=6900
    )
    assert closed.topic_state == "closed"
    assert closed.access_state == "active"

    store.apply(
        configuration,
        _mutation(
            TelegramLifecycleDimensionV1.MEDIA,
            "unavailable",
            version=21,
            digest="e" * 64,
        ),
        observed_at=NOW,
    )
    unavailable = store.message_access_snapshot(
        configuration, chat_id=-100103, message_id=7002, topic_root_message_id=6900
    )
    assert unavailable.media_state == "unavailable"
    assert unavailable.access_state == "active"  # the unavailable child does not erase its parent

    store.apply(
        configuration,
        _mutation(
            TelegramLifecycleDimensionV1.STATE,
            "deleted",
            version=22,
            resource=TelegramLifecycleResourceV1.TOPIC,
            resource_id=6900,
            digest="f" * 64,
        ),
        observed_at=NOW,
    )
    topic_deleted = store.message_access_snapshot(
        configuration, chat_id=-100103, message_id=7002, topic_root_message_id=6900
    )
    assert topic_deleted.topic_state == "deleted"
    assert topic_deleted.access_state == "restricted"

    store.apply(
        configuration,
        _mutation(
            TelegramLifecycleDimensionV1.STATE,
            "active",
            version=23,
            resource=TelegramLifecycleResourceV1.TOPIC,
            resource_id=6900,
            digest="1" * 64,
        ),
        observed_at=NOW,
    )
    store.apply(
        configuration,
        _mutation(
            TelegramLifecycleDimensionV1.ACCESS,
            "revoked",
            version=24,
            resource=TelegramLifecycleResourceV1.DIALOG,
            resource_id=-100103,
            digest="2" * 64,
        ),
        observed_at=NOW,
    )
    dialog_revoked = store.message_access_snapshot(
        configuration, chat_id=-100103, message_id=7002, topic_root_message_id=6900
    )
    assert dialog_revoked.dialog_state == "revoked"
    assert dialog_revoked.access_state == "restricted"

    store.apply(
        configuration,
        _mutation(
            TelegramLifecycleDimensionV1.ACCESS,
            "active",
            version=25,
            resource=TelegramLifecycleResourceV1.DIALOG,
            resource_id=-100103,
            digest="3" * 64,
        ),
        observed_at=NOW,
    )
    store.apply(
        configuration,
        _mutation(TelegramLifecycleDimensionV1.EXISTENCE, "deleted", version=26),
        observed_at=NOW,
    )
    deleted = store.message_access_snapshot(
        configuration, chat_id=-100103, message_id=7002, topic_root_message_id=6900
    )
    assert deleted.message_state == "deleted"
    assert deleted.access_state == "restricted"

    store.apply(
        configuration,
        _mutation(
            TelegramLifecycleDimensionV1.MIGRATION,
            "migrated",
            version=27,
            resource=TelegramLifecycleResourceV1.DIALOG,
            resource_id=-100103,
            related_chat_id=-100203,
        ),
        observed_at=NOW,
    )
    migrated = store.message_access_snapshot(
        configuration, chat_id=-100103, message_id=7002, topic_root_message_id=6900
    )
    assert migrated.migrated_to_chat_id == -100203
