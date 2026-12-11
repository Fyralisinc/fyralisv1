"""OS confinement for the existing metered model gateway; no alternate upstream.

Linux gets a private network namespace. A private Unix relay exposes only the exact
parent gateway as a loopback TCP endpoint inside it. The CLI cannot open host Unix
sockets or enter another namespace. The relay is transport, not a model dispatcher.
"""

from __future__ import annotations

import ctypes
import errno
import os
import platform
import selectors
import shutil
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import cast
from urllib.parse import urlsplit

NETWORK_POLICY = (
    '(version 1)(allow default)(deny network*)(allow network-outbound (remote ip "localhost:*"))'
)


def _copy_streams(left: socket.socket, right: socket.socket) -> None:
    with selectors.DefaultSelector() as selected:
        selected.register(left, selectors.EVENT_READ, right)
        selected.register(right, selectors.EVENT_READ, left)
        while selected.get_map():
            for key, _ in selected.select(timeout=30):
                data = cast(socket.socket, key.fileobj).recv(65536)
                if data:
                    key.data.sendall(data)
                else:
                    selected.unregister(key.fileobj)
                    key.data.shutdown(socket.SHUT_WR)


class _UnixServer(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True


class _TcpServer(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True


def _deny_host_ipc() -> None:
    """Inherited seccomp: no host Unix sockets, namespace escape or alternate ABI."""
    architecture = platform.machine()
    if architecture == "x86_64":
        audit, socket_number, pair_number, namespace_numbers = 0xC000003E, 41, 53, (272, 308)
    elif architecture == "aarch64":
        audit, socket_number, pair_number, namespace_numbers = 0xC00000B7, 198, 199, (97, 268)
    else:
        raise RuntimeError("Linux model confinement requires a qualified syscall architecture")

    class Filter(ctypes.Structure):
        _fields_ = [
            ("code", ctypes.c_ushort),
            ("jt", ctypes.c_ubyte),
            ("jf", ctypes.c_ubyte),
            ("k", ctypes.c_uint),
        ]

    class Program(ctypes.Structure):
        _fields_ = [("len", ctypes.c_ushort), ("filter", ctypes.POINTER(Filter))]

    allow, deny, kill = 0x7FFF0000, 0x00050000 | errno.EPERM, 0x80000000
    instructions = [
        (0x20, 0, 0, 4),
        (0x15, 1, 0, audit),
        (0x06, 0, 0, kill),
        (0x20, 0, 0, 0),
        (0x35, 0, 1, 0x40000000),
        (0x06, 0, 0, deny),
    ]
    for number in namespace_numbers:
        instructions += [(0x15, 0, 1, number), (0x06, 0, 0, deny)]
    # Tokio's signal handler needs an already-connected Unix stream pair. It cannot
    # address a host socket. Datagram pairs can reconnect, so remain denied.
    instructions += [
        (0x15, 0, 4, socket_number),
        (0x20, 0, 0, 16),
        (0x15, 0, 1, socket.AF_UNIX),
        (0x06, 0, 0, deny),
        (0x06, 0, 0, allow),
        (0x15, 0, 6, pair_number),
        (0x20, 0, 0, 16),
        (0x15, 0, 4, socket.AF_UNIX),
        (0x20, 0, 0, 24),
        (0x54, 0, 0, 15),
        (0x15, 1, 0, socket.SOCK_STREAM),
        (0x06, 0, 0, deny),
        (0x06, 0, 0, allow),
    ]
    filters = (Filter * len(instructions))(*(Filter(*row) for row in instructions))
    program = Program(len(instructions), filters)
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(38, 1, 0, 0, 0) or libc.prctl(22, 2, ctypes.byref(program), 0, 0):
        raise OSError(ctypes.get_errno(), "Linux model seccomp admission failed")


def _child(port: int, command: Sequence[str]) -> int:
    class Relay(socketserver.BaseRequestHandler):
        def handle(self) -> None:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as remote:
                remote.connect("/tmp/fyralis-model-relay/gateway.sock")
                _copy_streams(self.request, remote)

    with _TcpServer(("127.0.0.1", port), Relay) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            # Apply only to the CLI child; the trusted relay needs its one Unix socket.
            process = subprocess.Popen([sys.executable, __file__, "--exec", *command])
            return process.wait()
        finally:
            server.shutdown()
            thread.join(timeout=5)


@contextmanager
def confined_model_command(
    command: Sequence[str],
    *,
    workspace: Path,
    contact: Path,
    environment: Mapping[str, str],
    gateway_url: str,
) -> Iterator[tuple[str, ...]]:
    parsed = urlsplit(gateway_url)
    if parsed.scheme != "http" or parsed.hostname != "127.0.0.1" or not parsed.port:
        raise ValueError("Model confinement requires the exact loopback metering gateway")
    env_command = ("/usr/bin/env", "-i", *(k + "=" + v for k, v in environment.items()))
    if sys.platform == "darwin":
        yield ("/usr/bin/sandbox-exec", "-p", NETWORK_POLICY, *env_command, *command)
        return
    if sys.platform != "linux" or not shutil.which("bwrap"):
        raise RuntimeError("A qualified model confinement backend is unavailable")

    class Relay(socketserver.BaseRequestHandler):
        def handle(self) -> None:
            with socket.create_connection(
                ("127.0.0.1", cast(int, parsed.port)), timeout=120
            ) as remote:
                _copy_streams(self.request, remote)

    with tempfile.TemporaryDirectory(prefix="fyralis-meter-") as directory:
        os.chmod(directory, 0o700)
        address = str(Path(directory) / "gateway.sock")
        with _UnixServer(address, Relay) as server:
            os.chmod(address, 0o600)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                yield (
                    cast(str, shutil.which("bwrap")),
                    "--die-with-parent",
                    "--unshare-user",
                    "--unshare-net",
                    "--ro-bind",
                    "/",
                    "/",
                    "--proc",
                    "/proc",
                    "--dev",
                    "/dev",
                    "--tmpfs",
                    "/run",
                    "--tmpfs",
                    "/tmp",
                    "--bind",
                    str(workspace),
                    str(workspace),
                    "--bind",
                    str(contact),
                    str(contact),
                    "--ro-bind",
                    directory,
                    "/tmp/fyralis-model-relay",
                    "--chdir",
                    str(workspace),
                    *env_command,
                    sys.executable,
                    str(Path(__file__).resolve()),
                    "--child",
                    str(parsed.port),
                    *command,
                )
            finally:
                server.shutdown()
                thread.join(timeout=5)


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--exec":
        _deny_host_ipc()
        os.execvpe(sys.argv[2], sys.argv[2:], os.environ)
    if len(sys.argv) < 4 or sys.argv[1] != "--child":
        raise SystemExit("Internal confined model relay only")
    raise SystemExit(_child(int(sys.argv[2]), sys.argv[3:]))
