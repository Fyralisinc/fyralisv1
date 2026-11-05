from __future__ import annotations

import argparse
import asyncio
import json
import sys
from contextlib import AsyncExitStack
from datetime import UTC, datetime
from pathlib import Path

from fyralis.connectors.google_drive import (
    GoogleDriveMcpIngestionV1,
    GoogleDriveMcpInstallationAuthorityV1,
    GoogleDriveMcpRunResultV1,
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

_DRIVE_SCOPES = (
    "https://www.googleapis.com/auth/documents.readonly",
    "https://www.googleapis.com/auth/drive.readonly",
    "https://www.googleapis.com/auth/spreadsheets.readonly",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
)


class GoogleDriveMcpLiveConfigV1(Contract):
    authority: GoogleDriveMcpInstallationAuthorityV1
    live: GoogleMcpLiveSettingsV1

    def model_post_init(self, __context: object) -> None:
        if self.live.credential_variable != "FYRALIS_GOOGLE_DRIVE_MCP_ACCESS_TOKEN":
            raise ValueError("Drive MCP qualification requires its dedicated credential")
        if self.live.expected_principal_email != self.authority.expected_principal_email:
            raise ValueError("Drive MCP live principal does not match source authority")
        if self.live.expected_scopes != _DRIVE_SCOPES:
            raise ValueError("Drive MCP qualification requires the exact read-only scopes")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Guarded Google Drive MCP qualification")
    parser.add_argument("stage", choices=("discover", "preflight", "capture", "replay-only"))
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--acknowledge-live-read", action="store_true")
    return parser


def _receipt(
    config: GoogleDriveMcpLiveConfigV1,
    result: GoogleDriveMcpRunResultV1,
) -> GoogleMcpQualificationReceiptV1:
    manifest = result.manifest
    return qualification_receipt(
        source_type="google_drive",
        stage="capture",
        authority=config.authority,
        settings=config.live,
        profiles=manifest.service_profile_digests,
        exchanges=result.exchanges,
        coverage={
            "inventory_complete": False,
            "lifecycle_complete": False,
            "selected_file_count": len(manifest.selected_file_ids),
            "eligibility_filter_possible": True,
            "large_file_content_may_be_incomplete": True,
        },
    )


async def _online(
    stage: str,
    config: GoogleDriveMcpLiveConfigV1,
    output: Path,
    *,
    acknowledge: bool,
) -> GoogleMcpQualificationReceiptV1 | None:
    credential = runtime_credential(config.live)
    if stage != "discover":
        await verify_google_token(config.live, credential)
    authorities = {
        "people": config.authority.people_mcp,
        "drive": config.authority.drive_mcp,
        "docs": config.authority.docs_mcp,
        "sheets": config.authority.sheets_mcp,
    }
    async with AsyncExitStack() as stack:
        clients = {
            service: await stack.enter_async_context(guarded_client(authority, credential))
            for service, authority in authorities.items()
        }
        catalogs = {service: await client.discover() for service, client in clients.items()}
        profiles = tuple(
            (
                service,
                verify_selected_profile(
                    catalogs[service],
                    authorities[service],
                    enforce_pin=stage != "discover",
                ),
            )
            for service in ("people", "drive", "docs", "sheets")
        )
        write_discovery(
            output,
            catalogs=tuple(
                (service, catalogs[service], authorities[service])
                for service in ("people", "drive", "docs", "sheets")
            ),
            enforce_pins=stage != "discover",
        )
        if stage == "discover":
            return None
        if stage == "preflight":
            receipt = qualification_receipt(
                source_type="google_drive",
                stage="preflight",
                authority=config.authority,
                settings=config.live,
                profiles=profiles,
                coverage={"source_content_read": False},
            )
            seal_receipt(output, receipt)
            return receipt
        if not acknowledge:
            raise ValueError("live Google Drive MCP read was not acknowledged")
        result = await GoogleDriveMcpIngestionV1(
            config.authority,
            people_client=clients["people"],
            drive_client=clients["drive"],
            docs_client=clients["docs"],
            sheets_client=clients["sheets"],
            objects=LocalRawObjects(output / "raw"),
            broker=LocalConfirmedBroker(output / "broker"),
        ).snapshot(observed_at=datetime.now(UTC))
        receipt = _receipt(config, result)
        seal_result(output, result=result, receipt=receipt)
        return receipt


def _run(args: argparse.Namespace) -> GoogleMcpQualificationReceiptV1 | None:
    config = load_protected_config(args.configuration, GoogleDriveMcpLiveConfigV1)
    output = external_output_root(args.output_root)
    if args.stage == "replay-only":
        stored = read_qualification_receipt(output)
        if stored.source_type != "google_drive" or stored.stage != "capture":
            raise ValueError("Drive MCP replay receipt has the wrong identity")
        replay_result(output, result_model=GoogleDriveMcpRunResultV1, receipt=stored)
        return stored
    return asyncio.run(_online(args.stage, config, output, acknowledge=args.acknowledge_live_read))


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        _run(args)
    except Exception:
        print(
            "Google Drive MCP qualification failed; no provider details were emitted",
            file=sys.stderr,
        )
        return 1
    print(json.dumps({"stage": args.stage, "status": "passed"}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
