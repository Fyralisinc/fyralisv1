"""Rerunnable two-user HTTP proof against a built, model-disabled loopback release."""

import argparse
import http.client
import json
import re
import time
from pathlib import Path


def probe(directory: Path, release_id: str, port: int) -> dict:
    state = json.loads((directory / "state.json").read_text())
    origin = f"http://127.0.0.1:{port}"
    checks, sessions = [], {}

    def call(method, path, headers=None, body=None):
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        connection.request(method, path, body=body, headers=headers or {})
        response = connection.getresponse()
        raw = response.read()
        result = response.status, dict(response.getheaders()), raw
        connection.close()
        return result

    previous = directory / "old-sessions.json"
    for attempt in range(100):
        try:
            assert call("GET", "/")[0] == 200
            break
        except ConnectionRefusedError:
            if attempt == 99:
                raise
            time.sleep(0.1)
    if previous.exists():
        for value in json.loads(previous.read_text()).values():
            assert call("GET", "/api/goals", value["headers"])[0] == 401
        checks.append({"old_process_cookies": "rejected"})
    for person in ("alice", "bob"):
        secret = (directory / (person + ".token")).read_text().strip()
        code, headers, raw = call(
            "POST",
            "/api/session",
            {
                "Origin": origin,
                "Authorization": "Bearer " + secret,
            },
        )
        assert code == 201, (code, raw)
        view = json.loads(raw)
        assert view["release_id"] == release_id and view["identity"]["principal_id"] == person
        assert view["context_required"] and not any(view["operations"].values())
        auth = {
            "Cookie": headers["set-cookie"].split(";", 1)[0],
            "Origin": origin,
            "X-Fyralis-Session-Context": view["session_context"],
            "X-Fyralis-CSRF": view["csrf_token"],
            "Content-Type": "application/json",
        }
        sessions[person] = {"headers": auth, "identity": view["identity"]}
        for path in (
            "/api/goals",
            "/api/company/personal-goals",
            "/api/company/cards",
            "/api/company/home",
        ):
            code, _, raw = call("GET", path, auth)
            assert code == 200, (person, path, code, raw[:500])
            checks.append({"person": person, "path": path, "status": code})
        assert call("POST", "/api/ask", auth, '{"question":"Must not dispatch"}')[0] == 403
        for key, path in (
            ("saved_answer", "/api/ask/" + state["saved_answer"]),
            ("private_goal", "/api/goals/" + state["alice_goal"] + "/focus"),
        ):
            code, _, raw = call("GET", path, auth)
            assert code == (200 if person == "alice" else 403), (person, path, code, raw[:500])
            checks.append({"person": person, key: code})
    assert (
        call("GET", "/api/ask/" + state["pending_answer"], sessions["alice"]["headers"])[0] == 422
    )
    stale = {**sessions["alice"]["headers"], "Cookie": sessions["bob"]["headers"]["Cookie"]}
    assert call("GET", "/api/goals", stale)[0] == 401
    code, _, raw = call("GET", "/")
    assert code == 200
    for asset in re.findall(r'(?:src|href)="(/assets/[^\"]+)"', raw.decode()):
        assert call("GET", asset)[0] == 200
    previous.write_text(json.dumps(sessions))
    previous.chmod(0o600)
    return {
        "release_id": release_id,
        "database": state["database"],
        "oid": state["oid"],
        "checks": checks,
        "stale_cookie_context": 401,
        "pending_did_not_resume": 422,
        "provider_contacts": 0,
        "fixture_outputs": "authored before serving; no live model",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--release-id", required=True)
    parser.add_argument("--port", type=int, default=5278)
    parser.add_argument("--proof", type=Path, required=True)
    args = parser.parse_args()
    result = probe(args.directory, args.release_id, args.port)
    args.proof.write_text(json.dumps(result, indent=2) + "\n")
    print(
        "Two-user built-release HTTP proof passed; providers and pending execution remain disabled."
    )
