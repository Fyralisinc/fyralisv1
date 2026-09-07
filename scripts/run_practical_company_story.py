"""Resumable width-20 story with practical context, real embeddings and retained failures."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import traceback
import uuid
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg import sql

from fyralis.evaluation.learning_meaning_fixture import fixture_output
from fyralis.providers import OpenAIEmbeddingTransport
from fyralis.semantic_loop import RunCapability
from scripts import run_changing_company_story as story
from scripts.run_story_stage_continuation import sha, write

ROOT = story.ROOT / "artifacts/evaluation/practical-company-story-v1"


class Embeddings:
    model_id = OpenAIEmbeddingTransport.model_id
    model_digest = OpenAIEmbeddingTransport.model_digest
    dimensions = 512

    def __init__(self, run):
        self.run = run
        self.calls = len(list(run.glob("embedding-*.json")))
        self.transport = OpenAIEmbeddingTransport()

    def embed(self, texts):
        self.calls += 1
        path = self.run / f"embedding-{self.calls:04}.json"
        record = dict(texts=texts, model=self.model_id, dimensions=self.dimensions)
        write(path, record)
        vectors = self.transport.embed(texts)
        write(path, {**record, "vectors": vectors})
        return vectors


class LearningControl(story.StoryLearningControl):
    def test_learning_hypothesis(self, request):
        if request.target_entry_version_id and len(request.trajectories) < 3:
            cases = request.trajectories
            return fixture_output(request,
                decision="investigation",
                grounding_trajectory_ids=tuple(c.trajectory_id for c in cases),
                basis_entry_version_ids=tuple(e.entry_version_id for c in cases for e in c.entries),
                proposal=story.LearningProposal(
                    target_entry_version_id=request.target_entry_version_id,
                    text="The prior comparison needs more independent current review histories.",
                    resolution_test=(
                        "Compare current ownership and durations across independent reviews."
                    ),
                ),
                reason="Scripted preflight explicitly accounts for the challenged target.",
            )
        return super().test_learning_hypothesis(request)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--preflight", type=Path)
    parser.add_argument("--resume", type=Path)
    args = parser.parse_args()
    live = args.authorize_live
    digest = story.source_digest()
    if live and not args.resume:
        assert args.preflight is not None
        proof = json.loads(args.preflight.read_text())
        assert proof["completed"] and proof["runtime_digest"] == digest
    run = args.resume or ROOT / (
        ("live-" if live else "preflight-") + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    )
    run.mkdir(parents=True, exist_ok=bool(args.resume))
    config = story.CorpusExecutionConfig(
        assimilation_batch_size=20,
        bootstrap_max_characters=100_000,
        search_max_results=100,
        search_max_characters=100_000,
        max_search_rounds=3,
        search_before_finalization=True,
        provider_id="practical-company-story-v1",
        model_version="gpt-5.6-sol",
        live_model_enabled=True,
        reasoning_effort="medium",
        provider_timeout_seconds=300,
        physical_call_limit=1_000_000,
    )
    # CompanyYear's identity requires a positive accounting ceiling. Transport has no total cap.
    if args.resume:
        archive = run / ("before-resume-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ"))
        archive.mkdir()
        for name in ("frozen.json", "state.json", "receipt.json", "manifest.json", "latest.dump"):
            if (run / name).exists():
                shutil.copyfile(run / name, archive / name)
        frozen = json.loads((run / "frozen.json").read_text())
        database = frozen["database"]
        assert frozen["config"] == config.model_dump(mode="json")
        old = json.loads((run / "state.json").read_text())
        story.append(
            run / "recoveries.jsonl",
            dict(old_digest=old["runtime_digest"], new_digest=digest, cursor=old["next_ordinal"]),
        )
        write(run / f"state-before-resume-{datetime.now(UTC).strftime('%H%M%S')}.json", old)
        write(run / "state.json", {**old, "runtime_digest": digest})
    else:
        database = "fyralis_practical_story_" + uuid.uuid4().hex[:12]
        write(
            run / "frozen.json",
            dict(
                database=database,
                runtime_digest=digest,
                config=config.model_dump(mode="json"),
                live=live,
                transport_call_limit=None,
            ),
        )
        with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    url = "postgresql:///" + database

    def connect():
        return psycopg.connect(url)

    with connect() as conn:
        story.apply_migrations(conn)
    transport = story.RecordingTransport(run, limit=float("inf") if live else 0)
    transport.calls = len(list(run.glob("physical-*")))
    provider = (
        story.CodexCliProvider(
            story.CodexCliConfig(
                model="gpt-5.6-sol", reasoning_effort="medium", timeout_seconds=300
            ),
            runner=transport,
        )
        if live
        else None
    )
    model = story.RecordingModel(
        provider or story.StorySemanticControl(),
        provider or LearningControl(),
        run / "model-calls.jsonl",
        live,
    )
    if args.resume:
        model.calls = sum(
            json.loads(line).get("event") == "started"
            for line in model.path.read_text().splitlines()
        )
    embeddings = Embeddings(run) if live else None
    corpus = story.LongHorizonMaterializedCorpus.model_validate_json(
        (story.CORPUS / "manifest.json").read_text()
    )
    company = corpus.companies[0]
    for asset in (
        company.sources,
        company.entities,
        company.signals,
        company.native_records,
        company.oracle,
        company.checkpoints,
        corpus.native_profiles,
    ):
        assert sha(story.CORPUS / asset.path) == asset.sha256
    questions = json.loads((story.CORPUS / "questions.json").read_text())
    execution = dict(
        runtime_digest=digest,
        database_identity=hashlib.sha256(url.encode()).hexdigest(),
        state_path=run / "state.json",
        execution_id=(frozen.get("execution_id", run.name) if args.resume else run.name),
        journal_path=run / "events.jsonl",
    )
    completed = False
    failure = None
    state = None
    print(json.dumps(dict(run=str(run), database=database, live=live)), flush=True)
    try:
        for batch in range(1, 9):
            executor = story.CompanyYearCorpusExecutor.compose(
                connect,
                config=config,
                model=model,
                scientific_learning_model=model,
                normal_write_capabilities=frozenset(
                    {RunCapability.SEARCH, RunCapability.OBJECT_STATE}
                ),
                state_embedding_transport=embeddings,
            )
            checkpoint = run / f"checkpoint-{batch}.json"
            if not checkpoint.exists():
                if batch == 6:
                    cursor = json.loads((run / "state.json").read_text())["next_ordinal"]
                    if cursor == 101:
                        executor.execute_runtime(
                            story.CORPUS, corpus, company, (), max_records=1, **execution
                        )
                target = batch * 20 + 1 + (batch >= 6)
                cursor = (
                    json.loads((run / "state.json").read_text())["next_ordinal"]
                    if (run / "state.json").exists()
                    else 1
                )
                state = executor.execute_runtime(
                    story.CORPUS,
                    corpus,
                    company,
                    (),
                    max_records=max(0, target - cursor),
                    **execution,
                )
                snapshot = story.inspect_database(connect, state.tenant_id)
                assert len(snapshot["batches"]) == batch and all(
                    b["status"] == "complete" and b["members"] == 20 for b in snapshot["batches"]
                ), "Write stage did not complete its width-20 batch"
                assert state.next_ordinal == target, "Write stage stopped before checkpoint"
                write(checkpoint, {"batch": batch, **snapshot})
                story.dump_postgres_database(url, run / f"checkpoint-{batch}.dump")
                (run / f"checkpoint-{batch}-state.json").write_bytes(
                    (run / "state.json").read_bytes()
                )
            else:
                # Questions need only the existing execution and tenant identity.
                from types import SimpleNamespace

                state = SimpleNamespace(**json.loads((run / "state.json").read_text()))
            for question in (q for q in questions if q["batch"] == batch):
                answer_path = run / (question["id"] + "-answer.json")
                if answer_path.exists():
                    continue
                q = {**question, "bootstrap_max_characters": 100_000}
                record = {**q, "answered": False}
                try:
                    answer = story.ask_question(executor, state, q, config)
                    before = (model.calls, 0 if embeddings is None else embeddings.calls)
                    replay = story.ask_question(
                        executor, state, q, config, snapshot=answer.snapshot
                    )
                    assert replay.replayed and before == (
                        model.calls,
                        0 if embeddings is None else embeddings.calls,
                    )
                    record.update(
                        answered=True, answer=answer.model_dump(mode="json"), replay_call_free=True
                    )
                except Exception as error:
                    record.update(error=repr(error), traceback=traceback.format_exc())
                write(answer_path, record)
                story.append(run / "answers.jsonl", record)
                if question["id"] == "Q5-public":
                    packets = [
                        r["prompt"]
                        for r in model.requests
                        if r["stage"] == "question"
                        and r["request"]["context"]["trigger"].get("question") == q["question"]
                    ]
                    assert all(
                        "ORBIT-PRIVATE-714" not in p and "February 14" not in p for p in packets
                    ), "Private Evidence leaked to public QA"
            print(
                json.dumps(
                    dict(
                        batch=batch,
                        state_complete=True,
                        calls=model.calls,
                        embedding_calls=0 if embeddings is None else embeddings.calls,
                    )
                ),
                flush=True,
            )
        before = (model.calls, 0 if embeddings is None else embeddings.calls)
        replay = executor.execute_runtime(story.CORPUS, corpus, company, (), **execution)
        assert replay.next_ordinal == 162 and before == (
            model.calls,
            0 if embeddings is None else embeddings.calls,
        )
        completed = True
    except Exception as error:
        failure = dict(error=repr(error), traceback=traceback.format_exc())
        story.append(run / "failures.jsonl", failure)
    finally:
        story.dump_postgres_database(url, run / "latest.dump")
        receipt = dict(
            completed=completed,
            failure=failure,
            runtime_digest=digest,
            source_unchanged=story.source_digest() == digest,
            physical_calls=transport.calls,
            embedding_calls=0 if embeddings is None else embeddings.calls,
            database=database,
            database_preserved=True,
            config=config.model_dump(mode="json"),
        )
        write(run / "receipt.json", receipt)
        write(
            run / "manifest.json",
            {
                str(p.relative_to(run)): sha(p)
                for p in run.rglob("*")
                if p.is_file() and p.name != "manifest.json"
            },
        )
        print(json.dumps(receipt), flush=True)
    return 0 if completed else 1


if __name__ == "__main__":
    raise SystemExit(main())
