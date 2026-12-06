"""Reopen the saved real Tamarind answer and its signed originals without inference."""

import argparse
import asyncio
import hashlib
import json
import re
import secrets
import socket
import subprocess
import sys
from pathlib import Path
from threading import Thread
from time import monotonic, sleep
from unittest.mock import patch
from urllib.parse import quote, unquote, urlencode

import psycopg
import uvicorn
from psycopg_pool import ConnectionPool
from pydantic import SecretStr

from fyralis.product import ProductGoalBrowserHttpApp
from scripts.serve_company_preview import preview_host
from tests.conftest import _provider_free_popen
from tests.support import shaurya_tamarind_qualification as qualification
from tests.support.jagadamba_photo_rehearsal import _deny_remote
from tests.support.packaged_pilot.browser.browser_probe import PilotBrowser
from tests.support.packaged_pilot.browser.pilot_journey import click, contains, open_url, route
from tests.support.shaurya_tamarind_models import KIND, sha, write_json


async def reopen(host, expected, command):
    ceo = await qualification.signed_answer_only_ceo(host)
    outsider = await host.session(qualification.OUTSIDER, shaurya_workspace=True)
    owner = await host.session(qualification.OWNER, shaurya_workspace=True)
    answer_path = "/api/ask/" + expected["conversation_id"]
    saved, _ = await ceo("GET", answer_path)
    assert saved == expected, saved
    assert (await ceo("POST", "/api/ask", command))[0] == saved
    citations = {
        item["evidence_id"]: item for segment in saved["segments"] for item in segment["citations"]
    }
    opened = {}
    for ident, citation in citations.items():
        generic = "/api/evidence/" + ident
        if citation["source_locator"].startswith("workspace-artifact:"):
            path = answer_path + "/evidence/" + ident
            native, _ = await ceo("GET", path)
            for unrelated in (owner, outsider):
                await unrelated("GET", path, status=(403, 404))
            await ceo("GET", generic, status=403)
            artifact = native["artifact"]
            download = (
                f"/api/artifacts/{quote(artifact['resource_id'], safe='')}/"
                f"{quote(artifact['artifact_id'], safe='')}?"
                + urlencode({"revision": artifact["logical_revision"], "download": 1})
            )
            raw, _ = await ceo("GET", download, raw=True)
            assert hashlib.sha256(raw).hexdigest() == artifact["sha256"], native
            await outsider("GET", download, status=403)
            native["verified_download"] = {"path": download, "text": raw.decode()}
        else:
            path = generic
            native, _ = await ceo("GET", path)
            await outsider("GET", path, status=(403, 404))
        assert native["evidence_id"] == ident
        opened[path] = native
    assert len(opened) == 6, opened
    assert any(qualification.SATURDAY_CUTOFF in item["content"] for item in opened.values())
    return opened


def browser_reopen(host, expected, assets, directory, sources):
    with socket.create_server(("127.0.0.1", 0)) as listener:
        origin = f"http://127.0.0.1:{listener.getsockname()[1]}"
        product = ProductGoalBrowserHttpApp(
            host.runtime,
            bearer_secret=SecretStr(secrets.token_urlsafe(32)),
            policy=host.policies[qualification.CEO],
            origin=origin,
            secure_cookie=False,
            direct_local_access=True,
            require_session_context=True,
            shaurya_workspace=True,
            staff_questions=host.mailbox,
            operation_availability={"ask": True, "goal_create": False},
        )
        server = uvicorn.Server(
            uvicorn.Config(
                preview_host(product, assets, work_writes=False),
                lifespan="off",
                proxy_headers=False,
                log_level="warning",
                access_log=False,
            )
        )
        worker = Thread(target=server.run, kwargs={"sockets": [listener]})
        worker.start()
        try:
            until = monotonic() + 10
            while worker.is_alive() and not server.started and monotonic() < until:
                sleep(0.05)
            assert server.started
            browser = PilotBrowser(directory, {"origin": origin, "roles": ["ceo"]})
            try:
                browser.perform(
                    "reopen-real-answer",
                    [
                        open_url(route(thread=expected["thread_id"])),
                        contains(expected["query"]),
                        contains("could not verify whether Tamarind invoice T-940 was paid"),
                        {"do": "click", "text": "How we know · 6 sources"},
                    ],
                    role="ceo",
                )
                observed = set()
                for index, (expected_path, source) in enumerate(sources.items(), 1):
                    if artifact := source.get("artifact"):
                        revision = artifact["logical_revision"]
                        original = [
                            {
                                "do": "download-sha256",
                                "name": f"Download original · Revision {revision}",
                                "sha256": artifact["sha256"],
                                "within": ".source-drawer",
                            }
                        ]
                    else:
                        original = [
                            {
                                "do": "click",
                                "text": "Exact original text",
                                "within": ".source-drawer",
                            },
                            {"do": "visible", "css": ".source-drawer details.source-exact pre"},
                        ]
                    phase = browser.perform(
                        f"open-original-{index}",
                        [
                            {
                                "do": "click",
                                "name": "Read original source ↗",
                                "within": (
                                    ".answer-source-inventory .evidence-list "
                                    f"> article:nth-child({index})"
                                ),
                            },
                            {"do": "visible", "role": "dialog", "name": "Original source"},
                            *original,
                            click("Close source"),
                        ],
                        role="ceo",
                    )
                    assert not phase["errors"], phase["errors"]
                    reads = {
                        unquote(item["path"])
                        for item in phase["network"]
                        if item["method"] == "GET"
                        and item["code"] == 200
                        and item.get("responseBoundToRequest")
                        and unquote(item["path"]) in sources
                    }
                    assert expected_path in reads - observed, phase["network"]
                    observed.update(reads)
                    assert not any(
                        item["method"] == "POST" and item["path"] == "/api/ask"
                        for item in phase["network"]
                    ), phase["network"]
                assert observed == set(sources), observed
            finally:
                browser.close()
        finally:
            server.should_exit = True
            worker.join(timeout=10)
            assert not worker.is_alive()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live-result", type=Path, required=True)
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    sys.addaudithook(_deny_remote)
    result = json.loads(args.live_result.read_bytes())
    directory = args.live_result.parent
    evidence_path = directory / "evidence.json"
    database = result["database"]
    assert result["kind"] == KIND and result["physical_calls"] > 0
    assert sha(evidence_path) == result["evidence_sha256"]
    assert re.fullmatch(r"fyralis_shaurya_demo_[0-9a-f]{16}", database["name"])
    evidence = json.loads(evidence_path.read_bytes())["checkpoints"]["missing"]["ask"]
    with psycopg.connect("host=/tmp dbname=postgres") as admin:
        assert admin.execute("SELECT inet_server_addr()").fetchone() == (None,)
        assert admin.execute(
            "SELECT oid FROM pg_database WHERE datname=%s", (database["name"],)
        ).fetchone() == (database["oid"],)
    args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
    assert (args.assets / "index.html").is_file()
    clock = qualification.Clock()
    clock.set("2026-12-12T17:10:00+05:45")
    ask, learning = qualification.FixtureAsk(), qualification.FixtureLearning()
    installation = directory / "installation"
    settings = qualification.RuntimeSettingsService(
        installation / "settings.json",
        qualification.TENANT,
        lambda _: False,
        defaults=qualification.LEARNING_SETTINGS,
    )
    url = psycopg.conninfo.make_conninfo(
        "", host="/tmp", dbname=database["name"], connect_timeout=5
    )
    with (
        patch.object(subprocess, "Popen", _provider_free_popen(subprocess.Popen)),
        ConnectionPool(
            url, min_size=2, max_size=8, reset=qualification.reset_pool_connection
        ) as pool,
    ):
        host = qualification.mount(pool.connection, installation, ask, clock, learning, settings)
        sources = asyncio.run(reopen(host, evidence["answer"], evidence["command"]))
        write_json(args.output / "sources.json", sources)
        native = {
            "status": "passed",
            "original_live_result_sha256": sha(args.live_result),
            "database": database,
            "saved_answer": evidence["answer"]["conversation_id"],
            "signed_reader": qualification.CEO,
            "sources": list(sources),
            "live_model_calls": 0,
        }
        assert not ask.questions and not learning.contacts
        write_json(args.output / "native-result.json", native)
        browser_reopen(host, evidence["answer"], args.assets, args.output / "browser", sources)
        assert not ask.questions and not learning.contacts
    write_json(
        args.output / "result.json",
        {
            **native,
            "browser": "signed_source_buttons_passed",
            "assets_index_sha256": sha(args.assets / "index.html"),
        },
    )


if __name__ == "__main__":
    main()
