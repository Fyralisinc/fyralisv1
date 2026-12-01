import os
import shlex
import shutil
import subprocess
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

import psycopg
import pytest
from psycopg import Connection, sql
from psycopg.conninfo import make_conninfo

from fyralis.foundation import (
    AccessLabel,
    EvidenceId,
    HandleKind,
    ObjectId,
    RunHandle,
    TenantId,
)
from scripts.migrate import apply_migrations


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


def _is_live_model_executable(value, environment, cwd):
    if not isinstance(value, (str, bytes, os.PathLike)):
        return False
    value = os.fsdecode(value)
    path = os.pathsep.join(
        str(cwd / item) for item in environment.get("PATH", os.defpath).split(os.pathsep)
    )
    resolved = shutil.which(value, path=path) or value
    return any(
        Path(name.replace("\\", "/")).name.casefold() in {"codex", "codex.exe"}
        for name in (value, os.path.realpath(cwd / value), os.path.realpath(resolved))
    )


def _provider_free_popen(popen):
    def guarded(args, *positional, **kwargs):
        command = args
        environment = kwargs.get("env")
        if environment is None:
            environment = os.environ
        cwd = Path(kwargs.get("cwd") or Path.cwd())
        values = list(command) if isinstance(command, (tuple, list)) else [command]
        executable = kwargs.get("executable", positional[1] if len(positional) > 1 else None)
        candidates = [executable, *values[:1]]
        first = os.fsdecode(values[0]) if values else ""
        # Cover explicit shell/env wrappers too; arbitrary child programs are not a sandbox.
        if kwargs.get("shell") or Path(first).name in {"env", "sh", "bash", "zsh"}:
            for value in values:
                if isinstance(value, (str, bytes, os.PathLike)):
                    words = shlex.shlex(os.fsdecode(value), posix=True, punctuation_chars=True)
                    words.whitespace_split = True
                    candidates.extend(words)
        if any(_is_live_model_executable(value, environment, cwd) for value in candidates):
            raise AssertionError("provider-free tests cannot launch the live Codex CLI")
        return popen(command, *positional, **kwargs)

    return guarded


@pytest.fixture(autouse=True)
def forbid_live_model_processes(monkeypatch):
    """A forgotten fake fails before a provider process; tests may inject a launch spy."""

    def install(popen):
        guarded = _provider_free_popen(popen)
        monkeypatch.setattr(subprocess, "Popen", guarded)
        return guarded

    install(subprocess.Popen)
    return install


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


@contextmanager
def owned_postgres_database(request) -> Iterator[str]:
    database = f"fyralis_test_{uuid.uuid4().hex[:12]}"
    admin_dsn = os.environ.get("FYRALIS_TEST_ADMIN_DSN", "postgresql:///postgres")
    try:
        admin = psycopg.connect(admin_dsn, autocommit=True)
    except psycopg.OperationalError:
        if request.config.getoption("--allow-missing-postgres"):
            pytest.skip("PostgreSQL unavailable; explicitly allowed by developer")
        pytest.fail("PostgreSQL is required; configure FYRALIS_TEST_ADMIN_DSN", pytrace=False)
    with admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
        owned_oid = admin.execute(
            "SELECT oid FROM pg_database WHERE datname=%s", (database,)
        ).fetchone()[0]
    url = make_conninfo(admin_dsn, dbname=database)
    try:
        yield url
    finally:
        with psycopg.connect(admin_dsn, autocommit=True) as cleanup:
            current = cleanup.execute(
                "SELECT oid FROM pg_database WHERE datname=%s", (database,)
            ).fetchone()
            if current != (owned_oid,):
                raise RuntimeError(
                    "Owned test database identity changed; preserve it for inspection"
                )
            for _ in range(40):
                clients = cleanup.execute(
                    "SELECT count(*) FROM pg_stat_activity WHERE datid=%s", (owned_oid,)
                ).fetchone()[0]
                if not clients:
                    break
                time.sleep(0.05)
            if clients:
                raise RuntimeError(f"Owned test database {database}/{owned_oid} still has clients")
            cleanup.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(database)))
            assert (
                cleanup.execute(
                    "SELECT 1 FROM pg_database WHERE datname=%s", (database,)
                ).fetchone()
                is None
            )


@pytest.fixture
def empty_postgres_database_url(request) -> Iterator[str]:
    with owned_postgres_database(request) as url:
        yield url


@pytest.fixture
def postgres_database_url(empty_postgres_database_url: str) -> str:
    with psycopg.connect(empty_postgres_database_url) as connection:
        apply_migrations(connection)
    return empty_postgres_database_url


@pytest.fixture
def connection_factory(
    postgres_database_url: str,
) -> Callable[[], Connection[tuple[object, ...]]]:
    def connect() -> Connection[tuple[object, ...]]:
        return psycopg.connect(postgres_database_url)

    return connect
