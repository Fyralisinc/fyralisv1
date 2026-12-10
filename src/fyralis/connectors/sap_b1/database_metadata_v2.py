"""Selected real-profile metadata and fixed reads on existing pinned connections.

Extra unselected table columns are permitted. System catalogs remain exact-company
read-only queries; absence is a refusal, never permission to expand catalog grants.
Actual dialect/catalog behavior requires separate ENGINE qualification.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .mapping import (
    COLLECTIONS_PROFILE_V1,
    WORKFLOWS_PROFILE_V1,
    REAL_PROFILE_V2,
    fixed_query_v2,
    resource_manifest_v2,
)
from .real_types import SapB1DatabaseConfigV2
from .types import SapB1Failure


def _tables(resource: str, profile_version: str) -> tuple[dict[str, Any], ...]:
    spec = resource_manifest_v2(resource, profile_version=profile_version)
    return (spec, spec["child"]) if "child" in spec else (spec,)


def metadata_query_for_resource_v2(
    resource: str,
    engine: str,
    schema: str,
    *,
    sdk_text: bool = False,
    profile_version: str = REAL_PROFILE_V2,
) -> tuple[str, tuple[str, ...]]:
    """One shared closed template for database binding or SDK literal execution.

    SDK SQL Server metadata uses dbo only. HANA callers bind the approved company
    schema, never a discovered namespace. No SQL text crosses helper IPC.
    """
    try:
        if (
            type(engine) is not str
            or engine not in ("sqlserver", "hana")
            or type(schema) is not str
            or re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,127}", schema) is None
            or type(sdk_text) is not bool
            or (sdk_text and engine == "sqlserver" and schema != "dbo")
        ):
            raise ValueError()
        spec = resource_manifest_v2(resource, profile_version=profile_version)
        query = spec["metadata_queries"][engine]["sdk_text" if sdk_text else "database"]
        if sdk_text:
            return query.replace("{schema}", schema), ()
        return query, (schema,)
    except (ValueError, TypeError, KeyError):
        raise SapB1Failure("invalid_real_query") from None


def metadata_query_v2(config: SapB1DatabaseConfigV2) -> tuple[str, tuple[str, ...]]:
    return metadata_query_for_resource_v2(
        config.resource, config.engine, config.schema_name, profile_version=config.profile_version
    )


def validate_selected_metadata_v2(
    resource: str, engine: str, rows: object, *, profile_version: str = REAL_PROFILE_V2
) -> None:
    """Canonical 9-tuple: table,column,type,length,precision,scale,null,unique,generated."""
    try:
        if type(engine) is not str or engine not in ("sqlserver", "hana"):
            raise ValueError()
        expected = {
            (spec["table"], f["name"]): (f, spec["required_unique_key"])
            for spec in _tables(resource, profile_version)
            for f in spec["fields"]
        }
        if type(rows) is not tuple or len(rows) != len(expected):
            raise ValueError()
        seen = set()
        for row in rows:
            if type(row) is not tuple or len(row) != 9:
                raise ValueError()
            table, name, kind, length, precision, scale, nullable, unique, generated = row
            if (
                type(table) is not str
                or type(name) is not str
                or (table, name) in seen
                or type(nullable) is not bool
                or type(unique) is not bool
                or unique is not True
                or type(generated) is not bool
                or generated
            ):
                raise ValueError()
            field_spec, keys = expected[(table, name)]
            if kind not in field_spec["engine_types"][engine] or type(kind) is not str:
                raise ValueError()
            if name in keys and nullable:
                raise ValueError()
            if "length" in field_spec and (
                type(length) is not int or length != field_spec["length"]
            ):
                raise ValueError()
            if field_spec["kind"] == "decimal" and (
                type(precision) is not int
                or precision != field_spec["precision"]
                or type(scale) is not int
                or scale != field_spec["scale"]
            ):
                raise ValueError()
            seen.add((table, name))
        if seen != expected.keys():
            raise ValueError()
    except (ValueError, TypeError, KeyError):
        raise SapB1Failure("database_schema_mismatch") from None


def validate_metadata_v2(config: SapB1DatabaseConfigV2, rows: object) -> None:
    validate_selected_metadata_v2(
        config.resource, config.engine, rows, profile_version=config.profile_version
    )


@dataclass
class RealDatabaseSessionV2:
    """Uses a granted, already pinned/TLS-configured official-driver connection."""

    connection: Any = field(repr=False)
    config: SapB1DatabaseConfigV2
    odbc_module: Any = field(default=None, repr=False)
    cursor: Any = field(default=None, repr=False)

    def _read(
        self, sql: str, parameters: tuple[Any, ...], limit: int
    ) -> tuple[tuple[Any, ...], ...]:
        if self.config.engine == "sqlserver":
            self.connection.timeout = 2
        if self.cursor is None:
            self.cursor = self.connection.cursor()
        self.cursor.execute(sql, parameters)
        return tuple(tuple(row) for row in self.cursor.fetchmany(limit))

    def identity(self) -> tuple[str, str]:
        if self.config.engine == "sqlserver":
            from .database_odbc import IDENTITY_SQL

            try:
                version = self.connection.getinfo(self.odbc_module.SQL_DRIVER_VER)
                if tuple(map(int, version.split("."))) != tuple(
                    map(int, self.config.driver_profile.version.split("."))
                ):
                    raise ValueError()
            except (ValueError, AttributeError):
                raise SapB1Failure("database_driver_profile_mismatch") from None
            rows = self._read(IDENTITY_SQL, (self.config.schema_name,), 2)
        else:
            from .database_hana import IDENTITY_SQL

            rows = self._read(IDENTITY_SQL, (), 2)
        expected = self.config.database, self.config.schema_name
        if rows != (expected,):
            raise SapB1Failure("database_identity_mismatch")
        return expected

    def schema(self) -> tuple[tuple[Any, ...], ...]:
        normalized = []
        max_metadata_rows = (
            1 + sum(
                len(spec["fields"])
                for spec in _tables(self.config.resource, self.config.profile_version)
            )
            if self.config.profile_version == WORKFLOWS_PROFILE_V1
            else 24 if self.config.profile_version == COLLECTIONS_PROFILE_V1 else 20
        )
        for table, name, kind, length, precision, scale, nullable, unique, generated in self._read(
            *metadata_query_v2(self.config), max_metadata_rows
        ):
            if type(kind) is not str or type(unique) is not int or unique not in (0, 1):
                raise SapB1Failure("database_schema_mismatch")
            if self.config.engine == "hana":
                if type(nullable) is not str or nullable not in ("TRUE", "FALSE"):
                    raise SapB1Failure("database_schema_mismatch")
                nullable, generated = nullable == "TRUE", generated is not None
            normalized.append(
                (
                    table,
                    name,
                    kind.upper(),
                    length,
                    precision,
                    scale,
                    nullable,
                    bool(unique),
                    generated,
                )
            )
        rows = tuple(normalized)
        validate_metadata_v2(self.config, rows)
        return rows

    def select(self, sql: str, parameters: tuple[Any, ...]) -> tuple[tuple[Any, ...], ...]:
        if type(sql) is not str or type(parameters) is not tuple:
            raise SapB1Failure("database_query_not_approved")
        encoding = "utf-16-le" if self.config.engine == "sqlserver" else "utf-16-be"
        try:
            keys = tuple(
                value.decode(encoding) if type(value) is bytes else value for value in parameters
            )
        except UnicodeError:
            raise SapB1Failure("database_query_not_approved") from None
        child_match = False
        try:
            if (
                (sql, parameters)
                == fixed_query_v2(
                    self.config.resource,
                    self.config.engine,
                    self.config.schema_name,
                    child_keys=keys,
                    profile_version=self.config.profile_version,
                )
            ):
                child_match = True
        except SapB1Failure:
            pass
        if child_match:
            return self._read(sql, parameters, 129)
        if parameters == ():
            query = fixed_query_v2(
                self.config.resource,
                self.config.engine,
                self.config.schema_name,
                profile_version=self.config.profile_version,
            )
        elif type(parameters) is tuple and len(parameters) == 1:
            try:
                query = fixed_query_v2(
                    self.config.resource,
                    self.config.engine,
                    self.config.schema_name,
                    cursor=keys[0],
                    profile_version=self.config.profile_version,
                )
            except SapB1Failure:
                raise SapB1Failure("database_query_not_approved") from None
        else:
            raise SapB1Failure("database_query_not_approved")
        if (sql, parameters) != query:
            raise SapB1Failure("database_query_not_approved")
        return self._read(sql, parameters, 9)

    def cancel(self) -> None:
        if self.config.engine == "hana":
            if self.connection.cancel() is not True:
                raise SapB1Failure("database_cleanup_failed")
        elif self.cursor is not None:
            self.cursor.cancel()

    def close(self) -> None:
        try:
            if self.cursor is not None:
                self.cursor.close()
        finally:
            self.connection.close()
