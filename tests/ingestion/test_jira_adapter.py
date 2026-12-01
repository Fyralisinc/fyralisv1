import hashlib
import json
from datetime import timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from fyralis.evidence import (
    EvidenceKind,
    RevisionCapability,
    SourceDescriptor,
    canonical_evidence_candidate_bytes,
    evidence_id_for,
)
from fyralis.foundation import SourceInstanceId, TenantId
from fyralis.ingestion import (
    AccessStateV1,
    AccessTransitionEnvelopeV1,
    AdaptedEvidenceCommandV1,
    AdapterRejectionReasonV1,
    EvidenceCommandFingerprintV1,
    EvidenceCommandReplayClassificationV1,
    EvidenceSnapshotEnvelopeV1,
    NormalizedEnvelopeV1,
    RejectedNormalizedEnvelopeV1,
    SourceGroundedPrimaryObjectClaimV1,
    TrustedJiraAuthorityV1,
    adapt_jira_snapshot_v1,
    classify_evidence_command_replay_v1,
    derive_evidence_append_command_assertion_v1,
    derive_evidence_append_command_v1,
    deserialize_normalized_envelope,
    serialize_normalized_envelope_v1,
)

FIXTURES = Path(__file__).parent / "fixtures" / "jira"
ADAPTER_FIXTURES = FIXTURES / "adapter_v1"
WIRE_FIXTURES = FIXTURES / "normalized_envelope_v1"


def _bytes(name: str) -> bytes:
    return (ADAPTER_FIXTURES / name).read_bytes()


def _json(name: str) -> dict[str, Any]:
    value = json.loads(_bytes(name))
    assert isinstance(value, dict)
    return value


def _envelope(name: str = "evidence_snapshot.json") -> NormalizedEnvelopeV1:
    return deserialize_normalized_envelope(_bytes(name).rstrip(b"\n"))


def _authority() -> TrustedJiraAuthorityV1:
    return TrustedJiraAuthorityV1.model_validate_json(_bytes("trusted_authority.json"), strict=True)


def _descriptor() -> SourceDescriptor:
    return SourceDescriptor.model_validate_json(_bytes("source_descriptor.json"), strict=True)


def _success(
    envelope: NormalizedEnvelopeV1 | None = None,
    *,
    authority: TrustedJiraAuthorityV1 | None = None,
    descriptor: SourceDescriptor | None = None,
) -> AdaptedEvidenceCommandV1:
    result = adapt_jira_snapshot_v1(
        _envelope() if envelope is None else envelope,
        authority=_authority() if authority is None else authority,
        active_descriptor=_descriptor() if descriptor is None else descriptor,
    )
    assert isinstance(result, AdaptedEvidenceCommandV1)
    return result


def _rejection(
    envelope: NormalizedEnvelopeV1,
    *,
    authority: TrustedJiraAuthorityV1 | None = None,
    descriptor: SourceDescriptor | None = None,
) -> AdapterRejectionReasonV1:
    result = adapt_jira_snapshot_v1(
        envelope,
        authority=_authority() if authority is None else authority,
        active_descriptor=_descriptor() if descriptor is None else descriptor,
    )
    assert isinstance(result, RejectedNormalizedEnvelopeV1)
    return result.reason


def _replace_root(envelope: NormalizedEnvelopeV1, **changes: object) -> NormalizedEnvelopeV1:
    return envelope.model_copy(update={"root": envelope.root.model_copy(update=changes)})


def _replace_snapshot_payload(
    envelope: NormalizedEnvelopeV1, **changes: object
) -> NormalizedEnvelopeV1:
    assert isinstance(envelope.root, EvidenceSnapshotEnvelopeV1)
    return _replace_root(envelope, payload=envelope.root.payload.model_copy(update=changes))


def test_sanitized_snapshot_maps_to_the_exact_golden_adapter_result() -> None:
    result = _success()
    expected = AdaptedEvidenceCommandV1.model_validate_json(
        _bytes("expected_adapted_command.json"), strict=True
    )

    assert result == expected
    assert result.command_id == (
        "evappend_v1_7228440f7aec17e703ee211f8f5aa3175c568b6d2b7f85c682f1a58c80dffc1e"
    )
    assert result.command_basis_digest == (
        "7228440f7aec17e703ee211f8f5aa3175c568b6d2b7f85c682f1a58c80dffc1e"
    )
    assert result.candidate_digest == (
        "34be559ddb81c1aa12c2ab5a95fac82ef952b74c62dc69f2b5f284fe8da96ff5"
    )
    assert evidence_id_for(result.candidate) == "ev_949692b824d28bb4a9757aa4aaa1b204"
    assert result.candidate.tenant_id == TenantId("tenant-acme")
    assert result.candidate.source_instance_id == SourceInstanceId("jira:acme")


def test_primary_project_commitment_is_adapter_owned_and_separate_from_the_claim() -> None:
    result = _success()
    attributes = dict(result.candidate.attributes)
    envelope = _envelope()
    assert isinstance(envelope.root, EvidenceSnapshotEnvelopeV1)

    assert result.primary_object_claim == envelope.root.payload.primary_object_claim
    assert {
        key: value for key, value in attributes.items() if key.startswith("source_primary_")
    } == {
        "source_primary_claim_kind": "source_grounded_primary_object",
        "source_primary_object_kind": "project",
        "source_primary_reference_namespace": "jira.project.id",
        "source_primary_reference_value": "10001",
        "source_primary_relationship": "issue_belongs_to_project",
    }
    assert attributes["native_signal_type"] == "issue_tracker.issue.fields.description"
    assert result.candidate.attributes == tuple(sorted(result.candidate.attributes))


def test_jira_adapter_rejects_a_valid_github_primary_claim() -> None:
    envelope = _replace_snapshot_payload(
        _envelope(),
        primary_object_claim=SourceGroundedPrimaryObjectClaimV1(
            claim_kind="source_grounded_primary_object",
            relationship="issue_belongs_to_repository",
            object_kind="repository",
            reference_namespace="github.repository.id",
            reference_value="10001",
        ),
    )

    assert _rejection(envelope) == AdapterRejectionReasonV1.PRIMARY_OBJECT_CLAIM_MISMATCH


@pytest.mark.parametrize(
    "name",
    [
        "access_transition.json",
        "item_lifecycle_transition.json",
        "project_lifecycle_transition.json",
    ],
)
def test_control_variants_are_deterministically_rejected_by_the_snapshot_adapter(name: str) -> None:
    envelope = deserialize_normalized_envelope((WIRE_FIXTURES / name).read_bytes().rstrip(b"\n"))
    assert _rejection(envelope) == AdapterRejectionReasonV1.UNSUPPORTED_RECORD_KIND


def test_permission_revocation_remains_a_control_record_not_an_evidence_candidate() -> None:
    envelope = deserialize_normalized_envelope(
        (WIRE_FIXTURES / "access_transition.json").read_bytes().rstrip(b"\n")
    )
    assert isinstance(envelope.root, AccessTransitionEnvelopeV1)
    revoked = _replace_root(
        envelope,
        payload=envelope.root.payload.model_copy(update={"access_state": AccessStateV1.REVOKED}),
    )

    assert _rejection(revoked) == AdapterRejectionReasonV1.UNSUPPORTED_RECORD_KIND


@pytest.mark.parametrize(
    ("field", "value", "expected"),
    [
        ("tenant_id", "forged-tenant", AdapterRejectionReasonV1.AUTHORITY_ASSERTION_MISMATCH),
        (
            "source_instance_id",
            "jira:forged",
            AdapterRejectionReasonV1.AUTHORITY_ASSERTION_MISMATCH,
        ),
        (
            "connector_installation_id",
            "forged-installation",
            AdapterRejectionReasonV1.AUTHORITY_ASSERTION_MISMATCH,
        ),
        ("source_type", "forged", AdapterRejectionReasonV1.AUTHORITY_ASSERTION_MISMATCH),
        (
            "installation_generation",
            2,
            AdapterRejectionReasonV1.STALE_INSTALLATION_GENERATION,
        ),
    ],
)
def test_envelope_authority_is_only_an_assertion(
    field: str, value: object, expected: AdapterRejectionReasonV1
) -> None:
    envelope = _envelope()
    assertion = envelope.authority_assertion.model_copy(update={field: value})
    changes: dict[str, object] = {"authority_assertion": assertion}
    if field == "tenant_id":
        assert isinstance(envelope.root, EvidenceSnapshotEnvelopeV1)
        access = envelope.root.payload.access_assertion.model_copy(update={"tenant_id": value})
        changes["payload"] = envelope.root.payload.model_copy(update={"access_assertion": access})
    forged = _replace_root(envelope, **changes)

    assert _rejection(forged) == expected


def test_inactive_installation_and_descriptor_mismatches_fail_closed() -> None:
    authority = _authority()
    inactive = authority.model_copy(
        update={"installation": authority.installation.model_copy(update={"active": False})}
    )
    assert _rejection(_envelope(), authority=inactive) == (
        AdapterRejectionReasonV1.INACTIVE_INSTALLATION
    )

    for changes in (
        {"tenant_id": TenantId("another-tenant")},
        {"source_instance_id": SourceInstanceId("jira:other")},
        {"source_type": "other"},
        {"revision_capability": RevisionCapability.IMMUTABLE_EVENT},
    ):
        descriptor = _descriptor().model_copy(update=changes)
        assert _rejection(_envelope(), descriptor=descriptor) == (
            AdapterRejectionReasonV1.SOURCE_DESCRIPTOR_MISMATCH
        )


def test_trusted_project_access_is_tenant_bound_and_must_be_allowlisted() -> None:
    value = _json("trusted_authority.json")
    value["accepted_project_access"][0]["access"]["tenant_id"] = "another-tenant"
    with pytest.raises(ValidationError, match="installation tenant"):
        TrustedJiraAuthorityV1.model_validate_json(json.dumps(value), strict=True)

    value = _json("trusted_authority.json")
    value["accepted_project_access"][0]["project_id"] = "99999"
    with pytest.raises(ValidationError, match="must be allowlisted"):
        TrustedJiraAuthorityV1.model_validate_json(json.dumps(value), strict=True)


def test_project_allowlist_current_access_and_access_assertion_are_independent() -> None:
    envelope = _envelope()
    assert isinstance(envelope.root, EvidenceSnapshotEnvelopeV1)
    claim = envelope.root.payload.primary_object_claim

    outside = _replace_snapshot_payload(
        envelope, primary_object_claim=claim.model_copy(update={"reference_value": "99999"})
    )
    assert _rejection(outside) == AdapterRejectionReasonV1.PRIMARY_PROJECT_NOT_ALLOWLISTED

    no_current_access = _replace_snapshot_payload(
        envelope, primary_object_claim=claim.model_copy(update={"reference_value": "10003"})
    )
    assert _rejection(no_current_access) == (
        AdapterRejectionReasonV1.PRIMARY_PROJECT_ACCESS_NOT_ACCEPTED
    )

    wrong_access = envelope.root.payload.access_assertion.model_copy(
        update={"required_compartments": frozenset({"engineering"})}
    )
    mismatched = _replace_snapshot_payload(envelope, access_assertion=wrong_access)
    assert _rejection(mismatched) == AdapterRejectionReasonV1.ACCESS_ASSERTION_MISMATCH


@pytest.mark.parametrize(
    "key",
    ["source_primary_reference_value", "source_primary_future_field", "source_primary_"],
)
def test_source_attributes_cannot_collide_with_the_primary_namespace(key: str) -> None:
    envelope = _envelope()
    assert isinstance(envelope.root, EvidenceSnapshotEnvelopeV1)
    attributes = (*envelope.root.payload.attributes, (key, "forged"))
    changed = _replace_snapshot_payload(envelope, attributes=attributes)

    assert _rejection(changed) == (AdapterRejectionReasonV1.RESERVED_ATTRIBUTE_NAMESPACE_COLLISION)


def test_source_attributes_cannot_select_the_native_signal_policy() -> None:
    envelope = _envelope()
    assert isinstance(envelope.root, EvidenceSnapshotEnvelopeV1)
    attributes = (*envelope.root.payload.attributes, ("native_signal_type", "forged"))
    changed = _replace_snapshot_payload(envelope, attributes=attributes)

    assert _rejection(changed) == (AdapterRejectionReasonV1.RESERVED_ATTRIBUTE_NAMESPACE_COLLISION)


def test_trusted_policy_can_explicitly_omit_the_unapproved_native_signal() -> None:
    authority = _authority().model_copy(update={"native_signal_type": None})
    result = _success(authority=authority)

    assert "native_signal_type" not in dict(result.candidate.attributes)
    assert result.candidate_digest == (
        "a50de84e654f697629162a2a83f0ac514ee1544eadcf24d9602132861fa1b906"
    )


def test_jira_snapshot_adapter_rejects_non_ticket_evidence() -> None:
    changed = _replace_snapshot_payload(_envelope(), kind=EvidenceKind.EVENT)

    assert _rejection(changed) == AdapterRejectionReasonV1.UNSUPPORTED_EVIDENCE_KIND


def _comment_envelope() -> NormalizedEnvelopeV1:
    envelope = _replace_snapshot_payload(
        _envelope(),
        kind=EvidenceKind.MESSAGE,
        source_item_key="comment:30001",
        source_locator="jira:issue:10042:comment:30001",
        attributes=(("jira_issue_id", "10042"),),
    )
    assertion = derive_evidence_append_command_assertion_v1(
        _authority().installation,
        source_item_key="comment:30001",
        revision_key=envelope.root.payload.revision_key,
    )
    return _replace_root(envelope, command_id_assertion=str(assertion.command_id))


@pytest.mark.parametrize("signal", [None, "jira.comment.body"])
def test_jira_comment_message_maps_without_issuing_an_issue_description_signal(signal) -> None:
    result = _success(
        _comment_envelope(),
        authority=_authority().model_copy(update={"native_signal_type": signal}),
    )
    assert result.candidate.kind is EvidenceKind.MESSAGE
    assert result.candidate.source_item_key == "comment:30001"
    assert result.candidate.source_locator == "jira:issue:10042:comment:30001"
    assert dict(result.candidate.attributes).get("native_signal_type") == signal
    assert result.candidate.access == _authority().accepted_project_access[0].access


@pytest.mark.parametrize(
    "signal", ["issue_tracker.issue.fields.description", "jira.issue.snapshot"]
)
def test_jira_issue_only_signal_policy_rejects_comment_messages(signal) -> None:
    assert (
        _rejection(
            _comment_envelope(),
            authority=_authority().model_copy(update={"native_signal_type": signal}),
        )
        is AdapterRejectionReasonV1.NATIVE_SIGNAL_SEMANTICS_MISMATCH
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"source_item_key": "30001"},
        {"source_item_key": "comment:other"},
        {"source_locator": "jira:issue:10042:comment:30002"},
        {"attributes": ()},
        {"attributes": (("jira_issue_id", "not-an-issue-id"),)},
        {"kind": EvidenceKind.TICKET},
    ],
)
def test_jira_comment_kind_and_identity_must_match(changes) -> None:
    changed = _replace_snapshot_payload(_comment_envelope(), **changes)
    assert (
        _rejection(changed, authority=_authority().model_copy(update={"native_signal_type": None}))
        is AdapterRejectionReasonV1.NATIVE_SIGNAL_SEMANTICS_MISMATCH
    )


def test_jira_comment_policy_cannot_label_ticket_evidence() -> None:
    assert (
        _rejection(
            _envelope(),
            authority=_authority().model_copy(update={"native_signal_type": "jira.comment.body"}),
        )
        is AdapterRejectionReasonV1.NATIVE_SIGNAL_SEMANTICS_MISMATCH
    )


def test_jira_comment_preserves_project_access_and_command_rejection_controls() -> None:
    authority = _authority().model_copy(update={"native_signal_type": None})
    envelope = _comment_envelope()
    outside = _replace_snapshot_payload(
        envelope,
        primary_object_claim=envelope.root.payload.primary_object_claim.model_copy(
            update={"reference_value": "99999"}
        ),
    )
    assert (
        _rejection(outside, authority=authority)
        is AdapterRejectionReasonV1.PRIMARY_PROJECT_NOT_ALLOWLISTED
    )
    wrong_access = _replace_snapshot_payload(
        envelope,
        access_assertion=envelope.root.payload.access_assertion.model_copy(
            update={"required_compartments": frozenset({"unapproved"})}
        ),
    )
    assert (
        _rejection(wrong_access, authority=authority)
        is AdapterRejectionReasonV1.ACCESS_ASSERTION_MISMATCH
    )
    stale = _replace_root(
        envelope,
        authority_assertion=envelope.authority_assertion.model_copy(
            update={"installation_generation": 2}
        ),
    )
    assert (
        _rejection(stale, authority=authority)
        is AdapterRejectionReasonV1.STALE_INSTALLATION_GENERATION
    )
    forged = _replace_root(envelope, command_id_assertion="evappend_v1_" + "0" * 64)
    assert (
        _rejection(forged, authority=authority)
        is AdapterRejectionReasonV1.COMMAND_ASSERTION_MISMATCH
    )


def test_original_wire_fixture_and_wrong_domain_cannot_select_a_command() -> None:
    original = deserialize_normalized_envelope(
        (WIRE_FIXTURES / "evidence_snapshot.json").read_bytes().rstrip(b"\n")
    )
    assert _rejection(original) == AdapterRejectionReasonV1.COMMAND_ASSERTION_MISMATCH

    wrong_domain = _replace_root(_envelope(), command_domain="fyralis.evidence.lifecycle.v1")
    assert _rejection(wrong_domain) == AdapterRejectionReasonV1.COMMAND_DOMAIN_MISMATCH

    unicode_domain = _replace_root(_envelope(), command_domain="fyralis.evidence.append.v1-é")
    assert _rejection(unicode_domain) == AdapterRejectionReasonV1.COMMAND_DOMAIN_MISMATCH

    unicode_command = _replace_root(_envelope(), command_id_assertion="é")
    assert _rejection(unicode_command) == AdapterRejectionReasonV1.COMMAND_ASSERTION_MISMATCH


def test_generation_only_reemission_preserves_candidate_and_command_identity() -> None:
    first = _success()
    authority = _authority()
    next_authority = authority.model_copy(
        update={
            "installation": authority.installation.model_copy(update={"installation_generation": 4})
        }
    )
    envelope = _envelope()
    next_assertion = envelope.authority_assertion.model_copy(update={"installation_generation": 4})
    reemitted = _replace_root(envelope, authority_assertion=next_assertion)
    second = _success(reemitted, authority=next_authority)

    assert second == first


def test_raw_and_processing_volatility_changes_wire_only() -> None:
    first_envelope = _envelope()
    changed_lineage = first_envelope.raw_lineage.model_copy(
        update={
            "raw_object_key": "jira/acme/retry/10042.json",
            "raw_content_digest": "f" * 64,
            "partition": 3,
            "offset": 999,
            "delivery_id": "delivery-retry",
        }
    )
    changed_versions = first_envelope.producer_versions.model_copy(
        update={"normalizer_version": "normalizer-1.0.1"}
    )
    changed = _replace_root(
        first_envelope,
        raw_lineage=changed_lineage,
        producer_versions=changed_versions,
        normalized_at=first_envelope.normalized_at + timedelta(minutes=1),
    )

    assert serialize_normalized_envelope_v1(first_envelope) != serialize_normalized_envelope_v1(
        changed
    )
    assert _success(first_envelope) == _success(changed)


def test_same_revision_different_content_is_one_command_and_a_payload_conflict() -> None:
    first = _success()
    changed = _replace_snapshot_payload(_envelope(), content="Different stable content")
    second = _success(changed)

    assert second.command_id == first.command_id
    assert second.command_basis_digest == first.command_basis_digest
    assert evidence_id_for(second.candidate) == evidence_id_for(first.candidate)
    assert second.candidate_digest != first.candidate_digest
    assert canonical_evidence_candidate_bytes(second.candidate) != (
        canonical_evidence_candidate_bytes(first.candidate)
    )
    first_command = derive_evidence_append_command_v1(_authority().installation, first.candidate)
    second_command = derive_evidence_append_command_v1(_authority().installation, second.candidate)
    first_fingerprint = EvidenceCommandFingerprintV1(
        command_id=first_command.command_id,
        command_basis=first_command.basis,
        command_basis_digest=first_command.command_basis_digest,
        candidate_digest=first.candidate_digest,
    )
    second_fingerprint = EvidenceCommandFingerprintV1(
        command_id=second_command.command_id,
        command_basis=second_command.basis,
        command_basis_digest=second_command.command_basis_digest,
        candidate_digest=second.candidate_digest,
    )
    assert (
        classify_evidence_command_replay_v1(first_fingerprint, second_fingerprint)
        == EvidenceCommandReplayClassificationV1.COMMAND_PAYLOAD_CONFLICT
    )


def test_same_revision_different_primary_project_is_committed_as_a_payload_change() -> None:
    first = _success()
    envelope = _envelope()
    assert isinstance(envelope.root, EvidenceSnapshotEnvelopeV1)
    claim = envelope.root.payload.primary_object_claim.model_copy(
        update={"reference_value": "10002"}
    )
    access = envelope.root.payload.access_assertion.model_copy(
        update={"required_compartments": frozenset({"engineering", "project:10002"})}
    )
    moved = _replace_snapshot_payload(
        envelope,
        primary_object_claim=claim,
        access_assertion=access,
    )
    second = _success(moved)

    assert second.command_id == first.command_id
    assert evidence_id_for(second.candidate) == evidence_id_for(first.candidate)
    assert second.candidate_digest != first.candidate_digest
    assert dict(second.candidate.attributes)["source_primary_reference_value"] == "10002"


def test_equivalent_unicode_timezones_and_attribute_order_have_one_adapter_result() -> None:
    canonical = _json("evidence_snapshot.json")
    equivalent = _json("evidence_snapshot.json")
    equivalent["normalized_at"] = "2026-09-02T12:00:00+05:45"
    payload = equivalent["payload"]
    payload["content"] = "Cafe\u0301 rollout is ready."
    payload["source_created_at"] = "2026-08-31T07:45:00+05:45"
    payload["source_updated_at"] = "2026-09-02T11:45:00+05:45"
    payload["attributes"] = list(reversed(payload["attributes"]))
    payload["access_assertion"]["required_compartments"] = list(
        reversed(payload["access_assertion"]["required_compartments"])
    )
    offset = timezone(timedelta(hours=5, minutes=45))
    assert offset.utcoffset(None) == timedelta(hours=5, minutes=45)

    first = deserialize_normalized_envelope(
        json.dumps(canonical, ensure_ascii=False, separators=(",", ":")).encode()
    )
    second = deserialize_normalized_envelope(
        json.dumps(equivalent, ensure_ascii=False, separators=(",", ":")).encode()
    )

    assert _success(first) == _success(second)


def test_adapter_fixture_files_are_immutable() -> None:
    manifest = _json("manifest.json")
    assert {
        name: hashlib.sha256(_bytes(name)).hexdigest()
        for name in (
            "evidence_snapshot.json",
            "trusted_authority.json",
            "source_descriptor.json",
            "expected_adapted_command.json",
        )
    } == manifest["fixture_file_digests"]
