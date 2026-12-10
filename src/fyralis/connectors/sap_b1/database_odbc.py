"""Optional Linux ODBC18 composition. No dependency import until the granted connect.

ENGINE PENDING: fixed synthetic OITM schema only, never an asserted real B1 mapping.
Primary references, reviewed 2026-12-06:
https://learn.microsoft.com/sql/connect/odbc/dsn-connection-string-attribute
https://learn.microsoft.com/sql/connect/odbc/linux-mac/connection-string-keywords-and-data-source-names-dsns
https://github.com/mkleehammer/pyodbc/blob/master/src/pyodbc.pyi
"""

from __future__ import annotations

import hashlib
import importlib
import os
import sys
from dataclasses import dataclass, field
from importlib.util import find_spec
from pathlib import Path
from typing import Any

from .alternate_types import SapB1DatabaseConfigV1
from .database import items_query
from .database_metadata_v2 import RealDatabaseSessionV2
from .database_metadata_v3 import ExpandedDatabaseSessionV3
from .real_types import SapB1DatabaseConfigV2
from .real_types_v3 import SapB1DatabaseConfigV3
from .types import SapB1CredentialsV1, SapB1Failure

IDENTITY_SQL = "SELECT DB_NAME(), SCHEMA_NAME(schema_id) FROM sys.schemas WHERE name = ?"
SCHEMA_SQL = """SELECT c.name, TYPE_NAME(c.user_type_id), c.max_length, c.precision,
c.scale, c.is_nullable, CASE WHEN EXISTS (
 SELECT 1 FROM sys.indexes i JOIN sys.index_columns ic
 ON ic.object_id = i.object_id AND ic.index_id = i.index_id
 JOIN sys.columns k ON k.object_id = ic.object_id AND k.column_id = ic.column_id
 WHERE i.object_id = t.object_id AND i.is_unique = 1 AND i.is_disabled = 0
 AND i.has_filter = 0 AND ic.key_ordinal = 1 AND k.name = 'ItemCode'
 AND NOT EXISTS (SELECT 1 FROM sys.index_columns other
 WHERE other.object_id = i.object_id AND other.index_id = i.index_id
 AND other.key_ordinal > 1)) THEN 1 ELSE 0 END
FROM sys.tables t JOIN sys.schemas s ON s.schema_id = t.schema_id
JOIN sys.columns c ON c.object_id = t.object_id
WHERE s.name = ? AND t.name = 'OITM' AND c.is_computed = 0 ORDER BY c.column_id"""


def _braced(value: str) -> str:
    if type(value) is not str or not value or "\x00" in value or len(value) > 4096:
        raise SapB1Failure("database_credentials_mismatch")
    return "{" + value.replace("}", "}}") + "}"


@dataclass(frozen=True)
class Odbc18Factory:
    """Trusted local composition supplies exact installed binary and system trust pins.

    The CA ref names the approved *system* trust bundle; no per-connection CA override
    or certificate-validation bypass is inferred. Linux default OpenSSL trust only.
    No installation/download or mutation of system trust is performed here.
    """

    driver_path: str
    bridge_sha256: str
    ca_ref: str
    system_ca_sha256: str

    def _local_artifacts(
        self, config: SapB1DatabaseConfigV1 | SapB1DatabaseConfigV2 | SapB1DatabaseConfigV3
    ) -> tuple[Path, Path]:
        if (
            sys.platform != "linux"
            or config.engine != "sqlserver"
            or config.driver_profile.name != "odbc18"
            or config.tls.ca_ref != self.ca_ref
            or not config.driver_profile.version.startswith("18.")
        ):
            raise SapB1Failure("database_driver_profile_mismatch")
        try:
            # The explicit native-driver path avoids an unpinned DSN/driver registry.
            path = Path(self.driver_path).resolve(strict=True)
            if (
                hashlib.sha256(path.read_bytes()).hexdigest()
                != config.driver_profile.artifact_sha256
            ):
                raise ValueError()
            trust = Path("/etc/ssl/certs/ca-certificates.crt")
            if hashlib.sha256(trust.read_bytes()).hexdigest() != self.system_ca_sha256:
                raise ValueError()
            spec = find_spec("pyodbc")
            if spec is None or type(spec.origin) is not str:
                raise ValueError()
            bridge = Path(spec.origin).resolve(strict=True)
            if hashlib.sha256(bridge.read_bytes()).hexdigest() != self.bridge_sha256:
                raise ValueError()
            return path, bridge
        except (OSError, ImportError, ValueError):
            raise SapB1Failure("database_driver_profile_mismatch") from None

    def verify_local_artifacts(
        self, config: SapB1DatabaseConfigV1 | SapB1DatabaseConfigV2 | SapB1DatabaseConfigV3
    ) -> None:
        """Filesystem/spec pins only: no client import, credentials or connection."""
        self._local_artifacts(config)

    def __call__(
        self,
        config: SapB1DatabaseConfigV1 | SapB1DatabaseConfigV2 | SapB1DatabaseConfigV3,
        credentials: SapB1CredentialsV1,
    ) -> _OdbcSession | RealDatabaseSessionV2 | ExpandedDatabaseSessionV3:
        path, bridge = self._local_artifacts(config)
        try:
            module: Any = importlib.import_module("pyodbc")
            loaded_origin = getattr(module, "__file__", None)
            if type(loaded_origin) is not str or Path(loaded_origin).resolve(strict=True) != bridge:
                raise ValueError()
            if hashlib.sha256(bridge.read_bytes()).hexdigest() != self.bridge_sha256:
                raise ValueError()
        except (OSError, ImportError, ValueError):
            raise SapB1Failure("database_driver_profile_mismatch") from None
        # Isolated child, before its first connection; no process-wide parent mutation.
        module.pooling = False
        os.environ.pop("SSL_CERT_FILE", None)
        os.environ.pop("SSL_CERT_DIR", None)
        connection_string = (
            f"DRIVER={_braced(str(path))};SERVER=tcp:{config.host},{config.port};"
            f"DATABASE={_braced(config.database)};UID={_braced(credentials.user_name)};"
            f"PWD={_braced(credentials.password)};Authentication=SqlPassword;"
            "Encrypt=yes;TrustServerCertificate=no;ConnectRetryCount=0;"
            "ApplicationIntent=ReadOnly;MultipleActiveResultSets=no;"
        )
        connection = module.connect(connection_string, timeout=2, readonly=True, autocommit=True)
        if isinstance(config, SapB1DatabaseConfigV3):
            return ExpandedDatabaseSessionV3(connection, config, module)
        if isinstance(config, SapB1DatabaseConfigV2):
            return RealDatabaseSessionV2(connection, config, module)
        return _OdbcSession(connection, module, config)


@dataclass
class _OdbcSession:
    connection: Any = field(repr=False)
    module: Any = field(repr=False)
    config: SapB1DatabaseConfigV1
    cursor: Any = field(default=None, repr=False)

    def _read(
        self, sql: str, parameters: tuple[Any, ...], limit: int
    ) -> tuple[tuple[Any, ...], ...]:
        self.connection.timeout = 2
        if self.cursor is None:
            self.cursor = self.connection.cursor()
        self.cursor.execute(sql, parameters)
        return tuple(tuple(row) for row in self.cursor.fetchmany(limit))

    def identity(self) -> tuple[str, str]:
        actual = self.connection.getinfo(self.module.SQL_DRIVER_VER)
        try:
            if tuple(map(int, actual.split("."))) != tuple(
                map(int, self.config.driver_profile.version.split("."))
            ):
                raise ValueError()
        except (ValueError, AttributeError):
            raise SapB1Failure("database_driver_profile_mismatch") from None
        rows = self._read(IDENTITY_SQL, (self.config.schema_name,), 2)
        if len(rows) != 1:
            raise SapB1Failure("database_identity_mismatch")
        return rows[0]

    def schema(self) -> tuple[tuple[Any, ...], ...]:
        rows = self._read(SCHEMA_SQL, (self.config.schema_name,), 7)
        normalized = []
        for name, sql_type, length, precision, scale, nullable, unique_key in rows:
            if not unique_key:
                raise SapB1Failure("database_schema_mismatch")
            kind = sql_type.upper()
            normalized.append(
                (
                    name,
                    kind,
                    length // 2 if kind == "NVARCHAR" else 0,
                    precision if kind == "DECIMAL" else 0,
                    scale if kind in ("TIME", "DECIMAL") else 0,
                    bool(nullable),
                )
            )
        return tuple(normalized)

    def select(self, sql: str, parameters: tuple[Any, ...]) -> tuple[tuple[Any, ...], ...]:
        initial, _ = items_query(self.config, None)
        continued, _ = items_query(self.config, "A")
        if not (
            (sql == initial and parameters == ())
            or (
                sql == continued
                and len(parameters) == 1
                and type(parameters[0]) is bytes
                and 1 <= len(parameters[0]) <= 512
            )
        ):
            raise SapB1Failure("database_query_not_approved")
        return self._read(sql, parameters, 8)

    def cancel(self) -> None:
        if self.cursor is not None:
            self.cursor.cancel()

    def close(self) -> None:
        try:
            if self.cursor is not None:
                self.cursor.close()
        finally:
            self.connection.close()
