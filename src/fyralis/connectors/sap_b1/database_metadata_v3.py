"""Exact selected-column metadata and approved SQL on pinned official drivers."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .mapping_v3 import fixed_query_v3, resource_manifest_v3
from .real_types_v3 import SapB1DatabaseConfigV3
from .types import SapB1Failure


def _tables(resource: str) -> tuple[dict[str, Any], ...]:
    spec = resource_manifest_v3(resource)
    return (spec, *spec["children"])


def metadata_query_for_resource_v3(
    resource: str, engine: str, schema: str, *, sdk_text: bool = False
) -> tuple[str, tuple[str, ...]]:
    if (
        engine not in ("sqlserver", "hana")
        or type(schema) is not str
        or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,127}", schema)
    ):
        raise SapB1Failure("invalid_expanded_query")
    tables = _tables(resource)
    limit = sum(len(t["fields"]) for t in tables) + 1
    if engine == "sqlserver":
        predicate = " OR ".join(
            "(t.name = '"
            + t["table"]
            + "' AND c.name IN ("
            + ", ".join("'" + f["name"] + "'" for f in t["fields"])
            + "))"
            for t in tables
        )
        unique = []
        for t in tables:
            # Every key position, and no trailing key, must belong to one enabled unique index.
            terms = [
                f"EXISTS (SELECT 1 FROM sys.index_columns ic JOIN sys.columns kc ON kc.object_id=ic.object_id AND kc.column_id=ic.column_id WHERE ic.object_id=i.object_id AND ic.index_id=i.index_id AND ic.key_ordinal={n} AND kc.name='{k}')"
                for n, k in enumerate(t["key"], 1)
            ]
            terms.append(
                f"NOT EXISTS (SELECT 1 FROM sys.index_columns x WHERE x.object_id=i.object_id AND x.index_id=i.index_id AND x.key_ordinal>{len(t['key'])})"
            )
            unique.append(
                "(t.name='"
                + t["table"]
                + "' AND EXISTS (SELECT 1 FROM sys.indexes i WHERE i.object_id=t.object_id AND i.is_unique=1 AND i.is_disabled=0 AND i.is_hypothetical=0 AND i.has_filter=0 AND "
                + " AND ".join(terms)
                + "))"
            )
        sql = (
            f"SELECT TOP ({limit}) t.name,c.name,TYPE_NAME(c.user_type_id),CASE WHEN TYPE_NAME(c.user_type_id)='nvarchar' THEN c.max_length/2 ELSE c.max_length END,c.precision,c.scale,c.is_nullable,CASE WHEN "
            + " OR ".join(unique)
            + " THEN 1 ELSE 0 END,c.is_computed FROM sys.tables t JOIN sys.schemas s ON s.schema_id=t.schema_id JOIN sys.columns c ON c.object_id=t.object_id WHERE s.name="
            + ("N'" + schema + "'" if sdk_text else "?")
            + " AND ("
            + predicate
            + ") ORDER BY t.name,c.column_id"
        )
    else:
        predicate = " OR ".join(
            "(c.TABLE_NAME='"
            + t["table"]
            + "' AND c.COLUMN_NAME IN ("
            + ", ".join("'" + f["name"] + "'" for f in t["fields"])
            + "))"
            for t in tables
        )
        unique = []
        for t in tables:
            terms = [
                f"EXISTS (SELECT 1 FROM SYS.CONSTRAINTS kc WHERE kc.SCHEMA_NAME=k.SCHEMA_NAME AND kc.TABLE_NAME=k.TABLE_NAME AND kc.CONSTRAINT_NAME=k.CONSTRAINT_NAME AND kc.POSITION={n} AND kc.COLUMN_NAME='{key}')"
                for n, key in enumerate(t["key"], 1)
            ]
            terms.append(
                f"NOT EXISTS (SELECT 1 FROM SYS.CONSTRAINTS x WHERE x.SCHEMA_NAME=k.SCHEMA_NAME AND x.TABLE_NAME=k.TABLE_NAME AND x.CONSTRAINT_NAME=k.CONSTRAINT_NAME AND x.POSITION>{len(t['key'])})"
            )
            unique.append(
                "(c.TABLE_NAME='"
                + t["table"]
                + "' AND EXISTS (SELECT 1 FROM SYS.CONSTRAINTS k WHERE k.SCHEMA_NAME=c.SCHEMA_NAME AND k.TABLE_NAME=c.TABLE_NAME AND (k.IS_PRIMARY_KEY='TRUE' OR k.IS_UNIQUE_KEY='TRUE') AND "
                + " AND ".join(terms)
                + "))"
            )
        sql = (
            "SELECT c.TABLE_NAME,c.COLUMN_NAME,c.DATA_TYPE_NAME,c.LENGTH,CASE WHEN c.DATA_TYPE_NAME='DECIMAL' THEN c.LENGTH ELSE 0 END,c.SCALE,c.IS_NULLABLE,CASE WHEN "
            + " OR ".join(unique)
            + " THEN 1 ELSE 0 END,c.GENERATION_TYPE FROM SYS.TABLE_COLUMNS c WHERE c.SCHEMA_NAME="
            + ("'" + schema + "'" if sdk_text else "?")
            + " AND ("
            + predicate
            + f") ORDER BY c.TABLE_NAME,c.POSITION LIMIT {limit}"
        )
    if sdk_text:
        if engine == "sqlserver":
            sql = sql.replace(
                "CASE WHEN TYPE_NAME(c.user_type_id)='nvarchar' THEN c.max_length/2 ELSE c.max_length END",
                "CAST(CASE WHEN TYPE_NAME(c.user_type_id)='nvarchar' THEN c.max_length/2 ELSE c.max_length END AS NVARCHAR(20))",
            )
            sql = sql.replace(
                "c.precision,c.scale,c.is_nullable,",
                "CAST(c.precision AS NVARCHAR(20)),CAST(c.scale AS NVARCHAR(20)),CASE WHEN c.is_nullable=1 THEN 'TRUE' ELSE 'FALSE' END,",
            )
            sql = sql.replace(
                " THEN 1 ELSE 0 END,c.is_computed FROM",
                " THEN 'TRUE' ELSE 'FALSE' END,CASE WHEN c.is_computed=1 THEN 'TRUE' ELSE 'FALSE' END FROM",
            )
        else:
            sql = sql.replace("c.LENGTH,CASE WHEN", "TO_NVARCHAR(c.LENGTH),CASE WHEN").replace(
                "THEN c.LENGTH ELSE 0 END,c.SCALE,",
                "THEN TO_NVARCHAR(c.LENGTH) ELSE '0' END,TO_NVARCHAR(COALESCE(c.SCALE,0)),",
            )
            sql = sql.replace(
                " THEN 1 ELSE 0 END,c.GENERATION_TYPE FROM",
                " THEN 'TRUE' ELSE 'FALSE' END,CASE WHEN c.GENERATION_TYPE IS NOT NULL THEN 'TRUE' ELSE 'FALSE' END FROM",
            )
    return sql, () if sdk_text else (schema,)


def validate_selected_metadata_v3(resource: str, engine: str, rows: object) -> None:
    expected = {
        (t["table"], f["name"]): (f, t["key"]) for t in _tables(resource) for f in t["fields"]
    }
    if type(rows) is not tuple or len(rows) != len(expected):
        raise SapB1Failure("database_schema_mismatch")
    seen = set()
    for row in rows:
        if type(row) is not tuple or len(row) != 9:
            raise SapB1Failure("database_schema_mismatch")
        table, name, kind, length, precision, scale, nullable, unique, generated = row
        try:
            f, keys = expected[(table, name)]
            if (
                (table, name) in seen
                or type(kind) is not str
                or kind not in f["engine_types"][engine]
                or type(nullable) is not bool
                or type(unique) is not bool
                or not unique
                or type(generated) is not bool
                or generated
            ):
                raise ValueError()
            if name in keys and nullable:
                raise ValueError()
            if f["kind"] == "string" and (
                type(length) is not int
                or (length != f["length"] and not (length == -1 and f["length"] == 262144))
            ):
                raise ValueError()
            if f["kind"] == "decimal" and (precision != f["precision"] or scale != f["scale"]):
                raise ValueError()
            seen.add((table, name))
        except (ValueError, KeyError, TypeError):
            raise SapB1Failure("database_schema_mismatch") from None


@dataclass
class ExpandedDatabaseSessionV3:
    connection: Any = field(repr=False)
    config: SapB1DatabaseConfigV3
    odbc_module: Any = field(default=None, repr=False)
    cursor: Any = field(default=None, repr=False)
    _approved_queries: dict[tuple[str, tuple[Any, ...]], int] = field(
        default_factory=dict, repr=False
    )

    def schema(self) -> tuple[tuple[Any, ...], ...]:
        limit = sum(len(t["fields"]) for t in _tables(self.config.resource)) + 1
        normalized = []
        for table, name, kind, length, precision, scale, nullable, unique, generated in self._read(
            *metadata_query_for_resource_v3(
                self.config.resource, self.config.engine, self.config.schema_name
            ),
            limit,
        ):
            if type(kind) is not str or type(unique) is not int or unique not in (0, 1):
                raise SapB1Failure("database_schema_mismatch")
            if self.config.engine == "hana":
                if nullable not in ("TRUE", "FALSE"):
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
        validate_selected_metadata_v3(self.config.resource, self.config.engine, rows)
        return rows

    def select(self, sql: str, parameters: tuple[Any, ...]) -> tuple[tuple[Any, ...], ...]:
        # Exact emitted requests are registered by the trusted read phases, never caller SQL.
        approved = getattr(self, "_approved_queries", {})
        limit = approved.get((sql, parameters))
        if limit is None:
            raise SapB1Failure("database_query_not_approved")
        return self._read(sql, parameters, limit)

    def approve_fixed_read(
        self,
        *,
        cursor: object = None,
        child_property: str | None = None,
        child_keys: tuple[Any, ...] | None = None,
    ) -> tuple[str, tuple[Any, ...]]:
        query = fixed_query_v3(
            self.config.resource,
            self.config.engine,
            self.config.schema_name,
            cursor=cursor,
            child_property=child_property,
            child_keys=child_keys,
        )
        if not hasattr(self, "_approved_queries"):
            self._approved_queries = {}
        self._approved_queries[query] = 129 if child_property else 9
        return query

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
