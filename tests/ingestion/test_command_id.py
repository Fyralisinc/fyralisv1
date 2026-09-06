import hashlib

import pytest

import fyralis.ingestion.commands as command_module
from fyralis.evidence import EvidenceCandidate, EvidenceKind
from fyralis.foundation import AccessLabel, CommandId, SourceInstanceId, TenantId
from fyralis.ingestion import (
    APPEND_COMMAND_DOMAIN_V1,
    CommandAssertionVerificationV1,
    DerivedEvidenceAppendCommandV1,
    EvidenceAppendCommandBasisV1,
    EvidenceCommandFingerprintV1,
    EvidenceCommandReplayClassificationV1,
    TrustedSourceAuthorityV1,
    canonical_evidence_append_command_basis_bytes_v1,
    classify_evidence_command_replay_v1,
    command_basis_digest_v1,
    derive_evidence_append_command_v1,
    verify_evidence_append_command_assertion_v1,
)

EXPECTED_BASIS_BYTES = (
    b'{"domain":"fyralis.evidence.append.v1",'
    b'"revision_key":"2026-09-02T06:14:59.000000+00:00",'
    b'"source_instance_id":"jira:acme","source_item_key":"10042",'
    b'"tenant_id":"tenant-acme"}'
)
EXPECTED_BASIS_DIGEST = "7228440f7aec17e703ee211f8f5aa3175c568b6d2b7f85c682f1a58c80dffc1e"
EXPECTED_COMMAND_ID = CommandId(f"evappend_v1_{EXPECTED_BASIS_DIGEST}")


def _authority(**changes: object) -> TrustedSourceAuthorityV1:
    authority = TrustedSourceAuthorityV1(
        active=True,
        tenant_id=TenantId("tenant-acme"),
        source_instance_id=SourceInstanceId("jira:acme"),
        connector_installation_id="installation-17",
        installation_generation=3,
        source_type="jira",
    )
    return authority.model_copy(update=changes)


def _candidate(**changes: object) -> EvidenceCandidate:
    candidate = EvidenceCandidate(
        tenant_id=TenantId("tenant-acme"),
        source_instance_id=SourceInstanceId("jira:acme"),
        source_item_key="10042",
        revision_key="2026-09-02T06:14:59.000000+00:00",
        revision_order=42,
        kind=EvidenceKind.TICKET,
        content="Café rollout is ready.",
        source_locator="jira://acme/issues/10042",
        access=AccessLabel(
            tenant_id=TenantId("tenant-acme"),
            required_compartments=frozenset({"engineering", "project:10001"}),
        ),
    )
    return candidate.model_copy(update=changes)


def test_append_command_has_an_exact_trusted_canonical_basis() -> None:
    derived = derive_evidence_append_command_v1(_authority(), _candidate())

    assert APPEND_COMMAND_DOMAIN_V1 == "fyralis.evidence.append.v1"
    assert derived.basis == EvidenceAppendCommandBasisV1(
        domain=APPEND_COMMAND_DOMAIN_V1,
        tenant_id=TenantId("tenant-acme"),
        source_instance_id=SourceInstanceId("jira:acme"),
        source_item_key="10042",
        revision_key="2026-09-02T06:14:59.000000+00:00",
    )
    assert canonical_evidence_append_command_basis_bytes_v1(derived.basis) == EXPECTED_BASIS_BYTES
    assert command_basis_digest_v1(derived.basis) == EXPECTED_BASIS_DIGEST
    assert derived.command_basis_digest == EXPECTED_BASIS_DIGEST
    assert derived.command_id == EXPECTED_COMMAND_ID
    assert hashlib.sha256(EXPECTED_BASIS_BYTES).hexdigest() == EXPECTED_BASIS_DIGEST


def test_command_assertion_is_verified_but_cannot_select_the_local_command() -> None:
    authority = _authority()
    candidate = _candidate()
    derived = derive_evidence_append_command_v1(authority, candidate)

    assert (
        verify_evidence_append_command_assertion_v1(
            derived,
            authority=authority,
            candidate=candidate,
            asserted_domain=APPEND_COMMAND_DOMAIN_V1,
            asserted_command_id=str(EXPECTED_COMMAND_ID),
        )
        == CommandAssertionVerificationV1.MATCH
    )
    assert (
        verify_evidence_append_command_assertion_v1(
            derived,
            authority=authority,
            candidate=candidate,
            asserted_domain="fyralis.evidence.lifecycle.v1",
            asserted_command_id=str(EXPECTED_COMMAND_ID),
        )
        == CommandAssertionVerificationV1.DOMAIN_MISMATCH
    )
    assert (
        verify_evidence_append_command_assertion_v1(
            derived,
            authority=authority,
            candidate=candidate,
            asserted_domain=APPEND_COMMAND_DOMAIN_V1,
            asserted_command_id=f"evappend_v1_{'f' * 64}",
        )
        == CommandAssertionVerificationV1.COMMAND_ID_MISMATCH
    )
    assert derived.command_id == EXPECTED_COMMAND_ID


def test_unicode_command_assertions_are_typed_mismatches_not_exceptions() -> None:
    authority = _authority()
    candidate = _candidate()
    derived = derive_evidence_append_command_v1(authority, candidate)

    assert (
        verify_evidence_append_command_assertion_v1(
            derived,
            authority=authority,
            candidate=candidate,
            asserted_domain="fyralis.evidence.append.v1-é",
            asserted_command_id=str(derived.command_id),
        )
        == CommandAssertionVerificationV1.DOMAIN_MISMATCH
    )
    assert (
        verify_evidence_append_command_assertion_v1(
            derived,
            authority=authority,
            candidate=candidate,
            asserted_domain=APPEND_COMMAND_DOMAIN_V1,
            asserted_command_id="é",
        )
        == CommandAssertionVerificationV1.COMMAND_ID_MISMATCH
    )


def test_command_assertion_verification_rejects_a_forged_derived_command() -> None:
    authority = _authority()
    candidate = _candidate()
    derived = derive_evidence_append_command_v1(authority, candidate)
    forged = derived.model_copy(update={"command_id": f"evappend_v1_{'f' * 64}"})

    assert isinstance(forged, DerivedEvidenceAppendCommandV1)
    with pytest.raises(ValueError, match="derived command does not match its canonical basis"):
        verify_evidence_append_command_assertion_v1(
            forged,
            authority=authority,
            candidate=candidate,
            asserted_domain=APPEND_COMMAND_DOMAIN_V1,
            asserted_command_id=str(forged.command_id),
        )


def test_command_verification_rederives_from_trusted_authority_and_candidate() -> None:
    forged_tenant = TenantId("forged-tenant")
    forged_candidate = _candidate().model_copy(
        update={
            "tenant_id": forged_tenant,
            "access": AccessLabel(
                tenant_id=forged_tenant,
                required_compartments=frozenset({"engineering", "project:10001"}),
            ),
        }
    )
    forged = derive_evidence_append_command_v1(
        _authority(tenant_id=forged_tenant), forged_candidate
    )

    with pytest.raises(ValueError, match="trusted authority and candidate"):
        verify_evidence_append_command_assertion_v1(
            forged,
            authority=_authority(),
            candidate=_candidate(),
            asserted_domain=APPEND_COMMAND_DOMAIN_V1,
            asserted_command_id=str(forged.command_id),
        )


def test_command_derivation_requires_active_matching_trusted_authority() -> None:
    with pytest.raises(ValueError, match="active trusted source authority"):
        derive_evidence_append_command_v1(_authority(active=False), _candidate())
    with pytest.raises(ValueError, match="tenant and source"):
        derive_evidence_append_command_v1(
            _authority(tenant_id=TenantId("another-tenant")), _candidate()
        )
    with pytest.raises(ValueError, match="tenant and source"):
        derive_evidence_append_command_v1(
            _authority(source_instance_id=SourceInstanceId("jira:other")), _candidate()
        )


def test_command_derivation_requires_exact_trusted_identity_not_unicode_equivalence() -> None:
    decomposed_tenant = TenantId("te\u0301nant-acme")
    tenant_candidate = _candidate().model_copy(
        update={
            "tenant_id": decomposed_tenant,
            "access": AccessLabel(
                tenant_id=decomposed_tenant,
                required_compartments=frozenset({"engineering", "project:10001"}),
            ),
        }
    )
    with pytest.raises(ValueError, match="tenant and source"):
        derive_evidence_append_command_v1(
            _authority(tenant_id=TenantId("ténant-acme")), tenant_candidate
        )

    with pytest.raises(ValueError, match="tenant and source"):
        derive_evidence_append_command_v1(
            _authority(source_instance_id=SourceInstanceId("jira:Café")),
            _candidate(source_instance_id=SourceInstanceId("jira:Cafe\u0301")),
        )

    composed_tenant = TenantId("ténant-acme")
    composed_candidate = _candidate().model_copy(
        update={
            "tenant_id": composed_tenant,
            "access": AccessLabel(
                tenant_id=composed_tenant,
                required_compartments=frozenset({"engineering", "project:10001"}),
            ),
        }
    )
    decomposed_command = derive_evidence_append_command_v1(
        _authority(tenant_id=decomposed_tenant), tenant_candidate
    )
    composed_command = derive_evidence_append_command_v1(
        _authority(tenant_id=composed_tenant), composed_candidate
    )
    assert decomposed_command.command_id != composed_command.command_id


def test_command_basis_normalizes_unicode_but_excludes_candidate_payload() -> None:
    first = derive_evidence_append_command_v1(
        _authority(),
        _candidate(source_item_key="Cafe\u0301", revision_key="re\u0301vision", content="first"),
    )
    second = derive_evidence_append_command_v1(
        _authority(),
        _candidate(source_item_key="Café", revision_key="révision", content="second"),
    )

    assert first == second


def test_exact_command_bases_make_forced_hash_collisions_visible(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(command_module, "_command_id_digest", lambda _payload: "0" * 64)
    first_command = derive_evidence_append_command_v1(_authority(), _candidate(revision_key="r1"))
    second_command = derive_evidence_append_command_v1(_authority(), _candidate(revision_key="r2"))
    first = EvidenceCommandFingerprintV1(
        command_id=first_command.command_id,
        command_basis=first_command.basis,
        command_basis_digest=first_command.command_basis_digest,
        candidate_digest="a" * 64,
    )
    second = EvidenceCommandFingerprintV1(
        command_id=second_command.command_id,
        command_basis=second_command.basis,
        command_basis_digest=second_command.command_basis_digest,
        candidate_digest="b" * 64,
    )

    assert first.command_id == second.command_id
    assert first.command_basis_digest != second.command_basis_digest
    assert (
        classify_evidence_command_replay_v1(first, second)
        == EvidenceCommandReplayClassificationV1.COMMAND_ID_COLLISION
    )
    assert first.command_basis.revision_key == "r1"
    assert second.command_basis.revision_key == "r2"


def test_command_replay_classifies_payload_conflict_match_and_distinct_identity() -> None:
    basis = EvidenceAppendCommandBasisV1(
        domain=APPEND_COMMAND_DOMAIN_V1,
        tenant_id=TenantId("tenant-acme"),
        source_instance_id=SourceInstanceId("jira:acme"),
        source_item_key="10042",
        revision_key="r1",
    )
    digest = command_basis_digest_v1(basis)
    first = EvidenceCommandFingerprintV1(
        command_id=CommandId(f"evappend_v1_{digest}"),
        command_basis=basis,
        command_basis_digest=digest,
        candidate_digest="a" * 64,
    )
    changed_payload = first.model_copy(update={"candidate_digest": "b" * 64})
    distinct_command = derive_evidence_append_command_v1(
        _authority(), _candidate(revision_key="r2")
    )
    distinct = EvidenceCommandFingerprintV1(
        command_id=distinct_command.command_id,
        command_basis=distinct_command.basis,
        command_basis_digest=distinct_command.command_basis_digest,
        candidate_digest="b" * 64,
    )

    assert (
        classify_evidence_command_replay_v1(first, changed_payload)
        == EvidenceCommandReplayClassificationV1.COMMAND_PAYLOAD_CONFLICT
    )
    assert (
        classify_evidence_command_replay_v1(first, first)
        == EvidenceCommandReplayClassificationV1.MATCHING_REPLAY
    )
    assert (
        classify_evidence_command_replay_v1(first, distinct)
        == EvidenceCommandReplayClassificationV1.DISTINCT_COMMAND
    )


def test_command_replay_rejects_a_fingerprint_with_an_untrusted_command_id() -> None:
    command = derive_evidence_append_command_v1(_authority(), _candidate(revision_key="r1"))
    forged = EvidenceCommandFingerprintV1(
        command_id=CommandId(f"evappend_v1_{'f' * 64}"),
        command_basis=command.basis,
        command_basis_digest=command.command_basis_digest,
        candidate_digest="a" * 64,
    )

    with pytest.raises(ValueError, match="command ID does not match its exact basis"):
        classify_evidence_command_replay_v1(forged, forged)
