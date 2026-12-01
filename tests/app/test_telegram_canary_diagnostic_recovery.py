"""Disabled canary keeps safe diagnostics and retries the retained reviewed scope."""

import hashlib
import re
import sys
from pathlib import Path
from urllib.parse import urlencode

import pytest

from fyralis.app import source_onboarding_telegram_runtime as runtime
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_onboarding_telegram_managed import (
    compose_telegram_source_onboarding_runtime_v2,
)
from tests.app.test_source_onboarding_telegram_runtime import _history
from tests.app.test_telegram_app_credentials import FakePatch, guided_config, key_fingerprint
from tests.app.test_telegram_app_credentials import telegram_source_store as _telegram_source_store

telegram_source_store = _telegram_source_store
ORIGIN = "https://fyralis.example"


@pytest.mark.parametrize(
    "fault,expected",
    [
        ("owner", b"session_bootstrap/BUFFER_LIMIT"),
        ("page", b"canary_page/CANARY_REJECTED"),
        ("normalization", b"canary_normalization/CANARY_REJECTED"),
    ],
)
def test_retained_canary_diagnostic_has_exact_retry_and_native_correction(
    tmp_path, telegram_source_store, monkeypatch, fault, expected
):
    config = guided_config(tmp_path)
    patch = FakePatch(config)
    fault_file = tmp_path / "synthetic-canary-fault"
    fault_file.write_text(fault)
    history = tmp_path / "synthetic-history.json"
    history.write_bytes(_history())
    malformed = tmp_path / "synthetic-malformed.json"
    malformed.write_bytes(_history(malformed=True))
    script = tmp_path / "synthetic-canary-owner.py"
    fixtures = Path(__file__).resolve().parents[1] / "connectors/fixtures/telegram/contracts_v1"
    script.write_text("""import json,sys
from pathlib import Path
from fyralis.connectors.telegram.types import TelegramInstallationConfigV1
from fyralis.connectors.telegram.errors import (
 TelegramProcessRuntimeError,TelegramOwnerFailureCodeV1,TelegramOwnerPhaseV1,TelegramUpdateCategoryV1)
from fyralis.connectors.telegram.tdlib_owner import (
 serve_tdlib_owner_v1,write_owner_diagnostic_v2,TelegramTDLibOwnerHandshakeV1)
from fyralis.connectors.telegram.tdlib import load_tdlib_native_pin_v1
configuration=json.loads(Path(sys.argv[1]).read_text())
finalized="enabled" in configuration
fault=Path(sys.argv[2]).read_text() if Path(sys.argv[2]).exists() else None
if finalized and fault=="owner":
 write_owner_diagnostic_v2(sys.stdout.buffer,TelegramProcessRuntimeError("PRIVATE-NATIVE-CANARY",
  failure_code=TelegramOwnerFailureCodeV1.BUFFER_LIMIT,
  buffer_counts={TelegramUpdateCategoryV1.AUTH:2,TelegramUpdateCategoryV1.OTHER:18,TelegramUpdateCategoryV1.USER:1}),
  phase=TelegramOwnerPhaseV1.SESSION_BOOTSTRAP)
 raise SystemExit(1)
class Adapter:
 def exchange(self,request):
  method=json.loads(request)["method"]
  if method=="authorization_state":return (
   b'{"protocol_version":1,"method":"authorization_state",'
   b'"authorization":{"state":"ready"}}')
  if method=="account_identity":return json.dumps(
   json.loads((Path(sys.argv[5])/"account.json").read_text())).encode()
  if method=="dialog_page":return json.dumps(
   json.loads((Path(sys.argv[5])/"dialogs_page.json").read_text())).encode()
  assert method=="history_page" and finalized and not configuration["enabled"]
  if fault=="page":return b'{"private":"PRIVATE-PAGE-CANARY"}'
  return Path(sys.argv[4] if fault=="normalization" else sys.argv[3]).read_bytes()
pin=load_tdlib_native_pin_v1(Path(sys.argv[6]))
serve_tdlib_owner_v1(Adapter(),sys.stdin.buffer,sys.stdout.buffer,
 TelegramTDLibOwnerHandshakeV1(schema_version="fyralis-telegram-tdlib-owner-handshake-v1",
 protocol_version=1,runtime_kind="official_tdlib",tdlib_version=pin.expected_version,source_commit=pin.source_commit),max_request_bytes=8388608)
""")
    real_transport = runtime.TelegramOfficialOwnerProcessTransportV1
    owners = []

    def owner(command, **kwargs):
        path = command[command.index("--configuration") + 1]
        session = command[command.index("--session-root") + 1]
        owners.append(
            (
                path,
                session,
                hashlib.sha256(
                    kwargs["environment"]["FYRALIS_TELEGRAM_SESSION_KEY"].encode()
                ).hexdigest(),
            )
        )
        return real_transport(
            (
                sys.executable,
                str(script),
                path,
                str(fault_file),
                str(history),
                str(malformed),
                str(fixtures),
                str(config.native_pin_path),
            ),
            **kwargs,
        )

    monkeypatch.setattr(runtime, "TelegramOfficialOwnerProcessTransportV1", owner)

    def compose():
        return compose_telegram_source_onboarding_runtime_v2(
            config,
            tenant_id="tenant-acme",
            origin=ORIGIN,
            store=telegram_source_store,
            environment={"PYTHONPATH": str(Path(runtime.__file__).resolve().parents[2])},
            patch_secret=patch,
        )

    current = compose()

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
    refreshed = post("/refresh")
    assert refreshed.status == 303, re.findall(rb"Diagnostic: ([^<]+)", refreshed.body)
    assert (
        post(
            "/selection",
            dialog_id="-102",
            audience_principal_id="principal:team",
            telegram_terms_acknowledged="yes",
        ).status
        == 303
    )
    if fault == "owner":
        current.close()
        current = compose()
        before = len(owners)
        denied = post("/canary")
        assert denied.status == 400 and b"Verify retained scope" in denied.body
        assert b'action="/sources/telegram/setup/refresh"' in denied.body
        assert b"Retry canary" not in denied.body and len(owners) == before
        assert post("/refresh").status == 303
    prepared = config.prepared_installation_path.read_bytes()
    failure = post("/canary")
    assert failure.status == 400 and expected in failure.body
    assert (
        b'action="/sources/telegram/setup/canary"' in failure.body
        and b"Retry canary" in failure.body
    )
    for private in (
        b"PRIVATE",
        b'name="api_hash"',
        b'name="code"',
        b'name="phone_number"',
        b"/connect/qr",
    ):
        assert private not in failure.body
    assert (
        current.binding.current_lifecycle().snapshot.state is SourceConnectionStateV1.SCOPE_SELECTED
    )
    assert config.prepared_installation_path.read_bytes() == prepared
    fault_file.unlink()
    assert post("/canary").status == 303
    assert (
        current.binding.current_lifecycle().snapshot.state is SourceConnectionStateV1.CANARY_PASSED
    )
    assert current.binding.current_lifecycle().snapshot.canary_item_count == 2
    assert (
        config.prepared_installation_path.read_bytes() == prepared
        and not config.active_installation_path.exists()
    )
    assert key_fingerprint(patch.value) == key and all(item[2] == key for item in owners)
    current.close()


def test_canary_preserves_closed_owner_diagnostic_identity(tmp_path, monkeypatch):
    from fyralis.connectors.telegram.errors import (
        TelegramOwnerDiagnosticError,
        TelegramOwnerFailureCodeV1,
        TelegramOwnerPhaseV1,
    )
    from tests.app.test_source_onboarding_telegram_runtime import _config, _environment
    from tests.app.test_telegram_current import _installation

    config = _config(tmp_path)
    installation = _installation(config, 3).model_copy(update={"enabled": False})
    config.prepared_installation_path.write_text(installation.model_dump_json())
    config.prepared_installation_path.chmod(0o600)
    owner = runtime._TelegramOwner(config, _environment())
    diagnostic = TelegramOwnerDiagnosticError(
        phase=TelegramOwnerPhaseV1.SESSION_BOOTSTRAP,
        failure_code=TelegramOwnerFailureCodeV1.BUFFER_LIMIT,
    )

    def failure(_):
        raise diagnostic

    monkeypatch.setattr(owner, "_open", failure)
    with pytest.raises(TelegramOwnerDiagnosticError) as caught:
        owner.canary(installation, installation.limits.max_history_items_per_page)
    assert caught.value is diagnostic


@pytest.mark.parametrize("fault", ["missing", "corrupt", "bound"])
def test_canary_configuration_failure_has_fixed_stage_before_any_native_request(
    tmp_path, monkeypatch, fault
):
    from fyralis.connectors.telegram.errors import (
        TelegramOwnerDiagnosticError,
        TelegramOwnerPhaseV1,
    )
    from tests.app.test_source_onboarding_telegram_runtime import _config, _environment
    from tests.app.test_telegram_current import _installation

    config = _config(tmp_path)
    installation = _installation(config, 3).model_copy(update={"enabled": False})
    if fault != "missing":
        config.prepared_installation_path.write_text(
            "PRIVATE-INVALID-CANARY" if fault == "corrupt" else installation.model_dump_json()
        )
        config.prepared_installation_path.chmod(0o600)
    owner = runtime._TelegramOwner(config, _environment())
    monkeypatch.setattr(
        owner, "_open", lambda _: pytest.fail("configuration rejection contacted SDK")
    )
    limit = installation.limits.max_history_items_per_page - (1 if fault == "bound" else 0)
    with pytest.raises(TelegramOwnerDiagnosticError) as caught:
        owner.canary(installation, limit)
    assert caught.value.phase is TelegramOwnerPhaseV1.CANARY_CONFIGURATION
    assert "PRIVATE" not in str(caught.value)


def test_canary_diagnostic_does_not_reclassify_unauthorized_or_active_controls(tmp_path):
    from fyralis.app.source_onboarding_telegram_http import TelegramSourceOnboardingHttpApp
    from tests.app.test_source_onboarding_telegram_http import _application, _login, _post

    app, bridge, _ = _application(tmp_path)
    cookie = _login(app)
    assert _post(app, cookie, "/refresh") == 303
    assert (
        _post(
            app,
            cookie,
            "/selection",
            {
                "dialog_id": [item.chat_id for item in bridge.snapshot.selected_dialogs],
                "audience_principal_id": "principal:team",
                "telegram_terms_acknowledged": "yes",
            },
        )
        == 303
    )
    guarded = TelegramSourceOnboardingHttpApp(
        bridge, installation_generation=3, origin=ORIGIN, require_generation=True
    )

    def post(path="/canary", generation="3", csrf="csrf", origin=ORIGIN):
        return guarded.handle(
            "POST",
            path,
            {"origin": origin, "content-type": "application/x-www-form-urlencoded"},
            urlencode({"csrf_token": csrf, "installation_generation": generation}).encode(),
            csrf_token="csrf",
        )

    for arguments, status in (
        ({"csrf": "wrong"}, 403),
        ({"origin": "https://evil.invalid"}, 403),
        ({"generation": "2"}, 400),
    ):
        rejected = post(**arguments)
        assert (
            rejected.status == status
            and b"Retry canary" not in rejected.body
            and b"canary_state" not in rejected.body
        )
        assert bridge.lifecycle_snapshot.state is SourceConnectionStateV1.SCOPE_SELECTED
    for path in ("/canary", "/ready", "/activate"):
        assert post(path).status == 303
    rejected = post()
    assert rejected.status == 400 and b"canary_state/CANARY_REJECTED" in rejected.body
    assert (
        b"Retry canary" not in rejected.body
        and bridge.lifecycle_snapshot.state is SourceConnectionStateV1.ACTIVE
    )
