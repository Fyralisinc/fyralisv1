"""Real owner framing/parent transport into managed UI, with synthetic native state only."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path
from urllib.parse import urlencode

from fyralis.app import source_onboarding_telegram_runtime as runtime
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_onboarding_telegram_managed import (
    compose_telegram_source_onboarding_runtime_v2,
)
from tests.app.test_telegram_app_credentials import FakePatch, guided_config, key_fingerprint
from tests.app.test_telegram_app_credentials import telegram_source_store as _telegram_source_store

telegram_source_store = _telegram_source_store
ORIGIN = "https://fyralis.example"


def test_code_failure_serve_parent_ui_then_preserved_session_refresh_verifies_account_dialogs(
    tmp_path, telegram_source_store, monkeypatch
):
    config = guided_config(tmp_path)
    patch = FakePatch(config)
    marker = tmp_path / "synthetic-native-state"
    script = tmp_path / "synthetic-native-owner.py"
    script.write_text("""import json,sys
from pathlib import Path
from fyralis.app.telegram_onboarding_runtime import _load_authority
from fyralis.connectors.telegram.errors import TelegramOwnerFailureCodeV1,TelegramUpdateCategoryV1
from fyralis.connectors.telegram.tdlib import (
 TDLibExactResponseV1,TelegramTDLibRuntimeError,load_tdlib_native_pin_v1,TDLibJsonClientV1)
from fyralis.connectors.telegram.tdlib_session import (
 bootstrap_tdlib_session_v1,TDLibSessionBootstrapConfigV1,prepare_tdlib_session_root_v1)
from pydantic import SecretStr
from fyralis.connectors.telegram.tdlib_adapter import TelegramTDLibProcessAdapterV1
from fyralis.connectors.telegram.tdlib_owner import (
 serve_tdlib_owner_v1,TelegramTDLibOwnerHandshakeV1)
marker=Path(sys.argv[2])
def exact(value):return TDLibExactResponseV1(value=value,raw=json.dumps(value).encode())
class Native:
 def request_exact(self,payload,*,timeout_seconds):
  kind=payload["@type"]
  state=marker.read_text() if marker.exists() else "phone"
  if kind=="checkAuthenticationCode":
   marker.write_text("ready")
   marker.chmod(0o600)
   raise TelegramTDLibRuntimeError("PRIVATE-NATIVE-PHONE-PASSWORD-BODY-CANARY",
    failure_code=TelegramOwnerFailureCodeV1.BUFFER_LIMIT,
    buffer_counts={TelegramUpdateCategoryV1.USER:21})
  if kind=="setAuthenticationPhoneNumber":
   marker.write_text("code")
   marker.chmod(0o600)
   return exact({"@type":"ok"})
  if kind=="getAuthorizationState":
   if state=="ready":return exact({"@type":"authorizationStateReady"})
   if state=="phone":return exact({"@type":"authorizationStateWaitPhoneNumber"})
   return exact({"@type":"authorizationStateWaitCode","code_info":{
    "type":{"@type":"authenticationCodeTypeTelegramMessage"},"timeout":30}})
  if kind in {"getMe","getUser"}:return exact({"@type":"user","id":900000001,
   "first_name":"Synthetic","last_name":"Owner","type":{"@type":"userTypeRegular"}})
  if kind=="loadChats":return exact({"@type":"ok"})
  if kind=="getChats":return exact({"@type":"chats","chat_ids":[-102],"total_count":1})
  if kind=="getChat":return exact({"@type":"chat","id":-102,"title":"Synthetic saved messages",
   "type":{"@type":"chatTypePrivate","user_id":900000001}})
  raise AssertionError("Unexpected synthetic method")
 def poll_update_exact(self,*,timeout_seconds):return None
pin=load_tdlib_native_pin_v1(Path(sys.argv[3]))
class Binding:
 def __init__(self):self.responses=[];self.burst=True
 def create_client_id(self):return 17
 def send(self,client,raw):
  request=json.loads(raw)
  if self.burst and request["@type"]=="loadChats":
   self.responses.extend(json.dumps({"@client_id":17,
    "@type":kind}).encode() for _ in range(30) for kind in (
     "updateUser","updateChatLastMessage","updateChatPosition","updateUnknownFuture"))
   self.burst=False
  response=Native().request_exact(request,timeout_seconds=10).value
  response.update({"@client_id":17,"@extra":request["@extra"]})
  self.responses.append(json.dumps(response).encode())
 def receive(self,timeout):return self.responses.pop(0) if self.responses else None
client=TDLibJsonClientV1(Binding(),max_response_bytes=8388608,
 max_buffered_updates=20,discard_non_work_updates=True,inventory_only=True)
bootstrap_tdlib_session_v1(client,TDLibSessionBootstrapConfigV1(api_id=123456,
 api_hash=SecretStr("a"*32),database_encryption_key=SecretStr("b"*64),
 application_version="synthetic-preserved-session"),
 prepare_tdlib_session_root_v1(marker.parent/"synthetic-tdlib-root"))
serve_tdlib_owner_v1(TelegramTDLibProcessAdapterV1(client,_load_authority(Path(sys.argv[1]))),sys.stdin.buffer,sys.stdout.buffer,TelegramTDLibOwnerHandshakeV1(schema_version="fyralis-telegram-tdlib-owner-handshake-v1",protocol_version=1,runtime_kind="official_tdlib",tdlib_version=pin.expected_version,source_commit=pin.source_commit),max_request_bytes=8388608)
""")
    real_transport = runtime.TelegramOfficialOwnerProcessTransportV1
    owners = []

    def owner(command, **kwargs):
        authority = command[command.index("--configuration") + 1]
        session = command[command.index("--session-root") + 1]
        owners.append(
            (
                authority,
                session,
                hashlib.sha256(
                    kwargs["environment"]["FYRALIS_TELEGRAM_SESSION_KEY"].encode()
                ).hexdigest(),
            )
        )
        return real_transport(
            (sys.executable, str(script), authority, str(marker), str(config.native_pin_path)),
            **kwargs,
        )

    monkeypatch.setattr(runtime, "TelegramOfficialOwnerProcessTransportV1", owner)
    current = compose_telegram_source_onboarding_runtime_v2(
        config,
        tenant_id="tenant-acme",
        origin=ORIGIN,
        store=telegram_source_store,
        environment={"PYTHONPATH": str(Path(__file__).resolve().parents[2] / "src")},
        patch_secret=patch,
    )

    def post(path, **fields):
        return current.mounted_app.handle(
            "POST",
            path,
            {"origin": ORIGIN, "content-type": "application/x-www-form-urlencoded"},
            urlencode({"csrf_token": "csrf", "installation_generation": "3"} | fields).encode(),
            csrf_token="csrf",
        )

    assert post("/app/save", api_id="12345", api_hash="a" * 32).status == 303
    key = key_fingerprint(patch.value)
    patch.mount()
    assert post("/app/confirm").status == 303
    assert post("/connect/phone", phone_number="+15555550123").status == 303
    failure = post("/auth/code", code="PRIVATE-SUBMITTED-CODE-CANARY")
    assert failure.status == 400
    assert b"submit_authentication_code/BUFFER_LIMIT" in failure.body
    assert b"USER=21" in failure.body
    assert (
        b"Check connection" in failure.body and b"/sources/telegram/setup/refresh" in failure.body
    )
    for private in (
        b"PRIVATE",
        b'name="api_hash"',
        b'name="code"',
        b'name="phone_number"',
        b"/connect/qr",
        b"/connect/cancel-qr",
    ):
        assert private not in failure.body
    assert post("/refresh").status == 303
    page = current.mounted_app.handle("GET", "/", {}, b"", csrf_token="csrf")
    assert b"Choose Telegram chats" in page.body and b"Synthetic saved messages" in page.body
    assert (
        current.binding.current_lifecycle().snapshot.state
        is SourceConnectionStateV1.AUTHORITY_VERIFIED
    )
    assert len(owners) == 2 and owners[0] == owners[1] and owners[0][2] == key
    assert key_fingerprint(patch.value) == key
    assert not config.active_installation_path.exists()
    current.close()
