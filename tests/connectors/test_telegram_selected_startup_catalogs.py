"""Pinned known no-op admission before the bounded selected-work queue."""

from __future__ import annotations

import io
import json
from pathlib import Path
from types import SimpleNamespace

from pydantic import SecretStr

from fyralis.connectors.telegram import tdlib_owner_cli as cli
from fyralis.connectors.telegram.tdlib import (
    TDLibNativePinV1,
)
from tests.connectors.test_telegram_normalization import _configuration

KINDS = (
    "updateAccentColors",
    "updateActiveEmojiReactions",
    "updateAllowedBotUsernamePremiumSuffixes",
    "updateAnimationSearchParameters",
    "updateAttachmentMenuBots",
    "updateAvailableMessageEffects",
    "updateChatFolders",
    "updateDefaultPaidReactionType",
    "updateDiceEmojis",
    "updateEmojiChatThemes",
    "updateFileDownloads",
    "updateGroupCallMessageLevels",
    "updateProfileAccentColors",
    "updateSpeechRecognitionTrial",
    "updateTextCompositionStyles",
    "updateTrustedMiniAppBots",
    "updateUnreadChatCount",
    "updateWebBrowserSettings",
    "updateStoryStealthMode",
)
WORK = (
    "updateAuthorizationState",
    "updateAuthorizationState",
    "updateUser",
    "updateSupergroup",
    "updateBasicGroup",
    "updateChatPermissions",
    "updateChatReadInbox",
    "updateNewMessage",
    "updateDeleteMessages",
    "updateUnknownFuture",
)


def test_finalized_cli_observed_startup_catalog_burst_reaches_bounded_history(
    tmp_path, monkeypatch
):
    class Binding:
        version = "1.8.69"

        def __init__(self, *args):
            self.responses = []
            self.burst = True
            self.work = []

        def create_client_id(self):
            return 17

        def send(self, client, raw):
            command = json.loads(raw)
            if self.burst:
                self.work = [
                    json.dumps({"@client_id": 17, "@type": kind, "ordinal": index}).encode()
                    for index, kind in enumerate(WORK)
                ]
                self.responses.extend(self.work[:2])
                self.responses.extend(
                    json.dumps({"@client_id": 17, "@type": kind}).encode() for kind in KINDS
                )
                self.responses.extend(self.work[2:])
                self.burst = False
            values = {
                "getAuthorizationState": {"@type": "authorizationStateReady"},
                "getChat": {
                    "@type": "chat",
                    "id": -100103,
                    "title": "Synthetic",
                    "type": {"@type": "chatTypeSupergroup", "supergroup_id": 103},
                },
                "getSupergroup": {
                    "@type": "supergroup",
                    "id": 103,
                    "is_channel": False,
                    "is_forum": False,
                },
                "getChatHistory": {"@type": "messages", "messages": [], "total_count": 0},
            }
            if command["@type"] == "getChatHistory":
                assert command["limit"] == 3
            self.responses.append(
                json.dumps(
                    {
                        "@client_id": 17,
                        "@extra": command["@extra"],
                        **values[command["@type"]],
                    }
                ).encode()
            )

        def receive(self, timeout):
            return self.responses.pop(0) if self.responses else None

    pin = TDLibNativePinV1(
        library_sha256="a" * 64,
        source_commit="4c6377aa7386c39217878a9a56d581922ad37ca4",
        expected_version="1.8.69",
        target_platform="linux/amd64",
    )
    authority = _configuration().model_copy(
        update={
            "enabled": False,
            "limits": _configuration().limits.model_copy(
                update={"max_updates_per_batch": 20, "max_history_items_per_page": 3}
            ),
        }
    )
    monkeypatch.setattr(
        cli,
        "_arguments",
        lambda: SimpleNamespace(
            configuration=Path("/unused"),
            library=Path("/unused"),
            native_pin=Path("/unused"),
            session_root=tmp_path / "synthetic-session",
            application_version="test",
        ),
    )
    monkeypatch.setattr(cli, "_configuration", lambda _: authority)
    monkeypatch.setattr(cli, "load_tdlib_native_pin_v1", lambda _: pin)
    monkeypatch.setattr(
        cli, "_secret", lambda name: SecretStr("123456" if name.endswith("API_ID") else "a" * 64)
    )
    monkeypatch.setattr(cli, "TDLibJsonBindingV1", Binding)
    clients = []
    real_client = cli.TDLibJsonClientV1

    def client(*args, **kwargs):
        result = real_client(*args, **kwargs)
        clients.append(result)
        return result

    monkeypatch.setattr(cli, "TDLibJsonClientV1", client)
    output = io.BytesIO()
    monkeypatch.setattr(
        cli.sys,
        "stdin",
        io.TextIOWrapper(
            io.BytesIO(
                b'{"protocol_version":1,"method":"authorization_state"}\n{"protocol_version":1,"method":"history_page","chat_id":-100103}\n'
            )
        ),
    )
    monkeypatch.setattr(cli.sys, "stdout", io.TextIOWrapper(output))
    result = cli.main()
    frames = [json.loads(line) for line in output.getvalue().splitlines()]
    assert result == 0, frames
    assert frames[0]["schema_version"] == "fyralis-telegram-tdlib-owner-handshake-v1"
    assert frames[1]["authorization"]["state"] == "ready"
    assert frames[2]["complete"] is True
    retained = [clients[0].poll_update_exact(timeout_seconds=0).raw for _ in WORK]
    assert retained == [item for item in clients[0]._binding.work]
    assert clients[0]._max_buffered_updates == 20
