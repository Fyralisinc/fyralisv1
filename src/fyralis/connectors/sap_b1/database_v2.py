"""Versioned SAP resource reads through the existing worker, supervision and native custody.

Driver rows retain native names. A header sentinel is never captured as a document;
children are selected once for the eight captured parents, independently bounded.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, time
from typing import Any

from .database import DatabaseSession, _supervise_database_page, _worker
from .database_metadata_v2 import validate_metadata_v2
from .extraction_v2 import (
    decode_native_cursor_v2,
    decode_native_extraction_v2,
    encode_native_cursor_v2,
    encode_native_extraction_v2,
)
from .mapping import (
    assemble_native_documents_v2,
    fixed_query_v2,
    native_key_order_v2,
    resource_manifest_v2,
    validate_native_header_v2,
)
from .real_types import SapB1DatabaseBoundsV2, SapB1DatabaseConfigV2
from .types import FINAL_CURSOR, SapB1CredentialsV1, SapB1Failure, SapB1PageV1

RealDriverFactory = Callable[[SapB1DatabaseConfigV2, SapB1CredentialsV1], DatabaseSession]


def _phases(config: SapB1DatabaseConfigV2) -> tuple[str, ...]:
    spec = resource_manifest_v2(config.resource, profile_version=config.profile_version)
    return (
        "connect",
        "identity",
        "schema",
        "query",
        *(("children",) if "child" in spec else ()),
        "cleanup",
    )


def _rows(
    config: SapB1DatabaseConfigV2, rows: object, *, child: bool = False
) -> tuple[dict[str, Any], ...]:
    spec = resource_manifest_v2(config.resource, profile_version=config.profile_version)
    spec = spec["child"] if child else spec
    maximum = 129 if child else 9
    if type(rows) is not tuple or len(rows) > maximum:
        raise SapB1Failure("database_invalid_result")
    result = []
    for row in rows:
        if type(row) is not tuple or len(row) != len(spec["fields"]):
            raise SapB1Failure("database_invalid_result")
        record = {}
        for column, value in zip(spec["fields"], row, strict=True):
            if column["kind"] == "date" and value is not None:
                if type(value) is datetime:
                    if value.tzinfo is not None or value.time() != time():
                        raise SapB1Failure("database_invalid_result")
                    value = value.date()
                if type(value) is not date:
                    raise SapB1Failure("database_invalid_result")
                value = value.isoformat()
            record[column["name"]] = value
        result.append(
            record
            if child
            else validate_native_header_v2(
                config.resource, record, profile_version=config.profile_version
            )
        )
    return tuple(result)


@dataclass
class _ReadPhasesV2:
    config: SapB1DatabaseConfigV2
    cursor: str
    key: str | int | None
    headers: tuple[dict[str, Any], ...] = field(default=(), repr=False)
    complete: bool = False

    def _page(self, records: tuple[dict[str, Any], ...]) -> bytes:
        spec = resource_manifest_v2(
            self.config.resource, profile_version=self.config.profile_version
        )
        key_name = spec["key"][0]
        after = (
            FINAL_CURSOR
            if self.complete
            else encode_native_cursor_v2(self.config, records[-1][key_name])
        )
        return encode_native_extraction_v2(
            self.config, records, self.cursor, after, self.complete
        ).raw_response

    def __call__(self, phase: str, session: DatabaseSession) -> bytes | str | None:
        config = self.config
        spec = resource_manifest_v2(config.resource, profile_version=config.profile_version)
        if phase == "query":
            headers = _rows(
                config,
                session.select(
                    *fixed_query_v2(
                        config.resource,
                        config.engine,
                        config.schema_name,
                        cursor=self.key,
                        profile_version=config.profile_version,
                    )
                ),
            )
            previous = (
                None
                if self.key is None
                else native_key_order_v2(
                    config.resource, config.engine, self.key, profile_version=config.profile_version
                )
            )
            for record in headers:
                key = native_key_order_v2(
                    config.resource,
                    config.engine,
                    record[spec["key"][0]],
                    profile_version=config.profile_version,
                )
                if previous is not None:
                    if isinstance(key, int):
                        advanced = isinstance(previous, int) and key > previous
                    else:
                        advanced = isinstance(previous, bytes) and key > previous
                    if not advanced:
                        raise SapB1Failure("database_key_order_mismatch")
                previous = key
            self.headers, self.complete = headers[:8], len(headers) < 9
            if "child" in spec and self.headers:
                return None
            return self._page(self.headers)
        if not self.headers:
            return "skip"  # No child SELECT was attempted; parent still fences this phase.
        keys = tuple(record[spec["key"][0]] for record in self.headers)
        children = _rows(
            config,
            session.select(
                *fixed_query_v2(
                    config.resource,
                    config.engine,
                    config.schema_name,
                    child_keys=keys,
                    profile_version=config.profile_version,
                )
            ),
            child=True,
        )
        if len(children) > 128:
            raise SapB1Failure("invalid_real_children")
        records = assemble_native_documents_v2(
            config.resource,
            self.headers,
            children,
            profile_version=config.profile_version,
            engine=config.engine,
        )
        return self._page(records)


def _worker_v2(
    pipe: Any,
    factory: RealDriverFactory,
    config: SapB1DatabaseConfigV2,
    credentials: SapB1CredentialsV1,
    cursor: str,
    key: str | int | None,
) -> None:
    _worker(
        pipe,
        factory,
        config,
        credentials,
        cursor,
        key,
        phases=_phases(config),
        schema_validator=lambda rows: validate_metadata_v2(config, rows),
        read_phase=_ReadPhasesV2(config, cursor, key),
    )


def read_database_page_v2(
    config: SapB1DatabaseConfigV2,
    cursor: str,
    resolve_credential: Callable[[str], SapB1CredentialsV1],
    bounds: SapB1DatabaseBoundsV2 | None = None,
    *,
    check_authority: Callable[[], None],
    driver_factory: RealDriverFactory | None = None,
) -> SapB1PageV1:
    """Read up to six driver phases in one native slot with engine-specific time limits."""
    if type(config) is not SapB1DatabaseConfigV2 or (
        bounds is not None and bounds != config.bounds
    ):
        raise SapB1Failure("database_profile_mismatch")
    try:
        SapB1DatabaseConfigV2.model_validate(config.model_dump(mode="python"))
    except ValueError:
        raise SapB1Failure("database_profile_mismatch") from None
    key = decode_native_cursor_v2(config, cursor)
    if driver_factory is None:
        raise SapB1Failure("database_driver_unavailable")
    check_authority()
    try:
        credentials = resolve_credential(config.credential_ref)
    except Exception:
        raise SapB1Failure("database_credentials_unavailable") from None
    if (
        type(credentials) is not SapB1CredentialsV1
        or type(credentials.company_db) is not str
        or credentials.company_db != config.company_db
        or any(
            type(v) is not str or not 1 <= len(v) <= 4096 or "\x00" in v
            for v in (credentials.user_name, credentials.password)
        )
    ):
        raise SapB1Failure("database_credentials_mismatch")
    return _supervise_database_page(
        config,
        cursor,
        credentials,
        key,
        driver_factory,
        check_authority,
        worker_target=_worker_v2,
        phases=_phases(config),
        decode=lambda raw: decode_native_extraction_v2(config, raw, expected_cursor_before=cursor),
        deadline_seconds=config.page_deadline_seconds,
        connect_timeout_seconds=config.connect_timeout_seconds,
        schema_timeout_seconds=config.schema_timeout_seconds,
        data_phases=("query", "children"),
        safe_conditions=frozenset(
            {
                "invalid_real_projection",
                "invalid_real_children",
                "invalid_real_key",
                "invalid_real_query",
            }
        ),
    )
