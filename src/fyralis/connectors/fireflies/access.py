from __future__ import annotations

import hashlib
import json
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator

from fyralis.foundation import Contract, SourceInstanceId, TenantId

from .types import (
    FirefliesInstallationConfigV1,
    FirefliesMeetingDossierV1,
    fireflies_authority_digest_v1,
)

NonBlank = Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class FirefliesPrivacyScopeV1(StrEnum):
    OWNER = "owner"
    PARTICIPANTS = "participants"
    TEAMMATES = "teammates"
    TEAMMATES_AND_PARTICIPANTS = "teammates_and_participants"
    TEAMMATES_AND_PUBLIC_LINK = "teammates_and_public_link"


class FirefliesPrivacyMappingV1(Contract):
    provider_value: NonBlank
    scope: FirefliesPrivacyScopeV1


class FirefliesSubjectBindingV1(Contract):
    email: NonBlank
    principal_id: NonBlank

    @field_validator("email")
    @classmethod
    def canonical_email(cls, value: str) -> str:
        result = value.strip().casefold()
        if result.count("@") != 1:
            raise ValueError("Fireflies access binding email is invalid")
        return result


class FirefliesAccessPolicyV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: Annotated[int, Field(ge=1)]
    authority_digest: Sha256Hex
    privacy_mappings: tuple[FirefliesPrivacyMappingV1, ...]
    subject_bindings: tuple[FirefliesSubjectBindingV1, ...]

    @model_validator(mode="after")
    def identities_are_unambiguous(self) -> FirefliesAccessPolicyV1:
        provider_values = [item.provider_value for item in self.privacy_mappings]
        emails = [item.email for item in self.subject_bindings]
        principals = [item.principal_id for item in self.subject_bindings]
        if not provider_values or len(provider_values) != len(set(provider_values)):
            raise ValueError("Fireflies privacy mappings must be nonempty and unique")
        if len(emails) != len(set(emails)) or len(principals) != len(set(principals)):
            raise ValueError("Fireflies subject bindings must be one-to-one")
        return self

    @property
    def policy_digest(self) -> str:
        return _digest(self.model_dump(mode="json"))


class FirefliesMeetingAccessDecisionV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    transcript_id: NonBlank
    transcript_revision_digest: Sha256Hex
    installation_generation: Annotated[int, Field(ge=1)]
    authority_digest: Sha256Hex
    policy_digest: Sha256Hex
    source_privacy_value: str | None
    privacy_scope: FirefliesPrivacyScopeV1 | None
    access_state: Literal["allowed", "unavailable"]
    reason: Literal[
        "mapped",
        "unknown_privacy",
        "installation_unavailable",
        "installation_generation_changed",
        "no_mapped_subjects",
        "owner_identity_incomplete",
    ]
    tenant_visible: Literal[False] = False
    allowed_principal_ids: tuple[NonBlank, ...]
    observed_at: datetime
    access_digest: Sha256Hex

    @model_validator(mode="after")
    def access_shape_matches_state(self) -> FirefliesMeetingAccessDecisionV1:
        if self.observed_at.tzinfo is None or self.observed_at.utcoffset() is None:
            raise ValueError("Fireflies access observation time must be timezone-aware")
        if tuple(sorted(set(self.allowed_principal_ids))) != self.allowed_principal_ids:
            raise ValueError("Fireflies allowed principals must be unique and sorted")
        allowed = self.access_state == "allowed"
        if allowed != bool(self.allowed_principal_ids) or allowed != (self.reason == "mapped"):
            raise ValueError("Fireflies access decision state is inconsistent")
        basis = {
            "allowed_principal_ids": self.allowed_principal_ids,
            "authority_digest": self.authority_digest,
            "connector_installation_id": self.connector_installation_id,
            "installation_generation": self.installation_generation,
            "policy_digest": self.policy_digest,
            "privacy_scope": None if self.privacy_scope is None else self.privacy_scope.value,
            "reason": self.reason,
            "source_privacy_value": self.source_privacy_value,
            "transcript_id": self.transcript_id,
            "transcript_revision_digest": self.transcript_revision_digest,
        }
        if self.access_digest != _digest(basis):
            raise ValueError("Fireflies access decision digest does not match")
        return self


def derive_fireflies_meeting_access_v1(
    dossier: FirefliesMeetingDossierV1,
    configuration: FirefliesInstallationConfigV1,
    policy: FirefliesAccessPolicyV1,
    *,
    observed_at: datetime,
) -> FirefliesMeetingAccessDecisionV1:
    if type(dossier) is not FirefliesMeetingDossierV1:
        raise TypeError("Fireflies access requires an exact meeting dossier")
    if type(configuration) is not FirefliesInstallationConfigV1:
        raise TypeError("Fireflies access requires an exact installation contract")
    if type(policy) is not FirefliesAccessPolicyV1:
        raise TypeError("Fireflies access requires an exact access policy")
    meeting = FirefliesMeetingDossierV1.model_validate(
        dossier.model_dump(mode="python"), strict=True
    )
    authority = FirefliesInstallationConfigV1.model_validate(
        configuration.model_dump(mode="python"), strict=True
    )
    trusted_policy = FirefliesAccessPolicyV1.model_validate(
        policy.model_dump(mode="python"), strict=True
    )
    if observed_at.tzinfo is None or observed_at.utcoffset() is None:
        raise ValueError("Fireflies access observation time must be timezone-aware")
    if (
        meeting.installation_generation != authority.installation_generation
        or meeting.authority_digest != fireflies_authority_digest_v1(authority)
    ):
        return _decision(
            meeting,
            authority,
            trusted_policy,
            observed_at,
            reason="installation_generation_changed",
        )
    if not authority.enabled:
        return _decision(
            meeting,
            authority,
            trusted_policy,
            observed_at,
            reason="installation_unavailable",
        )
    expected_authority = fireflies_authority_digest_v1(authority)
    if (
        trusted_policy.tenant_id != authority.tenant_id
        or trusted_policy.source_instance_id != authority.source_instance_id
        or trusted_policy.connector_installation_id != authority.connector_installation_id
        or trusted_policy.installation_generation != authority.installation_generation
        or trusted_policy.authority_digest != expected_authority
    ):
        raise ValueError("Fireflies access policy authority does not match")

    mapping = {item.provider_value: item.scope for item in trusted_policy.privacy_mappings}
    scope = mapping.get(meeting.header.privacy or "")
    if scope is None:
        return _decision(meeting, authority, trusted_policy, observed_at, reason="unknown_privacy")
    emails = _scope_emails(meeting, scope)
    if emails is None:
        return _decision(
            meeting,
            authority,
            trusted_policy,
            observed_at,
            reason="owner_identity_incomplete",
            scope=scope,
        )
    bindings = {item.email: item.principal_id for item in trusted_policy.subject_bindings}
    principals = tuple(sorted({bindings[email] for email in emails if email in bindings}))
    if not principals:
        return _decision(
            meeting,
            authority,
            trusted_policy,
            observed_at,
            reason="no_mapped_subjects",
            scope=scope,
        )
    return _decision(
        meeting,
        authority,
        trusted_policy,
        observed_at,
        reason="mapped",
        scope=scope,
        principals=principals,
    )


def _scope_emails(
    meeting: FirefliesMeetingDossierV1, scope: FirefliesPrivacyScopeV1
) -> frozenset[str] | None:
    header = meeting.header
    if scope is FirefliesPrivacyScopeV1.OWNER:
        owner = header.provider_user_email
        return None if owner is None else frozenset({_email(owner)})
    participants = {_email(item) for item in header.participant_emails}
    teammates = {_email(item) for item in header.workspace_user_emails}
    if scope is FirefliesPrivacyScopeV1.PARTICIPANTS:
        return frozenset(participants)
    if scope in {
        FirefliesPrivacyScopeV1.TEAMMATES,
        FirefliesPrivacyScopeV1.TEAMMATES_AND_PUBLIC_LINK,
    }:
        return frozenset(teammates)
    return frozenset(participants | teammates)


def _decision(
    meeting: FirefliesMeetingDossierV1,
    authority: FirefliesInstallationConfigV1,
    policy: FirefliesAccessPolicyV1,
    observed_at: datetime,
    *,
    reason: str,
    scope: FirefliesPrivacyScopeV1 | None = None,
    principals: tuple[str, ...] = (),
) -> FirefliesMeetingAccessDecisionV1:
    allowed = reason == "mapped"
    basis = {
        "allowed_principal_ids": principals,
        "authority_digest": fireflies_authority_digest_v1(authority),
        "connector_installation_id": authority.connector_installation_id,
        "installation_generation": authority.installation_generation,
        "policy_digest": policy.policy_digest,
        "privacy_scope": None if scope is None else scope.value,
        "reason": reason,
        "source_privacy_value": meeting.header.privacy,
        "transcript_id": meeting.transcript_id,
        "transcript_revision_digest": meeting.transcript_revision_digest,
    }
    return FirefliesMeetingAccessDecisionV1(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        transcript_id=meeting.transcript_id,
        transcript_revision_digest=meeting.transcript_revision_digest,
        installation_generation=authority.installation_generation,
        authority_digest=fireflies_authority_digest_v1(authority),
        policy_digest=policy.policy_digest,
        source_privacy_value=meeting.header.privacy,
        privacy_scope=scope,
        access_state="allowed" if allowed else "unavailable",
        reason=reason,  # type: ignore[arg-type]
        allowed_principal_ids=principals,
        observed_at=observed_at,
        access_digest=_digest(basis),
    )


def _email(value: str) -> str:
    return value.strip().casefold()


def _digest(value: object) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()
