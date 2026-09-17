import json
from datetime import UTC, datetime

from fyralis.entity_resolution import (
    GITHUB_IDENTITY_PROFILE,
    GITHUB_IDENTITY_PROFILE_V2,
    JIRA_PROJECT_PROFILE,
    SLACK_USER_PROFILE,
    SLACK_USER_PROFILE_V2,
    ExtractionDiagnosticCode,
    ExtractionMethod,
    GenericMentionProposal,
    RuleBasedEnglishMentionExtractor,
    extract_candidate_mentions,
)
from fyralis.evidence import EvidenceCandidate, EvidenceKind
from fyralis.foundation import AccessLabel, SourceInstanceId, TenantId
from fyralis.objects import Mention, ObjectKind, SourceReferenceInput


def _candidate(
    content: str,
    *,
    source: str = "slack-acme",
    attributes: tuple[tuple[str, str], ...] = (),
) -> EvidenceCandidate:
    tenant = TenantId("tenant-a")
    instant = datetime(2026, 9, 3, 12, 0, tzinfo=UTC)
    return EvidenceCandidate(
        tenant_id=tenant,
        source_instance_id=SourceInstanceId(source),
        source_item_key="item-1",
        revision_key="1",
        revision_order=1,
        kind=EvidenceKind.MESSAGE,
        content=content,
        source_created_at=instant,
        source_updated_at=instant,
        source_locator=f"test://{source}/item-1",
        access=AccessLabel(tenant_id=tenant),
        attributes=attributes,
    )


def test_token_profiles_extract_exact_native_spans_and_values() -> None:
    slack = extract_candidate_mentions(
        _candidate("<@U123|Maya Singh> approved."),
        SLACK_USER_PROFILE,
    )
    jira = extract_candidate_mentions(
        _candidate("ATLAS-42 is ready.", source="jira-acme"),
        JIRA_PROJECT_PROFILE,
    )

    assert [(item.mention.text, item.native_reference.value) for item in slack.observations] == [
        ("<@U123|Maya Singh>", "U123")
    ]
    assert [(item.mention.text, item.native_reference.value) for item in jira.observations] == [
        ("ATLAS-42", "ATLAS")
    ]
    assert slack.observations[0].extraction_method == ExtractionMethod.SOURCE_NATIVE
    assert slack.diagnostics[0].code == ExtractionDiagnosticCode.OVERLAPPING_GENERIC_DROPPED


def test_structured_annotation_is_exact_and_rejects_wrong_canonical_span() -> None:
    annotation = json.dumps(
        [
            {
                "namespace": "user_id",
                "value": "gh-17",
                "surface": "@octavia",
                "start": 0,
                "end": 8,
            }
        ],
        separators=(",", ":"),
    )
    valid = extract_candidate_mentions(
        _candidate(
            "@octavia approved.",
            source="github-acme",
            attributes=(("identity_annotations.v1", annotation),),
        ),
        GITHUB_IDENTITY_PROFILE,
    )
    invalid = extract_candidate_mentions(
        _candidate(
            "@octavia approved.",
            source="github-acme",
            attributes=(("identity_annotations.v1", annotation.replace('"end":8', '"end":7')),),
        ),
        GITHUB_IDENTITY_PROFILE,
    )

    assert valid.observations[0].mention == Mention(text="@octavia", start=0, end=8)
    assert valid.observations[0].native_reference is not None
    assert valid.observations[0].native_reference.value == "gh-17"
    assert invalid.observations == ()
    assert invalid.diagnostics[0].code == (
        ExtractionDiagnosticCode.NATIVE_ANNOTATION_SPAN_REJECTED
    )


def test_verified_email_is_tenant_scoped_and_supersedes_overlapping_local_id() -> None:
    slack_annotation = json.dumps(
        [
            {
                "namespace": "verified_email",
                "value": "Maya.Chen@Acme.COM",
                "surface": "<@U100>",
                "start": 0,
                "end": 7,
            }
        ],
        separators=(",", ":"),
    )
    github_annotation = slack_annotation.replace(
        '"surface":"<@U100>","start":0,"end":7',
        '"surface":"@maya","start":0,"end":5',
    )

    slack = extract_candidate_mentions(
        _candidate(
            "<@U100> approved.",
            attributes=(("identity_annotations.v1", slack_annotation),),
        ),
        SLACK_USER_PROFILE_V2,
    )
    github = extract_candidate_mentions(
        _candidate(
            "@maya approved.",
            source="github-acme",
            attributes=(("identity_annotations.v1", github_annotation),),
        ),
        GITHUB_IDENTITY_PROFILE_V2,
    )

    assert len(slack.observations) == 1
    assert len(github.observations) == 1
    assert slack.observations[0].native_reference == github.observations[0].native_reference
    assert slack.observations[0].native_reference == SourceReferenceInput(
        source_instance_id="__tenant_identity__",
        namespace="verified_email",
        value="maya.chen@acme.com",
    )
    assert ExtractionDiagnosticCode.DUPLICATE_OBSERVATION_DROPPED in {
        item.code for item in slack.diagnostics
    }


def test_malformed_native_attributes_are_a_bounded_nonbinding_outcome() -> None:
    result = extract_candidate_mentions(
        _candidate(
            "@octavia approved.",
            source="github-acme",
            attributes=(("identity_annotations.v1", "not-json"),),
        ),
        GITHUB_IDENTITY_PROFILE,
    )

    assert result.observations == ()
    assert len(result.diagnostics) == 1
    assert result.diagnostics[0].code == (
        ExtractionDiagnosticCode.MALFORMED_NATIVE_ANNOTATIONS
    )


def test_provider_free_generic_control_preserves_type_uncertainty_and_false_negatives() -> None:
    extractor = RuleBasedEnglishMentionExtractor()

    assert extractor.extract("Maya Chen approved Atlas.") == (
        GenericMentionProposal(
            mention=Mention(text="Maya Chen", start=0, end=9),
            candidate_kinds=(ObjectKind.PERSON,),
        ),
        GenericMentionProposal(
            mention=Mention(text="Atlas", start=19, end=24),
            candidate_kinds=(ObjectKind.PROJECT,),
        ),
    )
    assert extractor.extract("Mercury is unavailable.")[0].candidate_kinds == (
        ObjectKind.PROJECT,
        ObjectKind.SYSTEM,
    )
    assert extractor.extract("Deployment may start Friday.") == ()
    assert extractor.extract("The Jordan river is rising.") == ()


class _OverlappingGenericExtractor:
    extractor_id = "overlap-test"
    extractor_version = "1"

    def extract(self, content: str) -> tuple[GenericMentionProposal, ...]:
        del content
        return (
            GenericMentionProposal(
                mention=Mention(text="Atlas", start=0, end=5),
                candidate_kinds=(ObjectKind.PROJECT,),
            ),
            GenericMentionProposal(
                mention=Mention(text="Atlas Platform", start=0, end=14),
                candidate_kinds=(ObjectKind.PROJECT,),
            ),
        )


def test_reconciliation_is_deterministic_and_prefers_longer_generic_span() -> None:
    first = extract_candidate_mentions(
        _candidate("Atlas Platform is delayed."),
        SLACK_USER_PROFILE,
        _OverlappingGenericExtractor(),
    )
    second = extract_candidate_mentions(
        _candidate("Atlas Platform is delayed."),
        SLACK_USER_PROFILE,
        _OverlappingGenericExtractor(),
    )

    assert first == second
    assert tuple(item.mention.text for item in first.observations) == ("Atlas Platform",)
    assert first.diagnostics[0].code == ExtractionDiagnosticCode.OVERLAPPING_GENERIC_DROPPED


def test_source_annotation_digest_changes_with_canonical_evidence_bytes() -> None:
    first = extract_candidate_mentions(_candidate("<@U123> approved."), SLACK_USER_PROFILE)
    changed = extract_candidate_mentions(
        _candidate("<@U123> approved!"),
        SLACK_USER_PROFILE,
    )

    assert first.observations[0].source_annotation_digest != (
        changed.observations[0].source_annotation_digest
    )
