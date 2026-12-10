"""Tester2's independent historical literal oracle at native coverage boundaries.

The exact QA-A/QA-B bytes and hashes predate the coverage implementation. No expected
member is obtained from a runtime serializer, decoded record, report or engineer helper.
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
    b'{"value":[{"ItemCode":"QA-A","ItemName":"Alpha"},{"ItemCode":"QA-B","ItemName":"Beta"}]}'
)
EDITED = (
    b'{"value":[{"ItemCode":"QA-A","ItemName":"Alpha"},{"ItemCode":"QA-B","ItemName":"Changed"}]}'
)
EMPTY = b'{"value":[]}'
MEMBERS = (
    ("QA-A", "d95ef4ca5a581b4a01af228f8c91309831ed76525a02cb9eb7aac4d676468224"),
    ("QA-B", "c9cb29ef48525bdb3255902d537b1b1c2333d5a20ce87b2a9ec536c9b0ecc841"),
)
CUTOFF = datetime(2026, 12, 5, tzinfo=UTC)


def control(native: Native, members=MEMBERS):
    return SapB1CoverageControlV1(
        installation=native.installation,
        resource=native.resource,
        expected_scan_start_cursor_version=0,
        cutoff=CUTOFF,
        stable_extract_window="qa-extract-01",
        control_reference="qa-window-01",
        expected_members=members,
    )


def test_literal_same_ids_and_count_edit_requires_corrected_native_scan(native: Native):
    native.raw = EDITED
    executor = native.executor()
    executor.process_one(resource_id=native.resource.resource_id)
    verifier = SapB1CoverageVerifierV1((executor,))
    declared = control(native)
    rejected = verifier.verify((declared,))
    assert rejected.state == "unreconciled"
    assert not rejected.verified_collection_eligible
    assert rejected.resources[0].member_count == 2
    assert rejected.resources[0].reason == "membership_or_content_differs"

    native.raw = COMPLETE
    executor.process_one(resource_id=native.resource.resource_id, start_new_cycle=True)
    corrected = replace(declared, expected_scan_start_cursor_version=1)
    accepted = verifier.verify((corrected,))
    assert accepted.state == "verified_under_declared_controls"
    assert accepted.verified_collection_eligible
    assert accepted.resources[0].member_count == 2
    assert accepted.resources[0].scan_start_cursor_version == 1
    assert accepted.resources[0].scan_end_cursor_version == 2
    assert native.calls == ["credential", "provider"] * 2
    assert native.objects.write_count == native.broker.publish_count == 2


def test_verified_records_returns_only_the_reconciled_retained_page(native: Native):
    native.raw = COMPLETE
    executor = native.executor()
    executor.process_one(resource_id=native.resource.resource_id)
    verifier = SapB1CoverageVerifierV1((executor,))
    assert verifier.verified_records((control(native, ()),)) == {}
    assert verifier.verified_records((control(native),)) == {
        native.resource: (
            {"ItemCode": "QA-A", "ItemName": "Alpha"},
            {"ItemCode": "QA-B", "ItemName": "Beta"},
        )
    }
    assert native.calls == ["credential", "provider"]


def test_literal_empty_needs_affirmative_independent_zero_without_refetch(native: Native):
    native.raw = EMPTY
    executor = native.executor()
    executor.process_one(resource_id=native.resource.resource_id)
    verifier = SapB1CoverageVerifierV1((executor,))
    calls = tuple(native.calls)
    assert verifier.verify(()).state == "unreconciled"
    unknown = verifier.verify((control(native, None),))
    assert unknown.state == "unreconciled" and not unknown.verified_collection_eligible
    zero = verifier.verify((control(native, ()),))
    assert zero.state == "verified_under_declared_controls" and zero.verified_collection_eligible
    assert zero.resources[0].member_count == 0
    assert tuple(native.calls) == calls == ("credential", "provider")
    assert native.objects.write_count == native.broker.publish_count == 1


@pytest.mark.parametrize("different", ["cutoff", "extract"])
def test_compatible_company_resources_require_corrected_window(native: Native, different: str):
    native.raw = COMPLETE
    first = native.executor()
    first.process_one(resource_id=native.resource.resource_id)
    partners = native.resource.model_copy(update={"resource_id": "BusinessPartners:live"})
    native.state.register_resource(partners, now=NOW)
    second = replace(
        first, config=native.config.model_copy(update={"resource": "BusinessPartners"})
    )
    native.raw = EMPTY
    second.process_one(resource_id=partners.resource_id)
    a = control(native)
    b = replace(control(native, ()), resource=partners)
    wrong = replace(
        b,
        **(
            {"cutoff": CUTOFF + timedelta(seconds=1)}
            if different == "cutoff"
            else {"stable_extract_window": "qa-extract-02"}
        ),
    )
    verifier = SapB1CoverageVerifierV1((first, second))
    rejected = verifier.verify((a, wrong))
    assert rejected.state == "unreconciled" and not rejected.verified_collection_eligible
    assert {row.reason for row in rejected.resources} == {"mixed_control_windows"}
    accepted = verifier.verify((a, b))
    assert accepted.verified_collection_eligible
    assert {(row.resource_id, row.member_count) for row in accepted.resources} == {
        ("Items:live", 2),
        ("BusinessPartners:live", 0),
    }
    assert native.calls == ["credential", "provider"] * 2


def test_valid_distinct_company_scans_cannot_form_one_unlabelled_verified_group(native: Native):
    native.raw = COMPLETE
    first = native.executor()
    first.process_one(resource_id=native.resource.resource_id)
    beta_config = native.config.model_copy(update={"company_db": "FIXTURE_BETA"})
    beta_installation = native.installation.model_copy(
        update={
            "source_instance_id": "qa-beta-company-source",
            "connector_installation_id": native.installation.connector_installation_id + "-beta",
            "authority_digest": sap_b1_authority_digest(beta_config),
        }
    )
    beta_resource = native.resource.model_copy(
        update={
            "source_instance_id": beta_installation.source_instance_id,
            "connector_installation_id": beta_installation.connector_installation_id,
        }
    )
    native.state.register_installation(beta_installation, now=NOW)
    native.state.register_resource(beta_resource, now=NOW)
    second = replace(first, installation=beta_installation, config=beta_config)
    second.process_one(resource_id=beta_resource.resource_id)
    alpha = control(native)
    beta = replace(alpha, installation=beta_installation, resource=beta_resource)
    before = tuple(native.calls)
    with pytest.raises(AcquisitionStateConflict, match="one exact installation"):
        SapB1CoverageVerifierV1((first, second)).verify((alpha, beta))
    # Each exact source remains independently usable after correcting the grouping.
    assert SapB1CoverageVerifierV1((first,)).verify((alpha,)).verified_collection_eligible
    assert SapB1CoverageVerifierV1((second,)).verify((beta,)).verified_collection_eligible
    assert tuple(native.calls) == before == ("credential", "provider") * 2
    assert native.objects.write_count == native.broker.publish_count == 2
