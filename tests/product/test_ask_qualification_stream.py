"""The native qualification client must consume the product's actual SSE envelope."""

import asyncio
import json

import pytest

from tests.product.test_unified_ask import request


@pytest.mark.parametrize("mode", ["json", "sse", "sse_waiting"])
def test_qualification_client_reads_terminal_answer_after_optional_heartbeats(mode):
    expected = {"status": "completed", "answer": "An attributed report, not an observed launch."}

    async def app(scope, receive, send):
        await send({"type": "http.response.start", "status": 200})
        if mode == "sse_waiting":
            await send({"type": "http.response.body", "body": b": waiting\n\n", "more_body": True})
        data = json.dumps(expected).encode()
        await send(
            {
                "type": "http.response.body",
                "body": data if mode == "json" else b"data: " + data + b"\n\n",
            }
        )

    status, result = asyncio.run(request(app, (), "/ask/completed/events"))
    assert status == 200 and result == expected
