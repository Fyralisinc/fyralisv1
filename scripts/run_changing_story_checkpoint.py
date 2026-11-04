"""Bounded evaluation-only continuation from the immutable passed B5 database dump."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import traceback
import uuid
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg import sql

from fyralis.foundation import TenantId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import RunCapability
from fyralis_evaluation.companyyear import CompanyYearCorpusExecutor, CorpusExecutionConfig
from fyralis_evaluation.companyyear_bundle import dump_postgres_database
from fyralis_evaluation.long_horizon import LongHorizonMaterializedCorpus
from scripts.background_learning_checkpoints import execute_checkpoint
from scripts.postgres_tools import required_executable
from scripts.run_changing_company_story import (
    CORPUS,
    LIMIT,
    ROOT,
    RUNS,
    RecordingModel,
    RecordingTransport,
    append,
    ask_question,
    inspect_database,
    review_checkpoint,
    source_digest,
)


def write(path, value):
    path.write_text(json.dumps(value, indent=2, default=str) + "\n")


def verify_source(source):
    manifest = json.loads((source / "file-manifest-v1.json").read_text())
    for name, item in manifest.items():
        data = (source / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == item["sha256"], name
        assert len(data) == item["bytes"], name
    for name in ("checkpoint-5.dump", "checkpoint-5-state.json", "checkpoint-5.json"):
        assert name in manifest
    return manifest


class PreflightReached(BaseException):
    pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--previous-attempt", type=Path, required=True)
    parser.add_argument("--preflight", type=Path)
    args = parser.parse_args()
    source = args.source.resolve()
    manifest = verify_source(source)
    previous = json.loads((source / "receipt.json").read_text())
    inherited = previous["inherited_physical_calls"] + previous["physical_provider_calls"]
    prior = args.previous_attempt.resolve()
    prior_manifest = json.loads((prior / "file-manifest-v1.json").read_text())
    for name, item in prior_manifest.items():
        data = (prior / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == item["sha256"], name
    prior_receipt = json.loads((prior / "receipt.json").read_text())
    assert prior_receipt["source"] == str(source)
    assert prior_receipt["inherited_physical_calls"] == inherited
    assert prior_receipt["source_dump_sha256"] == manifest["checkpoint-5.dump"]["sha256"]
    inherited += prior_receipt["new_physical_calls"]
    assert inherited == prior_receipt["total_physical_calls"] == 43 and LIMIT == 128
    prior_receipt_sha256 = hashlib.sha256((prior / "receipt.json").read_bytes()).hexdigest()
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode().strip()
    assert not subprocess.check_output(
        ["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT
    ).strip(), "Committed exact bytes required"
    digest = source_digest()
    if args.authorize_live:
        assert args.preflight
        proof = json.loads(args.preflight.read_text())
        assert proof["preflight_passed"] and proof["new_physical_calls"] == 0
        assert proof["commit"] == commit and proof["runtime_digest"] == digest
        assert proof["source"] == str(source)
        assert proof["previous_attempt_receipt_sha256"] == prior_receipt_sha256
        assert proof["source_dump_sha256"] == manifest["checkpoint-5.dump"]["sha256"]
    corpus = LongHorizonMaterializedCorpus.model_validate_json(
        (CORPUS / "manifest.json").read_text()
    )
    company = corpus.companies[0]
    for item in (
        company.sources,
        company.entities,
        company.signals,
        company.native_records,
        company.oracle,
        company.checkpoints,
        corpus.native_profiles,
    ):
        assert hashlib.sha256((CORPUS / item.path).read_bytes()).hexdigest() == item.sha256
    config = CorpusExecutionConfig(
        assimilation_batch_size=20,
        search_before_finalization=True,
        provider_id="changing-company-story-v2",
        model_version="gpt-5.6-sol",
        live_model_enabled=True,
        reasoning_effort="medium",
        provider_timeout_seconds=180,
        physical_call_limit=LIMIT,
    )
    original = json.loads((source / "checkpoint-5-state.json").read_text())
    assert original["next_ordinal"] == 101 and original["quality_stop"] is None
    assert original["configuration_digest"] == config.digest()
    assert original["corpus_digest"] == corpus.corpus_digest
    run = RUNS / (
        "coherence-"
        + ("live-" if args.authorize_live else "preflight-")
        + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    )
    run.mkdir(exist_ok=False)
    database = "fyralis_coherence_" + uuid.uuid4().hex[:12]
    url = "postgresql:///" + database
    frozen = dict(
        commit=commit,
        runtime_digest=digest,
        source=str(source),
        previous_attempt=str(prior),
        previous_attempt_receipt_sha256=prior_receipt_sha256,
        database=database,
        source_dump_sha256=manifest["checkpoint-5.dump"]["sha256"],
        inherited_physical_calls=inherited,
        new_physical_call_limit=LIMIT - inherited,
        model="gpt-5.6-sol",
        reasoning_effort="medium",
        timeout_seconds=180,
        transport_retries=0,
        live=args.authorize_live,
    )
    write(run / "frozen.json", frozen)
    print(json.dumps({"run": str(run), "database": database}), flush=True)
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))

    def connect():
        return psycopg.connect(url)

    transport = RecordingTransport(run, limit=LIMIT - inherited)
    provider = CodexCliProvider(
        CodexCliConfig(model="gpt-5.6-sol", reasoning_effort="medium", timeout_seconds=180),
        runner=transport,
    )

    class ReviewedModel(RecordingModel):
        state_reviewed = False

        def call(self, kind, request, prompt, fn):
            if not args.authorize_live:
                write(run / "first-request.json", request.model_dump(mode="json"))
                assert kind == "reconcile", "Resume must reach the correction before B6"
                raise PreflightReached()
            if kind.startswith("learning_") and not self.state_reviewed:
                snapshot = inspect_database(connect, TenantId(original["tenant_id"]))
                write(run / "checkpoint-6-before-learning.json", snapshot)
                review_checkpoint(run, "6-state")
                self.state_reviewed = True
            return super().call(kind, request, prompt, fn)

    model = ReviewedModel(provider, provider, run / "model-calls.jsonl", args.authorize_live)
    failure = None
    preflight_passed = False
    completed = False
    answers = []
    try:
        subprocess.run(
            [
                required_executable("pg_restore"),
                "--exit-on-error",
                "--no-owner",
                "--dbname",
                url,
                str(source / "checkpoint-5.dump"),
            ],
            check=True,
        )
        restored = inspect_database(connect, TenantId(original["tenant_id"]))
        expected = json.loads((source / "checkpoint-5.json").read_text())
        for key in ("batches", "state_versions", "active_state", "investigations"):
            assert restored[key] == expected[key], f"Restored checkpoint differs: {key}"
        state = {
            **original,
            "runtime_digest": digest,
            "database_identity": hashlib.sha256(url.encode()).hexdigest(),
        }
        write(run / "state.json", state)
        write(
            run / "checkpoint-rebind.json",
            {
                "original": original,
                "resumed": state,
                "changed_fields": ["runtime_digest", "database_identity"],
                "restored_state_exact": True,
            },
        )
        execution = dict(
            runtime_digest=digest,
            database_identity=state["database_identity"],
            state_path=run / "state.json",
            execution_id=state["execution_id"],
            journal_path=run / "events.jsonl",
        )
        questions = json.loads((CORPUS / "questions.json").read_text())
        for batch in range(6, 9):
            executor = CompanyYearCorpusExecutor.compose(
                connect,
                config=config,
                model=model,
                normal_write_capabilities=frozenset(
                    {RunCapability.SEARCH, RunCapability.OBJECT_STATE}
                ),
                scientific_learning_model=model,
            )
            if batch == 6:
                execute_checkpoint(
                    executor, CORPUS, corpus, company, (), max_records=1, **execution
                )
            current = execute_checkpoint(
                executor, CORPUS, corpus, company, (), max_records=20, **execution
            )
            snapshot = inspect_database(connect, current.tenant_id)
            write(run / f"checkpoint-{batch}.json", snapshot)
            assert current.next_ordinal == batch * 20 + 2 and current.quality_stop is None
            assert len(snapshot["batches"]) == batch and all(
                b["status"] == "complete" and b["members"] == 20 for b in snapshot["batches"]
            )
            for q in (q for q in questions if q["batch"] == batch):
                answer = ask_question(executor, current, q, config)
                before = model.calls
                replay = ask_question(executor, current, q, config, snapshot=answer.snapshot)
                assert replay.replayed and model.calls == before
                record = {
                    **q,
                    "answered": True,
                    "answer": answer.model_dump(mode="json"),
                    "replay_call_free": True,
                }
                answers.append(record)
                append(run / "answers.jsonl", record)
            dump_postgres_database(url, run / f"checkpoint-{batch}.dump")
            (run / f"checkpoint-{batch}-state.json").write_bytes((run / "state.json").read_bytes())
            review_checkpoint(run, batch)
        before = model.calls
        replay = execute_checkpoint(executor, CORPUS, corpus, company, (), **execution)
        assert replay.next_ordinal == 162 and model.calls == before
        completed = True
    except PreflightReached:
        preflight_passed = True
    except Exception as error:
        failure = {
            "type": type(error).__name__,
            "error": str(error),
            "traceback": traceback.format_exc(),
        }
        write(run / "failure.json", failure)
    finally:
        dump = dump_postgres_database(url, run / "database.dump")
        write(run / "final-state.json", inspect_database(connect, TenantId(original["tenant_id"])))
        unchanged = verify_source(source) == manifest and source_digest() == digest
        receipt = {
            **frozen,
            "preflight_passed": preflight_passed,
            "completed": completed,
            "new_physical_calls": transport.calls,
            "total_physical_calls": inherited + transport.calls,
            "failure": failure,
            "source_unchanged": unchanged,
            "database_dump": dump.model_dump(mode="json"),
            "semantic_quality_passed": False,
        }
        write(run / "receipt.json", receipt)
        if not args.authorize_live:
            with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
                admin.execute(
                    sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database))
                )
        write(
            run / "file-manifest-v1.json",
            {
                str(p.relative_to(run)): {
                    "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                    "bytes": p.stat().st_size,
                }
                for p in sorted(run.rglob("*"))
                if p.is_file()
            },
        )
    print(json.dumps({"receipt": str(run / "receipt.json"), "failure": failure}), flush=True)
    return 0 if (preflight_passed or completed) and unchanged else 1


if __name__ == "__main__":
    raise SystemExit(main())
