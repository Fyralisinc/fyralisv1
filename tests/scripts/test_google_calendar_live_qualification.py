from __future__ import annotations

import json
from pathlib import Path

from fyralis.connectors.google_calendar import (
    GoogleCalendarAccessRoleV1,
    GoogleCalendarAclPageV1,
    GoogleCalendarEventPageV1,
    GoogleCalendarListPageV1,
)
from scripts import run_google_calendar_live_qualification
from tests.connectors.test_google_calendar_contracts import _configuration

FIXTURES = (
    Path(__file__).parents[1] / "connectors" / "fixtures" / "google_calendar" / "contracts_v1"
)


def _config(path: Path) -> None:
    value = _configuration("https://www.googleapis.com")
    path.write_text(value.model_dump_json(), encoding="utf-8")
    path.chmod(0o600)


class _Client:
    starts = 0

    def __init__(self, configuration, credential, *, credential_subject, **kwargs) -> None:  # type: ignore[no-untyped-def]
        type(self).starts += 1
        assert credential.secret.get_secret_value() == "synthetic-calendar-token"
        self.configuration = configuration
        self.subject = credential_subject

    def list_calendar_list_page(self, subject, **kwargs):  # type: ignore[no-untyped-def]
        raw = b'{"items":[],"nextSyncToken":"calendar-sync-1"}'
        return GoogleCalendarListPageV1(
            installation_generation=7,
            credential_subject=subject,
            raw_response=raw,
            entries=(),
            next_sync_token="calendar-sync-1",
        )

    def list_events_page(self, subject, calendar_id, **kwargs):  # type: ignore[no-untyped-def]
        raw = (FIXTURES / "events_page.json").read_bytes()
        return GoogleCalendarEventPageV1(
            installation_generation=7,
            credential_subject=subject,
            raw_response=raw,
            calendar_id=calendar_id,
            access_role=GoogleCalendarAccessRoleV1.OWNER,
            time_zone="Asia/Kathmandu",
            collection_updated="2026-10-30T04:00:00Z",
            events=(),
            next_sync_token="events-sync-2",
        )

    def list_acl_page(self, subject, calendar_id, **kwargs):  # type: ignore[no-untyped-def]
        raw = b'{"items":[],"nextSyncToken":"acl-sync-1"}'
        return GoogleCalendarAclPageV1(
            installation_generation=7,
            credential_subject=subject,
            raw_response=raw,
            calendar_id=calendar_id,
            rules=(),
            next_sync_token="acl-sync-1",
        )


def _args(config: Path, output: Path) -> list[str]:
    return [
        "--configuration",
        str(config),
        "--output-root",
        str(output),
        "--acknowledge-live-read",
    ]


def test_runner_captures_all_collections_and_replays_without_google(
    tmp_path: Path, monkeypatch
) -> None:
    config = tmp_path / "calendar.json"
    _config(config)
    output = tmp_path / "qualification"
    monkeypatch.setenv("FYRALIS_GOOGLE_CALENDAR_ACCESS_TOKEN", "synthetic-calendar-token")
    monkeypatch.setattr(
        run_google_calendar_live_qualification, "GoogleCalendarReadOnlyClientV1", _Client
    )
    _Client.starts = 0

    assert run_google_calendar_live_qualification.main(_args(config, output)) == 0
    receipt_bytes = (output / "qualification-receipt.json").read_bytes()
    receipt = json.loads(receipt_bytes)
    assert receipt["capture"] == {
        "acl_resources": 2,
        "calendar_list_resources": 1,
        "event_resources": 2,
        "pages": 5,
        "raw_objects": 5,
    }
    assert receipt["normalized"]["event_pages"] == 2
    assert receipt["normalized"]["event_occurrences"] == 4
    assert _Client.starts == 1

    class _Forbidden:
        def __init__(self, *args, **kwargs) -> None:  # type: ignore[no-untyped-def]
            raise AssertionError("Google client constructed during replay")

    monkeypatch.setattr(
        run_google_calendar_live_qualification, "GoogleCalendarReadOnlyClientV1", _Forbidden
    )
    monkeypatch.delenv("FYRALIS_GOOGLE_CALENDAR_ACCESS_TOKEN")
    replay = _args(config, output)
    replay.remove("--acknowledge-live-read")
    replay.append("--replay-only")
    assert run_google_calendar_live_qualification.main(replay) == 0
    assert (output / "qualification-receipt.json").read_bytes() == receipt_bytes
