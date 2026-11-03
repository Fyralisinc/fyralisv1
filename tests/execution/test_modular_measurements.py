"""Measurement oracle and native freeze/reopen custody; full app runs are separate proof."""

from datetime import timedelta
from types import SimpleNamespace

import pytest

from fyralis.connectors.operations.local_formats import XLSX, read_table, write_table
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock
from tests.support.modular_company_measurements import (
    _supplier_oracle,
    freeze_supplier_evaluation,
)
from tests.tools.test_dispatch import NOW, P


def test_supplier_measurement_reads_whole_xlsx_and_independent_overdue_only_policy():
    orders = [
        {
            "order_id": "PO700",
            "line_id": "1",
            "ordered_quantity": "60",
            "due_at": (NOW + timedelta(days=1)).isoformat(),
            "unit": "units",
        }
    ]
    receipts = [
        {
            "order_id": "PO700",
            "line_id": "1",
            "receipt_id": "R1",
            "received_quantity": "40",
            "unit": "units",
        }
    ]
    row = {
        "order_id": "PO700",
        "line_id": "1",
        "ordered": "60",
        "received": "40",
        "outstanding": "20",
        "unit": "units",
        "status": "pending",
        "exception": False,
    }

    def checked(rows):
        actual = read_table(write_table(rows, XLSX), XLSX, "Results")
        return _supplier_oracle("PO700", orders, receipts, actual, NOW.isoformat())

    assert checked([row])
    assert not checked([{**row, "exception": True}])  # The original broad exception rule.
    assert not checked([{**row, "received": "0"}])
    assert not checked([{**row, "unit": "kg"}])
    assert not checked([row, row])  # Extra rows are not silently ignored.
    assert not checked([{**row, "exception": "1"}])
    with pytest.raises(ValueError, match="exact order, line and unit"):
        _supplier_oracle(
            "PO700",
            orders,
            [*receipts, {**receipts[0], "receipt_id": "R2", "order_id": "PO999"}],
            [row],
            NOW.isoformat(),
        )
    with pytest.raises(ValueError, match="unique identities"):
        _supplier_oracle("PO700", orders, receipts * 2, [row], NOW.isoformat())
    orders[0]["order_id"] = receipts[0]["order_id"] = "PO800"
    orders[0]["due_at"] = (NOW - timedelta(days=1)).isoformat()
    assert _supplier_oracle(
        "PO800",
        orders,
        receipts,
        [{**row, "order_id": "PO800", "status": "overdue", "exception": True}],
        NOW.isoformat(),
    )


def test_supplier_manifest_native_reopen_preserves_original_clock_and_sequence(connection_factory):
    clock = FrozenClock(NOW)
    ledger = EvidenceLedger(connection_factory, clock=clock)
    host = SimpleNamespace(clock=clock, evidence=ledger)
    seed = SimpleNamespace(
        records=(SimpleNamespace(capability_id="supplier-native"),), demonstrations=("native-demo",)
    )
    with pytest.raises(ValueError, match="original frozen"):
        freeze_supplier_evaluation(host, P, seeded=seed, reopen=True)
    manifest, original = freeze_supplier_evaluation(host, P, seeded=seed)
    clock._instant = NOW + timedelta(minutes=10)

    class ReadOnlyLedger:
        head = ledger.head
        get = ledger.get

        def append(self, *args, **kwargs):
            raise AssertionError("Reopen must not append native Evidence")

        def register_source(self, *args, **kwargs):
            raise AssertionError("Reopen must not re-register a source")

    reopened = SimpleNamespace(clock=clock, evidence=ReadOnlyLedger())
    actual, evidence = freeze_supplier_evaluation(reopened, P, seeded=seed, reopen=True)
    assert actual == manifest
    assert actual.frozen_at == NOW
    assert evidence.evidence_id == original.evidence_id
    assert evidence.evidence_sequence == original.evidence_sequence
    assert evidence.recorded_at == original.recorded_at == NOW
