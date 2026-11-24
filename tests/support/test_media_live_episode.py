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
    (path / "employee-private.json").write_text(
        json.dumps({"facts": ["R-41 records 15.5 metric tonnes; original not supplied."]})
    )
    (path / "expected-private.json").write_text(
        json.dumps({"purpose": "Provider-forbidden control; complete native lifecycle"})
    )
    return path


def test_changed_original_blocks_admission(tmp_path):
    original = fixtures(tmp_path / "originals")
    episode.fingerprint(original)
    (original / episode.NAMES[0]).write_bytes(b"changed")
    with pytest.raises(PermissionError, match="changed"):
        episode.fingerprint(original)


def test_employee_sees_actual_question_and_private_notes_only(tmp_path):
    from types import SimpleNamespace

    original = fixtures(tmp_path / "originals")

    class Employee:
        def _run_structured_stage(self, **kwargs):
            assert '"question": "Where is the receiving record?"' in kwargs["prompt"]
            assert "R-41 records 15.5 metric tonnes" in kwargs["prompt"]
            assert kwargs["stage_slug"] == "synthetic-employee-reply"
            return json.dumps(
                {
                    "response_text": "I checked R-41; it records 15.5 metric tonnes. I have not supplied the original.",
                    "answerable": True,
                    "limits": "Attributed source only",
                }
            ).encode()

    answer = episode.employee_reply(
        Employee(), SimpleNamespace(question="Where is the receiving record?"), original
    )
    assert answer.answerable and "15.5 metric tonnes" in answer.response_text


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
    for change in ("missing", "failed", "stale", "private_notes"):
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
        if change == "private_notes":
            (original / "employee-private.json").write_text('{"facts":["changed"]}')
        with pytest.raises((PermissionError, FileNotFoundError)):
            episode.EpisodeGate(native, preflight, original)()
    assert not (tmp_path / "calls").exists()


def test_actual_setup_and_authenticated_media_save_need_no_models(connection_factory, tmp_path):
    from datetime import UTC, datetime

    from fyralis.connectors import LocalRawObjectStore

    app, owner, actor = episode.setup(
        connection_factory, LocalRawObjectStore(tmp_path / "objects"), datetime.now(UTC)
    )
    assert episode.snapshot(app, owner)["entries"] == []
    assert all(
        c.complete for c in app.reconciliation_store.coverage(episode.TENANT, episode.PROCESSOR)
    )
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


def test_manual_state_fixture_really_leaves_its_source_unprocessed(connection_factory, tmp_path):
    from datetime import UTC, datetime

    from fyralis.connectors import LocalRawObjectStore
    from tests.capabilities.test_inquiry_loop import observed

    app, owner, actor = episode.setup(
        connection_factory, LocalRawObjectStore(tmp_path / "raw"), datetime.now(UTC)
    )
    source, _ = observed(
        app,
        episode.PROCESSOR,
        owner,
        "CementCo: Maya handles bill checks.",
        "coverage-diagnostic",
        (actor,),
    )
    assert any(
        not c.complete for c in app.reconciliation_store.coverage(episode.TENANT, episode.PROCESSOR)
    )
    with connection_factory() as c:
        routes = c.execute(
            "SELECT status FROM evidence.route_outbox WHERE tenant_id=%s AND evidence_id=%s AND semantic_route='assimilate'",
            (str(episode.TENANT), str(source.evidence_id)),
        ).fetchall()
    assert routes and all(r[0] != "published" for r in routes)


def test_failed_episode_keeps_owned_database_for_missing_proof(tmp_path, monkeypatch):
    import psycopg

    original = fixtures(tmp_path / "originals")
    native, audit, preflight = (
        tmp_path / n for n in ("native.json", "audit.json", "preflight.json")
    )
    closure = source_files(episode.ROOT)
    episode.save(
        native,
        {
            "schema_version": "human-inquiry-native-proof-v1",
            "checks": dict.fromkeys(CHECKS, True),
            "source_files": closure,
            "purpose": "Provider-forbidden control only",
        },
    )
    episode.save(audit, {"exit_code": 0, "source_files": closure})
    episode.save(
        preflight,
        {
            "passed": True,
            "source_files": closure,
            "fingerprint": episode.fingerprint(original),
        },
    )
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
        result = episode.run(
            original, tmp_path / "episode", native, audit, preflight, authorized=True
        )
        assert not result["completed"] and result["allowance_closed"]
        assert result["retained_databases"] == owned[0].owned
        with psycopg.connect(dbname="postgres") as c:
            assert c.execute(
                "SELECT oid FROM pg_database WHERE datname=%s", (owned[0].owned[0]["database"],)
            ).fetchone() == (owned[0].owned[0]["oid"],)
    finally:
        # Test-only cleanup after the retention assertion; the runner itself must retain it.
        if owned and owned[0].owned:
            with psycopg.connect(dbname="postgres") as c:
                present = c.execute(
                    "SELECT 1 FROM pg_database WHERE datname=%s", (owned[0].owned[0]["database"],)
                ).fetchone()
            if present:
                owned[0].retire()


@pytest.mark.parametrize("state_owner", ["company", "person"])
def test_raw_media_to_actual_question_text_reply_cited_answer_and_cold(
    connection_factory, tmp_path, monkeypatch, state_owner
):
    from types import SimpleNamespace

    from fyralis.app.media_reading import CliMediaReader
    from fyralis.providers.conversation_usage import ConversationBudget
    from fyralis.semantic_loop import (
        AnswerCall,
        AnswerSegment,
        SearchCall,
        SemanticToolName,
        SemanticTurnResponse,
    )
    from scripts.company_human_processing import install_processing
    from scripts.serve_company_preview import compose_company_profile
    from tests.capabilities.test_human_inquiry_loop import HumanLearning
    from tests.capabilities.test_media_inquiry_loop import GroupIntake
    from tests.connectors.test_media_reading_core import (
        FakeMediaTransport,
        FakeSpeechTransport,
        visual_reply,
    )

    original = fixtures(tmp_path / "originals")
    closure = source_files(episode.ROOT)
    native, audit, preflight = (
        tmp_path / n for n in ("native.json", "audit.json", "preflight.json")
    )
    episode.save(
        native,
        {
            "schema_version": "human-inquiry-native-proof-v1",
            "checks": dict.fromkeys(CHECKS, True),
            "source_files": closure,
            "purpose": "Provider-forbidden full driver control",
        },
    )
    episode.save(audit, {"exit_code": 0, "source_files": closure})
    episode.save(
        preflight,
        {"passed": True, "source_files": closure, "fingerprint": episode.fingerprint(original)},
    )
    models = []

    class Model:
        def __init__(self):
            self.model_version = "authored-driver"
            self.learning, self.intake = HumanLearning(), GroupIntake()
            self.intake.company_name = "Maya" if state_owner == "person" else "CementCo"
            self.employee_question = None
            models.append(self)

        def run_learning_pass_with_tools(self, *args, **kwargs):
            return self.learning.run_learning_pass_with_tools(*args, **kwargs)

        def propose_atomic_joint_batch(self, *args, **kwargs):
            return self.intake.propose_atomic_joint_batch(*args, **kwargs)

        def __getattr__(self, name):
            return (
                getattr(self.learning, name)
                if hasattr(self.learning, name)
                else getattr(self.intake, name)
            )

        def _run_structured_stage(self, **kwargs):
            self.employee_question = kwargs["prompt"]
            return json.dumps(
                {
                    "response_text": "CementCo: Maya reports checking R-41:15.5 metric tonnes. The original is not supplied; payment remains unknown.",
                    "answerable": True,
                    "limits": "Authored control",
                }
            ).encode()

        def deliberate(self, turn):
            items = [
                *turn.context.visible_evidence,
                *(e for s in turn.search_results for e in s.results.visible_evidence),
            ]
            if not items or SemanticToolName.ANSWER not in turn.allowed_tools:
                return SemanticTurnResponse(calls=(SearchCall(questions=("CementCo B-017",)),))
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text="Authored control: " + items[0].content,
                                factual=True,
                                citation_handles=(items[0].handle,),
                            ),
                        ),
                        coverage_statement="Mechanical control",
                    ),
                )
            )

    def start(connect, config, **kwargs):
        def reader(**kw):
            return CliMediaReader(
                transport=FakeMediaTransport(lambda r: visual_reply(len(r["files"]))),
                speech=FakeSpeechTransport(
                    lambda r: {
                        "units": [
                            {
                                "unit": 1,
                                "coverage": "limited",
                                "limitations": ["Authored"],
                                "fragments": [
                                    {
                                        "kind": "text",
                                        "text": "CementCo: Maya reports an unchecked delivery quantity; approval is unknown.",
                                    }
                                ],
                            }
                        ]
                    }
                ),
                **kw,
            )

        policy = kwargs["operators"][0][0].policy
        model = Model()
        _app, loop = install_processing(
            connect,
            config,
            model=model,
            gate=kwargs["gate"],
            compose=compose_company_profile,
            record=lambda _: None,
            media_reader_factory=reader,
            human_inquiry_authorizer=policy.human_inquiry_authorizer,
        )
        return (
            SimpleNamespace(
                budget=ConversationBudget(calls=8, input_bytes=20000000, input_tokens=3000000),
                save_budget=lambda: None,
                close=lambda: None,
            ),
            model,
            loop,
        )

    monkeypatch.setattr(episode, "start_processing", start)
    output = tmp_path / "episode"
    result = {}
    try:
        result = episode.run(original, output, native, audit, preflight, authorized=True)
        assert result["completed"], result.get("failure")
        assert result["cold_recovery"]["saved_answer_reauthorized"]
        assert result["usage"]["physical_calls"] == 0
        assert result["question"]["question"] in models[0].employee_question
        need = models[0].learning.contexts[-1].human_need
        assert need.answered_question == result["question"]["question"]
        assert need.answer_evidence_id == result["answer_saved"]["evidence_id"]
        assert (
            not need.answer_evidence_ids
        )  # New singleton reply must not inherit prior media members.
        assert all(
            c["complete"] for c in json.loads((output / "coverage-after-answer.json").read_text())
        )
    finally:
        # Explicit test-only resource retirement even when the control catches a regression.
        for item in result.get("retained_databases", ()):
            db = episode.Database(output / "test-cleanup")
            db.owned = [item]
            db.retire()
