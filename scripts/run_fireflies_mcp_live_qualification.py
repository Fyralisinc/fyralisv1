from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import stat
import sys
import tempfile
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import httpx2
from pydantic import JsonValue, SecretStr, ValidationError

from fyralis.connectors.fireflies import (
    FIREFLIES_MCP_TOOLS,
    FirefliesMcpQualificationConfigV1,
    FirefliesMcpShapeError,
    FirefliesMcpTranscriptV1,
    FirefliesTranscriptReferenceV1,
    fireflies_mcp_observation_v1,
    fireflies_mcp_principal_v1,
    fireflies_mcp_transcript_page_v1,
)
from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpIngestionError,
    McpRateLimitError,
    McpRuntimeCredentialV1,
    McpToolCallPlanV1,
    McpToolCatalogV1,
    StreamableHttpMcpClientV1,
    deserialize_mcp_exchange_v1,
    execute_mcp_tool_call_v1,
    mcp_capture_id_v1,
)
from fyralis.connectors.runtime import (
    TrialCaptureAuthorityV1,
    TrialCustodyError,
    TrialFileCustody,
)

_SOURCE = "fireflies"
_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run guarded Fireflies MCP discovery, preflight, capture or replay"
    )
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument(
        "--stage",
        choices=("discover", "preflight", "capture", "replay-only", "failure-replay"),
        required=True,
    )
    parser.add_argument("--from-date")
    parser.add_argument("--to-date")
    parser.add_argument("--acknowledge-live-read", action="store_true")
    return parser


def _canonical_bytes(value: object) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def _protected_file(path: Path, label: str) -> Path:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{label} is unavailable")
    resolved = path.resolve()
    if stat.S_IMODE(resolved.stat().st_mode) & 0o077:
        raise ValueError(f"{label} permissions are too broad")
    return resolved


def _external_directory(path: Path) -> Path:
    if path.is_symlink():
        raise ValueError("Fireflies MCP qualification output cannot be a symlink")
    resolved = path.resolve()
    if resolved == _REPOSITORY_ROOT or _REPOSITORY_ROOT in resolved.parents:
        raise ValueError("Fireflies MCP qualification output must be outside the repository")
    resolved.mkdir(parents=True, exist_ok=True)
    resolved.chmod(0o700)
    if stat.S_IMODE(resolved.stat().st_mode) & 0o077:
        raise ValueError("Fireflies MCP qualification output permissions are too broad")
    return resolved


def _write_once(path: Path, content: bytes) -> None:
    if path.is_symlink():
        raise ValueError("Fireflies MCP qualification artifact cannot be a symlink")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    if path.exists():
        if path.read_bytes() != content:
            raise ValueError("Fireflies MCP qualification artifact contains different bytes")
        path.chmod(0o600)
        return
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        path.chmod(0o600)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _configuration(path: Path) -> tuple[FirefliesMcpQualificationConfigV1, bytes]:
    raw = _protected_file(path, "Fireflies MCP configuration").read_bytes()
    try:
        config = FirefliesMcpQualificationConfigV1.model_validate_json(raw, strict=True)
    except ValidationError as error:
        raise ValueError("Fireflies MCP configuration is malformed") from error
    if not config.source.enabled:
        raise ValueError("Fireflies MCP configuration is disabled")
    return config, raw


def _date(value: str | None, label: str) -> datetime:
    if value is None:
        raise ValueError(f"Fireflies MCP {label} is required")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError(f"Fireflies MCP {label} is malformed") from error
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"Fireflies MCP {label} must be timezone-aware")
    return parsed.astimezone(UTC)


def _credential(config: FirefliesMcpQualificationConfigV1) -> McpRuntimeCredentialV1:
    prefix = "secret://environment/"
    reference = config.mcp.credential_reference
    if not reference.startswith(prefix):
        raise ValueError("Fireflies MCP qualification requires an environment secret reference")
    variable = reference.removeprefix(prefix)
    if not variable or not variable.replace("_", "").isalnum() or variable[0].isdigit():
        raise ValueError("Fireflies MCP credential reference is malformed")
    value = os.environ.get(variable)
    if not value:
        raise ValueError("Fireflies MCP credential reference is unavailable")
    return McpRuntimeCredentialV1(bearer_token=SecretStr(value))


def _http_client(**kwargs: Any) -> httpx2.AsyncClient:
    return httpx2.AsyncClient(trust_env=False, follow_redirects=False, **kwargs)


def _client(
    config: FirefliesMcpQualificationConfigV1, credential: McpRuntimeCredentialV1
) -> StreamableHttpMcpClientV1:
    return StreamableHttpMcpClientV1(
        config.mcp,
        credential,
        timeout_seconds=config.source.http_limits.request_timeout_seconds,
        client_factory=_http_client,
    )


def _selected_tools(catalog: McpToolCatalogV1) -> tuple[object, ...]:
    selected = tuple(tool for tool in catalog.tools if tool.name in FIREFLIES_MCP_TOOLS)
    if {tool.name for tool in selected} != set(FIREFLIES_MCP_TOOLS):
        raise McpIngestionError("Fireflies MCP catalog omitted a required stable read tool")
    for tool in selected:
        if tool.annotations is None or tool.annotations.get("readOnlyHint") is not True:
            raise McpIngestionError(f"Fireflies MCP tool {tool.name} is not explicitly read-only")
    return selected


def _validate_catalog(catalog: McpToolCatalogV1, config: FirefliesMcpQualificationConfigV1) -> str:
    _selected_tools(catalog)
    digest = catalog.profile_digest(FIREFLIES_MCP_TOOLS)
    expected = config.mcp.expected_tool_profile_digest
    if expected is not None and digest != expected:
        raise McpIngestionError("Fireflies MCP selected tool profile changed")
    return digest


def _catalog_artifacts(
    output: Path, catalog: McpToolCatalogV1, config: FirefliesMcpQualificationConfigV1
) -> dict[str, object]:
    profile_digest = _validate_catalog(catalog, config)
    selected = tuple(
        tool.model_dump(mode="json") for tool in catalog.tools if tool.name in FIREFLIES_MCP_TOOLS
    )
    profile = {
        "protocol_version": catalog.protocol_version,
        "server_name": catalog.server_name,
        "server_version": catalog.server_version,
        "tools": selected,
    }
    _write_once(output / "selected-tool-profile.json", _canonical_bytes(profile))
    receipt = {
        "schema_version": "fireflies-mcp-discover-receipt-v1",
        "catalog_digest": catalog.digest,
        "provider_content_read": False,
        "selected_tools": list(FIREFLIES_MCP_TOOLS),
        "server_name": catalog.server_name,
        "server_version": catalog.server_version,
        "tool_profile_digest": profile_digest,
    }
    _write_once(output / "discover-receipt.json", _canonical_bytes(receipt))
    return receipt


def _custody(
    output: Path,
    config: FirefliesMcpQualificationConfigV1,
    configuration_raw: bytes,
    stage: str,
) -> TrialFileCustody:
    custody = TrialFileCustody(output / stage)
    custody.bind_authority(
        TrialCaptureAuthorityV1(
            tenant_id=config.source.tenant_id,
            source_instance_id=config.source.source_instance_id,
            connector_installation_id=config.source.connector_installation_id,
            installation_generation=config.source.installation_generation,
            configuration_digest=hashlib.sha256(configuration_raw).hexdigest(),
        )
    )
    return custody


def _resource(kind: str, identity: str) -> str:
    digest = hashlib.sha256(identity.encode()).hexdigest()
    return f"{kind}-{digest}"


def _stored_exchange(custody: TrialFileCustody, resource_id: str) -> McpCapturedExchangeV1 | None:
    checkpoint = custody.checkpoint(_SOURCE, resource_id)
    if not checkpoint.complete:
        return None
    pages = custody.read_resource_pages(_SOURCE, resource_id)
    if len(pages) != 1:
        raise TrialCustodyError("Fireflies MCP resource does not contain one exchange")
    return deserialize_mcp_exchange_v1(pages[0][1])


async def _captured_call(
    *,
    config: FirefliesMcpQualificationConfigV1,
    client: StreamableHttpMcpClientV1,
    custody: TrialFileCustody,
    catalog: McpToolCatalogV1,
    tool_name: str,
    arguments: dict[str, JsonValue],
    resource_kind: str,
    resource_id: str,
    request_counter: list[int],
) -> McpCapturedExchangeV1:
    stored = _stored_exchange(custody, resource_id)
    if stored is not None:
        if (
            stored.tool_definition.name != tool_name
            or stored.arguments != arguments
            or stored.resource_kind != resource_kind
            or stored.resource_id != resource_id
            or stored.tool_profile_digest != catalog.profile_digest(FIREFLIES_MCP_TOOLS)
        ):
            raise TrialCustodyError("Fireflies MCP stored exchange does not match the request")
        return stored

    observed_at = datetime.now(UTC)
    plan = McpToolCallPlanV1(
        capture_id=mcp_capture_id_v1(
            config.mcp,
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
    limits = config.source.http_limits
    for attempt in range(1, limits.max_attempts + 1):
        request_counter[0] += 1
        if request_counter[0] > config.source.limits.max_requests:
            raise McpIngestionError("Fireflies MCP request bound exceeded")
        try:
            exchange = await execute_mcp_tool_call_v1(config.mcp, plan, client)
            break
        except McpRateLimitError as error:
            if (
                attempt == limits.max_attempts
                or error.retry_after_seconds > limits.max_retry_after_seconds
            ):
                raise
            await asyncio.sleep(error.retry_after_seconds)
    else:  # pragma: no cover - the bounded loop always returns or raises
        raise McpIngestionError("Fireflies MCP retry bound exhausted")
    custody.commit_page(
        source_type=_SOURCE,
        resource_id=resource_id,
        cursor_before=None,
        cursor_after=None,
        complete=True,
        raw_response=exchange.serialize(),
    )
    return exchange


async def _discover(
    config: FirefliesMcpQualificationConfigV1,
    credential: McpRuntimeCredentialV1,
    output: Path,
) -> None:
    async with _client(config, credential) as client:
        catalog = await client.discover()
    _catalog_artifacts(output, catalog, config)


async def _preflight(
    config: FirefliesMcpQualificationConfigV1,
    configuration_raw: bytes,
    credential: McpRuntimeCredentialV1,
    output: Path,
) -> None:
    config.pinned_authority()
    custody = _custody(output, config, configuration_raw, "preflight")
    request_counter = [0]
    async with _client(config, credential) as client:
        catalog = await client.discover()
        _validate_catalog(catalog, config)
        resource_id = "principal-current"
        exchange = await _captured_call(
            config=config,
            client=client,
            custody=custody,
            catalog=catalog,
            tool_name="fireflies_get_user",
            arguments={},
            resource_kind="fireflies_mcp_principal",
            resource_id=resource_id,
            request_counter=request_counter,
        )
    principal = fireflies_mcp_principal_v1(exchange)
    if principal.user_id != config.source.expected_user_id:
        raise McpIngestionError("Fireflies MCP authorized an unexpected principal")
    manifest = custody.seal(_SOURCE, (resource_id,))
    receipt = {
        "schema_version": "fireflies-mcp-preflight-receipt-v1",
        "capture_digest": manifest.capture_digest,
        "principal_match": True,
        "profile_digest": exchange.tool_profile_digest,
        "meeting_content_read": False,
        "principal_content_read": True,
        "provider_write": False,
    }
    _write_once(output / "preflight-receipt.json", _canonical_bytes(receipt))


def _list_arguments(
    config: FirefliesMcpQualificationConfigV1,
    start: datetime,
    end: datetime,
    skip: int,
) -> dict[str, JsonValue]:
    return {
        "fromDate": start.date().isoformat(),
        "toDate": end.date().isoformat(),
        "limit": config.source.limits.page_size,
        "skip": skip,
        "format": "json",
    }


async def _capture_live(
    config: FirefliesMcpQualificationConfigV1,
    configuration_raw: bytes,
    credential: McpRuntimeCredentialV1,
    output: Path,
    start: datetime,
    end: datetime,
) -> None:
    config.pinned_authority()
    custody = _custody(output, config, configuration_raw, "capture")
    resources: list[str] = []
    observations: list[FirefliesMcpTranscriptV1] = []
    request_counter = [0]
    async with _client(config, credential) as client:
        catalog = await client.discover()
        _validate_catalog(catalog, config)
        principal_resource = "principal-current"
        principal_exchange = await _captured_call(
            config=config,
            client=client,
            custody=custody,
            catalog=catalog,
            tool_name="fireflies_get_user",
            arguments={},
            resource_kind="fireflies_mcp_principal",
            resource_id=principal_resource,
            request_counter=request_counter,
        )
        resources.append(principal_resource)
        principal = fireflies_mcp_principal_v1(principal_exchange)
        if principal.user_id != config.source.expected_user_id:
            raise McpIngestionError("Fireflies MCP authorized an unexpected principal")

        references: dict[str, FirefliesTranscriptReferenceV1] = {}
        skip = 0
        pages = 0
        while True:
            pages += 1
            if pages > config.source.limits.max_pages:
                raise McpIngestionError("Fireflies MCP page bound exceeded")
            arguments = _list_arguments(config, start, end, skip)
            page_resource = f"transcript-page-{skip}"
            exchange = await _captured_call(
                config=config,
                client=client,
                custody=custody,
                catalog=catalog,
                tool_name="fireflies_get_transcripts",
                arguments=arguments,
                resource_kind="fireflies_mcp_transcript_page",
                resource_id=page_resource,
                request_counter=request_counter,
            )
            resources.append(page_resource)
            page = fireflies_mcp_transcript_page_v1(exchange, from_date=start, to_date=end)
            novel = 0
            for reference in page:
                previous = references.get(reference.transcript_id)
                if previous is not None and previous != reference:
                    raise FirefliesMcpShapeError(
                        "Fireflies MCP discovery repeated conflicting transcript metadata"
                    )
                if previous is None:
                    novel += 1
                references[reference.transcript_id] = reference
                if len(references) > config.source.limits.max_transcripts:
                    raise McpIngestionError("Fireflies MCP transcript bound exceeded")
            if len(page) < config.source.limits.page_size:
                break
            if novel == 0:
                raise FirefliesMcpShapeError("Fireflies MCP full offset page made no progress")
            skip += len(page)

        for reference in references.values():
            transcript_id = reference.transcript_id
            transcript_resource = _resource("transcript", transcript_id)
            summary_resource = _resource("summary", transcript_id)
            transcript = await _captured_call(
                config=config,
                client=client,
                custody=custody,
                catalog=catalog,
                tool_name="fireflies_get_transcript",
                arguments={"transcriptId": transcript_id},
                resource_kind="fireflies_mcp_transcript",
                resource_id=transcript_resource,
                request_counter=request_counter,
            )
            resources.append(transcript_resource)
            summary = await _captured_call(
                config=config,
                client=client,
                custody=custody,
                catalog=catalog,
                tool_name="fireflies_get_summary",
                arguments={"transcriptId": transcript_id},
                resource_kind="fireflies_mcp_summary",
                resource_id=summary_resource,
                request_counter=request_counter,
            )
            resources.append(summary_resource)
            observations.append(fireflies_mcp_observation_v1(transcript, summary, reference))
    custody.seal(_SOURCE, tuple(resources))
    _write_capture_outputs(output, custody, config, start, end, tuple(observations), pages)


def _exchange_for(custody: TrialFileCustody, resource_id: str) -> McpCapturedExchangeV1:
    exchange = _stored_exchange(custody, resource_id)
    if exchange is None:
        raise TrialCustodyError("Fireflies MCP capture is missing a completed exchange")
    return exchange


def _plaintext_result(exchange: McpCapturedExchangeV1, *, label: str) -> str:
    if exchange.derived_structured_content is not None:
        raise FirefliesMcpShapeError(f"Fireflies MCP {label} unexpectedly became structured")
    if exchange.result.get("structuredContent") is not None:
        raise FirefliesMcpShapeError(f"Fireflies MCP {label} has conflicting structured content")
    if exchange.result.get("isError") is not False:
        raise FirefliesMcpShapeError(f"Fireflies MCP {label} returned an error")
    content = exchange.result.get("content")
    if type(content) is not list or len(content) != 1 or type(content[0]) is not dict:
        raise FirefliesMcpShapeError(f"Fireflies MCP {label} plaintext is malformed")
    block = content[0]
    if block.get("type") != "text" or type(block.get("text")) is not str:
        raise FirefliesMcpShapeError(f"Fireflies MCP {label} plaintext is malformed")
    return cast(str, block["text"])


def _failure_replay(
    config: FirefliesMcpQualificationConfigV1,
    configuration_raw: bytes,
    output: Path,
    start: datetime,
    end: datetime,
) -> None:
    config.pinned_authority()
    custody = _custody(output, config, configuration_raw, "capture")
    principal_resource = "principal-current"
    page_resource = "transcript-page-0"
    principal_exchange = _exchange_for(custody, principal_resource)
    principal = fireflies_mcp_principal_v1(principal_exchange)
    if principal.user_id != config.source.expected_user_id:
        raise McpIngestionError("Fireflies MCP failure replay authorized an unexpected principal")
    page_exchange = _exchange_for(custody, page_resource)
    if page_exchange.arguments != _list_arguments(config, start, end, 0):
        raise TrialCustodyError("Fireflies MCP failure replay window changed")
    references = fireflies_mcp_transcript_page_v1(
        page_exchange, from_date=start, to_date=end
    )
    if not references:
        raise TrialCustodyError("Fireflies MCP failure replay has no discovery item")
    attempted = references[0]
    transcript_resource = _resource("transcript", attempted.transcript_id)
    summary_resource = _resource("summary", attempted.transcript_id)
    transcript_exchange = _exchange_for(custody, transcript_resource)
    summary_exchange = _exchange_for(custody, summary_resource)
    if (
        transcript_exchange.tool_definition.name != "fireflies_get_transcript"
        or transcript_exchange.arguments != {"transcriptId": attempted.transcript_id}
        or summary_exchange.tool_definition.name != "fireflies_get_summary"
        or summary_exchange.arguments != {"transcriptId": attempted.transcript_id}
    ):
        raise TrialCustodyError("Fireflies MCP incomplete hydration request changed")
    transcript_text = _plaintext_result(transcript_exchange, label="transcript")
    _plaintext_result(summary_exchange, label="summary")
    partial_markers = [
        line for line in transcript_text.splitlines() if line.startswith("⚠️ Partial results: ")
    ]
    if len(partial_markers) != 1 or not partial_markers[0].removeprefix(
        "⚠️ Partial results: "
    ).strip():
        raise FirefliesMcpShapeError(
            "Fireflies MCP transcript lacks the exact partial-results disposition"
        )

    resources = (
        principal_resource,
        page_resource,
        transcript_resource,
        summary_resource,
    )
    captured_resources = tuple(
        sorted(receipt.resource_id for receipt, _ in custody.iter_all_pages(_SOURCE))
    )
    if captured_resources != tuple(sorted(resources)):
        raise TrialCustodyError("Fireflies MCP failure replay contains unexpected exchanges")
    manifest = custody.seal(_SOURCE, resources)
    exchanges = tuple(
        deserialize_mcp_exchange_v1(raw) for _, raw in custody.iter_all_pages(_SOURCE)
    )
    receipt = {
        "schema_version": "fireflies-mcp-live-qualification-failure-v1",
        "capture": {
            "discovery_items": len(references),
            "exchange_count": len(exchanges),
            "hydration_attempts": 1,
        },
        "capture_digest": manifest.capture_digest,
        "capabilities": {
            "analyses_summary": "inconclusive",
            "bounded_discovery": "pass",
            "canonical_content": "inconclusive",
            "deletion_revocation": "inconclusive",
            "full_transcript_hydration": "fail",
            "incremental_access_lifecycle": "inconclusive",
            "principal_identity": "pass",
            "webhook_lifecycle": "unsupported",
        },
        "claims": {
            "cutover_authorized": False,
            "database_write": False,
            "evidence_write": False,
            "fireflies_write": False,
            "model_egress": False,
            "production_qualified": False,
            "think_enabled": False,
        },
        "exchange_digests": sorted(
            hashlib.sha256(exchange.serialize()).hexdigest() for exchange in exchanges
        ),
        "limitations": {"inventory_numeric_timestamp_parity": "unavailable"},
        "replay_without_provider_ready": True,
        "terminal_disposition": {
            "reason": "official_transcript_explicit_partial_results",
            "status": "incomplete",
        },
        "window": {"from": start.isoformat(), "to": end.isoformat()},
    }
    _write_once(output / "qualification-failure-receipt.json", _canonical_bytes(receipt))


def _replay(
    config: FirefliesMcpQualificationConfigV1,
    configuration_raw: bytes,
    output: Path,
    start: datetime,
    end: datetime,
) -> None:
    config.pinned_authority()
    custody = _custody(output, config, configuration_raw, "capture")
    manifest = custody.verify_sealed()
    principal = fireflies_mcp_principal_v1(_exchange_for(custody, "principal-current"))
    if principal.user_id != config.source.expected_user_id:
        raise McpIngestionError("Fireflies MCP replay authorized an unexpected principal")
    references: dict[str, FirefliesTranscriptReferenceV1] = {}
    resources = ["principal-current"]
    skip = 0
    pages = 0
    while True:
        pages += 1
        resource = f"transcript-page-{skip}"
        exchange = _exchange_for(custody, resource)
        if exchange.arguments != _list_arguments(config, start, end, skip):
            raise TrialCustodyError("Fireflies MCP replay window changed")
        resources.append(resource)
        page = fireflies_mcp_transcript_page_v1(exchange, from_date=start, to_date=end)
        for reference in page:
            previous = references.get(reference.transcript_id)
            if previous is not None and previous != reference:
                raise FirefliesMcpShapeError(
                    "Fireflies MCP replay contains conflicting transcript metadata"
                )
            references[reference.transcript_id] = reference
        if len(page) < config.source.limits.page_size:
            break
        skip += len(page)
    observations: list[FirefliesMcpTranscriptV1] = []
    for reference in references.values():
        transcript_id = reference.transcript_id
        transcript_resource = _resource("transcript", transcript_id)
        summary_resource = _resource("summary", transcript_id)
        resources.extend((transcript_resource, summary_resource))
        observations.append(
            fireflies_mcp_observation_v1(
                _exchange_for(custody, transcript_resource),
                _exchange_for(custody, summary_resource),
                reference,
            )
        )
    if tuple(sorted(resources)) != manifest.resource_ids:
        raise TrialCustodyError("Fireflies MCP replay resources do not match the sealed manifest")
    _write_capture_outputs(output, custody, config, start, end, tuple(observations), pages)


def _write_capture_outputs(
    output: Path,
    custody: TrialFileCustody,
    config: FirefliesMcpQualificationConfigV1,
    start: datetime,
    end: datetime,
    observations: tuple[FirefliesMcpTranscriptV1, ...],
    discovery_pages: int,
) -> None:
    manifest = custody.verify_sealed()
    for observation in observations:
        name = hashlib.sha256(observation.reference.transcript_id.encode()).hexdigest()
        _write_once(
            output / "observations" / f"{name}.json",
            _canonical_bytes(observation.model_dump(mode="json")),
        )
    exchanges = [deserialize_mcp_exchange_v1(raw) for _, raw in custody.iter_all_pages(_SOURCE)]
    if not exchanges:
        raise TrialCustodyError("Fireflies MCP capture contains no exchanges")
    catalog_digest = exchanges[0].tool_catalog_digest
    profile_digest = exchanges[0].tool_profile_digest
    if any(
        exchange.tool_catalog_digest != catalog_digest
        or exchange.tool_profile_digest != profile_digest
        for exchange in exchanges
    ):
        raise TrialCustodyError("Fireflies MCP capture crossed a catalog profile")
    available_counts: dict[str, int] = {}
    for observation in observations:
        for field in observation.field_availability.available:
            available_counts[field] = available_counts.get(field, 0) + 1
    receipt = {
        "schema_version": "fireflies-mcp-live-qualification-v1",
        "authority": {
            "installation_generation": config.source.installation_generation,
            "source_instance_digest": hashlib.sha256(
                str(config.source.source_instance_id).encode()
            ).hexdigest(),
        },
        "capture": {
            "discovery_pages": discovery_pages,
            "exchange_count": len(exchanges),
            "meetings": len(observations),
            "summaries": sum(bool(item.summary_content) for item in observations),
            "transcripts": len(observations),
        },
        "capture_digest": manifest.capture_digest,
        "catalog_digest": catalog_digest,
        "claims": {
            "database_write": False,
            "deletion_complete": False,
            "evidence_write": False,
            "fireflies_write": False,
            "model_egress": False,
            "production_qualified": False,
            "think_enabled": False,
            "webhook_lifecycle_complete": False,
            "workspace_complete": False,
        },
        "field_availability_counts": dict(sorted(available_counts.items())),
        "limitations": {"inventory_numeric_timestamp_parity": "unavailable"},
        "observation_digests": sorted(item.content_digest for item in observations),
        "profile_digest": profile_digest,
        "replay_without_provider_ready": True,
        "window": {"from": start.isoformat(), "to": end.isoformat()},
    }
    _write_once(output / "qualification-receipt.json", _canonical_bytes(receipt))


def _run(args: argparse.Namespace) -> None:
    config, raw = _configuration(args.configuration)
    output = _external_directory(args.output_root)
    if args.stage == "replay-only":
        start = _date(args.from_date, "from date")
        end = _date(args.to_date, "to date")
        if start >= end:
            raise ValueError("Fireflies MCP dates must be strictly ordered")
        _replay(config, raw, output, start, end)
        return
    if args.stage == "failure-replay":
        start = _date(args.from_date, "from date")
        end = _date(args.to_date, "to date")
        if start >= end:
            raise ValueError("Fireflies MCP dates must be strictly ordered")
        _failure_replay(config, raw, output, start, end)
        return
    if args.stage == "capture" and not args.acknowledge_live_read:
        raise ValueError("Fireflies MCP live content read was not acknowledged")
    if args.stage in {"preflight", "capture"}:
        config.pinned_authority()
    credential = _credential(config)
    if args.stage == "discover":
        asyncio.run(_discover(config, credential, output))
    elif args.stage == "preflight":
        asyncio.run(_preflight(config, raw, credential, output))
    else:
        start = _date(args.from_date, "from date")
        end = _date(args.to_date, "to date")
        if start >= end:
            raise ValueError("Fireflies MCP dates must be strictly ordered")
        asyncio.run(_capture_live(config, raw, credential, output, start, end))


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        _run(args)
    except Exception as error:
        print(f"Fireflies MCP qualification failed: {error}", file=sys.stderr)
        return 1
    print(
        f"Fireflies MCP {args.stage} complete; credential_logged=false provider_write=false",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
