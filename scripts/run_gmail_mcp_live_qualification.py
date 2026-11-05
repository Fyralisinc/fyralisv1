from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from fyralis.connectors.gmail import (
    GmailMcpIngestionV1,
    GmailMcpInstallationAuthorityV1,
    GmailMcpRunResultV1,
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


class GmailMcpLiveConfigV1(Contract):
    authority: GmailMcpInstallationAuthorityV1
    live: GoogleMcpLiveSettingsV1

    def model_post_init(self, __context: object) -> None:
        if self.live.credential_variable != "FYRALIS_GOOGLE_GMAIL_MCP_ACCESS_TOKEN":
            raise ValueError("Gmail MCP qualification requires its dedicated credential")
        if self.live.expected_principal_email != self.authority.verified_mailbox_address:
            raise ValueError("Gmail MCP live principal does not match mailbox authority")
        if self.live.expected_scopes != (
            "https://www.googleapis.com/auth/gmail.readonly",
            "https://www.googleapis.com/auth/userinfo.email",
        ):
            raise ValueError("Gmail MCP qualification requires the exact read-only scope")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Guarded Gmail MCP live qualification")
    parser.add_argument("stage", choices=("discover", "preflight", "capture", "replay-only"))
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--acknowledge-live-read", action="store_true")
    return parser


def _receipt(
    config: GmailMcpLiveConfigV1,
    result: GmailMcpRunResultV1,
    *,
    stage: Literal["capture", "replay-only"],
) -> GoogleMcpQualificationReceiptV1:
    manifest = result.manifest
    return qualification_receipt(
        source_type="gmail",
        stage=stage,
        authority=config.authority,
        settings=config.live,
        profiles=(("gmail", manifest.tool_profile_digest),),
        exchanges=result.exchanges,
        coverage={
            "attachment_bytes": False,
            "label_filter_applied": bool(manifest.selected_label_ids),
            "label_count": len(manifest.label_ids),
            "lifecycle_complete": False,
            "message_count": len(manifest.message_ids),
            "mime_complete": False,
            "query_exhausted": manifest.query_exhausted,
            "search_query_sha256": (
                hashlib.sha256(manifest.search_query.encode()).hexdigest()
                if manifest.search_query is not None
                else None
            ),
            "selected_label_count": len(manifest.selected_label_ids),
            "thread_count": len(manifest.thread_ids),
        },
    )


async def _online(
    stage: str,
    config: GmailMcpLiveConfigV1,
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
            catalogs=(("gmail", catalog, config.authority.mcp),),
            enforce_pins=stage != "discover",
        )
        if stage == "discover":
            return None
        if stage == "preflight":
            receipt = qualification_receipt(
                source_type="gmail",
                stage="preflight",
                authority=config.authority,
                settings=config.live,
                profiles=(("gmail", profile),),
                coverage={"source_content_read": False},
            )
            seal_receipt(output, receipt)
            return receipt
        if not acknowledge:
            raise ValueError("live Gmail MCP read was not acknowledged")
        result = await GmailMcpIngestionV1(
            config.authority,
            client,
            current_authority=lambda: config.authority,
            objects=LocalRawObjects(output / "raw"),
            broker=LocalConfirmedBroker(output / "broker"),
        ).ingest(observed_at=datetime.now(UTC))
        receipt = _receipt(config, result, stage="capture")
        seal_result(output, result=result, receipt=receipt)
        return receipt


def _run(args: argparse.Namespace) -> GoogleMcpQualificationReceiptV1 | None:
    config = load_protected_config(args.configuration, GmailMcpLiveConfigV1)
    output = external_output_root(args.output_root)
    if args.stage == "replay-only":
        stored = read_qualification_receipt(output)
        if stored.source_type != "gmail" or stored.stage != "capture":
            raise ValueError("Gmail MCP replay receipt has the wrong identity")
        replay_result(
            output,
            result_model=GmailMcpRunResultV1,
            receipt=stored,
        )
        return stored
    return asyncio.run(
        _online(
            args.stage,
            config,
            output,
            acknowledge=args.acknowledge_live_read,
        )
    )


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        _run(args)
    except Exception:
        print("Gmail MCP qualification failed; no provider details were emitted", file=sys.stderr)
        return 1
    print(json.dumps({"stage": args.stage, "status": "passed"}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
