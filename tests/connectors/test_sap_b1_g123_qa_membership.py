"""Explicit missing/extra offset-page members must not become verified coverage."""

from dataclasses import replace
from datetime import UTC, datetime

import pytest

from fyralis.connectors import SapB1CoverageControlV1, SapB1CoverageVerifierV1
from tests.connectors.test_sap_b1_acquisition_postgres import Native

pytest_plugins = ["tests.connectors.test_sap_b1_acquisition_postgres"]
pytestmark = pytest.mark.postgres

FIRST = b'{"value":[{"ItemCode":"QA-A","ItemName":"Alpha"}],"odata.nextLink":"Items?$orderby=ItemCode&$skip=1"}'
LAST = b'{"value":[{"ItemCode":"QA-B","ItemName":"Beta"}]}'
EXTRA = b'{"value":[{"ItemCode":"QA-B","ItemName":"Beta"},{"ItemCode":"QA-C","ItemName":"Extra"}]}'
MEMBERS = (
    ("QA-A", "d95ef4ca5a581b4a01af228f8c91309831ed76525a02cb9eb7aac4d676468224"),
    ("QA-B", "c9cb29ef48525bdb3255902d537b1b1c2333d5a20ce87b2a9ec536c9b0ecc841"),
)


@pytest.mark.parametrize("fault", ["missing", "extra"])
def test_offset_membership_change_requires_explicit_corrected_scan(native: Native, fault):
    executor = native.executor()
    native.raw = FIRST
    first = executor.process_one(resource_id=native.resource.resource_id)
    assert first is not None and not first.cursor.cycle_complete
    native.raw = b'{"value":[]}' if fault == "missing" else EXTRA
    second = executor.process_one(resource_id=native.resource.resource_id)
    assert second is not None and second.cursor.cycle_complete
    control = SapB1CoverageControlV1(
        native.installation,
        native.resource,
        0,
        datetime(2026, 12, 5, tzinfo=UTC),
        "independent-membership-window",
        "independent-QA-A-QA-B-oracle",
        MEMBERS,
    )
    verifier = SapB1CoverageVerifierV1((executor,))
    rejected = verifier.verify((control,))
    assert rejected.state == "unreconciled" and not rejected.verified_collection_eligible
    assert rejected.resources[0].reason == "membership_or_content_differs"
    assert rejected.resources[0].member_count == (1 if fault == "missing" else 3)
    old_raw = tuple(
        (
            result.receipt.object_receipt.object_key,
            native.objects.read(result.receipt.object_receipt.object_key),
        )
        for result in (first, second)
    )
    with native.connect() as connection:
        before = connection.execute(
            "SELECT to_jsonb(a) FROM connector_runtime.raw_capture_attempts a "
            "WHERE connector_installation_id=%s ORDER BY capture_id",
            (native.installation.connector_installation_id,),
        ).fetchall()
    native.raw = FIRST
    executor.process_one(resource_id=native.resource.resource_id, start_new_cycle=True)
    native.raw = LAST
    executor.process_one(resource_id=native.resource.resource_id)
    corrected = verifier.verify((replace(control, expected_scan_start_cursor_version=2),))
    assert corrected.state == "verified_under_declared_controls"
    assert corrected.verified_collection_eligible
    assert (corrected.resources[0].page_count, corrected.resources[0].member_count) == (2, 2)
    assert all(native.objects.read(key) == raw for key, raw in old_raw)
    with native.connect() as connection:
        after = connection.execute(
            "SELECT to_jsonb(a) FROM connector_runtime.raw_capture_attempts a "
            "WHERE connector_installation_id=%s AND cursor_version_before<2 ORDER BY capture_id",
            (native.installation.connector_installation_id,),
        ).fetchall()
    assert after == before
    assert native.calls == ["credential", "provider"] * 4
    assert native.objects.write_count == native.broker.publish_count == 4
