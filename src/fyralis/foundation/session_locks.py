"""PostgreSQL single-flight locks for work that spans database transactions."""

from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager, nullcontext
from contextvars import ContextVar
from typing import Any

from psycopg import Connection


class PostgresSessionLocks:
    def __init__(self, connect: Callable[[], AbstractContextManager[Connection[Any]]]) -> None:
        self._connect = connect
        self._held: ContextVar[tuple[Connection[Any], frozenset[str]] | None] = ContextVar(
            "postgres_session_locks", default=None
        )

    @contextmanager
    def try_lock(self, key: str) -> Iterator[bool]:
        held = self._held.get()
        keys = frozenset() if held is None else held[1]
        if key in keys:
            yield False
            return
        with (self._connect() if held is None else nullcontext(held[0])) as connection:
            try:
                with connection.transaction():
                    row = connection.execute(
                        "SELECT pg_try_advisory_lock(hashtextextended(%s,0))", (key,)
                    ).fetchone()
            except BaseException:
                connection.close()
                raise
            if row is None or not row[0]:
                yield False
                return
            token = self._held.set((connection, keys | {key}))
            try:
                yield True
            finally:
                self._held.reset(token)
                try:
                    with connection.transaction():
                        connection.execute(
                            "SELECT pg_advisory_unlock(hashtextextended(%s,0))", (key,)
                        )
                except BaseException:
                    connection.close()
                    raise
