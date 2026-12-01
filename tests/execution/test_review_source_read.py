"""Native current-source tool input/output, source custody and scope correction."""

import json
from dataclasses import replace
from datetime import timedelta

import pytest

from fyralis.app.review_verification import (
    ReviewEvidenceSource,
    ReviewFindingFact,
    ReviewTestFact,
    ReviewVerifier,
)
from fyralis.foundation import AccessLabel, FrozenClock, SourceInstanceId
from fyralis.tools import ToolConnection, ToolDispatcher, ToolGrant, ToolInvocation
from tests.execution.test_review_verification import review_case as review_case
from tests.tools.test_dispatch import NOW, P


def install(verifier, *, compartments=frozenset({"security"})):
    label = AccessLabel(tenant_id=P.tenant_id, required_compartments=compartments)
    binding = verifier.source_binding("evidence", {"F-77": label})
    connection = ToolConnection(
        connection_id="evidence",
        tenant_id=P.tenant_id,
        provider="native",
        actor_id="native-reader",
        generation=1,
    )
    grant = ToolGrant(
        grant_id="source-read",
        issuer_id="admin",
        tenant_id=P.tenant_id,
        principal_id=P.principal_id,
        tool=binding.ref,
        connection_id="evidence",
        connection_generation=1,
        effect="read",
        resource_ids=frozenset({"F-77"}),
        valid_until=NOW + timedelta(hours=1),
    )
    dispatcher = ToolDispatcher(
        connections=lambda _: connection, grants=lambda p, ref: grant, clock=FrozenClock(NOW)
    )
    dispatcher.register(binding)

    def read(role="finding", **extra):
        return dispatcher.invoke(
            P,
            ToolInvocation(
                command_id="source:" + role,
                tool=binding.ref,
                arguments_json=json.dumps({"resource_id": "F-77", "role": role, **extra}),
            ),
        )

    return read


@pytest.mark.parametrize("role", ["finding", "test", "packet", "review"])
def test_current_typed_fact_and_exact_native_source_receipt_are_available(review_case, role):
    ledger, case, _, helpers, current = review_case
    verifier = ReviewVerifier(ledger, {"F-77": case})
    result = install(verifier)(role)
    assert result.status == "completed", result
    data = json.loads(result.data_json)
    assert data["status"] == "available"
    assert json.loads(data["fact_json"]) == helpers[role]()
    original = current[role]
    assert data["source"]["evidence_id"] == str(original.evidence_id)
    assert data["source"]["payload_digest"] == original.stable_payload_digest
    assert data["source"]["author_locator"] == original.candidate.author_locator
    assert data["source"]["source_instance_id"] == str(original.candidate.source_instance_id)
    assert result.access.required_compartments == {"security"}
    assert result.resources[0].resource_id == "F-77"
    if role == "finding":
        assert json.loads(data["fact_json"])["required_checks"] == ["regression", "acceptance"]


@pytest.mark.parametrize(
    "extra",
    [
        {"evidence_id": "attacker-selected-proof"},
        {"accepted": True},
        {"fact_json": '{"result":"passed"}'},
        {"source_instance_id": "other-company"},
    ],
)
def test_caller_cannot_select_source_identity_or_supply_proof_payload(review_case, extra):
    ledger, case, _, _, _ = review_case
    read = install(ReviewVerifier(ledger, {"F-77": case}))
    result = read(**extra)
    assert result.status == "rejected" and result.feedback.code == "invalid_arguments"
    assert read().status == "completed"


@pytest.mark.parametrize("fault", ["missing_role", "missing_head", "withdrawn"])
def test_missing_or_withdrawn_source_is_unknown_without_receipt_or_fact(review_case, fault):
    ledger, case, publish, helpers, current = review_case
    role = "finding"
    if fault == "missing_role":
        case = replace(case, review=None)
        role = "review"
    elif fault == "missing_head":
        case = replace(
            case,
            finding=ReviewEvidenceSource(
                SourceInstanceId("not-captured"), "F-77", case.finding.decode
            ),
        )
    else:
        publish("finding", helpers["finding"](), compartments=frozenset({"restricted"}))
    result = install(ReviewVerifier(ledger, {"F-77": case}))(role)
    assert result.status == "completed", result
    data = json.loads(result.data_json)
    assert data["status"] == "unknown" and data["source"] is None and data["fact_json"] is None
    assert str(current["finding"].evidence_id) not in result.data_json


@pytest.mark.parametrize("fault", ["invalid_shape", "wrong_decoder_type"])
def test_malformed_source_or_wrong_host_decoder_type_cannot_become_a_fact(review_case, fault):
    ledger, case, publish, helpers, _ = review_case
    if fault == "invalid_shape":
        publish("finding", {"fix_revision": "R3", "accepted": True})
    else:
        case = replace(
            case,
            finding=replace(
                case.finding, decode=lambda ev: ReviewTestFact.model_validate(helpers["test"]())
            ),
        )
    result = install(ReviewVerifier(ledger, {"F-77": case}))()
    assert result.status == "completed", result
    assert json.loads(result.data_json)["status"] == "unknown"
    assert json.loads(result.data_json)["fact_json"] is None


@pytest.mark.parametrize("fault", ["advance", "withdraw"])
def test_source_change_during_read_invalidates_output_then_current_read_succeeds(
    review_case, fault
):
    ledger, case, publish, helpers, _ = review_case
    original_get = ledger.get

    def decode_and_change(evidence):
        if fault == "advance":
            publish("finding", helpers["finding"]("R4"))
        else:
            ledger.get = lambda *args: None
        return ReviewFindingFact.model_validate_json(evidence.candidate.content)

    changing = replace(case, finding=replace(case.finding, decode=decode_and_change))
    result = install(ReviewVerifier(ledger, {"F-77": changing}))()
    assert result.status == "completed", result
    data = json.loads(result.data_json)
    assert data["status"] == "unknown" and data["source"] is None and data["fact_json"] is None
    ledger.get = original_get
    corrected = install(ReviewVerifier(ledger, {"F-77": case}))()
    assert corrected.status == "completed", corrected
    data = json.loads(corrected.data_json)
    assert data["status"] == "available"
    assert json.loads(data["fact_json"])["fix_revision"] == ("R4" if fault == "advance" else "R3")


def test_case_scope_must_cover_source_labels_then_correct_installation_succeeds(review_case):
    ledger, case, _, _, _ = review_case
    verifier = ReviewVerifier(ledger, {"F-77": case})
    denied = install(verifier, compartments=frozenset())()
    assert denied.status == "rejected" and denied.feedback.code == "review_source_scope_changed"
    corrected = install(verifier)()
    assert corrected.status == "completed"
    assert json.loads(corrected.data_json)["status"] == "available"
    assert corrected.access.required_compartments == {"security"}
