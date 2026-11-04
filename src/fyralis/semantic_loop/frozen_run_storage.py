"""Exact frozen State views backed by tenant-scoped, content-addressed blocks.

Reuses the advanced Alpen runtime's entry/list block layout. No current-head lookup,
canonical State mutation, or authority decision occurs here. The journal transaction
publishes blocks with their snapshot; native readers still authorize the restored view.
"""

import copy
import hashlib
import json
from typing import Any

from psycopg.types.json import Jsonb

FORMAT = "shared-state-snapshot-v1"
_LISTS = ("targets", "discovered_entries", "context_objects", "history_windows")


def _digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()


def _entries(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    entries = [
        entry
        for target in snapshot.get("targets", ())
        for entry in (target.get("current") or {}).get("active_entries", ())
    ]
    entries.extend(item["entry"] for item in snapshot.get("discovered_entries", ()))
    return entries


def _load(cursor: Any, tenant: str, identifiers: set[int]) -> dict[int, dict[str, Any]]:
    if not identifiers:
        return {}
    if any(type(key) is not int or key < 1 for key in identifiers):
        raise ValueError("invalid frozen State block reference")
    cursor.execute(
        "SELECT block_id, digest, payload FROM semantic_runs.frozen_run_blocks "
        "WHERE tenant_id=%s AND block_id=ANY(%s)",
        (tenant, sorted(identifiers)),
    )
    rows = cursor.fetchall()
    blocks = {int(row["block_id"]): row["payload"] for row in rows}
    if blocks.keys() != identifiers or any(
        _digest(row["payload"]) != bytes(row["digest"]).hex() for row in rows
    ):
        raise ValueError("immutable frozen State block is missing or changed")
    return blocks


def _save(cursor: Any, tenant: str, blocks: dict[str, dict[str, Any]]) -> dict[str, int]:
    if not blocks:
        return {}
    cursor.execute(
        "SELECT block_id,digest,payload FROM semantic_runs.frozen_run_blocks "
        "WHERE tenant_id=%s AND digest=ANY(%s)",
        (tenant, [bytes.fromhex(key) for key in blocks]),
    )
    rows = cursor.fetchall()
    identifiers = {bytes(row["digest"]).hex(): int(row["block_id"]) for row in rows}
    missing = {key: value for key, value in blocks.items() if key not in identifiers}
    if missing:
        cursor.executemany(
            "INSERT INTO semantic_runs.frozen_run_blocks(tenant_id,digest,payload) "
            "VALUES (%s,%s,%s) ON CONFLICT (tenant_id,digest) DO NOTHING",
            [(tenant, bytes.fromhex(key), Jsonb(missing[key])) for key in sorted(missing)],
        )
        cursor.execute(
            "SELECT block_id,digest,payload FROM semantic_runs.frozen_run_blocks "
            "WHERE tenant_id=%s AND digest=ANY(%s)",
            (tenant, [bytes.fromhex(key) for key in missing]),
        )
        added = cursor.fetchall()
        rows.extend(added)
        identifiers.update((bytes(row["digest"]).hex(), int(row["block_id"])) for row in added)
    if identifiers.keys() != blocks.keys() or any(
        _digest(row["payload"]) != bytes(row["digest"]).hex() for row in rows
    ):
        raise ValueError("immutable frozen State block is missing or changed")
    return identifiers


def pack_run_snapshot(cursor: Any, tenant: str, raw: dict[str, Any]) -> dict[str, Any]:
    """Freeze exact JSON, including omissions and ordering, without repeating pieces."""
    if "storage_format" in raw:
        raise ValueError("expected an unpacked frozen State snapshot")
    frozen = copy.deepcopy(raw)
    entries = _entries(frozen)
    blocks = {
        _digest(block): block for entry in entries for block in [{"kind": "entry", "value": entry}]
    }
    identifiers = _save(cursor, tenant, blocks)
    # Resolve all IDs before mutating: repeated Python references are legal input.
    entry_ids = [identifiers[_digest({"kind": "entry", "value": entry})] for entry in entries]
    for entry, identifier in zip(entries, entry_ids, strict=True):
        entry.clear()
        entry["_run_entry_block"] = identifier
    blocks = {
        _digest(block): block
        for field in _LISTS
        for value in frozen.get(field, ())
        for block in [{"kind": field, "value": value}]
    }
    identifiers = _save(cursor, tenant, blocks)
    for field in _LISTS:
        if field in frozen:
            frozen[field] = [
                identifiers[_digest({"kind": field, "value": value})] for value in frozen[field]
            ]
    return {
        "storage_format": FORMAT,
        "tenant_id": tenant,
        "snapshot_sha256": _digest(raw),
        "snapshot": frozen,
    }


def unpack_run_snapshot(cursor: Any, tenant: str, saved: dict[str, Any]) -> dict[str, Any]:
    # Transitional reader for pre-migration flat journal history. New writes always pack.
    if "storage_format" not in saved:
        return copy.deepcopy(saved)
    if saved.get("storage_format") != FORMAT or set(saved) != {
        "storage_format",
        "tenant_id",
        "snapshot_sha256",
        "snapshot",
    }:
        raise ValueError("unknown frozen State snapshot storage format")
    if saved["tenant_id"] != tenant:
        raise ValueError("frozen State snapshot belongs to another tenant")
    frozen: dict[str, Any] = copy.deepcopy(saved["snapshot"])
    blocks = _load(cursor, tenant, {key for field in _LISTS for key in frozen.get(field, ())})
    for field in _LISTS:
        if field in frozen:
            values = []
            for key in frozen[field]:
                if blocks[key]["kind"] != field:
                    raise ValueError("frozen State block kind changed")
                values.append(copy.deepcopy(blocks[key]["value"]))
            frozen[field] = values
    entries = _entries(frozen)
    blocks = _load(cursor, tenant, {entry["_run_entry_block"] for entry in entries})
    for entry in entries:
        block = blocks[entry["_run_entry_block"]]
        if block["kind"] != "entry":
            raise ValueError("frozen State entry block kind changed")
        entry.clear()
        entry.update(copy.deepcopy(block["value"]))
    if _digest(frozen) != saved["snapshot_sha256"]:
        raise ValueError("frozen State snapshot checksum mismatch")
    return frozen
