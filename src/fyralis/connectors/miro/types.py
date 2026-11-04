from __future__ import annotations

import hashlib
import json
import unicodedata
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, JsonValue, field_validator, model_validator

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpIngestionReceiptV1,
    McpInstallationAuthorityV1,
)
from fyralis.foundation import Contract, SourceInstanceId, TenantId

NonBlank = Annotated[str, Field(min_length=1, max_length=2048, pattern=r"\S")]
MiroId = Annotated[str, Field(min_length=1, max_length=512, pattern=r"^[^\s/]+$")]

MIRO_ENDPOINT = "https://mcp.miro.com"
MIRO_READ_TOOLS = (
    "blog_post_list",
    "board_get_space",
    "board_search_boards",
    "canvas_read_as_svg",
    "canvas_search",
    "comment_list_comments",
    "content_item_list_roles",
    "image_get_data",
    "prototype_read",
    "space_list",
    "space_list_boards",
    "space_list_children",
    "table_list_rows",
    "user_who_am_i",
)

MIRO_COVERAGE_GAPS = (
    "tool input and result schemas are provider-free negotiated fixtures pending live "
    "qualification",
    "board_show is an interactive preview, not a durable source read",
    "canvas_get_canvas_composer_skill and canvas_load_format_skill are authoring guidance",
    "canvas_get_html_upload_url, image_get_upload_url, and prototype_get_upload_url reserve "
    "upload slots",
    "image_get_url returns an ephemeral download URL rather than durable image bytes",
    "table_get_latest_update_history lacks a safely discoverable Latest Update field identity",
    "user_search_organization_users and get_brand_context are organization authoring context, "
    "not team-board content",
)


class MiroMcpAuthorityV2(Contract):
    schema_version: Literal["miro-mcp-authority-v2"] = "miro-mcp-authority-v2"
    enabled: bool = False
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: Annotated[int, Field(ge=1)]
    team_id: MiroId
    excluded_board_ids: tuple[MiroId, ...] = ()
    excluded_space_ids: tuple[MiroId, ...] = ()
    excluded_section_ids: tuple[MiroId, ...] = ()
    maximum_calls: Annotated[int, Field(ge=1, le=10_000)] = 1_000
    maximum_items: Annotated[int, Field(ge=1, le=1_000_000)] = 100_000
    maximum_total_result_bytes: Annotated[int, Field(ge=1024, le=1_073_741_824)] = 134_217_728
    maximum_space_depth: Annotated[int, Field(ge=1, le=64)] = 16
    mcp: McpInstallationAuthorityV1

    @field_validator("excluded_board_ids", "excluded_space_ids", "excluded_section_ids")
    @classmethod
    def exclusions_are_unique_and_sorted(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        normalized = tuple(sorted(unicodedata.normalize("NFC", value) for value in values))
        if len(normalized) != len(set(normalized)):
            raise ValueError("Miro exclusions must be unique")
        return normalized

    @model_validator(mode="after")
    def generic_authority_is_exact_miro_profile(self) -> MiroMcpAuthorityV2:
        generic = self.mcp
        if (
            generic.enabled != self.enabled
            or generic.tenant_id != self.tenant_id
            or generic.source_instance_id != self.source_instance_id
            or generic.connector_installation_id != self.connector_installation_id
            or generic.installation_generation != self.installation_generation
        ):
            raise ValueError("Miro authority does not match generic MCP authority")
        if generic.source_type != "miro" or generic.server_url != MIRO_ENDPOINT:
            raise ValueError("Miro authority requires the official Miro MCP endpoint")
        if generic.allowed_tool_names != MIRO_READ_TOOLS:
            raise ValueError("Miro authority requires exactly the qualified read tools")
        if generic.expected_tool_profile_digest is None:
            raise ValueError("Miro authority requires a pinned selected-tool profile")
        return self


MiroResourceKind = Literal[
    "identity",
    "space",
    "section",
    "board",
    "board_space",
    "access_role",
    "canvas_search",
    "canvas_svg",
    "comment",
    "table",
    "image",
    "prototype",
    "blog_post",
]


class MiroResourceSnapshotV2(Contract):
    schema_version: Literal["miro-resource-snapshot-v2"] = "miro-resource-snapshot-v2"
    team_id: MiroId
    resource_kind: MiroResourceKind
    resource_id: MiroId
    board_id: MiroId | None = None
    parent_id: MiroId | None = None
    payload: dict[str, JsonValue]

    @property
    def revision_key(self) -> str:
        return _semantic_digest(self.model_dump(mode="json"))


class MiroDiscoveryGapV2(Contract):
    board_id: MiroId
    disposition: Literal["inaccessible", "unsearchable"]
    detail: NonBlank


class MiroCoverageReceiptV2(Contract):
    schema_version: Literal["miro-coverage-receipt-v2"] = "miro-coverage-receipt-v2"
    team_id: MiroId
    discovery_methods: tuple[Literal["team_board_search", "space_traversal"], ...]
    discovered_board_ids: tuple[MiroId, ...]
    excluded_board_ids: tuple[MiroId, ...]
    observed_board_ids: tuple[MiroId, ...]
    inaccessible_board_ids: tuple[MiroId, ...] = ()
    unassigned_board_ids: tuple[MiroId, ...] = ()
    unsearchable_board_ids: tuple[MiroId, ...] = ()
    discovery_gaps: tuple[MiroDiscoveryGapV2, ...] = ()
    coverage_gaps: tuple[NonBlank, ...] = MIRO_COVERAGE_GAPS
    discovery_surfaces_exhausted: Literal[True] = True
    board_search_enumeration_available: bool
    all_discovered_boards_disposed: Literal[True] = True
    mcp_discoverable_coverage_complete: bool
    board_capture_complete: bool
    certified_team_inventory_complete: Literal[False] = False
    absence_is_deletion_evidence: Literal[False] = False
    current_board_absence_disposition: Literal["absence_is_not_deletion"] = (
        "absence_is_not_deletion"
    )

    @model_validator(mode="after")
    def discovered_boards_have_one_terminal_disposition(self) -> MiroCoverageReceiptV2:
        discovered = set(self.discovered_board_ids)
        terminal = (
            set(self.observed_board_ids),
            set(self.excluded_board_ids),
            set(self.inaccessible_board_ids),
        )
        if any(not values <= discovered for values in terminal):
            raise ValueError("Miro coverage disposition escaped discovered boards")
        if any(
            terminal[index].intersection(terminal[other])
            for index in range(3)
            for other in range(index + 1, 3)
        ):
            raise ValueError("Miro coverage terminal dispositions overlap")
        if set().union(*terminal) != discovered:
            raise ValueError("Miro coverage left discovered boards undisposed")
        if self.mcp_discoverable_coverage_complete != self.board_search_enumeration_available:
            raise ValueError("Miro MCP coverage claim contradicts board-search enumeration")
        if self.board_capture_complete != (not self.inaccessible_board_ids):
            raise ValueError("Miro board capture claim contradicts inaccessible dispositions")
        gaps = {(gap.board_id, gap.disposition) for gap in self.discovery_gaps}
        expected_gaps = {
            *((board_id, "inaccessible") for board_id in self.inaccessible_board_ids),
            *((board_id, "unsearchable") for board_id in self.unsearchable_board_ids),
        }
        if len(gaps) != len(self.discovery_gaps) or gaps != expected_gaps:
            raise ValueError("Miro discovery gaps changed from coverage dispositions")
        return self


class MiroMcpRunV2(Contract):
    schema_version: Literal["miro-mcp-run-v2"] = "miro-mcp-run-v2"
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: Annotated[int, Field(ge=1)]
    team_id: MiroId
    observed_at: AwareDatetime
    coverage: MiroCoverageReceiptV2
    exchanges: tuple[McpCapturedExchangeV1, ...]
    receipts: tuple[McpIngestionReceiptV1, ...]
    records: tuple[MiroResourceSnapshotV2, ...]
    discovery_pages_complete: Literal[True] = True
    deletion_claims: tuple[()] = ()

    @model_validator(mode="after")
    def custody_matches_exchanges(self) -> MiroMcpRunV2:
        if len(self.exchanges) != len(self.receipts):
            raise ValueError("Miro run requires custody for every exchange")
        for exchange, receipt in zip(self.exchanges, self.receipts, strict=True):
            if hashlib.sha256(exchange.serialize()).hexdigest() != receipt.exchange_digest:
                raise ValueError("Miro run exchange custody digest changed")
        return self


def _semantic_digest(value: dict[str, JsonValue]) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def miro_observation_capture_id_v2(
    authority: MiroMcpAuthorityV2,
    *,
    tool_name: str,
    resource_id: str,
    arguments: dict[str, JsonValue],
    observed_at: datetime,
    call_ordinal: int,
) -> str:
    value = {
        "tenant_id": str(authority.tenant_id),
        "source_instance_id": str(authority.source_instance_id),
        "connector_installation_id": authority.connector_installation_id,
        "installation_generation": authority.installation_generation,
        "team_id": authority.team_id,
        "tool_name": tool_name,
        "resource_id": resource_id,
        "arguments": arguments,
        "observed_at": observed_at.isoformat(),
        "call_ordinal": call_ordinal,
    }
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()[:32]
