"""Opt-in real HTTP transport for the retained signed staff workflow witnesses.

The loopback multiplexer keeps independent browser applications/sessions isolated
without changing the production dispatcher. There is no externally reachable server.
"""

from __future__ import annotations

import asyncio
import hashlib
import http.client
import socket
import threading
import time
from contextlib import contextmanager

import uvicorn

from tests.support import staff_workflow_host


@contextmanager
def loopback_staff_routes(monkeypatch, *, port=5279, receipts=None):
    routes = {}
    native_preview_host = staff_workflow_host.preview_host
    calls = receipts if receipts is not None else []

    async def router(scope, receive, send):
        if scope["type"] != "http":
            return
        _, key, *rest = scope["path"].split("/")
        application = routes.get(key)
        if application is None:
            await send({"type": "http.response.start", "status": 404, "headers": []})
            await send({"type": "http.response.body", "body": b""})
            return
        await application({**scope, "path": "/" + "/".join(rest)}, receive, send)

    listener = socket.socket()
    listener.bind(("127.0.0.1", port))
    listener.listen(128)
    config = uvicorn.Config(router, log_level="error", lifespan="off", access_log=False)
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()
    try:
        for _ in range(200):
            if server.started:
                break
            if not thread.is_alive():
                raise RuntimeError("Loopback pilot server failed to start")
            time.sleep(0.01)
        if not server.started:
            raise RuntimeError("Loopback pilot server did not start")

        def preview_host(*args, **kwargs):
            key = str(len(routes) + 1)
            routes[key] = native_preview_host(*args, **kwargs)

            async def through_http(scope, receive, send):
                body = bytearray()
                while True:
                    event = await receive()
                    body.extend(event.get("body", b""))
                    if not event.get("more_body"):
                        break
                query = scope.get("query_string", b"").decode()
                url = f"/{key}" + scope["path"]
                if query:
                    url += "?" + query

                def transfer():
                    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=180)
                    try:
                        connection.request(
                            scope["method"],
                            url,
                            body=bytes(body),
                            headers={
                                k.decode("latin1"): v.decode("latin1") for k, v in scope["headers"]
                            },
                        )
                        response = connection.getresponse()
                        return response.status, response.getheaders(), response.read()
                    finally:
                        connection.close()

                status, headers, content = await asyncio.to_thread(transfer)
                calls.append(
                    {
                        "method": scope["method"],
                        "path": scope["path"],
                        "status": status,
                        "response_sha256": hashlib.sha256(content).hexdigest(),
                    }
                )
                await send(
                    {
                        "type": "http.response.start",
                        "status": status,
                        "headers": [
                            (k.lower().encode("latin1"), v.encode("latin1")) for k, v in headers
                        ],
                    }
                )
                await send({"type": "http.response.body", "body": content})

            return through_http

        monkeypatch.setattr(staff_workflow_host, "preview_host", preview_host)
        yield calls
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        listener.close()
        if thread.is_alive():
            raise RuntimeError("Owned loopback pilot server did not stop")
