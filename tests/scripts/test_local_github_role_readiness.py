import threading
from pathlib import Path
from typing import Any

import pytest

from scripts import run_local_github_role as launcher
from scripts.run_local_github_role import role_readiness


def test_readiness_requires_loop_entry_and_rejects_shutdown(tmp_path: Path) -> None:
    path = tmp_path / "ready"
    stopped = threading.Event()
    ready = role_readiness(stopped, path)
    assert not path.exists()
    assert ready() and path.is_file()
    before = path.stat().st_mtime_ns
    assert ready() and path.stat().st_mtime_ns == before
    stopped.set()
    assert not ready()


def test_shutdown_before_loop_entry_does_not_announce_ready(tmp_path: Path) -> None:
    stopped = threading.Event()
    stopped.set()
    path = tmp_path / "ready"
    assert not role_readiness(stopped, path)()
    assert not path.exists()


def test_proxy_handles_pid_one_termination_and_closes_listener(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    handlers: dict[int, Any] = {}
    events: list[str] = []

    class Server:
        def __init__(self, *_: Any) -> None:
            pass

        def __enter__(self) -> Any:
            return self

        def __exit__(self, *_: Any) -> None:
            events.append("closed")

        def handle_request(self) -> None:
            events.append("handled")
            handlers[launcher.signal.SIGTERM](launcher.signal.SIGTERM, None)

    monkeypatch.setattr(launcher.sys, "argv", ["launcher", "kafka-proxy"])
    monkeypatch.setattr(launcher.socketserver, "ThreadingTCPServer", Server)
    monkeypatch.setattr(
        launcher.signal, "signal", lambda sig, handler: handlers.update({sig: handler})
    )
    launcher.main()
    assert launcher.signal.SIGINT in handlers
    assert events == ["handled", "closed"]
