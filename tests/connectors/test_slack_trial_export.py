import json

import pytest

from fyralis.connectors.runtime import TrialFileCustody, TrialObservationSpool
from fyralis.connectors.slack import (
    SlackAcquisitionError,
    SlackExportReaderV1,
    SlackExportSelectionV1,
    SlackTrialLimitsV1,
    normalize_slack_capture_v1,
)


def selection() -> SlackExportSelectionV1:
    return SlackExportSelectionV1(
        tenant_id="tenant-synthetic",
        source_instance_id="slack:synthetic",
        connector_installation_id="slack-export-synthetic",
        installation_generation=4,
        allowed_channel_ids=frozenset({"C-ALLOWED"}),
        limits=SlackTrialLimitsV1(),
    )


def test_extracted_slack_export_captures_only_allowlisted_channels(tmp_path) -> None:
    export = tmp_path / "export"
    (export / "allowed-channel").mkdir(parents=True)
    (export / "ignored-channel").mkdir()
    (export / "channels.json").write_text(
        json.dumps(
            [
                {"id": "C-ALLOWED", "name": "allowed-channel"},
                {"id": "C-IGNORED", "name": "ignored-channel"},
            ]
        )
    )
    (export / "allowed-channel" / "2024-01-01.json").write_text(
        '[{"text":"safe synthetic","ts":"1704067201.000000","type":"message"}]'
    )
    (export / "ignored-channel" / "2024-01-01.json").write_text(
        '[{"text":"must not be captured","ts":"1704067202.000000","type":"message"}]'
    )

    capture = tmp_path / "capture"
    summary = SlackExportReaderV1(selection()).capture(export, TrialFileCustody(capture))

    assert summary.channels == 1
    assert summary.files == 1
    assert summary.messages_seen == 1
    raw = b"\n".join(path.read_bytes() for path in (capture / "raw").glob("*.json"))
    assert b"safe synthetic" in raw
    assert b"must not be captured" not in raw

    spool = TrialObservationSpool(tmp_path / "spool", TrialFileCustody(capture).verify_sealed())
    normalized = normalize_slack_capture_v1(
        TrialFileCustody(capture), selection(), spool, export_workspace_id="T-SYNTHETIC"
    )
    spool.seal(skips=normalized.skip_reasons, truncations=normalized.truncation_reasons)
    assert [item.payload.text for item in spool.read_verified()] == ["safe synthetic"]


def test_export_rejects_missing_allowlist_entries_and_symlinked_content(tmp_path) -> None:
    export = tmp_path / "export"
    export.mkdir()
    (export / "channels.json").write_text('[{"id":"C-OTHER","name":"other"}]')
    with pytest.raises(SlackAcquisitionError, match="allowlisted channel"):
        SlackExportReaderV1(selection()).capture(export, TrialFileCustody(tmp_path / "capture-a"))

    real = tmp_path / "real"
    real.mkdir()
    (real / "2024-01-01.json").write_text("[]")
    (export / "channels.json").write_text('[{"id":"C-ALLOWED","name":"linked"}]')
    (export / "linked").symlink_to(real, target_is_directory=True)
    with pytest.raises(SlackAcquisitionError, match="symlink"):
        SlackExportReaderV1(selection()).capture(export, TrialFileCustody(tmp_path / "capture-b"))
