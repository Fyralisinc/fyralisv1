import time
import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime

import psycopg
import pytest
from psycopg import Connection, sql

from fyralis.foundation import (
    AccessLabel,
    EvidenceId,
    HandleKind,
    ObjectId,
    RunHandle,
    TenantId,
)
from scripts.migrate import apply_migrations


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


@pytest.fixture
def postgres_database_url() -> Iterator[str]:
    database = f"fyralis_test_{uuid.uuid4().hex[:12]}"
    try:
        admin = psycopg.connect("postgresql:///postgres", autocommit=True)
    except psycopg.OperationalError:
        pytest.skip("local PostgreSQL is not available")
    with admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    url = f"postgresql:///{database}"
    try:
        with psycopg.connect(url) as connection:
            apply_migrations(connection)
        yield url
    finally:
        with psycopg.connect("postgresql:///postgres", autocommit=True) as cleanup:
            for attempt in range(200):
                try:
                    cleanup.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(database)))
                except psycopg.errors.ObjectInUse:
                    if attempt == 199:
                        cleanup.execute(
                            sql.SQL("DROP DATABASE {} WITH (FORCE)").format(
                                sql.Identifier(database)
                            )
                        )
                        break
                    time.sleep(0.01)
                else:
                    break


@pytest.fixture
def connection_factory(
    postgres_database_url: str,
) -> Callable[[], Connection[tuple[object, ...]]]:
    def connect() -> Connection[tuple[object, ...]]:
        return psycopg.connect(postgres_database_url)

    return connect
