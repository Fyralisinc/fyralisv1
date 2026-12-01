"""Sealed adapters for the reviewed offline company exports and Fireflies API."""

from __future__ import annotations

import contextlib
import csv
import hashlib
import io
import json
import time
import unicodedata
import urllib.error
import urllib.request
import zipfile
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from datetime import time as day_time
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from pydantic import AwareDatetime, Field, model_validator

from fyralis.connectors.runtime import (
    JiraTrialObservationSpoolV2,
    TrialCaptureAuthorityV1,
    TrialFileCustody,
    TrialObservationSpool,
    TrialRawReceiptV1,
)
from fyralis.foundation import Contract, SourceInstanceId, TenantId
from fyralis.ingestion import (
    FirefliesTranscriptObservationPayloadV1,
    JiraCommentObservationPayloadV2,
    JiraIssueObservationPayloadV2,
    JiraSourceContainerClaimV2,
    JiraSourceSubjectClaimV2,
    JiraSourceUserV2,
    NormalizedObservationV1,
    NormalizedObservationV2,
    NotionBlockObservationV1,
    NotionDocumentObservationPayloadV1,
    RawObjectLineageV1,
    SourceContainerClaimV1,
    TrialSourceAuthorityAssertionV1,
    WebDocumentObservationPayloadV1,
)

NonBlank = Annotated[str, Field(min_length=1, max_length=1024, pattern=r"\S")]


class OfflineSourceConfigV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: Annotated[int, Field(ge=1)] = 1


class FirefliesCaptureConfigV1(OfflineSourceConfigV1):
    start_date: date
    end_date: date
    page_size: Annotated[int, Field(ge=1, le=50)] = 50
    max_transcripts: Annotated[int, Field(ge=1, le=100_000)] = 10_000
    max_transcript_characters: Annotated[int, Field(ge=1, le=5_000_000)] = 1_000_000

    @model_validator(mode="after")
    def ordered_window(self) -> FirefliesCaptureConfigV1:
        if self.end_date < self.start_date:
            raise ValueError("Fireflies end date cannot precede start date")
        return self


class OfflinePreparationSummaryV1(Contract):
    source_type: NonBlank
    captured_records: Annotated[int, Field(ge=0)]
    staged_observations: Annotated[int, Field(ge=0)]
    skips: tuple[str, ...] = ()
    truncations: tuple[str, ...] = ()


class PublicWebDocumentV1(Contract):
    url: NonBlank
    title: NonBlank
    published_at: AwareDatetime | None = None


class PublicWebCaptureConfigV1(OfflineSourceConfigV1):
    documents: Annotated[tuple[PublicWebDocumentV1, ...], Field(min_length=1, max_length=100)]
    retrieved_at: AwareDatetime

    @model_validator(mode="after")
    def unique_urls(self) -> PublicWebCaptureConfigV1:
        urls = [item.url for item in self.documents]
        if len(urls) != len(set(urls)):
            raise ValueError("public web document URLs must be unique")
        if any(not url.startswith("https://") for url in urls):
            raise ValueError("public web capture requires HTTPS URLs")
        return self


def _canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def _digest(value: object) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def _file_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _authority(config: OfflineSourceConfigV1, configuration_digest: str) -> TrialCaptureAuthorityV1:
    return TrialCaptureAuthorityV1(
        tenant_id=config.tenant_id,
        source_instance_id=config.source_instance_id,
        connector_installation_id=config.connector_installation_id,
        installation_generation=config.installation_generation,
        configuration_digest=configuration_digest,
    )


def _assert_authority(
    custody: TrialFileCustody, config: OfflineSourceConfigV1, digest: str
) -> None:
    authority = custody.authority()
    if authority != _authority(config, digest):
        raise ValueError("offline normalization configuration does not match capture")


def _lineage(receipt: TrialRawReceiptV1) -> RawObjectLineageV1:
    return RawObjectLineageV1(
        object_key=receipt.raw_object_key,
        content_digest=receipt.raw_digest,
        content_length=receipt.raw_length,
    )


def _reason_counts(values: Counter[str]) -> tuple[str, ...]:
    return tuple(f"{key}:{values[key]}" for key in sorted(values))


def _safe_zip_names(archive: zipfile.ZipFile) -> None:
    for info in archive.infolist():
        path = PurePosixPath(info.filename)
        if path.is_absolute() or ".." in path.parts or info.is_dir():
            continue
        mode = info.external_attr >> 16
        if mode & 0o170000 == 0o120000:
            raise ValueError("archive contains a symbolic link")


def extract_zip_once(archive_path: Path, destination: Path) -> Path:
    """Extract a reviewed archive without traversal and bind it to its byte digest."""
    marker = destination / ".archive-sha256"
    digest = _file_digest(archive_path)
    if marker.exists():
        if marker.read_text().strip() != digest:
            raise ValueError("extracted archive belongs to different bytes")
        return destination
    if destination.exists() and any(destination.iterdir()):
        raise ValueError("partial archive extraction exists without a digest marker")
    destination.mkdir(parents=True, exist_ok=True)
    destination.chmod(0o700)
    with zipfile.ZipFile(archive_path) as archive:
        _safe_zip_names(archive)
        for info in archive.infolist():
            path = PurePosixPath(info.filename)
            if info.is_dir() or path.is_absolute() or ".." in path.parts:
                continue
            target = destination.joinpath(*path.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as source, target.open("wb") as output:
                while chunk := source.read(1024 * 1024):
                    output.write(chunk)
    marker.write_text(digest + "\n")
    marker.chmod(0o600)
    return destination


def capture_notion_export_v1(
    archive_path: Path,
    custody: TrialFileCustody,
    config: OfflineSourceConfigV1,
) -> int:
    digest = _digest({"adapter": "notion-offline-v1", "archive": _file_digest(archive_path)})
    custody.bind_authority(_authority(config, digest))
    resources: list[str] = []
    captured = 0
    with zipfile.ZipFile(archive_path) as archive:
        _safe_zip_names(archive)
        names = set(archive.namelist())
        for metadata_name in sorted(name for name in names if name.endswith("/metadata.json")):
            base = metadata_name[: -len("metadata.json")]
            content_name = base + "content-api.json"
            if content_name not in names:
                continue
            metadata = json.loads(archive.read(metadata_name))
            content = json.loads(archive.read(content_name))
            if not isinstance(metadata, dict) or not isinstance(content, dict):
                raise ValueError("Notion export contains malformed page JSON")
            page_id = metadata.get("id")
            markdown = content.get("markdown")
            if not isinstance(page_id, str) or not page_id or not isinstance(markdown, str):
                raise ValueError("Notion export page lacks ID or markdown")
            resource = f"offline-page:{page_id}"
            custody.commit_page(
                source_type="notion",
                resource_id=resource,
                cursor_before=None,
                cursor_after=None,
                complete=True,
                raw_response=_canonical({"metadata": metadata, "markdown": markdown}),
            )
            resources.append(resource)
            captured += 1
    if not resources:
        raise ValueError("Notion export contains no supported pages")
    custody.seal("notion", tuple(resources))
    return captured


def _notion_title(metadata: dict[str, object], page_id: str) -> str:
    properties = metadata.get("properties")
    if isinstance(properties, dict):
        for prop in properties.values():
            if not isinstance(prop, dict) or not isinstance(prop.get("title"), list):
                continue
            text = "".join(
                item.get("plain_text", "")
                for item in prop["title"]
                if isinstance(item, dict) and isinstance(item.get("plain_text"), str)
            ).strip()
            if text:
                return text
    return page_id


def _markdown_blocks(
    markdown: str, prefix: str, maximum: int
) -> tuple[tuple[NotionBlockObservationV1, ...], bool]:
    text = unicodedata.normalize("NFC", markdown.replace("\r\n", "\n")).strip()
    truncated = len(text) > maximum
    text = text[:maximum].rstrip()
    # Markdown headings delimit blocks even when an export has no blank lines.
    # Keep fenced content opaque: a code comment beginning with # is not a heading.
    groups: list[tuple[Literal["heading", "paragraph"], str, int | None]] = []
    pending: list[str] = []
    fence: str | None = None
    fence_length = 0

    def flush() -> None:
        body = "\n".join(pending).strip()
        if body:
            groups.append(("paragraph", body, None))
        pending.clear()

    for line in text.split("\n"):
        stripped = line.lstrip(" ")
        marker = stripped[:1]
        marker_length = len(stripped) - len(stripped.lstrip(marker)) if marker else 0
        if marker in {"`", "~"} and marker_length >= 3 and len(line) - len(stripped) <= 3:
            if fence is None:
                fence, fence_length = marker, marker_length
            elif (
                marker == fence
                and marker_length >= fence_length
                and not stripped[marker_length:].strip()
            ):
                fence = None
            pending.append(line)
            continue
        hashes = len(line) - len(line.lstrip("#"))
        heading = fence is None and 1 <= hashes <= 6 and line[hashes : hashes + 1] == " "
        if heading:
            flush()
            rendered = line[hashes + 1 :].strip()
            if rendered:
                groups.append(("heading", rendered, hashes))
        elif not line.strip() and fence is None:
            flush()
        else:
            pending.append(line)
    flush()
    blocks: list[NotionBlockObservationV1] = []
    for ordinal, (kind, body, level) in enumerate(groups):
        for piece_index, index in enumerate(range(0, len(body), 90_000)):
            blocks.append(
                NotionBlockObservationV1(
                    block_id=f"{prefix}:{ordinal}:{piece_index}",
                    parent_block_id=None,
                    kind=kind,
                    text=body[index : index + 90_000],
                    heading_level=level,
                )
            )
    return tuple(blocks), truncated


def normalize_notion_export_v1(
    custody: TrialFileCustody,
    spool: TrialObservationSpool,
    config: OfflineSourceConfigV1,
    *,
    archive_path: Path,
    max_document_characters: int = 500_000,
) -> OfflinePreparationSummaryV1:
    digest = _digest({"adapter": "notion-offline-v1", "archive": _file_digest(archive_path)})
    _assert_authority(custody, config, digest)
    manifest = custody.verify_sealed()
    spool.assert_capture(manifest)
    skipped: Counter[str] = Counter()
    truncations: Counter[str] = Counter()
    staged = 0
    for receipt, raw in custody.iter_all_pages("notion"):
        payload = json.loads(raw)
        metadata = payload["metadata"]
        if metadata.get("is_archived") is True or metadata.get("in_trash") is True:
            skipped["archived_or_trashed_page"] += 1
            continue
        page_id = metadata["id"]
        blocks, truncated = _markdown_blocks(
            payload["markdown"], f"notion:{page_id}", max_document_characters
        )
        if not blocks:
            skipped["empty_page"] += 1
            continue
        if not any(block.kind != "heading" for block in blocks):
            skipped["heading_only_page"] += 1
            continue
        if truncated:
            truncations["page_character_bound"] += 1
        created = datetime.fromisoformat(metadata["created_time"].replace("Z", "+00:00"))
        updated = datetime.fromisoformat(metadata["last_edited_time"].replace("Z", "+00:00"))
        revision = updated.astimezone(UTC).isoformat(timespec="microseconds")
        editor = metadata.get("last_edited_by")
        editor_id = editor.get("id") if isinstance(editor, dict) else None
        value = NormalizedObservationV1(
            source_type="notion",
            authority_assertion=TrialSourceAuthorityAssertionV1(
                tenant_id=config.tenant_id,
                source_instance_id=config.source_instance_id,
                connector_installation_id=config.connector_installation_id,
                installation_generation=config.installation_generation,
            ),
            provider_item_id=page_id,
            provider_revision_id=revision,
            immutable_event_id=f"notion:{page_id}:{revision}",
            payload=NotionDocumentObservationPayloadV1(
                page_id=page_id,
                title=_notion_title(metadata, page_id),
                blocks=blocks,
                truncated=truncated,
            ),
            source_created_at=created,
            source_updated_at=updated,
            author_locator=(
                f"notion:user:{editor_id}" if isinstance(editor_id, str) and editor_id else None
            ),
            source_locator=metadata.get("url") or f"notion://offline/{page_id}",
            container_claim=SourceContainerClaimV1(
                reference_namespace="notion.page.id",
                reference_value=page_id,
                display_name=_notion_title(metadata, page_id),
                object_kind="document",
            ),
            attributes=(("notion_export_format", "markdown"),),
            raw_objects=(_lineage(receipt),),
            normalizer_version="notion-offline-normalizer-v2",
        )
        staged += int(spool.stage(value))
    summary = OfflinePreparationSummaryV1(
        source_type="notion",
        captured_records=len(manifest.resource_ids),
        staged_observations=staged,
        skips=_reason_counts(skipped),
        truncations=_reason_counts(truncations),
    )
    spool.seal(skips=summary.skips, truncations=summary.truncations)
    return summary


def capture_jira_csv_v1(
    csv_path: Path,
    custody: TrialFileCustody,
    config: OfflineSourceConfigV1,
) -> int:
    raw = csv_path.read_bytes()
    digest = _digest({"adapter": "jira-csv-v1", "csv": hashlib.sha256(raw).hexdigest()})
    custody.bind_authority(_authority(config, digest))
    custody.commit_page(
        source_type="jira",
        resource_id="offline-csv",
        cursor_before=None,
        cursor_after=None,
        complete=True,
        raw_response=raw,
    )
    custody.seal("jira", ("offline-csv",))
    with io.StringIO(raw.decode("utf-8-sig"), newline="") as stream:
        return max(sum(1 for _ in csv.reader(stream)) - 1, 0)


def _jira_datetime(raw: str, timezone_name: str) -> datetime:
    value = datetime.strptime(raw.strip(), "%d/%b/%y %I:%M %p")
    return value.replace(tzinfo=ZoneInfo(timezone_name)).astimezone(UTC)


def _all(row: list[str], header: list[str], name: str) -> list[str]:
    return [
        row[index].strip() for index, key in enumerate(header) if key == name and row[index].strip()
    ]


def _jira_user(account_id: str, display_name: str) -> JiraSourceUserV2 | None:
    if not account_id.strip() and not display_name.strip():
        return None
    identity = account_id.strip() or display_name.strip()
    return JiraSourceUserV2(account_id=identity, display_name=display_name.strip() or identity)


def normalize_jira_csv_v1(
    custody: TrialFileCustody,
    spool: JiraTrialObservationSpoolV2,
    config: OfflineSourceConfigV1,
    *,
    csv_path: Path,
    timezone_name: str,
) -> OfflinePreparationSummaryV1:
    digest = _digest({"adapter": "jira-csv-v1", "csv": _file_digest(csv_path)})
    _assert_authority(custody, config, digest)
    manifest = custody.verify_sealed()
    spool.assert_capture(manifest)
    [(receipt, raw)] = custody.read_resource_pages("jira", "offline-csv")
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
    header = next(reader)
    required = {
        "Summary",
        "Issue key",
        "Issue id",
        "Issue Type",
        "Status",
        "Project key",
        "Project name",
        "Created",
        "Updated",
        "Description",
        "Status category",
    }
    if not required.issubset(header):
        raise ValueError("Jira CSV lacks required columns")
    first = {name: header.index(name) for name in required}
    optional_first = {name: header.index(name) for name in set(header) - required}
    staged = 0
    rows_seen = 0
    skipped: Counter[str] = Counter()
    truncations: Counter[str] = Counter()
    for row_number, row in enumerate(reader, start=2):
        rows_seen += 1
        if len(row) != len(header):
            raise ValueError(f"Jira CSV row {row_number} has the wrong column count")
        issue_id = row[first["Issue id"]].strip()
        issue_key = row[first["Issue key"]].strip()
        issue_summary = row[first["Summary"]].strip()
        if not issue_id or not issue_key or not issue_summary:
            skipped["missing_issue_identity"] += 1
            continue
        project_id = row[first["Project key"]].strip()
        project_name = row[first["Project name"]].strip() or project_id
        created = _jira_datetime(row[first["Created"]], timezone_name)
        updated = _jira_datetime(row[first["Updated"]], timezone_name)
        revision = updated.isoformat(timespec="microseconds")
        description = row[first["Description"]].strip()
        context_names = (
            "Parent",
            "Parent key",
            "Parent summary",
            "Sprint",
            "Team Name",
            "Custom field (Goals)",
            "Fix versions",
            "Components",
            "Due date",
            "Resolution",
        )
        context = []
        for name in context_names:
            values = _all(row, header, name)
            if values:
                context.append(f"{name}: {', '.join(dict.fromkeys(values))}")
        if context:
            description = (description + "\n\n" if description else "") + "\n".join(context)
        truncated = len(description) > 100_000
        if truncated:
            description = description[:100_000].rstrip()
            truncations["issue_description_character_bound"] += 1
        reporter = _jira_user(
            row[optional_first["Reporter Id"]] if "Reporter Id" in optional_first else "",
            row[optional_first["Reporter"]] if "Reporter" in optional_first else "",
        )
        assignee = _jira_user(
            row[optional_first["Assignee Id"]] if "Assignee Id" in optional_first else "",
            row[optional_first["Assignee"]] if "Assignee" in optional_first else "",
        )
        labels = tuple(sorted(set(_all(row, header, "Labels"))))
        authority = TrialSourceAuthorityAssertionV1(
            tenant_id=config.tenant_id,
            source_instance_id=config.source_instance_id,
            connector_installation_id=config.connector_installation_id,
            installation_generation=config.installation_generation,
        )
        claim = JiraSourceContainerClaimV2(reference_value=project_id, display_name=project_name)
        subject = JiraSourceSubjectClaimV2(reference_value=issue_id, display_name=issue_key)
        issue = NormalizedObservationV2(
            authority_assertion=authority,
            provider_item_id=f"jira:issue:{issue_id}",
            provider_revision_id=revision,
            immutable_event_id=f"jira:issue:{issue_id}:{revision}",
            payload=JiraIssueObservationPayloadV2(
                issue_id=issue_id,
                issue_key=issue_key,
                project_id=project_id,
                summary=issue_summary,
                description=description or None,
                issue_type=row[first["Issue Type"]].strip() or "Unknown",
                status=row[first["Status"]].strip() or "Unknown",
                status_category=row[first["Status category"]].strip() or "unknown",
                priority=(row[optional_first["Priority"]].strip() or None)
                if "Priority" in optional_first
                else None,
                labels=labels,
                reporter=reporter,
                assignee=assignee,
                created_at=created,
                updated_at=updated,
                truncated=truncated,
            ),
            source_created_at=created,
            source_updated_at=updated,
            author_locator=None,
            source_locator=f"jira://offline/{issue_key}",
            container_claim=claim,
            subject_claim=subject,
            attributes=(("jira_export_timezone", timezone_name),),
            raw_objects=(_lineage(receipt),),
            normalizer_version="jira-csv-normalizer-v1",
        )
        staged += int(spool.stage(issue))
        for ordinal, comment_raw in enumerate(_all(row, header, "Comment")):
            parts = comment_raw.split(";", 2)
            if len(parts) != 3:
                skipped["malformed_comment"] += 1
                continue
            try:
                comment_at = _jira_datetime(parts[0], timezone_name)
            except ValueError:
                skipped["malformed_comment_timestamp"] += 1
                continue
            author_id = parts[1].strip()
            body = unicodedata.normalize("NFC", parts[2]).strip()
            if not body:
                skipped["empty_comment"] += 1
                continue
            comment_truncated = len(body) > 100_000
            if comment_truncated:
                body = body[:100_000].rstrip()
                truncations["comment_character_bound"] += 1
            comment_id = hashlib.sha256(
                f"{issue_id}\0{ordinal}\0{comment_raw}".encode()
            ).hexdigest()
            comment_author = _jira_user(author_id, author_id)
            comment_revision = comment_at.isoformat(timespec="microseconds")
            comment = NormalizedObservationV2(
                authority_assertion=authority,
                provider_item_id=f"jira:comment:{comment_id}",
                provider_revision_id=comment_revision,
                immutable_event_id=f"jira:comment:{comment_id}:{comment_revision}",
                payload=JiraCommentObservationPayloadV2(
                    comment_id=comment_id,
                    issue_id=issue_id,
                    issue_key=issue_key,
                    project_id=project_id,
                    author=comment_author,
                    body=body,
                    created_at=comment_at,
                    updated_at=comment_at,
                    truncated=comment_truncated,
                ),
                source_created_at=comment_at,
                source_updated_at=comment_at,
                author_locator=f"jira:user:{author_id}" if author_id else None,
                source_locator=f"jira://offline/{issue_key}/comment/{comment_id}",
                container_claim=claim,
                subject_claim=subject,
                attributes=(("jira_export_timezone", timezone_name),),
                raw_objects=(_lineage(receipt),),
                normalizer_version="jira-csv-normalizer-v1",
            )
            staged += int(spool.stage(comment))
    summary = OfflinePreparationSummaryV1(
        source_type="jira",
        captured_records=rows_seen,
        staged_observations=staged,
        skips=_reason_counts(skipped),
        truncations=_reason_counts(truncations),
    )
    spool.seal(skips=summary.skips, truncations=summary.truncations)
    return summary


class _ReadableHtml(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._ignored = 0
        self._kind: str | None = None
        self._parts: list[str] = []
        self.blocks: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "svg", "nav", "footer"}:
            self._ignored += 1
            return
        if self._ignored:
            return
        if tag in {"h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "pre"}:
            self._flush()
            self._kind = tag

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "svg", "nav", "footer"} and self._ignored:
            self._ignored -= 1
            return
        if not self._ignored and tag == self._kind:
            self._flush()

    def handle_data(self, data: str) -> None:
        if not self._ignored and self._kind is not None:
            text = " ".join(data.split())
            if text:
                self._parts.append(text)

    def _flush(self) -> None:
        if self._kind is not None and self._parts:
            self.blocks.append((self._kind, " ".join(self._parts)))
        self._kind = None
        self._parts = []

    def finish(self) -> tuple[tuple[str, str], ...]:
        self._flush()
        return tuple(self.blocks)


def _public_web_digest(config: PublicWebCaptureConfigV1) -> str:
    return _digest({"adapter": "public-web-v1", "config": config.model_dump(mode="json")})


def capture_public_web_v1(
    custody: TrialFileCustody,
    config: PublicWebCaptureConfigV1,
) -> int:
    custody.bind_authority(_authority(config, _public_web_digest(config)))
    resources: list[str] = []
    for item in config.documents:
        resource = f"url:{hashlib.sha256(item.url.encode()).hexdigest()}"
        if custody.checkpoint("web", resource).complete:
            resources.append(resource)
            continue
        request = urllib.request.Request(
            item.url,
            headers={"User-Agent": "FyralisCompanySnapshot/1.0 (+https://www.fyralis.com)"},
        )
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                raw = response.read(10_000_001)
        except urllib.error.HTTPError as error:
            raise RuntimeError(
                f"public web capture returned HTTP {error.code}: {item.url}"
            ) from error
        if len(raw) > 10_000_000:
            raise RuntimeError(f"public web document exceeded byte bound: {item.url}")
        custody.commit_page(
            source_type="web",
            resource_id=resource,
            cursor_before=None,
            cursor_after=None,
            complete=True,
            raw_response=raw,
        )
        resources.append(resource)
    custody.seal("web", tuple(resources))
    return len(resources)


def _web_blocks(raw: bytes, item_id: str) -> tuple[NotionBlockObservationV1, ...]:
    text = raw.decode("utf-8", errors="replace")
    if text.lstrip().startswith(("{", "[")):
        with contextlib.suppress(json.JSONDecodeError):
            text = json.dumps(json.loads(text), ensure_ascii=False, indent=2)
        markdown_blocks, _ = _markdown_blocks(text, f"web:{item_id}", 500_000)
        return markdown_blocks
    if "<html" not in text[:2000].lower() and "<!doctype" not in text[:2000].lower():
        markdown_blocks, _ = _markdown_blocks(text, f"web:{item_id}", 500_000)
        return markdown_blocks
    parser = _ReadableHtml()
    parser.feed(text)
    blocks: list[NotionBlockObservationV1] = []
    seen: set[tuple[str, str]] = set()
    for ordinal, (tag, rendered) in enumerate(parser.finish()):
        marker = (tag, rendered)
        if marker in seen:
            continue
        seen.add(marker)
        if tag.startswith("h"):
            kind: Literal["heading", "paragraph", "list_item", "code"] = "heading"
            level = int(tag[1])
        elif tag == "li":
            kind = "list_item"
            level = None
        elif tag == "pre":
            kind = "code"
            level = None
        else:
            kind = "paragraph"
            level = None
        blocks.append(
            NotionBlockObservationV1(
                block_id=f"web:{item_id}:{ordinal}",
                parent_block_id=None,
                kind=kind,
                text=rendered[:100_000],
                heading_level=level,
            )
        )
    return tuple(blocks)


def normalize_public_web_v1(
    custody: TrialFileCustody,
    spool: TrialObservationSpool,
    config: PublicWebCaptureConfigV1,
) -> OfflinePreparationSummaryV1:
    _assert_authority(custody, config, _public_web_digest(config))
    manifest = custody.verify_sealed()
    spool.assert_capture(manifest)
    documents = {
        f"url:{hashlib.sha256(item.url.encode()).hexdigest()}": item for item in config.documents
    }
    staged = 0
    skipped: Counter[str] = Counter()
    for receipt, raw in custody.iter_all_pages("web"):
        item = documents.get(receipt.resource_id)
        if item is None:
            raise ValueError("public web capture contains an unconfigured URL")
        item_id = hashlib.sha256(item.url.encode()).hexdigest()
        blocks = _web_blocks(raw, item_id)
        if not blocks or not any(block.kind != "heading" for block in blocks):
            skipped["empty_or_heading_only_document"] += 1
            continue
        observed_at = item.published_at or config.retrieved_at
        revision = receipt.raw_digest
        value = NormalizedObservationV1(
            source_type="web",
            authority_assertion=TrialSourceAuthorityAssertionV1(
                tenant_id=config.tenant_id,
                source_instance_id=config.source_instance_id,
                connector_installation_id=config.connector_installation_id,
                installation_generation=config.installation_generation,
            ),
            provider_item_id=item_id,
            provider_revision_id=revision,
            immutable_event_id=f"web:{item_id}:{revision}",
            payload=WebDocumentObservationPayloadV1(
                url=item.url,
                title=item.title,
                blocks=blocks,
                truncated=False,
            ),
            source_created_at=item.published_at,
            source_updated_at=observed_at,
            author_locator=None,
            source_locator=item.url,
            container_claim=SourceContainerClaimV1(
                reference_namespace="web.url",
                reference_value=item.url,
                display_name=item.title,
                object_kind="document",
            ),
            attributes=(
                ("public_web_authority", "publisher_or_official_repository"),
                ("public_web_retrieved_at", config.retrieved_at.isoformat()),
            ),
            raw_objects=(_lineage(receipt),),
            normalizer_version="public-web-normalizer-v1",
        )
        staged += int(spool.stage(value))
    summary = OfflinePreparationSummaryV1(
        source_type="web",
        captured_records=len(config.documents),
        staged_observations=staged,
        skips=_reason_counts(skipped),
    )
    spool.seal(skips=summary.skips, truncations=())
    return summary


_FIREFLIES_QUERY = """
query Transcripts($fromDate: DateTime, $toDate: DateTime, $limit: Int, $skip: Int) {
  transcripts(fromDate: $fromDate, toDate: $toDate, limit: $limit, skip: $skip) {
    id title date duration host_email participants transcript_url
    meeting_attendees { displayName email }
    sentences { index speaker_id speaker_name text start_time end_time }
  }
}
"""


def _fireflies_request(api_key: str, variables: dict[str, object]) -> bytes:
    request = urllib.request.Request(
        "https://api.fireflies.ai/graphql",
        data=_canonical({"query": _FIREFLIES_QUERY, "variables": variables}),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return bytes(response.read())
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"Fireflies API returned HTTP {error.code}") from error


def _fireflies_digest(config: FirefliesCaptureConfigV1) -> str:
    return _digest({"adapter": "fireflies-graphql-v1", "config": config.model_dump(mode="json")})


def capture_fireflies_v1(
    custody: TrialFileCustody,
    config: FirefliesCaptureConfigV1,
    *,
    api_key: str,
) -> int:
    custody.bind_authority(_authority(config, _fireflies_digest(config)))
    resource = "transcripts"
    checkpoint = custody.checkpoint("fireflies", resource)
    skip = int(checkpoint.cursor or "0")
    total = skip
    while not checkpoint.complete:
        to_date = config.end_date + timedelta(days=1)
        raw = _fireflies_request(
            api_key,
            {
                "fromDate": datetime.combine(config.start_date, day_time.min, UTC)
                .isoformat()
                .replace("+00:00", "Z"),
                "toDate": datetime.combine(to_date, day_time.min, UTC)
                .isoformat()
                .replace("+00:00", "Z"),
                "limit": config.page_size,
                "skip": skip,
            },
        )
        decoded = json.loads(raw)
        if decoded.get("errors"):
            codes = sorted(
                str(item.get("code") or item.get("extensions", {}).get("code") or "unknown")
                for item in decoded["errors"]
                if isinstance(item, dict)
            )
            raise RuntimeError(f"Fireflies GraphQL error codes: {', '.join(codes)}")
        transcripts = decoded.get("data", {}).get("transcripts")
        if not isinstance(transcripts, list):
            raise RuntimeError("Fireflies response lacks transcripts")
        total += len(transcripts)
        if total > config.max_transcripts:
            raise RuntimeError("Fireflies transcript bound exceeded")
        complete = len(transcripts) < config.page_size
        next_skip = None if complete else str(skip + len(transcripts))
        custody.commit_page(
            source_type="fireflies",
            resource_id=resource,
            cursor_before=None if skip == 0 else str(skip),
            cursor_after=next_skip,
            complete=complete,
            raw_response=raw,
        )
        checkpoint = custody.checkpoint("fireflies", resource)
        skip = int(checkpoint.cursor or str(total))
        if not complete:
            time.sleep(1)
    custody.seal("fireflies", (resource,))
    return total


def _fireflies_instant(value: object) -> datetime:
    if not isinstance(value, (int, float)):
        raise ValueError("Fireflies transcript date is malformed")
    seconds = float(value) / 1000 if value > 10_000_000_000 else float(value)
    return datetime.fromtimestamp(seconds, UTC)


def normalize_fireflies_v1(
    custody: TrialFileCustody,
    spool: TrialObservationSpool,
    config: FirefliesCaptureConfigV1,
) -> OfflinePreparationSummaryV1:
    _assert_authority(custody, config, _fireflies_digest(config))
    manifest = custody.verify_sealed()
    spool.assert_capture(manifest)
    staged = 0
    skipped: Counter[str] = Counter()
    truncations: Counter[str] = Counter()
    captured = 0
    for receipt, raw in custody.iter_resource_pages("fireflies", "transcripts"):
        transcripts = json.loads(raw)["data"]["transcripts"]
        captured += len(transcripts)
        for transcript in transcripts:
            transcript_id = transcript.get("id")
            title = transcript.get("title")
            sentences = transcript.get("sentences")
            if (
                not isinstance(transcript_id, str)
                or not transcript_id
                or not isinstance(title, str)
                or not title.strip()
            ):
                skipped["missing_identity_or_title"] += 1
                continue
            if not isinstance(sentences, list) or not sentences:
                skipped["empty_transcript"] += 1
                continue
            blocks: list[NotionBlockObservationV1] = []
            characters = 0
            truncated = False
            for ordinal, sentence in enumerate(sentences):
                if not isinstance(sentence, dict) or not isinstance(sentence.get("text"), str):
                    skipped["malformed_sentence"] += 1
                    continue
                speaker = (
                    sentence.get("speaker_name") or sentence.get("speaker_id") or "Unknown speaker"
                )
                text = unicodedata.normalize("NFC", sentence["text"]).strip()
                if not text:
                    continue
                rendered = f"{speaker}: {text}"
                remaining = config.max_transcript_characters - characters
                if remaining <= 0:
                    truncated = True
                    break
                if len(rendered) > remaining:
                    rendered = rendered[:remaining].rstrip()
                    truncated = True
                if rendered:
                    blocks.append(
                        NotionBlockObservationV1(
                            block_id=f"fireflies:{transcript_id}:{sentence.get('index', ordinal)}",
                            parent_block_id=None,
                            kind="paragraph",
                            text=rendered,
                        )
                    )
                    characters += len(rendered)
                if truncated:
                    break
            if not blocks:
                skipped["empty_transcript"] += 1
                continue
            if truncated:
                truncations["transcript_character_bound"] += 1
            instant = _fireflies_instant(transcript.get("date"))
            revision = instant.isoformat(timespec="microseconds")
            participants = tuple(
                sorted(
                    set(
                        item
                        for item in transcript.get("participants") or []
                        if isinstance(item, str) and item.strip()
                    )
                )
            )
            value = NormalizedObservationV1(
                source_type="fireflies",
                authority_assertion=TrialSourceAuthorityAssertionV1(
                    tenant_id=config.tenant_id,
                    source_instance_id=config.source_instance_id,
                    connector_installation_id=config.connector_installation_id,
                    installation_generation=config.installation_generation,
                ),
                provider_item_id=transcript_id,
                provider_revision_id=revision,
                immutable_event_id=f"fireflies:{transcript_id}:{revision}",
                payload=FirefliesTranscriptObservationPayloadV1(
                    transcript_id=transcript_id,
                    title=title.strip(),
                    host_email=(transcript.get("host_email") or None),
                    participants=participants,
                    blocks=tuple(blocks),
                    duration_minutes=(
                        round(float(transcript["duration"]))
                        if isinstance(transcript.get("duration"), (int, float))
                        else None
                    ),
                    truncated=truncated,
                ),
                source_created_at=instant,
                source_updated_at=instant,
                author_locator=None,
                source_locator=transcript.get("transcript_url") or f"fireflies://{transcript_id}",
                container_claim=SourceContainerClaimV1(
                    reference_namespace="fireflies.transcript.id",
                    reference_value=transcript_id,
                    display_name=title.strip(),
                    object_kind="document",
                ),
                attributes=(("fireflies_meeting_date", instant.isoformat()),),
                raw_objects=(_lineage(receipt),),
                normalizer_version="fireflies-graphql-normalizer-v1",
            )
            staged += int(spool.stage(value))
    summary = OfflinePreparationSummaryV1(
        source_type="fireflies",
        captured_records=captured,
        staged_observations=staged,
        skips=_reason_counts(skipped),
        truncations=_reason_counts(truncations),
    )
    spool.seal(skips=summary.skips, truncations=summary.truncations)
    return summary
