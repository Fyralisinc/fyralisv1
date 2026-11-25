from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import json
import os
import stat
import sys
import tempfile
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

from pydantic import SecretStr, ValidationError

from fyralis.connectors.fireflies import (
    FirefliesAcquisitionError,
    FirefliesGraphQLClientV1,
    FirefliesInstallationConfigV1,
    FirefliesMalformedResponse,
    FirefliesNormalizationError,
    FirefliesTranscriptReferenceV1,
    fireflies_authority_digest_v1,
    fireflies_transcript_query_digest_v1,
    normalize_fireflies_transcript_capture_v1,
)
from fyralis.connectors.fireflies.custody import (
    fireflies_discovery_capture_bytes_v1,
    fireflies_transcript_capture_bytes_v1,
    replay_fireflies_discovery_capture_v1,
)
from fyralis.connectors.http import SourceHttpError, SourceRuntimeCredentialV1
from fyralis.connectors.runtime import (
    TrialCaptureAuthorityV1,
    TrialCustodyError,
    TrialFileCustody,
)

_SOURCE = "fireflies"
_INDEX_RESOURCE = "transcript-index"
_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
_TRANSCRIPT_CAPTURE_FIELDS = frozenset(
    {
        "authority_sha256",
        "discovered_created_at_milliseconds",
        "installation_generation",
        "operation_name",
        "provider_response_base64",
        "provider_response_sha256",
        "query_sha256",
        "schema_version",
        "transcript_id",
        "variables",
    }
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run one bounded, read-only Fireflies live qualification"
    )
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--from-date", required=True)
    parser.add_argument("--to-date", required=True)
    parser.add_argument("--acknowledge-live-read", action="store_true")
    parser.add_argument("--replay-only", action="store_true")
    return parser


def _canonical_bytes(value: object) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def _protected_file(path: Path, label: str) -> Path:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{label} is unavailable")
    resolved = path.resolve()
    mode = stat.S_IMODE(resolved.stat().st_mode)
    if mode & 0o077:
        raise ValueError(f"{label} permissions are too broad")
    return resolved


def _external_directory(path: Path) -> Path:
    if path.is_symlink():
        raise ValueError("Fireflies qualification output cannot be a symlink")
    resolved = path.resolve()
    if resolved == _REPOSITORY_ROOT or _REPOSITORY_ROOT in resolved.parents:
        raise ValueError("Fireflies qualification output must be outside the repository")
    resolved.mkdir(parents=True, exist_ok=True)
    resolved.chmod(0o700)
    if stat.S_IMODE(resolved.stat().st_mode) & 0o077:
        raise ValueError("Fireflies qualification output permissions are too broad")
    return resolved


def _date(value: str, label: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError(f"Fireflies {label} is malformed") from error
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"Fireflies {label} must be timezone-aware")
    return parsed.astimezone(UTC)


def _configuration(path: Path) -> tuple[FirefliesInstallationConfigV1, bytes]:
    protected = _protected_file(path, "Fireflies configuration")
    raw = protected.read_bytes()
    try:
        configuration = FirefliesInstallationConfigV1.model_validate_json(raw, strict=True)
    except ValidationError as error:
        raise ValueError("Fireflies configuration is malformed") from error
    if not configuration.enabled:
        raise ValueError("Fireflies configuration is disabled")
    return configuration, raw


def _write_once(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    if path.exists():
        if path.read_bytes() != content:
            raise ValueError("Fireflies qualification artifact contains different bytes")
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


def _transcript_resource(reference: FirefliesTranscriptReferenceV1) -> str:
    digest = hashlib.sha256(reference.transcript_id.encode()).hexdigest()
    return f"transcript-{digest}"


def _closed_json(raw: bytes, label: str) -> dict[str, object]:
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
        raise FirefliesNormalizationError(f"invalid {label} JSON") from error
    if type(value) is not dict:
        raise FirefliesNormalizationError(f"invalid {label} object")
    return value


def _skipped_unavailable_disposition(
    raw_capture: bytes,
    reference: FirefliesTranscriptReferenceV1,
    configuration: FirefliesInstallationConfigV1,
    *,
    from_date: datetime,
    to_date: datetime,
) -> dict[str, str] | None:
    capture = _closed_json(raw_capture, "Fireflies raw capture")
    if frozenset(capture) != _TRANSCRIPT_CAPTURE_FIELDS:
        raise FirefliesNormalizationError("invalid Fireflies raw capture fields")
    transcript_id = capture.get("transcript_id")
    if (
        capture.get("schema_version") != "fireflies-raw-transcript-capture-v1"
        or capture.get("operation_name") != "FyralisFirefliesTranscriptV1"
        or capture.get("query_sha256") != fireflies_transcript_query_digest_v1()
        or capture.get("authority_sha256") != fireflies_authority_digest_v1(configuration)
        or capture.get("installation_generation") != configuration.installation_generation
        or type(transcript_id) is not str
        or transcript_id != reference.transcript_id
        or capture.get("variables") != {"transcriptId": transcript_id}
        or type(capture.get("discovered_created_at_milliseconds")) is not int
        or capture.get("discovered_created_at_milliseconds") != reference.created_at_milliseconds
        or type(capture.get("provider_response_base64")) is not str
        or type(capture.get("provider_response_sha256")) is not str
    ):
        raise FirefliesNormalizationError("invalid Fireflies skipped capture authority")
    try:
        provider_raw = base64.b64decode(
            cast(str, capture["provider_response_base64"]), validate=True
        )
    except (binascii.Error, ValueError) as error:
        raise FirefliesNormalizationError("invalid provider response encoding") from error
    if hashlib.sha256(provider_raw).hexdigest() != capture["provider_response_sha256"]:
        raise FirefliesNormalizationError("Fireflies provider response digest mismatch")

    provider = _closed_json(provider_raw, "Fireflies provider response")
    if frozenset(provider) != {"data"} or type(provider.get("data")) is not dict:
        raise FirefliesNormalizationError("invalid Fireflies provider response fields")
    data = cast(dict[str, object], provider["data"])
    if frozenset(data) != {"transcript"} or type(data.get("transcript")) is not dict:
        raise FirefliesNormalizationError("invalid Fireflies provider data")
    transcript = cast(dict[str, object], data["transcript"])
    if transcript.get("sentences") is not None:
        return None
    meeting_info = transcript.get("meeting_info")
    if (
        transcript.get("id") != transcript_id
        or type(transcript.get("date")) is not int
        or transcript.get("date") != reference.created_at_milliseconds
        or type(transcript.get("dateString")) is not str
        or type(meeting_info) is not dict
        or meeting_info.get("summary_status") != "skipped"
        or transcript.get("summary") is not None
    ):
        raise FirefliesNormalizationError("invalid unavailable Fireflies transcript disposition")
    try:
        meeting_started_at = datetime.fromisoformat(
            cast(str, transcript["dateString"]).replace("Z", "+00:00")
        )
    except ValueError as error:
        raise FirefliesNormalizationError("invalid meeting dateString") from error
    discovered_at = datetime.fromtimestamp(reference.created_at_milliseconds / 1_000, tz=UTC)
    if (
        meeting_started_at.tzinfo is None
        or meeting_started_at.utcoffset() is None
        or not from_date <= meeting_started_at.astimezone(UTC) < to_date
        or not from_date <= discovered_at < to_date
    ):
        raise FirefliesNormalizationError("meeting date is outside the approved window")
    return {
        "reason": "sentences_unavailable_summary_skipped",
        "resource_digest": hashlib.sha256(transcript_id.encode()).hexdigest(),
        "status": "skipped",
    }


def _capture_index(
    custody: TrialFileCustody,
    configuration: FirefliesInstallationConfigV1,
    client: FirefliesGraphQLClientV1,
    *,
    from_date: datetime,
    to_date: datetime,
) -> tuple[FirefliesTranscriptReferenceV1, ...]:
    checkpoint = custody.checkpoint(_SOURCE, _INDEX_RESOURCE)
    cursor = checkpoint.cursor
    skip = 0 if cursor is None else int(cursor)
    while not checkpoint.complete:
        page = client.fetch_transcript_page(
            from_date=from_date,
            to_date=to_date,
            skip=skip,
        )
        raw = fireflies_discovery_capture_bytes_v1(page, configuration)
        cursor_after = None if page.complete else str(page.next_skip)
        custody.commit_page(
            source_type=_SOURCE,
            resource_id=_INDEX_RESOURCE,
            cursor_before=cursor,
            cursor_after=cursor_after,
            complete=page.complete,
            raw_response=raw,
        )
        checkpoint = custody.checkpoint(_SOURCE, _INDEX_RESOURCE)
        cursor = checkpoint.cursor
        skip = 0 if cursor is None else int(cursor)

    references: dict[str, FirefliesTranscriptReferenceV1] = {}
    for _, raw in custody.read_resource_pages(_SOURCE, _INDEX_RESOURCE):
        page = replay_fireflies_discovery_capture_v1(raw, configuration)
        if page.from_date != from_date or page.to_date != to_date:
            raise ValueError("Fireflies custodied discovery window changed")
        for reference in page.transcripts:
            previous = references.get(reference.transcript_id)
            if previous is not None and previous != reference:
                raise ValueError("Fireflies transcript discovery identity conflicted")
            references[reference.transcript_id] = reference
    return tuple(sorted(references.values(), key=lambda item: item.transcript_id))


def _replay_index(
    custody: TrialFileCustody,
    configuration: FirefliesInstallationConfigV1,
    *,
    from_date: datetime,
    to_date: datetime,
) -> tuple[FirefliesTranscriptReferenceV1, ...]:
    if not custody.checkpoint(_SOURCE, _INDEX_RESOURCE).complete:
        raise ValueError("Fireflies replay requires a complete discovery capture")
    references: dict[str, FirefliesTranscriptReferenceV1] = {}
    for _, raw in custody.read_resource_pages(_SOURCE, _INDEX_RESOURCE):
        page = replay_fireflies_discovery_capture_v1(raw, configuration)
        if page.from_date != from_date or page.to_date != to_date:
            raise ValueError("Fireflies replay window changed")
        for reference in page.transcripts:
            previous = references.get(reference.transcript_id)
            if previous is not None and previous != reference:
                raise ValueError("Fireflies transcript discovery identity conflicted")
            references[reference.transcript_id] = reference
    return tuple(sorted(references.values(), key=lambda item: item.transcript_id))


def _capture_transcripts(
    custody: TrialFileCustody,
    configuration: FirefliesInstallationConfigV1,
    client: FirefliesGraphQLClientV1,
    references: tuple[FirefliesTranscriptReferenceV1, ...],
) -> tuple[str, ...]:
    resources: list[str] = []
    for reference in references:
        resource = _transcript_resource(reference)
        resources.append(resource)
        if custody.checkpoint(_SOURCE, resource).complete:
            continue
        hydration = client.hydrate_transcript(reference)
        custody.commit_page(
            source_type=_SOURCE,
            resource_id=resource,
            cursor_before=None,
            cursor_after=None,
            complete=True,
            raw_response=fireflies_transcript_capture_bytes_v1(hydration, configuration),
        )
    return tuple(resources)


def _normalize(
    custody: TrialFileCustody,
    configuration: FirefliesInstallationConfigV1,
    references: tuple[FirefliesTranscriptReferenceV1, ...],
    output: Path,
    *,
    from_date: datetime,
    to_date: datetime,
) -> tuple[list[str], int, int, int, list[dict[str, str]]]:
    digests: list[str] = []
    sentences = 0
    sections = 0
    analyses = 0
    dispositions: list[dict[str, str]] = []
    for reference in sorted(references, key=lambda item: item.transcript_id):
        resource = _transcript_resource(reference)
        pages = custody.read_resource_pages(_SOURCE, resource)
        if len(pages) != 1 or not pages[0][0].complete:
            raise ValueError("Fireflies transcript custody is incomplete")
        disposition = _skipped_unavailable_disposition(
            pages[0][1],
            reference,
            configuration,
            from_date=from_date,
            to_date=to_date,
        )
        if disposition is not None:
            dispositions.append(disposition)
            continue
        dossier = normalize_fireflies_transcript_capture_v1(
            pages[0][1], approved_from_date=from_date, approved_to_date=to_date
        )
        raw = _canonical_bytes(dossier.model_dump(mode="json"))
        digest = hashlib.sha256(raw).hexdigest()
        _write_once(output / "normalized" / f"{digest}.json", raw)
        digests.append(digest)
        sentences += len(dossier.sentences)
        sections += len(dossier.transcript_sections)
        analyses += dossier.provider_analysis is not None
    stored = {path.stem for path in (output / "normalized").glob("*.json")}
    if stored != set(digests):
        raise ValueError("Fireflies normalized directory contains unexpected artifacts")
    return (
        sorted(digests),
        sentences,
        sections,
        analyses,
        sorted(dispositions, key=lambda item: item["resource_digest"]),
    )


def _run(args: argparse.Namespace) -> dict[str, object]:
    configuration, configuration_raw = _configuration(args.configuration)
    from_date = _date(args.from_date, "from-date")
    to_date = _date(args.to_date, "to-date")
    if from_date >= to_date:
        raise ValueError("Fireflies qualification window must be strictly ordered")
    output = _external_directory(args.output_root)
    custody = TrialFileCustody(output / "capture")
    authority = TrialCaptureAuthorityV1(
        tenant_id=configuration.tenant_id,
        source_instance_id=configuration.source_instance_id,
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=configuration.installation_generation,
        configuration_digest=hashlib.sha256(configuration_raw).hexdigest(),
    )
    custody.bind_authority(authority)

    if args.replay_only:
        custody.verify_sealed()
        references = _replay_index(
            custody,
            configuration,
            from_date=from_date,
            to_date=to_date,
        )
    else:
        if not args.acknowledge_live_read:
            raise ValueError("live Fireflies read was not acknowledged")
        secret = os.environ.get(configuration.credential_reference.variable_name)
        if not secret:
            raise ValueError("Fireflies credential reference is unavailable")
        client = FirefliesGraphQLClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr(secret)),
        )
        principal = client.verify_principal()
        if principal.user_id != configuration.expected_user_id:
            raise ValueError("Fireflies provider principal changed")
        references = _capture_index(
            custody,
            configuration,
            client,
            from_date=from_date,
            to_date=to_date,
        )
        resources = _capture_transcripts(custody, configuration, client, references)
        custody.seal(_SOURCE, (_INDEX_RESOURCE, *resources))

    manifest = custody.verify_sealed()
    expected_resources = (_INDEX_RESOURCE, *(_transcript_resource(item) for item in references))
    if tuple(sorted(expected_resources)) != manifest.resource_ids:
        raise ValueError("Fireflies sealed resources do not match discovery")
    digests, sentences, sections, analyses, dispositions = _normalize(
        custody,
        configuration,
        references,
        output,
        from_date=from_date,
        to_date=to_date,
    )
    receipt: dict[str, object] = {
        "schema_version": "fireflies-live-qualification-v1",
        "authority": {
            "tenant_id": configuration.tenant_id,
            "source_instance_id": configuration.source_instance_id,
            "connector_installation_id": configuration.connector_installation_id,
            "installation_generation": configuration.installation_generation,
            "authority_digest": fireflies_authority_digest_v1(configuration),
            "coverage_mode": configuration.coverage_mode.value,
        },
        "window": {
            "from": from_date.isoformat().replace("+00:00", "Z"),
            "to": to_date.isoformat().replace("+00:00", "Z"),
        },
        "capture": {
            "discovery_pages": len(custody.read_resource_pages(_SOURCE, _INDEX_RESOURCE)),
            "raw_object_count": len(manifest.raw_object_digests),
            "transcripts": len(references),
        },
        "capture_digest": manifest.capture_digest,
        "normalized": {
            "meetings": len(digests),
            "skipped": len(dispositions),
            "normalized_digests": digests,
            "sentences": sentences,
            "transcript_sections": sections,
            "provider_analysis_documents": analyses,
        },
        "normalization_dispositions": dispositions,
        "claims": {
            "database_write": False,
            "fireflies_write": False,
            "model_egress": False,
            "production_qualified": False,
            "think_activation": False,
        },
    }
    _write_once(output / "qualification-receipt.json", _canonical_bytes(receipt))
    return receipt


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        receipt = _run(args)
    except (
        FirefliesAcquisitionError,
        FirefliesMalformedResponse,
        FirefliesNormalizationError,
        SourceHttpError,
        TrialCustodyError,
        ValidationError,
        OSError,
        ValueError,
    ) as error:
        print(f"Fireflies live qualification failed safely: {error}", file=sys.stderr)
        return 1
    print(
        "Fireflies live qualification sealed: "
        f"discovered={cast(dict[str, object], receipt['capture'])['transcripts']} "
        f"normalized={cast(dict[str, object], receipt['normalized'])['meetings']} "
        f"skipped={cast(dict[str, object], receipt['normalized'])['skipped']} "
        "credential_logged=false"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
