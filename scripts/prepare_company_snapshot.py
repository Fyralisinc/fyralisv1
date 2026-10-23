#!/usr/bin/env python3
"""Seal and normalize Slack, Jira, Notion and Fireflies into one company snapshot."""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

from fyralis.connectors.offline_company import (
    FirefliesCaptureConfigV1,
    OfflinePreparationSummaryV1,
    OfflineSourceConfigV1,
    capture_fireflies_v1,
    capture_jira_csv_v1,
    capture_notion_export_v1,
    extract_zip_once,
    normalize_fireflies_v1,
    normalize_jira_csv_v1,
    normalize_notion_export_v1,
)
from fyralis.connectors.runtime import (
    JiraTrialObservationSpoolV2,
    TrialFileCustody,
    TrialObservationSpool,
)
from fyralis.connectors.slack import (
    SlackExportReaderV1,
    SlackExportSelectionV1,
    SlackTrialLimitsV1,
    normalize_slack_capture_v1,
)
from fyralis.foundation import SourceInstanceId, TenantId


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-root", type=Path, required=True)
    parser.add_argument("--tenant", default="tenant-alpen")
    parser.add_argument("--start-date", type=date.fromisoformat, required=True)
    parser.add_argument("--end-date", type=date.fromisoformat, required=True)
    parser.add_argument("--slack-zip", type=Path, required=True)
    parser.add_argument("--jira-csv", type=Path, required=True)
    parser.add_argument("--notion-zip", type=Path, required=True)
    parser.add_argument("--fireflies-api-key-file", type=Path, required=True)
    parser.add_argument("--jira-timezone", default="UTC")
    return parser


def _summary_from_spool(
    source_type: str, spool: TrialObservationSpool | JiraTrialObservationSpoolV2
) -> OfflinePreparationSummaryV1:
    manifest = spool.verified_manifest()
    skipped = sum(
        int(item.rsplit(":", 1)[1]) for item in manifest.skips if item.rsplit(":", 1)[1].isdigit()
    )
    return OfflinePreparationSummaryV1(
        source_type=source_type,
        captured_records=manifest.record_count + skipped,
        staged_observations=manifest.record_count,
        skips=manifest.skips,
        truncations=manifest.truncations,
    )


def _ordinary(root: Path, source_type: str) -> tuple[TrialFileCustody, TrialObservationSpool]:
    custody = TrialFileCustody(root / "capture" / source_type)
    if not custody.is_sealed():
        raise ValueError(f"{source_type} capture must be sealed before opening its spool")
    return custody, TrialObservationSpool(root / "spool" / source_type, custody.verify_sealed())


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    root = args.run_root.expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    root.chmod(0o700)
    for supplied in (args.slack_zip, args.jira_csv, args.notion_zip, args.fireflies_api_key_file):
        if not supplied.expanduser().resolve().is_file():
            raise ValueError(f"missing input: {supplied}")

    summaries: list[OfflinePreparationSummaryV1] = []

    slack_export = extract_zip_once(args.slack_zip.resolve(), root / "source" / "slack-export")
    channel_values = json.loads((slack_export / "channels.json").read_bytes())
    channel_ids = frozenset(
        item["id"]
        for item in channel_values
        if isinstance(item, dict) and isinstance(item.get("id"), str)
    )
    slack_config = SlackExportSelectionV1(
        tenant_id=TenantId(args.tenant),
        source_instance_id=SourceInstanceId("slack:alpen-export-20260918"),
        connector_installation_id="slack-export-alpen",
        installation_generation=1,
        allowed_channel_ids=channel_ids,
        limits=SlackTrialLimitsV1(max_messages=10_000_000, max_pages_per_resource=100_000),
        start_date=args.start_date,
        end_date=args.end_date,
    )
    slack_capture = TrialFileCustody(root / "capture" / "slack")
    if not slack_capture.is_sealed():
        SlackExportReaderV1(slack_config).capture(slack_export, slack_capture)
    slack_spool = TrialObservationSpool(root / "spool" / "slack", slack_capture.verify_sealed())
    if (root / "spool" / "slack" / "manifest.json").is_file():
        summaries.append(_summary_from_spool("slack", slack_spool))
    else:
        result = normalize_slack_capture_v1(
            slack_capture, slack_config, slack_spool, export_workspace_id="alpen-export"
        )
        slack_spool.seal(skips=result.skip_reasons, truncations=result.truncation_reasons)
        summaries.append(_summary_from_spool("slack", slack_spool))

    notion_config = OfflineSourceConfigV1(
        tenant_id=TenantId(args.tenant),
        source_instance_id=SourceInstanceId("notion:alpen-engineering-export-20260918"),
        connector_installation_id="notion-export-alpen",
    )
    notion_capture = TrialFileCustody(root / "capture" / "notion")
    if not notion_capture.is_sealed():
        capture_notion_export_v1(args.notion_zip.resolve(), notion_capture, notion_config)
    _, notion_spool = _ordinary(root, "notion")
    if (root / "spool" / "notion" / "manifest.json").is_file():
        summaries.append(_summary_from_spool("notion", notion_spool))
    else:
        summaries.append(
            normalize_notion_export_v1(
                notion_capture,
                notion_spool,
                notion_config,
                archive_path=args.notion_zip.resolve(),
            )
        )

    jira_config = OfflineSourceConfigV1(
        tenant_id=TenantId(args.tenant),
        source_instance_id=SourceInstanceId("jira:alpen-export-20260918"),
        connector_installation_id="jira-export-alpen",
    )
    jira_capture = TrialFileCustody(root / "capture" / "jira")
    if not jira_capture.is_sealed():
        capture_jira_csv_v1(args.jira_csv.resolve(), jira_capture, jira_config)
    jira_spool = JiraTrialObservationSpoolV2(root / "spool" / "jira", jira_capture.verify_sealed())
    if (root / "spool" / "jira" / "manifest.json").is_file():
        summaries.append(_summary_from_spool("jira", jira_spool))
    else:
        summaries.append(
            normalize_jira_csv_v1(
                jira_capture,
                jira_spool,
                jira_config,
                csv_path=args.jira_csv.resolve(),
                timezone_name=args.jira_timezone,
            )
        )

    fireflies_config = FirefliesCaptureConfigV1(
        tenant_id=TenantId(args.tenant),
        source_instance_id=SourceInstanceId("fireflies:alpen-meetings-20260918"),
        connector_installation_id="fireflies-api-alpen",
        start_date=args.start_date,
        end_date=args.end_date,
    )
    fireflies_capture = TrialFileCustody(root / "capture" / "fireflies")
    if not fireflies_capture.is_sealed():
        api_key = args.fireflies_api_key_file.expanduser().read_text().strip()
        if not api_key:
            raise ValueError("Fireflies API key file is empty")
        capture_fireflies_v1(fireflies_capture, fireflies_config, api_key=api_key)
    _, fireflies_spool = _ordinary(root, "fireflies")
    if (root / "spool" / "fireflies" / "manifest.json").is_file():
        summaries.append(_summary_from_spool("fireflies", fireflies_spool))
    else:
        summaries.append(
            normalize_fireflies_v1(fireflies_capture, fireflies_spool, fireflies_config)
        )

    output = {
        "schema_version": "company-snapshot-preparation-v1",
        "tenant_id": args.tenant,
        "window": {"start": args.start_date.isoformat(), "end": args.end_date.isoformat()},
        "assimilation_batch_size": 30,
        "sources": [item.model_dump(mode="json") for item in summaries],
        "inputs": [
            {
                "capture": str(root / "capture" / source),
                "spool": str(root / "spool" / source),
            }
            for source in ("slack", "notion", "jira", "fireflies")
        ],
    }
    receipt = root / "preparation.json"
    receipt.write_text(json.dumps(output, indent=2, sort_keys=True) + "\n")
    receipt.chmod(0o600)
    print(json.dumps(output, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
