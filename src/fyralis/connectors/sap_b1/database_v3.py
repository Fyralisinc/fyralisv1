"""Expanded fixed native reads, each child table independently authorized and counted."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, time
from typing import Any

from .database import DatabaseSession, _supervise_database_page, _worker
from .database_metadata_v3 import ExpandedDatabaseSessionV3, validate_selected_metadata_v3
from .extraction_v3 import (
    decode_native_cursor_v3,
    decode_native_extraction_v3,
    encode_native_cursor_v3,
    encode_native_extraction_v3,
)
from .mapping_v3 import (
    assemble_native_records_v3,
    fixed_query_v3,
    native_key_order_v3,
    native_key_values_v3,
    resource_manifest_v3,
    validate_native_header_v3,
)
from .real_types_v3 import SapB1DatabaseBoundsV3, SapB1DatabaseConfigV3
from .types import FINAL_CURSOR, SapB1CredentialsV1, SapB1Failure, SapB1PageV1

ExpandedDriverFactory = Callable[[SapB1DatabaseConfigV3, SapB1CredentialsV1], DatabaseSession]


def _phases(config: SapB1DatabaseConfigV3) -> tuple[str, ...]:
    return (
        "connect",
        "identity",
        "schema",
        "query",
        *("children:" + c["property"] for c in resource_manifest_v3(config.resource)["children"]),
        "cleanup",
    )


def _rows(
    config: SapB1DatabaseConfigV3, rows: object, spec: dict[str, Any], *, child: bool = False
) -> tuple[dict[str, Any], ...]:
    if type(rows) is not tuple or len(rows) > (129 if child else 9):
        raise SapB1Failure("database_invalid_result")
    result = []
    for row in rows:
        if type(row) is not tuple or len(row) != len(spec["fields"]):
            raise SapB1Failure("database_invalid_result")
        record = {}
        for f, value in zip(spec["fields"], row, strict=True):
            if f["kind"] == "date" and value is not None:
                if type(value) is datetime:
                    if value.tzinfo is not None or value.time() != time():
                        raise SapB1Failure("database_invalid_result")
                    value = value.date()
                if type(value) is not date:
                    raise SapB1Failure("database_invalid_result")
                value = value.isoformat()
            record[f["name"]] = value
        result.append(record if child else validate_native_header_v3(config.resource, record))
    return tuple(result)


@dataclass
class _ReadPhasesV3:
    config: SapB1DatabaseConfigV3
    cursor: str
    key: object
    headers: tuple[dict[str, Any], ...] = field(default=(), repr=False)
    children: dict[str, tuple[dict[str, Any], ...]] = field(default_factory=dict, repr=False)
    complete: bool = False

    def _page(self, records: tuple[dict[str, Any], ...]) -> bytes:
        after = (
            FINAL_CURSOR
            if self.complete
            else encode_native_cursor_v3(
                self.config, native_key_values_v3(self.config.resource, records[-1])
            )
        )
        return encode_native_extraction_v3(
            self.config, records, self.cursor, after, self.complete
        ).raw_response

    def __call__(self, phase: str, session: DatabaseSession) -> bytes | str | None:
        config = self.config
        spec = resource_manifest_v3(config.resource)

        def select(**kwargs: Any) -> object:
            query = (
                session.approve_fixed_read(**kwargs)
                if isinstance(session, ExpandedDatabaseSessionV3)
                else fixed_query_v3(config.resource, config.engine, config.schema_name, **kwargs)
            )
            return session.select(*query)

        if phase == "query":
            rows = _rows(config, select(cursor=self.key), spec)
            previous = (
                None
                if self.key is None
                else native_key_order_v3(config.resource, config.engine, self.key)
            )
            for row in rows:
                key = native_key_order_v3(
                    config.resource, config.engine, native_key_values_v3(config.resource, row)
                )
                if previous is not None and key <= previous:
                    raise SapB1Failure("database_key_order_mismatch")
                previous = key
            self.headers, self.complete = rows[:8], len(rows) < 9
            return None if spec["children"] and self.headers else self._page(self.headers)
        if not self.headers:
            return "skip"
        prop = phase.removeprefix("children:")
        child = next(c for c in spec["children"] if c["property"] == prop)
        keys = tuple(native_key_values_v3(config.resource, h) for h in self.headers)
        rows = _rows(config, select(child_property=prop, child_keys=keys), child, child=True)
        if len(rows) > 128:
            raise SapB1Failure("invalid_expanded_children")
        self.children[prop] = rows
        if prop == spec["children"][-1]["property"]:
            return self._page(
                assemble_native_records_v3(config.resource, self.headers, self.children)
            )
        return None


def _worker_v3(
    pipe: Any,
    factory: ExpandedDriverFactory,
    config: SapB1DatabaseConfigV3,
    credentials: SapB1CredentialsV1,
    cursor: str,
    key: object,
) -> None:
    _worker(
        pipe,
        factory,
        config,
        credentials,
        cursor,
        key,
        phases=_phases(config),
        schema_validator=lambda rows: validate_selected_metadata_v3(
            config.resource, config.engine, rows
        ),
        read_phase=_ReadPhasesV3(config, cursor, key),
    )


def read_database_page_v3(
    config: SapB1DatabaseConfigV3,
    cursor: str,
    resolve_credential: Callable[[str], SapB1CredentialsV1],
    bounds: SapB1DatabaseBoundsV3 | None = None,
    *,
    check_authority: Callable[[], None],
    driver_factory: ExpandedDriverFactory | None = None,
) -> SapB1PageV1:
    if type(config) is not SapB1DatabaseConfigV3 or (
        bounds is not None and bounds != config.bounds
    ):
        raise SapB1Failure("database_profile_mismatch")
    try:
        SapB1DatabaseConfigV3.model_validate(config.model_dump(mode="python"))
    except ValueError:
        raise SapB1Failure("database_profile_mismatch") from None
    key = decode_native_cursor_v3(config, cursor)
    if driver_factory is None:
        raise SapB1Failure("database_driver_unavailable")
    check_authority()
    try:
        credential = resolve_credential(config.credential_ref)
    except Exception:
        raise SapB1Failure("database_credentials_unavailable") from None
    if (
        type(credential) is not SapB1CredentialsV1
        or credential.company_db != config.company_db
        or any(
            type(v) is not str or not 1 <= len(v) <= 4096 or "\0" in v
            for v in (credential.user_name, credential.password)
        )
    ):
        raise SapB1Failure("database_credentials_mismatch")
    phases = _phases(config)
    return _supervise_database_page(
        config,
        cursor,
        credential,
        key,
        driver_factory,
        check_authority,
        worker_target=_worker_v3,
        phases=phases,
        decode=lambda raw: decode_native_extraction_v3(config, raw, expected_cursor_before=cursor),
        deadline_seconds=24.0,
        data_phases=tuple(p for p in phases if p == "query" or p.startswith("children:")),
        safe_conditions=frozenset(
            {
                "invalid_expanded_projection",
                "invalid_expanded_children",
                "invalid_expanded_key",
                "invalid_expanded_query",
            }
        ),
    )
