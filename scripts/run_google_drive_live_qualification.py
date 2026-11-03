from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
import tempfile
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import cast

from pydantic import BaseModel, SecretStr, ValidationError

from fyralis.connectors.google_drive import (
    GoogleDriveAcquisitionError,
    GoogleDriveContentDispositionV1,
    GoogleDriveContentFamilyV1,
    GoogleDriveDocumentCustodyReceiptV1,
    GoogleDriveDocumentNormalizationError,
    GoogleDriveFileCustodyReceiptV1,
    GoogleDriveFilePermissionCustodyReceiptV1,
    GoogleDrivePermissionCustodyReceiptV1,
    GoogleDriveProviderFreeClientV1,
    GoogleDriveProviderFreeConfigV1,
    GoogleDriveRootCustodyReceiptV1,
    classify_google_drive_inventory_v1,
    custody_google_drive_document_read_v1,
    custody_google_drive_file_permission_fence_v1,
    custody_google_drive_file_read_v1,
    custody_google_drive_permission_fence_v1,
    custody_google_drive_root_capture_v1,
    google_drive_authority_digest_v1,
    normalize_google_drive_document_custody_v1,
    normalize_google_drive_mixed_file_custody_v1,
    replay_google_drive_file_permission_custody_v1,
    replay_google_drive_permission_custody_v1,
    replay_google_drive_root_custody_v1,
)
from fyralis.connectors.http import SourceHttpError, SourceRuntimeCredentialV1
from fyralis.connectors.runtime import RawBrokerReceiptV1, RawObjectReceiptV2
from fyralis.connectors.runtime.custody import RawCustodyConflict, RawCustodyError

_TOKEN_ENVIRONMENT = "FYRALIS_GOOGLE_DRIVE_ACCESS_TOKEN"
_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
_OBJECT_KEY = re.compile(r"^raw/v2/[a-f0-9]{64}$")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run one bounded, read-only Google Drive live qualification"
    )
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--acknowledge-live-read", action="store_true")
    parser.add_argument("--replay-only", action="store_true")
    return parser


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def _config(path: Path) -> tuple[GoogleDriveProviderFreeConfigV1, bytes]:
    if path.is_symlink() or not path.is_file():
        raise ValueError("Google Drive configuration is unavailable")
    resolved = path.resolve()
    if stat.S_IMODE(resolved.stat().st_mode) & 0o077:
        raise ValueError("Google Drive configuration permissions are too broad")
    raw = resolved.read_bytes()
    try:
        configuration = GoogleDriveProviderFreeConfigV1.model_validate_json(raw, strict=True)
    except ValidationError as error:
        raise ValueError("Google Drive configuration is malformed") from error
    if not configuration.authority.enabled:
        raise ValueError("Google Drive configuration is disabled")
    return configuration, raw


def _external(path: Path) -> Path:
    if path.is_symlink():
        raise ValueError("Google Drive qualification output cannot be a symlink")
    resolved = path.resolve()
    if resolved == _REPOSITORY_ROOT or _REPOSITORY_ROOT in resolved.parents:
        raise ValueError("Google Drive qualification output must be outside the repository")
    resolved.mkdir(parents=True, exist_ok=True)
    resolved.chmod(0o700)
    return resolved


def _write_once(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    if path.exists():
        if path.is_symlink() or path.read_bytes() != content:
            raise ValueError("Google Drive qualification artifact contains different bytes")
        path.chmod(0o600)
        return
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        path.chmod(0o600)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


class _LocalRawObjects:
    def __init__(self, root: Path) -> None:
        self.root = root

    def put_if_absent(self, key: str, content: bytes, content_digest: str) -> RawObjectReceiptV2:
        if not _OBJECT_KEY.fullmatch(key) or hashlib.sha256(content).hexdigest() != content_digest:
            raise RawCustodyConflict("Google Drive local raw object identity is invalid")
        path = self.root / key
        _write_once(path, content)
        return RawObjectReceiptV2(
            object_key=key,
            content_digest=content_digest,
            content_length=len(content),
        )

    def read(self, key: str) -> bytes:
        if not _OBJECT_KEY.fullmatch(key):
            raise RawCustodyError("Google Drive local raw object identity is invalid")
        path = self.root / key
        if path.is_symlink() or not path.is_file():
            raise RawCustodyError("Google Drive local raw object is unavailable")
        return path.read_bytes()


class _LocalConfirmedBroker:
    def __init__(self, root: Path) -> None:
        self.root = root

    def publish_confirmed(
        self, *, stream_name: str, message_key: str, message: bytes
    ) -> RawBrokerReceiptV1:
        if not re.fullmatch(r"[a-f0-9]{64}", message_key):
            raise RawCustodyConflict("Google Drive local broker key is invalid")
        _write_once(self.root / f"{message_key}.json", message)
        return RawBrokerReceiptV1(
            stream_name=stream_name,
            partition=0,
            offset=int(message_key[:15], 16),
            message_key=message_key,
            message_digest=hashlib.sha256(message).hexdigest(),
        )


def _identity(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _receipt_path(output: Path, family: str, identity: str) -> Path:
    return output / "receipts" / family / f"{_identity(identity)}.json"


def _load[Model: BaseModel](path: Path, model: type[Model]) -> Model | None:
    if not path.exists():
        return None
    if path.is_symlink() or not path.is_file():
        raise ValueError("Google Drive qualification receipt is unavailable")
    return model.model_validate_json(path.read_bytes(), strict=True)


def _store(path: Path, value: BaseModel) -> None:
    _write_once(path, _canonical(value.model_dump(mode="json")))


def _root_receipts(
    configuration: GoogleDriveProviderFreeConfigV1,
    output: Path,
    objects: _LocalRawObjects,
    broker: _LocalConfirmedBroker,
    client: GoogleDriveProviderFreeClientV1 | None,
) -> dict[str, GoogleDriveRootCustodyReceiptV1]:
    receipts: dict[str, GoogleDriveRootCustodyReceiptV1] = {}
    for root in configuration.authority.selected_roots:
        path = _receipt_path(output, "roots", root.root_file_id)
        receipt = _load(path, GoogleDriveRootCustodyReceiptV1)
        if receipt is None:
            if client is None:
                raise ValueError("Google Drive root receipt is unavailable during replay")
            capture = client.capture_selected_root_consistently(root.root_file_id)
            receipt = custody_google_drive_root_capture_v1(
                capture, configuration.authority, objects=objects, broker=broker
            )
            _store(path, receipt)
        replay_google_drive_root_custody_v1(receipt, configuration.authority, objects=objects)
        receipts[root.root_file_id] = receipt
    return receipts


def _normalize_file(
    *,
    configuration: GoogleDriveProviderFreeConfigV1,
    output: Path,
    objects: _LocalRawObjects,
    broker: _LocalConfirmedBroker,
    client: GoogleDriveProviderFreeClientV1 | None,
    root_receipt: GoogleDriveRootCustodyReceiptV1,
    file_id: str,
    family: GoogleDriveContentFamilyV1,
) -> tuple[str, str, str]:
    authority = configuration.authority
    if family is GoogleDriveContentFamilyV1.GOOGLE_DOC:
        content_path = _receipt_path(output, "documents", file_id)
        permission_path = _receipt_path(output, "document-permissions", file_id)
        content = _load(content_path, GoogleDriveDocumentCustodyReceiptV1)
        permission = _load(permission_path, GoogleDrivePermissionCustodyReceiptV1)
        if content is None or permission is None:
            if client is None:
                raise ValueError("Google Drive document receipt is unavailable during replay")
            document_fence = client.read_custodied_google_doc_with_permissions(
                root_receipt, objects, file_id
            )
            content = custody_google_drive_document_read_v1(
                document_fence.document_read,
                root_receipt,
                authority,
                objects=objects,
                broker=broker,
            )
            permission = custody_google_drive_permission_fence_v1(
                document_fence,
                content,
                root_receipt,
                authority,
                objects=objects,
                broker=broker,
            )
            _store(content_path, content)
            _store(permission_path, permission)
        replay_google_drive_permission_custody_v1(
            permission, content, root_receipt, authority, objects=objects
        )
        document_normalized = normalize_google_drive_document_custody_v1(
            content, root_receipt, authority, objects=objects
        )
        status = "normalized"
        normalized_family = "google_doc"
        normalized_json = document_normalized.model_dump(mode="json")
    else:
        content_path = _receipt_path(output, "files", file_id)
        permission_path = _receipt_path(output, "file-permissions", file_id)
        file_content = _load(content_path, GoogleDriveFileCustodyReceiptV1)
        file_permission = _load(permission_path, GoogleDriveFilePermissionCustodyReceiptV1)
        if file_content is None or file_permission is None:
            if client is None:
                raise ValueError("Google Drive file receipt is unavailable during replay")
            file_fence = client.read_custodied_file_with_permissions(root_receipt, objects, file_id)
            file_content = custody_google_drive_file_read_v1(
                file_fence.file_read,
                root_receipt,
                authority,
                objects=objects,
                broker=broker,
            )
            file_permission = custody_google_drive_file_permission_fence_v1(
                file_fence,
                file_content,
                root_receipt,
                authority,
                objects=objects,
                broker=broker,
            )
            _store(content_path, file_content)
            _store(permission_path, file_permission)
        replay_google_drive_file_permission_custody_v1(
            file_permission, file_content, root_receipt, authority, objects=objects
        )
        mixed_normalized = normalize_google_drive_mixed_file_custody_v1(
            file_content, root_receipt, authority, objects=objects
        )
        status = mixed_normalized.status.value
        normalized_family = mixed_normalized.content_family
        normalized_json = mixed_normalized.model_dump(mode="json")
    raw = _canonical(normalized_json)
    digest = hashlib.sha256(raw).hexdigest()
    _write_once(output / "normalized" / f"{digest}.json", raw)
    return normalized_family, status, digest


def _run(args: argparse.Namespace) -> dict[str, object]:
    configuration, raw_configuration = _config(args.configuration)
    output = _external(args.output_root)
    objects = _LocalRawObjects(output / "custody")
    broker = _LocalConfirmedBroker(output / "broker-confirmations")
    client: GoogleDriveProviderFreeClientV1 | None = None
    if not args.replay_only:
        if not args.acknowledge_live_read:
            raise ValueError("live Google Drive read was not acknowledged")
        token = os.environ.get(_TOKEN_ENVIRONMENT)
        if not token:
            raise ValueError("Google Drive credential reference is unavailable")
        client = GoogleDriveProviderFreeClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr(token)),
            current_authority=lambda: configuration.authority,
            current_custody=lambda _: None,
        )
    roots = _root_receipts(configuration, output, objects, broker, client)
    if client is not None:
        client = GoogleDriveProviderFreeClientV1(
            configuration,
            SourceRuntimeCredentialV1(
                secret=SecretStr(cast(str, os.environ.get(_TOKEN_ENVIRONMENT)))
            ),
            current_authority=lambda: configuration.authority,
            current_custody=lambda root_id: roots.get(root_id),
        )

    counts: Counter[str] = Counter()
    normalized_digests: list[str] = []
    file_count = 0
    for root_receipt in dict(sorted(roots.items())).values():
        stable = replay_google_drive_root_custody_v1(
            root_receipt, configuration.authority, objects=objects
        )
        coverage = classify_google_drive_inventory_v1(stable.inventory)
        file_count += len(coverage.files)
        for manifest in coverage.files:
            if manifest.disposition is GoogleDriveContentDispositionV1.UNSUPPORTED:
                counts["unsupported"] += 1
                continue
            if manifest.disposition is GoogleDriveContentDispositionV1.CONTROL_ONLY:
                continue
            family, status, digest = _normalize_file(
                configuration=configuration,
                output=output,
                objects=objects,
                broker=broker,
                client=client,
                root_receipt=root_receipt,
                file_id=manifest.file_id,
                family=manifest.content_family,
            )
            counts[family] += 1
            counts[status] += 1
            normalized_digests.append(digest)
    normalized_digests.sort()
    stored_digests = {item.stem for item in (output / "normalized").glob("*.json")}
    if stored_digests != set(normalized_digests):
        raise ValueError("Google Drive normalized directory contains unexpected artifacts")
    parked = sum(
        value
        for key, value in counts.items()
        if key in {"ocr_required", "encrypted", "malformed", "limit_exceeded", "empty"}
    )
    receipt: dict[str, object] = {
        "schema_version": "google-drive-live-qualification-v1",
        "authority": {
            "tenant_id": configuration.authority.tenant_id,
            "source_instance_id": configuration.authority.source_instance_id,
            "connector_installation_id": configuration.authority.connector_installation_id,
            "installation_generation": configuration.authority.installation_generation,
            "provider_principal_id": configuration.authority.provider_principal_id,
            "authority_digest": google_drive_authority_digest_v1(configuration.authority),
            "configuration_digest": hashlib.sha256(raw_configuration).hexdigest(),
        },
        "capture": {
            "files": file_count,
            "normalized": counts["normalized"],
            "parked": parked,
            "roots": len(roots),
            "unsupported": counts["unsupported"],
        },
        "normalized": {
            **{family.value: counts[family.value] for family in GoogleDriveContentFamilyV1},
            "normalized_digests": normalized_digests,
        },
        "claims": {
            "database_write": False,
            "drive_write": False,
            "model_egress": False,
            "production_qualified": False,
            "think_activation": False,
        },
    }
    _write_once(output / "qualification-receipt.json", _canonical(receipt))
    return receipt


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        receipt = _run(args)
    except (
        GoogleDriveAcquisitionError,
        GoogleDriveDocumentNormalizationError,
        OSError,
        RawCustodyError,
        SourceHttpError,
        ValidationError,
        ValueError,
    ) as error:
        print(f"Google Drive live qualification failed safely: {error}", file=sys.stderr)
        return 1
    capture = cast(dict[str, object], receipt["capture"])
    print(
        "Google Drive live qualification sealed: "
        f"files={capture['files']} normalized={capture['normalized']} "
        "credential_logged=false"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
