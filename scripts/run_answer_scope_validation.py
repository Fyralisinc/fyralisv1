"""Retest correction and source-audit questions on a post-Learning checkpoint clone."""

from __future__ import annotations

import argparse
import json
import subprocess
import traceback
import uuid
from datetime import UTC, datetime

import psycopg
from psycopg import sql

from fyralis_evaluation.companyyear import CorpusExecutionState, MutableCorpusClock
from scripts import run_changing_company_story as story
from scripts.postgres_tools import required_executable
from scripts.run_story_stage_continuation import PreflightBoundary, sha, verify, write

ROOT = story.ROOT / "artifacts/evaluation/answer-scope-validation-v1"
SOURCE = story.ROOT / "artifacts/evaluation/correction-followthrough-v1/live-20260907T032316Z"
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
            json.dump({"physical_call_limit": LIMIT}, stream)
    label = ("live-" if args.authorize_live else "preflight-") + datetime.now(UTC).strftime(
        "%Y%m%dT%H%M%SZ"
    )
    run = ROOT / label
    run.mkdir()
    database = "fyralis_answer_" + uuid.uuid4().hex[:12]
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
            str(SOURCE / "checkpoint-correction.dump"),
        ],
        check=True,
    )

    def connect():
        return psycopg.connect(url)

    state = CorpusExecutionState.model_validate_json((SOURCE / "state.json").read_text())
    # This diagnostic invokes answering only; no corpus execution or Learning journal is resumed.
    state = state.model_copy(update={"execution_id": "answer-" + uuid.uuid4().hex[:12]})
    before = story.inspect_database(connect, state.tenant_id)
    assert before == json.loads((SOURCE / "checkpoint-correction.json").read_text())
    write(run / "restore-proof.json", {"exact": True})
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
    transport = story.RecordingTransport(run, limit=LIMIT if args.authorize_live else 0)
    provider = story.CodexCliProvider(
        story.CodexCliConfig(model="gpt-5.6-sol", reasoning_effort="medium", timeout_seconds=180),
        runner=transport,
    )

    class Model(story.RecordingModel):
        def call(self, kind, request, prompt, fn):
            assert kind == "question"
            if not args.authorize_live:
                write(run / "first-request.json", request.model_dump(mode="json"))
                observed = [
                    e
                    for obj in request.object_local_states
                    for e in obj.entries
                    if e.dimension == "January final approval review"
                ]
                assert len(observed) == 6
                assert all(e.supporting_evidence_handles for e in observed)
                raise PreflightBoundary()
            return super().call(kind, request, prompt, fn)

    model = Model(provider, provider, run / "model-calls.jsonl", args.authorize_live)
    original_answer = json.loads((SOURCE / "answer.json").read_text())
    clock = MutableCorpusClock(datetime.fromisoformat(original_answer["snapshot"]["frozen_at"]))
    executor = story.CompanyYearCorpusExecutor.compose(
        connect,
        clock=clock,
        config=config,
        model=model,
        scientific_learning_model=model,
        normal_write_capabilities=frozenset(
            {story.RunCapability.SEARCH, story.RunCapability.OBJECT_STATE}
        ),
    )
    original_answer = json.loads((SOURCE / "answer.json").read_text())
    question = dict(
        id="correction-comparison",
        compartments=[],
        bootstrap_max_characters=40000,
        question=original_answer["question"],
    )
    failure = None
    completed = preflight = False
    print(json.dumps({"run": str(run), "database": database}), flush=True)
    try:
        for item in (
            question,
            {
                **question,
                "id": "cohort-source-audit",
                "question": "Using the original source records, audit the January "
                "approval durations "
                "for both ownership cohorts, including the corrected Project AAAAAA value. "
                "What conclusion is supported about their relationship?",
            },
        ):
            answer = story.ask_question(executor, state, item, config)
            write(run / (item["id"] + "-answer.json"), answer.model_dump(mode="json"))
            calls = transport.calls
            replay = story.ask_question(executor, state, item, config, snapshot=answer.snapshot)
            assert replay.replayed and transport.calls == calls
        write(run / "replay.json", {"answer_call_free": True})
        completed = True
    except PreflightBoundary:
        preflight = True
    except Exception as error:
        failure = dict(
            type=type(error).__name__, error=str(error), traceback=traceback.format_exc()
        )
    finally:
        after = story.inspect_database(connect, state.tenant_id)
        write(run / "final-state.json", after)
        story.dump_postgres_database(url, run / "database.dump")
        receipt = dict(
            runtime_digest=digest,
            source_manifest=source_manifest,
            source_dump_sha256=sha(SOURCE / "checkpoint-correction.dump"),
            database=database,
            completed=completed,
            preflight_passed=preflight,
            failure=failure,
            physical_calls=transport.calls,
            physical_call_limit=LIMIT,
            state_learning_unchanged=before == after,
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
