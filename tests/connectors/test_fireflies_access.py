from __future__ import annotations

from datetime import UTC, datetime

from fyralis.connectors import (
    FirefliesAccessPolicyV1,
    FirefliesInstallationConfigV1,
    FirefliesPrivacyMappingV1,
    FirefliesPrivacyScopeV1,
    FirefliesSubjectBindingV1,
    derive_fireflies_meeting_access_v1,
    fireflies_authority_digest_v1,
    normalize_fireflies_transcript_capture_v1,
)
from tests.connectors.test_fireflies_document_adapter import _configuration
from tests.connectors.test_fireflies_normalization import _capture, _provider


def _policy(configuration: FirefliesInstallationConfigV1) -> FirefliesAccessPolicyV1:
    return FirefliesAccessPolicyV1(
        tenant_id=configuration.tenant_id,
        source_instance_id=configuration.source_instance_id,
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=configuration.installation_generation,
        authority_digest=fireflies_authority_digest_v1(configuration),
        privacy_mappings=(
            FirefliesPrivacyMappingV1(
                provider_value="participants",
                scope=FirefliesPrivacyScopeV1.PARTICIPANTS,
            ),
            FirefliesPrivacyMappingV1(
                provider_value="owner-only-synthetic",
                scope=FirefliesPrivacyScopeV1.OWNER,
            ),
            FirefliesPrivacyMappingV1(
                provider_value="teammates-synthetic",
                scope=FirefliesPrivacyScopeV1.TEAMMATES,
            ),
            FirefliesPrivacyMappingV1(
                provider_value="teammates-participants-synthetic",
                scope=FirefliesPrivacyScopeV1.TEAMMATES_AND_PARTICIPANTS,
            ),
            FirefliesPrivacyMappingV1(
                provider_value="teammates-link-synthetic",
                scope=FirefliesPrivacyScopeV1.TEAMMATES_AND_PUBLIC_LINK,
            ),
        ),
        subject_bindings=(
            FirefliesSubjectBindingV1(
                email="operator@example.invalid", principal_id="person-operator"
            ),
            FirefliesSubjectBindingV1(email="guest@example.invalid", principal_id="person-guest"),
        ),
    )


def _dossier(configuration: FirefliesInstallationConfigV1, privacy: str = "participants"):
    value = normalize_fireflies_transcript_capture_v1(_capture(_provider()))
    return value.model_copy(
        update={
            "authority_digest": fireflies_authority_digest_v1(configuration),
            "header": value.header.model_copy(update={"privacy": privacy}),
        }
    )


def test_complete_participant_policy_maps_only_exact_bound_subjects() -> None:
    configuration = _configuration()
    decision = derive_fireflies_meeting_access_v1(
        _dossier(configuration),
        configuration,
        _policy(configuration),
        observed_at=datetime(2026, 10, 29, tzinfo=UTC),
    )

    assert decision.access_state == "allowed"
    assert decision.privacy_scope is FirefliesPrivacyScopeV1.PARTICIPANTS
    assert decision.allowed_principal_ids == ("person-guest", "person-operator")
    assert decision.tenant_visible is False


def test_unknown_privacy_disabled_installation_and_generation_change_fail_closed() -> None:
    configuration = _configuration()
    unknown = derive_fireflies_meeting_access_v1(
        _dossier(configuration, "future-provider-value"),
        configuration,
        _policy(configuration),
        observed_at=datetime(2026, 10, 29, tzinfo=UTC),
    )
    disabled = configuration.model_copy(update={"enabled": False})
    disconnected = derive_fireflies_meeting_access_v1(
        _dossier(configuration),
        disabled,
        _policy(configuration),
        observed_at=datetime(2026, 10, 29, tzinfo=UTC),
    )
    changed = _configuration(installation_generation=4)
    generation = derive_fireflies_meeting_access_v1(
        _dossier(configuration),
        changed,
        _policy(configuration),
        observed_at=datetime(2026, 10, 29, tzinfo=UTC),
    )

    assert unknown.access_state == "unavailable"
    assert unknown.reason == "unknown_privacy"
    assert disconnected.reason == "installation_unavailable"
    assert generation.reason == "installation_generation_changed"
    assert not unknown.allowed_principal_ids
    assert not disconnected.allowed_principal_ids
    assert not generation.allowed_principal_ids


def test_public_link_never_becomes_tenant_wide_and_unmapped_subjects_are_undergranted() -> None:
    configuration = _configuration()
    decision = derive_fireflies_meeting_access_v1(
        _dossier(configuration, "teammates-link-synthetic"),
        configuration,
        _policy(configuration).model_copy(
            update={
                "subject_bindings": (
                    FirefliesSubjectBindingV1(
                        email="operator@example.invalid", principal_id="person-operator"
                    ),
                )
            }
        ),
        observed_at=datetime(2026, 10, 29, tzinfo=UTC),
    )

    assert decision.access_state == "allowed"
    assert decision.tenant_visible is False
    assert decision.allowed_principal_ids == ("person-operator",)


def test_policy_authority_substitution_is_rejected() -> None:
    configuration = _configuration()
    policy = _policy(configuration).model_copy(update={"authority_digest": "f" * 64})

    try:
        derive_fireflies_meeting_access_v1(
            _dossier(configuration),
            configuration,
            policy,
            observed_at=datetime(2026, 10, 29, tzinfo=UTC),
        )
    except ValueError as error:
        assert "authority" in str(error)
    else:
        raise AssertionError("substituted access-policy authority was accepted")


def test_access_decision_digest_binds_connector_installation() -> None:
    configuration = _configuration()
    decision = derive_fireflies_meeting_access_v1(
        _dossier(configuration),
        configuration,
        _policy(configuration),
        observed_at=datetime(2026, 10, 29, tzinfo=UTC),
    )

    try:
        type(decision).model_validate(
            decision.model_copy(
                update={"connector_installation_id": "fireflies-installation-substituted"}
            ).model_dump(mode="python"),
            strict=True,
        )
    except ValueError as error:
        assert "digest" in str(error)
    else:
        raise AssertionError("substituted connector installation was accepted")
