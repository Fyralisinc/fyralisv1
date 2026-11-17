"""Finite, actionable coverage limits; never an authority or malformed-input escape hatch."""

from dataclasses import dataclass
from typing import Literal

# Explicit provider types, rather than arbitrary unknown future semantics.
UNSUPPORTED_BLOCK_TYPES = frozenset(
    {
        "audio",
        "bookmark",
        "breadcrumb",
        "child_database",
        "embed",
        "equation",
        "image",
        "heading_4",
        "link_preview",
        "pdf",
        "table_of_contents",
        "template",
        "unsupported",
        "video",
    }
)
UNSUPPORTED_PROPERTY_TYPES = frozenset(
    {"relation", "rollup", "formula", "files", "button", "place"}
)


class NotionUnsupportedCoverage(ValueError):
    """A validated known provider shape is outside the current renderer's coverage."""

    def __init__(self, surface: Literal["block", "property", "attachment"], provider_type: str):
        allowed = (
            UNSUPPORTED_BLOCK_TYPES
            if surface == "block"
            else UNSUPPORTED_PROPERTY_TYPES
            if surface == "property"
            else {"file"}
            if surface == "attachment"
            else set()
        )
        if provider_type not in allowed:
            raise ValueError("Notion coverage type is not an explicit supported exclusion")
        self.surface = surface
        self.provider_type = provider_type
        self.remediation = (
            "Replace this unsupported content with supported text, or select another resource, "
            "then allow a fresh complete capture."
        )
        super().__init__(
            f"Notion coverage unavailable: {surface} type {provider_type}. {self.remediation}"
        )


@dataclass(frozen=True, slots=True)
class NotionCoverageIssueV1:
    resource_id: str
    surface: Literal["block", "property", "attachment"]
    provider_type: str
    remediation: str

    @classmethod
    def from_error(
        cls, resource_id: str, error: NotionUnsupportedCoverage
    ) -> "NotionCoverageIssueV1":
        return cls(resource_id, error.surface, error.provider_type, error.remediation)


class NotionCoverageLimited(Exception):
    """Complete managed capture with explicit exclusions and successfully published peers."""

    def __init__(self, issues: tuple[NotionCoverageIssueV1, ...], *, projection_count: int = 0):
        self.issues = issues
        self.projection_count = projection_count
        super().__init__("Notion capture has explicit unsupported content coverage")


SUPPORTED_PROPERTY_TYPES = frozenset(
    {
        "checkbox",
        "formula",
        "files",
        "relation",
        "rollup",
        "created_by",
        "created_time",
        "date",
        "email",
        "last_edited_by",
        "last_edited_time",
        "multi_select",
        "number",
        "people",
        "phone_number",
        "rich_text",
        "select",
        "status",
        "title",
        "unique_id",
        "url",
        "verification",
    }
)


def _property_declarations(properties: object) -> tuple[tuple[str, object], ...]:
    """Shared schema/value declaration coverage, validating all envelopes before exclusion.

    This does not attest complete property pagination or validate supported value semantics.
    Those remain the native capture/parser owners' requirements.
    """
    if type(properties) is not dict:
        raise ValueError("Notion property declarations are malformed")
    result: list[tuple[str, object]] = []
    for name, raw in properties.items():
        if type(name) is not str or not name.strip() or type(raw) is not dict:
            raise ValueError("Notion property declaration is malformed")
        kind = raw.get("type")
        if (
            type(kind) is not str
            or kind not in SUPPORTED_PROPERTY_TYPES | UNSUPPORTED_PROPERTY_TYPES
        ):
            raise ValueError("Unknown Notion property declaration type")
        if type(raw.get("id")) is not str or not raw["id"] or kind not in raw:
            raise ValueError("Notion property declaration identity or payload is missing")
        result.append((kind, raw[kind]))
    return tuple(result)


def validate_notion_property_declarations_v1(properties: object) -> None:
    """Validate complete schema envelopes, then report known unsupported declarations."""
    declarations = _property_declarations(properties)
    for _kind, value in declarations:
        if type(value) is not dict:
            raise ValueError("Notion schema property payload is malformed")
    unsupported = sorted(
        kind
        for kind, _value in declarations
        if kind in UNSUPPORTED_PROPERTY_TYPES and kind not in SUPPORTED_PROPERTY_TYPES
    )
    if unsupported:
        raise NotionUnsupportedCoverage("property", unsupported[0])


def validate_notion_row_property_coverage_v1(properties: object) -> None:
    """No interpretation of unsupported values; distinguish their known envelopes from malformed."""
    declarations = _property_declarations(properties)
    for kind, value in declarations:
        if kind in {"relation", "files"} and type(value) is not list:
            raise ValueError("Notion row collection property is malformed")
        if kind in {"rollup", "formula", "button"} and type(value) is not dict:
            raise ValueError("Notion row object property is malformed")
        if kind == "place" and value is not None and type(value) is not dict:
            raise ValueError("Notion row place property is malformed")
    unsupported = sorted(
        kind
        for kind, _value in declarations
        if kind in UNSUPPORTED_PROPERTY_TYPES and kind not in SUPPORTED_PROPERTY_TYPES
    )
    if unsupported:
        raise NotionUnsupportedCoverage("property", unsupported[0])
