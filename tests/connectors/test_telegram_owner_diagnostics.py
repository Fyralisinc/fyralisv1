"""Closed safe owner failures, never private exception/native/auth text."""

import json

from fyralis.connectors.telegram.tdlib_owner import owner_process_bytes_v1
from tests.connectors.test_telegram_tdlib_owner import _handshake


def test_owner_failure_is_a_closed_diagnostic_without_exception_or_submitted_text():
    class Failing:
        def exchange(self, request):
            raise ValueError("PRIVATE-NATIVE-ERROR-CANARY")

    result = owner_process_bytes_v1(
        Failing(),
        b'{"protocol_version":1,"method":"submit_authentication_code",'
        b'"authentication_code":"PRIVATE-CODE-CANARY"}\n',
        _handshake(),
        max_request_bytes=1024,
    )
    frame = json.loads(result.splitlines()[-1])
    assert frame["schema_version"] == "fyralis-telegram-owner-error-v2"
    assert frame["phase"] == "submit_authentication_code"
    assert frame["failure_code"] == "INTERNAL"
    assert b"PRIVATE" not in result


def test_startup_cli_emits_only_fixed_configuration_diagnostic(monkeypatch, capsys):
    from fyralis.connectors.telegram import tdlib_owner_cli

    def invalid_arguments():
        raise ValueError("PRIVATE-CONFIGURATION-PHONE-SESSION-CANARY")

    monkeypatch.setattr(tdlib_owner_cli, "_arguments", invalid_arguments)
    assert tdlib_owner_cli.main() == 1
    captured = capsys.readouterr()
    value = json.loads(captured.out)
    assert value["phase"] == "configuration" and value["failure_code"] == "INTERNAL"
    assert "PRIVATE" not in captured.out + captured.err


def test_actual_parent_recognizes_safe_failure_before_handshake_and_after_request(tmp_path):
    import sys
    from pathlib import Path

    import pytest

    from fyralis.connectors.telegram.errors import TelegramOwnerDiagnosticError
    from fyralis.connectors.telegram.official_owner_transport import (
        TelegramOfficialOwnerProcessTransportV1,
    )

    for startup in (True, False):
        path = tmp_path / ("startup.py" if startup else "request.py")
        path.write_text(
            """import sys
from fyralis.connectors.telegram.errors import (
 TelegramOwnerPhaseV1,TelegramOwnerFailureCodeV1,TelegramProcessRuntimeError)
from fyralis.connectors.telegram.tdlib_owner import (
 write_owner_diagnostic_v2,serve_tdlib_owner_v1,TelegramTDLibOwnerHandshakeV1)
error=TelegramProcessRuntimeError("PRIVATE-NATIVE-PHONE-CODE-CANARY",failure_code=TelegramOwnerFailureCodeV1.BUFFER_LIMIT,native_error_code=429)
"""
            + (
                """write_owner_diagnostic_v2(sys.stdout.buffer,error,phase=TelegramOwnerPhaseV1.SESSION_BOOTSTRAP)
"""
                if startup
                else """class Adapter:
 def exchange(self,request):
  raise error
serve_tdlib_owner_v1(Adapter(),sys.stdin.buffer,sys.stdout.buffer,TelegramTDLibOwnerHandshakeV1(schema_version="fyralis-telegram-tdlib-owner-handshake-v1",protocol_version=1,runtime_kind="official_tdlib",tdlib_version="1.8.69",source_commit="4c6377aa7386c39217878a9a56d581922ad37ca4"),max_request_bytes=1024)
"""
            )
        )
        kwargs = dict(
            expected_source_commit="4c6377aa7386c39217878a9a56d581922ad37ca4",
            expected_tdlib_version="1.8.69",
            environment={"PYTHONPATH": str(Path(__file__).resolve().parents[2] / "src")},
            startup_timeout_milliseconds=2000,
            exchange_timeout_milliseconds=2000,
            max_response_bytes=1024,
        )
        with pytest.raises(TelegramOwnerDiagnosticError) as caught:
            transport = TelegramOfficialOwnerProcessTransportV1(
                (sys.executable, str(path)), **kwargs
            )
            try:
                transport.exchange(
                    b'{"protocol_version":1,"method":"submit_authentication_code","authentication_code":"PRIVATE-SUBMITTED-CANARY"}'
                )
            finally:
                transport.close()
        assert caught.value.failure_code.value == "BUFFER_LIMIT"
        assert caught.value.native_error_code == 429
        assert caught.value.phase.value == (
            "session_bootstrap" if startup else "submit_authentication_code"
        )
        assert "PRIVATE" not in str(caught.value) + repr(caught.value)


def test_native_error_numeric_code_is_preserved_without_native_message():
    import pytest

    from fyralis.connectors.telegram.errors import TelegramOwnerFailureCodeV1
    from fyralis.connectors.telegram.tdlib_adapter import (
        TelegramTDLibAdapterError,
        TelegramTDLibProcessAdapterV1,
    )
    from tests.connectors.test_telegram_contracts import _authority
    from tests.connectors.test_telegram_tdlib_adapter import ScriptedTDLib, _exact

    native = ScriptedTDLib(
        _exact({"@type": "error", "code": 400, "message": "PRIVATE-NATIVE-ERROR-CANARY"})
    )
    with pytest.raises(TelegramTDLibAdapterError) as caught:
        TelegramTDLibProcessAdapterV1(native, _authority()).exchange(
            b'{"protocol_version":1,"method":"submit_authentication_code","authentication_code":"PRIVATE-CODE-CANARY"}'
        )
    assert caught.value.failure_code is TelegramOwnerFailureCodeV1.NATIVE_REJECTED
    assert caught.value.native_error_code == 400
    assert "PRIVATE" not in str(caught.value)


def test_buffer_limit_has_explicit_code_without_changing_content_bound():
    import pytest

    from fyralis.connectors.telegram.errors import TelegramOwnerFailureCodeV1
    from fyralis.connectors.telegram.tdlib import TDLibJsonClientV1, TelegramTDLibRuntimeError

    class Binding:
        def create_client_id(self):
            return 17

        def send(self, client, raw):
            pass

        def receive(self, timeout):
            return b'{"@client_id":17,"@type":"updateNewMessage","message":"PRIVATE-BODY-CANARY"}'

    client = TDLibJsonClientV1(Binding(), max_response_bytes=1024, max_buffered_updates=20)
    with pytest.raises(TelegramTDLibRuntimeError) as caught:
        client.request(
            {"@type": "checkAuthenticationCode", "code": "PRIVATE-CODE-CANARY"}, timeout_seconds=1
        )
    assert caught.value.failure_code is TelegramOwnerFailureCodeV1.BUFFER_LIMIT
    assert len(client._updates) == 20


def test_diagnostic_contract_rejects_unknown_phase_code_native_bounds_and_private_fields():
    import pytest
    from pydantic import ValidationError

    from fyralis.connectors.telegram.tdlib_owner import TelegramTDLibOwnerDiagnosticV2

    value = dict(
        schema_version="fyralis-telegram-owner-error-v2",
        protocol_version=1,
        phase="session_bootstrap",
        failure_code="BUFFER_LIMIT",
        native_error_code=None,
    )
    for change in (
        {"phase": "PRIVATE-PHASE"},
        {"failure_code": "PRIVATE-CODE"},
        {"native_error_code": True},
        {"native_error_code": 1000},
        {"message": "PRIVATE-NATIVE-MESSAGE"},
    ):
        with pytest.raises(ValidationError):
            TelegramTDLibOwnerDiagnosticV2.model_validate_json(
                json.dumps(value | change), strict=True
            )


def test_v2_buffer_histogram_is_closed_bounded_and_never_carries_native_names_or_body():
    import io

    import pytest
    from pydantic import ValidationError

    from fyralis.connectors.telegram.errors import (
        TelegramOwnerFailureCodeV1,
        TelegramOwnerPhaseV1,
        TelegramProcessRuntimeError,
        TelegramUpdateCategoryV1,
    )
    from fyralis.connectors.telegram.tdlib_owner import (
        TelegramTDLibOwnerDiagnosticV2,
        write_owner_diagnostic_v2,
    )

    value = dict(
        schema_version="fyralis-telegram-owner-error-v2",
        protocol_version=1,
        phase="session_bootstrap",
        failure_code="BUFFER_LIMIT",
        native_error_code=None,
        buffer_counts={"USER": 10, "OTHER": 11},
    )
    frame = TelegramTDLibOwnerDiagnosticV2.model_validate_json(json.dumps(value), strict=True)
    assert sum(frame.buffer_counts.values()) == 21
    for change in (
        {"buffer_counts": {"PRIVATE-NATIVE-TYPE": 21}},
        {"buffer_counts": {"USER": True}},
        {"buffer_counts": {"OTHER": 0}},
        {"buffer_counts": {"OTHER": 100002}},
        {"buffer_counts": {"USER": 100000, "OTHER": 2}},
        {"failure_code": "INTERNAL"},
    ):
        with pytest.raises(ValidationError):
            TelegramTDLibOwnerDiagnosticV2.model_validate_json(
                json.dumps(value | change), strict=True
            )
    output = io.BytesIO()
    write_owner_diagnostic_v2(
        output,
        TelegramProcessRuntimeError(
            "PRIVATE-EXCEPTION-BODY-CANARY",
            failure_code=TelegramOwnerFailureCodeV1.BUFFER_LIMIT,
            buffer_counts={category: 7000 for category in TelegramUpdateCategoryV1},
        ),
        phase=TelegramOwnerPhaseV1.SESSION_BOOTSTRAP,
    )
    assert len(output.getvalue()) <= 1024 and b"PRIVATE" not in output.getvalue()
    assert b"updateUser" not in output.getvalue()
