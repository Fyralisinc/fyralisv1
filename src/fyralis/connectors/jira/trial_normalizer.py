import json
import unicodedata
from collections import Counter
from datetime import UTC, datetime

from fyralis.connectors.runtime import (
    JiraTrialObservationSpoolV2,
    TrialFileCustody,
    TrialRawReceiptV1,
)
from fyralis.ingestion import (
    JiraCommentObservationPayloadV2,
    JiraIssueObservationPayloadV2,
    JiraSourceContainerClaimV2,
    JiraSourceSubjectClaimV2,
    JiraSourceUserV2,
    NormalizedObservationV2,
    RawObjectLineageV1,
    TrialSourceAuthorityAssertionV1,
)

from .errors import JiraAcquisitionError
from .trial_capture import jira_trial_configuration_digest_v1
from .types import (
    JiraCloudCaptureLimitsV1,
    JiraCloudTrialInstallationConfigV1,
    JiraNormalizationSummaryV2,
)

NORMALIZER_VERSION = "trial-jira-normalizer-v2"


class _UnsupportedAdf(Exception):
    pass


def _json(raw: bytes, label: str) -> dict[str, object]:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate field")
            result[key] = value
        return result

    try:
        value = json.loads(raw, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise JiraAcquisitionError(f"captured Jira {label} is malformed") from error
    if type(value) is not dict:
        raise JiraAcquisitionError(f"captured Jira {label} is malformed")
    return value


def _object(value: object, label: str) -> dict[str, object]:
    if type(value) is not dict:
        raise JiraAcquisitionError(f"captured Jira {label} is malformed")
    return value


def _list(value: object, label: str) -> list[object]:
    if type(value) is not list:
        raise JiraAcquisitionError(f"captured Jira {label} is malformed")
    return value


def _string(value: object, label: str) -> str:
    if type(value) is not str or not value or len(value) > 100_000:
        raise JiraAcquisitionError(f"captured Jira {label} is malformed")
    return unicodedata.normalize("NFC", value)


def _identifier(value: object, label: str) -> str:
    parsed = _string(value, label)
    if not parsed.isascii() or not parsed.isdigit() or parsed.startswith("0"):
        raise JiraAcquisitionError(f"captured Jira {label} is malformed")
    return parsed


def _optional_string(value: object, label: str) -> str | None:
    return None if value is None else _string(value, label)


def _instant(value: object, label: str) -> datetime:
    raw = _string(value, label)
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as error:
        raise JiraAcquisitionError(f"captured Jira {label} is malformed") from error
    if parsed.tzinfo is None:
        raise JiraAcquisitionError(f"captured Jira {label} is timezone-naive")
    return parsed.astimezone(UTC)


def _revision(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="microseconds")


def _user(value: object, label: str) -> JiraSourceUserV2 | None:
    if value is None:
        return None
    raw = _object(value, label)
    return JiraSourceUserV2(
        account_id=_string(raw.get("accountId"), f"{label} account ID"),
        display_name=_string(raw.get("displayName"), f"{label} display name"),
    )


def _lineage(receipt: TrialRawReceiptV1) -> RawObjectLineageV1:
    return RawObjectLineageV1(
        object_key=receipt.raw_object_key,
        content_digest=receipt.raw_digest,
        content_length=receipt.raw_length,
    )


def _adf_node(value: object) -> str:
    node = _object(value, "ADF node")
    kind = _string(node.get("type"), "ADF node type")
    content = node.get("content", [])
    children = _list(content, "ADF content")
    if kind == "text":
        if children:
            raise _UnsupportedAdf
        rendered = _string(node.get("text"), "ADF text")
        marks = _list(node.get("marks", []), "ADF marks")
        for raw_mark in marks:
            mark = _object(raw_mark, "ADF mark")
            mark_type = _string(mark.get("type"), "ADF mark type")
            if mark_type == "link":
                attrs = _object(mark.get("attrs"), "ADF link attributes")
                rendered = f"{rendered} ({_string(attrs.get('href'), 'ADF link URL')})"
            elif mark_type not in {
                "code",
                "em",
                "strike",
                "strong",
                "subsup",
                "textColor",
                "underline",
            }:
                raise _UnsupportedAdf
        return rendered
    if kind == "hardBreak":
        if children:
            raise _UnsupportedAdf
        return "\n"
    if kind == "emoji":
        if children:
            raise _UnsupportedAdf
        attrs = _object(node.get("attrs"), "ADF emoji attributes")
        return _string(attrs.get("text") or attrs.get("shortName"), "ADF emoji")
    if kind == "mention":
        if children:
            raise _UnsupportedAdf
        attrs = _object(node.get("attrs"), "ADF mention attributes")
        return _string(attrs.get("text") or attrs.get("id"), "ADF mention")
    if kind == "inlineCard":
        if children:
            raise _UnsupportedAdf
        attrs = _object(node.get("attrs"), "ADF card attributes")
        return _string(attrs.get("url"), "ADF card URL")

    rendered_children = [_adf_node(child) for child in children]
    inline = {"paragraph", "heading", "blockquote", "codeBlock", "tableCell", "tableHeader"}
    structural = {"doc", "bulletList", "orderedList", "table"}
    if kind in inline:
        text = "".join(rendered_children).strip()
        if kind == "blockquote" and text:
            return f"> {text}"
        return text
    if kind in structural:
        return "\n".join(piece for piece in rendered_children if piece).strip()
    if kind == "listItem":
        text = "\n".join(piece for piece in rendered_children if piece).strip()
        return f"- {text}" if text else ""
    if kind == "tableRow":
        return " | ".join(piece for piece in rendered_children if piece).strip()
    raise _UnsupportedAdf


def _adf(value: object) -> str | None:
    if value is None:
        return None
    root = _object(value, "ADF document")
    if root.get("version") != 1 or root.get("type") != "doc":
        raise _UnsupportedAdf
    rendered = _adf_node(root).strip()
    return unicodedata.normalize("NFC", rendered) or None


def _bounded(value: str | None, maximum: int) -> tuple[str | None, bool]:
    if value is None or len(value) <= maximum:
        return value, False
    rendered = value[:maximum].rstrip()
    return rendered or None, True


def _reason_counts(reasons: Counter[str]) -> tuple[str, ...]:
    return tuple(f"{reason}:{reasons[reason]}" for reason in sorted(reasons))


def _issue_context(
    raw_issue: dict[str, object],
) -> tuple[str, str, str, str, str, dict[str, object]]:
    issue_id = _identifier(raw_issue.get("id"), "issue ID")
    issue_key = _string(raw_issue.get("key"), "issue key")
    fields = _object(raw_issue.get("fields"), "issue fields")
    project = _object(fields.get("project"), "Project")
    project_id = _identifier(project.get("id"), "Project ID")
    project_name = _string(project.get("name"), "Project name")
    summary = _string(fields.get("summary"), "issue summary")
    return issue_id, issue_key, project_id, project_name, summary, fields


def normalize_jira_trial_capture_v2(
    custody: TrialFileCustody,
    configuration: JiraCloudTrialInstallationConfigV1,
    spool: JiraTrialObservationSpoolV2,
    *,
    limits: JiraCloudCaptureLimitsV1 | None = None,
) -> JiraNormalizationSummaryV2:
    capture_limits = limits or JiraCloudCaptureLimitsV1()
    manifest = custody.verify_sealed()
    if manifest.source_type != "jira":
        raise JiraAcquisitionError("sealed capture is not Jira")
    spool.assert_capture(manifest)
    authority = custody.authority()
    if (
        authority.tenant_id != configuration.tenant_id
        or authority.source_instance_id != configuration.source_instance_id
        or authority.connector_installation_id != configuration.connector_installation_id
        or authority.installation_generation != configuration.installation_generation
        or authority.configuration_digest
        != jira_trial_configuration_digest_v1(configuration, capture_limits)
    ):
        raise JiraAcquisitionError("Jira normalization configuration does not match capture")

    assertion = TrialSourceAuthorityAssertionV1(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
    )
    sealed_resources = set(manifest.resource_ids)
    issues: dict[str, tuple[dict[str, object], TrialRawReceiptV1]] = {}
    for project_id in sorted(configuration.allowed_project_ids):
        resource_id = f"issues:{project_id}"
        if resource_id not in sealed_resources:
            raise JiraAcquisitionError("Jira Project is outside the sealed capture")
        for receipt, raw in custody.iter_resource_pages("jira", resource_id):
            page = _json(raw, "issue page")
            for item in _list(page.get("issues"), "issues"):
                issue = _object(item, "issue")
                issue_id, _, captured_project_id, _, _, _ = _issue_context(issue)
                if captured_project_id != project_id:
                    raise JiraAcquisitionError("captured Jira issue escaped the Project allowlist")
                if issue_id in issues and issues[issue_id][0] != issue:
                    raise JiraAcquisitionError(
                        "captured Jira issue ID has conflicting page content"
                    )
                issues[issue_id] = (issue, receipt)

    staged = duplicates = 0
    skipped: Counter[str] = Counter()
    truncations: Counter[str] = Counter()
    issue_contexts: dict[str, tuple[str, str, str, str]] = {}
    for issue_id in sorted(issues, key=int):
        raw_issue, receipt = issues[issue_id]
        issue_id, issue_key, project_id, project_name, summary, fields = _issue_context(raw_issue)
        issue_contexts[issue_id] = (issue_key, project_id, project_name, summary)
        try:
            description = _adf(fields.get("description"))
        except _UnsupportedAdf:
            skipped["unsupported_issue_adf"] += 1
            continue
        description, truncated = _bounded(
            description, capture_limits.max_issue_description_characters
        )
        if truncated:
            truncations["issue_description_character_bound"] += 1
        created = _instant(fields.get("created"), "issue creation")
        updated = _instant(fields.get("updated"), "issue update")
        issue_type = _string(
            _object(fields.get("issuetype"), "issue type").get("name"), "issue type name"
        )
        status = _object(fields.get("status"), "issue status")
        status_name = _string(status.get("name"), "issue status name")
        status_category = _string(
            _object(status.get("statusCategory"), "status category").get("key"),
            "status category key",
        )
        priority_value = fields.get("priority")
        priority = (
            None
            if priority_value is None
            else _string(_object(priority_value, "priority").get("name"), "priority name")
        )
        raw_labels = _list(fields.get("labels"), "labels")
        labels = tuple(_string(label, "label") for label in raw_labels)
        revision = _revision(updated)
        issue_payload = JiraIssueObservationPayloadV2(
            issue_id=issue_id,
            issue_key=issue_key,
            project_id=project_id,
            summary=summary,
            description=description,
            issue_type=issue_type,
            status=status_name,
            status_category=status_category,
            priority=priority,
            labels=labels,
            reporter=_user(fields.get("reporter"), "reporter"),
            assignee=_user(fields.get("assignee"), "assignee"),
            created_at=created,
            updated_at=updated,
            truncated=truncated,
        )
        attributes = [
            ("jira_issue_key", issue_key),
            ("jira_issue_type", issue_type),
            ("jira_status", status_name),
            ("jira_status_category", status_category),
        ]
        if priority is not None:
            attributes.append(("jira_priority", priority))
        observation = NormalizedObservationV2(
            authority_assertion=assertion,
            provider_item_id=f"jira:issue:{issue_id}",
            provider_revision_id=revision,
            immutable_event_id=f"jira:issue:{issue_id}:{revision}",
            payload=issue_payload,
            source_created_at=created,
            source_updated_at=updated,
            author_locator=None,
            source_locator=f"{configuration.site_url}/browse/{issue_key}",
            container_claim=JiraSourceContainerClaimV2(
                reference_value=project_id, display_name=project_name
            ),
            subject_claim=JiraSourceSubjectClaimV2(
                reference_value=issue_id, display_name=f"{issue_key} {summary}"
            ),
            attributes=tuple(attributes),
            raw_objects=(_lineage(receipt),),
            normalizer_version=NORMALIZER_VERSION,
        )
        if spool.stage(observation):
            staged += 1
        else:
            duplicates += 1

    for issue_id in sorted(issues, key=int):
        resource_id = f"comments:{issue_id}"
        if resource_id not in sealed_resources:
            continue
        issue_key, project_id, project_name, summary = issue_contexts[issue_id]
        for receipt, raw in custody.iter_resource_pages("jira", resource_id):
            page = _json(raw, "comment page")
            for item in _list(page.get("comments"), "comments"):
                comment = _object(item, "comment")
                if comment.get("visibility") is not None:
                    skipped["restricted_comment"] += 1
                    continue
                try:
                    body = _adf(comment.get("body"))
                except _UnsupportedAdf:
                    skipped["unsupported_comment_adf"] += 1
                    continue
                if body is None:
                    skipped["empty_comment"] += 1
                    continue
                body, truncated = _bounded(body, capture_limits.max_comment_characters)
                assert body is not None
                if truncated:
                    truncations["comment_character_bound"] += 1
                comment_id = _identifier(comment.get("id"), "comment ID")
                author = _user(comment.get("author"), "comment author")
                assert author is not None
                created = _instant(comment.get("created"), "comment creation")
                updated = _instant(comment.get("updated"), "comment update")
                revision = _revision(updated)
                comment_payload = JiraCommentObservationPayloadV2(
                    comment_id=comment_id,
                    issue_id=issue_id,
                    issue_key=issue_key,
                    project_id=project_id,
                    author=author,
                    body=body,
                    created_at=created,
                    updated_at=updated,
                    truncated=truncated,
                )
                observation = NormalizedObservationV2(
                    authority_assertion=assertion,
                    provider_item_id=f"jira:comment:{comment_id}",
                    provider_revision_id=revision,
                    immutable_event_id=f"jira:comment:{comment_id}:{revision}",
                    payload=comment_payload,
                    source_created_at=created,
                    source_updated_at=updated,
                    author_locator=f"jira:user:{author.account_id}",
                    source_locator=(
                        f"{configuration.site_url}/browse/{issue_key}"
                        f"?focusedCommentId={comment_id}#comment-{comment_id}"
                    ),
                    container_claim=JiraSourceContainerClaimV2(
                        reference_value=project_id, display_name=project_name
                    ),
                    subject_claim=JiraSourceSubjectClaimV2(
                        reference_value=issue_id, display_name=f"{issue_key} {summary}"
                    ),
                    attributes=(
                        ("jira_comment_visibility", "unrestricted"),
                        ("jira_issue_key", issue_key),
                    ),
                    raw_objects=(
                        _lineage(issues[issue_id][1]),
                        _lineage(receipt),
                    ),
                    normalizer_version=NORMALIZER_VERSION,
                )
                if spool.stage(observation):
                    staged += 1
                else:
                    duplicates += 1

    return JiraNormalizationSummaryV2(
        staged=staged,
        duplicates=duplicates,
        skip_reasons=_reason_counts(skipped),
        truncation_reasons=_reason_counts(truncations),
    )
