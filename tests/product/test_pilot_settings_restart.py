"""Settings save/correction and cold startup through the real serving entrypoint."""

import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPCookieProcessor, Request, build_opener

import psycopg
from psycopg.conninfo import conninfo_to_dict


def test_settings_save_real_process_restart_and_authority(postgres_database_url, tmp_path):
    root = Path(__file__).resolve().parents[2]
    token = tmp_path / "operator.token"
    token.write_text("settings-restart-fixture-only-secret-0123456789")
    token.chmod(0o600)
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text("<!doctype html><title>Settings host proof</title>")
    settings = tmp_path / "settings.json"
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    origin = f"http://127.0.0.1:{port}"
    dsn = conninfo_to_dict(postgres_database_url)
    with psycopg.connect(postgres_database_url) as conn:
        oid = conn.execute(
            "SELECT oid FROM pg_database WHERE datname=current_database()"
        ).fetchone()[0]
    environment = dict(os.environ)
    environment.update(
        PYTHONPATH="src:.",
        PYTHONDONTWRITEBYTECODE="1",
    )
    environment.pop("OPENAI_API_KEY", None)
    for key in ("host", "hostaddr", "port", "user", "password", "sslmode"):
        if key in dsn:
            environment["PG" + key.upper()] = dsn[key]
    command = [
        sys.executable,
        "-m",
        "tests.support.pilot_settings_host",
        "--database",
        dsn["dbname"],
        "--tenant",
        "settings-restart",
        "--principal",
        "manager",
        "--company",
        "Settings qualification",
        "--static-root",
        str(static),
        "--token-file",
        str(token),
        "--runtime-settings",
        str(settings),
        "--authorize-ask",
        "--max-calls",
        "1",
        "--port",
        str(port),
    ]
    events, startup = [], []

    def request(client, method, path, body=None, headers=None):
        started = time.monotonic()
        req = Request(
            origin + path,
            data=None if body is None else json.dumps(body).encode(),
            headers={"Content-Type": "application/json", **(headers or {})},
            method=method,
        )
        try:
            response = client.open(req, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            raw = response.read()
            status = response.status
        events.append(
            {
                "method": method,
                "path": path,
                "status": status,
                "elapsed_ms": (time.monotonic() - started) * 1000,
            }
        )
        return status, json.loads(raw) if raw.startswith(b"{") else raw

    @contextmanager
    def host(name, *, manager=True, resume=False, ledger=None):
        snapshot = tmp_path / f"{name}.json"
        arguments = [*command, "--receipts", str(ledger or tmp_path / f"calls-{name}")]
        if manager:
            arguments.append("--manage-runtime-settings")
        if resume:
            arguments.append("--resume-ask")
        env = {**environment, "FYRALIS_SETTINGS_PROOF_SNAPSHOT": str(snapshot)}
        with (tmp_path / f"{name}.log").open("w") as log:
            process = subprocess.Popen(arguments, cwd=root, env=env, stdout=log, stderr=log)
            try:
                deadline = time.monotonic() + 20
                while True:
                    assert process.poll() is None, (tmp_path / f"{name}.log").read_text()
                    try:
                        status, page = request(build_opener(), "GET", "/")
                        assert status == 200 and page == (static / "index.html").read_bytes()
                        break
                    except URLError:
                        assert time.monotonic() < deadline, "Host did not become ready"
                        time.sleep(0.05)
                client = build_opener(HTTPCookieProcessor(CookieJar()))
                status, session = request(
                    client,
                    "POST",
                    "/api/session",
                    headers={
                        "Origin": origin,
                        "Authorization": "Bearer " + token.read_text(),
                    },
                )
                assert status == 201
                headers = {"Origin": origin, "X-Fyralis-CSRF": session["csrf_token"]}
                yield client, headers, session
            finally:
                process.terminate()
                process.wait(timeout=15)
            assert process.returncode in (0, -15)
        observed = json.loads(snapshot.read_text())
        assert observed["external_attempts"] == 0 and observed["network_negative_control"]
        assert observed["learning_absent"] and observed["work_absent"]
        startup.append(observed)

    edits = {
        "semantics.ask.max_search_rounds": 3,
        "semantics.ask.search_max_results": 7,
        "semantics.goals.max_search_rounds": 4,
        "assimilation.batch_size": 12,
        "assimilation.max_attempts": 3,
        "provider.native_context_characters": 25_000,
        "provider.native_tool_calls": 41,
        "provider.response_bytes": 9000,
    }
    with host("first") as (client, safe, session):
        assert session["operations"]["runtime_settings"]
        assert request(build_opener(), "GET", "/api/runtime-settings")[0] == 401
        status, before = request(client, "GET", "/api/runtime-settings")
        assert status == 200 and not before["restart_required"] and not settings.exists()
        edit = {"expected_revision": 0, "changes": edits}
        assert request(client, "PATCH", "/api/runtime-settings", edit)[0] == 403
        invalid = {"expected_revision": 0, "changes": {"semantics.ask.search_max_results": 0}}
        status, rejected = request(client, "PATCH", "/api/runtime-settings", invalid, safe)
        assert status == 422 and "greater than or equal to 1" in rejected["message"]
        assert not settings.exists()
        status, saved = request(client, "PATCH", "/api/runtime-settings", edit, safe)
        assert status == 200 and saved["restart_required"] and saved["revision"] == 1
        assert saved["active_settings"] == before["settings"]
        expected = json.loads(json.dumps(before["settings"]))
        for field, value in edits.items():
            parent = expected
            parts = field.split(".")
            for part in parts[:-1]:
                parent = parent[part]
            parent[parts[-1]] = value
        assert saved["settings"] == expected
        assert saved["automation_status"]["status"] == "disabled"
        assert request(client, "PATCH", "/api/runtime-settings", edit, safe)[0] == 409
        assert request(client, "POST", "/api/goals", {}, safe)[0] == 403
        assert settings.stat().st_mode & 0o777 == 0o600
    assert (
        startup[0]["ask"]["max_search_rounds"]
        == before["settings"]["semantics"]["ask"]["max_search_rounds"]
    )
    sealed = {
        name: (tmp_path / "calls-first" / name).read_bytes()
        for name in ("allowance.json", "usage.json", "host.json")
    }
    rejected = subprocess.run(
        [
            *command,
            "--receipts",
            str(tmp_path / "calls-first"),
            "--resume-ask",
            "--manage-runtime-settings",
        ],
        cwd=root,
        env={**environment, "FYRALIS_SETTINGS_PROOF_SNAPSHOT": str(tmp_path / "rejected.json")},
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert rejected.returncode == 2 and "Ask restart must preserve" in rejected.stderr
    assert all(
        (tmp_path / "calls-first" / name).read_bytes() == raw for name, raw in sealed.items()
    )
    with host("second") as (client, safe, session):
        status, active = request(client, "GET", "/api/runtime-settings")
        assert status == 200 and not active["restart_required"]
        assert active["active_revision"] == 1 and active["active_settings"] == saved["settings"]
    current = startup[1]
    assert current["pid"] != startup[0]["pid"]
    assert current["ask"]["max_search_rounds"] == 3
    assert current["ask"]["search_max_results"] == 7
    assert current["goals"]["max_search_rounds"] == 4
    assert current["ask"]["native_context_characters"] == 25_000
    assert current["batch_size"] == 12 and current["max_attempts"] == 3
    assert current["provider"] == {
        "native_context_characters": 25_000,
        "native_tool_calls": 41,
        "response_bytes": 9000,
    }
    saved_bytes = settings.read_bytes()
    with host("reader", manager=False, resume=True, ledger=tmp_path / "calls-second") as (
        client,
        safe,
        session,
    ):
        assert not session["operations"]["runtime_settings"]
        assert request(client, "GET", "/api/runtime-settings")[0] == 403
        assert (
            request(
                client,
                "PATCH",
                "/api/runtime-settings",
                {"expected_revision": 1, "changes": edits},
                safe,
            )[0]
            == 403
        )
    assert settings.read_bytes() == saved_bytes
    for name in ("first", "second"):
        assert (
            json.loads((tmp_path / f"calls-{name}/usage.json").read_text())["physical_calls"] == 0
        )
    with psycopg.connect(postgres_database_url) as conn:
        assert conn.execute(
            "SELECT count(*) FROM semantic_runs.background_learning_jobs"
        ).fetchone() == (0,)
    receipts = os.environ.get("FYRALIS_PILOT_SETTINGS_RESTART_RECEIPTS")
    if receipts:
        destination = Path(receipts)
        destination.mkdir(parents=True, exist_ok=False)
        (destination / "proof.json").write_text(
            json.dumps(
                {
                    "database": dsn["dbname"],
                    "oid": oid,
                    "startup": startup,
                    "http": events,
                    "settings_sha256": hashlib.sha256(saved_bytes).hexdigest(),
                    "old_ledger_unchanged": True,
                    "physical_calls": 0,
                    "browser_executed": False,
                    "learning_jobs": 0,
                },
                indent=2,
            )
            + "\n"
        )
        for name in ("first", "second", "reader"):
            shutil.copyfile(tmp_path / f"{name}.log", destination / f"{name}.log")
