"""Tester3 literal native reliability checks; execution requires the frozen MAIN gate.

Hashes below are independently specified canonical JSON bytes, never runtime output.
The raw ledger SELECT is read-only and scoped to one fabricated exact capture identity.
"""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from fyralis.connectors import SapB1CoverageControlV1, SapB1CoverageVerifierV1
from fyralis.connectors.runtime import AcquisitionStateConflict
from fyralis.connectors.sap_b1.acquisition import sap_b1_authority_digest
from tests.connectors.test_sap_b1_acquisition_postgres import NOW, Native

pytest_plugins = ["tests.connectors.test_sap_b1_acquisition_postgres"]
pytestmark = pytest.mark.postgres

COMPLETE = (
    b'{"value":[{"ItemCode":"REL-A","ItemName":"Alpha"},{"ItemCode":"REL-B","ItemName":"Beta"}]}'
)
SUCCESSOR = b'{"value":[{"ItemCode":"REL-A","ItemName":"Alpha"},{"ItemCode":"REL-B","ItemName":"Successor"}]}'
PAGE_ONE = b'{"value":[{"ItemCode":"REL-A","ItemName":"Alpha"}],"odata.nextLink":"Items?$orderby=ItemCode&$skip=1"}'
PAGE_TWO = b'{"value":[{"ItemCode":"REL-B","ItemName":"Beta"}]}'
MEMBERS = (
    ("REL-A", "94088c5c9a0245f9ea36bc85e3100ab4c02b87caa458a887b90885417a19c55f"),
    ("REL-B", "21288c0c545396dafd14092ee97755b70e632d5c1f82d5141ac8fda521cbe844"),
)
SUCCESSOR_MEMBERS = (
    MEMBERS[0],
    ("REL-B", "b4fa51e702917f3461ac7f8aae3f88e3b02d2f5087d268ce1cb6f57970b7a006"),
)


def declared(native: Native, members=MEMBERS, start=0, reference="tester3-original"):
    return SapB1CoverageControlV1(
        installation=native.installation,
        resource=native.resource,
        expected_scan_start_cursor_version=start,
        cutoff=datetime(2026, 12, 5, tzinfo=UTC),
        stable_extract_window="tester3-frozen-extract",
        control_reference=reference,
        expected_members=members,
    )


def retained_capture(native: Native, installation, capture_id: str):
    with native.connect() as connection:
        row = connection.execute(
            "SELECT to_jsonb(capture) FROM connector_runtime.raw_capture_attempts AS capture "
            "WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s "
            "AND installation_generation=%s AND capture_id=%s",
            (
                installation.tenant_id,
                installation.source_instance_id,
                installation.connector_installation_id,
                installation.installation_generation,
                capture_id,
            ),
        ).fetchone()
    assert row is not None
    return row[0]


def test_approved_config_and_credential_successor_requires_new_literal_controls(native: Native):
    native.raw = COMPLETE
    original = native.executor()
    old_installation = native.installation
    old_control = declared(native)
    first = original.process_one(resource_id=native.resource.resource_id)
    assert first is not None and first.receipt is not None
    assert SapB1CoverageVerifierV1((original,)).verify((old_control,)).verified_collection_eligible
    old_command = native.state.capture_command(old_installation, first.attempt.capture_id)
    old_row = retained_capture(native, old_installation, first.attempt.capture_id)
    old_messages = native.broker.messages
    old_key = first.receipt.object_receipt.object_key
    assert old_command.captured_at == NOW and native.objects.read(old_key) == COMPLETE

    # Explicitly approve a different endpoint/company/credential under a successor.
    config = native.config.model_copy(
        update={
            "service_root": "https://successor.invalid/proxy/b1s/v1",
            "company_db": "FIXTURE_BETA",
            "credential_ref": "secret://tester3-successor",
        }
    )
    changed = old_installation.model_copy(
        update={
            "authority_digest": sap_b1_authority_digest(config),
            "credential_reference": config.credential_ref,
        }
    )
    with pytest.raises(AcquisitionStateConflict, match="without a new generation"):
        native.state.register_installation(changed, now=NOW)
    native.installation = changed.model_copy(update={"installation_generation": 2})
    native.resource = native.resource.model_copy(update={"installation_generation": 2})
    native.config = config
    native.state.register_installation(native.installation, now=NOW)
    native.state.register_resource(native.resource, now=NOW)
    corrected = native.executor()
    verifier = SapB1CoverageVerifierV1((corrected,))
    before = tuple(native.calls)
    with pytest.raises(AcquisitionStateConflict):
        original.process_one(resource_id=native.resource.resource_id)
    with pytest.raises(AcquisitionStateConflict):
        SapB1CoverageVerifierV1((original,)).verify((old_control,))
    with pytest.raises(AcquisitionStateConflict, match="control binding differs"):
        verifier.verify((old_control,))
    assert verifier.verify(()).state == "incomplete"
    assert tuple(native.calls) == before == ("credential", "provider")

    native.raw = SUCCESSOR
    second = corrected.process_one(resource_id=native.resource.resource_id)
    assert second is not None and second.attempt.capture_id != first.attempt.capture_id
    # Merely rebinding the old membership cannot silently bridge the changed source.
    rebound = replace(old_control, installation=native.installation, resource=native.resource)
    refused = verifier.verify((rebound,))
    assert refused.state == "unreconciled" and not refused.verified_collection_eligible
    assert refused.resources[0].reason == "membership_or_content_differs"
    accepted = verifier.verify(
        (declared(native, SUCCESSOR_MEMBERS, reference="tester3-approved-successor"),)
    )
    assert accepted.verified_collection_eligible
    assert accepted.resources[0].scan_start_cursor_version == 0
    assert accepted.resources[0].scan_end_cursor_version == 1
    assert retained_capture(native, old_installation, first.attempt.capture_id) == old_row
    assert native.objects.read(old_key) == COMPLETE
    assert native.broker.messages[:1] == old_messages
    assert native.calls == ["credential", "provider"] * 2
    assert native.objects.write_count == native.broker.publish_count == 2


def test_multi_page_clock_regression_needs_explicit_corrected_scan(native: Native):
    time = {"now": NOW + timedelta(seconds=2)}
    executor = replace(native.executor(), clock=lambda: time["now"])
    native.raw = PAGE_ONE
    first = executor.process_one(resource_id=native.resource.resource_id)
    assert first is not None and not first.cursor.cycle_complete
    verifier = SapB1CoverageVerifierV1((executor,))
    old_control = declared(native)
    assert verifier.verify((old_control,)).state == "incomplete"

    # Acquire the next lease normally, then regress the actual clock during that page.
    time["now"] = NOW + timedelta(seconds=3)

    def regress_after_lease(stage: str):
        if stage == "leased":
            time["now"] = NOW + timedelta(seconds=1)

    executor.after_stage = regress_after_lease
    native.raw = PAGE_TWO
    second = executor.process_one(resource_id=native.resource.resource_id)
    assert second is not None and second.cursor.cycle_complete
    old_attempts = native.state.completed_cycle_attempts(native.installation, native.resource)
    assert [
        native.state.capture_command(native.installation, row.capture_id).captured_at
        for row in old_attempts
    ] == [NOW + timedelta(seconds=2), NOW + timedelta(seconds=1)]
    old_rows = [
        retained_capture(native, native.installation, row.capture_id) for row in old_attempts
    ]
    rejected = verifier.verify((old_control,))
    assert rejected.state == "unreconciled" and not rejected.verified_collection_eligible
    assert rejected.resources[0].reason == "observation_time_regressed"
    calls = tuple(native.calls)
    assert executor.process_one(resource_id=native.resource.resource_id) is None
    assert tuple(native.calls) == calls  # A verifier/read/idle call cannot repair history.

    executor.after_stage = lambda _: None
    time["now"] = NOW + timedelta(seconds=4)
    native.raw = PAGE_ONE
    executor.process_one(resource_id=native.resource.resource_id, start_new_cycle=True)
    assert verifier.verify((declared(native, start=2),)).state == "incomplete"
    time["now"] = NOW + timedelta(seconds=5)
    native.raw = PAGE_TWO
    executor.process_one(resource_id=native.resource.resource_id)
    assert verifier.verify((old_control,)).resources[0].reason == "scan_start_differs"
    accepted = verifier.verify((declared(native, start=2, reference="tester3-corrected-clock"),))
    assert accepted.verified_collection_eligible
    row = accepted.resources[0]
    assert (row.page_count, row.member_count) == (2, 2)
    assert (row.scan_start_cursor_version, row.scan_end_cursor_version) == (2, 4)
    assert (row.observed_from, row.observed_through) == (
        NOW + timedelta(seconds=4),
        NOW + timedelta(seconds=5),
    )
    assert [
        retained_capture(native, native.installation, row.capture_id) for row in old_attempts
    ] == old_rows
    assert native.objects.read(first.receipt.object_receipt.object_key) == PAGE_ONE
    assert native.objects.read(second.receipt.object_receipt.object_key) == PAGE_TWO
    assert native.calls == ["credential", "provider"] * 4
    assert native.objects.write_count == native.broker.publish_count == 4
