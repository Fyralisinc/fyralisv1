from __future__ import annotations

import hashlib
import json
from pathlib import Path

from fyralis.connectors.gmail import (
    GmailMessageHydrationV1,
    GmailMessagePageV1,
    GmailMessageReferenceV1,
    GmailProfileV1,
)
from scripts import run_gmail_live_qualification
from tests.connectors.test_gmail_contracts import _configuration

FIXTURES = Path(__file__).parents[1] / "connectors" / "fixtures" / "gmail" / "contracts_v1"


def _config(path: Path) -> None:
    configuration = _configuration("https://gmail.googleapis.com")
    path.write_text(configuration.model_dump_json(), encoding="utf-8")
    path.chmod(0o600)


class _Client:
    starts = 0

    def __init__(self, configuration, credential, **kwargs) -> None:  # type: ignore[no-untyped-def]
        type(self).starts += 1
        assert credential.secret.get_secret_value() == "synthetic-google-token"
        self.configuration = configuration

    def verify_mailbox(self, mailbox: str) -> GmailProfileV1:
        return GmailProfileV1(
            email_address=mailbox,
            messages_total=1,
            threads_total=1,
            history_id="987654340",
        )

    def list_messages_page(
        self, mailbox: str, *, page_token: str | None = None
    ) -> GmailMessagePageV1:
        assert page_token is None
        raw = b'{"messages":[{"id":"message-003","threadId":"thread-001"}],"resultSizeEstimate":1}'
        return GmailMessagePageV1(
            raw_response=raw,
            messages=(GmailMessageReferenceV1(message_id="message-003", thread_id="thread-001"),),
            result_size_estimate=1,
        )

    def hydrate_message(self, mailbox: str, message_id: str) -> GmailMessageHydrationV1:
        raw = (FIXTURES / "message_html.json").read_bytes()
        return GmailMessageHydrationV1(
            mailbox_address=mailbox,
            message_id=message_id,
            thread_id="thread-001",
            history_id="987654340",
            installation_generation=3,
            provider_response=raw,
            provider_response_digest=hashlib.sha256(raw).hexdigest(),
            attachments=(),
        )


def _args(config: Path, output: Path) -> list[str]:
    return [
        "--configuration",
        str(config),
        "--output-root",
        str(output),
        "--acknowledge-live-read",
    ]


def test_runner_captures_normalizes_and_replays_without_google(tmp_path: Path, monkeypatch) -> None:
    config = tmp_path / "gmail.json"
    _config(config)
    output = tmp_path / "qualification"
    monkeypatch.setenv("FYRALIS_GMAIL_ACCESS_TOKEN", "synthetic-google-token")
    monkeypatch.setattr(run_gmail_live_qualification, "GmailReadOnlyClientV1", _Client)
    _Client.starts = 0

    assert run_gmail_live_qualification.main(_args(config, output)) == 0
    receipt_bytes = (output / "qualification-receipt.json").read_bytes()
    receipt = json.loads(receipt_bytes)
    assert receipt["capture"] == {
        "discovery_pages": 1,
        "messages": 1,
        "raw_objects": 2,
    }
    assert receipt["normalized"]["messages"] == 1
    assert receipt["normalized"]["body_blocks"] == 1
    assert _Client.starts == 1

    class _Forbidden:
        def __init__(self, *args, **kwargs) -> None:  # type: ignore[no-untyped-def]
            raise AssertionError("Google client constructed during replay")

    monkeypatch.setattr(run_gmail_live_qualification, "GmailReadOnlyClientV1", _Forbidden)
    monkeypatch.delenv("FYRALIS_GMAIL_ACCESS_TOKEN")
    replay = _args(config, output)
    replay.remove("--acknowledge-live-read")
    replay.append("--replay-only")
    assert run_gmail_live_qualification.main(replay) == 0
    assert (output / "qualification-receipt.json").read_bytes() == receipt_bytes
