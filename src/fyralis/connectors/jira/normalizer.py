import hashlib
import json
from datetime import UTC, datetime
from typing import Any, cast

from fyralis.connectors.runtime.types import (
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    RawCaptureMessage,
    RawCaptureMessageV2,
    RawCaptureMessageV3,
    RawDeliveryV1,
)
from fyralis.ingestion import (
    APPEND_COMMAND_DOMAIN_V1,
    FULL_SNAPSHOT_TOTAL_ORDER_V1,
    MESSAGE_EVIDENCE_KIND_V1,
    TICKET_EVIDENCE_KIND_V1,
    AccessAssertionV1,
    AccessScopeKindV1,
    AccessStateV1,
    AccessTransitionEnvelopeV1,
    AccessTransitionPayloadV1,
    AuthorityAssertionV1,
    EvidenceSnapshotEnvelopeV1,
    EvidenceSnapshotPayloadV1,
    NormalizedEnvelopeV1,
    NormalizedRecordKindV1,
    ProducerVersionsV1,
    RawLineageV1,
    SourceGroundedPrimaryObjectClaimV1,
    TrustedJiraAuthorityV1,
    derive_evidence_append_command_assertion_v1,
    serialize_normalized_envelope_v1,
)

from .observation import deserialize_jira_known_issue_observation_v1
from .reconciliation import (
    deserialize_jira_reconciliation_request_v1,
    plan_jira_reconciliation_v1,
)

JiraResourceCaptureMessage = RawCaptureMessageV2 | RawCaptureMessageV3

_RICH_ISSUE_FIELDS = {
    "assignee",
    "comment",
    "created",
    "description",
    "issuetype",
    "labels",
    "priority",
    "project",
    "reporter",
    "status",
    "summary",
    "updated",
}


def normalize_jira_raw_page_v1(
    message: RawCaptureMessage,
    *,
    raw_page: bytes,
    delivery: RawDeliveryV1,
    authority: TrustedJiraAuthorityV1,
    producer_versions: ProducerVersionsV1,
    normalized_at: datetime,
) -> tuple[NormalizationOutputV1, ...]:
    """Normalize one already-custodied Jira page without provider or canonical writes."""

    _validate_inputs(message, raw_page, delivery, authority, normalized_at)
    page = _decode_page(raw_page)
    outputs: list[NormalizationOutputV1] = []
    for raw_issue in cast(list[object], page["issues"]):
        issue = _exact_object(raw_issue, {"id", "key", "fields"}, "issue")
        fields = _exact_object(
            issue["fields"], {"project", "created", "updated", "description"}, "fields"
        )
        project = _exact_object(fields["project"], {"id"}, "project")
        issue_id = _nonblank(issue["id"], "issue ID")
        issue_key = _nonblank(issue["key"], "issue key")
        project_id = _nonblank(project["id"], "project ID")
        if project_id not in authority.allowed_project_ids:
            raise ValueError("Jira project is outside trusted scope")
        access = next(
            (
                item.access
                for item in authority.accepted_project_access
                if item.project_id == project_id
            ),
            None,
        )
        if access is None:
            raise ValueError("Jira project has no trusted access assertion")
        created_at = _timestamp(fields["created"], "created timestamp")
        updated_at = _timestamp(fields["updated"], "updated timestamp")
        revision_key = updated_at.astimezone(UTC).isoformat(timespec="microseconds")
        if fields["description"] is None:
            outputs.append(_empty_description_control(message, issue_id, revision_key))
            continue
        content = _adf_text(fields["description"])
        if not content.strip():
            outputs.append(_empty_description_control(message, issue_id, revision_key))
            continue
        command = derive_evidence_append_command_assertion_v1(
            authority.installation,
            source_item_key=issue_id,
            revision_key=revision_key,
        )
        envelope = NormalizedEnvelopeV1(
            EvidenceSnapshotEnvelopeV1(
                schema_version=1,
                record_kind=NormalizedRecordKindV1.EVIDENCE_SNAPSHOT,
                authority_assertion=AuthorityAssertionV1(
                    tenant_id=authority.installation.tenant_id,
                    source_instance_id=authority.installation.source_instance_id,
                    connector_installation_id=authority.installation.connector_installation_id,
                    installation_generation=authority.installation.installation_generation,
                    source_type=authority.installation.source_type,
                ),
                raw_lineage=RawLineageV1(
                    raw_object_key=message.object_key,
                    raw_content_digest_algorithm="sha256",
                    raw_content_digest=message.object_content_digest,
                    raw_topic=delivery.stream_name,
                    partition=delivery.partition,
                    offset=delivery.offset,
                    ingress_kind=message.ingress_kind,
                    delivery_id=f"{delivery.stream_name}:{delivery.partition}:{delivery.offset}",
                ),
                producer_versions=producer_versions,
                command_domain=APPEND_COMMAND_DOMAIN_V1,
                command_id_assertion=str(command.command_id),
                normalized_at=normalized_at,
                payload=EvidenceSnapshotPayloadV1(
                    operation="upsert_snapshot",
                    source_item_key=issue_id,
                    revision_key=revision_key,
                    predecessor_revision_key=None,
                    revision_order=_unix_microseconds(updated_at),
                    revision_capability=FULL_SNAPSHOT_TOTAL_ORDER_V1,
                    kind=TICKET_EVIDENCE_KIND_V1,
                    content=content,
                    source_created_at=created_at,
                    source_updated_at=updated_at,
                    author_locator=None,
                    source_locator=f"jira:issue:{issue_id}",
                    access_assertion=AccessAssertionV1(
                        tenant_id=access.tenant_id,
                        required_compartments=access.required_compartments,
                    ),
                    attributes=(("jira_issue_key", issue_key),),
                    primary_object_claim=SourceGroundedPrimaryObjectClaimV1(
                        claim_kind="source_grounded_primary_object",
                        relationship="issue_belongs_to_project",
                        object_kind="project",
                        reference_namespace="jira.project.id",
                        reference_value=project_id,
                    ),
                ),
            )
        )
        payload = serialize_normalized_envelope_v1(envelope)
        outputs.append(
            NormalizationOutputV1(
                stream_name="normalized.jira.synthetic.v1",
                kind=NormalizationOutputKindV1.NORMALIZED_ENVELOPE,
                message_key=command.command_basis_digest,
                payload=payload,
            )
        )
    return tuple(outputs)


def normalize_jira_resource_page_v1(
    message: RawCaptureMessage,
    raw_page: bytes,
    delivery: RawDeliveryV1,
    *,
    authority: TrustedJiraAuthorityV1,
    producer_versions: ProducerVersionsV1,
    normalized_at: datetime,
) -> tuple[NormalizationOutputV1, ...]:
    """Replay a historical V2 or current V3 Jira resource capture."""

    if not isinstance(message, (RawCaptureMessageV2, RawCaptureMessageV3)):
        raise ValueError("Jira resource normalization requires resource-bound raw capture")
    _validate_inputs(message, raw_page, delivery, authority, normalized_at)
    if message.resource_kind == "jira_project_issues":
        project_id = _issue_resource(message.resource_id)
        if project_id not in authority.allowed_project_ids:
            raise ValueError("Jira resource context is outside trusted authority")
        return _normalize_rich_issues(
            message,
            raw_page,
            delivery,
            authority=authority,
            producer_versions=producer_versions,
            normalized_at=normalized_at,
        )
    if message.resource_kind == "jira_known_issue_observation":
        if not isinstance(message, RawCaptureMessageV3):
            raise ValueError("Jira current observations require immutable V3 custody")
        project_id, issue_id = _comment_resource(message.resource_id)
        if project_id not in authority.allowed_project_ids:
            raise ValueError("Jira observation context is outside trusted authority")
        return _normalize_known_issue(
            message, raw_page, delivery, authority, producer_versions, project_id, issue_id
        )
    if message.resource_kind == "jira_issue_comments":
        project_id, issue_id = _comment_resource(message.resource_id)
        if project_id not in authority.allowed_project_ids:
            raise ValueError("Jira resource context is outside trusted authority")
        return _normalize_comments(
            message,
            raw_page,
            delivery,
            authority=authority,
            producer_versions=producer_versions,
            normalized_at=normalized_at,
            project_id=project_id,
            issue_id=issue_id,
        )
    if message.resource_kind == "jira_reconciliation_inventory":
        request = deserialize_jira_reconciliation_request_v1(raw_page)
        plan = plan_jira_reconciliation_v1(
            message,
            delivery,
            authority=authority,
            producer_versions=producer_versions,
            normalized_at=normalized_at,
            previous=request.previous,
            current=request.current,
            confirmed_deletions=request.confirmed_deletions,
            confirmed_project_removals=request.confirmed_project_removals,
            restrictive_access=request.restrictive_access,
        )
        if plan.outputs:
            return plan.outputs
        return (
            _resource_control(
                message,
                message.resource_id,
                message.object_content_digest,
                "no_change",
            ),
        )
    raise ValueError("unsupported Jira resource kind")


def normalize_jira_resource_page_v3(
    message: RawCaptureMessage,
    raw_page: bytes,
    delivery: RawDeliveryV1,
    *,
    authority: TrustedJiraAuthorityV1,
    producer_versions: ProducerVersionsV1,
) -> tuple[NormalizationOutputV1, ...]:
    """Normalize current Jira custody using its immutable acquisition time."""

    if not isinstance(message, RawCaptureMessageV3):
        raise ValueError("current Jira normalization requires raw capture V3")
    return normalize_jira_resource_page_v1(
        message,
        raw_page,
        delivery,
        authority=authority,
        producer_versions=producer_versions,
        normalized_at=message.captured_at,
    )


def _normalize_rich_issues(
    message: JiraResourceCaptureMessage,
    raw_page: bytes,
    delivery: RawDeliveryV1,
    *,
    authority: TrustedJiraAuthorityV1,
    producer_versions: ProducerVersionsV1,
    normalized_at: datetime,
) -> tuple[NormalizationOutputV1, ...]:
    page = _decode_page(raw_page)
    outputs: list[NormalizationOutputV1] = []
    for raw_issue in cast(list[object], page["issues"]):
        issue = _provider_object(raw_issue, {"id", "key", "fields"}, {"expand", "self"}, "issue")
        fields = _exact_object(issue["fields"], _RICH_ISSUE_FIELDS, "fields")
        project = _provider_object(
            fields["project"],
            {"id", "key", "name"},
            {"avatarUrls", "projectTypeKey", "self", "simplified"},
            "project",
        )
        project_id = _nonblank(project["id"], "project ID")
        if project_id != _issue_resource(message.resource_id):
            raise ValueError("Jira issue escaped its resource context")
        issue_id = _nonblank(issue["id"], "issue ID")
        issue_key = _nonblank(issue["key"], "issue key")
        created_at = _timestamp(fields["created"], "created timestamp")
        updated_at = _timestamp(fields["updated"], "updated timestamp")
        summary = _nonblank(fields["summary"], "issue summary")
        description = "" if fields["description"] is None else _adf_text(fields["description"])
        content = summary if not description.strip() else f"{summary}\n\n{description}"
        outputs.append(
            _snapshot_output(
                message,
                delivery,
                authority=authority,
                producer_versions=producer_versions,
                normalized_at=normalized_at,
                source_item_key=issue_id,
                revision_key=updated_at.astimezone(UTC).isoformat(timespec="microseconds"),
                kind=TICKET_EVIDENCE_KIND_V1,
                content=content,
                created_at=created_at,
                updated_at=updated_at,
                author_locator=None,
                source_locator=f"jira:issue:{issue_id}",
                project_id=project_id,
                attributes=(("jira_issue_key", issue_key),),
            )
        )
    if not outputs:
        outputs.append(
            _resource_control(
                message, message.resource_id, message.object_content_digest, "empty_page"
            )
        )
    return tuple(outputs)


def _normalize_comments(
    message: JiraResourceCaptureMessage,
    raw_page: bytes,
    delivery: RawDeliveryV1,
    *,
    authority: TrustedJiraAuthorityV1,
    producer_versions: ProducerVersionsV1,
    normalized_at: datetime,
    project_id: str,
    issue_id: str,
) -> tuple[NormalizationOutputV1, ...]:
    page = _decode_comment_page(raw_page)
    outputs: list[NormalizationOutputV1] = []
    for raw_comment in cast(list[object], page["comments"]):
        comment = _provider_object(
            raw_comment,
            {"body", "created", "id", "updated"},
            {"author", "visibility", "self", "jsdPublic", "updateAuthor"},
            "comment",
        )
        comment_id = _nonblank(comment["id"], "comment ID")
        updated_at = _timestamp(comment["updated"], "comment updated timestamp")
        revision_key = updated_at.astimezone(UTC).isoformat(timespec="microseconds")
        if "jsdPublic" in comment and type(comment["jsdPublic"]) is not bool:
            raise ValueError("malformed Jira comment portal visibility")
        # jsdPublic describes Service Desk portal visibility, not a company access grant.
        # Retain the existing role/group restriction boundary independently of that flag.
        if comment.get("visibility") is not None:
            visibility = _provider_object(
                comment["visibility"], {"type", "value"}, {"identifier"}, "comment visibility"
            )
            if visibility["type"] not in {"group", "role"}:
                raise ValueError("malformed Jira comment visibility type")
            _nonblank(visibility["value"], "comment visibility value")
            if "identifier" in visibility:
                _nonblank(visibility["identifier"], "comment visibility identifier")
            if isinstance(message, RawCaptureMessageV3):
                outputs.append(
                    _item_access_observation(
                        message,
                        delivery,
                        authority,
                        producer_versions,
                        f"comment:{comment_id}",
                        AccessStateV1.REVOKED,
                    )
                )
            outputs.append(
                _resource_control(message, f"comment:{comment_id}", revision_key, "restricted")
            )
            continue
        content = _adf_text(comment["body"])
        if not content.strip():
            if isinstance(message, RawCaptureMessageV3):
                outputs.append(
                    _item_access_observation(
                        message,
                        delivery,
                        authority,
                        producer_versions,
                        f"comment:{comment_id}",
                        AccessStateV1.UNKNOWN,
                    )
                )
            outputs.append(
                _resource_control(message, f"comment:{comment_id}", revision_key, "empty")
            )
            continue
        author = comment.get("author")
        author_locator = None
        if author is not None:
            author_object = _provider_object(
                author,
                {"accountId", "displayName"},
                {"accountType", "active", "avatarUrls", "emailAddress", "self", "timeZone"},
                "comment author",
            )
            author_locator = f"jira:user:{_nonblank(author_object['accountId'], 'account ID')}"
        outputs.append(
            _snapshot_output(
                message,
                delivery,
                authority=authority,
                producer_versions=producer_versions,
                normalized_at=normalized_at,
                source_item_key=f"comment:{comment_id}",
                revision_key=revision_key,
                kind=MESSAGE_EVIDENCE_KIND_V1,
                content=content,
                created_at=_timestamp(comment["created"], "comment created timestamp"),
                updated_at=updated_at,
                author_locator=author_locator,
                source_locator=f"jira:issue:{issue_id}:comment:{comment_id}",
                project_id=project_id,
                attributes=(("jira_issue_id", issue_id),),
            )
        )
    if not outputs:
        outputs.append(
            _resource_control(
                message, message.resource_id, message.object_content_digest, "empty_page"
            )
        )
    return tuple(outputs)


def _normalize_known_issue(
    message: RawCaptureMessageV3,
    raw: bytes,
    delivery: RawDeliveryV1,
    authority: TrustedJiraAuthorityV1,
    versions: ProducerVersionsV1,
    project_id: str,
    issue_id: str,
) -> tuple[NormalizationOutputV1, ...]:
    observation = deserialize_jira_known_issue_observation_v1(raw)
    if (observation.issue_id, observation.project_id) != (issue_id, project_id):
        raise ValueError("Jira observation resource identity mismatch")
    outputs = []
    if observation.metadata_status == 200:
        metadata = json.loads(cast(str, observation.metadata_body))
        if not isinstance(metadata, dict) or metadata.get("id") != issue_id:
            raise ValueError("Jira observation issue metadata mismatch")
        fields = metadata.get("fields")
        project = fields.get("project") if isinstance(fields, dict) else None
        if not isinstance(project, dict) or project.get("id") != project_id:
            raise ValueError("Jira observation Project metadata mismatch")
        if observation.restore_issue_access:
            outputs.append(
                _item_access_observation(
                    message, delivery, authority, versions, issue_id, AccessStateV1.TENANT_VISIBLE
                )
            )
    else:
        outputs.append(
            _item_access_observation(
                message, delivery, authority, versions, issue_id, AccessStateV1.UNKNOWN
            )
        )
    if observation.comments_status == 200:
        comment_raw = cast(str, observation.comments_body).encode("utf-8")
        page = _decode_comment_page(comment_raw)
        comments = cast(list[dict[str, object]], page["comments"])
        ids = {_nonblank(comment.get("id"), "comment ID") for comment in comments}
        if not ids <= set(observation.observed_comment_ids) or len(ids) != len(comments):
            raise ValueError("Jira observation does not attest its current comment IDs")
        if observation.complete != (cast(int, page["startAt"]) + len(comments) == page["total"]):
            raise ValueError("Jira observation completion disagrees with provider page")
        outputs.extend(
            _normalize_comments(
                message,
                comment_raw,
                delivery,
                authority=authority,
                producer_versions=versions,
                normalized_at=message.captured_at,
                project_id=project_id,
                issue_id=issue_id,
            )
        )
    missing = set()
    if observation.complete:
        missing = set(observation.prior_comment_ids) - set(observation.observed_comment_ids)
        if observation.comments_status != 200:
            missing.update(observation.observed_comment_ids)
    for comment_id in sorted(missing):
        outputs.append(
            _item_access_observation(
                message,
                delivery,
                authority,
                versions,
                f"comment:{comment_id}",
                AccessStateV1.UNKNOWN,
            )
        )
    return tuple(outputs)


def _item_access_observation(
    message: RawCaptureMessageV3,
    delivery: RawDeliveryV1,
    authority: TrustedJiraAuthorityV1,
    versions: ProducerVersionsV1,
    item_key: str,
    state: AccessStateV1,
) -> NormalizationOutputV1:
    # Visibility is observed current truth, independently of an unchanged provider body revision.
    # Historical V2 has no immutable acquisition time and never fabricates this authority clock.
    payload = AccessTransitionPayloadV1(
        scope_kind=AccessScopeKindV1.ITEM,
        scope_reference_namespace="source.item.key",
        scope_reference_value=item_key,
        authority_version=_unix_microseconds(message.captured_at) + 1,
        access_state=state,
        access_digest=message.object_content_digest,
    )
    encoded = json.dumps(payload.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    installation = authority.installation
    envelope = NormalizedEnvelopeV1(
        AccessTransitionEnvelopeV1(
            schema_version=1,
            record_kind=NormalizedRecordKindV1.ACCESS_TRANSITION,
            authority_assertion=AuthorityAssertionV1(
                tenant_id=installation.tenant_id,
                source_instance_id=installation.source_instance_id,
                connector_installation_id=installation.connector_installation_id,
                installation_generation=installation.installation_generation,
                source_type="jira",
            ),
            raw_lineage=RawLineageV1(
                raw_object_key=message.object_key,
                raw_content_digest_algorithm="sha256",
                raw_content_digest=message.object_content_digest,
                raw_topic=delivery.stream_name,
                partition=delivery.partition,
                offset=delivery.offset,
                ingress_kind=message.ingress_kind,
                delivery_id=f"{delivery.stream_name}:{delivery.partition}:{delivery.offset}",
            ),
            producer_versions=versions,
            normalized_at=message.captured_at,
            command_domain="fyralis.evidence.authorization.v1",
            command_id_assertion="jira_comment_visibility_v1_"
            + hashlib.sha256(encoded.encode()).hexdigest(),
            payload=payload,
        )
    )
    wire = serialize_normalized_envelope_v1(envelope)
    return NormalizationOutputV1(
        stream_name="fyralis.v1.normalized.jira",
        kind=NormalizationOutputKindV1.NORMALIZED_ENVELOPE,
        message_key=hashlib.sha256(wire).hexdigest(),
        payload=wire,
    )


def _snapshot_output(
    message: JiraResourceCaptureMessage,
    delivery: RawDeliveryV1,
    *,
    authority: TrustedJiraAuthorityV1,
    producer_versions: ProducerVersionsV1,
    normalized_at: datetime,
    source_item_key: str,
    revision_key: str,
    kind: object,
    content: str,
    created_at: datetime,
    updated_at: datetime,
    author_locator: str | None,
    source_locator: str,
    project_id: str,
    attributes: tuple[tuple[str, str], ...],
) -> NormalizationOutputV1:
    access = next(
        (
            item.access
            for item in authority.accepted_project_access
            if item.project_id == project_id
        ),
        None,
    )
    if access is None:
        raise ValueError("Jira project has no trusted access assertion")
    command = derive_evidence_append_command_assertion_v1(
        authority.installation, source_item_key=source_item_key, revision_key=revision_key
    )
    envelope = NormalizedEnvelopeV1(
        EvidenceSnapshotEnvelopeV1(
            schema_version=1,
            record_kind=NormalizedRecordKindV1.EVIDENCE_SNAPSHOT,
            authority_assertion=AuthorityAssertionV1(
                tenant_id=authority.installation.tenant_id,
                source_instance_id=authority.installation.source_instance_id,
                connector_installation_id=authority.installation.connector_installation_id,
                installation_generation=authority.installation.installation_generation,
                source_type="jira",
            ),
            raw_lineage=RawLineageV1(
                raw_object_key=message.object_key,
                raw_content_digest_algorithm="sha256",
                raw_content_digest=message.object_content_digest,
                raw_topic=delivery.stream_name,
                partition=delivery.partition,
                offset=delivery.offset,
                ingress_kind=message.ingress_kind,
                delivery_id=f"{delivery.stream_name}:{delivery.partition}:{delivery.offset}",
            ),
            producer_versions=producer_versions,
            command_domain=APPEND_COMMAND_DOMAIN_V1,
            command_id_assertion=str(command.command_id),
            normalized_at=normalized_at,
            payload=EvidenceSnapshotPayloadV1(
                operation="upsert_snapshot",
                source_item_key=source_item_key,
                revision_key=revision_key,
                predecessor_revision_key=None,
                revision_order=_unix_microseconds(updated_at),
                revision_capability=FULL_SNAPSHOT_TOTAL_ORDER_V1,
                kind=cast(Any, kind),
                content=content,
                source_created_at=created_at,
                source_updated_at=updated_at,
                author_locator=author_locator,
                source_locator=source_locator,
                access_assertion=AccessAssertionV1(
                    tenant_id=access.tenant_id,
                    required_compartments=access.required_compartments,
                ),
                attributes=attributes,
                primary_object_claim=SourceGroundedPrimaryObjectClaimV1(
                    claim_kind="source_grounded_primary_object",
                    relationship="issue_belongs_to_project",
                    object_kind="project",
                    reference_namespace="jira.project.id",
                    reference_value=project_id,
                ),
            ),
        )
    )
    payload = serialize_normalized_envelope_v1(envelope)
    return NormalizationOutputV1(
        stream_name="fyralis.v1.normalized.jira",
        kind=NormalizationOutputKindV1.NORMALIZED_ENVELOPE,
        message_key=command.command_basis_digest,
        payload=payload,
    )


def _comment_resource(value: str) -> tuple[str, str]:
    parts = value.split("/")
    if len(parts) != 4 or parts[0] != "project" or parts[2] != "issue":
        raise ValueError("malformed Jira comment resource context")
    return _nonblank(parts[1], "resource project ID"), _nonblank(parts[3], "resource issue ID")


def _issue_resource(value: str) -> str:
    parts = value.split("/")
    if len(parts) != 2 or parts[0] != "project":
        raise ValueError("malformed Jira issue resource context")
    return _nonblank(parts[1], "resource project ID")


def _decode_comment_page(raw: bytes) -> dict[str, object]:
    try:
        value = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("malformed Jira comment page") from error
    if type(value) is not dict or set(value) != {"comments", "maxResults", "startAt", "total"}:
        raise ValueError("malformed Jira comment page")
    if type(value["comments"]) is not list:
        raise ValueError("malformed Jira comment page")
    for field in ("maxResults", "startAt", "total"):
        if type(value[field]) is not int or cast(int, value[field]) < 0:
            raise ValueError("malformed Jira comment pagination")
    if cast(int, value["startAt"]) + len(cast(list[object], value["comments"])) > cast(
        int, value["total"]
    ):
        raise ValueError("inconsistent Jira comment pagination")
    return value


def _resource_control(
    message: JiraResourceCaptureMessage,
    source_item_key: str,
    revision_key: str,
    reason: str,
) -> NormalizationOutputV1:
    body = {
        "capture_id": message.capture_id,
        "reason": reason,
        "resource_id": message.resource_id,
        "revision_key": revision_key,
        "schema_version": "jira-resource-normalization-control-v1",
        "source_item_key": source_item_key,
    }
    payload = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return NormalizationOutputV1(
        stream_name="fyralis.v1.control.jira",
        kind=NormalizationOutputKindV1.CONTROL,
        message_key=hashlib.sha256(payload).hexdigest(),
        payload=payload,
    )


def _validate_inputs(
    message: RawCaptureMessage,
    raw_page: bytes,
    delivery: RawDeliveryV1,
    authority: TrustedJiraAuthorityV1,
    normalized_at: datetime,
) -> None:
    installation = authority.installation
    if not installation.active:
        raise ValueError("Jira installation is inactive")
    if message.installation_generation != installation.installation_generation:
        raise ValueError("raw capture installation generation is stale")
    if (
        message.tenant_id != installation.tenant_id
        or message.source_instance_id != installation.source_instance_id
        or message.connector_installation_id != installation.connector_installation_id
        or installation.source_type != "jira"
    ):
        raise ValueError("raw capture authority does not match trusted Jira authority")
    if message.stream_name != delivery.stream_name:
        raise ValueError("raw capture stream does not match delivery")
    if hashlib.sha256(raw_page).hexdigest() != message.object_content_digest:
        raise ValueError("raw page digest does not match custody message")
    if len(raw_page) != message.object_content_length:
        raise ValueError("raw page length does not match custody message")
    if normalized_at.tzinfo is None:
        raise ValueError("normalized_at must be timezone-aware")


def _decode_page(raw: bytes) -> dict[str, object]:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate Jira response field")
            result[key] = value
        return result

    try:
        value = json.loads(raw, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("malformed Jira response JSON") from error
    if type(value) is not dict or not {"issues", "isLast"}.issubset(value):
        raise ValueError("malformed Jira page")
    if set(value) - {"issues", "isLast", "nextPageToken"}:
        raise ValueError("malformed Jira page")
    page = value
    if type(page["issues"]) is not list or type(page["isLast"]) is not bool:
        raise ValueError("malformed Jira page")
    token = page.get("nextPageToken")
    if page["isLast"] and token is not None:
        raise ValueError("final Jira page cannot have a next-page token")
    if not page["isLast"] and not isinstance(token, str):
        raise ValueError("non-final Jira page requires a next-page token")
    return page


def _exact_object(value: object, fields: set[str], label: str) -> dict[str, object]:
    if type(value) is not dict or set(value) != fields:
        raise ValueError(f"malformed Jira {label}")
    return value


def _provider_object(
    value: object, required: set[str], optional: set[str], label: str
) -> dict[str, object]:
    """Accept only named provider metadata while retaining required semantic fields."""
    if type(value) is not dict or not required <= set(value) or set(value) - required - optional:
        raise ValueError(f"malformed Jira {label}")
    return value


def _nonblank(value: object, label: str) -> str:
    if type(value) is not str or not value.strip():
        raise ValueError(f"malformed Jira {label}")
    return value


def _timestamp(value: object, label: str) -> datetime:
    rendered = _nonblank(value, label)
    try:
        parsed = datetime.fromisoformat(rendered)
    except ValueError as error:
        raise ValueError(f"malformed Jira {label}") from error
    if parsed.tzinfo is None:
        raise ValueError(f"timezone-naive Jira {label}")
    return parsed


def _unix_microseconds(value: datetime) -> int:
    delta = value.astimezone(UTC) - datetime(1970, 1, 1, tzinfo=UTC)
    return (delta.days * 86_400 + delta.seconds) * 1_000_000 + delta.microseconds


def _adf_text(value: object) -> str:
    document = _exact_object(value, {"type", "version", "content"}, "ADF document")
    if document["type"] != "doc" or document["version"] != 1:
        raise ValueError("unsupported Jira ADF document")
    if type(document["content"]) is not list:
        raise ValueError("malformed Jira ADF content")
    return "\n".join(_adf_node(node) for node in document["content"])


def _adf_node(value: object) -> str:
    if type(value) is not dict:
        raise ValueError("malformed Jira ADF node")
    kind = value.get("type")
    if kind == "hardBreak":
        _exact_object(value, {"type"}, "ADF hard break")
        return "\n"
    if kind == "text":
        node = _provider_object(value, {"type", "text"}, {"marks"}, "ADF text")
        marks = node.get("marks", [])
        if type(marks) is not list:
            raise ValueError("malformed Jira ADF marks")
        mark_types = [_exact_object(mark, {"type"}, "ADF mark")["type"] for mark in marks]
        for mark_type in mark_types:
            if mark_type not in ("strong", "code"):
                raise ValueError("unsupported Jira ADF mark")
        if "code" in mark_types and len(mark_types) != 1:
            raise ValueError("unsupported Jira ADF mark combination")
        return _nonblank(node["text"], "ADF text")
    if kind not in {"paragraph", "bulletList", "listItem"}:
        raise ValueError("unsupported Jira ADF block")
    node = _provider_object(
        value, {"type", "content"}, {"attrs"} if kind == "paragraph" else set(), "ADF block"
    )
    if "attrs" in node:
        attrs = _exact_object(node["attrs"], {"localId"}, "ADF paragraph attributes")
        _nonblank(attrs["localId"], "ADF paragraph local ID")
    if type(node["content"]) is not list:
        raise ValueError("malformed Jira ADF content")
    rendered = [_adf_node(child) for child in node["content"]]
    if kind == "paragraph":
        return "".join(rendered)
    text = "\n".join(rendered)
    return f"- {text}" if kind == "listItem" and text else text


def _empty_description_control(
    message: RawCaptureMessage, issue_id: str, revision_key: str
) -> NormalizationOutputV1:
    body = {
        "capture_id": message.capture_id,
        "reason": "empty_description",
        "revision_key": revision_key,
        "schema_version": "jira-normalization-control-v1",
        "source_item_key": issue_id,
    }
    payload = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return NormalizationOutputV1(
        stream_name="control.jira.synthetic.v1",
        kind=NormalizationOutputKindV1.CONTROL,
        message_key=hashlib.sha256(
            f"{message.capture_id}:{issue_id}:{revision_key}:empty_description".encode()
        ).hexdigest(),
        payload=payload,
    )
