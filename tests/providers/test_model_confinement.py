"""Real kernel/relay proof, with no credentials or model contact."""

import http.server
import json
import os
import socket
import subprocess
import sys
import threading

import pytest

from fyralis.providers import model_confinement as m


def test_mac_command_keeps_existing_policy(monkeypatch, tmp_path):
    monkeypatch.setattr(m.sys, "platform", "darwin")
    with m.confined_model_command(
        ["codex", "x"],
        workspace=tmp_path,
        contact=tmp_path,
        environment={"HOME": str(tmp_path)},
        gateway_url="http://127.0.0.1:12345",
    ) as command:
        assert command == (
            "/usr/bin/sandbox-exec",
            "-p",
            m.NETWORK_POLICY,
            "/usr/bin/env",
            "-i",
            "HOME=" + str(tmp_path),
            "codex",
            "x",
        )


@pytest.mark.skipif(sys.platform != "linux", reason="Real Linux kernel confinement")
def test_linux_exact_gateway_only_and_cleanup(tmp_path):
    seen = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.path)
            body = b"metered-only"
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    with (
        http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler) as gateway,
        http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler) as other,
    ):
        worker = threading.Thread(target=gateway.serve_forever, daemon=True)
        worker.start()
        port, denied_port = gateway.server_port, other.server_port
        host_unix = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        host_unix.bind(str(tmp_path / "host.sock"))
        host_unix.listen()
        probe = """import json,socket,urllib.request,os,ctypes
assert urllib.request.urlopen("http://127.0.0.1:GATEWAY_PORT/allowed", timeout=5).read()==b"metered-only"
denied=[]
for address in [("127.0.0.1",OTHER_PORT),("203.0.113.1",443)]:
 try:
  s=socket.create_connection(address,timeout=1);s.close()
 except OSError:denied.append(address)
 else:raise AssertionError("unmetered TCP escaped")
try:socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
except PermissionError:pass
else:raise AssertionError("host Unix sockets remain accessible")
left,right=socket.socketpair(socket.AF_UNIX,socket.SOCK_STREAM)
left.sendall(b"signal");assert right.recv(6)==b"signal"
# A permitted already-connected stream pair must not become a host socket client.
libc=ctypes.CDLL(None,use_errno=True)
assert libc.connect(left.fileno(),ctypes.create_string_buffer(bytes(16)),16)==-1
try:left.connect("host.sock")
except OSError:pass
else:raise AssertionError("Unix stream pair reconnected to a host endpoint")
left.close();right.close()
try:socket.socketpair(socket.AF_UNIX,socket.SOCK_DGRAM)
except PermissionError:pass
else:raise AssertionError("reconnectable Unix datagram pair remains accessible")
open("owned.txt","w").write("local")
print(json.dumps({"denied":len(denied),"gateway":True,"unix_denied":True}))
""".replace("GATEWAY_PORT", str(port)).replace("OTHER_PORT", str(denied_port))
        try:
            with m.confined_model_command(
                [sys.executable, "-c", probe],
                workspace=tmp_path,
                contact=tmp_path,
                environment={"PATH": os.environ["PATH"], "HOME": str(tmp_path)},
                gateway_url=f"http://127.0.0.1:{port}",
            ) as command:
                result = subprocess.run(
                    command, cwd=tmp_path, capture_output=True, text=True, timeout=20
                )
                assert result.returncode == 0, result.stderr
                assert json.loads(result.stdout) == {
                    "denied": 2,
                    "gateway": True,
                    "unix_denied": True,
                }
                relay = command[command.index("--ro-bind", command.index("--bind") + 1) + 1]
            assert not os.path.exists(relay)
            assert seen == ["/allowed"]
        finally:
            host_unix.close()
            gateway.shutdown()
            worker.join(timeout=5)


def test_reject_non_loopback_gateway(tmp_path):
    with (
        pytest.raises(ValueError),
        m.confined_model_command(
            ["false"],
            workspace=tmp_path,
            contact=tmp_path,
            environment={},
            gateway_url="https://example.invalid",
        ),
    ):
        pytest.fail("untrusted gateway accepted")
