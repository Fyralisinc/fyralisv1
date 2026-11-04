"""One bounded, gold-blind known-entity company-story qualification."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import time
import traceback
import uuid
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg import sql

from fyralis.answering import QuestionNotAnswered, QuestionRequest
from fyralis.foundation import PrincipalContext, PrincipalId, RunId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_cli import _prompt
from fyralis.providers.codex_transport import _run_process
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    LearningDiscoveryOutput,
    LearningProposal,
    LearningSeedProposal,
    ObjectLocalStateRevisionSupportMode,
    RunCapability,
    SearchCall,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryEpistemicForm,
    StateEntryRevision,
    UpdateObjectStateCall,
    render_learning_discovery_prompt,
    render_learning_hypothesis_prompt,
)
from fyralis.semantic_loop import (
    LearningHypothesisOutput as LearningHypothesisOutput,
)
from fyralis_evaluation.companyyear import (
    CompanyYearCorpusExecutor,
    CorpusExecutionConfig,
    _provider_free_state_response,
)
from fyralis_evaluation.companyyear_bundle import dump_postgres_database, export_tenant_state
from fyralis_evaluation.learning_meaning_fixture import fixture_output
from fyralis_evaluation.long_horizon import LongHorizonMaterializedCorpus
from scripts.background_learning_checkpoints import execute_checkpoint
from scripts.changing_story_prefix import SavedPrefixProvider
from scripts.evaluate_changing_company_story import evaluate
from scripts.migrate import apply_migrations

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "benchmarks/changing_company_story_v2"
RUNS = ROOT / "artifacts/evaluation/changing-company-story-v2"
LIMIT = 128


def append(path, value):
    with path.open("a") as stream:
        stream.write(json.dumps(value, default=str, sort_keys=True) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def source_digest():
    paths = (
        subprocess.check_output(
            [
                "git",
                "ls-files",
                "--cached",
                "--others",
                "--exclude-standard",
                "src",
                "scripts",
                "migrations",
                "benchmarks/changing_company_story_v2",
                "benchmarks/temporal_transfer_v1",
                "benchmarks/knowledge_preservation_v1",
            ],
            cwd=ROOT,
        )
        .decode()
        .splitlines()
    )
    return hashlib.sha256(
        b"".join(path.encode() + b"\0" + (ROOT / path).read_bytes() for path in sorted(set(paths)))
    ).hexdigest()


class RecordingTransport:
    """Preserve actual provider input/schema/raw output before temporary transport cleanup."""

    def __init__(self, root, limit=LIMIT):
        self.root = root
        self.limit = limit
        self.calls = 0

    def __call__(self, command, prompt, workspace, timeout):
        if self.calls >= self.limit:
            raise RuntimeError("Frozen physical transport budget exhausted")
        self.calls += 1
        directory = self.root / f"physical-{self.calls:03}"
        directory.mkdir(exist_ok=False)
        (directory / "prompt.txt").write_text(prompt)
        (directory / "command.json").write_text(json.dumps(command, indent=2) + "\n")
        for path in workspace.glob("*.json"):
            (directory / path.name).write_bytes(path.read_bytes())
        try:
            return _run_process(
                command,
                prompt,
                workspace,
                timeout,
                diagnostic_sink=lambda event: append(self.root / "provider-progress.jsonl", event),
            )
        finally:
            for path in workspace.glob("*.json"):
                destination = directory / path.name
                if not destination.exists():
                    destination.write_bytes(path.read_bytes())


class RecordingModel:
    """One shared physical-call cap and write-ahead request log for every model path."""

    def __init__(self, semantic, learning, path, live):
        self.semantic, self.learning, self.path, self.live = semantic, learning, path, live
        self.calls = 0
        self.requests = []

    def call(self, kind, request, prompt, fn):
        if self.live and self.calls >= LIMIT:
            raise RuntimeError("Frozen shared physical-call budget exhausted")
        self.calls += 1
        record = {
            "ordinal": self.calls,
            "origin": (
                "saved_prefix"
                if isinstance(self.semantic, SavedPrefixProvider)
                and self.semantic.used < self.semantic.through
                else "live"
                if self.live
                else "scripted"
            ),
            "stage": kind,
            "started_at": datetime.now(UTC).isoformat(),
            "prompt": prompt,
            "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
            "request": request.model_dump(mode="json"),
        }
        self.requests.append(record)
        append(self.path, {**record, "event": "started"})
        try:
            result = fn(request)
        except Exception as error:
            append(
                self.path,
                {
                    "ordinal": self.calls,
                    "event": "failed",
                    "error": repr(error),
                    "failure_category": getattr(error, "failure_category", None),
                },
            )
            raise
        append(
            self.path,
            {
                "ordinal": self.calls,
                "event": "completed",
                "response": result.model_dump(mode="json"),
            },
        )
        return result

    def deliberate(self, request):
        return self.call(request.mode.value, request, _prompt(request), self.semantic.deliberate)

    def discover_learning(self, request):
        return self.call(
            "learning_discovery",
            request,
            render_learning_discovery_prompt(request),
            self.learning.discover_learning,
        )

    def test_learning_hypothesis(self, request):
        return self.call(
            "learning_hypothesis",
            request,
            render_learning_hypothesis_prompt(request),
            self.learning.test_learning_hypothesis,
        )


class StorySemanticControl:
    """Scripted grammar control over visible inputs only; not semantic-quality "
    "evidence."""

    def deliberate(self, request):
        if request.mode.value == "question":
            if not request.search_results and request.remaining_search_rounds:
                question = request.context.trigger.question or ""
                projects = tuple(dict.fromkeys(re.findall(r"Project [A-F]{6}", question)))
                needs = (
                    tuple(
                        f"Original issue tracker January approval duration for {name}."
                        for name in projects
                    )
                    if len(projects) == 2
                    else (question,)
                )
                return SemanticTurnResponse(calls=(SearchCall(questions=needs),))
            evidence = {item.handle: item for item in request.context.visible_evidence}
            for result in request.search_results:
                evidence.update({item.handle: item for item in result.results.visible_evidence})
            terms = set(re.findall(r"\w+", (request.context.trigger.question or "").lower()))
            ranked = sorted(
                evidence.values(),
                key=lambda item: (
                    -len(terms & set(re.findall(r"\w+", item.content.lower()))),
                    item.handle.token,
                ),
            )
            chosen = ranked[:2]
            if not chosen:
                from fyralis.semantic_loop import AbstainCall

                return SemanticTurnResponse(
                    calls=(AbstainCall(reason="No visible supporting record."),)
                )
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=tuple(
                            AnswerSegment(
                                text=item.content, factual=True, citation_handles=(item.handle,)
                            )
                            for item in chosen
                        ),
                        coverage_statement=(
                            "Scripted cited retrieval control; semantic sufficiency is unqualified."
                        ),
                    ),
                )
            )
        names = {item.handle: item.canonical_name for item in request.context.resolved_objects}
        states = {item.object_handle: item for item in request.object_local_states}
        evidence = {item.handle: item for item in request.context.visible_evidence}
        calls = []
        for handle in request.context.trigger.evidence_handles:
            item = evidence[handle]
            if not item.content.startswith(
                (
                    "Review register:",
                    "Review outcome:",
                    "January review audit:",
                    "February review outcome:",
                    "February comparison outcome:",
                    "Correction to the January",
                )
            ):
                continue
            for obj in item.bound_object_handles:
                name = names.get(obj, "")
                if not name.startswith("Project ") or name not in item.content:
                    continue
                state = states.get(obj)
                old = next(
                    (
                        x
                        for x in (() if state is None else state.entries)
                        if x.dimension == "review observations"
                    ),
                    None,
                )
                statement = "Attributed report: " + item.content
                basis = (handle,)
                if old:
                    # Keep the initial ownership measurement with later separately sourced outcomes.
                    initial = re.search(
                        r"Review register:.*?duration is not yet known\.", old.statement
                    )
                    if initial and not item.content.startswith("Review register:"):
                        statement = "Attributed report: " + initial.group(0) + " " + item.content
                        basis = tuple(dict.fromkeys((*old.supporting_evidence_handles, handle)))
                    calls.append(
                        UpdateObjectStateCall(
                            object=obj,
                            revise=(
                                StateEntryRevision(
                                    entry=old.entry,
                                    support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                                    epistemic_form=StateEntryEpistemicForm.ATTRIBUTED_REPORT,
                                    statement=statement,
                                    basis_evidence_handles=basis,
                                ),
                            ),
                        )
                    )
                else:
                    calls.append(
                        UpdateObjectStateCall(
                            object=obj,
                            add=(
                                StateEntryAdd(
                                    dimension="review observations",
                                    epistemic_form=StateEntryEpistemicForm.ATTRIBUTED_REPORT,
                                    statement=statement,
                                    basis_evidence_handles=basis,
                                ),
                            ),
                        )
                    )
        return _provider_free_state_response(request, tuple(calls))


class StoryLearningControl:
    """Deterministic Learning plumbing control using issued observed-State histories."""

    def discover_learning(self, request):
        entries = tuple(
            x
            for x in request.frontier_entries
            if "approval duration" in x.statement or "February" in x.statement
        )
        if len(entries) < 2:
            return LearningDiscoveryOutput(seeds=())
        target = (
            request.active_synthesized_entries[0] if request.active_synthesized_entries else None
        )
        return LearningDiscoveryOutput(
            seeds=(
                LearningSeedProposal(
                    ordinal=1,
                    hypothesis=(
                        "Does rollback ownership remain associated with approval duration across "
                        "review periods?"
                    ),
                    why_useful="Keep the company inference bounded by observed comparison cases.",
                    focus_object_ids=tuple(sorted({x.object_id for x in entries}, key=str))[:8],
                    source_entry_version_ids=tuple(x.entry_version_id for x in entries),
                    target_entry_version_id=None if target is None else target.entry_version_id,
                ),
            )
        )

    def test_learning_hypothesis(self, request):
        cases = request.trajectories
        if len(cases) < 3:
            return fixture_output(
                request,
                decision="no_candidate",
                reason="Insufficient independent comparison cases in this control.",
            )
        return fixture_output(
            request,
            decision="learned_belief",
            basis_entry_version_ids=tuple(
                sorted({entry.entry_version_id for case in cases[:2] for entry in case.entries})
            ),
            grounding_trajectory_ids=tuple(x.trajectory_id for x in cases[:2]),
            falsification_trajectory_ids=(cases[2].trajectory_id,),
            proposal=LearningProposal(
                dimension="review ownership association",
                target_entry_version_id=request.target_entry_version_id,
                text=(
                    "The observed review histories support only a period-specific ownership and "
                    "approval-duration association; later outcomes require revisiting it, and "
                    "it is not causal."
                ),
            ),
            reason=(
                "Scripted lifecycle control grounded only in issued histories, not a "
                "quality judgment."
            ),
        )


def inspect_database(connect, tenant):
    with connect() as c:
        batches = c.execute(
            """SELECT b.batch_id,b.status,count(m.evidence_id)
            FROM workflow_assimilation.batches b JOIN workflow_assimilation.batch_members m
            ON b.tenant_id=m.tenant_id AND b.batch_id=m.batch_id WHERE b.tenant_id=%s
            GROUP BY b.batch_id,b.status,b.created_at ORDER BY b.created_at,b.batch_id""",
            (str(tenant),),
        ).fetchall()
        versions = c.execute(
            """SELECT entry_id,entry_version_id,entry_version,predecessor_version_id,
            object_id,dimension,statement,formation_mode
            FROM semantic_runs.object_local_state_entry_versions
            WHERE tenant_id=%s ORDER BY object_id,entry_id,entry_version""",
            (str(tenant),),
        ).fetchall()
        active = c.execute(
            """WITH current_scopes AS (
                SELECT DISTINCT ON (object_id, access_scope_digest) active_entry_version_ids
                FROM semantic_runs.object_local_state_effects WHERE tenant_id=%s
                ORDER BY object_id,access_scope_digest,state_version DESC
            ) SELECT row_to_json(v) FROM semantic_runs.object_local_state_entry_versions v
            WHERE v.tenant_id=%s AND EXISTS (SELECT 1 FROM current_scopes s
                WHERE v.entry_version_id=ANY(s.active_entry_version_ids))
            ORDER BY v.object_id,v.entry_id""",
            (str(tenant), str(tenant)),
        ).fetchall()
        investigations = c.execute(
            (
                "SELECT row_to_json(i) FROM semantic_runs.investigations i WHERE "
                "tenant_id=%s ORDER BY investigation_id"
            ),
            (str(tenant),),
        ).fetchall()
    return {
        "batches": [{"id": r[0], "status": r[1], "members": r[2]} for r in batches],
        "state_versions": [
            dict(
                zip(
                    (
                        "entry_id",
                        "entry_version_id",
                        "version",
                        "predecessor",
                        "object",
                        "dimension",
                        "statement",
                        "formation_mode",
                    ),
                    r,
                    strict=True,
                )
            )
            for r in versions
        ],
        "investigations": [r[0] for r in investigations],
        "active_state": [r[0] for r in active],
    }


def ask_question(executor, state, question, config, *, snapshot=None):
    run_id = RunId(f"{state.execution_id}-{question['id']}")
    return executor.application.answering.ask(
        QuestionRequest(
            tenant_id=state.tenant_id,
            question_run_id=run_id,
            principal=PrincipalContext(
                tenant_id=state.tenant_id,
                principal_id=PrincipalId(f"story-reader-{run_id}"),
                compartments=frozenset(question["compartments"]),
                policy_version=1,
            ),
            question=question["question"],
            snapshot=snapshot,
            config=config.semantic_config().model_copy(
                update={
                    "bootstrap_max_characters": question["bootstrap_max_characters"],
                }
            ),
        )
    )


def review_checkpoint(run: Path, batch: int, *, timeout_seconds: float = 900) -> None:
    """Pause the harness outside model execution; a stop preserves normal failure receipts."""
    decision_path = run / f"review-{batch}.json"
    print(
        json.dumps({"awaiting_checkpoint_review": batch, "decision_path": str(decision_path)}),
        flush=True,
    )
    deadline = time.monotonic() + timeout_seconds
    while not decision_path.exists():
        if time.monotonic() >= deadline:
            raise RuntimeError(f"Checkpoint {batch} review timed out; no later batch authorized")
        time.sleep(0.2)
    decision = json.loads(decision_path.read_text())
    if decision.get("decision") not in {"continue", "stop"} or not decision.get("reason"):
        raise ValueError(f"Invalid checkpoint {batch} review")
    if decision["decision"] == "stop":
        raise RuntimeError(f"Semantic checkpoint {batch} failed: {decision['reason']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--preflight", type=Path)
    parser.add_argument(
        "--resume-prefix",
        type=Path,
        help="Reconstruct through B5 writes; fresh live work starts at Q5",
    )
    parser.add_argument("--prepare-only", action="store_true")
    args = parser.parse_args()
    assert not args.prepare_only or (args.resume_prefix and not args.authorize_live)
    assert not args.resume_prefix or args.prepare_only or args.authorize_live
    inherited_calls = (
        json.loads((args.resume_prefix / "receipt.json").read_text())["physical_provider_calls"]
        if args.resume_prefix
        else 0
    )

    live = args.authorize_live
    live_identity = live or bool(args.resume_prefix)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode().strip()
    digest = source_digest()
    corpus = LongHorizonMaterializedCorpus.model_validate_json(
        (CORPUS / "manifest.json").read_text()
    )
    # Verify every frozen materialized file before touching PostgreSQL.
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
    if live:
        assert not subprocess.check_output(
            ["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT
        ).strip(), "Live baseline requires committed bytes"
        assert args.preflight, "Exact-byte provider-free preflight required"
        preflight = json.loads(args.preflight.read_text())
        assert preflight["infrastructure_passed"] and preflight["runtime_digest"] == digest
        assert preflight["mechanical"]["mechanical_passed"]
        assert preflight["commit"] == commit and preflight["corpus_digest"] == corpus.corpus_digest
        if args.resume_prefix:
            assert preflight.get("resume_prefix") == str(args.resume_prefix.resolve())
            assert (
                preflight.get("prefix_reconstructed") and preflight["physical_provider_calls"] == 0
            )
    run = RUNS / (
        ("live-" if live else "provider-free-") + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    )
    run.mkdir(parents=True, exist_ok=False)
    database = "fyralis_changing_story_" + uuid.uuid4().hex[:12]
    url = "postgresql:///" + database
    frozen = {
        "commit": commit,
        "resume_prefix": str(args.resume_prefix.resolve()) if args.resume_prefix else None,
        "inherited_physical_calls": inherited_calls,
        "new_physical_call_limit": LIMIT - inherited_calls if live else 0,
        "runtime_digest": digest,
        "corpus_digest": corpus.corpus_digest,
        "database": database,
        "live": live,
        "physical_call_limit": LIMIT if live else 0,
        "model": "gpt-5.6-sol" if live else "scripted-control",
        "reasoning_effort": "medium" if live else None,
        "timeout_seconds": 180,
        "transport_retries": 0,
        "reviewed_checkpoints": live,
        "batch_size": 20,
        "started_at": datetime.now(UTC).isoformat(),
    }
    (run / "frozen.json").write_text(json.dumps(frozen, indent=2) + "\n")
    transport = RecordingTransport(run, limit=LIMIT - inherited_calls)
    provider = (
        CodexCliProvider(
            CodexCliConfig(model="gpt-5.6-sol", reasoning_effort="medium", timeout_seconds=180),
            runner=transport,
        )
        if live
        else None
    )
    prefix = (
        SavedPrefixProvider(args.resume_prefix, provider or StorySemanticControl())
        if args.resume_prefix
        else None
    )
    model = RecordingModel(
        prefix or provider or StorySemanticControl(),
        prefix or provider or StoryLearningControl(),
        run / "model-calls.jsonl",
        live,
    )
    config = CorpusExecutionConfig(
        assimilation_batch_size=20,
        search_before_finalization=True,
        provider_id="changing-company-story-v2",
        model_version="gpt-5.6-sol" if live_identity else "scripted-v1",
        live_model_enabled=live_identity,
        reasoning_effort="medium" if live_identity else None,
        provider_timeout_seconds=180,
        physical_call_limit=LIMIT if live_identity else 0,
    )
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))

    def connect():
        return psycopg.connect(url)

    state = None
    failure = None
    snapshots = []
    answers = []
    replay_free = False
    try:
        with connect() as connection:
            apply_migrations(connection)
        execution = dict(
            runtime_digest=digest,
            database_identity=hashlib.sha256(url.encode()).hexdigest(),
            state_path=run / "state.json",
            execution_id=args.resume_prefix.name if args.resume_prefix else run.name,
            journal_path=run / "events.jsonl",
        )
        questions = json.loads((CORPUS / "questions.json").read_text())
        for batch in range(1, 6 if args.prepare_only else 9):
            # Re-compose each boundary to prove restart from the saved cursor and durable database.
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
                # Drain the native correction through Reconciliation before the next normal batch.
                state = execute_checkpoint(
                    executor, CORPUS, corpus, company, (), max_records=1, **execution
                )
            state = execute_checkpoint(
                executor, CORPUS, corpus, company, (), max_records=20, **execution
            )
            snapshot = inspect_database(connect, state.tenant_id)
            assert len(snapshot["batches"]) == batch and all(
                item["status"] == "complete" and item["members"] == 20
                for item in snapshot["batches"]
            ), "Native ingestion advanced without completed assimilation batches"
            snapshots.append({"batch": batch, **snapshot})
            (run / f"checkpoint-{batch}.json").write_text(
                json.dumps(snapshots[-1], indent=2, default=str) + "\n"
            )
            assert state.next_ordinal == batch * 20 + 1 + (1 if batch >= 6 else 0), (
                "Runtime stopped before the complete batch boundary"
            )
            if args.resume_prefix and batch == 5:
                assert prefix.used == prefix.through == model.calls
                saved = json.loads((args.resume_prefix / "checkpoint-5.json").read_text())
                assert snapshot["state_versions"] == saved["state_versions"]
                assert snapshot["batches"] == saved["batches"]
                append(
                    run / "prefix-proof.jsonl",
                    {
                        "saved_calls": prefix.used,
                        "state_versions_exact": True,
                        "batches_exact": True,
                        "new_physical_calls": transport.calls,
                    },
                )
            for q in (q for q in questions if q["batch"] == batch):
                record = {**q, "answered": False}
                try:
                    answer = ask_question(executor, state, q, config)
                    if q["id"] == "Q5-public":
                        public_requests = [
                            item
                            for item in model.requests
                            if item["stage"] == "question"
                            and item["request"]["context"]["trigger"].get("question")
                            == q["question"]
                        ]
                        assert public_requests
                        assert all(
                            "February 14" not in item["prompt"]
                            and "ORBIT-PRIVATE-714" not in item["prompt"]
                            for item in public_requests
                        ), "Private data in public Q5 provider context"
                    before_replay = model.calls
                    replayed_answer = ask_question(
                        executor,
                        state,
                        q,
                        config,
                        snapshot=answer.snapshot,
                    )
                    assert before_replay == model.calls and replayed_answer.replayed
                    record.update(
                        answered=True, answer=answer.model_dump(mode="json"), replay_call_free=True
                    )
                except QuestionNotAnswered as error:
                    record["error"] = str(error)
                    if "abstain" not in str(error):
                        raise
                answers.append(record)
                append(run / "answers.jsonl", record)
            print(
                json.dumps(
                    {
                        "batch": batch,
                        "next_ordinal": state.next_ordinal,
                        "calls": model.calls,
                        "state_versions": len(snapshot["state_versions"]),
                        "investigations": len(snapshot["investigations"]),
                    }
                ),
                flush=True,
            )
            if live and (not args.resume_prefix or batch >= 5):
                # Save a real restart artifact before review or advancing the corpus.
                dump_postgres_database(url, run / f"checkpoint-{batch}.dump")
                (run / f"checkpoint-{batch}-state.json").write_bytes(
                    (run / "state.json").read_bytes()
                )
                review_checkpoint(run, batch)
        if not args.prepare_only:
            before = model.calls
            replay = execute_checkpoint(executor, CORPUS, corpus, company, (), **execution)
            replay_free = before == model.calls and replay.next_ordinal == 162
    except Exception as error:
        failure = {
            "type": type(error).__name__,
            "error": str(error),
            "traceback": traceback.format_exc(),
        }
        (run / "failure.json").write_text(json.dumps(failure, indent=2) + "\n")
    finally:
        dump = dump_postgres_database(url, run / "database.dump")
        if state is not None:
            export_tenant_state(connect, state.tenant_id, run / "tenant-state.jsonl.gz")
    db = inspect_database(connect, state.tenant_id) if state is not None else {}
    semantic_requests = [
        r["request"]
        for r in model.requests
        if r["stage"] in {"assimilate", "question", "reconcile"}
    ]
    searched = [r for r in semantic_requests if r.get("search_results")]
    learning_calls = sum(r["stage"].startswith("learning_") for r in model.requests)
    checks = {
        "completed_161": bool(state is not None and state.next_ordinal == 162),
        "eight_width20_batches": len(db.get("batches", [])) == 8
        and all(x["members"] == 20 and x["status"] == "complete" for x in db.get("batches", [])),
        "observed_state": any(
            x["formation_mode"] == "observed" for x in db.get("state_versions", [])
        ),
        "automatic_learning_called": learning_calls > 0,
        "actual_search_followups": bool(searched),
        "call_free_replay": replay_free,
        "all_questions_answered": (
            len(answers) == len(questions) and all(x["answered"] for x in answers)
        ),
        "no_runtime_failure": failure is None,
        "source_invariance": source_digest() == digest,
    }
    if args.prepare_only:
        checks = {
            "prefix_reconstructed": bool(
                prefix
                and prefix.used == prefix.through
                and state is not None
                and state.next_ordinal == 101
                and (run / "prefix-proof.jsonl").exists()
            ),
            "no_live_calls": transport.calls == 0,
            "answer_replays": len(answers) == 7 and all(x.get("replay_call_free") for x in answers),
            "no_runtime_failure": failure is None,
            "source_invariance": source_digest() == digest,
        }
    mechanical = evaluate(
        answers, [json.loads(line) for line in (run / "model-calls.jsonl").read_text().splitlines()]
    )
    receipt = {
        **frozen,
        "mechanical": mechanical,
        "calls": model.calls,
        "physical_provider_calls": transport.calls,
        "prefix_reconstructed": bool(
            prefix and prefix.used == prefix.through and (run / "prefix-proof.jsonl").exists()
        ),
        "replayed_model_calls": prefix.used if prefix else 0,
        "learning_calls": learning_calls,
        "checks": checks,
        "infrastructure_passed": all(checks.values()),
        "semantic_quality_passed": False,
        "semantic_quality_status": (
            "Requires separate evidence-grounded adjudication; infrastructure is not "
            "semantic quality."
        ),
        "failure": failure,
        "database_dump": dump.model_dump(mode="json"),
        "database_preserved": True,
    }
    (run / "receipt.json").write_text(json.dumps(receipt, indent=2, default=str) + "\n")
    print(
        json.dumps(
            {"receipt": str(run / "receipt.json"), "checks": checks, "failure": failure},
            default=str,
        ),
        flush=True,
    )
    return 0 if receipt["infrastructure_passed"] and mechanical["mechanical_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
