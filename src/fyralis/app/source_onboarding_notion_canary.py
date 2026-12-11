"""Sealed disabled Notion work sample, projected by the actual document renderer/normalizer.

This three-operation preview never claims recursive capture completeness, V3 transport receipts,
canonical admission or publication. Its complete local preview document contains only the sampled
blocks; it is discarded after validation. Full page capture still requires closing metadata and
recursive inventory through the governed owner.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, model_validator

from fyralis.app.source_onboarding import TrialOnboardingError, write_private_contract
from fyralis.connectors import (
    SUPPORTED_PROPERTY_TYPES,
    UNSUPPORTED_BLOCK_TYPES,
    UNSUPPORTED_PROPERTY_TYPES,
    ManagedNotionInstallationConfigV2,
    NotionAcquisitionError,
    NotionClientV1,
    NotionCoverageIssueV1,
    NotionInstallationConfigV1,
    NotionTrustedDataSourceV1,
    NotionTrustedPageV1,
    NotionUnsupportedCoverage,
    SourceHttpClient,
    SourceRuntimeCredentialV1,
    TrialCaptureAuthorityV1,
    TrialFileCustody,
    canonical_notion_object_id,
    normalize_notion_document_v1,
    notion_file_column_value_v1,
    notion_formula_value_v1,
    notion_relation_reference_v1,
    notion_rollup_value_v1,
    render_notion_file_reference_v1,
    validate_notion_property_declarations_v1,
    validate_notion_row_property_coverage_v1,
    verify_notion_bot_identity_v1,
)
from fyralis.connectors import (
    notion_document_instant as _instant,
)
from fyralis.connectors import (
    notion_document_string as _string,
)
from fyralis.connectors import (
    notion_document_title as _title,
)
from fyralis.connectors import (
    notion_list as _list,
)
from fyralis.connectors import (
    notion_object as _object,
)
from fyralis.connectors import (
    notion_object_id as _object_id,
)
from fyralis.connectors import (
    notion_pagination as _pagination,
)
from fyralis.connectors import (
    parse_closed_notion_json as _closed_json,
)
from fyralis.connectors import (
    render_notion_block as _render_block,
)
from fyralis.connectors import write_trial_file_atomically as _atomic_write
from fyralis.evidence import (
    DocumentBlock,
    DocumentBlockKind,
    DocumentEntitlement,
    DocumentOccurrence,
    EntitlementCapability,
)
from fyralis.foundation import Contract


class NotionCanaryCoverageError(TrialOnboardingError):
    """One known sample limit, contextualized by the exact reviewed resource."""

    def __init__(self, issue: NotionCoverageIssueV1, *, display_name: str):
        allowed = {
            "block": UNSUPPORTED_BLOCK_TYPES,
            "property": UNSUPPORTED_PROPERTY_TYPES,
            "attachment": frozenset({"file"}),
        }
        if (
            issue.surface not in allowed
            or issue.provider_type not in allowed[issue.surface]
            or not issue.resource_id
            or len(issue.resource_id) > 2048
            or not display_name
            or len(display_name) > 1024
        ):
            raise ValueError("Notion canary coverage descriptor is invalid")
        self.issue = issue
        self.resource_display_name = display_name
        super().__init__("Notion work sample found a known unsupported coverage limit")


def _coverage_error(
    resource_id: str, display_name: str, error: NotionUnsupportedCoverage
) -> NotionCanaryCoverageError:
    return NotionCanaryCoverageError(
        NotionCoverageIssueV1.from_error(resource_id, error), display_name=display_name
    )


_BASIC_INLINE_PREVIEW_KINDS = frozenset(
    {
        "title",
        "rich_text",
        "number",
        "checkbox",
        "select",
        "multi_select",
        "status",
        "date",
        "url",
        "email",
        "phone_number",
        "unique_id",
    }
)


def _inline_preview(
    properties: dict[str, object], *, limit: int, row_id: str
) -> tuple[dict[str, object], set[str], set[str], set[Literal["relation", "rollup"]]]:
    """Render only finite returned values, never completed property-item inventories."""
    preview: dict[str, object] = {}
    included: set[str] = set()
    omitted: set[str] = set()
    references: set[Literal["relation", "rollup"]] = set()
    for key, raw in sorted(properties.items()):
        value = _object(raw, "sample inline property")
        kind = _string(value.get("type"), "sample property type")
        transformed: object
        if kind in _BASIC_INLINE_PREVIEW_KINDS:
            transformed = value
        elif kind == "formula":
            transformed = {"type": kind, "value": notion_formula_value_v1(value.get(kind))}
        elif kind == "files":
            transformed = {
                "type": kind,
                "references": notion_file_column_value_v1(
                    value.get(kind),
                    row_id=row_id,
                    property_id=_string(value.get("id"), "sample files property ID"),
                ),
            }
        elif kind == "relation":
            has_more = value.get("has_more", False)
            if type(has_more) is not bool:
                raise ValueError("Notion inline relation continuation is malformed")
            transformed = {
                "type": kind,
                "partial_inline": True,
                "references": [
                    notion_relation_reference_v1(item)
                    for item in _list(value.get(kind), "inline relation references")
                ],
                "has_more": has_more,
            }
        elif kind == "rollup":
            rollup = _object(value.get(kind), "sample inline rollup")
            if rollup.get("type") == "array":
                if (
                    set(rollup) != {"type", "function", "array"}
                    or type(rollup.get("array")) is not list
                    or type(rollup.get("function")) is not str
                    or not rollup["function"]
                ):
                    raise ValueError("Notion inline rollup array is malformed")
                # Inline arrays lack final property pagination. Do not serialize arbitrary
                # nested values or invent the completed property-item metadata they require.
                omitted.add(kind)
                continue
            rendered = notion_rollup_value_v1(rollup, [])
            transformed = {
                "type": kind,
                "partial_inline": True,
                "result_type": rendered["type"],
                "value": rendered["value"],
            }
        else:
            omitted.add(kind)
            continue
        if len(preview) >= limit:
            omitted.add(kind)
            continue
        preview[key] = transformed
        included.add(kind)
        if kind == "relation":
            references.add("relation")
        elif kind == "rollup":
            references.add("rollup")
    return preview, included, omitted, references


def _render_canary_block(value: dict[str, object], *, locator: str) -> DocumentBlock | None:
    """Hosted-file metadata is useful preview work, never verified attachment custody."""
    if value.get("type") == "file":
        return render_notion_file_reference_v1(value, parent_id=None, locator=locator)
    return _render_block(value, parent_id=None, locator=locator)


def capture_notion_onboarding_canary_v1(
    *,
    configuration: NotionInstallationConfigV1,
    credential: SourceRuntimeCredentialV1,
    root: Path,
    current_configuration: Callable[[], NotionInstallationConfigV1],
    item_limit: int,
    credential_refresh: Callable[[], SourceRuntimeCredentialV1] | None = None,
) -> int:
    if type(item_limit) is not int or not 1 <= item_limit <= 100:
        raise NotionAcquisitionError("Notion canary item bound is invalid")

    def check_current() -> None:
        if configuration.enabled or current_configuration() != configuration:
            raise NotionAcquisitionError(
                "Notion canary disabled authority changed; review scope again"
            )

    check_current()
    selected_id = min(configuration.allowed_page_ids)
    selected = next(
        (item for item in configuration.selected_pages if item.page_id == selected_id), None
    )
    if selected is None:
        raise NotionAcquisitionError("Notion canary requires reviewed page access classification")
    resources = ("identity", f"page:{selected_id}", f"blocks:{selected_id}")
    digest = hashlib.sha256(
        json.dumps(
            {
                "configuration": configuration.model_dump(mode="json"),
                "item_limit": item_limit,
                "review_root": str(root.resolve()),
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
    custody = TrialFileCustody(root)
    custody.bind_authority(
        TrialCaptureAuthorityV1(
            tenant_id=configuration.tenant_id,
            source_instance_id=configuration.source_instance_id,
            connector_installation_id=configuration.connector_installation_id,
            installation_generation=configuration.installation_generation,
            configuration_digest=digest,
        )
    )
    if custody.is_sealed():
        manifest = custody.verify_sealed()
        if manifest.source_type != "notion" or set(manifest.resource_ids) != set(resources):
            raise NotionAcquisitionError("Notion canary custody scope changed")
    client = NotionClientV1(configuration, credential, credential_refresh=credential_refresh)
    payloads = []
    raw_digests = []
    for resource_id in resources:
        check_current()
        pages = custody.read_resource_pages("notion", resource_id)
        if len(pages) > 1:
            raise NotionAcquisitionError("Notion canary has unexpected pages")
        if not pages:
            if resource_id == "identity":
                response = client._get("/v1/users/me")
            elif resource_id.startswith("page:"):
                response = client._get(f"/v1/pages/{selected_id}")
            else:
                response = client._get(
                    f"/v1/blocks/{selected_id}/children", {"page_size": item_limit}
                )
            check_current()
            custody.commit_page(
                source_type="notion",
                resource_id=resource_id,
                cursor_before=None,
                cursor_after=None,
                complete=True,
                raw_response=response.raw,
            )
            pages = custody.read_resource_pages("notion", resource_id)
        receipt, raw = pages[0]
        if (
            len(raw) != receipt.raw_length
            or len(raw) > configuration.http_limits.max_response_bytes
        ):
            raise NotionAcquisitionError("Notion canary exceeded its response bound")
        payloads.append(_closed_json(raw))
        raw_digests.append(receipt.raw_digest)
    identity, metadata, block_page = payloads
    verify_notion_bot_identity_v1(
        identity,
        expected_workspace_id=configuration.expected_workspace_identity,
        authorized_bot_id=configuration.authorized_bot_id,
    )
    if metadata.get("id") != selected_id:
        raise NotionAcquisitionError("Notion canary page does not match selected scope")
    for name in ("archived", "in_trash"):
        value = metadata.get(name, False)
        if type(value) is not bool or value:
            raise NotionAcquisitionError("Notion canary page is unavailable")
    created = _instant(metadata.get("created_time"), "created time")
    updated = _instant(metadata.get("last_edited_time"), "last edited time")
    title = _title(metadata) or selected.display_name
    _pagination(block_page)
    values = _list(block_page.get("results"), "block results")
    if len(values) > item_limit:
        raise NotionAcquisitionError("Notion canary exceeded its item bound")
    blocks = []
    ids = set()
    locator = f"notion://{configuration.expected_workspace_identity}/{selected_id}"
    for raw_value in values:
        value = _object(raw_value, "block")
        if type(value.get("has_children")) is not bool:
            raise NotionAcquisitionError("Notion canary block child marker is malformed")
        block_id = value.get("id")
        if type(block_id) is not str or block_id in ids:
            raise NotionAcquisitionError("Notion canary block identity is invalid or repeated")
        ids.add(block_id)
        try:
            rendered = _render_canary_block(value, locator=f"{locator}#{block_id}")
        except NotionUnsupportedCoverage as error:
            raise _coverage_error(f"page/{selected_id}", selected.display_name, error) from error
        if rendered is not None:
            blocks.append(rendered)
    if sum(len(item.text) for item in blocks) > configuration.limits.max_characters_per_page:
        raise NotionAcquisitionError("Notion canary exceeded its character bound")
    if blocks:
        # This local complete document represents exactly the bounded sample, never the full page.
        preview = DocumentOccurrence(
            tenant_id=configuration.tenant_id,
            source_instance_id=configuration.source_instance_id,
            document_key=f"notion:canary-preview:{selected_id}",
            revision_key=updated.isoformat(),
            revision_order=0,
            title=title,
            source_locator=locator,
            mime_type="application/vnd.notion.canary-preview",
            source_created_at=created,
            source_updated_at=updated,
            access=selected.access,
            entitlement=DocumentEntitlement(
                capability=EntitlementCapability.UNAVAILABLE, observed_at=datetime.now(UTC)
            ),
            raw_content_digest=hashlib.sha256("".join(raw_digests).encode()).hexdigest(),
            blocks=tuple(blocks),
        )
        normalize_notion_document_v1(preview)
    check_current()
    custody.seal("notion", resources)
    custody.verify_sealed()
    check_current()
    return len(blocks)


__all__ = ["capture_notion_onboarding_canary_v1"]


# Managed previews are deliberately separate from the preserved V1 three-operation caller.


class NotionCanaryReviewV2(Contract):
    schema_version: Literal["notion-canary-review-v2"] = "notion-canary-review-v2"
    tenant_id: str
    connector_installation_id: str
    installation_generation: int = Field(ge=1)
    configuration_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    capture_root: str
    capture_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    item_limit: int = Field(ge=1, le=100)
    selected_count: int = Field(ge=1)
    sampled_scope_ids: tuple[str, ...]
    sampled_work_count: int = Field(ge=0)
    sampled_row_count: int = Field(ge=0)
    sampled_page_block_count: int = Field(ge=0)
    rendered_body_block_count: int = Field(ge=0)
    captured_body_block_count: int = Field(ge=0)
    metadata_only_row_count: int = Field(ge=0)
    empty_data_source_ids: tuple[str, ...]
    partial_properties: Literal[True] = True
    full_capture: Literal[False] = False
    previewed_property_kinds: tuple[str, ...] = ()
    omitted_property_kinds: tuple[str, ...] = ()
    partial_inline_reference_kinds: tuple[Literal["relation", "rollup"], ...] = ()
    hosted_file_metadata_count: int = Field(default=0, ge=0)
    file_bytes_verified: Literal[False] = False

    @property
    def preview_limits(self) -> tuple[str, ...]:
        messages = [
            "Disabled partial sample only: no canonical publication, complete recursive capture "
            "or complete property inventory was verified."
        ]
        if "formula" in self.previewed_property_kinds:
            messages.append(
                "Formula previews contain provider-returned scalar values; "
                "dependencies were not evaluated."
            )
        if "files" in self.previewed_property_kinds:
            messages.append(
                "File columns contain names, source types and observation references only. "
                "These references are not stable file identities; file bytes and text "
                "extraction were not verified."
            )
        if self.partial_inline_reference_kinds:
            messages.append(
                "Relation and rollup previews are partial inline references or "
                "provider-returned values. "
                "Linked pages were not read or authorized; final property pagination "
                "was not verified."
            )
        if self.omitted_property_kinds:
            messages.append(
                "Property kinds omitted from this bounded preview: "
                + ", ".join(self.omitted_property_kinds)
                + ". These omitted values are not qualified by the sample."
            )
        if self.hosted_file_metadata_count:
            messages.append(
                "Hosted files are metadata, caption and stable reference only. "
                "No file bytes, digest, "
                "download origin, MIME type or parser output were verified by this canary."
            )
        return tuple(messages)

    @model_validator(mode="after")
    def sample_bounds(self) -> Self:
        if (
            not 1 <= len(self.sampled_scope_ids) <= min(self.selected_count, self.item_limit)
            or len(set(self.sampled_scope_ids)) != len(self.sampled_scope_ids)
            or self.sampled_work_count != self.sampled_row_count + self.sampled_page_block_count
            or self.sampled_work_count > self.item_limit
            or not self.rendered_body_block_count
            <= self.captured_body_block_count
            <= self.item_limit
            or self.metadata_only_row_count > self.sampled_row_count
            or self.hosted_file_metadata_count > self.rendered_body_block_count
            or any(
                kinds != tuple(sorted(set(kinds))) or not set(kinds) <= SUPPORTED_PROPERTY_TYPES
                for kinds in (self.previewed_property_kinds, self.omitted_property_kinds)
            )
            or self.partial_inline_reference_kinds
            != tuple(sorted(set(self.partial_inline_reference_kinds)))
            or not set(self.partial_inline_reference_kinds) <= set(self.previewed_property_kinds)
            or any(
                f"data_source:{key}" not in self.sampled_scope_ids
                for key in self.empty_data_source_ids
            )
        ):
            raise ValueError("Notion canary review exceeds its actual sampled bounds")
        return self


class NotionCanaryReviewPointerV2(Contract):
    schema_version: Literal["notion-canary-review-pointer-v2"] = "notion-canary-review-pointer-v2"
    capture_directory: str
    review_digest: str = Field(pattern=r"^[a-f0-9]{64}$")


def _managed_config_digest(configuration: ManagedNotionInstallationConfigV2) -> str:
    return hashlib.sha256(configuration.model_dump_json().encode()).hexdigest()


def _sample_resources(
    configuration: ManagedNotionInstallationConfigV2, limit: int
) -> tuple[str, ...]:
    pages = [f"page:{item.page_id}" for item in configuration.selected_pages]
    sources = [f"data_source:{item.data_source_id}" for item in configuration.selected_data_sources]
    # Include both families when the existing bound permits two samples; remain deterministic.
    result: list[str] = []
    while (pages or sources) and len(result) < limit:
        for group in (pages, sources):
            if group and len(result) < limit:
                result.append(group.pop(0))
    return tuple(result)


def capture_notion_onboarding_canary_v2(
    *,
    configuration: ManagedNotionInstallationConfigV2,
    credential: SourceRuntimeCredentialV1,
    root: Path,
    current_configuration: Callable[[], ManagedNotionInstallationConfigV2],
    item_limit: int,
    credential_refresh: Callable[[], SourceRuntimeCredentialV1] | None = None,
) -> NotionCanaryReviewV2:
    if type(item_limit) is not int or not 1 <= item_limit <= 100:
        raise NotionAcquisitionError("Notion canary item bound is invalid")

    def current() -> None:
        if configuration.enabled or current_configuration() != configuration:
            raise NotionAcquisitionError("Notion canary scope changed; review selection again")

    current()
    digest = _managed_config_digest(configuration)
    capture_configuration_digest = hashlib.sha256(
        f"{digest}:{item_limit}:{root.resolve()}".encode()
    ).hexdigest()
    custody = TrialFileCustody(root)
    custody.bind_authority(
        TrialCaptureAuthorityV1(
            tenant_id=configuration.tenant_id,
            source_instance_id=configuration.source_instance_id,
            connector_installation_id=configuration.connector_installation_id,
            installation_generation=configuration.installation_generation,
            configuration_digest=capture_configuration_digest,
        )
    )
    client = SourceHttpClient(
        base_url=configuration.base_url,
        credential=credential,
        credential_refresh=credential_refresh,
        limits=configuration.http_limits,
        default_headers={"Notion-Version": "2025-09-03"},
        request_budget=configuration.limits.max_requests,
    )
    resources, raw_digests = [], []

    def capture(
        resource: str,
        path: str,
        *,
        query: Mapping[str, str | int] | None = None,
        body: Mapping[str, object] | None = None,
    ) -> dict[str, object]:
        current()
        pages = custody.read_resource_pages("notion", resource)
        if len(pages) > 1:
            raise NotionAcquisitionError("Notion sample has unexpected extra pages")
        if not pages:
            if custody.is_sealed():
                raise NotionAcquisitionError("Notion sealed sample is missing its resource")
            response = (
                client.get(path, query=query) if body is None else client.post_json(path, body)
            )
            current()
            custody.commit_page(
                source_type="notion",
                resource_id=resource,
                cursor_before=None,
                cursor_after=None,
                complete=True,
                raw_response=response.raw,
            )
            pages = custody.read_resource_pages("notion", resource)
        receipt, raw = pages[0]
        if (
            len(raw) != receipt.raw_length
            or len(raw) > configuration.http_limits.max_response_bytes
        ):
            raise NotionAcquisitionError("Notion sample exceeded its response bound")
        resources.append(resource)
        raw_digests.append(receipt.raw_digest)
        return _closed_json(raw)

    identity = capture("sample:identity", "/v1/users/me")
    verify_notion_bot_identity_v1(
        identity,
        expected_workspace_id=configuration.expected_workspace_identity,
        authorized_bot_id=configuration.authorized_bot_id,
    )
    sampled = _sample_resources(configuration, item_limit)
    labels: dict[str, NotionTrustedPageV1 | NotionTrustedDataSourceV1] = {
        f"page:{item.page_id}": item for item in configuration.selected_pages
    }
    labels.update(
        {f"data_source:{item.data_source_id}": item for item in configuration.selected_data_sources}
    )
    rows = page_blocks = body_blocks = captured_body_blocks = metadata_only_rows = 0
    empty = []
    previewed_kinds: set[str] = set()
    omitted_kinds: set[str] = set()
    partial_kinds: set[Literal["relation", "rollup"]] = set()
    hosted_metadata = 0
    for index, scope in enumerate(sampled):
        kind, identifier = scope.split(":", 1)
        remaining_resources = len(sampled) - index
        work_quota = max(1, (item_limit - rows - page_blocks) // remaining_resources)
        block_quota = max(0, (item_limit - captured_body_blocks) // remaining_resources)
        selected = labels[scope]
        if kind == "page":
            metadata = capture(f"sample:{scope}:metadata", f"/v1/pages/{identifier}")
            if canonical_notion_object_id(str(metadata.get("id"))) != identifier:
                raise NotionAcquisitionError(
                    "Notion sample page identity differs from selected scope"
                )
            coverage_resource = f"page/{identifier}"
            quota = min(work_quota, block_quota)
            body = capture(
                f"sample:{scope}:blocks",
                f"/v1/blocks/{identifier}/children",
                query={"page_size": quota},
            )
            row_id = identifier
            inline = None
        else:
            schema = capture(f"sample:{scope}:schema", f"/v1/data_sources/{identifier}")
            if (
                schema.get("object") != "data_source"
                or canonical_notion_object_id(str(schema.get("id"))) != identifier
                or type(schema.get("properties")) is not dict
            ):
                raise NotionAcquisitionError(
                    "Notion sample table schema differs from selected scope"
                )
            try:
                validate_notion_property_declarations_v1(schema["properties"])
            except NotionUnsupportedCoverage as error:
                raise _coverage_error(
                    f"data_source/{identifier}", selected.display_name, error
                ) from error
            response = capture(
                f"sample:{scope}:query",
                f"/v1/data_sources/{identifier}/query",
                body={
                    "page_size": 1,
                    "sorts": [{"timestamp": "last_edited_time", "direction": "descending"}],
                },
            )
            _pagination(response)
            values = _list(response.get("results"), "sample table rows")
            if len(values) > 1:
                raise NotionAcquisitionError("Notion canary row sample exceeded one row")
            if not values:
                if response.get("has_more") is False:
                    empty.append(identifier)
                continue
            metadata = _object(values[0], "sample row")
            parent = _object(metadata.get("parent"), "sample row parent")
            if (
                metadata.get("object") != "page"
                or parent.get("type") != "data_source_id"
                or canonical_notion_object_id(str(parent.get("data_source_id"))) != identifier
            ):
                raise NotionAcquisitionError("Notion sampled row belongs to another table")
            row_id = canonical_notion_object_id(_object_id(metadata.get("id"), "sample row ID"))
            inline = _object(metadata.get("properties"), "sample inline properties")
            coverage_resource = f"data_source/{identifier}/page/{row_id}"
            try:
                validate_notion_row_property_coverage_v1(inline)
            except NotionUnsupportedCoverage as error:
                raise _coverage_error(coverage_resource, selected.display_name, error) from error
            # Inline values are explicitly partial. Do not manufacture completed property receipts.
            try:
                inline, included, omitted, partial = _inline_preview(
                    inline, limit=item_limit, row_id=row_id
                )
            except NotionUnsupportedCoverage as error:
                raise _coverage_error(coverage_resource, selected.display_name, error) from error
            previewed_kinds.update(included)
            omitted_kinds.update(omitted)
            partial_kinds.update(partial)
            body = capture(
                f"sample:{scope}:row:{row_id}:blocks",
                f"/v1/blocks/{row_id}/children",
                query={"page_size": max(1, block_quota)},
            )
            quota = block_quota
            rows += 1
        _pagination(body)
        raw_blocks = _list(body.get("results"), "sample body blocks")
        if len(raw_blocks) > max(1, quota):
            raise NotionAcquisitionError("Notion sample body exceeded its shared block bound")
        captured_body_blocks += len(raw_blocks)
        blocks = []
        seen_ids = set()
        for raw_block in raw_blocks[:quota]:
            value = _object(raw_block, "sample body block")
            block_id = _object_id(value.get("id"), "sample block ID")
            if type(value.get("has_children")) is not bool or block_id in seen_ids:
                raise NotionAcquisitionError(
                    "Notion sampled block identity is malformed or repeated"
                )
            seen_ids.add(block_id)
            try:
                block = _render_canary_block(
                    value,
                    locator=(
                        f"notion://{configuration.expected_workspace_identity}/"
                        f"{row_id}#{value['id']}"
                    ),
                )
            except NotionUnsupportedCoverage as error:
                raise _coverage_error(coverage_resource, selected.display_name, error) from error
            if block is not None:
                blocks.append(block)
                if dict(block.attributes).get("notion_file_bytes") == "not_verified":
                    hosted_metadata += 1
        body_blocks += len(blocks)
        if kind == "page":
            page_blocks += len(blocks)
        for flag in ("archived", "in_trash"):
            if metadata.get(flag, False) is not False:
                raise NotionAcquisitionError("Notion sampled page or row is unavailable")
        created = _instant(metadata.get("created_time"), "sample creation time")
        updated = _instant(metadata.get("last_edited_time"), "sample last edited time")
        if not blocks and not inline:
            if kind == "data_source":
                metadata_only_rows += 1
            continue
        title = _title(metadata) or (
            "Untitled Notion row" if kind == "data_source" else selected.display_name
        )
        locator = f"notion://{configuration.expected_workspace_identity}/{row_id}"
        if inline:
            blocks.insert(
                0,
                DocumentBlock(
                    kind=DocumentBlockKind.CODE,
                    text=json.dumps(
                        inline, ensure_ascii=False, sort_keys=True, separators=(",", ":")
                    ),
                    native_block_id=f"canary-inline-properties:{row_id}",
                    source_locator=locator,
                    attributes=(("partial_properties", "true"),),
                ),
            )
        if sum(len(block.text) for block in blocks) > configuration.limits.max_characters_per_page:
            raise NotionAcquisitionError("Notion preview exceeded its character bound")
        updated = _instant(metadata.get("last_edited_time"), "sample last edited time")
        preview = DocumentOccurrence(
            tenant_id=configuration.tenant_id,
            source_instance_id=configuration.source_instance_id,
            document_key=f"notion:canary-preview:{scope}:{row_id}",
            revision_key=updated.isoformat(),
            revision_order=int(updated.timestamp() * 1_000_000),
            title=title,
            source_locator=locator,
            mime_type="application/vnd.notion.canary-preview",
            source_created_at=created,
            source_updated_at=updated,
            access=selected.access,
            entitlement=DocumentEntitlement(
                capability=EntitlementCapability.UNAVAILABLE, observed_at=datetime.now(UTC)
            ),
            raw_content_digest=hashlib.sha256("".join(raw_digests).encode()).hexdigest(),
            blocks=tuple(blocks),
        )
        normalize_notion_document_v1(preview)
    current()
    custody.seal("notion", tuple(resources))
    manifest = custody.verify_sealed()
    review = NotionCanaryReviewV2(
        tenant_id=configuration.tenant_id,
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=configuration.installation_generation,
        configuration_digest=digest,
        capture_root=str(root.resolve()),
        capture_digest=manifest.capture_digest,
        item_limit=item_limit,
        selected_count=len(configuration.scope_ids),
        sampled_scope_ids=sampled,
        sampled_work_count=rows + page_blocks,
        sampled_row_count=rows,
        sampled_page_block_count=page_blocks,
        rendered_body_block_count=body_blocks,
        captured_body_block_count=captured_body_blocks,
        metadata_only_row_count=metadata_only_rows,
        empty_data_source_ids=tuple(empty),
        previewed_property_kinds=tuple(sorted(previewed_kinds)),
        omitted_property_kinds=tuple(sorted(omitted_kinds)),
        partial_inline_reference_kinds=tuple(sorted(partial_kinds)),
        hosted_file_metadata_count=hosted_metadata,
    )
    review_path = root / "review-v2.json"
    if (
        review_path.exists()
        and NotionCanaryReviewV2.model_validate_json(review_path.read_bytes(), strict=True)
        != review
    ):
        raise NotionAcquisitionError("Notion sealed review already exists with different metadata")
    if not review_path.exists():
        write_private_contract(review_path, review)
    return review


def publish_notion_canary_review_v2(configuration_path: Path, review: NotionCanaryReviewV2) -> None:
    root = Path(review.capture_root)
    if root.parent.resolve() != configuration_path.parent.resolve() or root.is_symlink():
        raise NotionAcquisitionError("Notion review escaped its expected capture directory")
    review_path = root / "review-v2.json"
    pointer = NotionCanaryReviewPointerV2(
        capture_directory=root.name,
        review_digest=hashlib.sha256(review_path.read_bytes()).hexdigest(),
    )
    # Only the small latest-review pointer is replaceable. Every capture/review stays immutable.
    _atomic_write(
        configuration_path.parent / "notion-canary-review-v2.json",
        (pointer.model_dump_json() + "\n").encode(),
    )


def validate_notion_canary_review_v2(
    configuration_path: Path,
    configuration: ManagedNotionInstallationConfigV2,
    *,
    expected_count: int | None = None,
) -> NotionCanaryReviewV2:
    def protected(path: Path) -> bytes:
        if (
            path.is_symlink()
            or not path.is_file()
            or path.stat().st_mode & 0o077
            or path.stat().st_size > 1_048_576
        ):
            raise NotionAcquisitionError(
                "Notion canary review is missing or unprotected; run a fresh sample"
            )
        return path.read_bytes()

    pointer = NotionCanaryReviewPointerV2.model_validate_json(
        protected(configuration_path.parent / "notion-canary-review-v2.json"), strict=True
    )
    if Path(
        pointer.capture_directory
    ).name != pointer.capture_directory or not pointer.capture_directory.startswith(
        f"notion-canary-g{configuration.installation_generation}-"
    ):
        raise NotionAcquisitionError("Notion canary pointer escaped the current generation")
    root = configuration_path.parent / pointer.capture_directory
    if root.is_symlink() or root.resolve().parent != configuration_path.parent.resolve():
        raise NotionAcquisitionError("Notion canary root escaped its protected directory")
    encoded = protected(root / "review-v2.json")
    if hashlib.sha256(encoded).hexdigest() != pointer.review_digest:
        raise NotionAcquisitionError("Notion canary review digest changed; run a fresh sample")
    review = NotionCanaryReviewV2.model_validate_json(encoded, strict=True)
    if (
        review.tenant_id != configuration.tenant_id
        or review.connector_installation_id != configuration.connector_installation_id
        or review.installation_generation != configuration.installation_generation
        or review.configuration_digest != _managed_config_digest(configuration)
        or review.capture_root != str(root.resolve())
        or review.selected_count != len(configuration.scope_ids)
        or not set(review.sampled_scope_ids) <= set(configuration.scope_ids)
        or review.sampled_scope_ids != _sample_resources(configuration, review.item_limit)
        or (expected_count is not None and review.sampled_work_count != expected_count)
    ):
        raise NotionAcquisitionError(
            "Notion sample does not match current reviewed scope; run a fresh canary"
        )
    capture_configuration_digest = hashlib.sha256(
        f"{review.configuration_digest}:{review.item_limit}:{root.resolve()}".encode()
    ).hexdigest()
    custody = TrialFileCustody(root)
    expected_authority = TrialCaptureAuthorityV1(
        tenant_id=configuration.tenant_id,
        source_instance_id=configuration.source_instance_id,
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=configuration.installation_generation,
        configuration_digest=capture_configuration_digest,
    )
    if custody.authority() != expected_authority:
        raise NotionAcquisitionError("Notion sealed sample authority differs from reviewed scope")
    if custody.verify_sealed().capture_digest != review.capture_digest:
        raise NotionAcquisitionError("Notion sealed sample changed; run a fresh canary")
    return review
