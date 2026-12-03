"""A finite pursuit must not truncate a newly admitted contact to a few seconds."""

from datetime import UTC, datetime, timedelta
from subprocess import CompletedProcess
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from fyralis.foundation import PursuitDispatchDenied
from fyralis.providers.pursuit_dispatch import (
    PursuitDispatch,
    PursuitGatewayAllowance,
    pursuit_dispatch,
)
from fyralis.providers.qualified_transport import QualifiedPursuitTransport


def allowance(seconds, *, proof=lambda: None):
    now = datetime.now(UTC)
    reserved, settled, host = [], [], []
    scope = PursuitDispatch(
        "synthetic",
        lambda *a: reserved.append(a),
        lambda *a, **k: settled.append((a, k)),
        lambda: SimpleNamespace(deadline=now + timedelta(seconds=seconds)),
        False,
        proof,
    )

    def value():
        return PursuitGatewayAllowance(
            scope,
            model="synthetic",
            now=lambda: now,
            call_timeout=300,
            record_response=lambda *a: None,
            host_reserve=lambda raw: host.append(raw) or "host",
        )

    return value, reserved, settled, host


def test_short_remaining_window_denies_before_any_native_or_host_reservation():
    make, reserved, settled, host = allowance(13)
    with pytest.raises(PursuitDispatchDenied, match=r"contact|window|time") as denied:
        make()
    assert denied.value.reason == "deadline"
    assert reserved == settled == host == []


def test_contact_window_is_checked_again_after_proof_before_physical_reservation(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr("fyralis.providers.pursuit_dispatch.time.monotonic", lambda: clock[0])

    def proof():
        if clock[0] > 1000:
            clock[0] += 2

    make, reserved, settled, host = allowance(400, proof=proof)
    gateway = make()
    clock[0] = 1101
    with pytest.raises(PursuitDispatchDenied, match=r"contact|window|time") as denied:
        gateway.reserve("work_A", True, b"{}")
    assert denied.value.reason == "deadline"
    assert reserved == settled == host == []


def test_sufficient_window_still_reserves_and_settles_the_same_contact():
    make, reserved, settled, host = allowance(600)
    gateway = make()
    key = gateway.reserve("work_A", True, b"{}")
    gateway.finish(key, True, b'{"usage":{"input_tokens":3,"output_tokens":4}}', 200, None)
    assert reserved == [(key, "model")]
    assert len(host) == len(settled) == 1
    assert settled[0][1]["known"] is True


def test_qualified_runner_preserves_typed_denial_from_gateway_reservation(tmp_path, monkeypatch):
    now = datetime.now(UTC)
    auth = tmp_path / "synthetic-auth.json"
    auth.write_text("{}")
    receipts = tmp_path / "receipts"
    transport = QualifiedPursuitTransport(
        model="synthetic",
        require_proof=lambda: None,
        authorize_contact=lambda _: None,
        receipts=receipts,
        auth_source=auth,
    )

    def deny(*_):
        raise PursuitDispatchDenied("Contact window closed before dispatch", reason="deadline")

    def cli(args, *_args, **_kwargs):
        base = next(arg for arg in args if ".base_url=" in arg).split('"')[1]
        with pytest.raises(HTTPError) as response:
            urlopen(Request(base + "/responses", data=b'{"model":"synthetic"}'), timeout=2)
        assert response.value.code == 403
        return CompletedProcess(args, 1, "", "simulated CLI HTTP error")

    monkeypatch.setattr("fyralis.providers.codex_transport._run_process", cli)
    scope = PursuitDispatch(
        "synthetic",
        deny,
        lambda *_: pytest.fail("No contact to settle"),
        lambda: SimpleNamespace(deadline=now + timedelta(minutes=10)),
        False,
        lambda: None,
    )
    with pursuit_dispatch(scope), pytest.raises(PursuitDispatchDenied) as stopped:
        transport.runner("ask")(("synthetic-cli", "-"), "", tmp_path, 120)
    assert stopped.value.reason == "deadline"
    assert "pursuit_deadline" in next(receipts.glob("*/transport.json")).read_text()
