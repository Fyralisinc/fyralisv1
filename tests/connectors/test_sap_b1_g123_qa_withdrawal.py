"""Operator withdrawal at durable custody must block cursor handoff and permit correction."""

import hashlib
from dataclasses import replace

import pytest

from fyralis.app import sap_b1_authority
from fyralis.connectors.runtime import AcquisitionStateConflict
from fyralis.connectors.sap_b1 import acquisition
from tests.connectors import test_sap_b1_acquisition_postgres as acquisition_tests

native = acquisition_tests.native
RAW = b'{"value":[{"ItemCode":"QA-WITHDRAWAL","ItemName":"Retain original bytes"}]}'


def test_operator_withdrawal_after_receipt_preserves_custody_and_corrected_zero_io(
    native, monkeypatch
):
    # Reuse infrastructure only; input, checkpoints and expected outcomes are independent.
    native.raw = RAW

    def decide(enabled):
        sap_b1_authority.set_sap_b1_collection_access_v1(
            native.connect,
            native.installation,
            resource="Items",
            enabled=enabled,
            operator_id="independent-qa",
            reason="Explicitly checked upstream permission decision",
            now=acquisition_tests.NOW,
        )

    def withdraw(stage):
        if stage == "receipt_persisted":
            decide(False)

    executor = replace(native.executor(), after_stage=withdraw)
    with pytest.raises(AcquisitionStateConflict):
        executor.process_one(resource_id="Items:live")
    assert native.cursor_version() == 0 and native.slot() == 1
    assert native.calls == ["credential", "provider"]
    assert native.objects.write_count == native.broker.publish_count == 1
    with native.connect() as connection:
        capture_id = connection.execute(
            "SELECT capture_id FROM connector_runtime.raw_capture_attempts "
            "WHERE connector_installation_id=%s",
            (native.installation.connector_installation_id,),
        ).fetchone()[0]
    before = native.state.capture_attempt(native.installation, capture_id)
    assert before.receipt is not None and before.status != "complete"
    assert before.receipt.object_receipt.content_digest == hashlib.sha256(RAW).hexdigest()
    assert before.receipt.object_receipt.content_length == len(RAW)

    def forbidden(*args, **kwargs):
        raise AssertionError("withdrawal recovery performed external I/O")

    class UnavailableReader:
        read = staticmethod(forbidden)

    monkeypatch.setattr(acquisition, "read_page", forbidden)
    monkeypatch.setattr(native.objects, "put_if_absent", forbidden)
    monkeypatch.setattr(native.broker, "publish_confirmed", forbidden)
    cold = replace(native.executor(), resolve_credential=forbidden, reader=UnavailableReader())
    with pytest.raises(AcquisitionStateConflict):
        cold.process_one(resource_id="Items:live")
    assert native.state.capture_attempt(native.installation, capture_id) == before
    decide(True)
    result = cold.process_one(resource_id="Items:live")
    assert result is not None and result.attempt.capture_id == capture_id
    assert result.attempt.status == "complete" and result.receipt == before.receipt
    assert result.cursor.cursor_version == 1 and result.cursor.cycle_complete
    assert native.slot() == 0
    assert native.calls == ["credential", "provider"]
    assert native.objects.write_count == native.broker.publish_count == 1
    assert cold.process_one(resource_id="Items:live") is None
