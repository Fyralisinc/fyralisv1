import hashlib
import json
import re
from pathlib import Path

from fyralis.connectors.runtime import TrialCaptureAuthorityV1, TrialFileCustody
from fyralis.connectors.slack.client import SlackAcquisitionError
from fyralis.connectors.slack.types import SlackExportSelectionV1, SlackExportSummaryV1

_DAY_FILE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}\.json$")
_CHANNEL_NAME = re.compile(r"^[A-Za-z0-9_-]{1,255}$")


def _json(raw: bytes) -> object:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate field")
            result[key] = value
        return result

    try:
        return json.loads(raw, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise SlackAcquisitionError("Slack export contains malformed JSON") from error


class SlackExportReaderV1:
    """Reads an already-extracted Slack export without following symlinks."""

    def __init__(self, selection: SlackExportSelectionV1) -> None:
        self._selection = selection

    def capture(self, export_root: Path, custody: TrialFileCustody) -> SlackExportSummaryV1:
        if export_root.is_symlink() or not export_root.is_dir():
            raise SlackAcquisitionError("Slack export root must be a real directory")
        custody.bind_authority(
            TrialCaptureAuthorityV1(
                tenant_id=self._selection.tenant_id,
                source_instance_id=self._selection.source_instance_id,
                connector_installation_id=self._selection.connector_installation_id,
                installation_generation=self._selection.installation_generation,
                configuration_digest=slack_export_selection_digest_v1(self._selection),
            )
        )
        channels_path = export_root / "channels.json"
        if channels_path.is_symlink() or not channels_path.is_file():
            raise SlackAcquisitionError("Slack export channels manifest is missing or symlinked")
        channels_raw = channels_path.read_bytes()
        channel_values = _json(channels_raw)
        if type(channel_values) is not list:
            raise SlackAcquisitionError("Slack export channels manifest is malformed")
        selected: dict[str, str] = {}
        for value in channel_values:
            if type(value) is not dict or type(value.get("id")) is not str:
                raise SlackAcquisitionError("Slack export channel entry is malformed")
            channel_id = value["id"]
            if channel_id not in self._selection.allowed_channel_ids:
                continue
            name = value.get("name")
            if type(name) is not str or _CHANNEL_NAME.fullmatch(name) is None:
                raise SlackAcquisitionError("Slack export channel name is unsafe")
            selected[channel_id] = name
        if set(selected) != self._selection.allowed_channel_ids:
            raise SlackAcquisitionError("Slack export is missing an allowlisted channel")
        custody.commit_page(
            source_type="slack",
            resource_id="export-channel-inventory",
            cursor_before=None,
            cursor_after=None,
            complete=True,
            raw_response=channels_raw,
        )

        files = 0
        messages = 0
        sealed_resources = ["export-channel-inventory"]
        for channel_id, channel_name in sorted(selected.items()):
            directory = export_root / channel_name
            if directory.is_symlink():
                raise SlackAcquisitionError("Slack export channel directory cannot be a symlink")
            if not directory.is_dir():
                raise SlackAcquisitionError("Slack export channel directory is missing")
            day_files = sorted(
                path for path in directory.iterdir() if _DAY_FILE.fullmatch(path.name)
            )
            for path in day_files:
                day = path.name.removesuffix(".json")
                if (
                    self._selection.start_date is not None
                    and day < self._selection.start_date.isoformat()
                ):
                    continue
                if (
                    self._selection.end_date is not None
                    and day > self._selection.end_date.isoformat()
                ):
                    continue
                if path.is_symlink() or not path.is_file():
                    raise SlackAcquisitionError("Slack export content cannot be symlinked")
                if files >= self._selection.limits.max_pages_per_resource:
                    raise SlackAcquisitionError("Slack export file bound exceeded")
                if path.stat().st_size > self._selection.limits.max_export_file_bytes:
                    raise SlackAcquisitionError("Slack export file byte bound exceeded")
                raw = path.read_bytes()
                values = _json(raw)
                if type(values) is not list:
                    raise SlackAcquisitionError("Slack export day file is malformed")
                messages += len(values)
                if messages > self._selection.limits.max_messages:
                    raise SlackAcquisitionError("Slack export message bound exceeded")
                resource_id = f"export:{channel_id}:{path.name}"
                custody.commit_page(
                    source_type="slack",
                    resource_id=resource_id,
                    cursor_before=None,
                    cursor_after=None,
                    complete=True,
                    raw_response=raw,
                )
                sealed_resources.append(resource_id)
                files += 1
        summary = SlackExportSummaryV1(channels=len(selected), files=files, messages_seen=messages)
        custody.seal("slack", tuple(sealed_resources))
        return summary


def slack_export_selection_digest_v1(selection: SlackExportSelectionV1) -> str:
    value = selection.model_dump(mode="json")
    value["allowed_channel_ids"] = sorted(selection.allowed_channel_ids)
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()
