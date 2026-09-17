from __future__ import annotations

import hashlib
from collections import defaultdict

from fyralis.entity_resolution.errors import SourceIdentityProfileNotFound
from fyralis.entity_resolution.types import (
    NativeIdentityRule,
    NativeIdentitySyntax,
    SourceIdentityProfile,
)
from fyralis.objects import ObjectKind


class SourceIdentityProfileCatalog:
    def __init__(
        self,
        profiles: tuple[SourceIdentityProfile, ...],
        *,
        allow_generic_source_types: bool = False,
    ) -> None:
        by_identity: dict[tuple[str, int], SourceIdentityProfile] = {}
        by_source_type: dict[str, list[SourceIdentityProfile]] = defaultdict(list)
        for profile in profiles:
            identity = (profile.profile_id, profile.profile_version)
            existing = by_identity.get(identity)
            if existing is not None and existing != profile:
                raise ValueError("source identity profile identity has conflicting definitions")
            by_identity[identity] = profile
            by_source_type[profile.source_type].append(profile)
        self._profiles = tuple(
            sorted(by_identity.values(), key=lambda item: (item.profile_id, item.profile_version))
        )
        self._by_identity = by_identity
        self._by_source_type = {
            source_type: tuple(
                sorted(items, key=lambda item: (item.profile_id, item.profile_version))
            )
            for source_type, items in by_source_type.items()
        }
        self._allow_generic_source_types = allow_generic_source_types

    @property
    def profiles(self) -> tuple[SourceIdentityProfile, ...]:
        return self._profiles

    def get(self, profile_id: str, profile_version: int) -> SourceIdentityProfile:
        profile = self._by_identity.get((profile_id, profile_version))
        if profile is None:
            raise SourceIdentityProfileNotFound(
                f"unknown source identity profile {profile_id} version {profile_version}"
            )
        return profile

    def for_source_type(self, source_type: str) -> tuple[SourceIdentityProfile, ...]:
        return self._by_source_type.get(source_type, ())

    def select_for_source_type(self, source_type: str) -> SourceIdentityProfile:
        """Choose the newest explicit profile or a deterministic generic runtime profile."""

        profiles = self.for_source_type(source_type)
        if profiles:
            return max(profiles, key=lambda item: (item.profile_version, item.profile_id))
        if not self._allow_generic_source_types:
            raise SourceIdentityProfileNotFound(
                f"no source identity profile for source type {source_type}"
            )
        profile = SourceIdentityProfile(
            profile_id=(
                "runtime-generic-"
                + hashlib.sha256(source_type.encode("utf-8")).hexdigest()[:24]
            ),
            profile_version=1,
            source_type=source_type,
            parser_id="fyralis.no-native-parser",
            parser_version="1",
            normalizer_version="evidence-content-v1",
        )
        self._by_identity[(profile.profile_id, profile.profile_version)] = profile
        self._by_source_type[source_type] = (profile,)
        return profile


SLACK_USER_PROFILE = SourceIdentityProfile(
    profile_id="slack-user",
    profile_version=1,
    source_type="slack",
    parser_id="fyralis.slack-native",
    parser_version="1",
    normalizer_version="evidence-content-v1",
    native_rules=(
        NativeIdentityRule(
            rule_id="slack-user-token",
            syntax=NativeIdentitySyntax.TOKEN_PATTERN,
            selector=r"<@(?P<value>[A-Z0-9]+)(?:\|[^>]+)?>",
            namespace="user_id",
            allowed_kinds=(ObjectKind.PERSON,),
            identity_bearing=True,
            single_identifier_promotion_eligible=True,
        ),
    ),
)

SLACK_USER_PROFILE_V2 = SourceIdentityProfile(
    profile_id="slack-user",
    profile_version=2,
    source_type="slack",
    parser_id="fyralis.slack-native",
    parser_version="2",
    normalizer_version="evidence-content-v1",
    native_rules=(
        NativeIdentityRule(
            rule_id="slack-user-token",
            syntax=NativeIdentitySyntax.TOKEN_PATTERN,
            selector=r"<@(?P<value>[A-Z0-9]+)(?:\|[^>]+)?>",
            namespace="user_id",
            allowed_kinds=(ObjectKind.PERSON,),
            identity_bearing=True,
            single_identifier_promotion_eligible=True,
        ),
        NativeIdentityRule(
            rule_id="slack-verified-email-annotation",
            syntax=NativeIdentitySyntax.ATTRIBUTE_ANNOTATIONS,
            selector="identity_annotations.v1",
            namespace="verified_email",
            allowed_kinds=(ObjectKind.PERSON,),
            identity_bearing=True,
            single_identifier_promotion_eligible=True,
        ),
    ),
)

JIRA_PROJECT_PROFILE = SourceIdentityProfile(
    profile_id="jira-project",
    profile_version=1,
    source_type="jira",
    parser_id="fyralis.jira-native",
    parser_version="1",
    normalizer_version="evidence-content-v1",
    native_rules=(
        NativeIdentityRule(
            rule_id="jira-project-key",
            syntax=NativeIdentitySyntax.TOKEN_PATTERN,
            selector=r"(?<![A-Z0-9])(?P<value>[A-Z][A-Z0-9]+)-[0-9]+(?![A-Z0-9])",
            namespace="project_key",
            allowed_kinds=(ObjectKind.PROJECT,),
            identity_bearing=True,
            single_identifier_promotion_eligible=True,
        ),
    ),
)

JIRA_PROJECT_PROFILE_V2 = SourceIdentityProfile(
    profile_id="jira-project",
    profile_version=2,
    source_type="jira",
    parser_id="fyralis.jira-native",
    parser_version="2",
    normalizer_version="evidence-content-v1",
    native_rules=(
        NativeIdentityRule(
            rule_id="jira-project-annotation",
            syntax=NativeIdentitySyntax.ATTRIBUTE_ANNOTATIONS,
            selector="identity_annotations.v1",
            namespace="project_key",
            allowed_kinds=(ObjectKind.PROJECT,),
            identity_bearing=True,
            single_identifier_promotion_eligible=True,
        ),
        NativeIdentityRule(
            rule_id="jira-project-key",
            syntax=NativeIdentitySyntax.TOKEN_PATTERN,
            selector=r"(?<![A-Z0-9])(?P<value>[A-Z][A-Z0-9]+)-[0-9]+(?![A-Z0-9])",
            namespace="project_key",
            allowed_kinds=(ObjectKind.PROJECT,),
            identity_bearing=True,
            single_identifier_promotion_eligible=True,
        ),
    ),
)

JIRA_PROJECT_PROFILE_V3 = SourceIdentityProfile(
    profile_id="jira-project",
    profile_version=3,
    source_type="jira",
    parser_id="fyralis.jira-native",
    parser_version="3",
    normalizer_version="evidence-content-v1",
    native_rules=(
        NativeIdentityRule(
            rule_id="jira-project-annotation",
            syntax=NativeIdentitySyntax.ATTRIBUTE_ANNOTATIONS,
            selector="identity_annotations.v1",
            namespace="project_key",
            allowed_kinds=(ObjectKind.PROJECT,),
            identity_bearing=True,
            single_identifier_promotion_eligible=True,
        ),
        NativeIdentityRule(
            rule_id="jira-project-key",
            syntax=NativeIdentitySyntax.TOKEN_PATTERN,
            selector=r"(?<![A-Z0-9])(?P<value>[A-Z][A-Z0-9]+)-[0-9]+(?![A-Z0-9])",
            namespace="project_key",
            allowed_kinds=(ObjectKind.PROJECT,),
            identity_bearing=True,
            single_identifier_promotion_eligible=True,
        ),
        NativeIdentityRule(
            rule_id="jira-verified-project-annotation",
            syntax=NativeIdentitySyntax.ATTRIBUTE_ANNOTATIONS,
            selector="identity_annotations.v1",
            namespace="verified_project_id",
            allowed_kinds=(ObjectKind.PROJECT,),
            identity_bearing=True,
            single_identifier_promotion_eligible=True,
        ),
    ),
)

GITHUB_IDENTITY_PROFILE = SourceIdentityProfile(
    profile_id="github-identity",
    profile_version=1,
    source_type="github",
    parser_id="fyralis.github-native",
    parser_version="1",
    normalizer_version="evidence-content-v1",
    native_rules=(
        NativeIdentityRule(
            rule_id="github-repository-id-annotation",
            syntax=NativeIdentitySyntax.ATTRIBUTE_ANNOTATIONS,
            selector="identity_annotations.v1",
            namespace="repository_id",
            allowed_kinds=(ObjectKind.PROJECT,),
            identity_bearing=True,
            single_identifier_promotion_eligible=True,
        ),
        NativeIdentityRule(
            rule_id="github-user-id-annotation",
            syntax=NativeIdentitySyntax.ATTRIBUTE_ANNOTATIONS,
            selector="identity_annotations.v1",
            namespace="user_id",
            allowed_kinds=(ObjectKind.PERSON,),
            identity_bearing=True,
            single_identifier_promotion_eligible=True,
        ),
    ),
)

GITHUB_IDENTITY_PROFILE_V2 = SourceIdentityProfile(
    profile_id="github-identity",
    profile_version=2,
    source_type="github",
    parser_id="fyralis.github-native",
    parser_version="2",
    normalizer_version="evidence-content-v1",
    native_rules=(
        *GITHUB_IDENTITY_PROFILE.native_rules,
        NativeIdentityRule(
            rule_id="github-verified-email-annotation",
            syntax=NativeIdentitySyntax.ATTRIBUTE_ANNOTATIONS,
            selector="identity_annotations.v1",
            namespace="verified_email",
            allowed_kinds=(ObjectKind.PERSON,),
            identity_bearing=True,
            single_identifier_promotion_eligible=True,
        ),
        NativeIdentityRule(
            rule_id="github-verified-project-annotation",
            syntax=NativeIdentitySyntax.ATTRIBUTE_ANNOTATIONS,
            selector="identity_annotations.v1",
            namespace="verified_project_id",
            allowed_kinds=(ObjectKind.PROJECT,),
            identity_bearing=True,
            single_identifier_promotion_eligible=True,
        ),
    ),
)

GENERIC_DOCUMENT_PROFILE = SourceIdentityProfile(
    profile_id="generic-document",
    profile_version=1,
    source_type="document",
    parser_id="fyralis.no-native-parser",
    parser_version="1",
    normalizer_version="evidence-content-v1",
)

DEFAULT_SOURCE_IDENTITY_PROFILES = SourceIdentityProfileCatalog(
    (
        GENERIC_DOCUMENT_PROFILE,
        GITHUB_IDENTITY_PROFILE,
        GITHUB_IDENTITY_PROFILE_V2,
        JIRA_PROJECT_PROFILE,
        JIRA_PROJECT_PROFILE_V2,
        JIRA_PROJECT_PROFILE_V3,
        SLACK_USER_PROFILE,
        SLACK_USER_PROFILE_V2,
    )
)
