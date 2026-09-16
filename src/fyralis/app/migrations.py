from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from importlib.resources import files
from importlib.resources.abc import Traversable
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any, Literal, cast

if TYPE_CHECKING:
    from psycopg import Connection

_MANIFEST_NAME = "manifest.json"
_MIGRATION_DIGEST_DOMAIN = b"fyralis-migration-set-v1\x00"
_HEX_32 = re.compile(r"[a-f0-9]{32}")
_HEX_64 = re.compile(r"[a-f0-9]{64}")


@dataclass(frozen=True)
class MigrationComponent:
    name: str
    migrations: tuple[str, ...]


@dataclass(frozen=True)
class MigrationBundle:
    root: Traversable
    components: tuple[MigrationComponent, ...]
    file_digests: dict[str, str]
    migration_set_digest: str
    origin: Literal["explicit", "package", "source-tree"]

    @property
    def migration_paths(self) -> tuple[str, ...]:
        return tuple(path for component in self.components for path in component.migrations)

    @property
    def migration_count(self) -> int:
        return len(self.migration_paths)


def _default_root() -> tuple[Traversable, Literal["package", "source-tree"]]:
    packaged = files("fyralis").joinpath("migrations")
    if packaged.joinpath(_MANIFEST_NAME).is_file():
        return packaged, "package"

    source_tree = Path(__file__).resolve().parents[3] / "migrations"
    if source_tree.joinpath(_MANIFEST_NAME).is_file():
        return source_tree, "source-tree"
    raise RuntimeError("the Fyralis migration bundle is not installed")


def _strict_object(value: object, *, context: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{context} must be an object")
    return cast(dict[str, Any], value)


def _read_bytes(root: Traversable, relative: str) -> bytes:
    path = root.joinpath(*PurePosixPath(relative).parts)
    if not path.is_file():
        raise ValueError(f"missing migration bundle file: {relative}")
    return path.read_bytes()


def _validate_migration_path(component: str, relative: object) -> str:
    if not isinstance(relative, str) or not relative:
        raise ValueError("migration path must be a non-empty string")
    path = PurePosixPath(relative)
    if path.is_absolute() or ".." in path.parts or "." in path.parts:
        raise ValueError(f"unsafe migration path: {relative}")
    if path.suffix != ".sql" or not path.parts or path.parts[0] != component:
        raise ValueError(f"migration path is outside component {component}: {relative}")
    return relative


def _all_sql_files(root: Traversable, prefix: str = "") -> set[str]:
    found: set[str] = set()
    for child in root.iterdir():
        relative = f"{prefix}/{child.name}" if prefix else child.name
        if child.is_dir():
            found.update(_all_sql_files(child, relative))
        elif child.is_file() and child.name.endswith(".sql"):
            found.add(relative)
    return found


def load_migration_bundle(root: Traversable | None = None) -> MigrationBundle:
    origin: Literal["explicit", "package", "source-tree"]
    if root is None:
        selected_root, origin = _default_root()
    else:
        selected_root, origin = root, "explicit"

    manifest_bytes = _read_bytes(selected_root, _MANIFEST_NAME)
    try:
        manifest = _strict_object(json.loads(manifest_bytes.decode("utf-8")), context="manifest")
    except UnicodeDecodeError as error:
        raise ValueError("migration manifest must be UTF-8") from error
    except json.JSONDecodeError as error:
        raise ValueError("migration manifest must be valid JSON") from error
    if set(manifest) != {"components"}:
        raise ValueError("migration manifest fields must be exactly: components")
    raw_components = manifest["components"]
    if not isinstance(raw_components, list) or not raw_components:
        raise ValueError("migration manifest components must be a non-empty array")

    components: list[MigrationComponent] = []
    component_names: set[str] = set()
    migration_paths: set[str] = set()
    for index, raw_component in enumerate(raw_components):
        component = _strict_object(raw_component, context=f"component {index}")
        if set(component) != {"name", "migrations"}:
            raise ValueError("component fields must be exactly: name, migrations")
        name = component["name"]
        raw_migrations = component["migrations"]
        if not isinstance(name, str) or not name or name in component_names:
            raise ValueError("component names must be unique non-empty strings")
        if not isinstance(raw_migrations, list) or not raw_migrations:
            raise ValueError(f"component {name} must list migrations")
        migrations = tuple(_validate_migration_path(name, item) for item in raw_migrations)
        if len(set(migrations)) != len(migrations) or migration_paths.intersection(migrations):
            raise ValueError("migration paths must be globally unique")
        component_names.add(name)
        migration_paths.update(migrations)
        components.append(MigrationComponent(name=name, migrations=migrations))

    actual_sql = _all_sql_files(selected_root)
    if actual_sql != migration_paths:
        missing = sorted(migration_paths - actual_sql)
        extra = sorted(actual_sql - migration_paths)
        raise ValueError(f"migration manifest inventory mismatch: missing={missing}, extra={extra}")

    ordered_paths = (_MANIFEST_NAME, *(path for item in components for path in item.migrations))
    raw_files = {path: _read_bytes(selected_root, path) for path in ordered_paths}
    file_digests = {
        path: hashlib.sha256(content).hexdigest() for path, content in raw_files.items()
    }
    aggregate = hashlib.sha256(_MIGRATION_DIGEST_DOMAIN)
    for path in sorted(file_digests):
        aggregate.update(path.encode("utf-8"))
        aggregate.update(b"\x00")
        aggregate.update(file_digests[path].encode("ascii"))
        aggregate.update(b"\n")

    return MigrationBundle(
        root=selected_root,
        components=tuple(components),
        file_digests=file_digests,
        migration_set_digest=aggregate.hexdigest(),
        origin=origin,
    )


def migration_inspection(bundle: MigrationBundle | None = None) -> dict[str, object]:
    selected = bundle or load_migration_bundle()
    return {
        "schema_version": "fyralis-migration-inspection-v1",
        "origin": selected.origin,
        "migration_count": selected.migration_count,
        "migration_set_digest": selected.migration_set_digest,
        "components": [
            {"name": component.name, "migrations": list(component.migrations)}
            for component in selected.components
        ],
        "file_digests": dict(sorted(selected.file_digests.items())),
    }


def assert_expected_migration_set_digest(
    expected: str,
    *,
    bundle: MigrationBundle | None = None,
) -> str:
    """Fail before database I/O when an invocation targets other migration bytes."""

    if _HEX_64.fullmatch(expected) is None:
        raise ValueError(
            "expected migration-set digest must be 64 lowercase hexadecimal characters"
        )
    actual = (bundle or load_migration_bundle()).migration_set_digest
    if expected != actual:
        raise RuntimeError("expected migration-set digest does not match the installed bundle")
    return actual


def assert_migration_attempt_id(attempt_id: str) -> str:
    """Validate the audit identity required by the deployment migration command."""

    if _HEX_32.fullmatch(attempt_id) is None:
        raise ValueError("migration attempt ID must be 32 lowercase hexadecimal characters")
    return attempt_id


def apply_migrations(
    connection: Connection[tuple[object, ...]], bundle: MigrationBundle | None = None
) -> None:
    selected = bundle or load_migration_bundle()
    with connection.transaction(), connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtext('fyralis-migrations-v1'))")
        cursor.execute("CREATE SCHEMA IF NOT EXISTS fyralis_migrations")
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS fyralis_migrations.applied_migrations (
                component text NOT NULL,
                migration_id text NOT NULL,
                checksum text NOT NULL,
                applied_at timestamptz NOT NULL DEFAULT now(),
                PRIMARY KEY (component, migration_id)
            )
            """
        )
        cursor.execute(
            """
            SELECT component, migration_id, checksum
            FROM fyralis_migrations.applied_migrations
            ORDER BY component, migration_id
            """
        )
        applied_rows = cursor.fetchall()
        expected_order = [
            (component.name, relative)
            for component in selected.components
            for relative in component.migrations
        ]
        expected_checksums = {
            (component, migration): selected.file_digests[migration]
            for component, migration in expected_order
        }
        applied_checksums = {
            (str(component), str(migration)): str(checksum)
            for component, migration, checksum in applied_rows
        }
        if len(applied_checksums) != len(applied_rows):
            raise RuntimeError("database migration history contains duplicate identities")
        unknown = sorted(set(applied_checksums) - set(expected_checksums))
        if unknown:
            raise RuntimeError(f"database contains unknown applied migrations: {unknown}")
        changed = sorted(
            identity
            for identity, checksum in applied_checksums.items()
            if expected_checksums[identity] != checksum
        )
        if changed:
            raise RuntimeError(f"database contains changed applied migrations: {changed}")
        for component in selected.components:
            expected_component = [(component.name, migration) for migration in component.migrations]
            applied_component = {
                identity for identity in applied_checksums if identity[0] == component.name
            }
            # The source branch shipped these components before the independent identity
            # hold and inquiry repair existed. Accept that known history as well as the
            # current order; unknown migrations, changed checksums and other gaps still fail.
            branch_gap = {
                "evidence": "evidence/008_identity_route_hold.sql",
                "semantic_runs": "semantic_runs/034_learning_inquiry_basis_repair.sql",
            }.get(component.name)
            source_order = [item for item in expected_component if item[1] != branch_gap]
            is_current_prefix = applied_component == set(
                expected_component[: len(applied_component)]
            )
            is_source_prefix = branch_gap is not None and applied_component == set(
                source_order[: len(applied_component)]
            )
            if not is_current_prefix and not is_source_prefix:
                raise RuntimeError(
                    f"database applied migrations are not an artifact-order prefix: "
                    f"{component.name}"
                )
        for component in selected.components:
            for relative in component.migrations:
                raw_sql = _read_bytes(selected.root, relative)
                actual_checksum = hashlib.sha256(raw_sql).hexdigest()
                if actual_checksum != selected.file_digests[relative]:
                    raise RuntimeError(f"migration changed after bundle validation: {relative}")
                try:
                    sql = raw_sql.decode("utf-8")
                except UnicodeDecodeError as error:
                    raise ValueError(f"migration must be UTF-8: {relative}") from error
                checksum = selected.file_digests[relative]
                cursor.execute(
                    """
                    SELECT checksum FROM fyralis_migrations.applied_migrations
                    WHERE component = %s AND migration_id = %s
                    """,
                    (component.name, relative),
                )
                row = cursor.fetchone()
                if row is not None:
                    if row[0] != checksum:
                        raise RuntimeError(f"applied migration changed: {relative}")
                    continue
                cursor.execute(sql)
                cursor.execute(
                    """
                    INSERT INTO fyralis_migrations.applied_migrations
                        (component, migration_id, checksum)
                    VALUES (%s, %s, %s)
                    """,
                    (component.name, relative, checksum),
                )
