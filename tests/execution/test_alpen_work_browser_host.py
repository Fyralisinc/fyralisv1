"""Normal cookie/CSRF Ask -> native work -> explicit controlled provider advances."""

import asyncio
import json

from tests.support.alpen_work import P
from tests.support.alpen_work_browser import INSTRUCTION, BrowserPilot
from tests.tools.test_slack_work import slack as slack


def test_normal_app_ask_controlled_workflow_and_withdrawn_source_retry(
    connection_factory, tmp_path, slack
):
    remote, url = slack
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text("<html>Controlled browser fixture</html>")
    pilot = BrowserPilot(
        connection_factory,
        tmp_path,
        remote,
        url,
        origin="http://127.0.0.1:5200",
        secret="fixture-browser-key-012345678901234567890123456789",
        static_root=static,
    )
    headers = [(b"host", b"127.0.0.1:5200"), (b"origin", b"http://127.0.0.1:5200")]

    async def call(path, method="GET", body=None, *, controls=False, raw=False, client="127.0.0.1"):
        selected = [*headers]
        if controls:
            selected.append(
                (b"authorization", b"Bearer fixture-browser-key-012345678901234567890123456789")
            )
        messages = []

        async def receive():
            return {"type": "http.request", "body": json.dumps(body or {}).encode()}

        async def send(message):
            messages.append(message)

        await pilot(
            {
                "type": "http",
                "path": path,
                "method": method,
                "headers": selected,
                "client": (client, 10000),
            },
            receive,
            send,
        )
        payload = b"".join(message.get("body", b"") for message in messages[1:])
        if payload.startswith(b"data: "):
            payload = payload[6:].strip()
        return messages[0], payload if raw else json.loads(payload)

    async def waiting():
        for _ in range(600):
            status = await asyncio.to_thread(pilot.status)
            assert not status["errors"], status["errors"]
            frame = status["work"]
            if frame and frame["status"] == "waiting":
                return frame
            assert not frame or frame["status"] not in {"failed", "needs_attention"}, frame
            await asyncio.sleep(0.05)
        raise AssertionError("Controlled worker did not reach the expected provider wait")

    async def scenario():
        start, session = await call("/api/session")
        assert start["status"] == 201, session
        cookie = next(value for key, value in start["headers"] if key == b"set-cookie")
        headers.extend(
            [
                (b"cookie", cookie.split(b";", 1)[0]),
                (b"x-fyralis-csrf", session["csrf_token"].encode()),
            ]
        )
        assert (await call("/__fixture/status"))[0]["status"] == 403
        response, answer = await call(
            "/api/ask",
            "POST",
            {
                "request_id": "browser-actual-ask",
                "question": INSTRUCTION,
                "message_text": INSTRUCTION,
            },
        )
        if response["status"] == 202:
            response, answer = await call("/api/ask/" + answer["conversation_id"] + "/events")
        assert response["status"] == 200 and answer["status"] == "completed", answer
        work = answer["message_receipt"]["work"]
        work_id = work["request"]["command_id"]
        for _ in range(7):
            await waiting()
            response, event = await call("/__fixture/advance", "POST", controls=True)
            assert response["status"] == 200, event
        ready = await waiting()
        assert ready["outcome"]["condition"] == "ready"
        assert (
            pilot.changed_revision
            and pilot.workflow.verifier.verify(
                P,
                "F-77",
            ).accepted_revision
            == "R4"
        )
        path = "/api/work/" + work_id
        response, current = await call(path)
        assert response["status"] == 200
        counts = (current["work"]["model_calls"], current["work"]["tool_calls"])
        original_product, original_runtime, original_worker = (
            pilot.product,
            pilot.runtime,
            pilot.thread,
        )
        original_writes = list(remote["writes"])
        assert (await call("/", raw=True))[1] == b"<html>Controlled browser fixture</html>"
        (static / "index.html").write_text('<html><script src="/assets/new.js"></script></html>')
        (static / "assets").mkdir()
        (static / "assets/new.js").write_text("window.updatedBuild = true;")
        # A normal rebuild cannot alter the already captured static release.
        assert (await call("/", raw=True))[1] == b"<html>Controlled browser fixture</html>"
        assert (await call("/__fixture/reload-static", "POST"))[0]["status"] == 403
        assert (
            await call("/__fixture/reload-static", "POST", controls=True, client="203.0.113.1")
        )[0]["status"] == 403
        assert (await call("/__fixture/reload-static", controls=True))[0]["status"] == 405
        response, reloaded = await call("/__fixture/reload-static", "POST", controls=True)
        assert response["status"] == 200 and reloaded == {"static_reloaded": True}
        assert (await call("/", raw=True))[1] == (static / "index.html").read_bytes()
        assert (await call("/assets/new.js", raw=True))[1] == b"window.updatedBuild = true;"
        assert pilot.product is original_product
        assert pilot.runtime is original_runtime
        assert pilot.thread is original_worker
        response, unchanged = await call(path)
        assert response["status"] == 200 and unchanged["work"] == current["work"]
        assert remote["writes"] == original_writes
        assert pilot.ask.calls == 1
        await call("/__fixture/withdraw", "POST", controls=True)
        response, denied = await call(path)
        assert response["status"] == 403 and denied["error"] == "work_denied"
        await call("/__fixture/restore", "POST", controls=True)
        response, restored = await call(path)
        assert response["status"] == 200 and restored["work"]["version"] == ready["version"]
        assert counts == (restored["work"]["model_calls"], restored["work"]["tool_calls"])
        response, stopped = await call(
            path + "/control",
            "POST",
            {
                "command_id": "browser-stop",
                "kind": "cancel",
                "expected_version": ready["version"],
                "message": "Stop controlled mandate.",
            },
        )
        assert response["status"] == 200 and stopped["work"]["status"] == "cancelled"
        assert pilot.ask.calls == 1

    pilot.thread.start()
    try:
        asyncio.run(scenario())
    finally:
        pilot.stopped.set()
        pilot.thread.join(timeout=10)
        assert not pilot.thread.is_alive()
