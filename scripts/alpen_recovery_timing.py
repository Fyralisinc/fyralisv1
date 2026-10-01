"""Read batch timing and stop-to-next-launch gaps without opening model responses.

Receipt file mtimes approximate completion timestamps in historical bundles.
Gaps include investigation, tests, cloning, idle time and deliberate pauses;
they must not be attributed to any one activity without separate evidence.
"""

import argparse
import json
from pathlib import Path


def read(path: Path):
    return json.loads(path.read_text())


def summarize(bundles: list[Path]) -> dict:
    runs = sorted(bundles, key=lambda p: read(p / "launch.json")["unix_time"])
    membership = {}
    attempts = []
    gaps = []
    for index, bundle in enumerate(runs):
        manifest = read(bundle / "manifest.json")
        planned = {b["ordinal"]: b for b in manifest["batches"]}
        for ordinal, batch in planned.items():
            frozen = (batch["route_event_ids"], batch["evidence_ids"])
            if ordinal in membership and membership[ordinal] != frozen:
                raise ValueError(f"frozen membership differs at batch {ordinal}")
            membership[ordinal] = frozen
        stopped_at = None
        for folder in sorted(bundle.glob("batch-*")):
            ordinal = int(folder.name.removeprefix("batch-"))
            receipt = folder / "execution-summary.json"
            if not receipt.exists():
                receipt = folder / "failure.json"
            if not receipt.exists():
                continue
            value = read(receipt)
            expected = len(planned[ordinal]["route_event_ids"])
            if "expected_routes" in value and value["expected_routes"] != expected:
                raise ValueError(f"receipt disagrees with frozen routes at batch {ordinal}")
            failed = receipt.name == "failure.json"
            end = receipt.stat().st_mtime
            attempts.append(
                {
                    "run": bundle.name,
                    "batch": ordinal,
                    "status": "failed" if failed else value["status"],
                    "wall_seconds": value["wall_seconds"],
                    "physical_calls": value.get("physical_calls", 0),
                    "repair_requests": value.get("repair_requests", 0),
                    "expected_routes": expected,
                    "published_routes": value.get("published_routes"),
                    "exact_route_publication": value.get("exact_route_publication"),
                    "failure_type": value.get("type"),
                    "failure_message": value.get("message"),
                    "saved_response_files": len(list(folder.glob("call-*-response.json"))),
                    "receipt_timestamp": end,
                }
            )
            if failed:
                stopped_at = end
        if stopped_at is not None and index + 1 < len(runs):
            next_run = runs[index + 1]
            launch = read(next_run / "launch.json")["unix_time"]
            if launch < stopped_at:
                raise ValueError(
                    "overlapping runs or modified receipt timestamps; inspect manually"
                )
            gaps.append(
                {
                    "stopped_run": bundle.name,
                    "next_run": next_run.name,
                    "seconds": launch - stopped_at,
                }
            )
    return {
        "timestamp_basis": "receipt_file_mtime_to_next_launch_unix_time",
        "gap_interpretation": "unattributed downtime, including deliberate pauses",
        "attempts": attempts,
        "recovery_gaps": gaps,
        "successful_batch_seconds": sum(
            a["wall_seconds"] for a in attempts if a["status"] == "complete"
        ),
        "failed_attempt_seconds": sum(
            a["wall_seconds"] for a in attempts if a["status"] == "failed"
        ),
        "stop_to_next_launch_seconds": sum(g["seconds"] for g in gaps),
        "live_provider_calls_made_by_report": 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundles", type=Path, nargs="+")
    print(json.dumps(summarize(parser.parse_args().bundles), indent=2))
