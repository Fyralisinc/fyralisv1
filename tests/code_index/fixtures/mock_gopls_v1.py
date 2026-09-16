#!/usr/bin/python3
"""Deterministic stdio JSON-RPC fixture for the sandboxed gopls adapter."""

import json
import sys


def read_message():
    headers = {}
    while True:
        line = sys.stdin.buffer.readline()
        if not line:
            return None
        if line == b"\r\n":
            break
        key, value = line.decode("ascii").split(":", 1)
        headers[key.lower()] = value.strip()
    return json.loads(sys.stdin.buffer.read(int(headers["content-length"])))


def send(value):
    payload = json.dumps(value, separators=(",", ":")).encode()
    sys.stdout.buffer.write(f"Content-Length: {len(payload)}\r\n\r\n".encode() + payload)
    sys.stdout.buffer.flush()


for message in iter(read_message, None):
    method = message.get("method")
    if method == "initialize":
        send(
            {
                "jsonrpc": "2.0",
                "id": message["id"],
                "result": {"capabilities": {}},
            }
        )
    elif method == "initialized":
        send(
            {
                "jsonrpc": "2.0",
                "id": "server-config-1",
                "method": "workspace/configuration",
                "params": {"items": [{"section": "gopls"}]},
            }
        )
    elif method == "textDocument/definition":
        send(
            {
                "jsonrpc": "2.0",
                "id": message["id"],
                "result": {
                    "uri": "file:///workspace/target.go",
                    "range": {
                        "start": {"line": 2, "character": 4},
                        "end": {"line": 2, "character": 10},
                    },
                },
            }
        )
    elif method == "shutdown":
        send({"jsonrpc": "2.0", "id": message["id"], "result": None})
    elif method == "exit":
        raise SystemExit(0)
    elif "id" in message and "method" not in message:
        if message["id"] != "server-config-1" or message.get("result") != [None]:
            raise RuntimeError("unexpected configuration response")
    elif method == "textDocument/didOpen":
        document = message["params"]["textDocument"]
        if (
            document["uri"] != "file:///workspace/query.go"
            or "package fixture" not in document["text"]
        ):
            raise RuntimeError("unexpected opened document")
    else:
        raise RuntimeError(f"unexpected message: {message!r}")
