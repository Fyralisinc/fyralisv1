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


def test_code_http_readiness_checks_current_dependencies_and_recovers(tmp_path):
    from urllib.error import HTTPError
    from urllib.request import urlopen

    from scripts.run_local_github_role import start_code_readiness_server

    # A stale marker must not establish readiness for the code process.
    (tmp_path / "ready").touch()
    state = {"ready": False, "error": False, "calls": 0}

    def probe():
        state["calls"] += 1
        if state["error"]:
            raise RuntimeError("sensitive diagnostic must not reach the health response")
        return state["ready"]

    server = start_code_readiness_server(probe, ("127.0.0.1", 0))
    url = f"http://127.0.0.1:{server.server_port}"
    try:
        with pytest.raises(HTTPError) as missing:
            urlopen(url + "/other", timeout=2)
        assert missing.value.code == 404 and state["calls"] == 0
        for ready, error in [(False, False), (True, False), (True, True), (True, False)]:
            state.update(ready=ready, error=error)
            if ready and not error:
                with urlopen(url + "/ready", timeout=2) as response:
                    assert response.status == 200 and response.read() == b"ready\n"
            else:
                with pytest.raises(HTTPError) as unavailable:
                    urlopen(url + "/ready", timeout=2)
                assert unavailable.value.code == 503
                assert unavailable.value.read() == b"not ready\n"
        assert state["calls"] == 4
    finally:
        server.shutdown()
        server.server_close()
    with pytest.raises(OSError):
        urlopen(url + "/ready", timeout=2)
