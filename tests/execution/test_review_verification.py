"""Native Evidence checks, correction, source changes and authorized source custody."""

import json
from dataclasses import replace
from datetime import timedelta

import pytest

from fyralis.app.review_verification import (
    ReviewCaseSources,
    ReviewDispositionFact,
    ReviewEvidenceSource,
    ReviewFindingFact,
    ReviewPacketFact,
    ReviewTestFact,
    ReviewVerifier,
)
from fyralis.evidence import EvidenceLedger, RevisionCapability
from fyralis.foundation import AccessLabel, FrozenClock, SourceInstanceId
from fyralis.tools import ToolConnection, ToolDispatcher, ToolGrant, ToolInvocation
from tests.retrieval.conftest import commit_evidence
from tests.tools.test_dispatch import NOW, P


@pytest.fixture
def review_case(connection_factory):
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    orders, current = {}, {}
    types = {
        "finding": ReviewFindingFact,
        "test": ReviewTestFact,
        "packet": ReviewPacketFact,
        "review": ReviewDispositionFact,
    }

    def publish(role, payload, *, author=None, compartments=frozenset({"security"})):
        order = orders.get(role, 0) + 1
        orders[role] = order
        evidence = commit_evidence(
            ledger,
            P.tenant_id,
            source="native-review:" + role,
            item="F-77",
            revision=str(order),
            order=order,
            capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            content=json.dumps(payload),
            compartments=compartments,
            author=author or ("slack:user:UREVIEWER" if role == "review" else "provider:ci"),
        )
        current[role] = evidence
        return evidence

    def source(role):
        return ReviewEvidenceSource(
            SourceInstanceId("native-review:" + role),
            "F-77",
            lambda ev: types[role].model_validate_json(ev.candidate.content),
        )

    case = ReviewCaseSources(
        "F-77",
        "F-77",
        "alpen/bridge",
        "slack:user:UREVIEWER",
        source("finding"),
        source("test"),
        source("packet"),
        source("review"),
    )

    def finding(revision="R3"):
        return {
            "finding_id": "F-77",
            "repository": "alpen/bridge",
            "fix_revision": revision,
            "checklist_id": "audit-checklist-v2",
            "required_checks": ["regression", "acceptance"],
        }

    def execution(revision="R3"):
        return {
            "finding_id": "F-77",
            "repository": "alpen/bridge",
            "executed_revision": revision,
            "execution_id": "ci-run-" + revision,
            "result": "passed",
            "passed_checks": ["regression", "acceptance"],
        }

    def packet(revision="R3"):
        return {
            "finding_id": "F-77",
            "repository": "alpen/bridge",
            "fix_revision": revision,
            "checklist_id": "audit-checklist-v2",
            "covered_checks": ["regression", "acceptance"],
            "evidence_ids": [str(current[role].evidence_id) for role in ("finding", "test")],
        }

    def review(revision="R3"):
        return {
            "finding_id": "F-77",
            "repository": "alpen/bridge",
            "reviewed_revision": revision,
            "packet_evidence_id": str(current["packet"].evidence_id),
            "disposition": "accepted",
        }

    helpers = {"finding": finding, "test": execution, "packet": packet, "review": review}
    for role in types:
        publish(role, helpers[role]())
    return ledger, case, publish, helpers, current


def test_exact_native_sources_prove_readiness_and_acceptance_not_security_adequacy(review_case):
    ledger, case, _, _, current = review_case
    result = ReviewVerifier(ledger, {case.case_id: case}).verify(P, "F-77")
    assert result.readiness == result.acceptance == "satisfied"
    assert result.adequacy == "not_assessed" and result.basis == "captured_source_heads"
    assert result.fix_revision == result.executed_revision == result.accepted_revision == "R3"
    assert result.test_artifact_id == "ci-run-R3"
    assert result.acceptance_source_id == str(current["review"].evidence_id)
    assert {receipt.evidence_id for receipt in result.sources} == {
        evidence.evidence_id for evidence in current.values()
    }
    assert all(
        receipt.payload_digest == current[receipt.role].stable_payload_digest
        for receipt in result.sources
    )
    assert result.access.required_compartments == {"security"}


def test_changed_revision_requires_new_execution_packet_and_actual_reviewer_acceptance(review_case):
    ledger, case, publish, helpers, _ = review_case
    verifier = ReviewVerifier(ledger, {case.case_id: case})
    publish("finding", helpers["finding"]("R4"))
    stale = verifier.verify(P, "F-77")
    assert stale.readiness == stale.acceptance == "unsatisfied"
    assert stale.accepted_revision is None and stale.acceptance_source_id is None
    publish("test", helpers["test"]("R4"))
    assert verifier.verify(P, "F-77").readiness == "unsatisfied"
    publish("packet", helpers["packet"]("R4"))
    ready = verifier.verify(P, "F-77")
    assert ready.readiness == "satisfied" and ready.acceptance == "unsatisfied"
    publish("review", helpers["review"]("R4"))
    accepted = verifier.verify(P, "F-77")
    assert accepted.acceptance == "satisfied" and accepted.accepted_revision == "R4"


@pytest.mark.parametrize(
    "role,field,bad",
    [
        ("finding", "finding_id", "F-OTHER"),
        ("finding", "repository", "other/repo"),
        ("test", "finding_id", "F-OTHER"),
        ("test", "repository", "other/repo"),
        ("test", "executed_revision", "R2"),
        ("test", "result", "not_run"),
        ("test", "passed_checks", ["regression"]),
        ("packet", "checklist_id", "audit-checklist-v1"),
        ("packet", "covered_checks", ["regression"]),
    ],
)
def test_wrong_scope_execution_or_checklist_requires_explicit_source_correction(
    review_case, role, field, bad
):
    ledger, case, publish, helpers, _ = review_case
    verifier = ReviewVerifier(ledger, {case.case_id: case})
    original = helpers[role]()
    publish(role, {**original, field: bad})
    rejected = verifier.verify(P, "F-77")
    assert rejected.readiness == "unsatisfied"
    assert rejected.acceptance != "satisfied"
    publish(role, helpers[role]())
    # Source corrections change Evidence IDs, so repair packet dependencies as well.
    publish("packet", helpers["packet"]())
    publish("review", helpers["review"]())
    corrected = verifier.verify(P, "F-77")
    assert corrected.readiness == corrected.acceptance == "satisfied"


def test_old_packet_reference_and_self_authored_acceptance_cannot_complete(review_case):
    ledger, case, publish, helpers, current = review_case
    verifier = ReviewVerifier(ledger, {case.case_id: case})
    old_packet = current["packet"]
    publish("packet", helpers["packet"]())
    assert verifier.verify(P, "F-77").acceptance == "unsatisfied"
    forged = {**helpers["review"](), "packet_evidence_id": str(old_packet.evidence_id)}
    publish("review", forged)
    assert verifier.verify(P, "F-77").acceptance == "unsatisfied"
    publish("review", helpers["review"](), author="agent:preparer")
    assert verifier.verify(P, "F-77").acceptance == "unsatisfied"
    publish("review", helpers["review"]())
    assert verifier.verify(P, "F-77").acceptance == "satisfied"


def test_source_access_withdrawal_is_unknown_and_does_not_expose_hidden_source(review_case):
    ledger, case, publish, helpers, current = review_case
    publish("test", helpers["test"](), compartments=frozenset({"restricted-ci"}))
    hidden = current["test"].evidence_id
    result = ReviewVerifier(ledger, {case.case_id: case}).verify(P, "F-77")
    assert result.readiness == "unknown" and result.acceptance == "unknown"
    assert hidden not in {receipt.evidence_id for receipt in result.sources}
    assert result.test_artifact_id is None


def test_source_change_or_access_withdrawal_during_decode_invalidates_entire_attempt(review_case):
    ledger, case, publish, helpers, _ = review_case

    def advancing_decoder(evidence):
        publish("finding", helpers["finding"]("R4"))
        return ReviewFindingFact.model_validate_json(evidence.candidate.content)

    changing = replace(case, finding=replace(case.finding, decode=advancing_decoder))
    result = ReviewVerifier(ledger, {case.case_id: changing}).verify(P, "F-77")
    assert result.readiness == result.acceptance == "unknown"
    assert not result.sources and result.fix_revision is None
    native_get = ledger.get

    def withdraw_after_read(evidence):
        ledger.get = lambda *args: None
        return ReviewFindingFact.model_validate_json(evidence.candidate.content)

    withdrawing = replace(case, finding=replace(case.finding, decode=withdraw_after_read))
    result = ReviewVerifier(ledger, {case.case_id: withdrawing}).verify(P, "F-77")
    ledger.get = native_get
    assert result.readiness == result.acceptance == "unknown" and not result.sources


def test_malformed_source_and_missing_review_remain_unknown(review_case):
    ledger, case, publish, helpers, _ = review_case
    publish("test", {"passed": True})
    publish("packet", helpers["packet"]())
    verifier = ReviewVerifier(ledger, {case.case_id: replace(case, review=None)})
    result = verifier.verify(P, "F-77")
    assert result.readiness == "unknown" and result.acceptance == "unknown"


def test_tool_accepts_only_case_id_and_preserves_source_label_closure(review_case):
    ledger, case, _, _, _ = review_case
    verifier = ReviewVerifier(ledger, {case.case_id: case})
    connection = ToolConnection(
        connection_id="evidence",
        tenant_id=P.tenant_id,
        provider="native",
        actor_id="native-reader",
        generation=1,
    )

    def install(label):
        binding = verifier.binding("evidence", {case.case_id: label})
        grant = ToolGrant(
            grant_id="review",
            issuer_id="admin",
            tenant_id=P.tenant_id,
            principal_id=P.principal_id,
            tool=binding.ref,
            connection_id="evidence",
            connection_generation=1,
            effect="read",
            resource_ids=frozenset({case.case_id}),
            valid_until=NOW + timedelta(hours=1),
        )
        dispatcher = ToolDispatcher(
            connections=lambda _: connection, grants=lambda p, ref: grant, clock=FrozenClock(NOW)
        )
        dispatcher.register(binding)
        return dispatcher, binding

    label = AccessLabel(tenant_id=P.tenant_id, required_compartments=frozenset({"security"}))
    dispatcher, binding = install(label)
    action = ToolInvocation(
        command_id="verify", tool=binding.ref, arguments_json='{"resource_id":"F-77"}'
    )
    assert dispatcher.invoke(P, action).status == "completed"
    assert (
        dispatcher.invoke(
            P,
            action.model_copy(
                update={
                    "command_id": "forged",
                    "arguments_json": '{"resource_id":"F-77","accepted":true}',
                }
            ),
        ).status
        == "rejected"
    )
    dispatcher, _ = install(AccessLabel(tenant_id=P.tenant_id))
    assert dispatcher.invoke(P, action).feedback.code == "review_source_scope_changed"


def test_historical_receipt_authority_is_separate_from_currentness(review_case):
    ledger, case, publish, helpers, _ = review_case
    verifier = ReviewVerifier(ledger, {case.case_id: case})
    receipt = next(
        source for source in verifier.verify(P, case.case_id).sources if source.role == "finding"
    )
    assert verifier.authorize_receipt(P, case.case_id, receipt)
    assert verifier.receipt_is_current(P, case.case_id, receipt)
    publish("finding", helpers["finding"]("R4"))
    assert verifier.authorize_receipt(P, case.case_id, receipt)
    assert not verifier.receipt_is_current(P, case.case_id, receipt)
    original_get = ledger.get
    ledger.get = lambda tenant, evidence_id, principal: (
        None if evidence_id == receipt.evidence_id else original_get(tenant, evidence_id, principal)
    )
    assert not verifier.authorize_receipt(P, case.case_id, receipt)
    assert not verifier.receipt_is_current(P, case.case_id, receipt)
    ledger.get = original_get
