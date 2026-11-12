"""Opt-in, synthetic native API host. Run with FYRALIS_MEDIA_BROWSER_RECEIPTS; no real models.

Native worker controls are filesystem commands, never public HTTP actions. The existing pytest
fixture owns, migrates and retires the isolated database after exact OID/client checks.
"""

import json
import os
import threading
import time
from pathlib import Path

import pytest
import uvicorn

from fyralis.app.human_inquiry_qualification import HumanInquiryDispatchGate
from fyralis.app.human_inquiry_worker import HumanInquiryWorker
from fyralis.app.media_worker import MediaContributionWorker
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.product.human_inquiries import ProductHumanInquiryHttpApp
from tests.capabilities.test_media_delivery import prepare
from tests.capabilities.test_media_inquiry_loop import GroupIntake
from tests.connectors.test_media_reading_core import audio, image


@pytest.mark.skipif(
    not os.environ.get("FYRALIS_MEDIA_BROWSER_RECEIPTS"), reason="interactive opt-in synthetic host"
)
def test_media_browser_host(connection_factory, tenant, instant, tmp_path):
    root = Path(os.environ["FYRALIS_MEDIA_BROWSER_RECEIPTS"])
    root.mkdir(parents=True, exist_ok=True)
    case = prepare(connection_factory, tenant, instant, tmp_path, submit=False)
    native = ProductHumanInquiryHttpApp(
        case.app.human_inquiries, authenticate=lambda _: case.employee
    )
    question = case.app.human_inquiries.card(case.employee, case.request.question_id)
    for name, data in [("voice.wav", audio()), ("bill.png", image())]:
        (root / name).write_bytes(data)

    async def app(scope, receive, send):
        if scope["type"] != "http":
            return
        if scope["path"] == "/proof/question":
            body = json.dumps(question).encode()
            await send(
                {
                    "type": "http.response.start",
                    "status": 200,
                    "headers": [(b"content-type", b"application/json")],
                }
            )
            await send({"type": "http.response.body", "body": body})
            return

        async def logged(message):
            if message["type"] == "http.response.start":
                with (root / "http.jsonl").open("a") as stream:
                    stream.write(
                        json.dumps(
                            {
                                "method": scope["method"],
                                "path": scope["path"],
                                "status": message["status"],
                            }
                        )
                        + "\n"
                    )
            await send(message)

        await native(scope, receive, logged)

    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=8765, log_level="warning", lifespan="off")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    (root / "ready.json").write_text(
        json.dumps(
            {
                "question_id": case.request.question_id,
                "qualification": "synthetic browser + native API + authored intake/Learning; no paid provider",
            }
        )
    )
    deadline = time.monotonic() + 600
    try:
        while time.monotonic() < deadline and not (root / "stop").exists():
            if (root / "process").exists():
                (root / "process").unlink()
                media = MediaContributionWorker(
                    case.app.media,
                    native_proof=case.proof,
                    authorized=True,
                    reader_factory=case.reader,
                ).run_once(case.origin)
                review = HumanInquiryWorker(
                    case.app.human_inquiries,
                    SharedIdentityBatchRunner(case.app, GroupIntake(), case.app.config),
                    authorized=True,
                    dispatch_gate=HumanInquiryDispatchGate(
                        case.proof, Path(__file__).resolve().parents[2]
                    ),
                ).run_once(case.origin)
                (root / "processed.json").write_text(
                    json.dumps({"media": media, "review": review, "reads": case.reads})
                )
            time.sleep(0.1)
    finally:
        server.should_exit = True
        thread.join(timeout=10)
