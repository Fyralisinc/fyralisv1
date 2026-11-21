from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import ValidationError

from .adapter import GoogleDriveDocumentAdaptationV1, adapt_google_drive_document_v1
from .client import GoogleDriveAcquisitionError, _authority_digest
from .custody import replay_google_drive_root_custody_v1
from .mixed_adapter import (
    GoogleDriveMixedContentAdaptationV1,
    adapt_google_drive_mixed_content_v1,
)
from .mixed_content import normalize_google_drive_mixed_file_custody_v1
from .normalization import normalize_google_drive_document_custody_v1
from .types import (
    GoogleDriveCurrentDocumentSelectionV1,
    GoogleDriveCurrentFileSelectionV1,
    GoogleDriveDocumentCustodyReceiptV1,
    GoogleDriveFileCustodyReceiptV1,
    GoogleDriveFilePermissionCustodyReceiptV1,
    GoogleDriveInstallationAuthorityV1,
    GoogleDrivePermissionCustodyReceiptV1,
    GoogleDrivePermissionPolicyV1,
    GoogleDriveRootCustodyReceiptV1,
)

ConnectionFactory = Callable[[], Connection[Any]]
CurrentSelection = GoogleDriveCurrentDocumentSelectionV1 | GoogleDriveCurrentFileSelectionV1
CurrentAdaptation = GoogleDriveDocumentAdaptationV1 | GoogleDriveMixedContentAdaptationV1


class PostgresGoogleDriveRootCustody:
    def __init__(self, connect: ConnectionFactory) -> None:
        self._connect = connect

    def select_current(
        self,
        authority: GoogleDriveInstallationAuthorityV1,
        receipt: GoogleDriveRootCustodyReceiptV1,
        *,
        expected_previous_digest: str | None,
        objects: object,
        now: datetime,
    ) -> GoogleDriveRootCustodyReceiptV1:
        if now.tzinfo is None:
            raise ValueError("Google Drive custody clock must be timezone-aware")
        _validate_receipt_authority(authority, receipt)
        incoming_inventory = replay_google_drive_root_custody_v1(
            receipt, authority, objects=objects
        )
        payload = receipt.model_dump(mode="json")
        receipt_digest = _payload_digest(payload)
        key = (
            authority.tenant_id,
            authority.source_instance_id,
            authority.connector_installation_id,
        )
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
                key,
            )
            installation = cursor.fetchone()
            if installation is None or (
                installation["installation_generation"] != authority.installation_generation
                or installation["source_type"] != "google_drive"
                or installation["authority_digest"] != _authority_digest(authority)
                or installation["enabled"] is not True
            ):
                raise GoogleDriveAcquisitionError(
                    "Google Drive custody installation authority is not current"
                )
            cursor.execute(
                """
                INSERT INTO connector_runtime.google_drive_root_custody (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, root_file_id, stable_inventory_digest,
                    receipt_payload, receipt_digest, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT DO NOTHING
                """,
                (
                    *key,
                    authority.installation_generation,
                    receipt.root_file_id,
                    receipt.stable_inventory_digest,
                    Jsonb(payload),
                    receipt_digest,
                    now,
                ),
            )
            cursor.execute(
                """
                SELECT receipt_digest, receipt_payload
                FROM connector_runtime.google_drive_root_custody
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND root_file_id = %s AND stable_inventory_digest = %s
                """,
                (
                    *key,
                    authority.installation_generation,
                    receipt.root_file_id,
                    receipt.stable_inventory_digest,
                ),
            )
            stored = cursor.fetchone()
            if stored is None:
                raise GoogleDriveAcquisitionError("Google Drive custody identity collided")
            if stored["receipt_digest"] != receipt_digest:
                # Kafka appends repeated captures at new offsets. The immutable root
                # identity is the complete verified inventory, not a delivery offset.
                original_payload = stored["receipt_payload"]
                if type(original_payload) is not dict or (
                    _payload_digest(original_payload) != stored["receipt_digest"]
                ):
                    raise GoogleDriveAcquisitionError("Google Drive stored custody is corrupted")
                original = GoogleDriveRootCustodyReceiptV1.model_validate_json(
                    json.dumps(
                        original_payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")
                    ),
                    strict=True,
                )
                _validate_receipt_authority(authority, original)
                original_inventory = replay_google_drive_root_custody_v1(
                    original, authority, objects=objects
                )
                if (
                    original.root_file_id != receipt.root_file_id
                    or original.stable_inventory_digest != receipt.stable_inventory_digest
                    or original_inventory != incoming_inventory
                ):
                    raise GoogleDriveAcquisitionError("Google Drive custody identity collided")
                receipt = original
                receipt_digest = stored["receipt_digest"]
            cursor.execute(
                """
                SELECT installation_generation, stable_inventory_digest
                FROM connector_runtime.current_google_drive_root_custody
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND root_file_id = %s
                FOR UPDATE
                """,
                (*key, receipt.root_file_id),
            )
            current = cursor.fetchone()
            actual_previous = (
                None
                if current is None
                or current["installation_generation"] != authority.installation_generation
                else current["stable_inventory_digest"]
            )
            if actual_previous != expected_previous_digest:
                raise GoogleDriveAcquisitionError(
                    "Google Drive custody expected predecessor does not match"
                )
            cursor.execute(
                """
                INSERT INTO connector_runtime.current_google_drive_root_custody (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, root_file_id, stable_inventory_digest,
                    receipt_digest, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (tenant_id, source_instance_id, connector_installation_id, root_file_id)
                DO UPDATE SET installation_generation = EXCLUDED.installation_generation,
                    stable_inventory_digest = EXCLUDED.stable_inventory_digest,
                    receipt_digest = EXCLUDED.receipt_digest, updated_at = EXCLUDED.updated_at
                """,
                (
                    *key,
                    authority.installation_generation,
                    receipt.root_file_id,
                    receipt.stable_inventory_digest,
                    receipt_digest,
                    now,
                ),
            )
        return receipt

    def current(
        self, authority: GoogleDriveInstallationAuthorityV1, root_file_id: str
    ) -> GoogleDriveRootCustodyReceiptV1 | None:
        key = (
            authority.tenant_id,
            authority.source_instance_id,
            authority.connector_installation_id,
        )
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT c.receipt_payload, c.receipt_digest, i.installation_generation,
                       i.source_type, i.authority_digest, i.enabled
                FROM connector_runtime.current_google_drive_root_custody AS h
                JOIN connector_runtime.google_drive_root_custody AS c
                  USING (tenant_id, source_instance_id, connector_installation_id,
                         installation_generation, root_file_id, stable_inventory_digest)
                JOIN connector_runtime.ingestion_installations AS i
                  ON i.tenant_id=h.tenant_id AND i.source_instance_id=h.source_instance_id
                 AND i.connector_installation_id=h.connector_installation_id
                 AND i.installation_generation=h.installation_generation
                WHERE h.tenant_id = %s AND h.source_instance_id = %s
                  AND h.connector_installation_id = %s AND h.root_file_id = %s
                  AND h.receipt_digest = c.receipt_digest
                """,
                (*key, root_file_id),
            )
            row = cursor.fetchone()
        if row is None or (
            row["installation_generation"] != authority.installation_generation
            or row["source_type"] != "google_drive"
            or row["authority_digest"] != _authority_digest(authority)
            or row["enabled"] is not True
        ):
            return None
        payload = row["receipt_payload"]
        if type(payload) is not dict or _payload_digest(payload) != row["receipt_digest"]:
            raise GoogleDriveAcquisitionError("Google Drive current custody receipt is corrupted")
        try:
            receipt = GoogleDriveRootCustodyReceiptV1.model_validate_json(
                json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")),
                strict=True,
            )
        except ValidationError as error:
            raise GoogleDriveAcquisitionError(
                "Google Drive current custody receipt is corrupted"
            ) from error
        _validate_receipt_authority(authority, receipt)
        return receipt


class PostgresGoogleDriveDocumentState:
    """Select exact current content, permission custody and mapping policy per file."""

    def __init__(self, connect: ConnectionFactory) -> None:
        self._connect = connect

    def select_current(
        self,
        authority: GoogleDriveInstallationAuthorityV1,
        document_receipt: GoogleDriveDocumentCustodyReceiptV1,
        permission_receipt: GoogleDrivePermissionCustodyReceiptV1,
        root_receipt: GoogleDriveRootCustodyReceiptV1,
        policy: GoogleDrivePermissionPolicyV1,
        *,
        observed_at: datetime,
        expected_previous_digest: str | None,
        objects: object,
        now: datetime,
    ) -> GoogleDriveCurrentDocumentSelectionV1:
        if observed_at.tzinfo is None or now.tzinfo is None:
            raise ValueError("Google Drive current document clocks must be timezone-aware")
        selection = GoogleDriveCurrentDocumentSelectionV1(
            authority_digest=_authority_digest(authority),
            tenant_id=authority.tenant_id,
            source_instance_id=authority.source_instance_id,
            connector_installation_id=authority.connector_installation_id,
            installation_generation=authority.installation_generation,
            selected_root_file_id=root_receipt.root_file_id,
            file_id=document_receipt.file_id,
            root_receipt=root_receipt,
            document_receipt=document_receipt,
            permission_receipt=permission_receipt,
            permission_policy=policy,
            observed_at=observed_at,
        )
        _validate_selection_authority(authority, selection)
        _adapt_selection(selection, authority, objects)
        self._store_current_selection(
            authority,
            selection,
            content_receipt_digest=_payload_digest(document_receipt.model_dump(mode="json")),
            permission_receipt_digest=_payload_digest(permission_receipt.model_dump(mode="json")),
            root_receipt=root_receipt,
            expected_previous_digest=expected_previous_digest,
            now=now,
        )
        return selection

    def select_current_file(
        self,
        authority: GoogleDriveInstallationAuthorityV1,
        file_receipt: GoogleDriveFileCustodyReceiptV1,
        permission_receipt: GoogleDriveFilePermissionCustodyReceiptV1,
        root_receipt: GoogleDriveRootCustodyReceiptV1,
        policy: GoogleDrivePermissionPolicyV1,
        *,
        observed_at: datetime,
        expected_previous_digest: str | None,
        objects: object,
        now: datetime,
    ) -> GoogleDriveCurrentFileSelectionV1:
        if observed_at.tzinfo is None or now.tzinfo is None:
            raise ValueError("Google Drive current file clocks must be timezone-aware")
        selection = GoogleDriveCurrentFileSelectionV1(
            authority_digest=_authority_digest(authority),
            tenant_id=authority.tenant_id,
            source_instance_id=authority.source_instance_id,
            connector_installation_id=authority.connector_installation_id,
            installation_generation=authority.installation_generation,
            selected_root_file_id=root_receipt.root_file_id,
            file_id=file_receipt.file_id,
            root_receipt=root_receipt,
            file_receipt=file_receipt,
            permission_receipt=permission_receipt,
            permission_policy=policy,
            observed_at=observed_at,
        )
        _validate_file_selection_authority(authority, selection)
        _adapt_file_selection(selection, authority, objects)
        self._store_current_selection(
            authority,
            selection,
            content_receipt_digest=_payload_digest(file_receipt.model_dump(mode="json")),
            permission_receipt_digest=_payload_digest(permission_receipt.model_dump(mode="json")),
            root_receipt=root_receipt,
            expected_previous_digest=expected_previous_digest,
            now=now,
        )
        return selection

    def _store_current_selection(
        self,
        authority: GoogleDriveInstallationAuthorityV1,
        selection: GoogleDriveCurrentDocumentSelectionV1 | GoogleDriveCurrentFileSelectionV1,
        *,
        content_receipt_digest: str,
        permission_receipt_digest: str,
        root_receipt: GoogleDriveRootCustodyReceiptV1,
        expected_previous_digest: str | None,
        now: datetime,
    ) -> None:
        payload = selection.model_dump(mode="json")
        digest = selection.selection_digest
        key = (
            str(authority.tenant_id),
            str(authority.source_instance_id),
            authority.connector_installation_id,
        )
        root_digest = _payload_digest(root_receipt.model_dump(mode="json"))
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT installation_generation, source_type, authority_digest, enabled
                FROM connector_runtime.ingestion_installations
                WHERE tenant_id=%s AND source_instance_id=%s
                  AND connector_installation_id=%s
                FOR UPDATE
                """,
                key,
            )
            installation = cursor.fetchone()
            if installation is None or (
                installation["installation_generation"] != authority.installation_generation
                or installation["source_type"] != "google_drive"
                or installation["authority_digest"] != _authority_digest(authority)
                or installation["enabled"] is not True
            ):
                raise GoogleDriveAcquisitionError(
                    "Google Drive document installation authority is not current"
                )
            cursor.execute(
                """
                SELECT stable_inventory_digest, receipt_digest
                FROM connector_runtime.current_google_drive_root_custody
                WHERE tenant_id=%s AND source_instance_id=%s
                  AND connector_installation_id=%s AND root_file_id=%s
                FOR UPDATE
                """,
                (*key, root_receipt.root_file_id),
            )
            current_root = cursor.fetchone()
            if (
                current_root is None
                or current_root["stable_inventory_digest"] != root_receipt.stable_inventory_digest
                or current_root["receipt_digest"] != root_digest
            ):
                raise GoogleDriveAcquisitionError("Google Drive root custody is not current")
            cursor.execute(
                """
                INSERT INTO connector_runtime.google_drive_document_state (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, root_file_id, stable_inventory_digest,
                    root_receipt_digest, file_id, document_receipt_digest,
                    permission_receipt_digest, permission_policy_digest,
                    selection_payload, selection_digest, created_at
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT DO NOTHING
                """,
                (
                    *key,
                    authority.installation_generation,
                    root_receipt.root_file_id,
                    root_receipt.stable_inventory_digest,
                    root_digest,
                    selection.file_id,
                    content_receipt_digest,
                    permission_receipt_digest,
                    selection.permission_policy.policy_digest,
                    Jsonb(payload),
                    digest,
                    now,
                ),
            )
            cursor.execute(
                """
                SELECT selection_payload FROM connector_runtime.google_drive_document_state
                WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s
                  AND installation_generation=%s AND file_id=%s AND selection_digest=%s
                """,
                (*key, authority.installation_generation, selection.file_id, digest),
            )
            stored = cursor.fetchone()
            if stored is None or stored["selection_payload"] != payload:
                raise GoogleDriveAcquisitionError("Google Drive document state identity collided")
            cursor.execute(
                """
                SELECT head.installation_generation, head.selection_digest,
                       selected.root_receipt_digest, selected.stable_inventory_digest,
                       bound.receipt_digest AS current_root_receipt_digest,
                       bound.stable_inventory_digest AS current_root_stable_inventory_digest
                FROM connector_runtime.current_google_drive_document_state AS head
                JOIN connector_runtime.google_drive_document_state AS selected
                  USING (tenant_id, source_instance_id, connector_installation_id,
                         installation_generation, file_id, selection_digest)
                LEFT JOIN connector_runtime.current_google_drive_root_custody AS bound
                  ON bound.tenant_id=head.tenant_id
                 AND bound.source_instance_id=head.source_instance_id
                 AND bound.connector_installation_id=head.connector_installation_id
                 AND bound.installation_generation=head.installation_generation
                 AND bound.root_file_id=selected.root_file_id
                WHERE head.tenant_id=%s AND head.source_instance_id=%s
                  AND head.connector_installation_id=%s AND head.file_id=%s
                FOR UPDATE OF head
                """,
                (*key, selection.file_id),
            )
            current = cursor.fetchone()
            # Match the current getters: a pointer bound to an obsolete root is not
            # a current predecessor. The installation lock serializes root/head writers.
            actual_previous = (
                None
                if current is None
                or current["installation_generation"] != authority.installation_generation
                or current["root_receipt_digest"] != current["current_root_receipt_digest"]
                or current["stable_inventory_digest"]
                != current["current_root_stable_inventory_digest"]
                else current["selection_digest"]
            )
            if actual_previous != expected_previous_digest:
                raise GoogleDriveAcquisitionError(
                    "Google Drive document state expected predecessor does not match"
                )
            cursor.execute(
                """
                INSERT INTO connector_runtime.current_google_drive_document_state (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, file_id, selection_digest, updated_at
                ) VALUES (%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (tenant_id, source_instance_id, connector_installation_id, file_id)
                DO UPDATE SET installation_generation=EXCLUDED.installation_generation,
                    selection_digest=EXCLUDED.selection_digest, updated_at=EXCLUDED.updated_at
                """,
                (*key, authority.installation_generation, selection.file_id, digest, now),
            )

    @contextmanager
    def locked_current_adaptation(
        self,
        authority: GoogleDriveInstallationAuthorityV1,
        file_id: str,
        *,
        objects: object,
    ) -> Iterator[
        tuple[GoogleDriveCurrentDocumentSelectionV1, GoogleDriveDocumentAdaptationV1] | None
    ]:
        """Hold current installation/root/document heads stable through one projection callback."""
        key = (
            str(authority.tenant_id),
            str(authority.source_instance_id),
            authority.connector_installation_id,
        )
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(_LOCKED_CURRENT_SELECTION_SQL, (*key, file_id))
            row = cursor.fetchone()
            selection = _document_selection_from_row(authority, row)
            yield (
                None
                if selection is None
                else (selection, _adapt_selection(selection, authority, objects))
            )

    @contextmanager
    def locked_current_file_adaptation(
        self,
        authority: GoogleDriveInstallationAuthorityV1,
        file_id: str,
        *,
        objects: object,
    ) -> Iterator[
        tuple[GoogleDriveCurrentFileSelectionV1, GoogleDriveMixedContentAdaptationV1] | None
    ]:
        """Hold mixed-file installation/root/current heads stable during projection."""
        key = (
            str(authority.tenant_id),
            str(authority.source_instance_id),
            authority.connector_installation_id,
        )
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(_LOCKED_CURRENT_SELECTION_SQL, (*key, file_id))
            selection = _file_selection_from_row(authority, cursor.fetchone())
            yield (
                None
                if selection is None
                else (selection, _adapt_file_selection(selection, authority, objects))
            )

    @contextmanager
    def locked_current_selection_adaptation(
        self,
        authority: GoogleDriveInstallationAuthorityV1,
        file_id: str,
        *,
        objects: object,
    ) -> Iterator[tuple[CurrentSelection, CurrentAdaptation] | None]:
        """Hold and replay the exact current selection, regardless of supported content family."""
        key = (
            str(authority.tenant_id),
            str(authority.source_instance_id),
            authority.connector_installation_id,
        )
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(_LOCKED_CURRENT_SELECTION_SQL, (*key, file_id))
            yield _selection_and_adaptation_from_row(authority, cursor.fetchone(), objects=objects)

    def current(
        self,
        authority: GoogleDriveInstallationAuthorityV1,
        file_id: str,
        *,
        objects: object,
    ) -> GoogleDriveCurrentDocumentSelectionV1 | None:
        selection = self._load_current(authority, file_id)
        if selection is not None:
            _adapt_selection(selection, authority, objects)
        return selection

    def _load_current(
        self,
        authority: GoogleDriveInstallationAuthorityV1,
        file_id: str,
    ) -> GoogleDriveCurrentDocumentSelectionV1 | None:
        key = (
            str(authority.tenant_id),
            str(authority.source_instance_id),
            authority.connector_installation_id,
        )
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(_CURRENT_SELECTION_SQL, (*key, file_id))
            row = cursor.fetchone()
        return _document_selection_from_row(authority, row)

    def current_file(
        self,
        authority: GoogleDriveInstallationAuthorityV1,
        file_id: str,
        *,
        objects: object,
    ) -> GoogleDriveCurrentFileSelectionV1 | None:
        selection = self._load_current_file(authority, file_id)
        if selection is not None:
            _adapt_file_selection(selection, authority, objects)
        return selection

    def _load_current_file(
        self,
        authority: GoogleDriveInstallationAuthorityV1,
        file_id: str,
    ) -> GoogleDriveCurrentFileSelectionV1 | None:
        key = (
            str(authority.tenant_id),
            str(authority.source_instance_id),
            authority.connector_installation_id,
        )
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(_CURRENT_SELECTION_SQL, (*key, file_id))
            row = cursor.fetchone()
        return _file_selection_from_row(authority, row)

    def current_file_adaptation(
        self,
        authority: GoogleDriveInstallationAuthorityV1,
        file_id: str,
        *,
        objects: object,
    ) -> GoogleDriveMixedContentAdaptationV1 | None:
        selection = self._load_current_file(authority, file_id)
        return None if selection is None else _adapt_file_selection(selection, authority, objects)

    def current_selection(
        self,
        authority: GoogleDriveInstallationAuthorityV1,
        file_id: str,
        *,
        objects: object,
    ) -> CurrentSelection | None:
        current = self.current_selection_adaptation(authority, file_id, objects=objects)
        return None if current is None else current[0]

    def current_selection_adaptation(
        self,
        authority: GoogleDriveInstallationAuthorityV1,
        file_id: str,
        *,
        objects: object,
    ) -> tuple[CurrentSelection, CurrentAdaptation] | None:
        key = (
            str(authority.tenant_id),
            str(authority.source_instance_id),
            authority.connector_installation_id,
        )
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(_CURRENT_SELECTION_SQL, (*key, file_id))
            row = cursor.fetchone()
        return _selection_and_adaptation_from_row(authority, row, objects=objects)

    def current_adaptation(
        self,
        authority: GoogleDriveInstallationAuthorityV1,
        file_id: str,
        *,
        objects: object,
    ) -> GoogleDriveDocumentAdaptationV1 | None:
        selection = self._load_current(authority, file_id)
        return None if selection is None else _adapt_selection(selection, authority, objects)


def _selection_payload_from_row(
    authority: GoogleDriveInstallationAuthorityV1,
    row: dict[str, Any] | None,
) -> dict[str, Any] | None:
    if row is None or (
        row["installation_generation"] != authority.installation_generation
        or row["source_type"] != "google_drive"
        or row["authority_digest"] != _authority_digest(authority)
        or row["enabled"] is not True
    ):
        return None
    payload = row["selection_payload"]
    if type(payload) is not dict or _payload_digest(payload) != row["selection_digest"]:
        raise GoogleDriveAcquisitionError("Google Drive current document state is corrupted")
    return payload


def _document_selection_from_row(
    authority: GoogleDriveInstallationAuthorityV1,
    row: dict[str, Any] | None,
) -> GoogleDriveCurrentDocumentSelectionV1 | None:
    payload = _selection_payload_from_row(authority, row)
    if payload is None or payload.get("schema_version") == "google-drive-current-file-selection-v1":
        return None
    if payload.get("schema_version") != "google-drive-current-document-selection-v1":
        raise GoogleDriveAcquisitionError("Google Drive current document state is corrupted")
    try:
        selection = GoogleDriveCurrentDocumentSelectionV1.model_validate_json(
            json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")),
            strict=True,
        )
    except ValidationError as error:
        raise GoogleDriveAcquisitionError(
            "Google Drive current document state is corrupted"
        ) from error
    _validate_selection_authority(authority, selection)
    return selection


def _file_selection_from_row(
    authority: GoogleDriveInstallationAuthorityV1,
    row: dict[str, Any] | None,
) -> GoogleDriveCurrentFileSelectionV1 | None:
    payload = _selection_payload_from_row(authority, row)
    if payload is None or (
        payload.get("schema_version") == "google-drive-current-document-selection-v1"
    ):
        return None
    if payload.get("schema_version") != "google-drive-current-file-selection-v1":
        raise GoogleDriveAcquisitionError("Google Drive current document state is corrupted")
    try:
        selection = GoogleDriveCurrentFileSelectionV1.model_validate_json(
            json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")),
            strict=True,
        )
    except ValidationError as error:
        raise GoogleDriveAcquisitionError(
            "Google Drive current document state is corrupted"
        ) from error
    _validate_file_selection_authority(authority, selection)
    return selection


def _selection_and_adaptation_from_row(
    authority: GoogleDriveInstallationAuthorityV1,
    row: dict[str, Any] | None,
    *,
    objects: object,
) -> tuple[CurrentSelection, CurrentAdaptation] | None:
    payload = _selection_payload_from_row(authority, row)
    if payload is None:
        return None
    if payload.get("schema_version") == "google-drive-current-document-selection-v1":
        document = _document_selection_from_row(authority, row)
        assert document is not None
        return document, _adapt_selection(document, authority, objects)
    if payload.get("schema_version") == "google-drive-current-file-selection-v1":
        file = _file_selection_from_row(authority, row)
        assert file is not None
        return file, _adapt_file_selection(file, authority, objects)
    raise GoogleDriveAcquisitionError("Google Drive current document state is corrupted")


def _validate_receipt_authority(
    authority: GoogleDriveInstallationAuthorityV1,
    receipt: GoogleDriveRootCustodyReceiptV1,
) -> None:
    if (
        not authority.enabled
        or receipt.authority_digest != _authority_digest(authority)
        or receipt.tenant_id != authority.tenant_id
        or receipt.source_instance_id != authority.source_instance_id
        or receipt.connector_installation_id != authority.connector_installation_id
        or receipt.installation_generation != authority.installation_generation
        or not any(root.root_file_id == receipt.root_file_id for root in authority.selected_roots)
    ):
        raise GoogleDriveAcquisitionError("Google Drive custody authority does not match")


def _validate_selection_authority(
    authority: GoogleDriveInstallationAuthorityV1,
    selection: GoogleDriveCurrentDocumentSelectionV1,
) -> None:
    if (
        not authority.enabled
        or selection.authority_digest != _authority_digest(authority)
        or selection.tenant_id != authority.tenant_id
        or selection.source_instance_id != authority.source_instance_id
        or selection.connector_installation_id != authority.connector_installation_id
        or selection.installation_generation != authority.installation_generation
        or not any(
            root.root_file_id == selection.selected_root_file_id
            for root in authority.selected_roots
        )
    ):
        raise GoogleDriveAcquisitionError("Google Drive current document authority does not match")


def _validate_file_selection_authority(
    authority: GoogleDriveInstallationAuthorityV1,
    selection: GoogleDriveCurrentFileSelectionV1,
) -> None:
    if (
        not authority.enabled
        or selection.authority_digest != _authority_digest(authority)
        or selection.tenant_id != authority.tenant_id
        or selection.source_instance_id != authority.source_instance_id
        or selection.connector_installation_id != authority.connector_installation_id
        or selection.installation_generation != authority.installation_generation
        or not any(
            root.root_file_id == selection.selected_root_file_id
            for root in authority.selected_roots
        )
    ):
        raise GoogleDriveAcquisitionError("Google Drive current file authority does not match")


def _adapt_selection(
    selection: GoogleDriveCurrentDocumentSelectionV1,
    authority: GoogleDriveInstallationAuthorityV1,
    objects: object,
) -> GoogleDriveDocumentAdaptationV1:
    normalized = normalize_google_drive_document_custody_v1(
        selection.document_receipt,
        selection.root_receipt,
        authority,
        objects=objects,
    )
    return adapt_google_drive_document_v1(
        normalized,
        selection.permission_receipt,
        selection.document_receipt,
        selection.root_receipt,
        authority,
        selection.permission_policy,
        observed_at=selection.observed_at,
        objects=objects,
    )


def _adapt_file_selection(
    selection: GoogleDriveCurrentFileSelectionV1,
    authority: GoogleDriveInstallationAuthorityV1,
    objects: object,
) -> GoogleDriveMixedContentAdaptationV1:
    normalized = normalize_google_drive_mixed_file_custody_v1(
        selection.file_receipt,
        selection.root_receipt,
        authority,
        objects=objects,
    )
    return adapt_google_drive_mixed_content_v1(
        normalized,
        selection.permission_receipt,
        selection.file_receipt,
        selection.root_receipt,
        authority,
        selection.permission_policy,
        observed_at=selection.observed_at,
        objects=objects,
    )


_CURRENT_SELECTION_SQL = """
    SELECT s.selection_payload, s.selection_digest,
           i.installation_generation, i.source_type, i.authority_digest, i.enabled
    FROM connector_runtime.current_google_drive_document_state AS h
    JOIN connector_runtime.google_drive_document_state AS s
      USING (tenant_id, source_instance_id, connector_installation_id,
             installation_generation, file_id, selection_digest)
    JOIN connector_runtime.ingestion_installations AS i
      ON i.tenant_id=h.tenant_id AND i.source_instance_id=h.source_instance_id
     AND i.connector_installation_id=h.connector_installation_id
     AND i.installation_generation=h.installation_generation
    JOIN connector_runtime.current_google_drive_root_custody AS r
      ON r.tenant_id=s.tenant_id AND r.source_instance_id=s.source_instance_id
     AND r.connector_installation_id=s.connector_installation_id
     AND r.installation_generation=s.installation_generation
     AND r.root_file_id=s.root_file_id
     AND r.stable_inventory_digest=s.stable_inventory_digest
     AND r.receipt_digest=s.root_receipt_digest
    WHERE h.tenant_id=%s AND h.source_instance_id=%s
      AND h.connector_installation_id=%s AND h.file_id=%s
"""

_LOCKED_CURRENT_SELECTION_SQL = _CURRENT_SELECTION_SQL + " FOR SHARE OF h, i, r"


def _payload_digest(payload: object) -> str:
    return hashlib.sha256(
        json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
