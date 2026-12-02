from types import SimpleNamespace

import pytest

from fyralis.app.workflow_authoring_store import intent_digest
from fyralis.app.workflow_qualification import (
    WorkflowQualificationLabels,
    WorkflowQualificationReader,
    WorkflowQualificationSource,
    invoice_row_differences,
)
from fyralis.foundation import EvidenceId, PrincipalContext, PrincipalId, TenantId
from fyralis.tools import canonical_json


def test_invoice_comparison_identifies_the_boundary_line_then_accepts_the_corrected_report():
    overdue = {
        "line_id": "B-1",
        "gap": "2.00",
        "unit": "t",
        "receipt_ids": ["B-GR2", "B-GR1"],
    }
    boundary = {
        "line_id": "B-2",
        "gap": "1",
        "unit": "t",
        "receipt_ids": ["B-GR3"],
    }
    expected = [{**overdue, "gap": "2", "receipt_ids": ["B-GR1", "B-GR2"]}]

    differences = invoice_row_differences(expected, [boundary, overdue])
    assert [row.model_dump() for row in differences] == [
        {"line_id": "B-2", "expected": None, "actual": boundary}
    ]
    assert invoice_row_differences(expected, [overdue]) == ()

    with pytest.raises(ValueError, match="line IDs must be unique"):
        invoice_row_differences(expected, [overdue, overdue])


def test_signed_invoice_trial_binds_private_labels_by_digest():
    label = WorkflowQualificationLabels.model_validate_json(canonical_json({
        "kind": "workflow_qualification",
        "method_digest": "1" * 64,
        "cases": [{
            "work_id": "B-corrected-work",
            "expected_artifacts": [{
                "resource_id": "invoice-reports",
                "artifact_id": "B-corrected.json",
                "format": "json",
                "expected_json": '["independently entered rows"]',
            }],
        }],
    }))
    reference = WorkflowQualificationSource(
        evidence_id=EvidenceId("B-corrected-signed-approval"), payload_digest="2" * 64
    )
    content = canonical_json({
        "kind": "workflow_invoice_qualification_case",
        "expectation_evidence_id": "B-original-expectation",
        "qualification_label_digest": intent_digest(label.model_dump(mode="json")),
    })
    signed = SimpleNamespace(
        stable_payload_digest=reference.payload_digest,
        evidence_id=reference.evidence_id,
        candidate=SimpleNamespace(
            content=content, source_instance_id="source", source_item_key="trial"
        ),
    )
    host = SimpleNamespace(evidence=SimpleNamespace(
        get=lambda *_: signed, head=lambda *_: signed,
    ))
    p = PrincipalContext(
        tenant_id=TenantId("tenant"), principal_id=PrincipalId("pilot-owner"), policy_version=1
    )
    reader = WorkflowQualificationReader(host, (reference,))

    assert "independently entered rows" not in content
    assert reader._labels(p, reference, label) == label
    foreign = label.model_copy(update={"method_digest": "3" * 64})
    with pytest.raises(ValueError, match="Signed qualification does not match"):
        reader._labels(p, reference, foreign)
