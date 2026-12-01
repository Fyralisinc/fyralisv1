import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Event

from scripts.serve_company_preview import preview_host


def test_bulk_reads_leave_native_workers_for_goal_source_ask_and_static_and_skip_abandoned_queue(
    tmp_path,
):
    (tmp_path / "index.html").write_text("qualified UI")
    entered = Event()
    release = Event()
    calls = []

    async def product(scope, receive, send):
        calls.append((scope["path"], scope["client"][1]))
        if scope["path"] in {"/company/cards", "/company/personal-goals"}:
            entered.set()
            await asyncio.to_thread(release.wait)
        else:
            await asyncio.to_thread(lambda: None)
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"authorized native response"})

    async def run():
        # Without admission, two portfolio reads occupy both workers and strand Goal/Ask.
        asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor(max_workers=2))
        app = preview_host(product, tmp_path, company_writes=True)

        async def request(path, number, disconnect=None, method="GET"):
            sent = []
            messages = asyncio.Queue()
            messages.put_nowait({"type": "http.request", "body": b"", "more_body": False})

            async def receive():
                if not messages.empty():
                    return await messages.get()
                if disconnect is not None:
                    await disconnect.wait()
                    return {"type": "http.disconnect"}
                return await messages.get()

            async def send(message):
                sent.append(message)

            await app(
                {"type": "http", "path": path, "method": method, "client": ("127.0.0.1", number)},
                receive,
                send,
            )
            return sent

        first = asyncio.create_task(request("/api/company/cards", 1))
        while not entered.is_set():
            await asyncio.sleep(0)
        gone = asyncio.Event()
        abandoned = asyncio.create_task(request("/api/company/personal-goals", 2, gone))
        paths = [
            "/api/company/home",
            "/api/company/projection",
            "/api/company/cards",
            "/api/company/personal-goals",
            "/api/company/review-queue",
            "/api/company/context",
            "/api/company/assessment-coverage",
            "/api/goals",
        ]
        queued = [asyncio.create_task(request(path, 10 + i)) for i, path in enumerate(paths)]
        try:
            for path, method in (
                ("/api/goals/goal-1/focus", "GET"),
                ("/api/evidence/source-1", "GET"),
                ("/api/ask", "POST"),
                ("/", "GET"),
            ):
                response = await asyncio.wait_for(request(path, 4, method=method), 0.5)
                assert response[0]["status"] == 200
                if path == "/":
                    assert response[1]["body"] == b"qualified UI"
            assert calls == [
                ("/company/cards", 1),
                ("/goals/goal-1/focus", 4),
                ("/evidence/source-1", 4),
                ("/ask", 4),
            ]
            gone.set()
            assert await asyncio.wait_for(abandoned, 0.5) == []
            release.set()
            assert (await asyncio.wait_for(first, 0.5))[0]["status"] == 200
            responses = await asyncio.wait_for(asyncio.gather(*queued), 0.5)
            assert all(response[0]["status"] == 200 for response in responses)
            assert ("/company/personal-goals", 2) not in calls
            assert calls[-len(paths) :] == [(path[4:], 10 + i) for i, path in enumerate(paths)]
        finally:
            release.set()
            for task in (first, abandoned, *queued):
                if not task.done():
                    task.cancel()
            await asyncio.gather(first, abandoned, *queued, return_exceptions=True)

    asyncio.run(run())
