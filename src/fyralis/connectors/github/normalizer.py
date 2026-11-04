import hashlib
import json
import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, cast

from fyralis.connectors.runtime import (
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    RawCaptureMessage,
    RawCaptureMessageV2,
    RawCaptureMessageV3,
    RawDeliveryV1,
    TrialCaptureAuthorityV1,
    TrialCaptureManifestV1,
    TrialFileCustody,
    TrialRawReceiptV1,
)
from fyralis.ingestion import (
    APPEND_COMMAND_DOMAIN_V1,
    FULL_SNAPSHOT_TOTAL_ORDER_V1,
    MESSAGE_EVIDENCE_KIND_V1,
    TICKET_EVIDENCE_KIND_V1,
    AccessAssertionV1,
    AuthorityAssertionV1,
    EvidenceKindV1,
    EvidenceSnapshotEnvelopeV1,
    EvidenceSnapshotPayloadV1,
    NormalizedEnvelopeV1,
    NormalizedRecordKindV1,
    ProducerVersionsV1,
    RawLineageV1,
    SourceGroundedPrimaryObjectClaimV1,
    TrustedGitHubAuthorityV1,
    derive_evidence_append_command_assertion_v1,
    serialize_normalized_envelope_v1,
)

from .acquisition import GitHubCollectionV1, GitHubPollOutcomeV1
from .types import (
    GitHubActorKindV1,
    GitHubActorReferenceV1,
    GitHubInstallationAuthorityV1,
    GitHubMcpIdentityAliasV1,
    GitHubPrimaryRepositoryClaimV1,
    GitHubRepositoryRelationshipV1,
    GitHubResourceKindV1,
    GitHubWorkRecordModeV1,
    GitHubWorkRecordV1,
)

GitHubResourceCaptureMessage = RawCaptureMessageV2 | RawCaptureMessageV3

_RESOURCE = re.compile(
    r"^repository:(?P<repository>[1-9][0-9]*):(?P<collection>[a-z_]+):(?P<parent>none|[1-9][0-9]*)$"
)
_ORDER = {
    GitHubResourceKindV1.ISSUE: 0,
    GitHubResourceKindV1.ISSUE_COMMENT: 1,
    GitHubResourceKindV1.PULL_REQUEST: 2,
    GitHubResourceKindV1.PULL_REQUEST_REVIEW: 3,
    GitHubResourceKindV1.PULL_REQUEST_REVIEW_COMMENT: 4,
}
_PREFIX = {
    GitHubResourceKindV1.ISSUE: "issue",
    GitHubResourceKindV1.ISSUE_COMMENT: "issue-comment",
    GitHubResourceKindV1.PULL_REQUEST: "pull-request",
    GitHubResourceKindV1.PULL_REQUEST_REVIEW: "pull-review",
    GitHubResourceKindV1.PULL_REQUEST_REVIEW_COMMENT: "pull-review-comment",
}
_MCP_WORK_COLLECTIONS = frozenset(
    {
        GitHubCollectionV1.MCP_ISSUES,
        GitHubCollectionV1.MCP_OPEN_ISSUES,
        GitHubCollectionV1.MCP_CLOSED_ISSUES,
        GitHubCollectionV1.MCP_PULL_REQUESTS,
        GitHubCollectionV1.MCP_OPEN_PULL_REQUESTS,
        GitHubCollectionV1.MCP_CLOSED_PULL_REQUESTS,
    }
)


def github_capture_configuration_digest_v1(authority: GitHubInstallationAuthorityV1) -> str:
    raw = json.dumps(
        authority.model_dump(mode="json"), ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()
    return hashlib.sha256(raw).hexdigest()


def _capture_authority(authority: GitHubInstallationAuthorityV1) -> TrialCaptureAuthorityV1:
    return TrialCaptureAuthorityV1(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        configuration_digest=github_capture_configuration_digest_v1(authority),
    )


def _resource_id(repository_id: int, collection: GitHubCollectionV1, parent: int | None) -> str:
    return f"repository:{repository_id}:{collection.value}:{parent or 'none'}"


def seal_github_poll_outcomes_v1(
    custody: TrialFileCustody,
    *,
    authority: GitHubInstallationAuthorityV1,
    outcomes: tuple[GitHubPollOutcomeV1, ...],
) -> TrialCaptureManifestV1:
    """Seal already-acquired pages locally; this performs no provider request."""
    if not authority.enabled:
        raise ValueError("GitHub installation is disabled")
    custody.bind_authority(_capture_authority(authority))
    sealed_manifest = custody.verify_sealed() if custody.is_sealed() else None
    if sealed_manifest is not None and not outcomes:
        return sealed_manifest
    resources: list[str] = []
    for outcome in outcomes:
        checkpoint = outcome.checkpoint
        if not checkpoint.complete or not outcome.pages:
            raise ValueError("GitHub capture requires a complete nonempty poll outcome")
        if checkpoint.installation_generation != authority.installation_generation:
            raise ValueError("GitHub capture installation generation does not match")
        resource = _resource_id(
            checkpoint.repository_id, checkpoint.collection, checkpoint.parent_number
        )
        if resource in resources:
            raise ValueError("GitHub capture contains a duplicate resource")
        resources.append(resource)
        existing = custody.read_resource_pages("github", resource)
        if len(existing) > len(outcome.pages):
            raise ValueError("GitHub stored capture has pages outside the supplied poll outcome")
        for index, page in enumerate(outcome.pages):
            number = index + 1
            if (
                page.installation_generation != authority.installation_generation
                or page.repository_id not in authority.allowed_repository_ids
                or page.repository_id != checkpoint.repository_id
                or page.collection is not checkpoint.collection
                or page.parent_number != checkpoint.parent_number
                or page.page_number != number
            ):
                raise ValueError("GitHub captured page does not match trusted poll outcome")
            decoded = _array_json(page.raw_response)
            if (
                tuple(decoded) != page.items
                or hashlib.sha256(page.raw_response).hexdigest() != page.raw_digest
            ):
                raise ValueError("GitHub captured page bytes do not match parsed page")
            complete = index == len(outcome.pages) - 1
            before = None if number == 1 else str(number)
            after = None if complete else str(number + 1)
            if index < len(existing):
                receipt, raw = existing[index]
                if (receipt.cursor_before, receipt.cursor_after, receipt.complete, raw) != (
                    before,
                    after,
                    complete,
                    page.raw_response,
                ):
                    raise ValueError("GitHub stored capture prefix conflicts with poll outcome")
            else:
                if sealed_manifest is not None:
                    raise ValueError("sealed GitHub capture is missing a supplied page")
                custody.commit_page(
                    source_type="github",
                    resource_id=resource,
                    cursor_before=before,
                    cursor_after=after,
                    complete=complete,
                    raw_response=page.raw_response,
                )
        if checkpoint.next_page_number != len(outcome.pages) + 1:
            raise ValueError("GitHub poll checkpoint does not match captured pages")
    if sealed_manifest is not None:
        if tuple(sorted(resources)) != sealed_manifest.resource_ids:
            raise ValueError("sealed GitHub capture resources do not match poll outcomes")
        return sealed_manifest
    return custody.seal("github", tuple(resources))


def normalize_github_capture_v1(
    custody: TrialFileCustody,
    *,
    authority: TrustedGitHubAuthorityV1,
    producer_versions: ProducerVersionsV1,
    normalized_at: datetime,
) -> tuple[NormalizationOutputV1, ...]:
    manifest = custody.verify_sealed()
    installation = authority.installation
    if (
        manifest.source_type != "github"
        or manifest.authority.tenant_id != installation.tenant_id
        or manifest.authority.source_instance_id != installation.source_instance_id
        or manifest.authority.connector_installation_id != installation.connector_installation_id
        or manifest.authority.installation_generation != installation.installation_generation
        or installation.source_type != "github"
    ):
        raise ValueError("sealed capture authority does not match trusted GitHub authority")
    if not installation.active:
        raise ValueError("GitHub installation is inactive")
    if normalized_at.tzinfo is None:
        raise ValueError("normalized_at must be timezone-aware")
    records_by_revision: dict[tuple[str, str], tuple[GitHubWorkRecordV1, _RawLineageInput]] = {}
    for receipt, raw in custody.iter_all_pages("github"):
        repository_id, collection, parent = _parse_resource_id(receipt.resource_id)
        if repository_id not in authority.allowed_repository_ids:
            raise ValueError("captured GitHub Repository is outside trusted scope")
        for item in _array_json(raw):
            record = _work_record(item, repository_id, collection, parent)
            key = (record.source_item_key, record.revision_key)
            previous = records_by_revision.get(key)
            if previous is not None:
                if previous[0] != record:
                    raise ValueError("same GitHub resource revision has different semantic content")
                continue
            records_by_revision[key] = (record, _trial_lineage(receipt))
    records = list(records_by_revision.values())
    records.sort(key=lambda pair: (_ORDER[pair[0].resource_kind], pair[0].provider_resource_id))
    return tuple(
        output
        for record, lineage in records
        for output in _outputs(record, lineage, authority, producer_versions, normalized_at)
    )


def normalize_github_resource_page_v1(
    message: RawCaptureMessage,
    raw_page: bytes,
    delivery: RawDeliveryV1,
    *,
    authority: TrustedGitHubAuthorityV1,
    producer_versions: ProducerVersionsV1,
    normalized_at: datetime,
    mcp_repositories: Mapping[int, tuple[str, str]] | None = None,
    mcp_identity_aliases: tuple[GitHubMcpIdentityAliasV1, ...] = (),
) -> tuple[NormalizationOutputV1, ...]:
    """Replay a historical V2 or current V3 GitHub resource capture."""

    if not isinstance(message, (RawCaptureMessageV2, RawCaptureMessageV3)):
        raise ValueError("GitHub resource normalization requires resource-bound raw capture")
    _validate_governed_inputs(message, raw_page, delivery, authority, normalized_at)
    repository_id, collection, parent = _parse_governed_resource(message)
    if repository_id not in authority.allowed_repository_ids:
        raise ValueError("GitHub resource context is outside trusted authority")
    semantic_page = raw_page
    if message.ingress_kind == "mcp_tool_call":
        from .mcp_ingestion import (
            github_mcp_exchange_and_actor_ids_v1,
            github_mcp_native_page_v1,
        )

        if mcp_repositories is None or repository_id not in mcp_repositories:
            raise ValueError("GitHub MCP replay requires the selected repository binding")
        exchange, actor_ids = github_mcp_exchange_and_actor_ids_v1(raw_page)
        installation = authority.installation
        if (
            exchange.tenant_id != installation.tenant_id
            or exchange.source_instance_id != installation.source_instance_id
            or exchange.connector_installation_id != installation.connector_installation_id
            or exchange.installation_generation != installation.installation_generation
            or exchange.resource_kind != message.resource_kind
            or exchange.resource_id != message.resource_id
        ):
            raise ValueError("GitHub MCP exchange authority does not match raw custody")
        owner, repository = mcp_repositories[repository_id]
        semantic_page = github_mcp_native_page_v1(
            exchange,
            repository_id=repository_id,
            owner=owner,
            repository=repository,
            collection=collection,
            parent_number=parent,
            actor_ids_by_login=actor_ids,
        )
    elif message.ingress_kind != "github_poll":
        raise ValueError("unsupported GitHub raw ingress kind")
    lineage = _RawLineageInput(
        raw_object_key=message.object_key,
        raw_digest=message.object_content_digest,
        raw_topic=delivery.stream_name,
        partition=delivery.partition,
        offset=delivery.offset,
        ingress_kind=message.ingress_kind,
        delivery_id=f"{delivery.stream_name}:{delivery.partition}:{delivery.offset}",
    )
    records: dict[tuple[str, str], GitHubWorkRecordV1] = {}
    aliases: dict[tuple[int, str, int], int] = {}
    for alias in mcp_identity_aliases:
        if alias.lookup_key in aliases:
            raise ValueError("GitHub MCP identity alias is duplicated")
        aliases[alias.lookup_key] = alias.native_provider_resource_id
    for item in _array_json(semantic_page):
        record = _work_record(item, repository_id, collection, parent, aliases=aliases)
        key = (record.source_item_key, record.revision_key)
        previous = records.get(key)
        if previous is not None and previous != record:
            raise ValueError("same GitHub resource revision has different semantic content")
        records[key] = record
    ordered = sorted(
        records.values(),
        key=lambda record: (_ORDER[record.resource_kind], record.provider_resource_id),
    )
    return tuple(
        output
        for record in ordered
        for output in _outputs(record, lineage, authority, producer_versions, normalized_at)
    )


def normalize_github_resource_page_v3(
    message: RawCaptureMessage,
    raw_page: bytes,
    delivery: RawDeliveryV1,
    *,
    authority: TrustedGitHubAuthorityV1,
    producer_versions: ProducerVersionsV1,
) -> tuple[NormalizationOutputV1, ...]:
    """Normalize current GitHub custody using its immutable acquisition time."""

    if not isinstance(message, RawCaptureMessageV3):
        raise ValueError("current GitHub normalization requires raw capture V3")
    return normalize_github_resource_page_v1(
        message,
        raw_page,
        delivery,
        authority=authority,
        producer_versions=producer_versions,
        normalized_at=message.captured_at,
    )


@dataclass(frozen=True)
class _RawLineageInput:
    raw_object_key: str
    raw_digest: str
    raw_topic: str
    partition: int
    offset: int
    ingress_kind: str
    delivery_id: str


def _trial_lineage(receipt: TrialRawReceiptV1) -> _RawLineageInput:
    return _RawLineageInput(
        raw_object_key=receipt.raw_object_key,
        raw_digest=receipt.raw_digest,
        raw_topic="direct.github.local.v1",
        partition=0,
        offset=receipt.sequence - 1,
        ingress_kind="github_poll",
        delivery_id=f"{receipt.resource_id}:{receipt.sequence}:{receipt.raw_digest}",
    )


def _outputs(
    record: GitHubWorkRecordV1,
    lineage: _RawLineageInput,
    authority: TrustedGitHubAuthorityV1,
    versions: ProducerVersionsV1,
    normalized_at: datetime,
) -> tuple[NormalizationOutputV1, ...]:
    outputs = [
        _output(
            record,
            lineage,
            authority,
            versions,
            normalized_at,
            source_item_key=record.source_item_key,
            content=record.semantic_content,
            author_locator=(
                None if record.actor is None else f"github:user:{record.actor.reference_value}"
            ),
            attributes=record.source_attributes,
        )
    ]
    fact = _provider_fact_projection(record)
    if fact is not None:
        source_item_key, content, attributes = fact
        outputs.append(
            _output(
                record,
                lineage,
                authority,
                versions,
                normalized_at,
                source_item_key=source_item_key,
                content=content,
                author_locator=None,
                attributes=attributes,
            )
        )
    return tuple(outputs)


def _output(
    record: GitHubWorkRecordV1,
    lineage: _RawLineageInput,
    authority: TrustedGitHubAuthorityV1,
    versions: ProducerVersionsV1,
    normalized_at: datetime,
    *,
    source_item_key: str,
    content: str,
    author_locator: str | None,
    attributes: tuple[tuple[str, str], ...],
) -> NormalizationOutputV1:
    installation = authority.installation
    access = next(
        (
            item.access
            for item in authority.accepted_repository_access
            if item.repository_id == record.repository_id
        ),
        None,
    )
    if access is None:
        raise ValueError("GitHub Repository has no trusted access assertion")
    command = derive_evidence_append_command_assertion_v1(
        installation, source_item_key=source_item_key, revision_key=record.revision_key
    )
    claim = record.primary_repository_claim
    envelope = NormalizedEnvelopeV1(
        EvidenceSnapshotEnvelopeV1(
            schema_version=1,
            record_kind=NormalizedRecordKindV1.EVIDENCE_SNAPSHOT,
            authority_assertion=AuthorityAssertionV1(
                tenant_id=installation.tenant_id,
                source_instance_id=installation.source_instance_id,
                connector_installation_id=installation.connector_installation_id,
                installation_generation=installation.installation_generation,
                source_type="github",
            ),
            raw_lineage=RawLineageV1(
                raw_object_key=lineage.raw_object_key,
                raw_content_digest_algorithm="sha256",
                raw_content_digest=lineage.raw_digest,
                raw_topic=lineage.raw_topic,
                partition=lineage.partition,
                offset=lineage.offset,
                ingress_kind=lineage.ingress_kind,
                delivery_id=lineage.delivery_id,
            ),
            producer_versions=versions,
            command_domain=APPEND_COMMAND_DOMAIN_V1,
            command_id_assertion=str(command.command_id),
            normalized_at=normalized_at,
            payload=EvidenceSnapshotPayloadV1(
                operation="upsert_snapshot",
                source_item_key=source_item_key,
                revision_key=record.revision_key,
                predecessor_revision_key=None,
                revision_order=None
                if record.source_updated_at is None
                else _micros(record.source_updated_at),
                revision_capability=FULL_SNAPSHOT_TOTAL_ORDER_V1,
                kind=_evidence_kind(record.resource_kind),
                content=content,
                source_created_at=record.source_created_at,
                source_updated_at=record.source_updated_at,
                author_locator=author_locator,
                source_locator=record.source_locator,
                access_assertion=AccessAssertionV1(
                    tenant_id=access.tenant_id, required_compartments=access.required_compartments
                ),
                attributes=attributes,
                primary_object_claim=SourceGroundedPrimaryObjectClaimV1(
                    claim_kind=claim.claim_kind,
                    relationship=cast(Any, claim.relationship.value),
                    object_kind="repository",
                    reference_namespace="github.repository.id",
                    reference_value=str(claim.reference_value),
                ),
            ),
        )
    )
    return NormalizationOutputV1(
        stream_name=(
            "normalized.github.local.v1"
            if lineage.raw_topic == "direct.github.local.v1"
            else "fyralis.v1.normalized.github"
        ),
        kind=NormalizationOutputKindV1.NORMALIZED_ENVELOPE,
        message_key=command.command_basis_digest,
        payload=serialize_normalized_envelope_v1(envelope),
    )


def _provider_fact_projection(
    record: GitHubWorkRecordV1,
) -> tuple[str, str, tuple[tuple[str, str], ...]] | None:
    attributes = dict(record.source_attributes)
    if record.resource_kind in {
        GitHubResourceKindV1.ISSUE,
        GitHubResourceKindV1.PULL_REQUEST,
    }:
        number = attributes["github_number"]
        state = attributes["github_state"]
        label = "issue" if record.resource_kind is GitHubResourceKindV1.ISSUE else "pull request"
        return (
            f"{record.source_item_key}/provider-lifecycle",
            "\n".join(
                (
                    f"GitHub {label} #{number} provider lifecycle",
                    f"Repository ID: {record.repository_id}",
                    f"State: {state}",
                )
            ),
            (("github_number", number), ("github_state", state)),
        )
    if record.resource_kind is GitHubResourceKindV1.PULL_REQUEST_REVIEW:
        parent = attributes["github_parent_number"]
        state = attributes["github_review_state"]
        commit = attributes["github_commit_sha"]
        return (
            f"{record.source_item_key}/provider-disposition",
            "\n".join(
                (
                    f"GitHub pull request #{parent} submitted review disposition",
                    f"Repository ID: {record.repository_id}",
                    f"State: {state}",
                    f"Commit: {commit}",
                )
            ),
            (
                ("github_commit_sha", commit),
                ("github_parent_number", parent),
                ("github_review_state", state),
            ),
        )
    return None


def _work_record(
    item: dict[str, object],
    repository: int,
    collection: GitHubCollectionV1,
    parent: int | None,
    *,
    aliases: Mapping[tuple[int, str, int], int] | None = None,
) -> GitHubWorkRecordV1:
    actor = _actor(item.get("user"))
    attributes: tuple[tuple[str, str], ...]
    if collection in {
        GitHubCollectionV1.WORK_ITEMS,
        GitHubCollectionV1.OPEN_WORK_ITEMS,
        GitHubCollectionV1.CLOSED_WORK_ITEMS,
    } | _MCP_WORK_COLLECTIONS:
        number = _positive(item.get("number"), "work item number")
        mcp_identity = item.get("_fyralis_mcp_identity")
        if mcp_identity is None:
            resource_identity = str(_positive(item.get("id"), "resource ID"))
        elif mcp_identity == f"{repository}:{number}":
            resource_identity = str(mcp_identity)
        else:
            raise ValueError("GitHub MCP work identity does not match repository and number")
        title = _text(item.get("title"), "work item title")
        state = _text(item.get("state"), "work item state").casefold()
        body = _nullable(item.get("body"), "work item body")
        labels = _labels(item.get("labels"))
        created = _timestamp(item.get("created_at"), "work item created time")
        updated = _timestamp(item.get("updated_at"), "work item updated time")
        pull = type(item.get("pull_request")) is dict
        kind = GitHubResourceKindV1.PULL_REQUEST if pull else GitHubResourceKindV1.ISSUE
        if mcp_identity is not None:
            alias_kind = "pull_request" if pull else "issue"
            native_identity = (aliases or {}).get((repository, alias_kind, number))
            if native_identity is not None:
                resource_identity = str(native_identity)
        relationship = (
            GitHubRepositoryRelationshipV1.PR_TARGETS_REPOSITORY
            if pull
            else GitHubRepositoryRelationshipV1.ISSUE_BELONGS_TO_REPOSITORY
        )
        content = _render(
            f"{'Pull request' if pull else 'Issue'} #{number}: {title}",
            repository,
            actor,
            (("State", state), ("Labels", ", ".join(labels) or "none")),
            "Description",
            body,
        )
        attributes = (
            ("github_labels", ",".join(labels)),
            ("github_number", str(number)),
            ("github_state", state),
        )
        locator = f"github:repository:{repository}:{'pull' if pull else 'issue'}:{number}"
    elif collection is GitHubCollectionV1.ISSUE_COMMENTS:
        resource_identity = str(_positive(item.get("id"), "resource ID"))
        number = _locator_number(item.get("issue_url"), "issue URL")
        if parent is not None and parent != number:
            raise ValueError("GitHub issue comment does not match its custody parent")
        body = _text(item.get("body"), "issue comment body")
        created = _timestamp(item.get("created_at"), "issue comment created time")
        updated = _timestamp(item.get("updated_at"), "issue comment updated time")
        kind = GitHubResourceKindV1.ISSUE_COMMENT
        relationship = GitHubRepositoryRelationshipV1.COMMENT_BELONGS_TO_REPOSITORY
        content = _render(f"Issue comment on #{number}", repository, actor, (), "Comment", body)
        attributes = (("github_parent_number", str(number)),)
        locator = f"github:repository:{repository}:issue-comment:{resource_identity}"
    elif collection is GitHubCollectionV1.REVIEW_COMMENTS:
        resource_identity = str(_positive(item.get("id"), "resource ID"))
        number = _locator_number(item.get("pull_request_url"), "pull request URL")
        if parent is not None and parent != number:
            raise ValueError("GitHub review comment does not match its custody parent")
        body = _text(item.get("body"), "review comment body")
        created = _timestamp(item.get("created_at"), "review comment created time")
        updated = _timestamp(item.get("updated_at"), "review comment updated time")
        path = _text(item.get("path"), "review comment path")
        line = _positive(item.get("line"), "review comment line")
        kind = GitHubResourceKindV1.PULL_REQUEST_REVIEW_COMMENT
        relationship = GitHubRepositoryRelationshipV1.REVIEW_COMMENT_BELONGS_TO_REPOSITORY
        content = _render(
            f"Pull request #{number} inline review comment",
            repository,
            actor,
            (("Location", f"{path}:{line}"),),
            "Comment",
            body,
        )
        attributes = (
            ("github_line", str(line)),
            ("github_parent_number", str(number)),
            ("github_path", path),
        )
        locator = f"github:repository:{repository}:review-comment:{resource_identity}"
    else:
        resource_identity = str(_positive(item.get("id"), "resource ID"))
        if parent is None:
            raise ValueError("GitHub pull review requires its parent pull number")
        body = _nullable(item.get("body"), "pull review body")
        state = _text(item.get("state"), "pull review state").casefold()
        submitted = _timestamp(item.get("submitted_at"), "pull review submitted time")
        commit = _commit(item.get("commit_id"))
        created = updated = submitted
        kind = GitHubResourceKindV1.PULL_REQUEST_REVIEW
        relationship = GitHubRepositoryRelationshipV1.REVIEW_BELONGS_TO_REPOSITORY
        content = _render(
            f"Pull request #{parent} submitted review",
            repository,
            actor,
            (("State", state), ("Commit", commit)),
            "Review",
            body or "No review body provided.",
        )
        attributes = (
            ("github_commit_sha", commit),
            ("github_parent_number", str(parent)),
            ("github_review_state", state),
        )
        locator = f"github:repository:{repository}:pull-review:{resource_identity}"
    revision = updated.astimezone(UTC).isoformat(timespec="microseconds")
    return GitHubWorkRecordV1(
        resource_kind=kind,
        record_mode=GitHubWorkRecordModeV1.MUTABLE_SNAPSHOT,
        provider_resource_id=resource_identity,
        source_item_key=_source_key(kind, resource_identity),
        repository_id=repository,
        revision_key=revision,
        semantic_content=unicodedata.normalize("NFC", content),
        source_created_at=created,
        source_updated_at=updated,
        source_locator=locator,
        actor=actor,
        primary_repository_claim=GitHubPrimaryRepositoryClaimV1(
            relationship=relationship, reference_value=repository
        ),
        source_attributes=attributes,
    )


def _render(
    heading: str,
    repository: int,
    actor: GitHubActorReferenceV1 | None,
    fields: tuple[tuple[str, str], ...],
    label: str,
    body: str,
) -> str:
    who = "unknown" if actor is None else f"github:user:{actor.reference_value}"
    return "\n".join(
        (
            heading,
            f"Repository ID: {repository}",
            f"Author: {who}",
            *(f"{key}: {value}" for key, value in fields),
            "",
            f"{label}:",
            body,
        )
    )


def _source_key(kind: GitHubResourceKindV1, value: str) -> str:
    if kind in {GitHubResourceKindV1.ISSUE, GitHubResourceKindV1.PULL_REQUEST} and ":" in value:
        repository, number = value.split(":", 1)
        return f"{_PREFIX[kind]}-v2/{repository}/{number}"
    return f"{_PREFIX[kind]}/{value}"


def _evidence_kind(kind: GitHubResourceKindV1) -> EvidenceKindV1:
    return (
        TICKET_EVIDENCE_KIND_V1
        if kind in {GitHubResourceKindV1.ISSUE, GitHubResourceKindV1.PULL_REQUEST}
        else MESSAGE_EVIDENCE_KIND_V1
    )


def _array_json(raw: bytes) -> list[dict[str, object]]:
    def reject(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate GitHub response field")
            result[key] = value
        return result

    try:
        value = json.loads(raw, object_pairs_hook=reject)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise ValueError("malformed GitHub response JSON") from error
    if type(value) is not list or any(type(item) is not dict for item in value):
        raise ValueError("malformed GitHub response page")
    return cast(list[dict[str, object]], value)


def _parse_resource_id(value: str) -> tuple[int, GitHubCollectionV1, int | None]:
    match = _RESOURCE.fullmatch(value)
    if match is None:
        raise ValueError("malformed GitHub capture resource identity")
    try:
        collection = GitHubCollectionV1(match.group("collection"))
    except ValueError as error:
        raise ValueError("unsupported GitHub capture collection") from error
    parent = match.group("parent")
    return int(match.group("repository")), collection, None if parent == "none" else int(parent)


def _parse_governed_resource(
    message: GitHubResourceCaptureMessage,
) -> tuple[int, GitHubCollectionV1, int | None]:
    parts = message.resource_id.split("/")
    if len(parts) != 4 or parts[0] != "repository":
        raise ValueError("malformed GitHub resource context")
    try:
        repository = int(parts[1])
        collection = GitHubCollectionV1(parts[2])
        parent = None if parts[3] == "none" else int(parts[3])
    except ValueError as error:
        raise ValueError("malformed GitHub resource context") from error
    if repository < 1 or (parent is not None and parent < 1):
        raise ValueError("malformed GitHub resource context")
    if message.resource_kind != f"github_{collection.value}":
        raise ValueError("GitHub resource kind does not match resource context")
    return repository, collection, parent


def _validate_governed_inputs(
    message: GitHubResourceCaptureMessage,
    raw_page: bytes,
    delivery: RawDeliveryV1,
    authority: TrustedGitHubAuthorityV1,
    normalized_at: datetime,
) -> None:
    installation = authority.installation
    if not installation.active:
        raise ValueError("GitHub installation is inactive")
    if message.installation_generation != installation.installation_generation:
        raise ValueError("raw capture installation generation is stale")
    if (
        message.tenant_id != installation.tenant_id
        or message.source_instance_id != installation.source_instance_id
        or message.connector_installation_id != installation.connector_installation_id
        or installation.source_type != "github"
    ):
        raise ValueError("raw capture authority does not match trusted GitHub authority")
    if message.stream_name != delivery.stream_name:
        raise ValueError("raw capture stream does not match delivery")
    if hashlib.sha256(raw_page).hexdigest() != message.object_content_digest:
        raise ValueError("raw page digest does not match custody message")
    if len(raw_page) != message.object_content_length:
        raise ValueError("raw page length does not match custody message")
    if normalized_at.tzinfo is None:
        raise ValueError("normalized_at must be timezone-aware")


def _positive(value: object, label: str) -> int:
    if type(value) is not int or value < 1:
        raise ValueError(f"malformed GitHub {label}")
    return value


def _text(value: object, label: str) -> str:
    if type(value) is not str or not value.strip() or len(value) > 1_000_000:
        raise ValueError(f"malformed GitHub {label}")
    return unicodedata.normalize("NFC", value)


def _nullable(value: object, label: str) -> str:
    if value is None:
        return ""
    if type(value) is not str or len(value) > 1_000_000:
        raise ValueError(f"malformed GitHub {label}")
    return unicodedata.normalize("NFC", value)


def _timestamp(value: object, label: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(_text(value, label))
    except ValueError as error:
        raise ValueError(f"malformed GitHub {label}") from error
    if parsed.tzinfo is None:
        raise ValueError(f"timezone-naive GitHub {label}")
    return parsed


def _actor(value: object) -> GitHubActorReferenceV1 | None:
    if value is None:
        return None
    if type(value) is not dict:
        raise ValueError("malformed GitHub actor")
    kind = {
        "user": GitHubActorKindV1.USER,
        "bot": GitHubActorKindV1.BOT,
        "mannequin": GitHubActorKindV1.MANNEQUIN,
        "organization": GitHubActorKindV1.ORGANIZATION,
    }.get(_text(value.get("type"), "actor type").casefold(), GitHubActorKindV1.UNKNOWN)
    return GitHubActorReferenceV1(
        actor_kind=kind, reference_value=_positive(value.get("id"), "actor ID")
    )


def _labels(value: object) -> tuple[str, ...]:
    if type(value) is not list:
        raise ValueError("malformed GitHub labels")
    labels = []
    for item in value:
        if type(item) is not dict:
            raise ValueError("malformed GitHub label")
        labels.append(_text(item.get("name"), "label name"))
    return tuple(sorted(set(labels)))


def _locator_number(value: object, label: str) -> int:
    part = _text(value, label).rstrip("/").rsplit("/", 1)[-1]
    if not part.isascii() or not part.isdecimal() or part.startswith("0"):
        raise ValueError(f"malformed GitHub {label}")
    return int(part)


def _commit(value: object) -> str:
    text = _text(value, "commit SHA")
    if len(text) != 40 or any(char not in "0123456789abcdef" for char in text):
        raise ValueError("malformed GitHub commit SHA")
    return text


def _micros(value: datetime) -> int:
    delta = value.astimezone(UTC) - datetime(1970, 1, 1, tzinfo=UTC)
    return (delta.days * 86_400 + delta.seconds) * 1_000_000 + delta.microseconds
