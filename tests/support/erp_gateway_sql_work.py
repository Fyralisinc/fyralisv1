"""Opt-in native gateway work observer; no SQL text, parameters or credentials retained."""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

_TABLES = {
    "ingestion_installations",
    "ingestion_resources",
    "raw_capture_attempts",
    "ingestion_operator_events",
}
_ROUTES = {"issue", "authorize", "complete", "failure", "abandon"}
_RESOURCES = {
    kind + suffix
    for kind in ("parties", "products", "invoices", "inventory_movements")
    for suffix in ("", ":live", ":backfill")
}


class GatewaySqlWorkObserver:
    def __init__(self, connect: Callable[[], Any], path: Path):
        self.native_connect, self.path = connect, path
        self.local = threading.local()
        self.lock = threading.Lock()

    def _execute(self, execute: Callable[..., Any], query: Any, *args: Any, **kwargs: Any) -> Any:
        scope = getattr(self.local, "scope", None)
        if scope is None:
            return execute(query, *args, **kwargs)
        operation = (
            query.lstrip().split(None, 1)[0].upper()
            if isinstance(query, str) and query.strip()
            else "OTHER"
        )
        operation = operation if operation in {"SELECT", "UPDATE", "INSERT", "DELETE"} else "OTHER"
        tables = (
            set(re.findall(r"connector_runtime\.([a-z_]+)", query)) & _TABLES
            if isinstance(query, str)
            else set()
        )
        table = next(iter(tables)) if len(tables) == 1 else "other"
        scope["statements"][operation + ":" + table] += 1
        began = time.monotonic()
        try:
            return execute(query, *args, **kwargs)
        finally:
            scope["execute_seconds"] += time.monotonic() - began

    def connect(self) -> Any:
        owner = self
        began = time.monotonic()
        native = self.native_connect()
        scope = getattr(self.local, "scope", None)
        if scope is not None:
            scope["connections"] += 1
            scope["connect_seconds"] += time.monotonic() - began

        class Connection:
            def __enter__(self) -> Any:
                native.__enter__()
                return self

            def __exit__(self, *args: Any) -> Any:
                return native.__exit__(*args)

            def __getattr__(self, name: str) -> Any:
                return getattr(native, name)

            def execute(self, query: Any, *args: Any, **kwargs: Any) -> Any:
                return owner._execute(native.execute, query, *args, **kwargs)

            def cursor(self, *args: Any, **kwargs: Any) -> Any:
                cursor = native.cursor(*args, **kwargs)

                class Cursor:
                    def __enter__(self) -> Any:
                        cursor.__enter__()
                        return self

                    def __exit__(self, *args: Any) -> Any:
                        return cursor.__exit__(*args)

                    def __getattr__(self, name: str) -> Any:
                        return getattr(cursor, name)

                    def execute(self, query: Any, *args: Any, **kwargs: Any) -> Any:
                        return owner._execute(cursor.execute, query, *args, **kwargs)

                return Cursor()

        return Connection()

    def route(self, route: str, call: Callable[..., Any]) -> Callable[..., Any]:
        if route not in _ROUTES:
            raise ValueError("unknown observer route")

        def observed(*args: Any, **kwargs: Any) -> Any:
            previous = getattr(self.local, "scope", None)
            scope = {
                "connections": 0,
                "connect_seconds": 0.0,
                "execute_seconds": 0.0,
                "statements": Counter(),
            }
            self.local.scope = scope
            assignment = getattr(args[0], "assignment", args[0]) if args else None
            resource = kwargs.get("resource_id", getattr(assignment, "resource_id", "other"))
            resource = resource if resource in _RESOURCES else "other"
            began = time.monotonic()
            status = "raised"
            try:
                result = call(*args, **kwargs)
                status = "returned"
                return result
            finally:
                ended = time.monotonic()
                self.local.scope = previous
                row = {
                    "route": route,
                    "resource_id": resource,
                    "status": status,
                    "started_monotonic": began,
                    "ended_monotonic": ended,
                    "wall_seconds": ended - began,
                    **scope,
                }
                try:
                    with self.lock, self.path.open("a") as stream:
                        stream.write(json.dumps(row, sort_keys=True) + "\n")
                except OSError:
                    # Native behavior wins; missing rows make the work-count proof incomplete.
                    pass

        return observed


def observation_source_hashes() -> dict[str, str]:
    return {
        path: hashlib.sha256(Path(path).read_bytes()).hexdigest()
        for path in (
            "tests/support/erp_gateway_sql_work.py",
            "src/fyralis/connectors/runtime/acquisition.py",
            "src/fyralis/connectors/erp_synthetic/gateway.py",
        )
    }
