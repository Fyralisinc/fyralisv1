"""Native sockets for the remaining ingestion listener admission owners."""

import socket
import time
from http.client import HTTPConnection, HTTPResponse
from threading import Thread
from types import SimpleNamespace

import pytest

from fyralis.app import bounded_ingestion_http
from fyralis.app.github_code_health import start_github_code_health
from fyralis.app.telegram_onboarding_http import build_telegram_onboarding_server
from fyralis.app.trial_onboarding_http import build_trial_onboarding_server


def _server(listener, callback):
    if listener == "health":
        return start_github_code_health(
            callback, alive=lambda: True, address=("127.0.0.1", 0)
        ), None

    class Application:
        def handle(self, *args):
            callback()
            return SimpleNamespace(status=200, headers={}, body=b"ok\n")

    if listener == "operator":
        from fyralis.app.source_onboarding_admin_http import build_source_onboarding_admin_server

        server = build_source_onboarding_admin_server(Application())
    elif listener == "broker":
        from fyralis.app.jira_byoc_http import jira_broker_http_server

        class Broker:
            def handle(self, *args):
                callback()
                return 200, {}, b"ok\n"

        server = jira_broker_http_server(Broker(), ("127.0.0.1", 0))
    elif listener == "webhook":
        from fyralis.app.webhook_ingress import (
            WebhookIngressResponseV1,
            WebhookIngressV1,
            WebhookRouteBindingV1,
            build_webhook_ingress_server_v1,
        )

        def route(request):
            callback()
            return WebhookIngressResponseV1(status=200, headers={}, body=b"ok\n")

        server = build_webhook_ingress_server_v1(
            WebhookIngressV1((WebhookRouteBindingV1("/ready", route),))
        )
    elif listener == "trial":
        server = build_trial_onboarding_server(Application())
    else:
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            port = reservation.getsockname()[1]
        server = build_telegram_onboarding_server(Application(), host="127.0.0.1", port=port)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


@pytest.mark.parametrize(
    "listener,stage",
    [
        ("operator", "header"),
        ("broker", "header"),
        ("webhook", "header"),
        ("health", "header"),
        ("trial", "header"),
        ("trial", "body"),
        ("telegram", "header"),
        ("telegram", "body"),
    ],
)
def test_remaining_listener_caps_trickled_input_and_corrects(monkeypatch, listener, stage):
    monkeypatch.setattr(bounded_ingestion_http, "_MAX_CONNECTIONS", 1)
    monkeypatch.setattr(bounded_ingestion_http, "_ADMISSION_SECONDS", 0.4)
    calls = []
    server, thread = _server(listener, lambda: calls.append(True) or True)
    prefix = (
        (
            b"POST /ready HTTP/1.0\r\nContent-Length: 0\r\nX-Delay: "
            if listener == "webhook"
            else b"GET /ready HTTP/1.0\r\nX-Delay: "
        )
        if stage == "header"
        else b"POST /action HTTP/1.0\r\nContent-Length: 4096\r\n\r\nx"
    )
    try:
        with socket.create_connection(server.server_address, timeout=2) as stalled:
            stalled.sendall(prefix)
            # Let the first accepted connection enter admission before the excess client.
            time.sleep(0.05)
            with socket.create_connection(server.server_address, timeout=0.2) as excess:
                assert excess.recv(1) == b""
            started = time.monotonic()
            for _ in range(20):
                try:
                    stalled.sendall(b"x")
                except OSError:
                    break
                time.sleep(0.05)
            assert stalled.recv(4096) == b""
            assert time.monotonic() - started < 1.5
        assert not calls
        corrected = HTTPConnection(*server.server_address, timeout=2)
        try:
            # The expired connection must relinquish its slot for a complete request.
            limit = time.monotonic() + 1
            while server._slots._value != 1 and time.monotonic() < limit:
                time.sleep(0.005)
            corrected.request("POST" if listener == "webhook" else "GET", "/ready", b"")
            response = corrected.getresponse()
            assert response.status == 200
            assert response.read() == (b"ready\n" if listener == "health" else b"ok\n")
            assert calls == [True]
        finally:
            corrected.close()
    finally:
        server.shutdown()
        server.server_close()
        if thread:
            thread.join(timeout=2)


@pytest.mark.parametrize(
    "listener", ["operator", "broker", "webhook", "health", "trial", "telegram"]
)
def test_remaining_listener_keeps_complete_operation_budget(monkeypatch, listener):
    monkeypatch.setattr(bounded_ingestion_http, "_ADMISSION_SECONDS", 0.05)
    calls = []

    def callback():
        time.sleep(0.15)
        calls.append(True)
        return True

    server, thread = _server(listener, callback)
    client = HTTPConnection(*server.server_address, timeout=2)
    try:
        client.request("POST" if listener == "webhook" else "GET", "/ready", b"")
        response = client.getresponse()
        assert response.status == 200
        response.read()
        assert calls == [True]
    finally:
        client.close()
        server.shutdown()
        server.server_close()
        if thread:
            thread.join(timeout=2)


@pytest.mark.parametrize(
    "listener", ["operator", "broker", "webhook", "health", "trial", "telegram"]
)
@pytest.mark.parametrize("last_header_ending", [b"", b"\r\n"])
def test_native_header_eof_cannot_dispatch_and_complete_correction_succeeds(
    listener, last_header_ending
):
    calls = []
    server, thread = _server(listener, lambda: calls.append(True) or True)
    method = "POST" if listener == "webhook" else "GET"
    try:
        with socket.create_connection(server.server_address, timeout=2) as partial:
            partial.sendall(
                f"{method} /ready HTTP/1.0\r\nContent-Length: 0\r\nX-Case: original".encode()
                + last_header_ending
            )
            partial.shutdown(socket.SHUT_WR)
            response = HTTPResponse(partial)
            response.begin()
            assert response.status == 400
            assert b"resend the complete request" in response.read()
        assert not calls
        client = HTTPConnection(*server.server_address, timeout=2)
        try:
            client.request(method, "/ready", b"", {"X-Case": "original"})
            response = client.getresponse()
            assert response.status == 200
            assert response.read() == (b"ready\n" if listener == "health" else b"ok\n")
            assert calls == [True]
        finally:
            client.close()
    finally:
        server.shutdown()
        server.server_close()
        if thread:
            thread.join(timeout=2)
