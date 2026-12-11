"""Optional Linux hdbcli 2.28.22 factory for explicit V1/V2 database profiles.

V1 is synthetic; V2 uses the documented selected schema, still ENGINE-unqualified.
Existing database.py owns
per-phase authorization, deadlines and process termination. Manifest/TLS file pins
are trusted local composition, never arbitrary source-config paths or SQL.

Reviewed SAP references (client 2.28, platform 2.0 SPS08):
https://help.sap.com/docs/hana-cloud-database/f1b440ded6144a54ada97ff95dac7adf/ee592e89dcce4480a99571a4ae7a702f.html
https://help.sap.com/docs/SAP_HANA_PLATFORM/4fe29514fd584807ac9f2a04f6754767/2100d33a75191014868bbcd89274199c.html
https://help.sap.com/docs/PRODUCT_ID/4fe29514fd584807ac9f2a04f6754767/209f7cf5751910149d9ce6b033d8ddce.html
"""

from __future__ import annotations

import hashlib
import importlib
import sys
from dataclasses import dataclass, field
from importlib.util import find_spec
from pathlib import Path
from typing import Any

from .alternate_types import SapB1DatabaseConfigV1
from .database import items_query
from .database_metadata_v2 import RealDatabaseSessionV2
from .database_metadata_v3 import ExpandedDatabaseSessionV3
from .real_types import HANA_V2_CLIENT_TIMEOUT_MS, SapB1DatabaseConfigV2
from .real_types_v3 import SapB1DatabaseConfigV3
from .types import SapB1CredentialsV1, SapB1Failure

CLIENT_VERSION = "2.28.22"
PACKAGE_FILES = {"__init__.py", "dbapi.py", "resultrow.py"}
IDENTITY_SQL = "SELECT DATABASE_NAME, CURRENT_SCHEMA FROM SYS.M_DATABASE"
SCHEMA_SQL = """SELECT c.COLUMN_NAME, c.DATA_TYPE_NAME, c.LENGTH, c.SCALE,
c.IS_NULLABLE, c.GENERATION_TYPE, CASE WHEN EXISTS (
 SELECT 1 FROM SYS.CONSTRAINTS k WHERE k.SCHEMA_NAME = c.SCHEMA_NAME
 AND k.TABLE_NAME = c.TABLE_NAME AND k.COLUMN_NAME = 'ItemCode' AND k.POSITION = 1
 AND (k.IS_PRIMARY_KEY = 'TRUE' OR k.IS_UNIQUE_KEY = 'TRUE')
 AND NOT EXISTS (SELECT 1 FROM SYS.CONSTRAINTS other
 WHERE other.SCHEMA_NAME = k.SCHEMA_NAME AND other.TABLE_NAME = k.TABLE_NAME
 AND other.CONSTRAINT_NAME = k.CONSTRAINT_NAME AND other.POSITION > 1)
) THEN 1 ELSE 0 END FROM SYS.TABLE_COLUMNS c
WHERE c.SCHEMA_NAME = ? AND c.TABLE_NAME = 'OITM' ORDER BY c.POSITION LIMIT 7"""


def _verify(path: Path, digest: str) -> Path:
    path = path.resolve(strict=True)
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError()
    return path


def _origin(module: Any, approved: Path) -> None:
    value = getattr(module, "__file__", None)
    if type(value) is not str or Path(value).resolve(strict=True) != approved:
        raise ValueError()


@dataclass(frozen=True)
class HdbcliFactory:
    """Closed 2.28.22 wheel layout; include all installed package files in pins.

    profile.artifact_sha256 pins pyhdbcli.abi3.so. package_pins additionally pins
    all wrapper/bytecode files before import. TLS material uses the approved ca_ref;
    explicit OpenSSL stores avoid default provider/trust/identity discovery.
    Only this pinned Linux material profile is supported. A key-store file does
    not select certificate/SSO database authentication; user/password remain explicit.
    """

    package_pins: tuple[tuple[str, str], ...]
    ca_ref: str
    trust_store_path: str
    trust_store_sha256: str
    key_store_path: str
    key_store_sha256: str

    def _local_artifacts(
        self, config: SapB1DatabaseConfigV1 | SapB1DatabaseConfigV2 | SapB1DatabaseConfigV3
    ) -> tuple[Path, Path, Path, dict[str, str], Path, Path]:
        if (
            sys.platform != "linux"
            or type(config)
            not in (SapB1DatabaseConfigV1, SapB1DatabaseConfigV2, SapB1DatabaseConfigV3)
            or config.engine != "hana"
            or config.driver_profile.name != "hdbcli"
            or config.driver_profile.version != CLIENT_VERSION
            or config.tls.ca_ref != self.ca_ref
        ):
            raise SapB1Failure("database_driver_profile_mismatch")
        try:
            # Never find_spec('hdbcli.dbapi'): that could execute the parent first.
            package_spec, native_spec = find_spec("hdbcli"), find_spec("pyhdbcli")
            if (
                package_spec is None
                or native_spec is None
                or type(package_spec.origin) is not str
                or type(native_spec.origin) is not str
            ):
                raise ValueError()
            init = Path(package_spec.origin).resolve(strict=True)
            root = init.parent
            native = Path(native_spec.origin).resolve(strict=True)
            if (
                init.name != "__init__.py"
                or root.name != "hdbcli"
                or native.name != "pyhdbcli.abi3.so"
            ):
                raise ValueError()
            pins = dict(self.package_pins)
            if len(pins) != len(self.package_pins) or not pins.keys() >= PACKAGE_FILES:
                raise ValueError()
            entries = list(root.rglob("*"))
            if any(path.is_symlink() for path in entries):
                raise ValueError()
            files = {str(path.relative_to(root)) for path in entries if path.is_file()}
            if files != pins.keys() or any(
                name not in PACKAGE_FILES
                and not (name.startswith("__pycache__/") and name.endswith(".pyc"))
                for name in files
            ):
                raise ValueError()
            for name, digest in pins.items():
                _verify(root / name, digest)
            _verify(native, config.driver_profile.artifact_sha256)
            trust = _verify(Path(self.trust_store_path), self.trust_store_sha256)
            key_store = _verify(Path(self.key_store_path), self.key_store_sha256)
            return init, root, native, pins, trust, key_store
        except (OSError, ImportError, ValueError):
            raise SapB1Failure("database_driver_profile_mismatch") from None

    def verify_local_artifacts(
        self, config: SapB1DatabaseConfigV1 | SapB1DatabaseConfigV2 | SapB1DatabaseConfigV3
    ) -> None:
        """Verify local pins without executing SAP code; CLIENT_IMPORT remains unproved."""
        self._local_artifacts(config)

    def __call__(
        self,
        config: SapB1DatabaseConfigV1 | SapB1DatabaseConfigV2 | SapB1DatabaseConfigV3,
        credentials: SapB1CredentialsV1,
    ) -> _HanaSession | RealDatabaseSessionV2 | ExpandedDatabaseSessionV3:
        init, root, native, pins, trust, key_store = self._local_artifacts(config)
        try:
            previous_bytecode_setting = sys.dont_write_bytecode
            sys.dont_write_bytecode = True
            try:
                package: Any = importlib.import_module("hdbcli")
                _origin(package, init)
                if getattr(package, "__version__", None) != CLIENT_VERSION:
                    raise ValueError()
                native_module: Any = importlib.import_module("pyhdbcli")
                _origin(native_module, native)
                dbapi: Any = importlib.import_module("hdbcli.dbapi")
                _origin(dbapi, root / "dbapi.py")
            finally:
                sys.dont_write_bytecode = previous_bytecode_setting
            for name, digest in pins.items():
                _verify(root / name, digest)
            _verify(native, config.driver_profile.artifact_sha256)
        except (OSError, ImportError, ValueError):
            raise SapB1Failure("database_driver_profile_mismatch") from None
        timeout_ms = (
            HANA_V2_CLIENT_TIMEOUT_MS if isinstance(config, SapB1DatabaseConfigV2) else 2000
        )
        try:
            connection = dbapi.connect(
                address=config.host,
                port=config.port,
                user=credentials.user_name,
                password=credentials.password,
                databaseName=config.database,
                currentSchema=config.schema_name,
                autocommit=True,
                encrypt=True,
                sslValidateCertificate=True,
                sslHostNameInCertificate=config.host,
                sslCryptoProvider="openssl",
                sslTrustStore=str(trust),
                sslKeyStore=str(key_store),
                sslUseDefaultTrustStore=False,
                sslMinProtocolVersion="TLS12",
                connectTimeout=timeout_ms,
                nodeConnectTimeout=timeout_ms,
                # The driver also uses this setting while connecting. The parent
                # supervisor applies independent deadlines to subsequent phases.
                communicationTimeout=timeout_ms,
                reconnect=False,
                allowReconnectOnSelect=False,
                distribution="OFF",
                ignoreTopology=True,
                secondarySessionFallback=False,
                prefetch=False,
                statementCacheSize=0,
                chopBlanks=False,
                chopBlanksInput=False,
                emptyTimestampIsNull=False,
            )
        except Exception:
            raise SapB1Failure("database_connect_failed") from None
        if isinstance(config, SapB1DatabaseConfigV3):
            return ExpandedDatabaseSessionV3(connection, config)
        if isinstance(config, SapB1DatabaseConfigV2):
            return RealDatabaseSessionV2(connection, config)
        return _HanaSession(connection, config)


@dataclass
class _HanaSession:
    connection: Any = field(repr=False)
    config: SapB1DatabaseConfigV1
    cursor: Any = field(default=None, repr=False)

    def _read(
        self, sql: str, parameters: tuple[Any, ...], limit: int
    ) -> tuple[tuple[Any, ...], ...]:
        if self.cursor is None:
            self.cursor = self.connection.cursor()
        self.cursor.execute(sql, parameters)
        return tuple(tuple(row) for row in self.cursor.fetchmany(limit))

    def identity(self) -> tuple[str, str]:
        rows = self._read(IDENTITY_SQL, (), 2)
        expected = (self.config.database, self.config.schema_name)
        if rows != (expected,):
            raise SapB1Failure("database_identity_mismatch")
        return expected

    def schema(self) -> tuple[tuple[Any, ...], ...]:
        # Only synthetic V1: V2 must use its own selected-column/key invariants.
        result = []
        try:
            for name, kind, length, scale, nullable, generated, unique in self._read(
                SCHEMA_SQL, (self.config.schema_name,), 7
            ):
                if (
                    nullable not in ("TRUE", "FALSE")
                    or type(nullable) is not str
                    or type(unique) is not int
                    or unique != 1
                    or generated is not None
                ):
                    raise ValueError()
                result.append(
                    (
                        name,
                        kind,
                        length if kind == "NVARCHAR" else 0,
                        length if kind == "DECIMAL" else 0,
                        (scale or 0) if kind in ("DECIMAL", "TIME") else 0,
                        nullable == "TRUE",
                    )
                )
        except (ValueError, TypeError):
            raise SapB1Failure("database_schema_mismatch") from None
        return tuple(result)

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
        if self.connection.cancel() is not True:
            raise SapB1Failure("database_cleanup_failed")

    def close(self) -> None:
        try:
            if self.cursor is not None:
                self.cursor.close()
        finally:
            self.connection.close()
