import asyncio
import json
import sys
from pathlib import Path
from threading import Event

import pytest

from scripts import serve_company_preview as preview
from tests.goals.test_goal_next_maintenance import maintained as maintained
from tests.product.test_browser_product_e2e import invoke
from tests.product.test_unified_ask import request
from tests.providers.test_product_ask_cli import output
from tests.support.ask_turn_wire import answer_ask_turn, ask_turn_packet
from tests.support.answer_basis import authored_answer


def test_actual_entrypoint_cli_ask_saved_source_withdrawal_and_restoration(
    maintained, tmp_path, monkeypatch
):
    fixture, _, reader, goal = maintained
    with fixture.connect() as conn:
        database = conn.info.dbname
    token = tmp_path / "operator.token"
    token.write_text("native-cli-ask-fixture-secret-0123456789")
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text("<html>Native CLI Ask fixture</html>")
    calls = []
    release_routing = Event()

    def runner(command, prompt, workspace, timeout, **kwargs):
        calls.append(command)
        route_packet = ask_turn_packet(prompt)
        if route_packet is not None:
            assert release_routing.wait(timeout=10)
            return answer_ask_turn(command, route_packet, kwargs)
        packet = json.JSONDecoder().raw_decode(prompt.partition("QUESTION_RECORDS_JSON\n")[2])[0]
        assert "object_local_states" not in packet and "question_uncertainties" not in packet
        assert all(
            "question" not in lead and "excerpt" not in lead for lead in packet["source_leads"]
        )
        original = packet["record_catalog"]["evidence"][0]
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        return output(
            command,
            authored_answer(
                {
                    "calls": [
                        {
                            "tool": "answer",
                            "segments": [
                                {
                                    "text": original["content"],
                                    "factual": True,
                                    "citation_handles": [original["handle"]],
                                    "state_entry_version_ids": [],
                                }
                            ],
                            "coverage_statement": (
                                "This exact authorized original; no broader completion claim."
                            ),
                        }
                    ]
                },
                schema,
            ),
            kwargs,
        )

    original_calls = preview.AskCalls
    monkeypatch.setattr(
        preview, "AskCalls", lambda *a, **kw: original_calls(*a, runner=runner, **kw)
    )
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "preview",
            "--database",
            database,
            "--tenant",
            str(reader.tenant_id),
            "--principal",
            str(reader.principal_id),
            "--company",
            "Fixture",
            "--token-file",
            str(token),
            "--static-root",
            str(static),
            "--authorize-ask",
            "--receipts",
            str(tmp_path / "calls"),
            "--max-calls",
            "2",
        ],
    )

    def serve(app, **kwargs):
        origin = b"http://127.0.0.1:5174"
        status, headers, body = invoke(
            app,
            method="POST",
            path="/api/session",
            headers=(
                (b"origin", origin),
                (b"authorization", ("Bearer " + token.read_text()).encode()),
            ),
        )
        assert status == 201
        safe = (
            (b"cookie", headers["set-cookie"].split(";", 1)[0].encode()),
            (b"origin", origin),
            (b"x-fyralis-csrf", json.loads(body)["csrf_token"].encode()),
        )

        async def exercise():
            try:
                status, result = await request(
                    app,
                    safe,
                    "/api/ask",
                    "POST",
                    {
                        "request_id": "cli-real-native-ask",
                        "question": "Using only the original source, what does it say?",
                        "message_text": "Using only the original source, what does it say?",
                        "goal_id": goal.goal_id,
                        "goal_version_id": goal.version_id,
                    },
                )
            finally:
                release_routing.set()
            assert status == 202 and result["status"] in {"pending", "running"}, result
            status, result = await request(
                app, safe, "/api/ask/" + result["conversation_id"] + "/events"
            )
            assert status == 200
            assert result["status"] == "completed", result
            citation = result["segments"][0]["citations"][0]["evidence_id"]
            saved = "/api/ask/" + result["conversation_id"]
            status, replay = await request(app, safe, saved)
            assert status == 200 and replay["segments"] == result["segments"] and len(calls) == 2
            with fixture.connect() as conn:
                acl = conn.execute(
                    "SELECT access_compartments FROM evidence.items WHERE evidence_id=%s",
                    (citation,),
                ).fetchone()[0]
                conn.execute(
                    "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] "
                    "WHERE evidence_id=%s",
                    (citation,),
                )
            status, hidden = await request(app, safe, saved)
            assert status == 422 and hidden == {"error": "answer_unavailable"}
            with fixture.connect() as conn:
                conn.execute(
                    "UPDATE evidence.items SET access_compartments=%s WHERE evidence_id=%s",
                    (acl, citation),
                )
            status, restored = await request(app, safe, saved)
            assert status == 200 and restored["segments"] == result["segments"]
            assert len(calls) == 2

        asyncio.run(exercise())

    monkeypatch.setattr(preview.uvicorn, "run", serve)
    preview.main()
    host = json.loads((tmp_path / "calls/host.json").read_text())
    assert host["transport"].startswith("codex-cli:")
    assert json.loads((tmp_path / "calls/usage.json").read_text())["physical_calls"] == 2
    # An API-sealed fixture cannot silently become a new CLI allowance.
    host["transport"] = "openai-responses; non-Product=codex-cli:xhigh"
    (tmp_path / "calls/host.json").write_text(json.dumps(host))
    preserved = {p.name: p.read_bytes() for p in (tmp_path / "calls").glob("*.json")}
    monkeypatch.setattr(sys, "argv", [*sys.argv, "--resume-ask"])
    with pytest.raises(SystemExit, match="2"):
        preview.main()
    assert {p.name: p.read_bytes() for p in (tmp_path / "calls").glob("*.json")} == preserved
    assert len(calls) == 2
