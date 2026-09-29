import os
import subprocess
import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path

import psycopg
import pytest
from psycopg import Connection, sql
from psycopg.conninfo import make_conninfo

from fyralis.app.migrations import apply_migrations as apply_migration_bundle
from fyralis.app.migrations import load_migration_bundle
from fyralis.foundation import (
    AccessLabel,
    EvidenceId,
    HandleKind,
    ObjectId,
    RunHandle,
    TenantId,
)
from scripts import migrate

_STANDARD_MIGRATIONS = migrate.MIGRATIONS


def pytest_addoption(parser):
    parser.addoption(
        "--historical", action="store_true", help="collect retained evaluation tooling"
    )
    parser.addoption(
        "--allow-missing-postgres",
        action="store_true",
        help="developer-only: skip DB checks when PostgreSQL is unavailable",
    )


def pytest_ignore_collect(collection_path, config):
    return (
        not config.getoption("--historical")
        and collection_path.name in {"evaluation", "historical", "scripts"}
        and collection_path.parent.name == "tests"
    )


def pytest_collection_modifyitems(items):
    for item in items:
        if "postgres_database_url" in item.fixturenames:
            item.add_marker(pytest.mark.postgres)


@pytest.fixture(autouse=True)
def forbid_live_model_processes(monkeypatch):
    """A forgotten fake must fail cheaply instead of spending a provider call."""
    popen = subprocess.Popen

    def guarded(command, *args, **kwargs):
        executable = command[0] if isinstance(command, (tuple, list)) else command
        if isinstance(executable, (str, os.PathLike)) and Path(executable).name in {
            "codex",
            "codex.exe",
        }:
            raise AssertionError("provider-free tests cannot launch the live Codex CLI")
        return popen(command, *args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", guarded)


@pytest.fixture
def tenant() -> TenantId:
    return TenantId("tenant-a")


@pytest.fixture
def instant() -> datetime:
    return datetime(2026, 8, 9, 12, 0, tzinfo=UTC)


def evidence_handle(token: str) -> RunHandle:
    return RunHandle(kind=HandleKind.EVIDENCE, token=token)


def object_handle(token: str) -> RunHandle:
    return RunHandle(kind=HandleKind.OBJECT, token=token)


def proposition_handle(token: str) -> RunHandle:
    return RunHandle(kind=HandleKind.PROPOSITION, token=token)


@pytest.fixture
def open_access(tenant: TenantId) -> AccessLabel:
    return AccessLabel(tenant_id=tenant)


@pytest.fixture
def evidence_id() -> EvidenceId:
    return EvidenceId("e-1")


@pytest.fixture
def object_id() -> ObjectId:
    return ObjectId("o-atlas")


@pytest.fixture(scope="session")
def postgres_template_database(request) -> Iterator[tuple[str, str]]:
    """Migrate once; every test still receives an independent disposable database."""
    database = f"fyralis_test_schema_{uuid.uuid4().hex[:12]}"
    admin_dsn = os.environ.get("FYRALIS_TEST_ADMIN_DSN", "postgresql:///postgres")
    try:
        admin = psycopg.connect(admin_dsn, autocommit=True)
    except psycopg.OperationalError:
        if request.config.getoption("--allow-missing-postgres"):
            pytest.skip("PostgreSQL unavailable; explicitly allowed by developer")
        pytest.fail("PostgreSQL is required; configure FYRALIS_TEST_ADMIN_DSN", pytrace=False)
    with admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    try:
        with psycopg.connect(make_conninfo(admin_dsn, dbname=database)) as connection:
            apply_migration_bundle(connection, load_migration_bundle(_STANDARD_MIGRATIONS))
        yield admin_dsn, database
    finally:
        with psycopg.connect(admin_dsn, autocommit=True) as cleanup:
            cleanup.execute(
                sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database))
            )


@pytest.fixture
def postgres_database_url(postgres_template_database) -> Iterator[str]:
    admin_dsn, template = postgres_template_database
    custom_migrations = migrate.MIGRATIONS != _STANDARD_MIGRATIONS
    if custom_migrations:
        template = "template0"
    database = f"fyralis_test_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(admin_dsn, autocommit=True) as admin:
        admin.execute(
            sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(
                sql.Identifier(database), sql.Identifier(template)
            )
        )
    try:
        if custom_migrations:
            with psycopg.connect(make_conninfo(admin_dsn, dbname=database)) as connection:
                migrate.apply_migrations(connection)
        yield make_conninfo(admin_dsn, dbname=database)
    finally:
        with psycopg.connect(admin_dsn, autocommit=True) as cleanup:
            cleanup.execute(
                sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database))
            )


@pytest.fixture
def connection_factory(
    postgres_database_url: str,
) -> Callable[[], Connection[tuple[object, ...]]]:
    def connect() -> Connection[tuple[object, ...]]:
        return psycopg.connect(postgres_database_url)

    return connect
