from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest

from fyralis.entity_resolution.promotion_lineage import (
    CONSERVATIVE_FALLBACK_FAMILY,
    DEFAULT_SOURCE_EVIDENCE_PROFILES,
    PromotionLineageError,
    PromotionLineageResolver,
    SourceEvidenceProfile,
    SourceEvidenceProfileCatalog,
)
from fyralis.evidence import Evidence, EvidenceCandidate, EvidenceKind
from fyralis.foundation import AccessLabel, EvidenceId, SourceInstanceId, TenantId


def _evidence(
    source_instance: str,
    source_item: str,
    *,
    lineage: str | None = None,
) -> Evidence:
    tenant_id = TenantId("tenant-1")
    attributes = () if lineage is None else (("evidence_lineage.v1", lineage),)
    candidate = EvidenceCandidate(
        tenant_id=tenant_id,
        source_instance_id=SourceInstanceId(source_instance),
        source_item_key=source_item,
        revision_key="1",
        revision_order=1,
        kind=EvidenceKind.MESSAGE,
        content="Project Atlas is ready",
        source_locator=f"https://example.test/{source_item}",
        access=AccessLabel(tenant_id=tenant_id),
        attributes=attributes,
    )
    return Evidence(
        evidence_id=EvidenceId(f"evidence-{source_instance}-{source_item}"),
        evidence_sequence=1,
        source_descriptor_version=1,
        candidate=candidate,
        stable_payload_digest="a" * 64,
        recorded_at=datetime(2026, 9, 19, tzinfo=UTC),
    )


def _lineage(root: str = "jira:ticket:ATLAS-1") -> str:
    return json.dumps(
        {
            "schema_version": 1,
            "upstream_root_id": root,
            "upstream_source_type": "jira",
            "automation_ancestry": ["automation:bridge-1"],
        }
    )


def test_trusted_bot_copies_across_apps_collapse_to_one_root() -> None:
    resolver = PromotionLineageResolver(DEFAULT_SOURCE_EVIDENCE_PROFILES)

    slack = resolver.resolve(_evidence("slack-1", "message-1", lineage=_lineage()), "slack")
    github = resolver.resolve(_evidence("github-1", "comment-1", lineage=_lineage()), "github")

    assert slack.independence_root_id == github.independence_root_id
    assert slack.source_family_id == github.source_family_id == "origin:jira"
    assert slack.trusted and github.trusted


def test_distinct_app_fallbacks_are_distinct_roots_but_one_conservative_family() -> None:
    resolver = PromotionLineageResolver(DEFAULT_SOURCE_EVIDENCE_PROFILES)

    slack = resolver.resolve(_evidence("slack-1", "message-1"), "slack")
    jira = resolver.resolve(_evidence("jira-1", "ticket-1"), "jira")

    assert slack.independence_root_id != jira.independence_root_id
    assert slack.source_family_id == jira.source_family_id == CONSERVATIVE_FALLBACK_FAMILY
    assert not slack.trusted and not jira.trusted


def test_revisions_of_one_source_item_have_a_stable_fallback_root() -> None:
    resolver = PromotionLineageResolver(DEFAULT_SOURCE_EVIDENCE_PROFILES)
    first = _evidence("slack-1", "message-1")
    revised = first.model_copy(
        update={
            "evidence_id": EvidenceId("evidence-revision-2"),
            "candidate": first.candidate.model_copy(update={"revision_key": "2"}),
        }
    )

    assert (
        resolver.resolve(first, "slack").independence_root_id
        == resolver.resolve(revised, "slack").independence_root_id
    )


@pytest.mark.parametrize(
    "lineage",
    (
        "not-json",
        "[]",
        '{"schema_version":2,"upstream_root_id":"jira:1","upstream_source_type":"jira"}',
        '{"schema_version":1,"upstream_root_id":"bad root","upstream_source_type":"jira"}',
    ),
)
def test_malformed_trusted_lineage_fails_closed(lineage: str) -> None:
    resolver = PromotionLineageResolver(DEFAULT_SOURCE_EVIDENCE_PROFILES)

    with pytest.raises(PromotionLineageError):
        resolver.resolve(_evidence("slack-1", "message-1", lineage=lineage), "slack")


def test_untrusted_profile_ignores_a_lineage_shaped_attribute() -> None:
    profiles = SourceEvidenceProfileCatalog(
        (
            SourceEvidenceProfile(
                profile_id="untrusted",
                profile_version=1,
                source_type="email",
                source_family_id="email",
                reliability_class_id="untrusted",
                maximum_positive_micro_nats=0,
            ),
        )
    )
    result = PromotionLineageResolver(profiles).resolve(
        _evidence("email-1", "mail-1", lineage=_lineage("forged:root")),
        "email",
    )

    assert not result.trusted
    assert result.source_family_id == CONSERVATIVE_FALLBACK_FAMILY
    assert result.independence_root_id.startswith("fallback:")


def test_unknown_sources_get_zero_support_conservative_profiles() -> None:
    profile = DEFAULT_SOURCE_EVIDENCE_PROFILES.select_for_source_type("new-app")

    assert profile.maximum_positive_micro_nats == 0
    assert profile.source_family_id == CONSERVATIVE_FALLBACK_FAMILY
    assert profile.trusted_lineage_selector is None


def test_profile_catalog_digest_is_order_invariant() -> None:
    profiles = DEFAULT_SOURCE_EVIDENCE_PROFILES.profiles
    reordered = SourceEvidenceProfileCatalog(tuple(reversed(profiles)))

    assert reordered.digest == DEFAULT_SOURCE_EVIDENCE_PROFILES.digest
