import hashlib
import json
import unicodedata
from enum import StrEnum
from typing import Annotated, Final, Literal

from pydantic import Field, field_validator

from fyralis.evidence import EvidenceCandidate
from fyralis.foundation import CommandId, Contract, SourceInstanceId, TenantId
from fyralis.ingestion.types import TrustedSourceAuthorityV1

APPEND_COMMAND_DOMAIN_V1: Final[Literal["fyralis.evidence.append.v1"]] = (
    "fyralis.evidence.append.v1"
)
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
AppendCommandIdV1 = Annotated[str, Field(pattern=r"^evappend_v1_[a-f0-9]{64}$")]
NonBlank = Annotated[str, Field(min_length=1, pattern=r"\S")]


class EvidenceAppendCommandBasisV1(Contract):
    domain: Literal["fyralis.evidence.append.v1"]
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    source_item_key: NonBlank
    revision_key: NonBlank

    @field_validator("tenant_id", "source_instance_id")
    @classmethod
    def identity_is_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("command basis identity cannot be blank")
        return value


class DerivedEvidenceAppendCommandV1(Contract):
    basis: EvidenceAppendCommandBasisV1
    command_id: AppendCommandIdV1
    command_basis_digest: Sha256Hex


class CommandAssertionVerificationV1(StrEnum):
    MATCH = "match"
    DOMAIN_MISMATCH = "domain_mismatch"
    COMMAND_ID_MISMATCH = "command_id_mismatch"


class EvidenceCommandReplayClassificationV1(StrEnum):
    DISTINCT_COMMAND = "distinct_command"
    MATCHING_REPLAY = "matching_replay"
    COMMAND_ID_COLLISION = "command_id_collision"
    COMMAND_PAYLOAD_CONFLICT = "command_payload_conflict"


class EvidenceCommandFingerprintV1(Contract):
    """Pure receipt comparison shape; durable command receipts remain Phase 2 work."""

    command_id: AppendCommandIdV1
    command_basis: EvidenceAppendCommandBasisV1
    command_basis_digest: Sha256Hex
    candidate_digest: Sha256Hex


def canonical_evidence_append_command_basis_bytes_v1(
    basis: EvidenceAppendCommandBasisV1,
) -> bytes:
    """Canonical command-basis bytes, separate from wire and Evidence bytes."""

    if type(basis) is not EvidenceAppendCommandBasisV1:
        raise TypeError("command basis serializer requires EvidenceAppendCommandBasisV1")
    validated = EvidenceAppendCommandBasisV1.model_validate(
        basis.model_dump(mode="python"), strict=True
    )
    payload = {
        "domain": APPEND_COMMAND_DOMAIN_V1,
        "revision_key": _text(validated.revision_key),
        "source_instance_id": str(validated.source_instance_id),
        "source_item_key": _text(validated.source_item_key),
        "tenant_id": str(validated.tenant_id),
    }
    return json.dumps(
        payload,
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")


def command_basis_digest_v1(basis: EvidenceAppendCommandBasisV1) -> str:
    return hashlib.sha256(canonical_evidence_append_command_basis_bytes_v1(basis)).hexdigest()


def derive_evidence_append_command_v1(
    authority: TrustedSourceAuthorityV1,
    candidate: EvidenceCandidate,
) -> DerivedEvidenceAppendCommandV1:
    """Derive an append command only from revalidated trusted identity and source revision."""

    if type(authority) is not TrustedSourceAuthorityV1:
        raise TypeError("command derivation requires TrustedSourceAuthorityV1")
    if type(candidate) is not EvidenceCandidate:
        raise TypeError("command derivation requires EvidenceCandidate")
    trusted = TrustedSourceAuthorityV1.model_validate(
        authority.model_dump(mode="python"), strict=True
    )
    validated_candidate = EvidenceCandidate.model_validate(
        candidate.model_dump(mode="python"), strict=True
    )
    if not trusted.active:
        raise ValueError("command derivation requires active trusted source authority")
    if (
        validated_candidate.tenant_id != trusted.tenant_id
        or validated_candidate.source_instance_id != trusted.source_instance_id
    ):
        raise ValueError("candidate tenant and source must match trusted authority")

    return derive_evidence_append_command_assertion_v1(
        trusted,
        source_item_key=validated_candidate.source_item_key,
        revision_key=validated_candidate.revision_key,
    )


def derive_evidence_append_command_assertion_v1(
    authority: TrustedSourceAuthorityV1,
    *,
    source_item_key: str,
    revision_key: str,
) -> DerivedEvidenceAppendCommandV1:
    """Build the producer assertion from trusted authority and native revision identity."""

    if type(authority) is not TrustedSourceAuthorityV1:
        raise TypeError("command assertion derivation requires TrustedSourceAuthorityV1")
    trusted = TrustedSourceAuthorityV1.model_validate(
        authority.model_dump(mode="python"), strict=True
    )
    if not trusted.active:
        raise ValueError("command assertion derivation requires active trusted source authority")
    basis = EvidenceAppendCommandBasisV1(
        domain=APPEND_COMMAND_DOMAIN_V1,
        tenant_id=TenantId(str(trusted.tenant_id)),
        source_instance_id=SourceInstanceId(str(trusted.source_instance_id)),
        source_item_key=_text(source_item_key),
        revision_key=_text(revision_key),
    )
    basis_bytes = canonical_evidence_append_command_basis_bytes_v1(basis)
    basis_digest = hashlib.sha256(basis_bytes).hexdigest()
    return DerivedEvidenceAppendCommandV1(
        basis=basis,
        command_id=CommandId(f"evappend_v1_{_command_id_digest(basis_bytes)}"),
        command_basis_digest=basis_digest,
    )


def verify_evidence_append_command_assertion_v1(
    command: DerivedEvidenceAppendCommandV1,
    *,
    authority: TrustedSourceAuthorityV1,
    candidate: EvidenceCandidate,
    asserted_domain: str,
    asserted_command_id: str,
) -> CommandAssertionVerificationV1:
    command = _validated_derived_command(command)
    trusted_command = derive_evidence_append_command_v1(authority, candidate)
    if command != trusted_command:
        raise ValueError("derived command does not match trusted authority and candidate")
    if asserted_domain != APPEND_COMMAND_DOMAIN_V1:
        return CommandAssertionVerificationV1.DOMAIN_MISMATCH
    if asserted_command_id != str(command.command_id):
        return CommandAssertionVerificationV1.COMMAND_ID_MISMATCH
    return CommandAssertionVerificationV1.MATCH


def classify_evidence_command_replay_v1(
    existing: EvidenceCommandFingerprintV1,
    incoming: EvidenceCommandFingerprintV1,
) -> EvidenceCommandReplayClassificationV1:
    """Classify pure command identity; this performs and claims no durable mutation."""

    first = _validated_fingerprint(existing)
    second = _validated_fingerprint(incoming)
    if first.command_id != second.command_id:
        return EvidenceCommandReplayClassificationV1.DISTINCT_COMMAND
    if canonical_evidence_append_command_basis_bytes_v1(
        first.command_basis
    ) != canonical_evidence_append_command_basis_bytes_v1(second.command_basis):
        return EvidenceCommandReplayClassificationV1.COMMAND_ID_COLLISION
    if first.candidate_digest != second.candidate_digest:
        return EvidenceCommandReplayClassificationV1.COMMAND_PAYLOAD_CONFLICT
    return EvidenceCommandReplayClassificationV1.MATCHING_REPLAY


def _validated_fingerprint(value: EvidenceCommandFingerprintV1) -> EvidenceCommandFingerprintV1:
    if type(value) is not EvidenceCommandFingerprintV1:
        raise TypeError("command replay classification requires EvidenceCommandFingerprintV1")
    validated = EvidenceCommandFingerprintV1.model_validate(
        value.model_dump(mode="python"), strict=True
    )
    if command_basis_digest_v1(validated.command_basis) != validated.command_basis_digest:
        raise ValueError("command fingerprint basis digest does not match its exact basis")
    basis_bytes = canonical_evidence_append_command_basis_bytes_v1(validated.command_basis)
    expected_command_id = f"evappend_v1_{_command_id_digest(basis_bytes)}"
    if validated.command_id != expected_command_id:
        raise ValueError("command fingerprint command ID does not match its exact basis")
    return validated


def _validated_derived_command(
    value: DerivedEvidenceAppendCommandV1,
) -> DerivedEvidenceAppendCommandV1:
    if type(value) is not DerivedEvidenceAppendCommandV1:
        raise TypeError("command assertion verification requires DerivedEvidenceAppendCommandV1")
    validated = DerivedEvidenceAppendCommandV1.model_validate(
        value.model_dump(mode="python"), strict=True
    )
    basis_bytes = canonical_evidence_append_command_basis_bytes_v1(validated.basis)
    expected_digest = hashlib.sha256(basis_bytes).hexdigest()
    expected_command_id = f"evappend_v1_{_command_id_digest(basis_bytes)}"
    if (
        validated.command_basis_digest != expected_digest
        or validated.command_id != expected_command_id
    ):
        raise ValueError("derived command does not match its canonical basis")
    return validated


def _command_id_digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _text(value: str) -> str:
    return unicodedata.normalize("NFC", value)
