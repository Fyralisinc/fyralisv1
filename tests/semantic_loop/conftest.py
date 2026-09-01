from collections.abc import Callable
from datetime import datetime

import pytest
from psycopg import Connection

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock
from fyralis.memory import MemoryLedger
from fyralis.objects import ObjectRegistry


@pytest.fixture
def evidence_ledger(
    connection_factory: Callable[[], Connection[tuple[object, ...]]], instant: datetime
) -> EvidenceLedger:
    return EvidenceLedger(connection_factory, clock=FrozenClock(instant))


@pytest.fixture
def object_registry(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    evidence_ledger: EvidenceLedger,
    instant: datetime,
) -> ObjectRegistry:
    return ObjectRegistry(connection_factory, evidence_ledger, clock=FrozenClock(instant))


@pytest.fixture
def memory_ledger(
    connection_factory: Callable[[], Connection[tuple[object, ...]]], instant: datetime
) -> MemoryLedger:
    return MemoryLedger(connection_factory, clock=FrozenClock(instant))
