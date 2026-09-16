import json
import threading
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer

import pytest

from demo.rook.server import (
    LiveAnswerer,
    Questions,
    build_recording,
    handler,
    load_recording,
    public_source,
)


def test_recorded_answers_resolve_to_original_public_sources():
    recording = load_recording()
    assert len(recording["cases"]) == 6
    assert len(recording["sources"]) == 41
    assert recording["cases"][5]["quality"] == "Requested quotation was not found"
    assert "41%" in " ".join(s["text"] for s in recording["cases"][4]["segments"])
    for case in recording["cases"]:
        for segment in case["segments"]:
            assert not segment["factual"] or segment["citations"]
            assert all(c["evidence_id"] in recording["sources"] for c in segment["citations"])


def test_source_projection_refuses_restricted_data():
    with pytest.raises(ValueError, match="compartmented"):
        public_source({"access_compartments": ["security"]})


def test_live_questions_cannot_target_original_database(tmp_path):
    with pytest.raises(ValueError, match="isolated"):
        LiveAnswerer("fyralis_rook238_d6f74275d6", tmp_path / "receipts")
    assert not (tmp_path / "receipts").exists()


def test_duplicate_submission_and_concurrent_clicks_do_not_double_spend():
    entered, release = threading.Event(), threading.Event()
    calls = []

    def ask(key, question):
        calls.append((key, question))
        entered.set()
        assert release.wait(5)
        return {"segments": []}

    jobs = Questions(ask)
    key = "e5709cc8-68e9-47e2-a37b-eacb2dcc1e55"
    try:
        assert jobs.submit(key, "What changed?") == key
        assert entered.wait(2)
        assert jobs.submit(key, "What changed?") == key
        with pytest.raises(ValueError):
            jobs.submit(key, "Another question")
        with pytest.raises(RuntimeError):
            jobs.submit("5d4fbcb1-de3f-46bc-b6dc-aa1de5e50d27", "Another question")
        assert len(calls) == 1
    finally:
        release.set()


def test_http_allowlist_and_origin_block_before_model_submission():
    calls = []
    jobs = Questions(lambda *args: calls.append(args))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler(load_recording(), jobs))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    connection = HTTPConnection("127.0.0.1", server.server_port)
    try:
        for path in ["/", "/app.js", "/styles.css", "/api/demo"]:
            connection.request("GET", path)
            r = connection.getresponse()
            assert r.status == 200
            r.read()
        connection.request("GET", "/../../pyproject.toml")
        r = connection.getresponse()
        assert r.status == 404
        r.read()
        body = json.dumps({"id": "e5709cc8-68e9-47e2-a37b-eacb2dcc1e55", "question": "hello"})
        connection.request(
            "POST",
            "/api/questions",
            body,
            {"Content-Type": "application/json", "Origin": "https://untrusted.example"},
        )
        r = connection.getresponse()
        assert r.status == 403
        r.read()
        connection.request("GET", "/api/demo", headers={"Host": "untrusted.example"})
        r = connection.getresponse()
        assert r.status == 403
        r.read()
        assert calls == []
    finally:
        connection.close()
        server.shutdown()
        server.server_close()
        thread.join()


def test_packaged_recording_preserves_all_original_answers_and_citations():
    packaged = load_recording()
    projected = build_recording()
    assert {k: v for k, v in packaged.items() if k != "qa_manifest_sha256"} == projected
