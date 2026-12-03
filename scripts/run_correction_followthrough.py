"""Bounded native-correction continuation from the immutable story B5 checkpoint."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import traceback
import uuid
from datetime import UTC, datetime

import psycopg
from psycopg import sql

from fyralis.semantic_loop import learning_compat
from fyralis_evaluation.companyyear import CorpusExecutionState
from scripts import run_changing_company_story as story
from scripts.background_learning_checkpoints import execute_checkpoint
from scripts.postgres_tools import required_executable
from scripts.run_story_stage_continuation import PreflightBoundary, sha, verify, write

ROOT = story.ROOT / "artifacts/evaluation/correction-followthrough-v1"
SOURCE = story.ROOT / (
    "artifacts/evaluation/story-stage-continuation-v1/candidate/live-20260906T222915Z"
)
LIMIT = 8


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authorize-live", action="store_true")
    args = parser.parse_args()
    ROOT.mkdir(parents=True, exist_ok=True)
    source_manifest = verify(SOURCE)
    digest = story.source_digest()
    if args.authorize_live:
        proof = json.loads((ROOT / "preflight.json").read_text())
        assert proof["preflight_passed"] and proof["physical_calls"] == 0
        assert proof["runtime_digest"] == digest
        assert proof["source_manifest"] == source_manifest
        with (ROOT / "live-started.json").open("x") as stream:
            json.dump({"call_limit": LIMIT}, stream)
    label = ("live-" if args.authorize_live else "preflight-") + datetime.now(UTC).strftime(
        "%Y%m%dT%H%M%SZ"
    )
    run = ROOT / label
    run.mkdir()
    database = "fyralis_correction_" + uuid.uuid4().hex[:12]
    url = "postgresql:///" + database
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    subprocess.run(
        [
            required_executable("pg_restore"),
            "--exit-on-error",
            "--no-owner",
            "--dbname",
            url,
            str(SOURCE / "checkpoint-5.dump"),
        ],
        check=True,
    )

    def connect():
        return psycopg.connect(url)

    with connect() as connection:
        story.apply_migrations(connection)
    config = story.CorpusExecutionConfig(
        assimilation_batch_size=20,
        search_before_finalization=True,
        provider_id="changing-company-story-v2",
        model_version="gpt-5.6-sol",
        live_model_enabled=True,
        reasoning_effort="medium",
        provider_timeout_seconds=180,
        physical_call_limit=LIMIT,
    )
    original = json.loads((SOURCE / "checkpoint-5-state.json").read_text())
    assert original["next_ordinal"] == 101
    # A new diagnostic execution retains the source tenant/data, with a separate journal identity.
    state = {
        **original,
        "execution_id": "correction-" + uuid.uuid4().hex[:12],
        "runtime_digest": digest,
        "database_identity": hashlib.sha256(url.encode()).hexdigest(),
        "configuration_digest": config.digest(),
    }
    write(run / "state.json", state)
    current = CorpusExecutionState.model_validate_json(json.dumps(state))
    restored = story.inspect_database(connect, current.tenant_id)
    expected = json.loads((SOURCE / "checkpoint-5.json").read_text())
    assert all(restored[k] == expected[k] for k in expected)
    write(run / "restore-proof.json", {"exact": True, "source_execution": original["execution_id"]})
    transport = story.RecordingTransport(run, limit=LIMIT if args.authorize_live else 0)
    provider = story.CodexCliProvider(
        story.CodexCliConfig(model="gpt-5.6-sol", reasoning_effort="medium", timeout_seconds=180),
        runner=transport,
    )

    class Model(story.RecordingModel):
        def call(self, kind, request, prompt, fn):
            if not args.authorize_live:
                assert kind == "reconcile"
                write(run / "first-request.json", request.model_dump(mode="json"))
                raise PreflightBoundary()
            return super().call(kind, request, prompt, fn)

    model = Model(provider, provider, run / "model-calls.jsonl", args.authorize_live)
    executor = story.CompanyYearCorpusExecutor.compose(
        connect,
        config=config,
        model=model,
        scientific_learning_model=model,
        normal_write_capabilities=frozenset(
            {story.RunCapability.SEARCH, story.RunCapability.OBJECT_STATE}
        ),
    )
    corpus = story.LongHorizonMaterializedCorpus.model_validate_json(
        (story.CORPUS / "manifest.json").read_text()
    )
    execution = dict(
        runtime_digest=digest,
        database_identity=state["database_identity"],
        state_path=run / "state.json",
        execution_id=state["execution_id"],
        journal_path=run / "events.jsonl",
    )
    failure = None
    completed = preflight = False
    print(json.dumps({"run": str(run), "database": database}), flush=True)
    try:
        current = execute_checkpoint(
            executor, story.CORPUS, corpus, corpus.companies[0], (), max_records=1, **execution
        )
        assert current.next_ordinal == 102
        after = story.inspect_database(connect, current.tenant_id)
        assert after["batches"] == restored["batches"]
        write(run / "checkpoint-correction.json", after)
        story.dump_postgres_database(url, run / "checkpoint-correction.dump")
        question = {
            "id": "correction-comparison",
            "batch": 6,
            "compartments": [],
            "bootstrap_max_characters": 40000,
            "question": "What are the January approval durations for both ownership cohorts, "
            "including the corrected Project AAAAAA value, and what conclusion "
            "is supported about their relationship?",
        }
        answer = story.ask_question(executor, current, question, config)
        write(run / "answer.json", answer.model_dump(mode="json"))
        before = model.calls
        replay = story.ask_question(executor, current, question, config, snapshot=answer.snapshot)
        assert replay.replayed and model.calls == before
        from fyralis.foundation import ObjectId, RunId
        from fyralis.retrieval import RetrievalSnapshot
        from fyralis.semantic_loop.scientific_learning import (
            ScientificLearningFrontierRequest,
            ScientificLearningSeedRequest,
        )
        from fyralis_evaluation.companyyear import _worker_principal_from_state

        events = [json.loads(line) for line in (run / "events.jsonl").read_text().splitlines()]
        event = next(
            e for e in reversed(events) if e["event_type"] == "automatic_learning_checkpoint"
        )
        learning = executor.application.scientific_learning_loop
        worker = _worker_principal_from_state(current)
        frontier = learning_compat.run_frontier_once(
            learning,
            ScientificLearningFrontierRequest(
                tenant_id=current.tenant_id,
                learning_run_id=RunId(event["details"]["learning_run_id"]),
                learning_scope=event["details"].get(
                    "learning_scope", "companyyear-automatic-scientific-v1"
                ),
                observed_through_sequence=event["details"].get("observed_through_sequence"),
                principal=worker,
            ),
        )
        assert frontier.replayed and frontier.seed_ids
        snapshot_event = next(
            e for e in reversed(events) if e["event_type"] == "automatic_learning_snapshot"
        )
        learning_snapshot = RetrievalSnapshot.model_validate_json(
            json.dumps(snapshot_event["details"]["snapshot"])
        )
        owner = ObjectId(
            next(
                e["object_id"]
                for e in restored["active_state"]
                if e["formation_mode"] == "synthesized"
            )
        )
        for seed_id in frontier.seed_ids:
            outcome = learning_compat.run_next_seed(
                learning,
                ScientificLearningSeedRequest(
                    tenant_id=current.tenant_id,
                    learning_scope=event["details"].get(
                        "learning_scope", "companyyear-automatic-scientific-v1"
                    ),
                    observed_through_sequence=event["details"].get("observed_through_sequence"),
                    principal=worker,
                    snapshot=learning_snapshot,
                    seed_id=seed_id,
                    fallback_owner_object_id=(None if "job_id" in event["details"] else owner),
                ),
            )
            assert outcome is not None and outcome.replayed
        assert model.calls == before
        write(run / "replay.json", {"learning_and_answer_call_free": True})
        completed = True
    except PreflightBoundary:
        preflight = True
    except Exception as error:
        failure = {
            "type": type(error).__name__,
            "error": str(error),
            "traceback": traceback.format_exc(),
        }
    finally:
        story.dump_postgres_database(url, run / "database.dump")
        write(run / "final-state.json", story.inspect_database(connect, current.tenant_id))
        receipt = dict(
            runtime_digest=digest,
            source_manifest=source_manifest,
            source_dump_sha256=sha(SOURCE / "checkpoint-5.dump"),
            database=database,
            completed=completed,
            preflight_passed=preflight,
            failure=failure,
            physical_calls=transport.calls,
            physical_call_limit=LIMIT,
            source_unchanged=verify(SOURCE) == source_manifest,
        )
        write(run / "receipt.json", receipt)
        if not args.authorize_live:
            write(ROOT / "preflight.json", receipt)
            with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
                admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(database)))
        write(
            run / "manifest.json",
            {str(p.relative_to(run)): sha(p) for p in sorted(run.rglob("*")) if p.is_file()},
        )
    print(json.dumps(receipt), flush=True)
    return 0 if completed or preflight else 1


if __name__ == "__main__":
    raise SystemExit(main())
