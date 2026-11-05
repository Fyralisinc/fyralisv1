from __future__ import annotations

import hashlib
import json
import math
from datetime import UTC, datetime
from typing import Literal, cast

from pydantic import JsonValue

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpIngestionError,
    McpIngestionReceiptV1,
    McpProtocolClient,
    McpToolCallPlanV1,
    McpToolCatalogV1,
    capture_mcp_exchange_v1,
    execute_mcp_tool_call_v1,
    mcp_capture_id_v1,
)
from fyralis.connectors.runtime import RawBroker, RawObjectStore

from .mcp_types import (
    FIREFLIES_MCP_QUALIFICATION_FIELDS,
    FirefliesMcpComparisonV1,
    FirefliesMcpCycleManifestV1,
    FirefliesMcpFieldAvailabilityV1,
    FirefliesMcpFieldComparisonV1,
    FirefliesMcpInstallationAuthorityV1,
    FirefliesMcpRunResultV1,
    FirefliesMcpTranscriptV1,
    fireflies_mcp_exchange_digest_v1,
)
from .types import (
    FirefliesMeetingDossierV1,
    FirefliesPrincipalV1,
    FirefliesTranscriptReferenceV1,
)


class FirefliesMcpShapeError(McpIngestionError):
    """A custodied Fireflies MCP result does not match the qualified machine shape."""


class FirefliesMcpIngestionV1:
    def __init__(
        self,
        authority: FirefliesMcpInstallationAuthorityV1,
        client: McpProtocolClient,
        *,
        objects: RawObjectStore,
        broker: RawBroker,
    ) -> None:
        if not authority.source.enabled:
            raise ValueError("Fireflies MCP ingestion requires enabled authority")
        self._authority = authority
        self._client = client
        self._objects = objects
        self._broker = broker
        self._exchanges: list[McpCapturedExchangeV1] = []
        self._receipts: list[tuple[str, McpIngestionReceiptV1]] = []
        self._calls = 0

    async def ingest(
        self,
        *,
        observed_at: datetime,
        from_date: datetime,
        to_date: datetime,
    ) -> FirefliesMcpRunResultV1:
        for value, label in (
            (observed_at, "observation time"),
            (from_date, "from date"),
            (to_date, "to date"),
        ):
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError(f"Fireflies MCP {label} must be timezone-aware")
        from_date = from_date.astimezone(UTC)
        to_date = to_date.astimezone(UTC)
        if from_date >= to_date:
            raise ValueError("Fireflies MCP dates must define a nonempty half-open window")

        catalog = await self._client.discover()
        self._validate_catalog(catalog)
        principal = fireflies_mcp_principal_v1(
            await self._call(
                "fireflies_get_user",
                {},
                resource_kind="fireflies_mcp_principal",
                resource_id="current",
                observed_at=observed_at,
            )
        )
        if principal.user_id != self._authority.source.expected_user_id:
            raise McpIngestionError("Fireflies MCP authorized an unexpected principal")

        references = await self._discover(observed_at, from_date, to_date)
        transcripts: list[FirefliesMcpTranscriptV1] = []
        for reference in references:
            transcript = await self._call(
                "fireflies_get_transcript",
                {"transcriptId": reference.transcript_id},
                resource_kind="fireflies_mcp_transcript",
                resource_id=reference.transcript_id,
                observed_at=observed_at,
            )
            summary = await self._call(
                "fireflies_get_summary",
                {"transcriptId": reference.transcript_id},
                resource_kind="fireflies_mcp_summary",
                resource_id=reference.transcript_id,
                observed_at=observed_at,
            )
            transcripts.append(fireflies_mcp_observation_v1(transcript, summary, reference))

        profile_digest = catalog.profile_digest(self._authority.mcp.allowed_tool_names)
        manifest = FirefliesMcpCycleManifestV1(
            installation_generation=self._authority.source.installation_generation,
            principal_user_id=principal.user_id,
            tool_catalog_digest=catalog.digest,
            tool_profile_digest=profile_digest,
            exchange_digests=tuple(
                fireflies_mcp_exchange_digest_v1(exchange) for exchange in self._exchanges
            ),
            transcript_ids=tuple(item.reference.transcript_id for item in transcripts),
            complete=True,
        )
        return FirefliesMcpRunResultV1(
            catalog=catalog,
            principal=principal,
            manifest=manifest,
            transcripts=tuple(transcripts),
            exchanges=tuple(self._exchanges),
            call_receipts=tuple(self._receipts),
        )

    def _validate_catalog(self, catalog: McpToolCatalogV1) -> None:
        try:
            profile = catalog.profile_digest(self._authority.mcp.allowed_tool_names)
        except ValueError as error:
            raise McpIngestionError("Fireflies MCP catalog omitted a required tool") from error
        if profile != self._authority.mcp.expected_tool_profile_digest:
            raise McpIngestionError("Fireflies MCP selected tool profile changed")
        selected = {
            tool.name: tool
            for tool in catalog.tools
            if tool.name in self._authority.mcp.allowed_tool_names
        }
        for name in self._authority.mcp.allowed_tool_names:
            annotations = selected[name].annotations
            if annotations is None or annotations.get("readOnlyHint") is not True:
                raise McpIngestionError(f"Fireflies MCP tool {name} is not explicitly read-only")

    async def _discover(
        self, observed_at: datetime, from_date: datetime, to_date: datetime
    ) -> tuple[FirefliesTranscriptReferenceV1, ...]:
        references: dict[str, FirefliesTranscriptReferenceV1] = {}
        skip = 0
        pages = 0
        while True:
            pages += 1
            if pages > self._authority.source.limits.max_pages:
                raise McpIngestionError("Fireflies MCP page bound exceeded")
            limit = self._authority.source.limits.page_size
            arguments: dict[str, JsonValue] = {
                "fromDate": from_date.date().isoformat(),
                "toDate": to_date.date().isoformat(),
                "limit": limit,
                "skip": skip,
                "format": "json",
            }
            exchange = await self._call(
                "fireflies_get_transcripts",
                arguments,
                resource_kind="fireflies_mcp_transcript_page",
                resource_id=f"skip/{skip}",
                observed_at=observed_at,
            )
            page = fireflies_mcp_transcript_page_v1(exchange, from_date=from_date, to_date=to_date)
            novel = 0
            for reference in page:
                previous = references.get(reference.transcript_id)
                if previous is not None and previous != reference:
                    raise FirefliesMcpShapeError(
                        "Fireflies MCP discovery repeated a transcript with conflicting metadata"
                    )
                if previous is None:
                    novel += 1
                references[reference.transcript_id] = reference
                if len(references) > self._authority.source.limits.max_transcripts:
                    raise McpIngestionError("Fireflies MCP transcript bound exceeded")
            if len(page) < limit:
                return tuple(references.values())
            if novel == 0:
                raise FirefliesMcpShapeError(
                    "Fireflies MCP full offset page made no new transcript progress"
                )
            skip += len(page)

    async def _call(
        self,
        tool_name: str,
        arguments: dict[str, JsonValue],
        *,
        resource_kind: str,
        resource_id: str,
        observed_at: datetime,
    ) -> McpCapturedExchangeV1:
        self._calls += 1
        if self._calls > self._authority.source.limits.max_requests:
            raise McpIngestionError("Fireflies MCP request bound exceeded")
        plan = McpToolCallPlanV1(
            capture_id=mcp_capture_id_v1(
                self._authority.mcp,
                resource_kind=resource_kind,
                resource_id=resource_id,
                tool_name=tool_name,
                arguments=arguments,
                observed_at=observed_at,
            ),
            resource_kind=resource_kind,
            resource_id=resource_id,
            raw_stream_name="fyralis.v1.raw.fireflies",
            tool_name=tool_name,
            arguments=arguments,
            observed_at=observed_at,
        )
        exchange = await execute_mcp_tool_call_v1(self._authority.mcp, plan, self._client)
        receipt = capture_mcp_exchange_v1(
            self._authority.mcp,
            plan,
            exchange,
            objects=self._objects,
            broker=self._broker,
        )
        self._exchanges.append(exchange)
        self._receipts.append((tool_name, receipt))
        return exchange


def _structured(exchange: McpCapturedExchangeV1, *, label: str) -> dict[str, object]:
    value = exchange.derived_structured_content
    if type(value) is not dict:
        raise FirefliesMcpShapeError(f"Fireflies MCP {label} is not a qualified JSON object")
    exact = exchange.result.get("structuredContent")
    if exact is not None and exact != value:
        raise FirefliesMcpShapeError(f"Fireflies MCP {label} derived content disagrees with result")
    return cast(dict[str, object], value)


def _structured_array(exchange: McpCapturedExchangeV1, *, label: str) -> list[object]:
    value = exchange.derived_structured_content
    if type(value) is not list:
        raise FirefliesMcpShapeError(
            f"Fireflies MCP {label} is not the qualified top-level array"
        )
    exact = exchange.result.get("structuredContent")
    if exact is not None and exact != value:
        raise FirefliesMcpShapeError(f"Fireflies MCP {label} derived content disagrees with result")
    return cast(list[object], value)


def _date_string_milliseconds(value: object, *, label: str) -> tuple[datetime, int]:
    if type(value) is not str or not value or value != value.strip():
        raise FirefliesMcpShapeError(f"Fireflies MCP {label} is invalid")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise FirefliesMcpShapeError(f"Fireflies MCP {label} is invalid") from error
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise FirefliesMcpShapeError(f"Fireflies MCP {label} is invalid")
    normalized = parsed.astimezone(UTC)
    return normalized, round(normalized.timestamp() * 1_000)


def fireflies_mcp_principal_v1(exchange: McpCapturedExchangeV1) -> FirefliesPrincipalV1:
    if exchange.derived_structured_content is None:
        value = _plaintext_principal(exchange)
    else:
        value = _structured(exchange, label="principal")
    required = {"user_id", "name", "email", "is_admin"}
    if not required <= set(value):
        raise FirefliesMcpShapeError("Fireflies MCP principal omitted required fields")
    try:
        return FirefliesPrincipalV1.model_validate(
            {name: value[name] for name in required}, strict=True
        )
    except ValueError as error:
        raise FirefliesMcpShapeError("Fireflies MCP principal has invalid values") from error


def _plaintext_principal(exchange: McpCapturedExchangeV1) -> dict[str, object]:
    if exchange.result.get("structuredContent") is not None:
        raise FirefliesMcpShapeError(
            "Fireflies MCP plaintext principal conflicts with structured content"
        )
    content = exchange.result.get("content")
    if type(content) is not list or len(content) != 1 or type(content[0]) is not dict:
        raise FirefliesMcpShapeError("Fireflies MCP plaintext principal has invalid content")
    block = cast(dict[str, object], content[0])
    if set(block) - {"type", "text", "annotations", "_meta"} or block.get("type") != "text":
        raise FirefliesMcpShapeError("Fireflies MCP plaintext principal has invalid content")
    text = block.get("text")
    if type(text) is not str:
        raise FirefliesMcpShapeError("Fireflies MCP plaintext principal has invalid content")

    expected_labels = (
        "User Id",
        "Email",
        "Name",
        "Recent Meeting",
        "Recent Transcript",
        "Minutes Consumed",
        "Is Admin",
        "Integrations",
    )
    lines = text.splitlines()
    if len(lines) != len(expected_labels):
        raise FirefliesMcpShapeError("Fireflies MCP plaintext principal has invalid lines")
    fields: dict[str, str] = {}
    for line in lines:
        if line.count(": ") != 1:
            raise FirefliesMcpShapeError("Fireflies MCP plaintext principal has invalid lines")
        label, value = line.split(": ", 1)
        if label not in expected_labels or label in fields or not value or value != value.strip():
            raise FirefliesMcpShapeError("Fireflies MCP plaintext principal has invalid fields")
        fields[label] = value
    if set(fields) != set(expected_labels):
        raise FirefliesMcpShapeError("Fireflies MCP plaintext principal omitted required fields")

    user_id = fields["User Id"]
    email = fields["Email"]
    if any(character.isspace() for character in user_id):
        raise FirefliesMcpShapeError("Fireflies MCP plaintext principal has invalid user ID")
    if (
        email.count("@") != 1
        or any(character.isspace() for character in email)
        or not all(email.split("@", 1))
    ):
        raise FirefliesMcpShapeError("Fireflies MCP plaintext principal has invalid email")
    try:
        minutes = float(fields["Minutes Consumed"])
    except ValueError as error:
        raise FirefliesMcpShapeError(
            "Fireflies MCP plaintext principal has invalid minutes"
        ) from error
    if not math.isfinite(minutes) or minutes < 0:
        raise FirefliesMcpShapeError("Fireflies MCP plaintext principal has invalid minutes")
    is_admin_text = fields["Is Admin"]
    if is_admin_text not in {"true", "false"}:
        raise FirefliesMcpShapeError("Fireflies MCP plaintext principal has invalid admin flag")
    return {
        "user_id": user_id,
        "email": email,
        "name": fields["Name"],
        "is_admin": is_admin_text == "true",
    }


def fireflies_mcp_transcript_page_v1(
    exchange: McpCapturedExchangeV1,
    *,
    from_date: datetime,
    to_date: datetime,
) -> tuple[FirefliesTranscriptReferenceV1, ...]:
    value = _structured_array(exchange, label="transcript list")
    references: list[FirefliesTranscriptReferenceV1] = []
    for raw in value:
        if type(raw) is not dict or not {"id", "dateString"} <= set(raw):
            raise FirefliesMcpShapeError("Fireflies MCP transcript list has invalid item")
        item = cast(dict[str, object], raw)
        transcript_id = item["id"]
        if (
            type(transcript_id) is not str
            or not transcript_id
            or transcript_id != transcript_id.strip()
            or any(character.isspace() for character in transcript_id)
        ):
            raise FirefliesMcpShapeError("Fireflies MCP transcript list has invalid item")
        created_at, created_at_milliseconds = _date_string_milliseconds(
            item["dateString"], label="transcript list dateString"
        )
        if not from_date <= created_at < to_date:
            raise FirefliesMcpShapeError("Fireflies MCP transcript is outside the approved window")
        try:
            reference = FirefliesTranscriptReferenceV1.model_validate(
                {
                    "transcript_id": transcript_id,
                    "created_at_milliseconds": created_at_milliseconds,
                },
                strict=True,
            )
        except ValueError as error:
            raise FirefliesMcpShapeError(
                "Fireflies MCP transcript list has invalid item"
            ) from error
        references.append(reference)
    return tuple(references)


def _content(exchange: McpCapturedExchangeV1, key: str) -> dict[str, JsonValue]:
    value = _structured(exchange, label=key)
    if set(value) != {key} or type(value[key]) is not dict:
        raise FirefliesMcpShapeError(f"Fireflies MCP {key} has invalid fields")
    return cast(dict[str, JsonValue], value[key])


def _field_paths(value: object, prefix: str) -> set[str]:
    paths: set[str] = set()
    if type(value) is dict:
        for key, child in cast(dict[str, object], value).items():
            path = f"{prefix}.{key}"
            paths.add(path)
            paths.update(_field_paths(child, path))
    elif type(value) is list:
        child_prefix = f"{prefix}[]"
        for child in cast(list[object], value):
            paths.update(_field_paths(child, child_prefix))
    return paths


def fireflies_mcp_observation_v1(
    transcript_exchange: McpCapturedExchangeV1,
    summary_exchange: McpCapturedExchangeV1,
    reference: FirefliesTranscriptReferenceV1,
) -> FirefliesMcpTranscriptV1:
    transcript = _content(transcript_exchange, "transcript")
    summary = _content(summary_exchange, "summary")
    if transcript.get("id") != reference.transcript_id:
        raise FirefliesMcpShapeError("Fireflies MCP transcript does not match discovery")
    _, transcript_date_milliseconds = _date_string_milliseconds(
        transcript.get("dateString"), label="transcript dateString"
    )
    if transcript_date_milliseconds != reference.created_at_milliseconds:
        raise FirefliesMcpShapeError(
            "Fireflies MCP transcript dateString does not match discovery"
        )
    summary_id = summary.get("transcript_id")
    if summary_id is not None and summary_id != reference.transcript_id:
        raise FirefliesMcpShapeError("Fireflies MCP summary does not match discovery")
    paths = _field_paths(transcript, "transcript") | _field_paths(summary, "summary")
    expected = set(FIREFLIES_MCP_QUALIFICATION_FIELDS)
    availability = FirefliesMcpFieldAvailabilityV1(
        available=tuple(sorted(expected & paths)),
        unavailable=tuple(sorted(expected - paths)),
    )
    basis = {
        "reference": reference.model_dump(mode="json"),
        "summary": summary,
        "transcript": transcript,
    }
    digest = hashlib.sha256(_canonical_json(basis)).hexdigest()
    return FirefliesMcpTranscriptV1(
        reference=reference,
        transcript_content=transcript,
        summary_content=summary,
        field_availability=availability,
        content_digest=digest,
    )


def _canonical_json(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def _digest(value: object | None) -> str | None:
    return None if value is None else hashlib.sha256(_canonical_json(value)).hexdigest()


def _comparison(
    field: str,
    native: object | None,
    mcp: object | None,
    *,
    unsupported: bool = False,
) -> FirefliesMcpFieldComparisonV1:
    status: Literal["match", "mismatch", "unavailable", "unsupported"]
    if unsupported:
        status = "unsupported"
    elif native is None or mcp is None:
        status = "unavailable"
    else:
        status = "match" if native == mcp else "mismatch"
    return FirefliesMcpFieldComparisonV1(
        field=field,
        status=status,
        native_digest=_digest(native),
        mcp_digest=_digest(mcp),
    )


def compare_fireflies_native_mcp_v1(
    native: FirefliesMeetingDossierV1,
    mcp: FirefliesMcpTranscriptV1,
) -> FirefliesMcpComparisonV1:
    transcript = mcp.transcript_content
    native_sentences = [item.model_dump(mode="json") for item in native.sentences]
    native_summary = (
        None
        if native.provider_analysis is None
        else native.provider_analysis.model_dump(mode="json")
    )
    fields = (
        _comparison("meeting_id", native.transcript_id, mcp.reference.transcript_id),
        _comparison(
            "meeting_date",
            None,
            None,
        ),
        _comparison("title", native.header.title, transcript.get("title")),
        _comparison("sentences", native_sentences, transcript.get("sentences")),
        _comparison("summary", native_summary, mcp.summary_content if native_summary else None),
        _comparison("access_lifecycle", None, None, unsupported=True),
        _comparison("webhook_lifecycle", None, None, unsupported=True),
        _comparison("deletion", None, None, unsupported=True),
    )
    return FirefliesMcpComparisonV1(
        transcript_id=native.transcript_id,
        fields=fields,
        parity_proven=False,
    )


__all__ = [
    "FirefliesMcpIngestionV1",
    "FirefliesMcpShapeError",
    "compare_fireflies_native_mcp_v1",
    "fireflies_mcp_observation_v1",
    "fireflies_mcp_principal_v1",
    "fireflies_mcp_transcript_page_v1",
]
