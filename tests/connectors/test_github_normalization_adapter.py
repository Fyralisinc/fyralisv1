import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from fyralis.connectors.github import (
    GitHubAcquisitionCheckpointV1,
    GitHubCollectionV1,
    GitHubPollOutcomeV1,
    GitHubRawPageV1,
    normalize_github_capture_v1,
    seal_github_poll_outcomes_v1,
)
from fyralis.connectors.runtime import TrialCustodyConflict, TrialFileCustody
from fyralis.evidence import (
    EvidenceKind,
    RevisionCapability,
    SourceDescriptor,
    canonical_evidence_candidate_bytes,
)
from fyralis.foundation import AccessLabel, SourceInstanceId, TenantId
from fyralis.ingestion import (
    AdaptedEvidenceCommandV1,
    AdapterRejectionReasonV1,
    EvidenceCommandFingerprintV1,
    EvidenceCommandReplayClassificationV1,
    ProducerVersionsV1,
    TrustedGitHubAuthorityV1,
    TrustedGitHubRepositoryAccessV1,
    TrustedSourceAuthorityV1,
    adapt_github_snapshot_v1,
    classify_evidence_command_replay_v1,
    derive_evidence_append_command_v1,
    deserialize_normalized_envelope,
)
from tests.connectors.test_github_acquisition_runtime import authority

FIXTURES = Path(__file__).parent / "fixtures" / "github" / "normalization_v1"
NOW = datetime(2026, 9, 16, 12, 30, tzinfo=UTC)


def fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def trusted(*, generation: int = 7) -> TrustedGitHubAuthorityV1:
    tenant = TenantId("tenant-synthetic")
    return TrustedGitHubAuthorityV1(
        installation=TrustedSourceAuthorityV1(
            active=True,
            tenant_id=tenant,
            source_instance_id=SourceInstanceId("github:synthetic"),
            connector_installation_id="installation-synthetic",
            installation_generation=generation,
            source_type="github",
        ),
        allowed_repository_ids=(501, 902),
        accepted_repository_access=(
            TrustedGitHubRepositoryAccessV1(
                repository_id=501,
                access=AccessLabel(
                    tenant_id=tenant,
                    required_compartments=frozenset({"github.repository:501"}),
                ),
            ),
            TrustedGitHubRepositoryAccessV1(
                repository_id=902,
                access=AccessLabel(
                    tenant_id=tenant,
                    required_compartments=frozenset({"github.repository:902"}),
                ),
            ),
        ),
    )


def versions() -> ProducerVersionsV1:
    return ProducerVersionsV1(
        connector_version="github-provider-free-v1",
        parser_version="github-rest-v1",
        normalizer_version="github-work-v1",
    )


def descriptor() -> SourceDescriptor:
    return SourceDescriptor(
        source_instance_id=SourceInstanceId("github:synthetic"),
        tenant_id=TenantId("tenant-synthetic"),
        descriptor_version=1,
        source_type="github",
        semantic_role="github work history",
        authority_notes="synthetic exact GitHub identities",
        freshness_notes="provider-free sealed capture",
        revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    )


def page(
    name: str,
    collection: GitHubCollectionV1,
    *,
    repository_id: int = 501,
    parent_number: int | None = None,
    generation: int = 7,
) -> GitHubRawPageV1:
    raw = fixture(name)
    decoded = json.loads(raw)
    assert isinstance(decoded, list)
    return GitHubRawPageV1(
        installation_generation=generation,
        repository_id=repository_id,
        collection=collection,
        parent_number=parent_number,
        page_number=1,
        items=tuple(decoded),
        raw_response=raw,
        raw_digest=hashlib.sha256(raw).hexdigest(),
    )


def outcome(value: GitHubRawPageV1) -> GitHubPollOutcomeV1:
    return GitHubPollOutcomeV1(
        pages=(value,),
        checkpoint=GitHubAcquisitionCheckpointV1(
            installation_generation=value.installation_generation,
            repository_id=value.repository_id,
            collection=value.collection,
            parent_number=value.parent_number,
            next_page_number=2,
            complete=True,
            last_page_digest=value.raw_digest,
        ),
        resource_count=len(value.items),
    )


def sealed(tmp_path: Path, outcomes: tuple[GitHubPollOutcomeV1, ...]) -> TrialFileCustody:
    custody = TrialFileCustody(tmp_path / "capture")
    seal_github_poll_outcomes_v1(custody, authority=authority(), outcomes=outcomes)
    return custody


def normalized(tmp_path: Path, outcomes: tuple[GitHubPollOutcomeV1, ...]):
    custody = sealed(tmp_path, outcomes)
    return normalize_github_capture_v1(
        custody,
        authority=trusted(),
        producer_versions=versions(),
        normalized_at=NOW,
    )


def test_sealed_capture_normalizes_initial_work_corpus_deterministically(tmp_path: Path) -> None:
    outputs = normalized(
        tmp_path,
        (
            outcome(page("work_items.json", GitHubCollectionV1.WORK_ITEMS)),
            outcome(page("issue_comments.json", GitHubCollectionV1.ISSUE_COMMENTS)),
            outcome(
                page(
                    "pull_reviews.json",
                    GitHubCollectionV1.PULL_REVIEWS,
                    parent_number=94,
                )
            ),
            outcome(page("review_comments.json", GitHubCollectionV1.REVIEW_COMMENTS)),
        ),
    )
    assert len(outputs) == 8
    envelopes = tuple(deserialize_normalized_envelope(item.payload) for item in outputs)
    assert [item.root.payload.source_item_key for item in envelopes] == [
        "issue/81001",
        "issue/81001/provider-lifecycle",
        "issue-comment/33001",
        "pull-request/94001",
        "pull-request/94001/provider-lifecycle",
        "pull-review/44001",
        "pull-review/44001/provider-disposition",
        "pull-review-comment/55001",
    ]
    pr = envelopes[3].root.payload
    assert pr.content.startswith("Pull request #94: Café retry policy")
    assert "Labels: payments, reliability" in pr.content
    assert pr.author_locator == "github:user:78241"
    assert pr.primary_object_claim.object_kind == "repository"
    assert pr.primary_object_claim.reference_namespace == "github.repository.id"
    assert pr.primary_object_claim.reference_value == "501"
    assert pr.source_updated_at == datetime(2026, 9, 15, 12, 5, tzinfo=UTC)

    lifecycle = envelopes[4].root.payload
    assert lifecycle.content == (
        "GitHub pull request #94 provider lifecycle\nRepository ID: 501\nState: closed"
    )
    assert lifecycle.author_locator is None
    assert dict(lifecycle.attributes) == {
        "github_number": "94",
        "github_state": "closed",
    }

    disposition = envelopes[6].root.payload
    assert disposition.content.startswith("GitHub pull request #94 submitted review disposition\n")
    assert "State: approved" in disposition.content
    assert disposition.author_locator is None

    replay = normalize_github_capture_v1(
        sealed(tmp_path, ()),
        authority=trusted(),
        producer_versions=versions(),
        normalized_at=NOW,
    )
    assert replay == outputs


@pytest.mark.parametrize(
    "collection",
    (GitHubCollectionV1.OPEN_WORK_ITEMS, GitHubCollectionV1.CLOSED_WORK_ITEMS),
)
def test_exact_history_work_collections_share_work_item_semantics(
    tmp_path: Path, collection: GitHubCollectionV1
) -> None:
    outputs = normalized(
        tmp_path / collection.value,
        (outcome(page("work_items.json", collection)),),
    )
    assert {
        deserialize_normalized_envelope(item.payload).root.payload.source_item_key
        for item in outputs
    } == {
        "issue/81001",
        "issue/81001/provider-lifecycle",
        "pull-request/94001",
        "pull-request/94001/provider-lifecycle",
    }


def test_parent_scoped_comment_must_match_custody_parent(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="custody parent"):
        normalized(
            tmp_path,
            (
                outcome(
                    page(
                        "issue_comments.json",
                        GitHubCollectionV1.ISSUE_COMMENTS,
                        parent_number=82,
                    )
                ),
            ),
        )


def test_adapter_produces_stable_evidence_and_keeps_wire_bytes_separate(tmp_path: Path) -> None:
    outputs = normalized(
        tmp_path, (outcome(page("work_items.json", GitHubCollectionV1.WORK_ITEMS)),)
    )
    envelope = next(
        value
        for value in map(lambda item: deserialize_normalized_envelope(item.payload), outputs)
        if value.root.payload.source_item_key == "pull-request/94001"
    )
    adapted = adapt_github_snapshot_v1(
        envelope, authority=trusted(), active_descriptor=descriptor()
    )
    assert isinstance(adapted, AdaptedEvidenceCommandV1)
    assert adapted.candidate.kind is EvidenceKind.TICKET
    assert adapted.candidate.source_item_key == "pull-request/94001"
    assert dict(adapted.candidate.attributes)["native_signal_type"] == (
        "github.pull_request.authored_content"
    )
    assert adapted.candidate.attributes[-5:] == (
        ("source_primary_claim_kind", "source_grounded_primary_object"),
        ("source_primary_object_kind", "repository"),
        ("source_primary_reference_namespace", "github.repository.id"),
        ("source_primary_reference_value", "501"),
        ("source_primary_relationship", "pr_targets_repository"),
    )
    assert outputs[0].payload != canonical_evidence_candidate_bytes(adapted.candidate)


def test_trusted_adapter_separates_authored_reports_from_provider_facts(tmp_path: Path) -> None:
    outputs = normalized(
        tmp_path,
        (
            outcome(page("work_items.json", GitHubCollectionV1.WORK_ITEMS)),
            outcome(
                page(
                    "pull_reviews.json",
                    GitHubCollectionV1.PULL_REVIEWS,
                    parent_number=94,
                )
            ),
            outcome(page("issue_comments.json", GitHubCollectionV1.ISSUE_COMMENTS)),
            outcome(page("review_comments.json", GitHubCollectionV1.REVIEW_COMMENTS)),
        ),
    )
    signal_types = {}
    for output in outputs:
        envelope = deserialize_normalized_envelope(output.payload)
        adapted = adapt_github_snapshot_v1(
            envelope, authority=trusted(), active_descriptor=descriptor()
        )
        assert isinstance(adapted, AdaptedEvidenceCommandV1)
        signal_types[adapted.candidate.source_item_key] = dict(adapted.candidate.attributes)[
            "native_signal_type"
        ]

    assert signal_types == {
        "issue/81001": "github.issue.authored_content",
        "issue/81001/provider-lifecycle": "github.issue.provider_lifecycle",
        "issue-comment/33001": "github.issue_comment.authored_content",
        "pull-request/94001": "github.pull_request.authored_content",
        "pull-request/94001/provider-lifecycle": "github.pull_request.provider_lifecycle",
        "pull-review/44001": "github.pull_request_review.authored_content",
        "pull-review/44001/provider-disposition": (
            "github.pull_request_review.provider_disposition"
        ),
        "pull-review-comment/55001": ("github.pull_request_review_comment.authored_content"),
    }


def test_adapter_rejects_forged_provider_fact_content(tmp_path: Path) -> None:
    output = next(
        item
        for item in normalized(
            tmp_path,
            (outcome(page("work_items.json", GitHubCollectionV1.WORK_ITEMS)),),
        )
        if deserialize_normalized_envelope(item.payload).root.payload.source_item_key
        == "issue/81001/provider-lifecycle"
    )
    envelope = deserialize_normalized_envelope(output.payload)
    payload = envelope.root.payload.model_copy(
        update={"content": "GitHub issue #81 provider lifecycle\nState: closed"}
    )
    forged = envelope.model_copy(
        update={"root": envelope.root.model_copy(update={"payload": payload})}
    )

    rejected = adapt_github_snapshot_v1(forged, authority=trusted(), active_descriptor=descriptor())

    assert rejected.reason is AdapterRejectionReasonV1.NATIVE_SIGNAL_SEMANTICS_MISMATCH


def test_raw_payload_volatility_does_not_change_evidence_bytes(tmp_path: Path) -> None:
    original = json.loads(fixture("work_items.json"))
    assert isinstance(original, list)
    volatile = [
        {**item, "comments": 999, "html_url": "https://volatile.invalid"} for item in original
    ]
    raw = json.dumps(volatile, ensure_ascii=False, indent=2).encode()
    volatile_page = page("work_items.json", GitHubCollectionV1.WORK_ITEMS)
    volatile_page = GitHubRawPageV1(
        **{
            **volatile_page.__dict__,
            "items": tuple(volatile),
            "raw_response": raw,
            "raw_digest": hashlib.sha256(raw).hexdigest(),
        }
    )
    first = normalized(
        tmp_path / "first", (outcome(page("work_items.json", GitHubCollectionV1.WORK_ITEMS)),)
    )
    second = normalized(tmp_path / "second", (outcome(volatile_page),))
    assert first[0].payload != second[0].payload
    first_candidate = adapt_github_snapshot_v1(
        deserialize_normalized_envelope(first[0].payload),
        authority=trusted(),
        active_descriptor=descriptor(),
    )
    second_candidate = adapt_github_snapshot_v1(
        deserialize_normalized_envelope(second[0].payload),
        authority=trusted(),
        active_descriptor=descriptor(),
    )
    assert isinstance(first_candidate, AdaptedEvidenceCommandV1)
    assert isinstance(second_candidate, AdaptedEvidenceCommandV1)
    assert canonical_evidence_candidate_bytes(first_candidate.candidate) == (
        canonical_evidence_candidate_bytes(second_candidate.candidate)
    )


def test_same_revision_different_semantics_is_a_command_payload_conflict(tmp_path: Path) -> None:
    first = json.loads(fixture("work_items.json"))
    assert isinstance(first, list)
    changed = [{**first[0], "title": "Different semantic title"}, first[1]]
    raw = json.dumps(changed, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    changed_page = page("work_items.json", GitHubCollectionV1.WORK_ITEMS)
    changed_page = GitHubRawPageV1(
        **{
            **changed_page.__dict__,
            "items": tuple(changed),
            "raw_response": raw,
            "raw_digest": hashlib.sha256(raw).hexdigest(),
        }
    )
    candidates = []
    for root, raw_page in (
        (tmp_path / "one", page("work_items.json", GitHubCollectionV1.WORK_ITEMS)),
        (tmp_path / "two", changed_page),
    ):
        output = next(
            item
            for item in normalized(root, (outcome(raw_page),))
            if deserialize_normalized_envelope(item.payload).root.payload.source_item_key
            == "pull-request/94001"
        )
        adapted = adapt_github_snapshot_v1(
            deserialize_normalized_envelope(output.payload),
            authority=trusted(),
            active_descriptor=descriptor(),
        )
        assert isinstance(adapted, AdaptedEvidenceCommandV1)
        candidates.append(adapted)
    first_adapted, changed_adapted = candidates
    assert first_adapted.command_id == changed_adapted.command_id
    classification = classify_evidence_command_replay_v1(
        EvidenceCommandFingerprintV1(
            command_id=first_adapted.command_id,
            command_basis=derive_evidence_append_command_v1(
                trusted().installation, first_adapted.candidate
            ).basis,
            command_basis_digest=first_adapted.command_basis_digest,
            candidate_digest=first_adapted.candidate_digest,
        ),
        EvidenceCommandFingerprintV1(
            command_id=changed_adapted.command_id,
            command_basis=derive_evidence_append_command_v1(
                trusted().installation, changed_adapted.candidate
            ).basis,
            command_basis_digest=changed_adapted.command_basis_digest,
            candidate_digest=changed_adapted.candidate_digest,
        ),
    )
    assert classification is EvidenceCommandReplayClassificationV1.COMMAND_PAYLOAD_CONFLICT


def test_capture_rejects_generation_mismatch_and_same_position_conflict(tmp_path: Path) -> None:
    custody = TrialFileCustody(tmp_path / "capture")
    with pytest.raises(ValueError, match="generation"):
        seal_github_poll_outcomes_v1(
            custody,
            authority=authority(),
            outcomes=(
                outcome(page("work_items.json", GitHubCollectionV1.WORK_ITEMS, generation=8)),
            ),
        )

    good = outcome(page("work_items.json", GitHubCollectionV1.WORK_ITEMS))
    seal_github_poll_outcomes_v1(custody, authority=authority(), outcomes=(good,))
    with pytest.raises(TrialCustodyConflict):
        custody.commit_page(
            source_type="github",
            resource_id="repository:501:work_items:none",
            cursor_before=None,
            cursor_after=None,
            complete=True,
            raw_response=b"[]",
        )


def test_sealed_capture_retry_verifies_the_supplied_outcome(tmp_path: Path) -> None:
    custody = TrialFileCustody(tmp_path / "capture")
    original = outcome(page("work_items.json", GitHubCollectionV1.WORK_ITEMS))
    manifest = seal_github_poll_outcomes_v1(custody, authority=authority(), outcomes=(original,))
    assert (
        seal_github_poll_outcomes_v1(custody, authority=authority(), outcomes=(original,))
        == manifest
    )

    changed_items = json.loads(fixture("work_items.json"))
    assert isinstance(changed_items, list)
    changed_items[0]["title"] = "Conflicting sealed retry"
    raw = json.dumps(changed_items, separators=(",", ":")).encode()
    changed_page = GitHubRawPageV1(
        **{
            **original.pages[0].__dict__,
            "items": tuple(changed_items),
            "raw_response": raw,
            "raw_digest": hashlib.sha256(raw).hexdigest(),
        }
    )
    with pytest.raises(ValueError, match="stored capture prefix conflicts"):
        seal_github_poll_outcomes_v1(
            custody, authority=authority(), outcomes=(outcome(changed_page),)
        )


def test_adapter_rejects_stale_authority_and_reserved_source_attributes(tmp_path: Path) -> None:
    output = normalized(
        tmp_path, (outcome(page("work_items.json", GitHubCollectionV1.WORK_ITEMS)),)
    )[0]
    envelope = deserialize_normalized_envelope(output.payload)
    stale = adapt_github_snapshot_v1(
        envelope, authority=trusted(generation=8), active_descriptor=descriptor()
    )
    assert stale.reason == "stale_installation_generation"

    payload = envelope.root.payload.model_copy(
        update={"attributes": (("SOURCE_PRIMARY_reference_value", "forged"),)}
    )
    forged = envelope.model_copy(
        update={"root": envelope.root.model_copy(update={"payload": payload})}
    )
    rejected = adapt_github_snapshot_v1(forged, authority=trusted(), active_descriptor=descriptor())
    assert rejected.reason == "reserved_attribute_namespace_collision"

    payload = envelope.root.payload.model_copy(
        update={"attributes": (("native_signal_type", "forged"),)}
    )
    forged = envelope.model_copy(
        update={"root": envelope.root.model_copy(update={"payload": payload})}
    )
    rejected = adapt_github_snapshot_v1(forged, authority=trusted(), active_descriptor=descriptor())
    assert rejected.reason == "reserved_attribute_namespace_collision"


def test_adapter_rejects_a_kind_relationship_mismatch(tmp_path: Path) -> None:
    output = normalized(
        tmp_path, (outcome(page("work_items.json", GitHubCollectionV1.WORK_ITEMS)),)
    )[0]
    envelope = deserialize_normalized_envelope(output.payload)
    claim = envelope.root.payload.primary_object_claim.model_copy(
        update={"relationship": "review_belongs_to_repository"}
    )
    payload = envelope.root.payload.model_copy(update={"primary_object_claim": claim})
    forged = envelope.model_copy(
        update={"root": envelope.root.model_copy(update={"payload": payload})}
    )

    rejected = adapt_github_snapshot_v1(forged, authority=trusted(), active_descriptor=descriptor())
    assert rejected.reason is AdapterRejectionReasonV1.PRIMARY_OBJECT_CLAIM_MISMATCH

    payload = envelope.root.payload.model_copy(
        update={"source_item_key": "issue/81001/provider-disposition"}
    )
    forged = envelope.model_copy(
        update={"root": envelope.root.model_copy(update={"payload": payload})}
    )
    rejected = adapt_github_snapshot_v1(forged, authority=trusted(), active_descriptor=descriptor())
    assert rejected.reason is AdapterRejectionReasonV1.PRIMARY_OBJECT_CLAIM_MISMATCH


def test_same_display_login_never_merges_exact_github_actors(tmp_path: Path) -> None:
    outputs = normalized(
        tmp_path, (outcome(page("work_items.json", GitHubCollectionV1.WORK_ITEMS)),)
    )
    authors = {
        envelope.root.payload.source_item_key: envelope.root.payload.author_locator
        for envelope in map(lambda item: deserialize_normalized_envelope(item.payload), outputs)
    }
    assert authors == {
        "issue/81001": "github:user:78242",
        "issue/81001/provider-lifecycle": None,
        "pull-request/94001": "github:user:78241",
        "pull-request/94001/provider-lifecycle": None,
    }


def test_normalization_fixtures_are_immutable_and_sanitized() -> None:
    manifest = json.loads(fixture("manifest.json"))
    assert isinstance(manifest, dict)
    files = manifest["files"]
    assert isinstance(files, dict)
    for name, digest in files.items():
        assert isinstance(name, str) and isinstance(digest, str)
        assert hashlib.sha256(fixture(name)).hexdigest() == digest
    joined = b"".join(fixture(name) for name in sorted(files))
    assert b"api.github.com" not in joined
    assert b"github.com/" not in joined
    assert b"ghs_" not in joined
