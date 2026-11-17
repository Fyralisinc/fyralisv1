"""Durable store for the provider-neutral source connection lifecycle."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from psycopg import Connection, errors
from psycopg.types.json import Jsonb

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionSnapshotV1,
    SourceConnectionStateV1,
    SourceConnectionTransitionReceiptV1,
)
from fyralis.app.source_credential_versions import PostgresSourceCredentialVersionStoreV1
from fyralis.app.source_oauth_state import PostgresSourceOAuthStateStoreV1

if TYPE_CHECKING:
    from fyralis.app.notion_coverage_state import PostgresNotionCoverageStoreV1

ConnectionFactory = Callable[[], Connection[tuple[Any, ...]]]


class SourceConnectionStoreError(RuntimeError):
    """Persisted lifecycle data is missing, malformed, or internally inconsistent."""


class SourceConnectionStaleWriterError(SourceConnectionStoreError):
    """Another process already advanced this exact installation generation."""


class PostgresSourceConnectionStoreV1:
    """Store one tenant's exact lifecycle snapshots and immutable receipts."""

    def __init__(self, connection_factory: ConnectionFactory, *, tenant_id: str) -> None:
        if not tenant_id or not tenant_id.strip():
            raise ValueError("source connection store requires a tenant")
        self._connection_factory = connection_factory
        self._tenant_id = tenant_id

    def notion_coverage_store(self) -> PostgresNotionCoverageStoreV1:
        """Reuse this exact tenant-bound source reader without exposing its connection factory."""
        from fyralis.app.notion_coverage_state import PostgresNotionCoverageStoreV1
        from fyralis.foundation import TenantId

        return PostgresNotionCoverageStoreV1(
            self._connection_factory, tenant_id=TenantId(self._tenant_id)
        )

    def load(
        self,
        *,
        connector_installation_id: str,
        installation_generation: int,
    ) -> SourceConnectionLifecycleV1 | None:
        """Load one generation and bind its next transition to this store."""

        with self._connection_factory() as connection:
            connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            row = connection.execute(
                """
                SELECT snapshot, receipt_sequence
                FROM connector_runtime.source_connection_snapshots
                WHERE tenant_id = %s
                  AND connector_installation_id = %s
                  AND installation_generation = %s
                """,
                (self._tenant_id, connector_installation_id, installation_generation),
            ).fetchone()
            if row is None:
                return None
            receipt_rows = connection.execute(
                """
                SELECT receipt
                FROM connector_runtime.source_connection_transition_receipts
                WHERE tenant_id = %s
                  AND connector_installation_id = %s
                  AND installation_generation = %s
                ORDER BY sequence
                """,
                (self._tenant_id, connector_installation_id, installation_generation),
            ).fetchall()

        try:
            snapshot = SourceConnectionSnapshotV1.model_validate_json(
                json.dumps(row[0]), strict=True
            )
            receipts = tuple(
                SourceConnectionTransitionReceiptV1.model_validate_json(
                    json.dumps(item[0]), strict=True
                )
                for item in receipt_rows
            )
            if row[1] != len(receipts):
                raise ValueError("stored source connection receipt count does not match")
            return SourceConnectionLifecycleV1.restore(
                snapshot=snapshot,
                receipts=receipts,
                commit_transition=self.commit_transition,
            )
        except (TypeError, ValueError) as error:
            raise SourceConnectionStoreError(
                "stored source connection lifecycle is invalid"
            ) from error

    def start_successor(
        self, *, connector_installation_id: str, predecessor_generation: int
    ) -> SourceConnectionLifecycleV1:
        """Allocate exactly one disabled successor under the predecessor row lock."""
        if type(predecessor_generation) is not int or predecessor_generation < 1:
            raise ValueError("predecessor generation must be positive")
        with self._connection_factory() as connection:
            row = connection.execute(
                """
                SELECT snapshot FROM connector_runtime.source_connection_snapshots
                WHERE tenant_id = %s AND connector_installation_id = %s
                  AND installation_generation = %s FOR UPDATE
                """,
                (self._tenant_id, connector_installation_id, predecessor_generation),
            ).fetchone()
            if row is None:
                raise SourceConnectionStoreError("source predecessor is unavailable")
            predecessor = SourceConnectionSnapshotV1.model_validate_json(json.dumps(row[0]))
            if (
                predecessor.connector_installation_id != connector_installation_id
                or predecessor.installation_generation != predecessor_generation
            ):
                raise SourceConnectionStoreError("source predecessor identity differs")
            if predecessor.state is not SourceConnectionStateV1.DISCONNECTED:
                raise SourceConnectionStoreError("source predecessor must be disconnected")
            successor = SourceConnectionLifecycleV1(
                connector_installation_id=connector_installation_id,
                installation_generation=predecessor_generation + 1,
                canary_item_limit=predecessor.canary_item_limit,
            )
            connection.execute(
                """
                INSERT INTO connector_runtime.source_connection_snapshots
                    (tenant_id, connector_installation_id, installation_generation,
                     receipt_sequence, snapshot)
                VALUES (%s, %s, %s, 0, %s)
                ON CONFLICT (tenant_id, connector_installation_id, installation_generation)
                DO NOTHING
                """,
                (
                    self._tenant_id,
                    connector_installation_id,
                    predecessor_generation + 1,
                    Jsonb(successor.snapshot.model_dump(mode="json")),
                ),
            )
        result = self.load(
            connector_installation_id=connector_installation_id,
            installation_generation=predecessor_generation + 1,
        )
        if result is None:
            raise SourceConnectionStoreError("source successor is unavailable")
        return result

    def latest_generation(self, *, connector_installation_id: str, minimum_generation: int) -> int:
        with self._connection_factory() as connection:
            row = connection.execute(
                """
                SELECT max(installation_generation)
                FROM connector_runtime.source_connection_snapshots
                WHERE tenant_id = %s AND connector_installation_id = %s
                  AND installation_generation >= %s
                """,
                (self._tenant_id, connector_installation_id, minimum_generation),
            ).fetchone()
        return minimum_generation if row is None or row[0] is None else int(row[0])

    def oauth_state_store(
        self,
        *,
        source_key: str,
        connector_installation_id: str,
        installation_generation: int,
    ) -> PostgresSourceOAuthStateStoreV1:
        """Bind one provider's OAuth attempts to this store's exact tenant and generation."""

        return PostgresSourceOAuthStateStoreV1(
            self._connection_factory,
            tenant_id=self._tenant_id,
            source_key=source_key,
            connector_installation_id=connector_installation_id,
            installation_generation=installation_generation,
        )

    def credential_version_store(
        self,
        *,
        source_key: str,
        connector_installation_id: str,
        installation_generation: int,
    ) -> PostgresSourceCredentialVersionStoreV1:
        """Bind credential rotation state to this tenant's exact source generation."""

        return PostgresSourceCredentialVersionStoreV1(
            self._connection_factory,
            tenant_id=self._tenant_id,
            source_key=source_key,
            connector_installation_id=connector_installation_id,
            installation_generation=installation_generation,
        )

    def load_single_with_prefix(
        self,
        *,
        connector_installation_prefix: str,
        installation_generation: int,
    ) -> SourceConnectionLifecycleV1 | None:
        """Load the sole OAuth installation learned from a provider callback."""

        if not connector_installation_prefix or any(
            character in connector_installation_prefix for character in ("%", "_")
        ):
            raise ValueError("source connection installation prefix is invalid")
        with self._connection_factory() as connection:
            rows = connection.execute(
                """
                SELECT connector_installation_id
                FROM connector_runtime.source_connection_snapshots
                WHERE tenant_id = %s
                  AND connector_installation_id LIKE %s
                  AND installation_generation = %s
                ORDER BY connector_installation_id
                LIMIT 2
                """,
                (
                    self._tenant_id,
                    f"{connector_installation_prefix}%",
                    installation_generation,
                ),
            ).fetchall()
        if len(rows) > 1:
            raise SourceConnectionStoreError(
                "multiple source OAuth installations require an explicit deployment binding"
            )
        if not rows:
            return None
        return self.load(
            connector_installation_id=str(rows[0][0]),
            installation_generation=installation_generation,
        )

    def save_jira_setup_context(
        self,
        snapshot: SourceConnectionSnapshotV1,
        site_url: str,
        cloud_id: str,
    ) -> None:
        """Save only the non-secret Jira fields needed before disabled scope exists."""

        if snapshot.state not in {
            SourceConnectionStateV1.SETUP,
            SourceConnectionStateV1.AUTHORIZATION_READY,
        }:
            raise SourceConnectionStoreError(
                "Jira setup context may be saved only before authority verification"
            )
        if not site_url.strip() or not cloud_id.strip():
            raise ValueError("Jira setup context fields must not be blank")
        expected_snapshot = snapshot.model_dump(mode="json")
        with self._connection_factory() as connection:
            row = connection.execute(
                """
                SELECT snapshot
                FROM connector_runtime.source_connection_snapshots
                WHERE tenant_id = %s
                  AND connector_installation_id = %s
                  AND installation_generation = %s
                FOR UPDATE
                """,
                (
                    self._tenant_id,
                    snapshot.connector_installation_id,
                    snapshot.installation_generation,
                ),
            ).fetchone()
            if row is None and snapshot.state is SourceConnectionStateV1.SETUP:
                connection.execute(
                    """
                    INSERT INTO connector_runtime.source_connection_snapshots (
                        tenant_id,
                        connector_installation_id,
                        installation_generation,
                        receipt_sequence,
                        snapshot
                    ) VALUES (%s, %s, %s, 0, %s)
                    """,
                    (
                        self._tenant_id,
                        snapshot.connector_installation_id,
                        snapshot.installation_generation,
                        Jsonb(expected_snapshot),
                    ),
                )
                stored_snapshot = expected_snapshot
            elif row is not None:
                stored_snapshot = row[0]
            else:
                stored_snapshot = None
            if stored_snapshot != expected_snapshot:
                raise SourceConnectionStaleWriterError(
                    "source connection generation was advanced by another writer"
                )
            connection.execute(
                """
                INSERT INTO connector_runtime.jira_source_onboarding_contexts (
                    tenant_id,
                    connector_installation_id,
                    installation_generation,
                    site_url,
                    account_email
                ) VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (tenant_id, connector_installation_id, installation_generation)
                DO UPDATE SET
                    site_url = EXCLUDED.site_url,
                    account_email = EXCLUDED.account_email
                """,
                (
                    self._tenant_id,
                    snapshot.connector_installation_id,
                    snapshot.installation_generation,
                    site_url,
                    cloud_id,
                ),
            )

    def load_jira_setup_context(
        self,
        connector_installation_id: str,
        installation_generation: int,
    ) -> tuple[str, str] | None:
        """Load the exact generation's pre-configuration Jira site and OAuth cloud ID."""

        with self._connection_factory() as connection:
            row = connection.execute(
                """
                SELECT site_url, account_email
                FROM connector_runtime.jira_source_onboarding_contexts
                WHERE tenant_id = %s
                  AND connector_installation_id = %s
                  AND installation_generation = %s
                """,
                (
                    self._tenant_id,
                    connector_installation_id,
                    installation_generation,
                ),
            ).fetchone()
        if row is None:
            return None
        return str(row[0]), str(row[1])

    def commit_transition(
        self,
        previous: SourceConnectionSnapshotV1,
        replacement: SourceConnectionSnapshotV1,
        receipt: SourceConnectionTransitionReceiptV1,
    ) -> None:
        """Atomically compare-and-swap the snapshot and append its receipt."""

        self._validate_transition(previous, replacement, receipt)
        previous_payload = previous.model_dump(mode="json")
        replacement_payload = replacement.model_dump(mode="json")
        receipt_payload = receipt.model_dump(mode="json")
        try:
            with self._connection_factory() as connection:
                row = connection.execute(
                    """
                    SELECT snapshot, receipt_sequence
                    FROM connector_runtime.source_connection_snapshots
                    WHERE tenant_id = %s
                      AND connector_installation_id = %s
                      AND installation_generation = %s
                    FOR UPDATE
                    """,
                    (
                        self._tenant_id,
                        previous.connector_installation_id,
                        previous.installation_generation,
                    ),
                ).fetchone()
                if row is None:
                    if receipt.sequence != 1 or previous.state.value != "setup":
                        raise SourceConnectionStaleWriterError(
                            "source connection generation has no matching durable predecessor"
                        )
                    connection.execute(
                        """
                        INSERT INTO connector_runtime.source_connection_snapshots (
                            tenant_id,
                            connector_installation_id,
                            installation_generation,
                            receipt_sequence,
                            snapshot
                        ) VALUES (%s, %s, %s, 0, %s)
                        """,
                        (
                            self._tenant_id,
                            previous.connector_installation_id,
                            previous.installation_generation,
                            Jsonb(previous_payload),
                        ),
                    )
                    stored_sequence = 0
                    stored_snapshot = previous_payload
                else:
                    stored_snapshot, stored_sequence = row

                if stored_sequence != receipt.sequence - 1 or stored_snapshot != previous_payload:
                    raise SourceConnectionStaleWriterError(
                        "source connection generation was advanced by another writer"
                    )
                connection.execute(
                    """
                    INSERT INTO connector_runtime.source_connection_transition_receipts (
                        tenant_id,
                        connector_installation_id,
                        installation_generation,
                        sequence,
                        receipt
                    ) VALUES (%s, %s, %s, %s, %s)
                    """,
                    (
                        self._tenant_id,
                        previous.connector_installation_id,
                        previous.installation_generation,
                        receipt.sequence,
                        Jsonb(receipt_payload),
                    ),
                )
                updated = connection.execute(
                    """
                    UPDATE connector_runtime.source_connection_snapshots
                    SET snapshot = %s,
                        receipt_sequence = %s
                    WHERE tenant_id = %s
                      AND connector_installation_id = %s
                      AND installation_generation = %s
                      AND receipt_sequence = %s
                    """,
                    (
                        Jsonb(replacement_payload),
                        receipt.sequence,
                        self._tenant_id,
                        previous.connector_installation_id,
                        previous.installation_generation,
                        receipt.sequence - 1,
                    ),
                )
                if updated.rowcount != 1:
                    raise SourceConnectionStaleWriterError(
                        "source connection generation was advanced by another writer"
                    )
                if replacement.state is SourceConnectionStateV1.SCOPE_SELECTED:
                    connection.execute(
                        """
                        DELETE FROM connector_runtime.jira_source_onboarding_contexts
                        WHERE tenant_id = %s
                          AND connector_installation_id = %s
                          AND installation_generation = %s
                        """,
                        (
                            self._tenant_id,
                            previous.connector_installation_id,
                            previous.installation_generation,
                        ),
                    )
        except errors.UniqueViolation as error:
            raise SourceConnectionStaleWriterError(
                "source connection generation was advanced by another writer"
            ) from error

    @staticmethod
    def _validate_transition(
        previous: SourceConnectionSnapshotV1,
        replacement: SourceConnectionSnapshotV1,
        receipt: SourceConnectionTransitionReceiptV1,
    ) -> None:
        if (
            replacement.connector_installation_id != previous.connector_installation_id
            or replacement.installation_generation != previous.installation_generation
            or replacement.canary_item_limit != previous.canary_item_limit
            or receipt.connector_installation_id != previous.connector_installation_id
            or receipt.installation_generation != previous.installation_generation
            or receipt.from_state is not previous.state
            or receipt.to_state is not replacement.state
        ):
            raise SourceConnectionStoreError(
                "source connection transition authority is inconsistent"
            )


__all__ = [
    "PostgresSourceConnectionStoreV1",
    "SourceConnectionStaleWriterError",
    "SourceConnectionStoreError",
]
