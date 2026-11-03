from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import datetime
from typing import Any, Literal

from psycopg import Connection
from psycopg.rows import dict_row
from pydantic import AwareDatetime, Field, model_validator

from fyralis.foundation import Contract, SourceInstanceId, TenantId

ConnectionFactory = Callable[[], Connection[Any]]


class SlackThreadMemberV1(Contract):
    message_source_item_key: str = Field(min_length=1)
    message_timestamp: str = Field(pattern=r"^[0-9]{1,20}\.[0-9]{1,10}$")
    role: Literal["root", "reply"]


class SlackThreadProjectionV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    workspace_id: str = Field(min_length=1)
    channel_id: str = Field(min_length=1)
    root_timestamp: str = Field(pattern=r"^[0-9]{1,20}\.[0-9]{1,10}$")
    complete_observed_at: AwareDatetime
    capture_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    members: tuple[SlackThreadMemberV1, ...] = Field(min_length=2)

    @model_validator(mode="after")
    def membership_is_one_ordered_thread(self) -> SlackThreadProjectionV1:
        if tuple(sorted(self.members, key=lambda item: item.message_timestamp)) != self.members:
            raise ValueError("Slack thread members must be timestamp ordered")
        if len({item.message_source_item_key for item in self.members}) != len(self.members):
            raise ValueError("Slack thread members must be unique")
        roots = [item for item in self.members if item.role == "root"]
        if len(roots) != 1 or roots[0].message_timestamp != self.root_timestamp:
            raise ValueError("Slack thread requires exactly one matching root")
        if any(
            item.role == "reply" and item.message_timestamp == self.root_timestamp
            for item in self.members
        ):
            raise ValueError("Slack reply cannot reuse the root timestamp")
        return self


class PostgresSlackThreadProjectionStore:
    def __init__(self, connect: ConnectionFactory) -> None:
        self._connect = connect

    def project_complete(self, projection: SlackThreadProjectionV1) -> None:
        root = next(item for item in projection.members if item.role == "root")
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT last_complete_observed_at, capture_digest
                FROM evidence.slack_threads
                WHERE tenant_id=%s AND source_instance_id=%s AND workspace_id=%s
                  AND channel_id=%s AND root_timestamp=%s
                FOR UPDATE
                """,
                self._thread_key(projection),
            )
            existing = cursor.fetchone()
            if existing is not None:
                current_time = existing["last_complete_observed_at"]
                if projection.complete_observed_at < current_time:
                    return
                if (
                    projection.complete_observed_at == current_time
                    and projection.capture_digest != existing["capture_digest"]
                ):
                    raise ValueError("same Slack thread observation contains different bytes")
            cursor.execute(
                """
                INSERT INTO evidence.slack_threads (
                    tenant_id, source_instance_id, workspace_id, channel_id, root_timestamp,
                    root_source_item_key, last_complete_observed_at, capture_digest, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (
                    tenant_id, source_instance_id, workspace_id, channel_id, root_timestamp
                ) DO UPDATE SET
                    last_complete_observed_at=EXCLUDED.last_complete_observed_at,
                    capture_digest=EXCLUDED.capture_digest,
                    updated_at=EXCLUDED.updated_at
                """,
                (
                    *self._thread_key(projection),
                    root.message_source_item_key,
                    projection.complete_observed_at,
                    projection.capture_digest,
                    projection.complete_observed_at,
                ),
            )
            for member in projection.members:
                cursor.execute(
                    """
                    INSERT INTO evidence.slack_thread_members (
                        tenant_id, source_instance_id, workspace_id, channel_id, root_timestamp,
                        message_source_item_key, message_timestamp, member_role, first_observed_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (
                        tenant_id, source_instance_id, workspace_id, channel_id,
                        root_timestamp, message_source_item_key
                    ) DO NOTHING
                    """,
                    (
                        *self._thread_key(projection),
                        member.message_source_item_key,
                        member.message_timestamp,
                        member.role,
                        projection.complete_observed_at,
                    ),
                )
                if cursor.rowcount == 0:
                    cursor.execute(
                        """
                        SELECT message_timestamp, member_role
                        FROM evidence.slack_thread_members
                        WHERE tenant_id=%s AND source_instance_id=%s AND workspace_id=%s
                          AND channel_id=%s AND root_timestamp=%s
                          AND message_source_item_key=%s
                        """,
                        (*self._thread_key(projection), member.message_source_item_key),
                    )
                    stored = cursor.fetchone()
                    if stored is None or (
                        stored["message_timestamp"], stored["member_role"]
                    ) != (member.message_timestamp, member.role):
                        raise ValueError("Slack thread membership changed immutable identity")

    @staticmethod
    def _thread_key(projection: SlackThreadProjectionV1) -> tuple[str, ...]:
        return (
            str(projection.tenant_id),
            str(projection.source_instance_id),
            projection.workspace_id,
            projection.channel_id,
            projection.root_timestamp,
        )


def slack_thread_projection_v1(
    *,
    tenant_id: str,
    source_instance_id: str,
    workspace_id: str,
    channel_id: str,
    root_timestamp: str,
    message_timestamps: Iterable[str],
    complete_observed_at: datetime,
    capture_digest: str,
) -> SlackThreadProjectionV1:
    timestamps = tuple(sorted(set(message_timestamps)))
    return SlackThreadProjectionV1(
        tenant_id=TenantId(tenant_id),
        source_instance_id=SourceInstanceId(source_instance_id),
        workspace_id=workspace_id,
        channel_id=channel_id,
        root_timestamp=root_timestamp,
        complete_observed_at=complete_observed_at,
        capture_digest=capture_digest,
        members=tuple(
            SlackThreadMemberV1(
                message_source_item_key=f"{channel_id}:{timestamp}",
                message_timestamp=timestamp,
                role="root" if timestamp == root_timestamp else "reply",
            )
            for timestamp in timestamps
        ),
    )
