"""Prepare an isolated Slack first-time test using the existing managed lab composition."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any, cast

from fyralis.app.source_onboarding_runtime import SourceOnboardingRuntimeConfigV1
from scripts.prepare_local_fresh_onboarding import NAMESPACE as BASE_NAMESPACE
from scripts.prepare_local_fresh_onboarding import fresh_workloads

NAMESPACE = "fyralis-slack-onboarding"
TENANT = "tenant-slack-onboarding-20261119"
ORIGIN = "https://127.0.0.2:8792"


def slack_profile() -> dict[str, Any]:
    # Checked-in scaffolding contains no credentials, grants or runtime snapshots.
    baseline = json.loads(Path("deploy/local/fresh-onboarding/onboarding.example.json").read_text())
    shared = deepcopy(baseline["slack_notion"])
    shared["expected_slack_workspace_id"] = shared["expected_notion_workspace_id"] = None
    from datetime import UTC, datetime, timedelta

    shared["slack_oldest_timestamp"] = (
        f"{int((datetime.now(UTC) - timedelta(days=7)).timestamp())}.000000"
    )
    result = {"tenant_id": TENANT, "origin": ORIGIN, "slack_notion": shared}
    result = cast(dict[str, Any], json.loads(json.dumps(result).replace(BASE_NAMESPACE, NAMESPACE)))
    SourceOnboardingRuntimeConfigV1.model_validate_json(json.dumps(result), strict=True)
    return result


def slack_workloads(documents: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result = cast(
        list[dict[str, Any]],
        json.loads(json.dumps(fresh_workloads(documents)).replace(BASE_NAMESPACE, NAMESPACE)),
    )
    # Slack/Notion use their canonical/aggregate path, not the separately selected
    # Google/Fireflies/Miro document projection workload.
    result = [
        document
        for document in result
        if not (
            document["kind"] == "Deployment"
            and document["metadata"]["name"] == "collaboration-document-projection"
        )
    ]
    return result


def main() -> None:
    import argparse

    import yaml  # type: ignore[import-untyped]

    from scripts.prepare_local_fresh_onboarding import DATABASE_PRINCIPALS

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-directory", type=Path, required=True)
    args = parser.parse_args()
    documents = [
        document
        for name in ("resources.yaml", "workloads.yaml")
        for document in yaml.safe_load_all((Path("deploy/local/collaboration") / name).read_text())
        if document
    ]
    args.output_directory.mkdir(mode=0o700, exist_ok=False)
    for name, content in {
        "onboarding.json": json.dumps(slack_profile(), indent=2) + "\n",
        "workloads.yaml": yaml.safe_dump_all(slack_workloads(documents), sort_keys=False),
        "database-principals.json": json.dumps(DATABASE_PRINCIPALS, indent=2) + "\n",
    }.items():
        path = args.output_directory / name
        path.write_text(content)
        path.chmod(0o600)
    print("Prepared isolated Slack profiles only; no credentials, deployment or activation")


if __name__ == "__main__":
    main()
