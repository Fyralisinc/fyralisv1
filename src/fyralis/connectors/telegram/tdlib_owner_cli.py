"""Packaged official TDLib owner entry point, also usable through ``python -m``."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from pydantic import SecretStr, ValidationError

from fyralis.connectors.telegram.tdlib import (
    TDLibJsonBindingV1,
    TDLibJsonClientV1,
    load_tdlib_native_pin_v1,
)
from fyralis.connectors.telegram.tdlib_adapter import TelegramTDLibProcessAdapterV1
from fyralis.connectors.telegram.tdlib_owner import (
    TelegramTDLibOwnerHandshakeV1,
    serve_tdlib_owner_v1,
)
from fyralis.connectors.telegram.tdlib_session import (
    TDLibSessionBootstrapConfigV1,
    bootstrap_tdlib_session_v1,
    prepare_tdlib_session_root_v1,
)
from fyralis.connectors.telegram.types import (
    TelegramInstallationConfigV1,
    TelegramOnboardingAuthorityV1,
)


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run one official TDLib owner process")
    parser.add_argument("--library", type=Path, required=True)
    parser.add_argument("--native-pin", type=Path, required=True)
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--session-root", type=Path, required=True)
    parser.add_argument("--application-version", required=True)
    return parser.parse_args()


def _configuration(
    path: Path,
) -> TelegramInstallationConfigV1 | TelegramOnboardingAuthorityV1:
    if path.is_symlink() or not path.is_file():
        raise ValueError("Telegram owner configuration path is invalid")
    raw = path.read_bytes()
    try:
        return TelegramInstallationConfigV1.model_validate_json(raw, strict=True)
    except ValidationError:
        return TelegramOnboardingAuthorityV1.model_validate_json(raw, strict=True)


def _secret(name: str) -> SecretStr:
    value = os.environ.get(name)
    if value is None or not value:
        raise ValueError("required Telegram secret reference is unavailable")
    return SecretStr(value)


def main() -> int:
    try:
        args = _arguments()
        configuration = _configuration(args.configuration)
        pin = load_tdlib_native_pin_v1(args.native_pin)
        api_id_raw = _secret(configuration.api_id_reference.variable_name).get_secret_value()
        if not api_id_raw.isdigit():
            raise ValueError("Telegram API ID reference is invalid")
        binding = TDLibJsonBindingV1(args.library, pin)
        client = TDLibJsonClientV1(
            binding,
            max_response_bytes=configuration.limits.max_process_response_bytes,
            max_buffered_updates=configuration.limits.max_updates_per_batch,
        )
        paths = prepare_tdlib_session_root_v1(args.session_root)
        bootstrap_tdlib_session_v1(
            client,
            TDLibSessionBootstrapConfigV1(
                api_id=int(api_id_raw),
                api_hash=_secret(configuration.api_hash_reference.variable_name),
                database_encryption_key=_secret(
                    configuration.session_encryption_key_reference.variable_name
                ),
                application_version=args.application_version,
            ),
            paths,
        )
        adapter = TelegramTDLibProcessAdapterV1(client, configuration)
        serve_tdlib_owner_v1(
            adapter,
            sys.stdin.buffer,
            sys.stdout.buffer,
            TelegramTDLibOwnerHandshakeV1(
                schema_version="fyralis-telegram-tdlib-owner-handshake-v1",
                protocol_version=1,
                runtime_kind="official_tdlib",
                tdlib_version=binding.version,
                source_commit=pin.source_commit,
            ),
            max_request_bytes=configuration.limits.max_process_response_bytes,
        )
        return 0
    except Exception:
        print("Telegram TDLib owner exited safely", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
