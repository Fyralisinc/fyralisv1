"""Cheap runner admission and actual save-only API smoke; no provider executable."""

import asyncio
import json

import httpx2 as httpx
import pytest

from fyralis.app import GoalHostPolicy
from fyralis.app.human_inquiry_qualification import CHECKS, source_files
from fyralis.app.media_contributions import MediaSubmission
from fyralis.product.human_inquiries import ProductHumanInquiryHttpApp
from tests.connectors.test_media_reading_core import audio, image, pdf
from tests.support import run_media_live_episode as episode


def fixtures(path):
    path.mkdir()
    entries = []
    for name, data in zip(episode.NAMES, (audio(), image(), pdf(2)), strict=True):
        (path / name).write_bytes(data)
        entries.append({"name": name, "sha256": episode.hashlib.sha256(data).hexdigest()})
    (path / "manifest.json").write_text(json.dumps({"fixtures": entries}))
    return path


def test_changed_original_blocks_admission(tmp_path):
    original = fixtures(tmp_path / "originals")
    episode.fingerprint(original)
    (original / episode.NAMES[0]).write_bytes(b"changed")
    with pytest.raises(PermissionError, match="changed"):
        episode.fingerprint(original)


def test_preflight_gate_refuses_missing_failed_or_foreign_before_allowance(tmp_path, monkeypatch):
    original = fixtures(tmp_path / "originals")
    native = tmp_path / "native.json"
    preflight = tmp_path / "preflight.json"
    native.write_text(
        json.dumps(
            {
                "schema_version": "human-inquiry-native-proof-v1",
                "checks": dict.fromkeys(CHECKS, True),
                "source_files": source_files(episode.ROOT),
            }
        )
    )
    for change in ("missing", "failed", "stale"):
        if change != "missing":
            preflight.write_text(
                json.dumps(
                    {
                        "passed": change != "failed",
                        "source_files": {} if change == "stale" else source_files(episode.ROOT),
                        "fingerprint": episode.fingerprint(original),
                    }
                )
            )
        with pytest.raises((PermissionError, FileNotFoundError)):
            episode.EpisodeGate(native, preflight, original)()
    assert not (tmp_path / "calls").exists()


def test_actual_setup_and_authenticated_media_save_need_no_models(connection_factory, tmp_path):
    from datetime import UTC, datetime

    from fyralis.connectors import LocalRawObjectStore

    app, owner, actor = episode.setup(
        connection_factory, LocalRawObjectStore(tmp_path / "objects"), datetime.now(UTC)
    )
    assert episode.snapshot(app, owner)["entries"]
    policy = GoalHostPolicy(
        principal=episode.EMPLOYEE,
        actor_object_id=actor.object_id,
        human_report_owner_object_ids=frozenset({owner.object_id}),
    )
    app.human_inquiries._authorizer = policy.human_inquiry_authorizer
    api = ProductHumanInquiryHttpApp(
        app.human_inquiries,
        authenticate=lambda _: episode.EMPLOYEE,
        report_owner_object_ids=frozenset({owner.object_id}),
    )

    async def exercise():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=api), base_url="http://synthetic"
        ) as client:
            assert (
                await client.put("/media/uploads/voice-smoke", content=audio())
            ).status_code == 200
            request = MediaSubmission(
                command_id="save-smoke",
                kind="report",
                upload_ids=("voice-smoke",),
                owner_object_id=owner.object_id,
            )
            response = await client.post(
                "/media/contributions",
                content=request.model_dump_json(),
                headers={"Content-Type": "application/json"},
            )
            assert response.status_code == 200, response.text
            assert response.json()["state"] == "queued" and response.json()["evidence_ids"] == []

    asyncio.run(exercise())


def test_failed_episode_keeps_owned_database_for_missing_proof(tmp_path, monkeypatch):
    import psycopg

    original = fixtures(tmp_path / "originals")
    native, audit, preflight = (tmp_path / n for n in ("native.json", "audit.json", "preflight.json"))
    closure = source_files(episode.ROOT)
    episode.save(native, {
        "schema_version": "human-inquiry-native-proof-v1", "checks": dict.fromkeys(CHECKS, True),
        "source_files": closure, "purpose": "Provider-forbidden control only",
    })
    episode.save(audit, {"exit_code": 0, "source_files": closure})
    episode.save(preflight, {
        "passed": True, "source_files": closure, "fingerprint": episode.fingerprint(original),
    })
    owned = []

    class Database(episode.Database):
        def __init__(self, *args):
            super().__init__(*args)
            owned.append(self)

    def fail_before_models(*args, **kwargs):
        raise RuntimeError("controlled incomplete proof; no model contact")

    monkeypatch.setattr(episode, "Database", Database)
    monkeypatch.setattr(episode, "start_processing", fail_before_models)
    try:
        result = episode.run(original, tmp_path / "episode", native, audit, preflight, authorized=True)
        assert not result["completed"] and result["allowance_closed"]
        assert result["retained_databases"] == owned[0].owned
        with psycopg.connect(dbname="postgres") as c:
            assert c.execute("SELECT oid FROM pg_database WHERE datname=%s", (
                owned[0].owned[0]["database"],
            )).fetchone() == (owned[0].owned[0]["oid"],)
    finally:
        # Test-only cleanup after the retention assertion; the runner itself must retain it.
        if owned and owned[0].owned:
            with psycopg.connect(dbname="postgres") as c:
                present = c.execute("SELECT 1 FROM pg_database WHERE datname=%s", (
                    owned[0].owned[0]["database"],
                )).fetchone()
            if present:
                owned[0].retire()
