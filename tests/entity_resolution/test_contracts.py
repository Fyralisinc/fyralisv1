import pytest
from pydantic import ValidationError

from fyralis.entity_resolution import (
    DEFAULT_SOURCE_IDENTITY_PROFILES,
    GITHUB_IDENTITY_PROFILE,
    GITHUB_IDENTITY_PROFILE_V2,
    JIRA_PROJECT_PROFILE,
    JIRA_PROJECT_PROFILE_V2,
    JIRA_PROJECT_PROFILE_V3,
    SLACK_USER_PROFILE,
    SLACK_USER_PROFILE_V2,
    ExtractionMethod,
    MentionObservationInput,
    NativeIdentityRule,
    NativeIdentitySyntax,
    RecordExtractionRequest,
    SourceIdentityProfile,
    SourceIdentityProfileCatalog,
    SourceIdentityProfileNotFound,
    extraction_id_for,
    extraction_request_digest,
    mention_observation_id_for,
    source_identity_profile_digest,
)
from fyralis.foundation import EvidenceId, PrincipalContext, PrincipalId, SourceInstanceId, TenantId
from fyralis.objects import Mention, ObjectKind, SourceReferenceInput


def _native_observation() -> MentionObservationInput:
    return MentionObservationInput(
        mention=Mention(text="<@U123>", start=0, end=7),
        extraction_method=ExtractionMethod.SOURCE_NATIVE,
        extractor_id="fyralis.slack-native",
        extractor_version="1",
        candidate_kinds=(ObjectKind.PERSON,),
        native_reference=SourceReferenceInput(
            source_instance_id=SourceInstanceId("slack-acme"),
            namespace="user_id",
            value="U123",
        ),
        source_rule_id="slack-user-token",
        source_annotation_digest="b" * 64,
    )


def _request(*observations: MentionObservationInput) -> RecordExtractionRequest:
    return RecordExtractionRequest(
        tenant_id=TenantId("tenant-a"),
        evidence_id=EvidenceId("evidence-a"),
        source_profile_id="slack-user",
        source_profile_version=1,
        pipeline_version="entity-extraction-v1",
        configuration_digest="a" * 64,
        principal=PrincipalContext(
            tenant_id=TenantId("tenant-a"),
            principal_id=PrincipalId("ingestion"),
            compartments=frozenset(),
            policy_version=1,
        ),
        observations=observations,
    )


def test_default_profiles_are_versioned_mapping_free_and_deterministic() -> None:
    identities = [
        (profile.profile_id, profile.profile_version)
        for profile in DEFAULT_SOURCE_IDENTITY_PROFILES.profiles
    ]

    assert identities == sorted(identities)
    assert DEFAULT_SOURCE_IDENTITY_PROFILES.get("slack-user", 1) == SLACK_USER_PROFILE
    assert DEFAULT_SOURCE_IDENTITY_PROFILES.for_source_type("github") == (
        GITHUB_IDENTITY_PROFILE,
        GITHUB_IDENTITY_PROFILE_V2,
    )
    assert DEFAULT_SOURCE_IDENTITY_PROFILES.for_source_type("jira") == (
        JIRA_PROJECT_PROFILE,
        JIRA_PROJECT_PROFILE_V2,
        JIRA_PROJECT_PROFILE_V3,
    )
    assert DEFAULT_SOURCE_IDENTITY_PROFILES.for_source_type("slack") == (
        SLACK_USER_PROFILE,
        SLACK_USER_PROFILE_V2,
    )
    assert JIRA_PROJECT_PROFILE.profile_version == 1
    assert len(JIRA_PROJECT_PROFILE.native_rules) == 1
    assert JIRA_PROJECT_PROFILE_V2.profile_version == 2
    assert len(JIRA_PROJECT_PROFILE_V2.native_rules) == 2
    assert JIRA_PROJECT_PROFILE_V3.profile_version == 3
    assert GITHUB_IDENTITY_PROFILE_V2.profile_version == 2
    assert SLACK_USER_PROFILE_V2.profile_version == 2
    assert all(
        "object_id" not in profile.model_dump_json()
        and "threshold" not in profile.model_dump_json()
        for profile in DEFAULT_SOURCE_IDENTITY_PROFILES.profiles
    )
    assert source_identity_profile_digest(SLACK_USER_PROFILE) == (
        source_identity_profile_digest(SLACK_USER_PROFILE.model_copy())
    )
    with pytest.raises(SourceIdentityProfileNotFound):
        DEFAULT_SOURCE_IDENTITY_PROFILES.get("missing", 1)


def test_profile_catalog_rejects_conflicting_versions() -> None:
    changed = SLACK_USER_PROFILE.model_copy(update={"parser_version": "changed"})

    with pytest.raises(ValueError, match="conflicting definitions"):
        SourceIdentityProfileCatalog((SLACK_USER_PROFILE, changed))


def test_native_rule_requires_stable_kinds_and_authoritative_promotion() -> None:
    with pytest.raises(ValidationError, match="stably ordered"):
        NativeIdentityRule(
            rule_id="mixed",
            syntax=NativeIdentitySyntax.ATTRIBUTE_ANNOTATIONS,
            selector="identity_annotations.v1",
            namespace="entity_id",
            allowed_kinds=(ObjectKind.SYSTEM, ObjectKind.PROJECT),
            identity_bearing=True,
        )
    with pytest.raises(ValidationError, match="identity-bearing"):
        NativeIdentityRule(
            rule_id="unsafe",
            syntax=NativeIdentitySyntax.ATTRIBUTE_ANNOTATIONS,
            selector="identity_annotations.v1",
            namespace="display_name",
            allowed_kinds=(ObjectKind.PERSON,),
            identity_bearing=False,
            single_identifier_promotion_eligible=True,
        )


def test_source_native_and_generic_observation_authority_is_closed() -> None:
    native = _native_observation()
    generic = MentionObservationInput(
        mention=Mention(text="Maya Chen", start=0, end=9),
        extraction_method=ExtractionMethod.GENERIC,
        extractor_id="generic-control",
        extractor_version="1",
        candidate_kinds=(ObjectKind.PERSON,),
    )

    assert native.native_reference is not None
    assert generic.native_reference is None
    invalid_native = native.model_dump()
    invalid_native["native_reference"] = None
    with pytest.raises(ValidationError, match="require reference, rule and digest"):
        MentionObservationInput.model_validate(invalid_native)
    with pytest.raises(ValidationError, match="cannot claim source-native authority"):
        MentionObservationInput(
            mention=generic.mention,
            extraction_method=ExtractionMethod.GENERIC,
            extractor_id=generic.extractor_id,
            extractor_version=generic.extractor_version,
            candidate_kinds=generic.candidate_kinds,
            native_reference=native.native_reference,
        )


def test_extraction_payload_identity_is_exact_and_ordered() -> None:
    observation = _native_observation()
    request = _request(observation)
    profile_digest = source_identity_profile_digest(SLACK_USER_PROFILE)
    extraction_id = extraction_id_for("tenant-a", "extract-evidence-a")

    assert extraction_request_digest(request, profile_digest) == extraction_request_digest(
        request.model_copy(), profile_digest
    )
    assert mention_observation_id_for(extraction_id, 0, observation) == (
        mention_observation_id_for(extraction_id, 0, observation.model_copy())
    )
    assert mention_observation_id_for(extraction_id, 0, observation) != (
        mention_observation_id_for(extraction_id, 1, observation)
    )
    with pytest.raises(ValidationError, match="cannot repeat"):
        _request(observation, observation)


def test_profile_contract_rejects_rule_reordering() -> None:
    first, second = GITHUB_IDENTITY_PROFILE.native_rules

    with pytest.raises(ValidationError, match="stably ordered"):
        SourceIdentityProfile(
            profile_id="github-reordered",
            profile_version=1,
            source_type="github",
            parser_id="parser",
            parser_version="1",
            normalizer_version="1",
            native_rules=(second, first),
        )
