from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import cast

from pydantic import ValidationError

from fyralis.connectors.runtime import (
    TrialCaptureAuthorityV1,
    TrialCustodyError,
    TrialFileCustody,
)
from fyralis.connectors.telegram import (
    TelegramAcquisitionClientV1,
    TelegramAcquisitionError,
    TelegramAuthorizationStateKindV1,
    TelegramChatKindV1,
    TelegramInstallationConfigV1,
    TelegramNormalizationError,
    TelegramProcessRuntimeError,
    load_tdlib_native_pin_v1,
    normalize_telegram_raw_page_v1,
    telegram_authority_digest_v1,
)
from fyralis.connectors.telegram.custody import telegram_raw_page_bundle_v1
from fyralis.connectors.telegram.official_owner_transport import (
    TelegramOfficialOwnerProcessTransportV1,
)

_SOURCE = "telegram"
_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run one bounded, read-only Telegram live qualification"
    )
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--session-root", type=Path, required=True)
    parser.add_argument("--library", type=Path, required=True)
    parser.add_argument("--native-pin", type=Path, required=True)
    parser.add_argument("--application-version", required=True)
    parser.add_argument("--max-pages", type=int, default=100_000)
    parser.add_argument("--acknowledge-telegram-terms", action="store_true")
    parser.add_argument("--acknowledge-live-read", action="store_true")
    parser.add_argument("--replay-only", action="store_true")
    return parser


def _canonical_bytes(value: object) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def _protected_file(path: Path, label: str) -> tuple[Path, bytes]:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{label} is unavailable")
    resolved = path.resolve()
    if stat.S_IMODE(resolved.stat().st_mode) & 0o077:
        raise ValueError(f"{label} permissions are too broad")
    return resolved, resolved.read_bytes()


def _external_directory(path: Path, label: str) -> Path:
    if path.is_symlink():
        raise ValueError(f"{label} cannot be a symlink")
    resolved = path.resolve()
    if resolved == _REPOSITORY_ROOT or _REPOSITORY_ROOT in resolved.parents:
        raise ValueError(f"{label} must be outside the repository")
    resolved.mkdir(parents=True, exist_ok=True)
    resolved.chmod(0o700)
    if stat.S_IMODE(resolved.stat().st_mode) != 0o700:
        raise ValueError(f"{label} must use mode 0700")
    return resolved


def _configuration(path: Path) -> tuple[TelegramInstallationConfigV1, bytes, Path]:
    resolved, raw = _protected_file(path, "Telegram configuration")
    try:
        configuration = TelegramInstallationConfigV1.model_validate_json(raw, strict=True)
    except ValidationError as error:
        raise ValueError("Telegram configuration is malformed") from error
    if not configuration.enabled:
        raise ValueError("Telegram configuration is disabled")
    non_private = {
        item.chat_id
        for item in configuration.selected_dialogs
        if item.kind is not TelegramChatKindV1.PRIVATE
    }
    audiences = {item.chat_id for item in configuration.dialog_audiences}
    if audiences != non_private:
        raise ValueError("every selected non-private Telegram dialog requires an audience")
    return configuration, raw, resolved


def _write_once(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    if path.exists():
        if path.read_bytes() != content:
            raise ValueError("Telegram qualification artifact contains different bytes")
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


class _LiveOwner:
    def __init__(
        self,
        configuration: TelegramInstallationConfigV1,
        transport: TelegramOfficialOwnerProcessTransportV1,
    ) -> None:
        self._transport = transport
        self._client = TelegramAcquisitionClientV1(
            configuration,
            transport,
            current_configuration=lambda: configuration,
        )

    def authorization_state(self) -> TelegramAuthorizationStateKindV1:
        return self._client.authorization_state().state

    def verify_account(self) -> int:
        return self._client.verify_account_identity().user_id

    def exchange(self, request: bytes) -> bytes:
        return self._transport.exchange(request)

    def close(self) -> None:
        self._transport.close()


def _secret_environment(configuration: TelegramInstallationConfigV1) -> dict[str, str]:
    references = (
        configuration.api_id_reference.variable_name,
        configuration.api_hash_reference.variable_name,
        configuration.session_encryption_key_reference.variable_name,
    )
    values: dict[str, str] = {}
    for reference in references:
        if not reference.startswith("FYRALIS_TELEGRAM_"):
            raise ValueError("Telegram live secret reference is outside the allowed namespace")
        value = os.environ.get(reference)
        if not value:
            raise ValueError("required Telegram secret reference is unavailable")
        values[reference] = value
    return values


def _live_transport(
    configuration: TelegramInstallationConfigV1,
    args: argparse.Namespace,
    configuration_path: Path,
) -> _LiveOwner:
    pin = load_tdlib_native_pin_v1(args.native_pin)
    environment = _secret_environment(configuration)
    environment["PYTHONPATH"] = f"{_REPOSITORY_ROOT / 'src'}:{_REPOSITORY_ROOT}"
    transport = TelegramOfficialOwnerProcessTransportV1(
        (
            sys.executable,
            str(_REPOSITORY_ROOT / "scripts" / "run_telegram_tdlib_owner.py"),
            "--library",
            str(args.library),
            "--native-pin",
            str(args.native_pin),
            "--configuration",
            str(configuration_path),
            "--session-root",
            str(args.session_root),
            "--application-version",
            args.application_version,
        ),
        expected_source_commit=pin.source_commit,
        expected_tdlib_version=pin.expected_version,
        environment=environment,
        startup_timeout_milliseconds=30_000,
        exchange_timeout_milliseconds=60_000,
        max_response_bytes=configuration.limits.max_process_response_bytes,
    )
    return _LiveOwner(configuration, transport)


def _resource(chat_id: int | None) -> str:
    return "updates" if chat_id is None else f"history:{chat_id}"


def _capture(
    custody: TrialFileCustody,
    configuration: TelegramInstallationConfigV1,
    owner: _LiveOwner,
    *,
    max_pages: int,
) -> tuple[str, ...]:
    client = TelegramAcquisitionClientV1(
        configuration,
        owner,
        current_configuration=lambda: configuration,
    )
    coordinates: tuple[int | None, ...] = (
        None,
        *(item.chat_id for item in configuration.selected_dialogs),
    )
    resources = tuple(_resource(item) for item in coordinates)
    captured_pages = sum(custody.checkpoint(_SOURCE, item).sequence for item in resources)
    for chat_id, resource in zip(coordinates, resources, strict=True):
        checkpoint = custody.checkpoint(_SOURCE, resource)
        while not checkpoint.complete:
            if captured_pages >= max_pages:
                raise ValueError("Telegram qualification page bound exceeded")
            page = (
                client.fetch_update_batch(cursor=checkpoint.cursor)
                if chat_id is None
                else client.fetch_history_page(chat_id, cursor=checkpoint.cursor)
            )
            custody.commit_page(
                source_type=_SOURCE,
                resource_id=resource,
                cursor_before=checkpoint.cursor,
                cursor_after=page.next_cursor,
                complete=page.complete,
                raw_response=telegram_raw_page_bundle_v1(configuration, page),
            )
            captured_pages += 1
            checkpoint = custody.checkpoint(_SOURCE, resource)
    return resources


def _normalize(
    custody: TrialFileCustody,
    configuration: TelegramInstallationConfigV1,
    output: Path,
) -> tuple[list[str], int]:
    digests: list[str] = []
    message_occurrences = 0
    for _, raw in custody.iter_all_pages(_SOURCE):
        dossier = normalize_telegram_raw_page_v1(raw, configuration)
        normalized = _canonical_bytes(dossier.model_dump(mode="json"))
        digest = hashlib.sha256(normalized).hexdigest()
        _write_once(output / "normalized" / f"{digest}.json", normalized)
        digests.append(digest)
        message_occurrences += len(dossier.messages)
    stored = {path.stem for path in (output / "normalized").glob("*.json")}
    if stored != set(digests):
        raise ValueError("Telegram normalized directory contains unexpected artifacts")
    return sorted(digests), message_occurrences


def _run(args: argparse.Namespace) -> dict[str, object]:
    configuration, raw_configuration, configuration_path = _configuration(args.configuration)
    if not 1 <= args.max_pages <= 1_000_000:
        raise ValueError("Telegram qualification page bound is invalid")
    pin = load_tdlib_native_pin_v1(args.native_pin)
    output = _external_directory(args.output_root, "Telegram qualification output")
    custody = TrialFileCustody(output / "capture")
    custody.bind_authority(
        TrialCaptureAuthorityV1(
            tenant_id=configuration.tenant_id,
            source_instance_id=configuration.source_instance_id,
            connector_installation_id=configuration.connector_installation_id,
            installation_generation=configuration.installation_generation,
            configuration_digest=hashlib.sha256(raw_configuration).hexdigest(),
        )
    )
    resources = tuple(
        [_resource(None), *(_resource(item.chat_id) for item in configuration.selected_dialogs)]
    )
    if args.replay_only:
        manifest = custody.verify_sealed()
    else:
        if not args.acknowledge_telegram_terms:
            raise ValueError("Telegram terms authority was not acknowledged")
        if not args.acknowledge_live_read:
            raise ValueError("live Telegram read was not acknowledged")
        session = _external_directory(args.session_root, "Telegram session root")
        args.session_root = session
        owner = _live_transport(configuration, args, configuration_path)
        try:
            if owner.authorization_state() is not TelegramAuthorizationStateKindV1.READY:
                raise ValueError("Telegram session is not authorized and ready")
            if owner.verify_account() != configuration.expected_account_user_id:
                raise ValueError("Telegram provider account changed")
            _capture(custody, configuration, owner, max_pages=args.max_pages)
        finally:
            owner.close()
        manifest = custody.seal(_SOURCE, resources)
    if manifest.resource_ids != tuple(sorted(resources)):
        raise ValueError("Telegram sealed resources do not match configuration")
    digests, messages = _normalize(custody, configuration, output)
    pages = sum(custody.checkpoint(_SOURCE, item).sequence for item in resources)
    receipt: dict[str, object] = {
        "schema_version": "telegram-live-qualification-v1",
        "authority": {
            "tenant_id": configuration.tenant_id,
            "source_instance_id": configuration.source_instance_id,
            "connector_installation_id": configuration.connector_installation_id,
            "installation_generation": configuration.installation_generation,
            "account_user_id": configuration.expected_account_user_id,
            "authority_digest": telegram_authority_digest_v1(configuration),
        },
        "runtime": {
            "source_commit": pin.source_commit,
            "tdlib_version": pin.expected_version,
            "target_platform": pin.target_platform,
        },
        "capture": {
            "history_resources": len(configuration.selected_dialogs),
            "pages": pages,
            "raw_objects": len(manifest.raw_object_digests),
            "update_resources": 1,
        },
        "capture_digest": manifest.capture_digest,
        "normalized": {
            "message_occurrences": messages,
            "normalized_digests": digests,
            "pages": len(digests),
        },
        "claims": {
            "database_write": False,
            "model_egress": False,
            "production_qualified": False,
            "telegram_write": False,
            "think_activation": False,
        },
    }
    _write_once(output / "qualification-receipt.json", _canonical_bytes(receipt))
    return receipt


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        receipt = _run(args)
    except (
        OSError,
        TelegramAcquisitionError,
        TelegramNormalizationError,
        TelegramProcessRuntimeError,
        TrialCustodyError,
        ValidationError,
        ValueError,
    ) as error:
        print(f"Telegram live qualification failed safely: {error}", file=sys.stderr)
        return 1
    normalized = cast(dict[str, object], receipt["normalized"])
    print(
        "Telegram live qualification sealed: "
        f"messages={normalized['message_occurrences']} credential_logged=false"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
