from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from fyralis.connectors.google_calendar import (
    GoogleCalendarMcpIngestionV1,
    GoogleCalendarMcpInstallationAuthorityV1,
    GoogleCalendarMcpRunResultV1,
)
from fyralis.foundation import Contract
from scripts.google_mcp_live_common import (
    GoogleMcpLiveSettingsV1,
    GoogleMcpQualificationReceiptV1,
    LocalConfirmedBroker,
    LocalRawObjects,
    external_output_root,
    guarded_client,
    load_protected_config,
    qualification_receipt,
    read_qualification_receipt,
    replay_result,
    runtime_credential,
    seal_receipt,
    seal_result,
    verify_google_token,
    verify_selected_profile,
    write_discovery,
)

_CALENDAR_SCOPES = (
    "https://www.googleapis.com/auth/calendar.calendarlist.readonly",
    "https://www.googleapis.com/auth/calendar.events.freebusy",
    "https://www.googleapis.com/auth/calendar.events.readonly",
    "https://www.googleapis.com/auth/userinfo.email",
)


class GoogleCalendarMcpLiveConfigV1(Contract):
    authority: GoogleCalendarMcpInstallationAuthorityV1
    live: GoogleMcpLiveSettingsV1

    def model_post_init(self, __context: object) -> None:
        if self.live.credential_variable != "FYRALIS_GOOGLE_CALENDAR_MCP_ACCESS_TOKEN":
            raise ValueError("Calendar MCP qualification requires its dedicated credential")
        if self.live.expected_principal_email != self.authority.verified_principal_email:
            raise ValueError("Calendar MCP live principal does not match source authority")
        if self.live.expected_scopes != _CALENDAR_SCOPES:
            raise ValueError("Calendar MCP qualification requires the exact read-only scopes")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Guarded Google Calendar MCP qualification")
    parser.add_argument("stage", choices=("discover", "preflight", "capture", "replay-only"))
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--acknowledge-live-read", action="store_true")
    return parser


def _receipt(
    config: GoogleCalendarMcpLiveConfigV1,
    result: GoogleCalendarMcpRunResultV1,
) -> GoogleMcpQualificationReceiptV1:
    manifest = result.manifest
    return qualification_receipt(
        source_type="google_calendar",
        stage="capture",
        authority=config.authority,
        settings=config.live,
        profiles=(("calendar", manifest.tool_profile_digest),),
        exchanges=result.exchanges,
        coverage={
            "calendar_count": len(manifest.calendar_ids),
            "event_count": len(manifest.event_ids),
            "lifecycle_complete": False,
            "acl_complete": False,
            "sync_token": False,
            "recurrence_lifecycle_complete": False,
        },
    )


async def _online(
    stage: str,
    config: GoogleCalendarMcpLiveConfigV1,
    output: Path,
    *,
    acknowledge: bool,
) -> GoogleMcpQualificationReceiptV1 | None:
    credential = runtime_credential(config.live)
    if stage != "discover":
        await verify_google_token(config.live, credential)
    client = guarded_client(config.authority.mcp, credential)
    async with client:
        catalog = await client.discover()
        profile = verify_selected_profile(
            catalog, config.authority.mcp, enforce_pin=stage != "discover"
        )
        write_discovery(
            output,
            catalogs=(("calendar", catalog, config.authority.mcp),),
            enforce_pins=stage != "discover",
        )
        if stage == "discover":
            return None
        if stage == "preflight":
            receipt = qualification_receipt(
                source_type="google_calendar",
                stage="preflight",
                authority=config.authority,
                settings=config.live,
                profiles=(("calendar", profile),),
                coverage={"source_content_read": False},
            )
            seal_receipt(output, receipt)
            return receipt
        if not acknowledge:
            raise ValueError("live Google Calendar MCP read was not acknowledged")
        result = await GoogleCalendarMcpIngestionV1(
            config.authority,
            client,
            objects=LocalRawObjects(output / "raw"),
            broker=LocalConfirmedBroker(output / "broker"),
        ).snapshot(observed_at=datetime.now(UTC))
        receipt = _receipt(config, result)
        seal_result(output, result=result, receipt=receipt)
        return receipt


def _run(args: argparse.Namespace) -> GoogleMcpQualificationReceiptV1 | None:
    config = load_protected_config(args.configuration, GoogleCalendarMcpLiveConfigV1)
    output = external_output_root(args.output_root)
    if args.stage == "replay-only":
        stored = read_qualification_receipt(output)
        if stored.source_type != "google_calendar" or stored.stage != "capture":
            raise ValueError("Calendar MCP replay receipt has the wrong identity")
        replay_result(output, result_model=GoogleCalendarMcpRunResultV1, receipt=stored)
        return stored
    return asyncio.run(_online(args.stage, config, output, acknowledge=args.acknowledge_live_read))


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        _run(args)
    except Exception:
        print(
            "Google Calendar MCP qualification failed; no provider details were emitted",
            file=sys.stderr,
        )
        return 1
    print(json.dumps({"stage": args.stage, "status": "passed"}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
