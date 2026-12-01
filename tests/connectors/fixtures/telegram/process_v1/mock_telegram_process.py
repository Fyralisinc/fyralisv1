#!/usr/bin/env python3
from __future__ import annotations

import base64
import hashlib
import json
import os
import socket
import sys
import time


def emit(value: dict[str, object]) -> None:
    sys.stdout.write(json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n")
    sys.stdout.flush()


account_user_id = int(os.environ["FYRALIS_TELEGRAM_MOCK_ACCOUNT_USER_ID"])
mode = os.environ.get("FYRALIS_TELEGRAM_MOCK_MODE", "normal")
emit(
    {
        "account_user_id": account_user_id,
        "network_isolated": all(name == "lo" for _, name in socket.if_nameindex()),
        "protocol_version": 1,
        "runtime_kind": "provider_free_mock",
        "runtime_version": "telegram-mock-v1",
        "schema_version": "fyralis-telegram-process-handshake-v1",
    }
)

for line in sys.stdin.buffer:
    if mode == "timeout":
        time.sleep(60)
        continue
    if mode == "crash":
        raise SystemExit(17)
    request = json.loads(line)
    method = request["method"]
    cursor = request.get("cursor")
    chat_id = request.get("chat_id")
    if method == "update_batch":
        first = cursor is None
        payload = json.dumps(
            {"sequence": 1 if first else 2, "updates": []},
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        emit(
            {
                "account_user_id": account_user_id,
                "chat_id": None,
                "chat_ids": [-1000001] if first else [],
                "complete": not first,
                "item_count": 1 if first else 0,
                "method": method,
                "next_cursor": "updates:1" if first else None,
                "protocol_version": 1,
                "provider_payload_base64": base64.b64encode(payload).decode(),
                "provider_payload_sha256": hashlib.sha256(payload).hexdigest(),
                "request_cursor": cursor,
            }
        )
    elif method == "history_page":
        payload = json.dumps(
            {"chat_id": chat_id, "synthetic_message_count": 25},
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        emit(
            {
                "account_user_id": account_user_id,
                "chat_id": chat_id,
                "chat_ids": [],
                "complete": True,
                "item_count": 25,
                "method": method,
                "next_cursor": None,
                "protocol_version": 1,
                "provider_payload_base64": base64.b64encode(payload).decode(),
                "provider_payload_sha256": hashlib.sha256(payload).hexdigest(),
                "request_cursor": cursor,
            }
        )
    else:
        emit({"error": "unsupported synthetic method", "method": method, "protocol_version": 1})
