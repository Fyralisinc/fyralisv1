#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import stat
import zipfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, BinaryIO, Self, TypedDict, cast

from fyralis.app.database_access import (
    backup_row_security_violations,
    database_access_policy_digest,
    database_function_inventory,
    database_object_inventory,
    load_database_access_policy,
    validate_database_function_inventory,
    validate_database_object_inventory,
)
from fyralis.app.migrations import load_migration_bundle
from fyralis.app.release import validate_release_manifest

if TYPE_CHECKING:
    from psycopg import Connection

LEGACY_APPLICATION_SCHEMAS = (
    "connector_runtime",
    "evidence",
    "fyralis_migrations",
    "ingestion",
    "memory",
    "objects",
    "retrieval",
    "semantic_runs",
    "workflow_assimilation",
    "workflow_reconciliation",
)
# The verified access-policy inventory owns the current complete backup boundary.
APPLICATION_SCHEMAS = tuple(load_database_access_policy()["schemas"])
PINNED_DATABASE_IMAGE = (
    "pgvector/pgvector:0.8.6-pg16-bookworm@"
    "sha256:eac621400b7b7ff52493883e41e930e3d104695fea5b68cc0c42370cf7880067"
)
DATABASE_IMAGES_BY_VECTOR_VERSION = {
    "0.8.6": PINNED_DATABASE_IMAGE,
    "0.8.7": (
        "pgvector/pgvector:pg16@"
        "sha256:0dd3149a06e4579a0d70d8fef9945636cd514005e7237deb27f9b67886f8dc4f"
    ),
}
MigrationInventory = tuple[tuple[str, str, str], ...]

_HEX_32 = re.compile(r"[a-f0-9]{32}")
_HEX_40 = re.compile(r"[a-f0-9]{40}")
_HEX_64 = re.compile(r"[a-f0-9]{64}")
_OCI_DIGEST = re.compile(r"sha256:[a-f0-9]{64}")
_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_-]{0,62}")
_HOST = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?")
_SNAPSHOT_ID = re.compile(r"[A-Fa-f0-9-]{5,128}")
_UTC_SECONDS = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
_POSTGRES_16 = re.compile(r"(?:pg_dump|pg_restore) \(PostgreSQL\) 16(?:\.[0-9]+)*(?:\s.*)?")
_MIGRATION_INVENTORY_DOMAIN = b"fyralis-recovery-migration-inventory-v1\x00"
_LOGICAL_STATE_DOMAIN = b"fyralis-recovery-logical-state-v1\x00"
_SCHEMA_STATE_DOMAIN = b"fyralis-recovery-schema-state-v2-rls\x00"


def _require_hex(value: str, *, context: str, oci: bool = False) -> None:
    pattern = _OCI_DIGEST if oci else _HEX_64
    if pattern.fullmatch(value) is None:
        raise ValueError(f"invalid {context}")


def _require_exact_fields(value: Mapping[str, object], fields: set[str], *, context: str) -> None:
    missing = fields - set(value)
    unknown = set(value) - fields
    if missing or unknown:
        raise ValueError(
            f"{context} fields are not exact: missing={sorted(missing)}, unknown={sorted(unknown)}"
        )


def _unique_json_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON field: {key}")
        result[key] = value
    return result


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"invalid JSON number: {value}")


def _strict_json(raw: bytes, *, context: str) -> dict[str, object]:
    try:
        value: object = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_unique_json_object,
            parse_constant=_reject_json_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(f"{context} must be UTF-8 JSON") from error
    if not isinstance(value, dict):
        raise ValueError(f"{context} must be an object")
    return cast(dict[str, object], value)


def _framed_update(digest: Any, value: str | bytes) -> None:
    encoded = value.encode("utf-8") if isinstance(value, str) else value
    digest.update(len(encoded).to_bytes(8, "big"))
    digest.update(encoded)


def _regular_file_bytes(path: Path, *, context: str) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as error:
        raise ValueError(f"{context} must be one readable regular file") from error
    try:
        metadata = os.fstat(descriptor)
        if not stat.S_ISREG(metadata.st_mode):
            raise ValueError(f"{context} must be one readable regular file")
        with os.fdopen(descriptor, "rb", closefd=False) as source:
            return source.read()
    finally:
        os.close(descriptor)


class PostgresConnectKeywords(TypedDict):
    host: str
    port: int
    dbname: str
    user: str
    password: str


@dataclass(frozen=True)
class PostgresConnectionSettings:
    host: str
    port: int
    database: str
    user: str
    password: str = field(repr=False)

    def __post_init__(self) -> None:
        if _HOST.fullmatch(self.host) is None:
            raise ValueError("PostgreSQL connection host is not a conservative hostname or address")
        if not 1 <= self.port <= 65535:
            raise ValueError("PostgreSQL connection port is outside the valid range")
        if _IDENTIFIER.fullmatch(self.database) is None:
            raise ValueError("PostgreSQL connection database is not a conservative identifier")
        if _IDENTIFIER.fullmatch(self.user) is None:
            raise ValueError("PostgreSQL connection user is not a conservative identifier")
        if (
            not self.password
            or "\x00" in self.password
            or "\n" in self.password
            or "\r" in self.password
        ):
            raise ValueError("PostgreSQL connection password must be a non-empty single-line value")

    def command_environment(self) -> dict[str, str]:
        return {
            "PGHOST": self.host,
            "PGPORT": str(self.port),
            "PGDATABASE": self.database,
            "PGUSER": self.user,
            "PGPASSWORD": self.password,
        }

    def subprocess_environment(self, base: Mapping[str, str] | None = None) -> dict[str, str]:
        selected = dict(os.environ if base is None else base)
        sanitized = {
            "PATH": selected.get("PATH", os.defpath),
            "LANG": selected.get("LANG", "C.UTF-8"),
        }
        sanitized.update(self.command_environment())
        return sanitized

    def connect_keywords(self) -> PostgresConnectKeywords:
        return {
            "host": self.host,
            "port": self.port,
            "dbname": self.database,
            "user": self.user,
            "password": self.password,
        }


def backup_command(
    pg_dump: Path,
    *,
    snapshot_id: str,
    schemas: Sequence[str] = APPLICATION_SCHEMAS,
) -> list[str]:
    if _SNAPSHOT_ID.fullmatch(snapshot_id) is None:
        raise ValueError("invalid PostgreSQL exported snapshot identifier")
    if tuple(schemas) != APPLICATION_SCHEMAS:
        raise ValueError("backup schemas do not match the exact application schema inventory")
    return [
        str(pg_dump),
        "--no-password",
        "--format=custom",
        "--enable-row-security",
        "--no-owner",
        "--no-privileges",
        "--strict-names",
        f"--snapshot={snapshot_id}",
        *(option for schema in schemas for option in ("--schema", schema)),
    ]


def restore_command(pg_restore: Path) -> list[str]:
    return [
        str(pg_restore),
        "--no-password",
        "--exit-on-error",
        "--single-transaction",
        "--no-owner",
        "--no-privileges",
        "--dbname=",
    ]


def create_exclusive_archive(path: Path) -> BinaryIO:
    if not path.name or not path.parent.is_dir() or path.parent.is_symlink():
        raise ValueError("archive parent must be one existing non-symlink directory")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(path, flags, 0o600)
    return os.fdopen(descriptor, "wb")


def _normalized_inventory(inventory: MigrationInventory) -> MigrationInventory:
    identities: set[tuple[str, str]] = set()
    normalized: list[tuple[str, str, str]] = []
    for component, migration_id, checksum in inventory:
        if not component or not migration_id:
            raise RuntimeError("migration inventory identities must be non-empty")
        _require_hex(checksum, context="migration checksum")
        identity = (component, migration_id)
        if identity in identities:
            raise RuntimeError("migration inventory contains duplicate identities")
        identities.add(identity)
        normalized.append((component, migration_id, checksum))
    return tuple(sorted(normalized))


def migration_inventory_digest(inventory: MigrationInventory) -> str:
    digest = hashlib.sha256(_MIGRATION_INVENTORY_DOMAIN)
    for component, migration_id, checksum in _normalized_inventory(inventory):
        _framed_update(digest, component)
        _framed_update(digest, migration_id)
        _framed_update(digest, checksum)
    return digest.hexdigest()


def compare_release_inventories(
    previous_artifact: MigrationInventory,
    current_artifact: MigrationInventory,
    source_database: MigrationInventory,
    restored_database: MigrationInventory,
) -> str:
    previous = _normalized_inventory(previous_artifact)
    current = _normalized_inventory(current_artifact)
    source = _normalized_inventory(source_database)
    restored = _normalized_inventory(restored_database)
    if previous != current:
        raise RuntimeError(
            "no reviewed schema delta exists between the previous and current release"
        )
    if source != current:
        raise RuntimeError("source database migration inventory does not exactly match current")
    if restored != current:
        raise RuntimeError("restored database migration inventory does not exactly match current")
    return "exact_no_schema_delta"


@dataclass(frozen=True)
class ArtifactEvidence:
    manifest_schema_version: str
    manifest_digest: str
    source_revision: str
    source_tree_digest: str
    wheel_filename: str
    wheel_digest: str
    image_digest: str
    migration_set_digest: str
    migration_inventory_digest: str
    signature_status: str
    database_access_policy_digest: str | None

    def __post_init__(self) -> None:
        if self.manifest_schema_version != "fyralis-release-manifest-v1":
            raise ValueError("unsupported artifact manifest version")
        _require_hex(self.manifest_digest, context="artifact manifest digest")
        if _HEX_40.fullmatch(self.source_revision) is None:
            raise ValueError("invalid artifact source revision")
        _require_hex(self.source_tree_digest, context="artifact source-tree digest")
        if self.wheel_filename != "fyralis-0.1.0-py3-none-any.whl":
            raise ValueError("invalid artifact wheel filename")
        _require_hex(self.wheel_digest, context="artifact wheel digest")
        _require_hex(self.image_digest, context="artifact image digest", oci=True)
        _require_hex(self.migration_set_digest, context="artifact migration-set digest")
        _require_hex(
            self.migration_inventory_digest,
            context="artifact migration-inventory digest",
        )
        if self.signature_status != "pending_external_oidc":
            raise ValueError("local artifact must retain pending external signature status")
        if self.database_access_policy_digest is not None:
            _require_hex(
                self.database_access_policy_digest,
                context="artifact database-access-policy digest",
            )

    def as_dict(self) -> dict[str, object]:
        return {
            "manifest_schema_version": self.manifest_schema_version,
            "manifest_digest": self.manifest_digest,
            "source_revision": self.source_revision,
            "source_tree_digest": self.source_tree_digest,
            "wheel_filename": self.wheel_filename,
            "wheel_digest": self.wheel_digest,
            "image_digest": self.image_digest,
            "migration_set_digest": self.migration_set_digest,
            "migration_inventory_digest": self.migration_inventory_digest,
            "signature_status": self.signature_status,
            "database_access_policy_digest": self.database_access_policy_digest,
        }

    @classmethod
    def from_dict(cls, raw: object) -> Self:
        if not isinstance(raw, dict):
            raise ValueError("artifact evidence must be an object")
        record = cast(dict[str, object], raw)
        _require_exact_fields(record, set(cls.__dataclass_fields__), context="artifact evidence")
        if not all(
            isinstance(record[field_name], str)
            for field_name in set(cls.__dataclass_fields__) - {"database_access_policy_digest"}
        ):
            raise ValueError("artifact evidence fields must be strings")
        policy_digest = record["database_access_policy_digest"]
        if policy_digest is not None and not isinstance(policy_digest, str):
            raise ValueError("artifact database-access-policy digest must be a string or null")
        return cls(**cast(dict[str, Any], record))


def load_artifact_evidence(
    manifest_path: Path,
    wheel_path: Path,
) -> tuple[ArtifactEvidence, MigrationInventory]:
    manifest_raw = _regular_file_bytes(manifest_path, context="release manifest")
    wheel_raw = _regular_file_bytes(wheel_path, context="release wheel")
    manifest = _strict_json(manifest_raw, context="release manifest")
    validate_release_manifest(manifest)
    wheel_record = manifest.get("wheel")
    if not isinstance(wheel_record, dict):
        raise ValueError("release manifest wheel record must be an object")
    if wheel_record.get("filename") != wheel_path.name:
        raise RuntimeError("release manifest wheel filename does not match the artifact")
    wheel_digest = hashlib.sha256(wheel_raw).hexdigest()
    if wheel_record.get("digest") != wheel_digest:
        raise RuntimeError("release wheel digest does not match the release manifest")

    try:
        with zipfile.ZipFile(io.BytesIO(wheel_raw)) as archive:
            names = archive.namelist()
            if len(names) != len(set(names)):
                raise RuntimeError("release wheel contains duplicate archive members")
            bundle = load_migration_bundle(zipfile.Path(archive, "fyralis/migrations/"))
            policy_member = "fyralis/release/database-access-v1.json"
            packaged_policy = archive.read(policy_member) if policy_member in names else None
    except (OSError, zipfile.BadZipFile, KeyError, ValueError) as error:
        raise RuntimeError("release wheel does not contain a valid migration bundle") from error

    raw_migrations = manifest.get("migrations")
    if raw_migrations != {
        "count": bundle.migration_count,
        "digest": bundle.migration_set_digest,
    }:
        raise RuntimeError("release wheel migration bundle does not match the release manifest")
    inventory = tuple(
        sorted(
            (
                component.name,
                migration,
                bundle.file_digests[migration],
            )
            for component in bundle.components
            for migration in component.migrations
        )
    )

    packaged_policy_digest: str | None = None
    if packaged_policy is not None:
        load_database_access_policy()
        packaged_policy_digest = hashlib.sha256(packaged_policy).hexdigest()
        if packaged_policy_digest != database_access_policy_digest():
            raise RuntimeError("release wheel database access policy is not the specified policy")

    source = manifest.get("source")
    image = manifest.get("image")
    signature = manifest.get("signature")
    if (
        not isinstance(source, dict)
        or not isinstance(image, dict)
        or not isinstance(signature, dict)
    ):
        raise ValueError("release manifest identity records must be objects")
    evidence = ArtifactEvidence(
        manifest_schema_version=cast(str, manifest["schema_version"]),
        manifest_digest=hashlib.sha256(manifest_raw).hexdigest(),
        source_revision=cast(str, source["revision"]),
        source_tree_digest=cast(str, source["tree_digest"]),
        wheel_filename=cast(str, wheel_record["filename"]),
        wheel_digest=wheel_digest,
        image_digest=cast(str, image["digest"]),
        migration_set_digest=bundle.migration_set_digest,
        migration_inventory_digest=migration_inventory_digest(inventory),
        signature_status=cast(str, signature["status"]),
        database_access_policy_digest=packaged_policy_digest,
    )
    return evidence, inventory


@dataclass(frozen=True)
class DatabaseSnapshot:
    postgres_server_version_num: int
    postgres_server_version: str
    vector_version: str
    migration_inventory_digest: str
    schema_digest: str
    logical_state_digest: str

    def __post_init__(self) -> None:
        if not 160000 <= self.postgres_server_version_num < 170000:
            raise ValueError("recovery snapshot requires PostgreSQL major version 16")
        if not self.postgres_server_version.startswith("16."):
            raise ValueError("recovery snapshot PostgreSQL version is invalid")
        if self.vector_version not in DATABASE_IMAGES_BY_VECTOR_VERSION:
            raise ValueError("recovery snapshot requires a pinned pgvector version")
        for name in (
            "migration_inventory_digest",
            "schema_digest",
            "logical_state_digest",
        ):
            _require_hex(cast(str, getattr(self, name)), context=f"database {name}")

    def as_dict(self) -> dict[str, object]:
        return {
            "postgres_server_version_num": self.postgres_server_version_num,
            "postgres_server_version": self.postgres_server_version,
            "vector_version": self.vector_version,
            "migration_inventory_digest": self.migration_inventory_digest,
            "schema_digest": self.schema_digest,
            "logical_state_digest": self.logical_state_digest,
        }

    @classmethod
    def from_dict(cls, raw: object) -> Self:
        if not isinstance(raw, dict):
            raise ValueError("database snapshot must be an object")
        record = cast(dict[str, object], raw)
        _require_exact_fields(record, set(cls.__dataclass_fields__), context="database snapshot")
        if not isinstance(record["postgres_server_version_num"], int) or isinstance(
            record["postgres_server_version_num"], bool
        ):
            raise ValueError("database server version number must be an integer")
        if not all(
            isinstance(record[name], str)
            for name in set(cls.__dataclass_fields__) - {"postgres_server_version_num"}
        ):
            raise ValueError("database snapshot fields must have exact scalar types")
        return cls(**cast(dict[str, Any], record))


@dataclass(frozen=True)
class BackupEvidence:
    archive_filename: str
    archive_size_bytes: int
    archive_digest: str
    archive_toc_digest: str
    schemas: tuple[str, ...]
    snapshot_mode: str
    pg_dump_version: str
    pg_dump_binary_digest: str

    def __post_init__(self) -> None:
        if (
            not isinstance(self.archive_filename, str)
            or not self.archive_filename
            or Path(self.archive_filename).name != self.archive_filename
        ):
            raise ValueError("backup archive filename must be one basename")
        if (
            not isinstance(self.archive_size_bytes, int)
            or isinstance(self.archive_size_bytes, bool)
            or self.archive_size_bytes <= 0
        ):
            raise ValueError("backup archive must be non-empty")
        if not all(
            isinstance(value, str)
            for value in (
                self.archive_digest,
                self.archive_toc_digest,
                self.snapshot_mode,
                self.pg_dump_version,
                self.pg_dump_binary_digest,
            )
        ):
            raise ValueError("backup evidence fields must have exact scalar types")
        if not isinstance(self.schemas, tuple) or not all(
            isinstance(item, str) for item in self.schemas
        ):
            raise ValueError("backup schemas must be a string tuple")
        _require_hex(self.archive_digest, context="backup archive digest")
        _require_hex(self.archive_toc_digest, context="backup archive TOC digest")
        if self.schemas not in (APPLICATION_SCHEMAS, LEGACY_APPLICATION_SCHEMAS):
            raise ValueError("backup schema inventory is not exact")
        if self.snapshot_mode != "repeatable_read_exported_snapshot":
            raise ValueError("backup did not use the required exported snapshot mode")
        if _POSTGRES_16.fullmatch(self.pg_dump_version) is None:
            raise ValueError("backup pg_dump version is not PostgreSQL 16")
        _require_hex(self.pg_dump_binary_digest, context="pg_dump binary digest")

    def as_dict(self) -> dict[str, object]:
        return {
            "archive_filename": self.archive_filename,
            "archive_size_bytes": self.archive_size_bytes,
            "archive_digest": self.archive_digest,
            "archive_toc_digest": self.archive_toc_digest,
            "schemas": list(self.schemas),
            "snapshot_mode": self.snapshot_mode,
            "pg_dump_version": self.pg_dump_version,
            "pg_dump_binary_digest": self.pg_dump_binary_digest,
        }

    @classmethod
    def from_dict(cls, raw: object) -> Self:
        if not isinstance(raw, dict):
            raise ValueError("backup evidence must be an object")
        record = cast(dict[str, object], raw)
        _require_exact_fields(record, set(cls.__dataclass_fields__), context="backup evidence")
        schemas = record["schemas"]
        if not isinstance(schemas, list) or not all(isinstance(item, str) for item in schemas):
            raise ValueError("backup schemas must be a string array")
        archive_size = record["archive_size_bytes"]
        if not isinstance(archive_size, int) or isinstance(archive_size, bool):
            raise ValueError("backup archive size must be an integer")
        string_fields = set(cls.__dataclass_fields__) - {"archive_size_bytes", "schemas"}
        if not all(isinstance(record[name], str) for name in string_fields):
            raise ValueError("backup evidence fields must have exact scalar types")
        return cls(
            archive_filename=cast(str, record["archive_filename"]),
            archive_size_bytes=archive_size,
            archive_digest=cast(str, record["archive_digest"]),
            archive_toc_digest=cast(str, record["archive_toc_digest"]),
            schemas=tuple(schemas),
            snapshot_mode=cast(str, record["snapshot_mode"]),
            pg_dump_version=cast(str, record["pg_dump_version"]),
            pg_dump_binary_digest=cast(str, record["pg_dump_binary_digest"]),
        )


@dataclass(frozen=True)
class RestoreEvidence:
    pg_restore_version: str
    pg_restore_binary_digest: str

    def __post_init__(self) -> None:
        if not isinstance(self.pg_restore_version, str) or not isinstance(
            self.pg_restore_binary_digest, str
        ):
            raise ValueError("restore evidence fields must be strings")
        if _POSTGRES_16.fullmatch(self.pg_restore_version) is None:
            raise ValueError("restore pg_restore version is not PostgreSQL 16")
        _require_hex(self.pg_restore_binary_digest, context="pg_restore binary digest")

    def as_dict(self) -> dict[str, object]:
        return {
            "pg_restore_version": self.pg_restore_version,
            "pg_restore_binary_digest": self.pg_restore_binary_digest,
        }

    @classmethod
    def from_dict(cls, raw: object) -> Self:
        if not isinstance(raw, dict):
            raise ValueError("restore evidence must be an object")
        record = cast(dict[str, object], raw)
        _require_exact_fields(record, set(cls.__dataclass_fields__), context="restore evidence")
        if not all(isinstance(value, str) for value in record.values()):
            raise ValueError("restore evidence fields must be strings")
        return cls(**cast(dict[str, str], record))


@dataclass(frozen=True)
class RecoveryReceipt:
    run_id: str
    completed_at: str
    previous_artifact: ArtifactEvidence
    current_artifact: ArtifactEvidence
    migration_inventory: MigrationInventory
    compatibility: str
    database_image: str
    access_policy_schema_version: str
    access_policy_digest: str
    source_database: DatabaseSnapshot
    restored_database: DatabaseSnapshot
    backup: BackupEvidence
    restore: RestoreEvidence
    proof_scope: str = "disposable_local_postgresql_only"

    def __post_init__(self) -> None:
        if _HEX_32.fullmatch(self.run_id) is None:
            raise ValueError("recovery run ID must be 32 lowercase hex")
        if _UTC_SECONDS.fullmatch(self.completed_at) is None:
            raise ValueError("recovery completion time must be canonical UTC at second resolution")
        parsed = datetime.strptime(self.completed_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
        if parsed.utcoffset() != UTC.utcoffset(parsed):
            raise ValueError("recovery completion time must be UTC")
        if self.proof_scope != "disposable_local_postgresql_only":
            raise ValueError("recovery receipt scope is invalid")
        if self.compatibility != "exact_no_schema_delta":
            raise ValueError("recovery receipt has no reviewed schema compatibility relation")
        if (
            self.database_image
            != DATABASE_IMAGES_BY_VECTOR_VERSION[self.source_database.vector_version]
        ):
            raise ValueError(
                "recovery database image does not match the pinned source pgvector version"
            )
        if self.access_policy_schema_version != "fyralis-database-access-policy-v1":
            raise ValueError("recovery access policy version is unsupported")
        _require_hex(self.access_policy_digest, context="recovery access-policy digest")
        normalized = _normalized_inventory(self.migration_inventory)
        if normalized != self.migration_inventory:
            raise ValueError("recovery migration inventory must be canonically sorted")
        inventory_digest = migration_inventory_digest(normalized)
        if self.previous_artifact.migration_inventory_digest != inventory_digest:
            raise ValueError("previous artifact migration inventory does not match the receipt")
        if self.current_artifact.migration_inventory_digest != inventory_digest:
            raise ValueError("current artifact migration inventory does not match the receipt")
        if (
            self.previous_artifact.migration_set_digest
            != self.current_artifact.migration_set_digest
        ):
            raise ValueError("previous and current migration-set digests differ without review")
        if self.current_artifact.database_access_policy_digest != self.access_policy_digest:
            raise ValueError("current artifact does not bind the recovery access policy")
        if self.source_database.migration_inventory_digest != inventory_digest:
            raise ValueError("source database migration inventory does not match the receipt")
        if self.restored_database.migration_inventory_digest != inventory_digest:
            raise ValueError("restored database migration inventory does not match the receipt")
        if self.source_database != self.restored_database:
            if self.source_database.schema_digest != self.restored_database.schema_digest:
                raise ValueError("source and restored database schema differ")
            if (
                self.source_database.logical_state_digest
                != self.restored_database.logical_state_digest
            ):
                raise ValueError("source and restored database logical state differ")
            raise ValueError("source and restored database runtime capabilities differ")

    def as_dict(self) -> dict[str, object]:
        return {
            "schema_version": "fyralis-local-recovery-receipt-v1",
            "proof_scope": self.proof_scope,
            "run_id": self.run_id,
            "completed_at": self.completed_at,
            "previous_artifact": self.previous_artifact.as_dict(),
            "current_artifact": self.current_artifact.as_dict(),
            "migration_inventory": [
                {
                    "component": component,
                    "migration_id": migration_id,
                    "checksum": checksum,
                }
                for component, migration_id, checksum in self.migration_inventory
            ],
            "compatibility": self.compatibility,
            "database_image": self.database_image,
            "access_policy": {
                "schema_version": self.access_policy_schema_version,
                "digest": self.access_policy_digest,
            },
            "source_database": self.source_database.as_dict(),
            "restored_database": self.restored_database.as_dict(),
            "backup": self.backup.as_dict(),
            "restore": self.restore.as_dict(),
        }

    def canonical_bytes(self) -> bytes:
        return (
            json.dumps(
                self.as_dict(),
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
                allow_nan=False,
            )
            + "\n"
        ).encode("utf-8")

    @classmethod
    def from_bytes(cls, raw: bytes) -> Self:
        record = _strict_json(raw, context="recovery receipt")
        fields = {
            "schema_version",
            "proof_scope",
            "run_id",
            "completed_at",
            "previous_artifact",
            "current_artifact",
            "migration_inventory",
            "compatibility",
            "database_image",
            "access_policy",
            "source_database",
            "restored_database",
            "backup",
            "restore",
        }
        _require_exact_fields(record, fields, context="recovery receipt")
        if record["schema_version"] != "fyralis-local-recovery-receipt-v1":
            raise ValueError("unsupported recovery receipt version")
        raw_inventory = record["migration_inventory"]
        if not isinstance(raw_inventory, list):
            raise ValueError("recovery migration inventory must be an array")
        inventory: list[tuple[str, str, str]] = []
        for raw_item in raw_inventory:
            if not isinstance(raw_item, dict):
                raise ValueError("recovery migration item must be an object")
            item = cast(dict[str, object], raw_item)
            _require_exact_fields(
                item,
                {"component", "migration_id", "checksum"},
                context="recovery migration item",
            )
            if not all(isinstance(value, str) for value in item.values()):
                raise ValueError("recovery migration item fields must be strings")
            inventory.append(
                (
                    cast(str, item["component"]),
                    cast(str, item["migration_id"]),
                    cast(str, item["checksum"]),
                )
            )
        access = record["access_policy"]
        if not isinstance(access, dict):
            raise ValueError("recovery access policy must be an object")
        access_record = cast(dict[str, object], access)
        _require_exact_fields(
            access_record,
            {"schema_version", "digest"},
            context="recovery access policy",
        )
        scalar_names = {
            "proof_scope",
            "run_id",
            "completed_at",
            "compatibility",
            "database_image",
        }
        if not all(isinstance(record[name], str) for name in scalar_names) or not all(
            isinstance(access_record[name], str) for name in ("schema_version", "digest")
        ):
            raise ValueError("recovery receipt scalar fields must be strings")
        receipt = cls(
            run_id=cast(str, record["run_id"]),
            completed_at=cast(str, record["completed_at"]),
            previous_artifact=ArtifactEvidence.from_dict(record["previous_artifact"]),
            current_artifact=ArtifactEvidence.from_dict(record["current_artifact"]),
            migration_inventory=tuple(inventory),
            compatibility=cast(str, record["compatibility"]),
            database_image=cast(str, record["database_image"]),
            access_policy_schema_version=cast(str, access_record["schema_version"]),
            access_policy_digest=cast(str, access_record["digest"]),
            source_database=DatabaseSnapshot.from_dict(record["source_database"]),
            restored_database=DatabaseSnapshot.from_dict(record["restored_database"]),
            backup=BackupEvidence.from_dict(record["backup"]),
            restore=RestoreEvidence.from_dict(record["restore"]),
            proof_scope=cast(str, record["proof_scope"]),
        )
        if raw != receipt.canonical_bytes():
            raise ValueError("recovery receipt bytes are not canonical")
        return receipt

    def verify_dump(self, dump: Path) -> None:
        content = _regular_file_bytes(dump, context="backup dump")
        if len(content) != self.backup.archive_size_bytes:
            raise RuntimeError("backup dump size/digest does not match its recovery receipt")
        if hashlib.sha256(content).hexdigest() != self.backup.archive_digest:
            raise RuntimeError("backup dump digest does not match its recovery receipt")


def build_local_recovery_receipt(
    *,
    run_id: str,
    completed_at: str,
    previous_artifact: ArtifactEvidence,
    current_artifact: ArtifactEvidence,
    migration_inventory: MigrationInventory,
    source_database: DatabaseSnapshot,
    restored_database: DatabaseSnapshot,
    dump: Path,
    schemas: Sequence[str],
    pg_dump: Path,
    pg_restore: Path,
    database_image: str,
    access_policy: Path,
) -> RecoveryReceipt:
    """Build a local receipt from captured bytes and database observations.

    The caller remains responsible for performing the restore and access-policy inspection. The
    receipt records exact observations and contains no assertion that those operations ran.
    """

    normalized = _normalized_inventory(migration_inventory)
    policy = load_database_access_policy(access_policy)
    policy_digest = database_access_policy_digest(access_policy)
    archive = _regular_file_bytes(dump, context="backup dump")
    if not archive:
        raise ValueError("backup archive must be non-empty")
    _selected_pg_dump, pg_dump_version, pg_dump_digest = verified_tool(
        pg_dump, expected_name="pg_dump"
    )
    selected_pg_restore, pg_restore_version, pg_restore_digest = verified_tool(
        pg_restore, expected_name="pg_restore"
    )
    archive_toc = _archive_toc_bytes(selected_pg_restore, archive)
    return RecoveryReceipt(
        run_id=run_id,
        completed_at=completed_at,
        previous_artifact=previous_artifact,
        current_artifact=current_artifact,
        migration_inventory=normalized,
        compatibility="exact_no_schema_delta",
        database_image=database_image,
        access_policy_schema_version=cast(str, policy["schema_version"]),
        access_policy_digest=policy_digest,
        source_database=source_database,
        restored_database=restored_database,
        backup=BackupEvidence(
            archive_filename=dump.name,
            archive_size_bytes=len(archive),
            archive_digest=hashlib.sha256(archive).hexdigest(),
            archive_toc_digest=hashlib.sha256(archive_toc).hexdigest(),
            schemas=tuple(schemas),
            snapshot_mode="repeatable_read_exported_snapshot",
            pg_dump_version=pg_dump_version,
            pg_dump_binary_digest=pg_dump_digest,
        ),
        restore=RestoreEvidence(
            pg_restore_version=pg_restore_version,
            pg_restore_binary_digest=pg_restore_digest,
        ),
    )


def write_receipt_exclusive(receipt: RecoveryReceipt, output: Path) -> None:
    encoded = receipt.canonical_bytes()
    with create_exclusive_archive(output) as destination:
        destination.write(encoded)
        destination.flush()
        os.fsync(destination.fileno())
    if (
        RecoveryReceipt.from_bytes(_regular_file_bytes(output, context="recovery receipt"))
        != receipt
    ):
        raise RuntimeError("written recovery receipt failed self-verification")


def migration_inventory_from_database(
    connection: Connection[tuple[object, ...]],
) -> MigrationInventory:
    rows = connection.execute(
        """
        SELECT component, migration_id, checksum
        FROM fyralis_migrations.applied_migrations
        ORDER BY component COLLATE "C", migration_id COLLATE "C"
        """
    ).fetchall()
    return _normalized_inventory(
        tuple(
            (str(component), str(migration_id), str(checksum))
            for component, migration_id, checksum in rows
        )
    )


def _digest_query_rows(
    connection: Connection[tuple[object, ...]],
    *,
    domain: bytes,
    queries: Sequence[tuple[str, tuple[object, ...]]],
) -> str:
    digest = hashlib.sha256(domain)
    for statement, parameters in queries:
        _framed_update(digest, statement)
        rows = connection.execute(statement, parameters).fetchall()
        _framed_update(digest, str(len(rows)))
        for row in rows:
            _framed_update(
                digest,
                json.dumps(
                    [None if value is None else str(value) for value in row],
                    ensure_ascii=False,
                    separators=(",", ":"),
                ),
            )
    return digest.hexdigest()


def database_schema_digest(connection: Connection[tuple[object, ...]]) -> str:
    schemas = list(APPLICATION_SCHEMAS)
    queries: tuple[tuple[str, tuple[object, ...]], ...] = (
        (
            """
            SELECT schemaname, tablename, policyname, permissive, roles::text, cmd, qual,
                   with_check FROM pg_policies WHERE schemaname = ANY(%s)
            ORDER BY schemaname COLLATE "C", tablename COLLATE "C", policyname COLLATE "C"
            """,
            (schemas,),
        ),
        (
            """
            SELECT namespace.nspname, relation.relname, relation.relkind,
                   relation.relrowsecurity, relation.relforcerowsecurity
            FROM pg_class relation
            JOIN pg_namespace namespace ON namespace.oid = relation.relnamespace
            WHERE namespace.nspname = ANY(%s)
              AND relation.relkind IN ('r', 'S', 'p', 'v', 'm', 'f')
            ORDER BY namespace.nspname COLLATE "C", relation.relname COLLATE "C"
            """,
            (schemas,),
        ),
        (
            """
            SELECT namespace.nspname, relation.relname, attribute.attnum, attribute.attname,
                   format_type(attribute.atttypid, attribute.atttypmod), attribute.attnotnull,
                   attribute.attidentity, attribute.attgenerated,
                   pg_get_expr(default_value.adbin, default_value.adrelid)
            FROM pg_attribute attribute
            JOIN pg_class relation ON relation.oid = attribute.attrelid
            JOIN pg_namespace namespace ON namespace.oid = relation.relnamespace
            LEFT JOIN pg_attrdef default_value
              ON default_value.adrelid = relation.oid AND default_value.adnum = attribute.attnum
            WHERE namespace.nspname = ANY(%s)
              AND relation.relkind IN ('r', 'p', 'v', 'm', 'f')
              AND attribute.attnum > 0 AND NOT attribute.attisdropped
            ORDER BY namespace.nspname COLLATE "C", relation.relname COLLATE "C", attribute.attnum
            """,
            (schemas,),
        ),
        (
            """
            SELECT namespace.nspname, relation.relname, constraint_record.conname,
                   constraint_record.contype, pg_get_constraintdef(constraint_record.oid, true)
            FROM pg_constraint constraint_record
            JOIN pg_class relation ON relation.oid = constraint_record.conrelid
            JOIN pg_namespace namespace ON namespace.oid = relation.relnamespace
            WHERE namespace.nspname = ANY(%s)
            ORDER BY namespace.nspname COLLATE "C", relation.relname COLLATE "C",
                     constraint_record.conname COLLATE "C"
            """,
            (schemas,),
        ),
        (
            """
            SELECT schemaname, tablename, indexname, indexdef
            FROM pg_indexes
            WHERE schemaname = ANY(%s)
            ORDER BY schemaname COLLATE "C", tablename COLLATE "C", indexname COLLATE "C"
            """,
            (schemas,),
        ),
        (
            """
            SELECT schemaname, sequencename, data_type, start_value, min_value, max_value,
                   increment_by, cycle, cache_size
            FROM pg_sequences
            WHERE schemaname = ANY(%s)
            ORDER BY schemaname COLLATE "C", sequencename COLLATE "C"
            """,
            (schemas,),
        ),
        (
            """
            SELECT namespace.nspname, function.proname,
                   pg_get_function_identity_arguments(function.oid),
                   pg_get_function_result(function.oid), function.prokind, function.prosecdef,
                   function.provolatile, function.proparallel, function.proisstrict,
                   pg_get_functiondef(function.oid)
            FROM pg_proc function
            JOIN pg_namespace namespace ON namespace.oid = function.pronamespace
            WHERE namespace.nspname = ANY(%s)
            ORDER BY namespace.nspname COLLATE "C", function.proname COLLATE "C",
                     pg_get_function_identity_arguments(function.oid) COLLATE "C"
            """,
            (schemas,),
        ),
    )
    return _digest_query_rows(connection, domain=_SCHEMA_STATE_DOMAIN, queries=queries)


def logical_database_digest(connection: Connection[tuple[object, ...]]) -> str:
    from psycopg import sql

    policy = load_database_access_policy()
    digest = hashlib.sha256(_LOGICAL_STATE_DOMAIN)
    objects = cast(list[dict[str, str]], policy["objects"])
    for item in objects:
        schema_name, object_name, kind = item["schema"], item["name"], item["kind"]
        _framed_update(digest, schema_name)
        _framed_update(digest, object_name)
        _framed_update(digest, kind)
        qualified = sql.SQL("{}.{}").format(
            sql.Identifier(schema_name), sql.Identifier(object_name)
        )
        if kind == "table":
            rows = connection.execute(
                sql.SQL(
                    "SELECT to_jsonb(snapshot_row)::text FROM {} AS snapshot_row "
                    'ORDER BY to_jsonb(snapshot_row)::text COLLATE "C"'
                ).format(qualified)
            ).fetchall()
        else:
            rows = connection.execute(
                sql.SQL("SELECT last_value::text, is_called::text FROM {}").format(qualified)
            ).fetchall()
        _framed_update(digest, str(len(rows)))
        for row in rows:
            _framed_update(
                digest,
                json.dumps(
                    [None if value is None else str(value) for value in row],
                    ensure_ascii=False,
                    separators=(",", ":"),
                ),
            )
    return digest.hexdigest()


def capture_database_snapshot(
    connection: Connection[tuple[object, ...]],
) -> tuple[DatabaseSnapshot, MigrationInventory]:
    policy = load_database_access_policy()
    schemas = tuple(cast(list[str], policy["schemas"]))
    inventory_violations = (
        *validate_database_object_inventory(
            policy,
            database_object_inventory(connection, schemas=schemas),
        ),
        *validate_database_function_inventory(
            policy,
            database_function_inventory(connection, schemas=schemas),
        ),
    )
    if inventory_violations:
        raise RuntimeError("; ".join(inventory_violations))
    server = connection.execute(
        "SELECT current_setting('server_version_num')::integer, current_setting('server_version')"
    ).fetchone()
    vector = connection.execute(
        "SELECT extversion FROM pg_extension WHERE extname = 'vector'"
    ).fetchone()
    if server is None or vector is None:
        raise RuntimeError("database does not provide the required PostgreSQL/vector versions")
    server_version_num = server[0]
    if not isinstance(server_version_num, int):
        raise RuntimeError("database returned an invalid PostgreSQL server version number")
    inventory = migration_inventory_from_database(connection)
    return (
        DatabaseSnapshot(
            postgres_server_version_num=server_version_num,
            postgres_server_version=str(server[1]),
            vector_version=str(vector[0]),
            migration_inventory_digest=migration_inventory_digest(inventory),
            schema_digest=database_schema_digest(connection),
            logical_state_digest=logical_database_digest(connection),
        ),
        inventory,
    )


def assert_fresh_restore_target(
    connection: Connection[tuple[object, ...]], *, expected_vector_version: str = "0.8.6"
) -> None:
    if expected_vector_version not in DATABASE_IMAGES_BY_VECTOR_VERSION:
        raise ValueError("restore requires a pinned pgvector version")
    rows = connection.execute(
        "SELECT nspname FROM pg_namespace WHERE nspname = ANY(%s) ORDER BY nspname",
        (list(APPLICATION_SCHEMAS),),
    ).fetchall()
    if rows:
        raise RuntimeError("restore target already contains an application schema")
    vector = connection.execute(
        "SELECT extversion FROM pg_extension WHERE extname = 'vector'"
    ).fetchone()
    if vector is None or str(vector[0]) != expected_vector_version:
        raise RuntimeError(
            "fresh restore target does not provide pgvector " + expected_vector_version
        )


def verified_tool(path: Path, *, expected_name: str) -> tuple[Path, str, str]:
    import subprocess

    selected = path.absolute()
    if not selected.is_file():
        raise ValueError(f"{expected_name} must resolve to one regular file")
    result = subprocess.run(
        [str(selected), "--version"],
        check=False,
        capture_output=True,
        text=True,
        env={"PATH": os.environ.get("PATH", "")},
    )
    version = (result.stdout or result.stderr).strip()
    if result.returncode != 0 or not version.startswith(f"{expected_name} (PostgreSQL) 16"):
        raise RuntimeError(f"{expected_name} is not the required PostgreSQL 16 client")
    versioned = Path("/usr/lib/postgresql/16/bin") / expected_name
    if selected.is_symlink() and versioned.is_file():
        selected = versioned
        result = subprocess.run(
            [str(selected), "--version"],
            check=False,
            capture_output=True,
            text=True,
            env={"PATH": os.environ.get("PATH", "")},
        )
        version = (result.stdout or result.stderr).strip()
        if result.returncode != 0 or not version.startswith(f"{expected_name} (PostgreSQL) 16"):
            raise RuntimeError(f"{expected_name} versioned binary is not PostgreSQL 16")
    return selected, version, hashlib.sha256(selected.read_bytes()).hexdigest()


def archive_toc(pg_restore: Path, dump: Path) -> bytes:
    content = _regular_file_bytes(dump, context="backup dump")
    return _archive_toc_bytes(pg_restore, content)


def _archive_toc_bytes(pg_restore: Path, content: bytes) -> bytes:
    import subprocess

    result = subprocess.run(
        [str(pg_restore), "--list"],
        input=content,
        check=False,
        capture_output=True,
        env={"PATH": os.environ.get("PATH", "")},
    )
    if result.returncode != 0 or not result.stdout:
        raise RuntimeError("pg_restore could not read the backup archive TOC")
    validate_archive_toc(result.stdout)
    return result.stdout


def validate_archive_toc(toc: bytes, *, require_all_schemas: bool = True) -> tuple[str, ...]:
    try:
        lines = toc.decode("utf-8").splitlines()
    except UnicodeDecodeError as error:
        raise RuntimeError("backup archive TOC is not UTF-8") from error
    descriptors = (
        "SEQUENCE OWNED BY",
        "ROW SECURITY",
        "POLICY",
        "FK CONSTRAINT",
        "SEQUENCE SET",
        "TABLE DATA",
        "DEFAULT",
        "CONSTRAINT",
        "TRIGGER",
        "FUNCTION",
        "SEQUENCE",
        "TABLE",
        "INDEX",
        "COMMENT",
        "SCHEMA",
    )
    observed_schemas: set[str] = set()
    entries = 0
    for line in lines:
        if not line or line.startswith(";"):
            continue
        match = re.fullmatch(r"[0-9]+; [0-9]+ [0-9]+ (.+)", line)
        if match is None:
            raise RuntimeError("backup archive TOC contains a malformed entry")
        entry = match.group(1)
        descriptor = next(
            (value for value in descriptors if entry.startswith(value + " ")),
            None,
        )
        if descriptor is None:
            raise RuntimeError("backup archive TOC contains an unsupported entry type")
        payload = entry[len(descriptor) + 1 :]
        parts = payload.split()
        if descriptor == "SCHEMA":
            if len(parts) != 3 or parts[0] != "-":
                raise RuntimeError("backup archive TOC contains a malformed schema entry")
            schema = parts[1]
        elif descriptor == "COMMENT" and len(parts) >= 3 and parts[0] == "-":
            if parts[1] != "SCHEMA":
                raise RuntimeError("backup archive TOC contains an unsupported global comment")
            schema = parts[2]
        else:
            if len(parts) < 2:
                raise RuntimeError("backup archive TOC contains a malformed object entry")
            schema = parts[0]
        if schema not in APPLICATION_SCHEMAS:
            raise RuntimeError(f"backup archive TOC contains an unapproved schema: {schema}")
        observed_schemas.add(schema)
        entries += 1
    if entries == 0:
        raise RuntimeError("backup archive TOC contains no selected entries")
    if require_all_schemas and observed_schemas != set(APPLICATION_SCHEMAS):
        raise RuntimeError("backup archive TOC does not contain the exact application schemas")
    return tuple(sorted(observed_schemas))


def run_snapshot_backup(
    *,
    pg_dump: Path,
    dump: Path,
    source: PostgresConnectionSettings,
) -> tuple[DatabaseSnapshot, MigrationInventory, str]:
    import subprocess

    import psycopg
    from psycopg import sql

    if dump.exists() or dump.is_symlink():
        raise FileExistsError(dump)
    with psycopg.connect(**source.connect_keywords(), autocommit=True) as connection:
        connection.execute("BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY")
        # Hold DDL/policy changes out until pg_dump finishes with the exported snapshot.
        tables = [
            sql.Identifier(item["schema"], item["name"])
            for item in load_database_access_policy()["objects"]
            if item["kind"] == "table"
        ]
        connection.execute(
            sql.SQL("LOCK TABLE {} IN ACCESS SHARE MODE").format(sql.SQL(", ").join(tables))
        )
        connection.execute("SET LOCAL row_security = on")
        violations = backup_row_security_violations(
            connection, source.user, schemas=APPLICATION_SCHEMAS
        )
        if violations:
            raise RuntimeError(
                "backup requires complete row-security visibility; ask the deployment administrator "
                "to inspect/reapply the reviewed database access policy: " + "; ".join(violations)
            )
        transaction = connection.execute(
            "SELECT current_setting('transaction_isolation'), "
            "current_setting('transaction_read_only')"
        ).fetchone()
        if transaction != ("repeatable read", "on"):
            raise RuntimeError("backup transaction is not repeatable-read and read-only")
        snapshot_row = connection.execute("SELECT pg_export_snapshot()").fetchone()
        if snapshot_row is None:
            raise RuntimeError("PostgreSQL did not export a backup snapshot")
        snapshot, inventory = capture_database_snapshot(connection)
        try:
            with create_exclusive_archive(dump) as output:
                result = subprocess.run(
                    backup_command(pg_dump, snapshot_id=str(snapshot_row[0])),
                    check=False,
                    stdout=output,
                    stderr=subprocess.PIPE,
                    env=source.subprocess_environment(),
                )
                output.flush()
                os.fsync(output.fileno())
            if result.returncode != 0:
                detail = result.stderr.decode("utf-8", errors="replace").strip()
                raise RuntimeError(
                    "pg_dump failed during the exported-snapshot backup; the mode-0600 "
                    "partial archive was retained for explicit review/removal: " + detail[-2000:]
                )
        finally:
            connection.rollback()
    archive = _regular_file_bytes(dump, context="backup dump")
    _archive_toc_bytes(pg_dump.with_name("pg_restore"), archive)
    return snapshot, inventory, hashlib.sha256(archive).hexdigest()


def run_restore(
    *,
    pg_restore: Path,
    dump: Path,
    expected_archive_digest: str,
    target: PostgresConnectionSettings,
    expected_vector_version: str = "0.8.6",
) -> None:
    import subprocess

    import psycopg

    content = _regular_file_bytes(dump, context="backup dump")
    _require_hex(expected_archive_digest, context="expected backup archive digest")
    if hashlib.sha256(content).hexdigest() != expected_archive_digest:
        raise RuntimeError("backup archive digest changed before restore")
    _archive_toc_bytes(pg_restore, content)
    with psycopg.connect(**target.connect_keywords()) as connection:
        assert_fresh_restore_target(connection, expected_vector_version=expected_vector_version)
    result = subprocess.run(
        restore_command(pg_restore),
        input=content,
        check=False,
        capture_output=True,
        env=target.subprocess_environment(),
    )
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError("pg_restore failed while loading the fresh target: " + detail[-2000:])


def _main() -> int:
    raise SystemExit(
        "Use the documented disposable PostgreSQL rehearsal; this module intentionally has no "
        "production database target mode."
    )


if __name__ == "__main__":
    _main()
