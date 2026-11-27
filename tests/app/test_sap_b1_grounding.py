"""Exact collection contracts: no model, database or provider calls."""

from dataclasses import replace

import pytest

from fyralis.app.grounding import GroundingWorkLease
from fyralis.app.sap_b1_grounding import SAP_GROUNDING_POLICY, sap_b1_primary_registration_v1
from fyralis.ingestion.sap_b1 import (
    SAP_REFERENCE_NAMESPACE,
    SAP_RELATIONSHIP,
    sap_compartments,
    sap_source_prefix,
)
from fyralis.objects import ObjectKind


def lease(resource="Items"):
    source = "fabricated-sap-source"
    primary = sap_source_prefix(source) + "/" + resource
    return GroundingWorkLease(
        tenant_id="fabricated-tenant",
        grounding_work_id="work",
        evidence_id="evidence",
        attempt_number=1,
        worker_id="worker",
        source_instance_id=source,
        source_grounding_policy_version=SAP_GROUNDING_POLICY,
        primary_object_claim={
            "claim_kind": "source_grounded_primary_object",
            "reference_namespace": SAP_REFERENCE_NAMESPACE,
            "reference_value": primary,
            "relationship": SAP_RELATIONSHIP,
            "object_kind": "other",
        },
        captured_primary_reference=primary,
        arrival_access_assertion={
            "tenant_id": "fabricated-tenant",
            "required_compartments": sorted(sap_compartments(source)),
        },
        content='{"ItemCode":"fabricated"}',
        author_locator=None,
        source_item_key=primary + "/fabricated",
    )


@pytest.mark.parametrize("resource", ["Items", "BusinessPartners", "Orders", "Invoices"])
def test_exact_collection_registration(resource):
    work = lease(resource)
    request = sap_b1_primary_registration_v1(work)
    assert request.kind is ObjectKind.OTHER
    assert request.source_reference.namespace == SAP_REFERENCE_NAMESPACE
    assert request.source_reference.value == work.captured_primary_reference
    assert request.source_reference.source_instance_id == work.source_instance_id


@pytest.mark.parametrize(
    "changes",
    [
        {"source_instance_id": "foreign-source"},
        {"source_item_key": "foreign/Items/fabricated"},
        {"source_item_key": None},
        {"source_item_key": lease().captured_primary_reference + "/"},
        {"source_grounding_policy_version": "sap_b1-unconfigured-v1"},
        {"captured_primary_reference": "foreign/Items"},
        {"author_locator": "invented-user"},
        {"arrival_access_assertion": {}},
    ],
)
def test_collection_rejects_changed_custody(changes):
    with pytest.raises(ValueError):
        sap_b1_primary_registration_v1(replace(lease(), **changes))


@pytest.mark.parametrize(
    "field,value",
    [
        ("reference_namespace", "foreign.namespace"),
        ("relationship", "unrelated"),
        ("object_kind", "document"),
        ("reference_value", sap_source_prefix(lease().source_instance_id) + "/Unsupported"),
    ],
)
def test_collection_rejects_changed_claim(field, value):
    work = lease()
    with pytest.raises(ValueError):
        sap_b1_primary_registration_v1(
            replace(work, primary_object_claim=work.primary_object_claim | {field: value})
        )


def test_shared_coordinator_default_sap_policy_preserves_other_source_contracts():
    from fyralis.evidence import EvidenceLedger
    from fyralis.ingestion.coordinator import IngestionCoordinator

    def no_connection():
        raise AssertionError("policy selection does not require I/O")

    coordinator = IngestionCoordinator(
        no_connection, EvidenceLedger(no_connection), clock=no_connection
    )
    assert coordinator._grounding_policy_for("sap_b1") == SAP_GROUNDING_POLICY
    assert coordinator._grounding_policy_for("github") == "github-repository-v1"
    assert coordinator._grounding_policy_for("jira") == "jira-project-v1"
    assert coordinator._grounding_policy_for("erp_synthetic") == "erp_synthetic-unconfigured-v1"
    assert coordinator._grounding_policy_for("discord", "discord-native-v2") == "discord-channel-v1"
