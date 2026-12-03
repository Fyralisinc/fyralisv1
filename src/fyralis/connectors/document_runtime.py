from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Callable
from typing import Annotated, Any, Protocol

from psycopg import Connection
from psycopg.rows import dict_row
from pydantic import Field, model_validator

from fyralis.connectors.documents import normalize_document
from fyralis.evidence import (
    DocumentEntitlement,
    DocumentEvidenceWriter,
    DocumentOccurrence,
)
from fyralis.foundation import Clock, Contract, SourceInstanceId, SystemClock, TenantId

ConnectionFactory = Callable[[], Connection[Any]]
NonEmpty = Annotated[str, Field(min_length=1)]


class DocumentEntitlementUpdate(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    document_key: NonEmpty
    change_key: NonEmpty
    entitlement: DocumentEntitlement


class DocumentPollPage(Contract):
    occurrences: tuple[DocumentOccurrence, ...] = ()
    entitlement_updates: tuple[DocumentEntitlementUpdate, ...] = ()
    next_cursor: str | None = None
    has_more: bool = False
    gap_detected: bool = False

    @model_validator(mode="after")
    def coherent_page(self) -> DocumentPollPage:
        if self.gap_detected and (self.occurrences or self.entitlement_updates):
            raise ValueError("a connector gap page cannot contain canonical observations")
        if self.has_more and self.next_cursor is None:
            raise ValueError("a paginated connector page requires a next cursor")
        return self


class DocumentConnector(Protocol):
    source_instance_id: SourceInstanceId

    def fetch(
        self,
        tenant_id: TenantId,
        cursor: str | None,
        limit: int,
        *,
        full_resync: bool,
    ) -> DocumentPollPage: ...


class DocumentCheckpoint(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    cursor: str | None = None
    generation: Annotated[int, Field(ge=0)] = 0
    requires_full_resync: bool = False
    last_error_code: str | None = None


class DocumentSyncResult(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    attempt_id: NonEmpty
    start_cursor: str | None = None
    end_cursor: str | None = None
    occurrence_count: Annotated[int, Field(ge=0)]
    entitlement_count: Annotated[int, Field(ge=0)]
    gap_detected: bool = False
    full_resync: bool = False


class PostgresDocumentCheckpoints:
    def __init__(self, connect: ConnectionFactory, *, clock: Clock | None = None) -> None:
        self._connect = connect
        self._clock = clock or SystemClock()

    def get(
        self,
        tenant_id: TenantId,
        source_instance_id: SourceInstanceId,
    ) -> DocumentCheckpoint:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT * FROM connector_runtime.document_checkpoints
                WHERE tenant_id = %s AND source_instance_id = %s
                """,
                (str(tenant_id), str(source_instance_id)),
            )
            row = cursor.fetchone()
            if row is None:
                return DocumentCheckpoint(
                    tenant_id=tenant_id,
                    source_instance_id=source_instance_id,
                )
            return DocumentCheckpoint(
                tenant_id=tenant_id,
                source_instance_id=source_instance_id,
                cursor=row["cursor_value"],
                generation=int(row["checkpoint_generation"]),
                requires_full_resync=bool(row["requires_full_resync"]),
                last_error_code=row["last_error_code"],
            )

    def begin(
        self,
        checkpoint: DocumentCheckpoint,
        attempt_id: str,
        *,
        full_resync: bool,
    ) -> None:
        with self._connect() as connection, connection.transaction(), connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO connector_runtime.document_sync_attempts (
                    tenant_id, source_instance_id, attempt_id, start_cursor,
                    full_resync, status, started_at
                ) VALUES (%s, %s, %s, %s, %s, 'running', %s)
                """,
                (
                    str(checkpoint.tenant_id),
                    str(checkpoint.source_instance_id),
                    attempt_id,
                    checkpoint.cursor,
                    full_resync,
                    self._clock.now(),
                ),
            )

    def complete(
        self,
        checkpoint: DocumentCheckpoint,
        attempt_id: str,
        page: DocumentPollPage,
        *,
        full_resync: bool,
        occurrence_count: int,
        entitlement_count: int,
    ) -> None:
        now = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT * FROM connector_runtime.document_checkpoints
                WHERE tenant_id = %s AND source_instance_id = %s
                FOR UPDATE
                """,
                (str(checkpoint.tenant_id), str(checkpoint.source_instance_id)),
            )
            current = cursor.fetchone()
            current_generation = 0 if current is None else int(current["checkpoint_generation"])
            current_cursor = None if current is None else current["cursor_value"]
            if current_generation != checkpoint.generation or current_cursor != checkpoint.cursor:
                raise RuntimeError("document connector checkpoint changed during the sync attempt")
            cursor.execute(
                """
                INSERT INTO connector_runtime.document_checkpoints (
                    tenant_id, source_instance_id, cursor_value, checkpoint_generation,
                    requires_full_resync, last_error_code, updated_at
                ) VALUES (%s, %s, %s, 1, false, NULL, %s)
                ON CONFLICT (tenant_id, source_instance_id) DO UPDATE
                SET cursor_value = EXCLUDED.cursor_value,
                    checkpoint_generation =
                        connector_runtime.document_checkpoints.checkpoint_generation + 1,
                    requires_full_resync = false,
                    last_error_code = NULL,
                    updated_at = EXCLUDED.updated_at
                """,
                (
                    str(checkpoint.tenant_id),
                    str(checkpoint.source_instance_id),
                    page.next_cursor,
                    now,
                ),
            )
            cursor.execute(
                """
                UPDATE connector_runtime.document_sync_attempts
                SET status = 'complete', end_cursor = %s,
                    occurrence_count = %s, entitlement_count = %s, completed_at = %s
                WHERE tenant_id = %s AND source_instance_id = %s AND attempt_id = %s
                  AND status = 'running'
                """,
                (
                    page.next_cursor,
                    occurrence_count,
                    entitlement_count,
                    now,
                    str(checkpoint.tenant_id),
                    str(checkpoint.source_instance_id),
                    attempt_id,
                ),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("document connector attempt disappeared before completion")

    def mark_gap(
        self,
        checkpoint: DocumentCheckpoint,
        attempt_id: str,
    ) -> None:
        now = self._clock.now()
        with self._connect() as connection, connection.transaction(), connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO connector_runtime.document_checkpoints (
                    tenant_id, source_instance_id, cursor_value, checkpoint_generation,
                    requires_full_resync, last_error_code, updated_at
                ) VALUES (%s, %s, %s, 1, true, 'cursor_gap', %s)
                ON CONFLICT (tenant_id, source_instance_id) DO UPDATE
                SET checkpoint_generation =
                        connector_runtime.document_checkpoints.checkpoint_generation + 1,
                    requires_full_resync = true,
                    last_error_code = 'cursor_gap',
                    updated_at = EXCLUDED.updated_at
                """,
                (
                    str(checkpoint.tenant_id),
                    str(checkpoint.source_instance_id),
                    checkpoint.cursor,
                    now,
                ),
            )
            cursor.execute(
                """
                UPDATE connector_runtime.document_sync_attempts
                SET status = 'gap', error_code = 'cursor_gap', completed_at = %s
                WHERE tenant_id = %s AND source_instance_id = %s AND attempt_id = %s
                """,
                (
                    now,
                    str(checkpoint.tenant_id),
                    str(checkpoint.source_instance_id),
                    attempt_id,
                ),
            )

    def fail(
        self,
        checkpoint: DocumentCheckpoint,
        attempt_id: str,
        error_code: str,
    ) -> None:
        with self._connect() as connection, connection.transaction(), connection.cursor() as cursor:
            cursor.execute(
                """
                UPDATE connector_runtime.document_sync_attempts
                SET status = 'failed', error_code = %s, completed_at = %s
                WHERE tenant_id = %s AND source_instance_id = %s AND attempt_id = %s
                  AND status = 'running'
                """,
                (
                    error_code,
                    self._clock.now(),
                    str(checkpoint.tenant_id),
                    str(checkpoint.source_instance_id),
                    attempt_id,
                ),
            )


class DocumentConnectorRunner:
    def __init__(
        self,
        connector: DocumentConnector,
        writer: DocumentEvidenceWriter,
        checkpoints: PostgresDocumentCheckpoints,
    ) -> None:
        self._connector = connector
        self._writer = writer
        self._checkpoints = checkpoints

    def sync_once(
        self,
        tenant_id: TenantId,
        *,
        limit: int = 100,
    ) -> DocumentSyncResult:
        if not 1 <= limit <= 1_000:
            raise ValueError("document connector page limit must be between 1 and 1000")
        checkpoint = self._checkpoints.get(tenant_id, self._connector.source_instance_id)
        full_resync = checkpoint.requires_full_resync
        fetch_cursor = None if full_resync else checkpoint.cursor
        attempt_id = f"doc-sync-{uuid.uuid4().hex}"
        self._checkpoints.begin(checkpoint, attempt_id, full_resync=full_resync)
        try:
            occurrence_count = 0
            entitlement_count = 0
            seen_cursors = {fetch_cursor}
            while True:
                page = self._connector.fetch(
                    tenant_id,
                    fetch_cursor,
                    limit,
                    full_resync=full_resync,
                )
                if page.gap_detected:
                    self._checkpoints.mark_gap(checkpoint, attempt_id)
                    return DocumentSyncResult(
                        tenant_id=tenant_id,
                        source_instance_id=self._connector.source_instance_id,
                        attempt_id=attempt_id,
                        start_cursor=checkpoint.cursor,
                        end_cursor=checkpoint.cursor,
                        occurrence_count=occurrence_count,
                        entitlement_count=entitlement_count,
                        gap_detected=True,
                        full_resync=full_resync,
                    )
                if page.has_more:
                    if page.next_cursor in seen_cursors:
                        raise ValueError(
                            "document connector repeated a pagination cursor; "
                            "return a new continuation or a terminal page"
                        )
                    seen_cursors.add(page.next_cursor)
                self._process_page(tenant_id, page)
                occurrence_count += len(page.occurrences)
                entitlement_count += len(page.entitlement_updates)
                if not page.has_more:
                    break
                fetch_cursor = page.next_cursor
            self._checkpoints.complete(
                checkpoint,
                attempt_id,
                page,
                full_resync=full_resync,
                occurrence_count=occurrence_count,
                entitlement_count=entitlement_count,
            )
        except BaseException as error:
            try:
                self._checkpoints.fail(checkpoint, attempt_id, type(error).__name__)
            except BaseException as receipt_error:
                error.add_note(
                    "Document failure receipt also failed: " + type(receipt_error).__name__
                )
            raise
        return DocumentSyncResult(
            tenant_id=tenant_id,
            source_instance_id=self._connector.source_instance_id,
            attempt_id=attempt_id,
            start_cursor=checkpoint.cursor,
            end_cursor=page.next_cursor,
            occurrence_count=occurrence_count,
            entitlement_count=entitlement_count,
            full_resync=full_resync,
        )

    def _process_page(self, tenant_id: TenantId, page: DocumentPollPage) -> None:
        for occurrence in page.occurrences:
            self._validate_occurrence(tenant_id, occurrence)
            prior = self._writer.prior_document_sections(
                tenant_id,
                occurrence.source_instance_id,
                occurrence.document_key,
                occurrence.predecessor_revision_key,
            )
            normalized = normalize_document(occurrence, prior_sections=prior)
            self._writer.append_document_revision(
                normalized,
                _command_id(
                    "revision",
                    occurrence.source_instance_id,
                    occurrence.document_key,
                    occurrence.revision_key,
                ),
            )
        for update in page.entitlement_updates:
            self._validate_update(tenant_id, update)
            self._writer.append_document_entitlement(
                tenant_id,
                update.source_instance_id,
                update.document_key,
                update.entitlement,
                _command_id(
                    "entitlement",
                    update.source_instance_id,
                    update.document_key,
                    update.change_key,
                ),
                legacy_command_id=_legacy_command_id(
                    "entitlement", update.document_key, update.change_key
                ),
            )

    def _validate_occurrence(
        self,
        tenant_id: TenantId,
        occurrence: DocumentOccurrence,
    ) -> None:
        if (
            occurrence.tenant_id != tenant_id
            or occurrence.source_instance_id != self._connector.source_instance_id
        ):
            raise ValueError("connector occurrence escaped its configured tenant or source")

    def _validate_update(
        self,
        tenant_id: TenantId,
        update: DocumentEntitlementUpdate,
    ) -> None:
        if (
            update.tenant_id != tenant_id
            or update.source_instance_id != self._connector.source_instance_id
        ):
            raise ValueError("connector entitlement escaped its configured tenant or source")


class SyntheticDocumentConnector:
    """Provider-free connector whose cursor-addressed pages exercise the runtime contract."""

    def __init__(
        self,
        source_instance_id: SourceInstanceId,
        pages: dict[str | None, DocumentPollPage],
    ) -> None:
        self.source_instance_id = source_instance_id
        self._pages = dict(pages)

    def fetch(
        self,
        tenant_id: TenantId,
        cursor: str | None,
        limit: int,
        *,
        full_resync: bool,
    ) -> DocumentPollPage:
        del tenant_id, limit, full_resync
        return self._pages.get(cursor, DocumentPollPage(next_cursor=cursor))


def _command_id(
    kind: str, source_instance_id: SourceInstanceId, document_key: str, change_key: str
) -> str:
    payload = json.dumps(
        [kind, str(source_instance_id), document_key, change_key],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return f"document-{kind}-v2-{hashlib.sha256(payload.encode()).hexdigest()[:32]}"


def _legacy_command_id(kind: str, document_key: str, change_key: str) -> str:
    """Read-only lookup identity for retained receipts; never emitted for new writes."""
    payload = json.dumps(
        [kind, document_key, change_key],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return f"document-{kind}-{hashlib.sha256(payload.encode()).hexdigest()[:32]}"
