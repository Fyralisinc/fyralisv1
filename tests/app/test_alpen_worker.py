"""Exercise the exact future worker. HTTP/CLI inference boundaries are replaced."""

import json
from urllib.error import HTTPError

import pytest

from fyralis.foundation import TenantId
from fyralis.providers import CodexCliProvider, openai_embeddings
from scripts import alpen_worker as worker
from tests.support.app_shared_identity_batch import CONFIG, staged


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-only")

    def forbidden(*args, **kwargs):
        raise AssertionError("test attempted external network")

    monkeypatch.setattr(openai_embeddings, "urlopen", forbidden)
    monkeypatch.setattr(openai_embeddings.time, "sleep", lambda _: None)


class Response:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def read(self):
        return json.dumps(
            {"model": "text-embedding-3-small", "data": [{"index": 0, "embedding": [1.0] * 512}]}
        ).encode()


def test_worker_retry_charges_every_physical_attempt_and_stops_at_budget(tmp_path, monkeypatch):
    embedding = worker.RecordedEmbeddings(tmp_path)
    hits = []

    def request(*args, **kwargs):
        hits.append(1)
        if len(hits) == 1:
            raise HTTPError("url", 429, "private", {}, None)
        return Response()

    monkeypatch.setattr(openai_embeddings, "urlopen", request)
    assert len(embedding.embed(("hello",))) == 1
    assert embedding.calls == len(hits) == 2
    assert embedding.tokens == 2
    embedding.calls = 64
    with pytest.raises(RuntimeError, match="physical_budget"):
        embedding.embed(("hello",))
    assert len(hits) == 2
    events = [
        json.loads(line) for line in (tmp_path / "embedding-calls.jsonl").read_text().splitlines()
    ]
    assert events[1]["error"] == "OpenAI embeddings HTTP 429"
    assert events[-1]["physical_calls"] == 2


def test_worker_second_call_is_blocked_and_repair_request_preserved(tmp_path, monkeypatch):
    hits = []

    def response(*args, **kwargs):
        hits.append(1)
        return b"{}"

    monkeypatch.setattr(CodexCliProvider, "_run_structured_stage", response)
    model = worker.RecordedProvider(tmp_path)
    model._run_structured_stage(prompt="first", schema={}, stage_slug="atomic-joint-batch")
    with pytest.raises(RuntimeError, match="repair_paused"):
        model._run_structured_stage(
            prompt="precise repair", schema={}, stage_slug="atomic-joint-proposal-review"
        )
    assert len(hits) == model.calls == 1
    assert worker.read(tmp_path / "blocked-request.json")["prompt"] == "precise repair"
    assert worker.read(tmp_path / "repair-stop.json")["executed_repair_calls"] == 0


@pytest.mark.parametrize("change", [None, "request", "response", "stage"])
def test_saved_response_replay_is_exact_or_fails_before_provider(tmp_path, monkeypatch, change):
    response = tmp_path / "saved.json"
    response.write_bytes(b"{}")
    spec = {
        "stage": "review",
        "request_sha256": worker.request_digest("same", {}),
        "response": str(response),
        "response_sha256": worker.digest(response),
    }

    def forbidden(*args, **kwargs):
        raise AssertionError("replay reached provider")

    monkeypatch.setattr(CodexCliProvider, "_run_structured_stage", forbidden)
    model = worker.RecordedProvider(tmp_path, replay=spec, call_cap=0)
    if change == "response":
        response.write_bytes(b'{"changed":true}')
    kwargs = {
        "prompt": "different" if change == "request" else "same",
        "schema": {},
        "stage_slug": "other" if change == "stage" else "review",
    }
    if change:
        with pytest.raises(RuntimeError, match="mismatch"):
            model._run_structured_stage(**kwargs)
    else:
        assert model._run_structured_stage(**kwargs) == b"{}"
        with pytest.raises(RuntimeError, match="repair_paused"):
            model._run_structured_stage(**kwargs)
    assert model.calls == 0


@pytest.mark.parametrize("failure", [None, "provider", "preparation", "publication"])
def test_actual_worker_native_pipeline_and_failure_receipts(
    tmp_path, monkeypatch, connection_factory, failure
):
    tenant = TenantId(worker.TENANT)
    _app, ids, _viewer = staged(
        connection_factory, tenant, ("Start Project Lantern, a continuing project.",)
    )
    with connection_factory() as connection:
        connection.execute("UPDATE evidence.route_outbox SET identity_ready=true")
        routes = [
            row[0] for row in connection.execute("SELECT event_id FROM evidence.route_outbox")
        ]
    batch = {"ordinal": 1, "evidence_ids": [str(i) for i in ids], "route_event_ids": routes}
    hits = []

    def response(*args, **kwargs):
        hits.append(1)
        if failure == "provider":
            raise TimeoutError("injected provider timeout")
        return json.dumps(
            {
                "result": {
                    "identity_batch": {
                        "sources": [
                            {
                                "source": "S1",
                                "decisions": {
                                    "proposals": [
                                        {
                                            "action": "create",
                                            "decision_key": "I1",
                                            "subject": "Project Lantern",
                                            "targets": [],
                                            "local_id": "N1",
                                            "name": "Project Lantern",
                                            "kind": "project",
                                            "support": [],
                                            "reason": "Continuing project.",
                                            "author_fallback": False,
                                        }
                                    ]
                                },
                            }
                        ],
                        "finish": True,
                    },
                    "response": {
                        "kind": "finalize",
                        "objects": [],
                        "goal_updates": [],
                        "open_investigations": [],
                        "investigation_decisions": [],
                    },
                }
            }
        ).encode()

    monkeypatch.setattr(CodexCliProvider, "_run_structured_stage", response)
    if failure == "preparation":

        def missing(*args, **kwargs):
            raise ValueError("embedding credential unavailable")

        monkeypatch.setattr(worker, "RecordedEmbeddings", missing)
    if failure == "publication":
        actual = worker.published
        n = []

        def inexact(connect):
            n.append(1)
            return actual(connect) | ({"unexpected-route"} if len(n) > 1 else set())

        monkeypatch.setattr(worker, "published", inexact)
    if failure:
        with pytest.raises((RuntimeError, TimeoutError, ValueError)):
            worker.run_batch(tmp_path, batch, CONFIG, connection_factory)
        summary = worker.read(tmp_path / "batch-0001/recovery-summary.json")
        assert summary["physical_calls"] == (0 if failure == "preparation" else 1)
        assert (
            summary["stage"]
            == {
                "preparation": "embedding_construction",
                "provider": "assimilation",
                "publication": "publication_verification",
            }[failure]
        )
        assert worker.read(tmp_path / "progress.json")["status"] == "failed"
    else:
        worker.run_batch(tmp_path, batch, CONFIG, connection_factory)
        summary = worker.read(tmp_path / "batch-0001/execution-summary.json")
        assert summary["exact_route_publication"]
        assert summary["expected_routes"] == summary["published_routes"] == len(routes)
        assert summary["physical_calls"] == 1 and summary["repair_requests"] == 0
    with pytest.raises(FileExistsError):
        worker.run_batch(tmp_path, batch, CONFIG, connection_factory)


def test_notification_error_does_not_mask_exit(tmp_path, monkeypatch):
    def missing(*args, **kwargs):
        raise FileNotFoundError("no desktop")

    monkeypatch.setattr(worker.subprocess, "run", missing)
    worker.notify_exit(tmp_path, "failed")
    assert "desktop_delivery_failed" in (tmp_path / "notifications.jsonl").read_text()


def test_failure_report_preserves_precise_scope_without_source_text(tmp_path):
    folder = tmp_path / "batch-0001"
    folder.mkdir()
    packet = {
        "issues": ["object_state_visible_target_support_only"],
        "editable_rows": {"object_sections": [{"index": 1}]},
        "affected_source_evidence": [{"content": "private source"}],
    }
    worker.write(
        folder / "blocked-request.json",
        {
            "prompt": "PROPOSAL_REVIEW_JSON_BEGIN\n"
            + json.dumps(packet)
            + "\nPROPOSAL_REVIEW_JSON_END"
        },
    )
    worker.write(
        folder / "failure.json",
        {"physical_calls": 1, "repair_requests": 1, "message": "repair_paused"},
    )
    worker.write(folder / "repair-stop.json", {"stage": "atomic-joint-proposal-review"})
    worker.append(folder / "host-phases.jsonl", {"phase": "admission", "succeeded": False})
    report = worker.failure_summary(folder)
    assert report["affected_scope"]["editable_rows"]["object_sections"] == [{"index": 1}]
    assert report["failed_host_phase"] == "admission"
    assert "private source" not in json.dumps(report)


def test_worker_stops_at_canary_limit_without_losing_remaining_plan(tmp_path, monkeypatch):
    manifest = {
        "database": "unused",
        "configuration": CONFIG.model_dump(mode="json"),
        "batches": [{"ordinal": n} for n in (153, 154, 155)],
        "through_batch": 153,
    }
    monkeypatch.setattr(worker, "verify_bundle", lambda _: manifest)
    calls = []
    monkeypatch.setattr(
        worker, "run_batch", lambda _, batch, *args, **kwargs: calls.append(batch["ordinal"])
    )
    monkeypatch.setattr(worker, "notify_exit", lambda *args: None)
    worker.run(tmp_path)
    assert calls == [153]
    assert worker.read(tmp_path / "progress.json") == {"status": "complete", "through_batch": 153}
    assert len(manifest["batches"]) == 3
