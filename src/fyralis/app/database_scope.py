"""Application transaction scope for publication and shared-worker ownership.

Stores still own their SQL and use their existing connection context managers. During
publication those contexts borrow one connection and use savepoints; none can commit
or close the outer transaction. Outside publication they remain independent.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import timedelta
from typing import Any, cast

from psycopg import Connection

from fyralis.foundation import Clock, SystemClock
from fyralis.semantic_loop import SemanticRunLeaseLost


class RuntimeDatabaseScope:
    def __init__(self, connect: Callable[[], Connection[Any]], clock: Clock | None = None) -> None:
        self._connect = connect
        self._clock = clock or SystemClock()
        self._connection: ContextVar[Connection[Any] | None] = ContextVar(
            "publication_connection", default=None
        )
        self._owner: ContextVar[tuple[str, str] | None] = ContextVar(
            "shared_worker_owner", default=None
        )

    def connect(self) -> Connection[Any]:
        # Existing store factories declare Connection, but consume its context-manager
        # interface. Yield the real psycopg connection, never a proxy for SQL operations.
        return cast(Connection[Any], self._borrow())

    @property
    def in_publication(self) -> bool:
        return self._connection.get() is not None

    @property
    def publication_token(self) -> object | None:
        """Identity of the current transaction; never persisted or sent to a model."""
        return self._connection.get()

    @contextmanager
    def _borrow(self) -> Iterator[Connection[Any]]:
        existing = self._connection.get()
        if existing is not None:
            with existing.transaction():
                yield existing
            return
        with self._ownership_lock(), self._connect() as connection:
            yield connection

    @contextmanager
    def _ownership_lock(self) -> Iterator[None]:
        if self._owner.get() is None:
            yield
            return
        # Use a separate lock connection: retrieval chooses READ ONLY/REPEATABLE
        # READ before its first query. The ownership lock spans its entire store
        # operation without changing that operation's isolation contract.
        with self._connect() as connection:
            self._check_owner(connection)
            yield

    def _check_owner(self, connection: Connection[Any]) -> None:
        owner = self._owner.get()
        if owner is None:
            return
        row = connection.execute(
            "SELECT lease_owner FROM workflow_assimilation.tenant_leases "
            "WHERE tenant_id=%s AND lease_owner=%s AND lease_until>%s "
            "FOR SHARE",
            (*owner, self._clock.now()),
        ).fetchone()
        if row is None:
            raise SemanticRunLeaseLost("shared worker ownership expired or changed")

    def renew_owned(self, duration: timedelta) -> None:
        """Extend the current owner after an external wait if it was not replaced."""
        owner = self._owner.get()
        if owner is None:
            raise RuntimeError("shared worker ownership is not active")
        if duration <= timedelta(0):
            raise ValueError("shared worker lease duration must be positive")
        with self._connect() as connection:
            row = connection.execute(
                "UPDATE workflow_assimilation.tenant_leases "
                "SET lease_until=%s WHERE tenant_id=%s AND lease_owner=%s "
                "RETURNING lease_owner",
                (self._clock.now() + duration, *owner),
            ).fetchone()
        if row is None:
            raise SemanticRunLeaseLost("shared worker ownership expired or changed")

    @contextmanager
    def owned(self, tenant: str, owner: str) -> Iterator[None]:
        token = self._owner.set((tenant, owner))
        try:
            yield
        finally:
            self._owner.reset(token)

    @contextmanager
    def publication(self, *, repeatable_read: bool = False) -> Iterator[None]:
        existing = self._connection.get()
        if existing is not None:
            # A caller may own the batch publication while the semantic kernel
            # retains its local savepoint. The outer caller alone commits.
            with existing.transaction():
                yield
            return
        with self._ownership_lock(), self._connect() as connection, connection.transaction():
            if repeatable_read:
                connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            token = self._connection.set(connection)
            try:
                yield
            finally:
                self._connection.reset(token)
