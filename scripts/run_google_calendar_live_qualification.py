from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import sys
import tempfile
from collections.abc import Callable, Sequence
from functools import partial
from pathlib import Path
from typing import Literal, cast

from pydantic import SecretStr, ValidationError

from fyralis.connectors.google_calendar import (
    GoogleCalendarAclPageV1,
    GoogleCalendarAcquisitionError,
    GoogleCalendarAuthorizationModeV1,
    GoogleCalendarEventPageV1,
    GoogleCalendarInstallationConfigV1,
    GoogleCalendarListPageV1,
    GoogleCalendarMalformedResponse,
    GoogleCalendarNormalizationError,
    GoogleCalendarReadOnlyClientV1,
    google_calendar_authority_digest_v1,
    google_calendar_raw_page_bundle_v1,
    normalize_google_calendar_event_page_v1,
)
from fyralis.connectors.http import SourceHttpError, SourceRuntimeCredentialV1
from fyralis.connectors.runtime import (
    TrialCaptureAuthorityV1,
    TrialCustodyError,
    TrialFileCustody,
)

_SOURCE = "google_calendar"
_CALENDAR_LIST = "calendar-list"
_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
_Collection = Literal["calendar_list", "events", "acl"]
_Page = GoogleCalendarListPageV1 | GoogleCalendarEventPageV1 | GoogleCalendarAclPageV1


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run one bounded, read-only Google Calendar live qualification"
    )
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--acknowledge-live-read", action="store_true")
    parser.add_argument("--replay-only", action="store_true")
    return parser


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def _config(path: Path) -> tuple[GoogleCalendarInstallationConfigV1, bytes]:
    if path.is_symlink() or not path.is_file():
        raise ValueError("Google Calendar configuration is unavailable")
    resolved = path.resolve()
    if stat.S_IMODE(resolved.stat().st_mode) & 0o077:
        raise ValueError("Google Calendar configuration permissions are too broad")
    raw = resolved.read_bytes()
    try:
        configuration = GoogleCalendarInstallationConfigV1.model_validate_json(raw, strict=True)
    except ValidationError as error:
        raise ValueError("Google Calendar configuration is malformed") from error
    if not configuration.enabled:
        raise ValueError("Google Calendar configuration is disabled")
    if configuration.authorization_mode is not GoogleCalendarAuthorizationModeV1.USER_OAUTH:
        raise ValueError("Google Calendar live runner currently requires one user-OAuth subject")
    if len(configuration.selected_subjects) != 1:
        raise ValueError("Google Calendar live runner requires exactly one selected subject")
    if not configuration.credential_reference.variable_name.startswith("FYRALIS_GOOGLE_CALENDAR_"):
        raise ValueError("Google Calendar credential reference is outside the allowed namespace")
    return configuration, raw


def _external(path: Path) -> Path:
    if path.is_symlink():
        raise ValueError("Google Calendar qualification output cannot be a symlink")
    resolved = path.resolve()
    if resolved == _REPOSITORY_ROOT or _REPOSITORY_ROOT in resolved.parents:
        raise ValueError("Google Calendar qualification output must be outside the repository")
    resolved.mkdir(parents=True, exist_ok=True)
    resolved.chmod(0o700)
    return resolved


def _write_once(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    if path.exists():
        if path.read_bytes() != content:
            raise ValueError("Google Calendar qualification artifact contains different bytes")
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


def _resource(collection: str, calendar_id: str) -> str:
    return f"{collection}:{hashlib.sha256(calendar_id.encode()).hexdigest()}"


def _resources(configuration: GoogleCalendarInstallationConfigV1) -> tuple[str, ...]:
    subject = configuration.selected_subjects[0]
    values = {_CALENDAR_LIST}
    for calendar in subject.selected_calendars:
        values.add(_resource("events", calendar.calendar_id))
        values.add(_resource("acl", calendar.calendar_id))
    return tuple(sorted(values))


def _capture_resource(
    custody: TrialFileCustody,
    configuration: GoogleCalendarInstallationConfigV1,
    *,
    resource_id: str,
    collection: _Collection,
    calendar_id: str | None,
    fetch: Callable[[str | None], _Page],
) -> tuple[int, int]:
    checkpoint = custody.checkpoint(_SOURCE, resource_id)
    pages = 0
    events = 0
    while not checkpoint.complete:
        if checkpoint.sequence >= configuration.limits.max_pages_per_lease:
            raise ValueError("Google Calendar page bound exceeded")
        page = fetch(checkpoint.cursor)
        page_events = page.events if isinstance(page, GoogleCalendarEventPageV1) else ()
        events += len(page_events)
        if events > configuration.limits.max_events_per_lease:
            raise ValueError("Google Calendar event bound exceeded")
        raw = google_calendar_raw_page_bundle_v1(
            configuration,
            configuration.selected_subjects[0].email_address,
            page,
            collection=collection,
            calendar_id=calendar_id,
            requested_page_token=checkpoint.cursor,
        )
        next_page_token = page.next_page_token
        custody.commit_page(
            source_type=_SOURCE,
            resource_id=resource_id,
            cursor_before=checkpoint.cursor,
            cursor_after=next_page_token,
            complete=next_page_token is None,
            raw_response=raw,
        )
        checkpoint = custody.checkpoint(_SOURCE, resource_id)
        pages += 1
    return pages, events


def _fetch_events(
    client: GoogleCalendarReadOnlyClientV1,
    subject: str,
    calendar_id: str,
    token: str | None,
) -> GoogleCalendarEventPageV1:
    return client.list_events_page(subject, calendar_id, page_token=token)


def _fetch_acl(
    client: GoogleCalendarReadOnlyClientV1,
    subject: str,
    calendar_id: str,
    token: str | None,
) -> GoogleCalendarAclPageV1:
    return client.list_acl_page(subject, calendar_id, page_token=token)


def _capture(
    custody: TrialFileCustody,
    configuration: GoogleCalendarInstallationConfigV1,
    client: GoogleCalendarReadOnlyClientV1,
) -> tuple[int, int]:
    subject = configuration.selected_subjects[0]
    pages = 0
    events = 0
    captured_pages, _ = _capture_resource(
        custody,
        configuration,
        resource_id=_CALENDAR_LIST,
        collection="calendar_list",
        calendar_id=None,
        fetch=lambda token: client.list_calendar_list_page(subject.email_address, page_token=token),
    )
    pages += captured_pages
    for calendar in subject.selected_calendars:
        calendar_id = calendar.calendar_id
        captured_pages, captured_events = _capture_resource(
            custody,
            configuration,
            resource_id=_resource("events", calendar_id),
            collection="events",
            calendar_id=calendar_id,
            fetch=partial(_fetch_events, client, subject.email_address, calendar_id),
        )
        pages += captured_pages
        events += captured_events
        captured_pages, _ = _capture_resource(
            custody,
            configuration,
            resource_id=_resource("acl", calendar_id),
            collection="acl",
            calendar_id=calendar_id,
            fetch=partial(_fetch_acl, client, subject.email_address, calendar_id),
        )
        pages += captured_pages
    return pages, events


def _normalize(
    custody: TrialFileCustody,
    configuration: GoogleCalendarInstallationConfigV1,
    output: Path,
) -> tuple[list[str], int, int]:
    digests: list[str] = []
    pages = 0
    events = 0
    for receipt, raw in custody.iter_all_pages(_SOURCE):
        if not receipt.resource_id.startswith("events:"):
            continue
        dossier = normalize_google_calendar_event_page_v1(raw, configuration)
        normalized = _canonical(dossier.model_dump(mode="json"))
        digest = hashlib.sha256(normalized).hexdigest()
        _write_once(output / "normalized" / f"{digest}.json", normalized)
        digests.append(digest)
        pages += 1
        events += len(dossier.events)
    stored = {item.stem for item in (output / "normalized").glob("*.json")}
    if stored != set(digests):
        raise ValueError("Google Calendar normalized directory contains unexpected artifacts")
    return sorted(digests), pages, events


def _run(args: argparse.Namespace) -> dict[str, object]:
    configuration, raw_configuration = _config(args.configuration)
    output = _external(args.output_root)
    custody = TrialFileCustody(output / "capture")
    custody.bind_authority(
        TrialCaptureAuthorityV1(
            tenant_id=configuration.tenant_id,
            source_instance_id=configuration.source_instance_id,
            connector_installation_id=configuration.connector_installation_id,
            installation_generation=configuration.installation_generation,
            configuration_digest=hashlib.sha256(raw_configuration).hexdigest(),
        )
    )
    resources = _resources(configuration)
    if args.replay_only:
        manifest = custody.verify_sealed()
    else:
        if not args.acknowledge_live_read:
            raise ValueError("live Google Calendar read was not acknowledged")
        token = os.environ.get(configuration.credential_reference.variable_name)
        if not token:
            raise ValueError("Google Calendar credential reference is unavailable")
        subject = configuration.selected_subjects[0]
        client = GoogleCalendarReadOnlyClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr(token)),
            credential_subject=subject.email_address,
        )
        _capture(custody, configuration, client)
        manifest = custody.seal(_SOURCE, resources)
    if manifest.resource_ids != resources:
        raise ValueError("Google Calendar sealed resources do not match configuration")
    digests, event_pages, occurrences = _normalize(custody, configuration, output)
    receipt: dict[str, object] = {
        "schema_version": "google-calendar-live-qualification-v1",
        "authority": {
            "tenant_id": configuration.tenant_id,
            "source_instance_id": configuration.source_instance_id,
            "connector_installation_id": configuration.connector_installation_id,
            "installation_generation": configuration.installation_generation,
            "subject": configuration.selected_subjects[0].email_address,
            "authority_digest": google_calendar_authority_digest_v1(configuration),
        },
        "capture": {
            "acl_resources": sum(item.startswith("acl:") for item in resources),
            "calendar_list_resources": int(_CALENDAR_LIST in resources),
            "event_resources": sum(item.startswith("events:") for item in resources),
            "pages": sum(custody.checkpoint(_SOURCE, item).sequence for item in resources),
            "raw_objects": len(manifest.raw_object_digests),
        },
        "capture_digest": manifest.capture_digest,
        "normalized": {
            "event_pages": event_pages,
            "event_occurrences": occurrences,
            "normalized_digests": digests,
        },
        "claims": {
            "calendar_write": False,
            "database_write": False,
            "model_egress": False,
            "production_qualified": False,
            "think_activation": False,
        },
    }
    _write_once(output / "qualification-receipt.json", _canonical(receipt))
    return receipt


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        receipt = _run(args)
    except (
        GoogleCalendarAcquisitionError,
        GoogleCalendarMalformedResponse,
        GoogleCalendarNormalizationError,
        OSError,
        SourceHttpError,
        TrialCustodyError,
        ValidationError,
        ValueError,
    ) as error:
        print(f"Google Calendar live qualification failed safely: {error}", file=sys.stderr)
        return 1
    normalized = cast(dict[str, object], receipt["normalized"])
    print(
        "Google Calendar live qualification sealed: "
        f"events={normalized['event_occurrences']} credential_logged=false"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
