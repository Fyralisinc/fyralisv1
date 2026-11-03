from __future__ import annotations

import sys
from pathlib import Path

import pytest

from fyralis.connectors.telegram.official_owner_transport import (
    TelegramOfficialOwnerProcessTransportV1,
)

COMMIT = "4c6377aa7386c39217878a9a56d581922ad37ca4"


def _owner(path: Path, *, commit: str = COMMIT) -> None:
    path.write_text(
        """import json, sys
print(json.dumps({
    'protocol_version': 1,
    'runtime_kind': 'official_tdlib',
    'schema_version': 'fyralis-telegram-tdlib-owner-handshake-v1',
    'source_commit': '__COMMIT__',
    'tdlib_version': '1.8.69',
}, sort_keys=True, separators=(',', ':')), flush=True)
for line in sys.stdin.buffer:
    if line.strip():
        sys.stdout.buffer.write(b'{\"ok\":true}\\n')
        sys.stdout.buffer.flush()
""".replace("__COMMIT__", commit),
        encoding="utf-8",
    )


def test_official_owner_transport_validates_handshake_and_exchanges(tmp_path: Path) -> None:
    owner = tmp_path / "owner.py"
    _owner(owner)
    transport = TelegramOfficialOwnerProcessTransportV1(
        (sys.executable, str(owner)),
        expected_source_commit=COMMIT,
        expected_tdlib_version="1.8.69",
        environment={"FYRALIS_TELEGRAM_API_ID": "synthetic"},
        startup_timeout_milliseconds=2_000,
        exchange_timeout_milliseconds=2_000,
        max_response_bytes=1_024,
    )
    try:
        assert transport.handshake.runtime_kind == "official_tdlib"
        assert transport.exchange(b'{"method":"probe"}') == b'{"ok":true}'
        assert transport.request_count == 1
        assert "synthetic" not in repr(transport)
    finally:
        transport.close()
    assert not transport.running


def test_official_owner_transport_rejects_wrong_native_identity(tmp_path: Path) -> None:
    owner = tmp_path / "owner.py"
    _owner(owner, commit="0" * 40)
    with pytest.raises(RuntimeError, match="handshake"):
        TelegramOfficialOwnerProcessTransportV1(
            (sys.executable, str(owner)),
            expected_source_commit=COMMIT,
            expected_tdlib_version="1.8.69",
            environment={},
            startup_timeout_milliseconds=2_000,
            exchange_timeout_milliseconds=2_000,
            max_response_bytes=1_024,
        )
