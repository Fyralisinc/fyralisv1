"""Real local TLS/WebSocket boundary; never connects or IDENTIFYs to Discord."""

from __future__ import annotations

import logging
import ssl
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from threading import Event, Thread
from types import SimpleNamespace

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from websockets.sync.client import connect
from websockets.sync.server import serve

from fyralis.app.discord_gateway_transport import (
    DiscordGatewayTransportClosed,
    DiscordGatewayTransportError,
    DiscordGatewayTransportUnavailable,
    dial_discord_gateway_v1,
)

URL = "wss://gateway.discord.gg/?v=10&encoding=json"


@pytest.fixture
def tls(tmp_path):
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    now = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=1))
        .not_valid_after(now + timedelta(hours=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost")]), critical=False)
        .sign(key, hashes.SHA256())
    )
    cert_path, key_path = tmp_path / "cert.pem", tmp_path / "key.pem"
    cert_bytes = cert.public_bytes(serialization.Encoding.PEM)
    cert_path.write_bytes(cert_bytes)
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(cert_path, key_path)
    client = ssl.create_default_context(cadata=cert_bytes.decode())
    return server, client


@contextmanager
def local_server(tls, handler, **kwargs):
    logger = logging.Logger("test.discord.gateway.private")
    logger.disabled = True
    with serve(handler, "127.0.0.1", 0, ssl=tls[0], logger=logger, **kwargs) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"wss://localhost:{server.socket.getsockname()[1]}/"
        finally:
            server.shutdown()
            thread.join(timeout=2)
            assert not thread.is_alive()


def local_dialer(address, tls, seen):
    def dial(url, **kwargs):
        seen.append((url, kwargs.copy()))
        assert kwargs["ssl"].check_hostname
        assert kwargs["ssl"].verify_mode == ssl.CERT_REQUIRED
        # Only the injected test port maps the validated provider URL to our local CA.
        kwargs["ssl"] = tls[1]
        return connect(address, **kwargs)

    return dial


@pytest.mark.parametrize(
    "url",
    [
        "ws://gateway.discord.gg/",
        "wss://discord.gg/",
        "wss://gateway.discord.gg.evil.test/",
        "wss://token@gateway.discord.gg/",
        "wss://gateway.discord.gg:444/",
        "wss://gateway.discord.gg/path",
        "wss://gateway.discord.gg/#token",
        "wss://gateway.discord.gg/?token=secret",
        "wss://gateway.discord.gg/?v=9&encoding=json",
        "wss://gateway.discord.gg/?v=10&encoding=json&compress=zlib-stream",
    ],
)
def test_gateway_url_rejected_before_any_network_dial(url):
    def forbidden(*args, **kwargs):
        pytest.fail("invalid URL reached dialer")

    with pytest.raises(DiscordGatewayTransportError, match="official secure"):
        dial_discord_gateway_v1(url, timeout_seconds=1, maximum_frame_bytes=100, dialer=forbidden)


def test_native_tls_text_send_fragment_receive_timeout_close_and_private_logging(tls, caplog):
    received, seen = [], []
    release = Event()

    def handler(ws):
        ws.send([b'{"op":', b'10,"d":{}}'], text=True)
        received.append(ws.recv(timeout=2))
        release.wait(2)
        ws.close(code=4014, reason="synthetic-token-and-provider-body")

    with local_server(tls, handler) as address, caplog.at_level(logging.DEBUG):
        transport = dial_discord_gateway_v1(
            URL,
            timeout_seconds=1,
            maximum_frame_bytes=128,
            dialer=local_dialer(address, tls, seen),
        )
        assert transport.recv(1) == b'{"op":10,"d":{}}'
        assert transport.recv(0.01) is None
        transport.send(b'{"op":1,"d":null}')
        release.set()
        with pytest.raises(DiscordGatewayTransportClosed) as caught:
            transport.recv(1)
        assert caught.value.close_code == 4014
        assert "synthetic" not in str(caught.value)
        transport.close(1000)
    assert received == ['{"op":1,"d":null}']  # UTF-8 bytes sent as WS TEXT, not binary.
    assert seen[0][0] == URL
    options = seen[0][1]
    assert options["proxy"] is None and options["compression"] is None
    assert options["max_queue"] == 1 and options["max_size"] == 128
    assert options["ping_interval"] is None  # Core owns Discord heartbeat/ACK timing.
    assert options["logger"].disabled and not options["logger"].propagate
    assert "synthetic-token" not in caplog.text
    assert '{"op":1' not in caplog.text


def test_native_oversize_fragmented_payload_fails_closed(tls):
    def handler(ws):
        ws.send([b"x" * 64, b"x" * 64])

    with local_server(tls, handler) as address:
        transport = dial_discord_gateway_v1(
            URL,
            timeout_seconds=1,
            maximum_frame_bytes=100,
            dialer=local_dialer(address, tls, []),
        )
        with pytest.raises(DiscordGatewayTransportError, match="wire policy"):
            transport.recv(1)
        transport.close(1000)


def test_native_redirect_is_rejected_before_following_any_target(tls):
    target_hits = []

    def target(ws):
        target_hits.append(True)

    with local_server(tls, target) as target_address:

        def redirect(connection, request):
            response = connection.respond(302, "synthetic-provider-body")
            response.headers["Location"] = target_address
            return response

        with (
            local_server(tls, target, process_request=redirect) as address,
            pytest.raises(DiscordGatewayTransportError, match="redirects"),
        ):
            dial_discord_gateway_v1(
                URL,
                timeout_seconds=1,
                maximum_frame_bytes=100,
                dialer=local_dialer(address, tls, []),
            )
        assert target_hits == []


def test_native_untrusted_certificate_is_terminal_and_safe(tls):
    with local_server(tls, lambda ws: None) as address:

        def dial(url, **kwargs):
            return connect(address, **kwargs)  # Production CA context cannot trust test CA.

        with pytest.raises(DiscordGatewayTransportError, match="TLS verification") as caught:
            dial_discord_gateway_v1(URL, timeout_seconds=1, maximum_frame_bytes=100, dialer=dial)
        assert "localhost" not in str(caught.value)


def test_io_failure_payload_rejection_and_send_deadline_do_not_expose_secrets():
    def unavailable(*args, **kwargs):
        raise OSError("synthetic-token proxy://password@private")

    with pytest.raises(DiscordGatewayTransportUnavailable) as caught:
        dial_discord_gateway_v1(URL, timeout_seconds=1, maximum_frame_bytes=100, dialer=unavailable)
    assert "synthetic" not in str(caught.value) and "password" not in str(caught.value)

    aborted = Event()

    def blocked_send(*args, **kwargs):
        assert aborted.wait(1), "send did not get interrupted by its transport deadline"
        raise OSError("synthetic-token")

    connection = SimpleNamespace(
        send=blocked_send,
        socket=SimpleNamespace(shutdown=lambda how: aborted.set()),
        close_socket=lambda: None,
    )
    transport = dial_discord_gateway_v1(
        URL,
        timeout_seconds=0.01,
        maximum_frame_bytes=100,
        dialer=lambda *a, **k: connection,
    )
    for payload in (b"", b"x" * 4097, b"\xff"):
        with pytest.raises(DiscordGatewayTransportError):
            transport.send(payload)
    assert not aborted.is_set()
    with pytest.raises(DiscordGatewayTransportUnavailable):
        transport.send(b'{"op":1}')
    assert aborted.is_set()


@pytest.mark.parametrize(
    "status,error",
    [
        (401, DiscordGatewayTransportError),
        (403, DiscordGatewayTransportError),
        (429, DiscordGatewayTransportUnavailable),
        (503, DiscordGatewayTransportUnavailable),
    ],
)
def test_native_handshake_status_classification_is_body_private(tls, status, error):
    def reject(connection, request):
        return connection.respond(status, "synthetic-private-provider-body")

    with (
        local_server(tls, lambda ws: None, process_request=reject) as address,
        pytest.raises(error) as caught,
    ):
        dial_discord_gateway_v1(
            URL,
            timeout_seconds=1,
            maximum_frame_bytes=100,
            dialer=local_dialer(address, tls, []),
        )
    assert "synthetic" not in str(caught.value)


def test_native_interrupt_unblocks_recv_without_graceful_close_or_timer(tls):
    import time
    from threading import Timer
    from threading import enumerate as threads

    from websockets.exceptions import ConnectionClosed
    from websockets.sync.server import ServerConnection

    close_replies = []
    peer_closed = Event()
    peer_codes = []

    class WithholdCloseReply(ServerConnection):
        def send_data(self):
            if self.protocol.state.name == "CLOSING":
                close_replies.append(True)
                return
            super().send_data()

    def handler(ws):
        try:
            ws.recv(timeout=2)
        except ConnectionClosed as error:
            peer_codes.append(None if error.rcvd is None else error.rcvd.code)
            peer_closed.set()

    with local_server(
        tls, handler, create_connection=WithholdCloseReply, close_timeout=0.2
    ) as address:
        # Establish that this peer really withholds the graceful close reply.
        graceful = dial_discord_gateway_v1(
            URL,
            timeout_seconds=0.2,
            maximum_frame_bytes=100,
            dialer=local_dialer(address, tls, []),
        )
        graceful.close(4000)
        assert close_replies and peer_closed.wait(1)
        assert peer_codes == [4000]
        peer_closed.clear()
        close_replies.clear()

        transport = dial_discord_gateway_v1(
            URL,
            timeout_seconds=1,
            maximum_frame_bytes=100,
            dialer=local_dialer(address, tls, []),
        )
        received = []
        entered = Event()

        def read():
            entered.set()
            try:
                received.append(transport.recv(1))
            except DiscordGatewayTransportClosed as error:
                received.append(error.close_code)

        reader = Thread(target=read)
        reader.start()
        assert entered.wait(1)
        timers = {id(t) for t in threads() if isinstance(t, Timer)}
        started = time.monotonic()
        transport.interrupt()
        assert time.monotonic() - started < 0.2
        reader.join(timeout=0.5)
        assert not reader.is_alive() and received == [1006]
        assert peer_closed.wait(1)
        assert peer_codes == [4000, None]  # Abnormal EOF, never a session-ending1000/1001.
        assert not close_replies  # No graceful close frame from interrupt().
        transport.interrupt()  # Already closed interruption is idempotent.
        assert {id(t) for t in threads() if isinstance(t, Timer)} == timers
