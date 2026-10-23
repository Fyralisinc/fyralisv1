"""Native draft fields and dynamically issued inquiry tokens follow the same capability."""

import jsonschema
import pytest

from fyralis.foundation import RunId, TenantId
from fyralis.providers.codex_cli import (
    _belief_reconciliation_output_schema,
    _belief_reconciliation_prompt,
)
from fyralis.semantic_loop import SemanticToolName
from fyralis.semantic_loop.investigations import _investigation_handle
from tests.support.providers_belief_reconciliation import _request


def test_resolution_only_guidance_forbids_opening_assessment():
    request = _request().model_copy(
        update={"allowed_tools": (SemanticToolName.RESOLVE_INVESTIGATION,)}
    )
    assert "Do not perform a separate per-trigger Investigation review" in (
        _belief_reconciliation_prompt(request)
    )
    schema = _belief_reconciliation_output_schema(request, dynamic_identity=True)
    final = next(
        item
        for item in schema["properties"]["response"]["anyOf"]
        if item["properties"]["kind"].get("const") == "finalize"
    )
    assert "investigation_assessment" not in final["properties"]


def test_native_schema_accepts_actual_issued_inquiry_handle_for_decision_and_assessment():
    request = _request().model_copy(
        update={
            "allowed_tools": (
                SemanticToolName.OPEN_INVESTIGATION,
                SemanticToolName.RESOLVE_INVESTIGATION,
            )
        }
    )
    schema = _belief_reconciliation_output_schema(request, dynamic_identity=True)
    final = next(
        item
        for item in schema["properties"]["response"]["anyOf"]
        if item["properties"]["kind"].get("const") == "finalize"
    )["properties"]
    handle = _investigation_handle(TenantId("tenant"), RunId("run"), "inv-example").token
    for field in (
        final["investigation_decisions"]["items"]["properties"]["investigation"],
        final["investigation_assessment"]["properties"]["covered_investigation"],
    ):
        jsonschema.validate(handle, field)
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate("h_evidence_handle", field)
