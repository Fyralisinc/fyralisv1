from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import datetime
from typing import Annotated, Any, Literal, cast

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import Field, model_validator

from fyralis.connectors.runtime import AcquisitionInstallationV1, PostgresAcquisitionState
from fyralis.foundation import Contract, SourceInstanceId, TenantId

from .errors import GmailAcquisitionError
from .types import (
    GmailHistoryPageV1,
    GmailHistoryRecordV1,
    GmailInstallationConfigV1,
    gmail_authority_digest_v1,
)

ConnectionFactory = Callable[[], AbstractContextManager[Connection[Any]]]
NonBlank = Annotated[str, Field(min_length=1, max_length=4_096, pattern=r"\S")]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class GmailHistoryActionV1(Contract):
    action: Literal["hydrate", "delete"]
    history_id: NonBlank
    message_id: NonBlank
    thread_id: NonBlank

    @model_validator(mode="after")
    def history_is_decimal(self) -> GmailHistoryActionV1:
        if not self.history_id.isascii() or not self.history_id.isdigit():
            raise ValueError("Gmail history action ID must be decimal")
        return self


class GmailMailboxMutationV1(Contract):
    mailbox_address: Annotated[str, Field(min_length=3, max_length=320)]
    message_id: NonBlank
    thread_id: NonBlank
    history_id: NonBlank
    basis: Literal["full_hydration", "history_hydration", "history_delete"]
    lifecycle_state: Literal["active", "deleted"]
    label_ids: tuple[NonBlank, ...] = ()
    custody_digest: Sha256Hex | None = None

    @model_validator(mode="after")
    def state_is_exact(self) -> GmailMailboxMutationV1:
        if not self.history_id.isascii() or not self.history_id.isdigit():
            raise ValueError("Gmail mailbox-state history ID must be decimal")
        if tuple(sorted(set(self.label_ids))) != self.label_ids:
            raise ValueError("Gmail mailbox-state labels must be unique and sorted")
        if self.lifecycle_state == "active" and self.custody_digest is None:
            raise ValueError("active Gmail mailbox state requires exact custody")
        if self.lifecycle_state == "active" and self.basis == "history_delete":
            raise ValueError("active Gmail mailbox state cannot use a deletion basis")
        if self.lifecycle_state == "deleted" and (
            self.basis != "history_delete" or self.label_ids or self.custody_digest is not None
        ):
            raise ValueError(
                "deleted Gmail mailbox state requires exact history deletion without active custody"
            )
        return self


class GmailMailboxStateV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: Annotated[int, Field(ge=1)]
    mailbox_address: Annotated[str, Field(min_length=3, max_length=320)]
    message_id: NonBlank
    thread_id: NonBlank
    history_id: NonBlank
    basis: Literal["full_hydration", "history_hydration", "history_delete"]
    lifecycle_state: Literal["active", "deleted"]
    label_ids: tuple[NonBlank, ...]
    custody_digest: Sha256Hex | None
    revision_digest: Sha256Hex
    observed_at: datetime

    @model_validator(mode="after")
    def state_is_canonical(self) -> GmailMailboxStateV1:
        if self.observed_at.tzinfo is None or self.observed_at.utcoffset() is None:
            raise ValueError("Gmail mailbox-state clock must be timezone-aware")
        mutation = GmailMailboxMutationV1(
            mailbox_address=self.mailbox_address,
            message_id=self.message_id,
            thread_id=self.thread_id,
            history_id=self.history_id,
            basis=self.basis,
            lifecycle_state=self.lifecycle_state,
            label_ids=self.label_ids,
            custody_digest=self.custody_digest,
        )
        if self.revision_digest != _revision_digest(
            self.tenant_id,
            self.source_instance_id,
            self.connector_installation_id,
            self.installation_generation,
            mutation,
        ):
            raise ValueError("Gmail mailbox-state revision digest does not match")
        return self


class GmailMailboxStateReceiptV1(Contract):
    current: GmailMailboxStateV1
    changed: bool


def classify_gmail_history_page_v1(
    page: GmailHistoryPageV1,
) -> tuple[GmailHistoryActionV1, ...]:
    """Coalesce one strict page to the latest current-state action per message."""

    actions: dict[str, GmailHistoryActionV1] = {}
    for record in page.records:
        record_actions = _record_actions(record)
        for action in record_actions:
            previous = actions.get(action.message_id)
            if previous is not None and previous.thread_id != action.thread_id:
                raise GmailAcquisitionError("Gmail history changed a message's thread identity")
            actions[action.message_id] = action
    return tuple(
        sorted(actions.values(), key=lambda item: (_history_key(item.history_id), item.message_id))
    )


def gmail_acquisition_installation_v1(
    configuration: GmailInstallationConfigV1,
) -> AcquisitionInstallationV1:
    return AcquisitionInstallationV1(
        tenant_id=configuration.tenant_id,
        source_instance_id=configuration.source_instance_id,
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=configuration.installation_generation,
        source_type="gmail",
        authority_digest=gmail_authority_digest_v1(configuration),
        credential_reference=(
            f"secret://environment/{configuration.credential_reference.variable_name}"
        ),
        enabled=configuration.enabled,
        max_concurrent_leases=min(64, max(1, len(configuration.selected_mailboxes))),
    )


class PostgresGmailMailboxState:
    """Immutable current Gmail mailbox-state heads, separate from stable body Evidence."""

    def __init__(self, connect: ConnectionFactory) -> None:
        self._connect = connect

    def register_configuration(
        self, configuration: GmailInstallationConfigV1, *, now: datetime
    ) -> None:
        if type(configuration) is not GmailInstallationConfigV1:
            raise TypeError("Gmail mailbox state requires an exact installation contract")
        configuration = GmailInstallationConfigV1.model_validate(
            configuration.model_dump(mode="python"), strict=True
        )
        PostgresAcquisitionState(cast(Any, self._connect)).register_installation(
            gmail_acquisition_installation_v1(configuration), now=now
        )

    def apply(
        self,
        configuration: GmailInstallationConfigV1,
        mutation: GmailMailboxMutationV1,
        *,
        observed_at: datetime,
    ) -> GmailMailboxStateReceiptV1:
        if type(configuration) is not GmailInstallationConfigV1:
            raise TypeError("Gmail mailbox state requires an exact installation contract")
        if type(mutation) is not GmailMailboxMutationV1:
            raise TypeError("Gmail mailbox state requires an exact mutation contract")
        configuration = GmailInstallationConfigV1.model_validate(
            configuration.model_dump(mode="python"), strict=True
        )
        mutation = GmailMailboxMutationV1.model_validate(
            mutation.model_dump(mode="python"), strict=True
        )
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("Gmail mailbox-state clock must be timezone-aware")
        if not configuration.enabled or mutation.mailbox_address not in {
            item.email_address for item in configuration.selected_mailboxes
        }:
            raise GmailAcquisitionError("Gmail mailbox-state authority is not current")
        authority = gmail_acquisition_installation_v1(configuration)
        key = (
            configuration.tenant_id,
            configuration.source_instance_id,
            configuration.connector_installation_id,
            configuration.installation_generation,
            mutation.mailbox_address,
            mutation.message_id,
        )
        digest = _revision_digest(*key[:4], mutation)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT installation_generation, source_type, authority_digest, enabled
                FROM connector_runtime.ingestion_installations
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s
                FOR UPDATE
                """,
                key[:3],
            )
            installation = cursor.fetchone()
            if installation is None or (
                int(installation["installation_generation"])
                != configuration.installation_generation
                or installation["source_type"] != "gmail"
                or installation["authority_digest"] != authority.authority_digest
                or installation["enabled"] is not True
            ):
                raise GmailAcquisitionError("Gmail mailbox-state authority is not current")
            cursor.execute(
                """
                SELECT revision.*
                FROM connector_runtime.current_gmail_mailbox_state AS current
                JOIN connector_runtime.gmail_mailbox_state_revisions AS revision
                  USING (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, mailbox_address, message_id,
                    history_id, revision_digest
                  )
                WHERE current.tenant_id = %s AND current.source_instance_id = %s
                  AND current.connector_installation_id = %s
                  AND current.installation_generation = %s
                  AND current.mailbox_address = %s AND current.message_id = %s
                FOR UPDATE OF current
                """,
                key,
            )
            current_row = cursor.fetchone()
            if current_row is not None:
                current = _state_from_row(current_row)
                comparison = _compare_history(mutation.history_id, current.history_id)
                if comparison < 0:
                    return GmailMailboxStateReceiptV1(current=current, changed=False)
                if comparison == 0:
                    if current.revision_digest != digest:
                        raise GmailAcquisitionError(
                            "Gmail same history ID has different mailbox-state content"
                        )
                    return GmailMailboxStateReceiptV1(current=current, changed=False)
                if current.thread_id != mutation.thread_id:
                    raise GmailAcquisitionError("Gmail message thread identity changed")
            cursor.execute(
                """
                INSERT INTO connector_runtime.gmail_mailbox_state_revisions (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, mailbox_address, message_id, thread_id,
                    history_id, basis, lifecycle_state, label_ids, custody_digest,
                    revision_digest, observed_at
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                )
                """,
                (
                    *key,
                    mutation.thread_id,
                    mutation.history_id,
                    mutation.basis,
                    mutation.lifecycle_state,
                    Jsonb(list(mutation.label_ids)),
                    mutation.custody_digest,
                    digest,
                    observed_at,
                ),
            )
            cursor.execute(
                """
                INSERT INTO connector_runtime.current_gmail_mailbox_state (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, mailbox_address, message_id,
                    history_id, revision_digest, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, mailbox_address, message_id
                ) DO UPDATE SET history_id = EXCLUDED.history_id,
                    revision_digest = EXCLUDED.revision_digest,
                    updated_at = EXCLUDED.updated_at
                """,
                (*key, mutation.history_id, digest, observed_at),
            )
        return GmailMailboxStateReceiptV1(
            current=GmailMailboxStateV1(
                tenant_id=configuration.tenant_id,
                source_instance_id=configuration.source_instance_id,
                connector_installation_id=configuration.connector_installation_id,
                installation_generation=configuration.installation_generation,
                **mutation.model_dump(mode="python"),
                revision_digest=digest,
                observed_at=observed_at,
            ),
            changed=True,
        )

    def current(
        self,
        configuration: GmailInstallationConfigV1,
        mailbox_address: str,
        message_id: str,
    ) -> GmailMailboxStateV1 | None:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT revision.*
                FROM connector_runtime.current_gmail_mailbox_state AS current
                JOIN connector_runtime.gmail_mailbox_state_revisions AS revision
                  USING (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, mailbox_address, message_id,
                    history_id, revision_digest
                  )
                WHERE current.tenant_id = %s AND current.source_instance_id = %s
                  AND current.connector_installation_id = %s
                  AND current.installation_generation = %s
                  AND current.mailbox_address = %s AND current.message_id = %s
                """,
                (
                    configuration.tenant_id,
                    configuration.source_instance_id,
                    configuration.connector_installation_id,
                    configuration.installation_generation,
                    mailbox_address,
                    message_id,
                ),
            )
            row = cursor.fetchone()
        return None if row is None else _state_from_row(row)


def _record_actions(record: GmailHistoryRecordV1) -> tuple[GmailHistoryActionV1, ...]:
    by_message: dict[str, GmailHistoryActionV1] = {}
    hydrate_references = (
        *((item.message_id, item.thread_id) for item in record.messages_added),
        *((item.message_id, item.thread_id) for item in record.labels_added),
        *((item.message_id, item.thread_id) for item in record.labels_removed),
    )
    for message_id, thread_id in hydrate_references:
        action = GmailHistoryActionV1(
            action="hydrate",
            history_id=record.history_id,
            message_id=message_id,
            thread_id=thread_id,
        )
        previous = by_message.get(action.message_id)
        if previous is not None and previous.thread_id != action.thread_id:
            raise GmailAcquisitionError("Gmail history changed a message's thread identity")
        by_message[action.message_id] = action
    for reference in record.messages_deleted:
        action = GmailHistoryActionV1(
            action="delete",
            history_id=record.history_id,
            message_id=reference.message_id,
            thread_id=reference.thread_id,
        )
        previous = by_message.get(action.message_id)
        if previous is not None:
            if previous.thread_id != action.thread_id:
                raise GmailAcquisitionError("Gmail history changed a message's thread identity")
            raise GmailAcquisitionError(
                "Gmail same history revision both deletes and retains one message"
            )
        by_message[action.message_id] = action
    return tuple(sorted(by_message.values(), key=lambda item: item.message_id))


def _revision_digest(
    tenant_id: str,
    source_instance_id: str,
    connector_installation_id: str,
    installation_generation: int,
    mutation: GmailMailboxMutationV1,
) -> str:
    return hashlib.sha256(
        json.dumps(
            {
                "connector_installation_id": connector_installation_id,
                "installation_generation": installation_generation,
                "mutation": mutation.model_dump(mode="json"),
                "source_instance_id": source_instance_id,
                "tenant_id": tenant_id,
            },
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()


def _state_from_row(row: dict[str, object]) -> GmailMailboxStateV1:
    return GmailMailboxStateV1(
        tenant_id=TenantId(str(row["tenant_id"])),
        source_instance_id=SourceInstanceId(str(row["source_instance_id"])),
        connector_installation_id=str(row["connector_installation_id"]),
        installation_generation=int(str(row["installation_generation"])),
        mailbox_address=str(row["mailbox_address"]),
        message_id=str(row["message_id"]),
        thread_id=str(row["thread_id"]),
        history_id=str(row["history_id"]),
        basis=cast(
            Literal["full_hydration", "history_hydration", "history_delete"],
            str(row["basis"]),
        ),
        lifecycle_state=cast(Literal["active", "deleted"], str(row["lifecycle_state"])),
        label_ids=tuple(row["label_ids"]),  # type: ignore[arg-type]
        custody_digest=(None if row["custody_digest"] is None else str(row["custody_digest"])),
        revision_digest=str(row["revision_digest"]),
        observed_at=row["observed_at"],  # type: ignore[arg-type]
    )


def _history_key(value: str) -> tuple[int, str]:
    normalized = value.lstrip("0") or "0"
    return len(normalized), normalized


def _compare_history(left: str, right: str) -> int:
    left_key = _history_key(left)
    right_key = _history_key(right)
    return (left_key > right_key) - (left_key < right_key)
