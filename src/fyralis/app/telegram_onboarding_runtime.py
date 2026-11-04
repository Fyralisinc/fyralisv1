from __future__ import annotations

import stat
import sys
from collections.abc import Mapping
from pathlib import Path

from pydantic import ValidationError

from fyralis.app.telegram_onboarding import TelegramOnboardingService
from fyralis.connectors import (
    TelegramOfficialOwnerProcessTransportV1,
    TelegramOnboardingAuthorityV1,
    TelegramOnboardingClientV1,
    load_tdlib_native_pin_v1,
)

_REPOSITORY_ROOT = Path(__file__).resolve().parents[3]


def compose_live_telegram_onboarding_v1(
    *,
    authority_path: Path,
    library_path: Path,
    native_pin_path: Path,
    session_root: Path,
    application_version: str,
    environment: Mapping[str, str],
) -> tuple[TelegramOnboardingService, TelegramOfficialOwnerProcessTransportV1]:
    authority = _load_authority(authority_path)
    if not application_version.strip():
        raise ValueError("Telegram application version is required")
    pin = load_tdlib_native_pin_v1(native_pin_path)
    secret_names = (
        authority.api_id_reference.variable_name,
        authority.api_hash_reference.variable_name,
        authority.session_encryption_key_reference.variable_name,
    )
    owner_environment: dict[str, str] = {}
    for name in secret_names:
        value = environment.get(name)
        if value is None or not value:
            raise ValueError(f"required Telegram secret reference {name} is unavailable")
        owner_environment[name] = value
    python_path = environment.get("PYTHONPATH")
    if python_path:
        owner_environment["PYTHONPATH"] = python_path
    command = (
        sys.executable,
        str(_REPOSITORY_ROOT / "scripts" / "run_telegram_tdlib_owner.py"),
        "--library",
        str(Path(library_path).resolve()),
        "--native-pin",
        str(Path(native_pin_path).resolve()),
        "--configuration",
        str(Path(authority_path).resolve()),
        "--session-root",
        str(Path(session_root).resolve()),
        "--application-version",
        application_version,
    )
    transport = TelegramOfficialOwnerProcessTransportV1(
        command,
        expected_source_commit=pin.source_commit,
        expected_tdlib_version=pin.expected_version,
        environment=owner_environment,
        startup_timeout_milliseconds=30_000,
        exchange_timeout_milliseconds=60_000,
        max_response_bytes=authority.limits.max_process_response_bytes,
    )
    client = TelegramOnboardingClientV1(authority, transport)
    return TelegramOnboardingService(authority, client), transport


def _load_authority(path: Path) -> TelegramOnboardingAuthorityV1:
    raw_path = Path(path)
    if raw_path.is_symlink() or not raw_path.is_file():
        raise ValueError("Telegram onboarding authority is unavailable")
    resolved = raw_path.resolve()
    if stat.S_IMODE(resolved.stat().st_mode) & 0o077:
        raise ValueError("Telegram onboarding authority permissions are too broad")
    try:
        return TelegramOnboardingAuthorityV1.model_validate_json(
            resolved.read_bytes(),
            strict=True,
        )
    except (OSError, ValidationError) as error:
        raise ValueError("Telegram onboarding authority is malformed") from error


__all__ = ["compose_live_telegram_onboarding_v1"]
