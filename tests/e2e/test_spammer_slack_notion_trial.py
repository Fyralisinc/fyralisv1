import hashlib
import ipaddress
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from fyralis.connectors import TrialObservationSpool
from fyralis.connectors.notion import NotionInstallationConfigV1
from fyralis.connectors.runtime import TrialFileCustody
from fyralis.connectors.slack import SlackInstallationConfigV1
from scripts.run_source_trial import main


def _required_environment() -> tuple[Path, Path, str]:
    names = (
        "FYRALIS_SPAMMER_SLACK_CONFIG",
        "FYRALIS_SPAMMER_NOTION_CONFIG",
        "FYRALIS_SPAMMER_DATABASE_URL",
    )
    if any(not os.environ.get(name) for name in names):
        pytest.skip("explicit local spammer configuration is absent")
    return Path(os.environ[names[0]]), Path(os.environ[names[1]]), names[2]


def _assert_local_synthetic(base_url: str, tenant_id: str) -> None:
    hostname = urlsplit(base_url).hostname
    try:
        local = hostname is not None and ipaddress.ip_address(hostname).is_loopback
    except ValueError:
        local = False
    if not local:
        pytest.fail("spammer E2E refuses a non-loopback provider")
    if "synthetic" not in tenant_id:
        pytest.fail("spammer E2E requires an explicitly synthetic tenant")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.mark.postgres
def test_spammer_slack_notion_to_scripted_think(tmp_path: Path) -> None:
    slack_path, notion_path, database_url_env = _required_environment()
    slack = SlackInstallationConfigV1.model_validate_json(slack_path.read_bytes(), strict=True)
    notion = NotionInstallationConfigV1.model_validate_json(notion_path.read_bytes(), strict=True)
    _assert_local_synthetic(slack.base_url, slack.tenant_id)
    _assert_local_synthetic(notion.base_url, notion.tenant_id)
    assert slack.tenant_id == notion.tenant_id
    database_hostname = urlsplit(os.environ[database_url_env]).hostname
    try:
        local_database = (
            database_hostname is not None and ipaddress.ip_address(database_hostname).is_loopback
        )
    except ValueError:
        local_database = False
    if not local_database:
        pytest.fail("spammer E2E refuses a non-loopback database")

    paths: dict[str, Path] = {}
    for source, configuration in (("slack", slack), ("notion", notion)):
        configuration_path = tmp_path / f"{source}-configuration.json"
        configuration_path.write_text(configuration.model_dump_json(), encoding="utf-8")
        paths[f"{source}_capture"] = tmp_path / f"{source}-capture"
        paths[f"{source}_spool"] = tmp_path / f"{source}-spool"
        arguments = [
            "capture-normalize",
            "--source",
            source,
            "--configuration",
            str(configuration_path),
            "--capture-root",
            str(paths[f"{source}_capture"]),
            "--spool-root",
            str(paths[f"{source}_spool"]),
        ]
        assert main(arguments) == 0
        # Exact sealed replay takes no new provider input.
        assert main(arguments) == 0

    if slack.conversation_kinds != frozenset({"public_channel"}):
        private_capture = TrialFileCustody(paths["slack_capture"])
        private_spool = TrialObservationSpool(paths["slack_spool"], private_capture.verify_sealed())
        private_observations = private_spool.read_verified()
        observed_kinds = {
            dict(item.attributes)["slack_conversation_kind"] for item in private_observations
        }
        assert observed_kinds == slack.conversation_kinds
        assert all(item.author_locator is not None for item in private_observations)
        assert {
            item.container_claim.reference_value for item in private_observations
        } == slack.allowed_channel_ids

    import_path = tmp_path / "import.json"
    import_arguments = [
        "import",
        "--database-url-env",
        database_url_env,
        "--input",
        str(paths["slack_capture"]),
        str(paths["slack_spool"]),
        "--input",
        str(paths["notion_capture"]),
        str(paths["notion_spool"]),
        "--output",
        str(import_path),
        "--import-workers",
        "4",
    ]
    assert main(import_arguments) == 0
    first_import = import_path.read_bytes()
    assert main(import_arguments) == 0
    assert import_path.read_bytes() == first_import
    imported = json.loads(import_path.read_text(encoding="utf-8"))
    assert imported["observation_count"] > 0
    assert imported["evidence_count"] == imported["pending_routes"]
    assert {item["source_type"] for item in imported["source_summaries"]} == {
        "slack",
        "notion",
    }

    preflight_path = tmp_path / "preflight.json"
    assert (
        main(
            [
                "think-preflight",
                "--database-url-env",
                database_url_env,
                "--import-receipt",
                str(import_path),
                "--import-receipt-sha256",
                _sha256(import_path),
                "--output",
                str(preflight_path),
                "--maximum-stage-batches",
                "1",
            ]
        )
        == 0
    )
    scripted_path = tmp_path / "scripted.json"
    assert (
        main(
            [
                "think-scripted",
                "--database-url-env",
                database_url_env,
                "--preflight-receipt",
                str(preflight_path),
                "--preflight-receipt-sha256",
                _sha256(preflight_path),
                "--output",
                str(scripted_path),
                "--batch-limit",
                "1",
            ]
        )
        == 0
    )
    scripted = json.loads(scripted_path.read_text(encoding="utf-8"))
    assert scripted["completed_batches"] == 1
    assert scripted["model_calls_external"] == 0
    assert scripted["state_effect_count"] == 0
