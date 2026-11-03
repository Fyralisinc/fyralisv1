from __future__ import annotations

import json
from pathlib import Path

from scripts import run_google_drive_live_qualification
from tests.connectors.test_google_drive_inventory_document_read import _drive_responses
from tests.connectors.test_google_drive_permission_fence import _permission
from tests.connectors.test_google_drive_provider_free_inventory import _config, _raw
from tests.connectors.test_source_http import mock_source

FIXTURE = (
    Path(__file__).parents[1]
    / "connectors"
    / "fixtures"
    / "google_drive"
    / "google_doc_structural_v1.json"
)


def _permission_page() -> tuple[int, dict[str, str], bytes]:
    return (
        200,
        {},
        _raw(
            {
                "kind": "drive#permissionList",
                "permissions": [_permission("user-1", "user", "reader", inherited=False)],
            }
        ),
    )


def _args(configuration: Path, output: Path) -> list[str]:
    return [
        "--configuration",
        str(configuration),
        "--output-root",
        str(output),
        "--acknowledge-live-read",
    ]


def test_runner_captures_normalizes_and_replays_without_google(tmp_path: Path, monkeypatch) -> None:
    root_responses = _drive_responses()[:5]
    document_responses = _drive_responses()[5:]
    drive_responses = [
        *root_responses,
        document_responses[0],
        _permission_page(),
        *document_responses[1:],
        _permission_page(),
    ]
    with (
        mock_source(drive_responses) as (drive_url, requests),
        mock_source([(200, {}, FIXTURE.read_bytes())]) as (docs_url, _),
    ):
        configuration = tmp_path / "drive.json"
        value = _config(drive_url).model_copy(
            update={"docs_base_url": docs_url, "sheets_base_url": docs_url}
        )
        configuration.write_text(value.model_dump_json(), encoding="utf-8")
        configuration.chmod(0o600)
        output = tmp_path / "qualification"
        monkeypatch.setenv("FYRALIS_GOOGLE_DRIVE_ACCESS_TOKEN", "synthetic-google-token")

        assert run_google_drive_live_qualification.main(_args(configuration, output)) == 0

    receipt_bytes = (output / "qualification-receipt.json").read_bytes()
    receipt = json.loads(receipt_bytes)
    assert receipt["capture"] == {
        "files": 2,
        "normalized": 1,
        "parked": 0,
        "roots": 1,
        "unsupported": 0,
    }
    assert receipt["normalized"]["google_doc"] == 1
    assert len(requests) == 10

    class _Forbidden:
        def __init__(self, *args, **kwargs) -> None:  # type: ignore[no-untyped-def]
            raise AssertionError("Google client constructed during replay")

    monkeypatch.setattr(
        run_google_drive_live_qualification, "GoogleDriveProviderFreeClientV1", _Forbidden
    )
    monkeypatch.delenv("FYRALIS_GOOGLE_DRIVE_ACCESS_TOKEN")
    replay = _args(configuration, output)
    replay.remove("--acknowledge-live-read")
    replay.append("--replay-only")
    assert run_google_drive_live_qualification.main(replay) == 0
    assert (output / "qualification-receipt.json").read_bytes() == receipt_bytes

    unexpected = output / "normalized" / f"{'f' * 64}.json"
    unexpected.write_text("{}", encoding="utf-8")
    assert run_google_drive_live_qualification.main(replay) == 1
