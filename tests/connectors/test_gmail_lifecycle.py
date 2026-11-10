from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from fyralis.connectors.gmail import (
    GmailAcquisitionError,
    GmailHistoryPageV1,
    GmailHistoryRecordV1,
    GmailLabelChangeV1,
    GmailMailboxMutationV1,
    GmailMessageReferenceV1,
    PostgresGmailMailboxState,
    classify_gmail_history_page_v1,
)
from tests.connectors.test_gmail_custody import _configuration

NOW = datetime(2026, 10, 29, 14, 0, tzinfo=UTC)


def _page(*records: GmailHistoryRecordV1) -> GmailHistoryPageV1:
    return GmailHistoryPageV1(
        raw_response=b"synthetic-history-page",
        records=records,
        history_id="140",
    )


def test_history_classification_coalesces_to_latest_exact_message_action() -> None:
    page = _page(
        GmailHistoryRecordV1(
            history_id="110",
            messages_added=(GmailMessageReferenceV1(message_id="m-1", thread_id="t-1"),),
            labels_added=(
                GmailLabelChangeV1(message_id="m-2", thread_id="t-2", label_ids=("IMPORTANT",)),
            ),
        ),
        GmailHistoryRecordV1(
            history_id="120",
            messages_deleted=(GmailMessageReferenceV1(message_id="m-1", thread_id="t-1"),),
            labels_removed=(
                GmailLabelChangeV1(message_id="m-2", thread_id="t-2", label_ids=("INBOX",)),
            ),
        ),
        GmailHistoryRecordV1(
            history_id="130",
            messages_added=(GmailMessageReferenceV1(message_id="m-1", thread_id="t-1"),),
        ),
    )

    actions = classify_gmail_history_page_v1(page)

    assert [(item.message_id, item.action, item.history_id) for item in actions] == [
        ("m-2", "hydrate", "120"),
        ("m-1", "hydrate", "130"),
    ]


def test_history_classification_rejects_same_revision_delete_conflict() -> None:
    record = GmailHistoryRecordV1(
        history_id="120",
        messages_added=(GmailMessageReferenceV1(message_id="m-1", thread_id="t-1"),),
        messages_deleted=(GmailMessageReferenceV1(message_id="m-1", thread_id="t-1"),),
    )

    with pytest.raises(GmailAcquisitionError, match="same history revision"):
        classify_gmail_history_page_v1(_page(record))


def test_deleted_mailbox_state_requires_exact_history_delete_basis() -> None:
    with pytest.raises(ValueError, match="requires exact history deletion"):
        GmailMailboxMutationV1(
            mailbox_address="operator@example.invalid",
            message_id="message-003",
            thread_id="thread-001",
            history_id="120",
            basis="full_hydration",
            lifecycle_state="deleted",
        )


def test_mailbox_state_store_revalidates_copied_mutation(connection_factory) -> None:
    configuration = _configuration("http://127.0.0.1:43123")
    state = PostgresGmailMailboxState(connection_factory)
    state.register_configuration(configuration, now=NOW)
    active = GmailMailboxMutationV1(
        mailbox_address="operator@example.invalid",
        message_id="message-003",
        thread_id="thread-001",
        history_id="120",
        basis="full_hydration",
        lifecycle_state="active",
        label_ids=("INBOX",),
        custody_digest="a" * 64,
    )
    invalid = active.model_copy(update={"basis": "history_delete", "lifecycle_state": "deleted"})

    with pytest.raises(ValueError, match="without active custody"):
        state.apply(configuration, invalid, observed_at=NOW)


def test_mailbox_state_is_monotonic_idempotent_and_preserves_label_revisions(
    connection_factory,
) -> None:
    configuration = _configuration("http://127.0.0.1:43123")
    state = PostgresGmailMailboxState(connection_factory)
    state.register_configuration(configuration, now=NOW)
    first = GmailMailboxMutationV1(
        mailbox_address="operator@example.invalid",
        message_id="message-003",
        thread_id="thread-001",
        history_id="120",
        basis="full_hydration",
        lifecycle_state="active",
        label_ids=("INBOX",),
        custody_digest="a" * 64,
    )
    second = first.model_copy(update={"history_id": "130", "label_ids": ("IMPORTANT", "INBOX")})

    inserted = state.apply(configuration, first, observed_at=NOW)
    relabeled = state.apply(configuration, second, observed_at=NOW + timedelta(seconds=1))
    replayed = state.apply(configuration, second, observed_at=NOW + timedelta(seconds=2))
    stale = state.apply(configuration, first, observed_at=NOW + timedelta(seconds=3))

    assert inserted.changed is True
    assert relabeled.changed is True
    assert relabeled.current.label_ids == ("IMPORTANT", "INBOX")
    assert replayed.changed is False
    assert stale.changed is False
    assert stale.current == relabeled.current


def test_only_exact_delete_mutation_retires_current_mailbox_occurrence(connection_factory) -> None:
    configuration = _configuration("http://127.0.0.1:43123")
    state = PostgresGmailMailboxState(connection_factory)
    state.register_configuration(configuration, now=NOW)
    active = GmailMailboxMutationV1(
        mailbox_address="operator@example.invalid",
        message_id="message-003",
        thread_id="thread-001",
        history_id="120",
        basis="full_hydration",
        lifecycle_state="active",
        label_ids=("INBOX",),
        custody_digest="a" * 64,
    )
    deleted = GmailMailboxMutationV1(
        mailbox_address="operator@example.invalid",
        message_id="message-003",
        thread_id="thread-001",
        history_id="130",
        basis="history_delete",
        lifecycle_state="deleted",
    )
    state.apply(configuration, active, observed_at=NOW)

    receipt = state.apply(configuration, deleted, observed_at=NOW + timedelta(seconds=1))

    assert receipt.changed is True
    assert receipt.current.lifecycle_state == "deleted"
    assert receipt.current.label_ids == ()
    assert receipt.current.custody_digest is None


def test_same_history_different_content_and_thread_substitution_fail_closed(
    connection_factory,
) -> None:
    configuration = _configuration("http://127.0.0.1:43123")
    state = PostgresGmailMailboxState(connection_factory)
    state.register_configuration(configuration, now=NOW)
    active = GmailMailboxMutationV1(
        mailbox_address="operator@example.invalid",
        message_id="message-003",
        thread_id="thread-001",
        history_id="120",
        basis="full_hydration",
        lifecycle_state="active",
        label_ids=("INBOX",),
        custody_digest="a" * 64,
    )
    state.apply(configuration, active, observed_at=NOW)

    with pytest.raises(GmailAcquisitionError, match="same history ID"):
        state.apply(
            configuration,
            active.model_copy(update={"label_ids": ("IMPORTANT", "INBOX")}),
            observed_at=NOW + timedelta(seconds=1),
        )
    with pytest.raises(GmailAcquisitionError, match="thread identity changed"):
        state.apply(
            configuration,
            active.model_copy(update={"history_id": "130", "thread_id": "substituted"}),
            observed_at=NOW + timedelta(seconds=2),
        )
