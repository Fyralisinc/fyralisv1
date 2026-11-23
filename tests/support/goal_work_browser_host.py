"""Disposable real app host for the Goal/Work qualification, not a product entrypoint.

Private filesystem commands model the trusted worker/admin side. No test-control HTTP
routes are exposed; browser traffic uses ordinary native product authentication/routes.
"""

import argparse
import hashlib
import json
import os
import signal
import threading
import time
from datetime import datetime
from pathlib import Path

import psycopg
import uvicorn

from fyralis.app.capability_execution import CapabilityExecutionBinding
from fyralis.foundation import TenantId
from fyralis.objects import Object
from fyralis.semantic_loop.capabilities import CapabilityRecord
from tests.support.goal_work_app_proof import create_environment
from tests.support.modular_company_seed import SeededCompany


def save(path, value):
    temporary = path.with_suffix(".next")
    temporary.write_text(json.dumps(value, indent=2) + "\n")
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("metadata", type=Path)
    args = parser.parse_args()
    metadata = json.loads(args.metadata.read_text())
    root = args.metadata.parent
    assert metadata["database"].startswith("fyralis_test_")

    def connect():
        return psycopg.connect(dbname=metadata["database"])

    raw = metadata["seed"]
    seed = SeededCompany(
        company=Object.model_validate_json(json.dumps(raw["company"])),
        actor=Object.model_validate_json(json.dumps(raw["actor"])),
        records=tuple(CapabilityRecord.model_validate_json(json.dumps(r)) for r in raw["records"]),
        bindings=tuple(
            CapabilityExecutionBinding.model_validate_json(json.dumps(r)) for r in raw["bindings"]
        ),
        demonstrations=tuple(raw["demonstrations"]),
        sources=tuple(raw["sources"]),
        learning_result=None,
    )
    env = create_environment(
        connect,
        Path(metadata["workspace"]),
        TenantId(metadata["tenant"]),
        seeded=seed,
        now=datetime.fromisoformat(metadata["now"]),
    )
    env.goal_model.allowed = False
    assert env.protected() == metadata["protected"]
    native = env.browser(metadata["origin"], Path(metadata["static_root"]))
    fault = {"drop_launch_receipt": False}
    log = root / "http.jsonl"

    async def app(scope, receive, send):
        if scope["type"] != "http":
            return await native(scope, receive, send)
        messages = []

        async def capture(message):
            messages.append(message)

        started = time.monotonic()
        await native(scope, receive, capture)
        status = next((m["status"] for m in messages if m["type"] == "http.response.start"), 0)
        body = b"".join(m.get("body", b"") for m in messages)
        lost = bool(
            fault["drop_launch_receipt"]
            and status == 202
            and scope["method"] == "POST"
            and scope["path"].startswith("/api/goals/")
            and scope["path"].endswith("/work")
        )
        record = {
            "pid": os.getpid(),
            "method": scope["method"],
            "path": scope["path"],
            "query": scope.get("query_string", b"").decode(),
            "native_status": status,
            "delivered_status": 503 if lost else status,
            "bytes": len(body),
            "sha256": hashlib.sha256(body).hexdigest(),
            "elapsed_seconds": round(time.monotonic() - started, 4),
        }
        if (
            scope["path"].startswith("/api/artifacts/")
            and b"download=1" in scope.get("query_string", b"")
            and status == 200
        ):
            (root / "browser-downloaded.xlsx").write_bytes(body)
        with log.open("a") as stream:
            stream.write(json.dumps(record) + "\n")
        if lost:
            fault["drop_launch_receipt"] = False
            save(root / "lost-launch-native-receipt.json", json.loads(body))
            payload = b'{"error":"controlled_response_lost_after_native_commit"}'
            await send(
                {
                    "type": "http.response.start",
                    "status": 503,
                    "headers": [
                        (b"content-type", b"application/json"),
                        (b"content-length", str(len(payload)).encode()),
                    ],
                }
            )
            await send({"type": "http.response.body", "body": payload})
        else:
            for message in messages:
                await send(message)

    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host="127.0.0.1",
            port=metadata["port"],
            lifespan="off",
            access_log=False,
            log_level="error",
        )
    )
    thread = threading.Thread(target=server.run, daemon=True)
    stopping = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stopping.set())
    signal.signal(signal.SIGINT, lambda *_: stopping.set())
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        assert thread.is_alive() and time.monotonic() < deadline
        stopping.wait(0.01)
    worker = env.installation.worker(
        principal=lambda tenant, actor: (
            env.principal
            if (tenant, actor) == (env.principal.tenant_id, env.principal.principal_id)
            else None
        )
    )
    save(
        root / "ready.json",
        {
            "pid": os.getpid(),
            "origin": metadata["origin"],
            "learning_worker": False,
            "goal_id": metadata["goal_id"],
            "next_run_id": metadata["next_run_id"],
        },
    )
    result_path = root / "native-result.json"
    last = json.loads(result_path.read_text())["id"] if result_path.exists() else None
    try:
        while not stopping.wait(0.05):
            command_path = root / "native-command.json"
            if not command_path.exists():
                continue
            command = json.loads(command_path.read_text())
            if command["id"] == last:
                continue
            last = command["id"]
            result = {"id": last, "pid": os.getpid()}
            try:
                operation = command["operation"]
                if operation == "tick":
                    result["advanced"] = [
                        [f.request.command_id, f.status, f.model_calls]
                        for f in worker.run_once(limit=1)
                    ]
                elif operation == "grant":
                    env.source_grant(command["revoked"])
                elif operation == "drop_launch_receipt":
                    fault["drop_launch_receipt"] = True
                elif operation != "inspect":
                    raise ValueError("Unknown controlled host command")
                with connect() as c:
                    rows = c.execute(
                        "SELECT frame_json FROM tool_execution.work ORDER BY work_id"
                    ).fetchall()
                    effects = c.execute(
                        "SELECT command_id,status,output_json FROM tool_execution.actions "
                        "ORDER BY command_id"
                    ).fetchall()
                result["frames"] = [json.loads(r[0]) for r in rows]
                result["actions"] = [
                    {
                        "command_id": r[0],
                        "status": r[1],
                        "output_sha256": hashlib.sha256((r[2] or "").encode()).hexdigest(),
                    }
                    for r in effects
                ]
                result["protected"] = env.protected()
                assert result["protected"] == metadata["protected"]
                result["semantic_calls"] = len(env.goal_model.calls)
                result["work_choices_in_this_process"] = len(env.work_model.calls)
            except Exception as error:
                result.update(error=type(error).__name__, message=str(error))
            save(root / "native-result.json", result)
            save(root / ("native-result-" + str(last) + ".json"), result)
    finally:
        server.should_exit = True
        thread.join(10)
        assert not thread.is_alive()
        assert env.protected() == metadata["protected"]
        save(
            root / ("closed-" + str(os.getpid()) + ".json"),
            {
                "pid": os.getpid(),
                "protected": env.protected(),
                "semantic_calls": len(env.goal_model.calls),
                "server_stopped": True,
            },
        )


if __name__ == "__main__":
    main()
