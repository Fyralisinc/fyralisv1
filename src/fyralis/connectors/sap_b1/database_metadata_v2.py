"""Selected real-profile metadata and fixed reads on existing pinned connections.

Extra unselected table columns are permitted. System catalogs remain exact-company
read-only queries; absence is a refusal, never permission to expand catalog grants.
Actual dialect/catalog behavior requires separate ENGINE qualification.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .mapping import fixed_query_v2, resource_manifest_v2
from .real_types import SapB1DatabaseConfigV2
from .types import SapB1Failure


def _tables(config: SapB1DatabaseConfigV2) -> tuple[dict[str, Any], ...]:
    spec = resource_manifest_v2(config.resource)
    return (spec, spec["child"]) if "child" in spec else (spec,)


def metadata_query_v2(config: SapB1DatabaseConfigV2) -> tuple[str, tuple[str]]:
    """At most 19 selected metadata rows plus one rejection sentinel, one SELECT."""
    predicates, unique = [], []
    for spec in _tables(config):
        table, keys = spec["table"], spec["required_unique_key"]
        names = ", ".join("'" + f["name"] + "'" for f in spec["fields"])
        if config.engine == "sqlserver":
            predicates.append(f"(t.name = '{table}' AND c.name IN ({names}))")
            matches = " AND ".join(
                "EXISTS (SELECT 1 FROM sys.index_columns ic JOIN sys.columns kc "
                "ON kc.object_id = ic.object_id AND kc.column_id = ic.column_id "
                "WHERE ic.object_id = i.object_id AND ic.index_id = i.index_id "
                f"AND ic.key_ordinal = {ordinal} AND kc.name = '{name}')"
                for ordinal, name in enumerate(keys, 1)
            )
            unique.append(
                f"(t.name = '{table}' AND EXISTS (SELECT 1 FROM sys.indexes i "
                "WHERE i.object_id = t.object_id AND i.is_unique = 1 AND i.is_disabled = 0 "
                "AND i.is_hypothetical = 0 AND i.has_filter = 0 AND "
                + matches
                + " AND NOT EXISTS (SELECT 1 FROM sys.index_columns extra WHERE "
                f"extra.object_id = i.object_id AND extra.index_id = i.index_id AND extra.key_ordinal > {len(keys)})))"
            )
        else:
            predicates.append(f"(c.TABLE_NAME = '{table}' AND c.COLUMN_NAME IN ({names}))")
            matches = " AND ".join(
                "EXISTS (SELECT 1 FROM SYS.CONSTRAINTS kc WHERE kc.SCHEMA_NAME = k.SCHEMA_NAME "
                "AND kc.TABLE_NAME = k.TABLE_NAME AND kc.CONSTRAINT_NAME = k.CONSTRAINT_NAME "
                f"AND kc.POSITION = {ordinal} AND kc.COLUMN_NAME = '{name}')"
                for ordinal, name in enumerate(keys, 1)
            )
            unique.append(
                f"(c.TABLE_NAME = '{table}' AND EXISTS (SELECT 1 FROM SYS.CONSTRAINTS k "
                "WHERE k.SCHEMA_NAME = c.SCHEMA_NAME AND k.TABLE_NAME = c.TABLE_NAME "
                "AND (k.IS_PRIMARY_KEY = 'TRUE' OR k.IS_UNIQUE_KEY = 'TRUE') AND "
                + matches
                + " AND NOT EXISTS (SELECT 1 FROM SYS.CONSTRAINTS extra WHERE extra.SCHEMA_NAME = k.SCHEMA_NAME "
                "AND extra.TABLE_NAME = k.TABLE_NAME AND extra.CONSTRAINT_NAME = k.CONSTRAINT_NAME "
                f"AND extra.POSITION > {len(keys)})))"
            )
    unique_sql = "CASE WHEN " + " OR ".join(unique) + " THEN 1 ELSE 0 END"
    if config.engine == "sqlserver":
        sql = "SELECT TOP (20) t.name, c.name, TYPE_NAME(c.user_type_id), "
        sql += "CASE WHEN TYPE_NAME(c.user_type_id) = 'nvarchar' THEN c.max_length / 2 ELSE c.max_length END, "
        sql += "c.precision, c.scale, c.is_nullable, " + unique_sql + ", c.is_computed "
        sql += "FROM sys.tables t JOIN sys.schemas s ON s.schema_id = t.schema_id "
        sql += "JOIN sys.columns c ON c.object_id = t.object_id WHERE s.name = ? AND ("
        sql += " OR ".join(predicates) + ") ORDER BY t.name, c.column_id"
    else:
        sql = "SELECT c.TABLE_NAME, c.COLUMN_NAME, c.DATA_TYPE_NAME, c.LENGTH, "
        sql += "CASE WHEN c.DATA_TYPE_NAME = 'DECIMAL' THEN c.LENGTH ELSE 0 END, "
        sql += "c.SCALE, c.IS_NULLABLE, " + unique_sql + ", c.GENERATION_TYPE "
        sql += "FROM SYS.TABLE_COLUMNS c WHERE c.SCHEMA_NAME = ? AND ("
        sql += " OR ".join(predicates) + ") ORDER BY c.TABLE_NAME, c.POSITION LIMIT 20"
    return sql, (config.schema_name,)


def validate_metadata_v2(config: SapB1DatabaseConfigV2, rows: object) -> None:
    """Canonical 9-tuple: table,column,type,length,precision,scale,null,unique,generated."""
    try:
        expected = {
            (spec["table"], f["name"]): (f, spec["required_unique_key"])
            for spec in _tables(config)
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
            if kind not in field_spec["engine_types"][config.engine] or type(kind) is not str:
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
        for table, name, kind, length, precision, scale, nullable, unique, generated in self._read(
            *metadata_query_v2(self.config), 20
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
        child_match = False
        try:
            if (
                sql
                == fixed_query_v2(
                    self.config.resource,
                    self.config.engine,
                    self.config.schema_name,
                    child_keys=parameters,
                )[0]
            ):
                child_match = True
        except SapB1Failure:
            pass
        if child_match:
            return self._read(sql, parameters, 129)
        if parameters == ():
            query = fixed_query_v2(
                self.config.resource, self.config.engine, self.config.schema_name
            )
        elif type(parameters) is tuple and len(parameters) == 1:
            value = parameters[0]
            try:
                key = (
                    value.decode("utf-16-le" if self.config.engine == "sqlserver" else "utf-16-be")
                    if type(value) is bytes
                    else value
                )
                query = fixed_query_v2(
                    self.config.resource, self.config.engine, self.config.schema_name, cursor=key
                )
            except (UnicodeError, SapB1Failure):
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
