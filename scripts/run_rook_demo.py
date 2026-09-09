"""Resumable known-identity Rook runner. Default: offline preflight; live needs explicit budgets."""

from __future__ import annotations

import argparse
import hashlib
import json
import traceback
import uuid
from datetime import datetime
from pathlib import Path

import psycopg
from psycopg import sql

from fyralis.app.companyyear import (
    CompanyYearCorpusExecutor,
    CorpusExecutionConfig,
    CorpusExecutionState,
    MutableCorpusClock,
)
from fyralis.app.companyyear_bundle import (
    CorpusExecutionJournal,
    dump_postgres_database,
    iter_execution_events,
)
from fyralis.evaluation.corpus import CorpusPartition
from fyralis.foundation import ObjectId, PrincipalContext, PrincipalId, TenantId
from fyralis.objects import ObjectKind, RegisterObjectRequest
from fyralis.providers import CodexCliConfig, CodexCliProvider, OpenAIEmbeddingTransport
from fyralis.semantic_loop.learning import LearningRunIndeterminate
from scripts import run_changing_company_story as shared
from scripts.migrate import apply_migrations
from scripts.prepare_rook_demo import ROOT, SOURCE, STAGE, source_rows, validate
from scripts.rook_demo_inputs import append_fixed

RUNS = ROOT / "artifacts/evaluation/rook-downstream-v1"


def read(path):
    return json.loads(path.read_text())


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, indent=2, sort_keys=True, default=str) + "\n")
    temporary.replace(path)


def fingerprint():
    paths = sorted(
        p
        for directory in ("src", "scripts", "migrations")
        for p in (ROOT / directory).rglob("*")
        if p.is_file() and p.suffix in {".py", ".sql", ".json"}
    )
    paths += sorted(
        p
        for directory in (SOURCE, STAGE)
        for p in directory.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
    )
    return hashlib.sha256(
        b"".join(str(p.relative_to(ROOT)).encode() + b"\0" + p.read_bytes() for p in paths)
    ).hexdigest()


def operations(rows, questions):
    """Schedule exact cutoffs without future rows, padding or selected evidence."""
    result = []
    cursor = 0
    for cutoff in sorted({q["cutoff"] for q in questions} | {rows[-1]["available_at"]}):
        available = []
        while cursor < len(rows) and rows[cursor]["available_at"] <= cutoff:
            available.append(cursor)
            cursor += 1
        for start in range(0, len(available), 20):
            indexes = available[start : start + 20]
            result.append(
                dict(
                    kind="ingest",
                    indexes=indexes,
                    at=rows[indexes[-1]]["available_at"],
                    partial=len(indexes) < 20,
                )
            )
        for q in questions:
            if q["cutoff"] == cutoff:
                result.append(dict(kind="question", question=q, at=cutoff))
    return result


class Embeddings:
    model_id = OpenAIEmbeddingTransport.model_id
    model_digest = OpenAIEmbeddingTransport.model_digest
    dimensions = OpenAIEmbeddingTransport.dimensions

    def __init__(self, run, limit, transport):
        self.run, self.limit, self.transport = run, limit, transport
        self.calls = len(list(run.glob("embedding-*.json")))

    def embed(self, texts):
        if self.calls >= self.limit:
            raise RuntimeError("Frozen embedding call budget exhausted")
        self.calls += 1
        path = self.run / f"embedding-{self.calls:05}.json"
        record = dict(texts=texts, model=self.model_id, dimensions=self.dimensions)
        write(path, {**record, "status": "started"})
        try:
            vectors = self.transport.embed(texts)
        except Exception as error:
            write(path, {**record, "status": "failed", "error": repr(error)})
            raise
        write(path, {**record, "status": "completed", "vectors": vectors})
        return vectors


class DemoTransport(shared.RecordingTransport):
    """One physical ledger with a separate cap for optional Learning calls."""

    def __init__(self, root, limit, learning_limit):
        super().__init__(root, limit=limit)
        self.calls = len(list(root.glob("physical-*")))
        self.learning_limit = learning_limit
        self.learning_calls = sum(
            any(p.name.startswith("learning-") for p in d.glob("*.schema.json"))
            for d in root.glob("physical-*")
        )

    def __call__(self, command, prompt, workspace, timeout):
        learning = Path(command[command.index("--output-schema") + 1]).name.startswith("learning-")
        if learning and self.learning_calls >= self.learning_limit:
            raise RuntimeError("Frozen optional Learning call budget exhausted")
        before = self.calls
        try:
            return super().__call__(command, prompt, workspace, timeout)
        finally:
            if learning and self.calls > before:
                self.learning_calls += 1


class Runtime:
    """Thin evaluation adapter over existing downstream workers; no semantic decisions here."""

    def __init__(self, executor, clock, state, run, connect, calls):
        self.executor, self.clock, self.state = executor, clock, state
        self.run, self.connect, self.calls = run, connect, calls
        self.catalog = read(STAGE / "identities.json")
        self.bindings = {b["record_id"]: b for b in read(STAGE / "bindings.json")}
        self.worker = PrincipalContext(
            tenant_id=state.tenant_id,
            principal_id=PrincipalId("rook-downstream-worker"),
            compartments=frozenset(state.worker_compartments),
            policy_version=1,
        )
        self.journal = CorpusExecutionJournal(run / "events.jsonl", state.execution_id)

    def ingest(self, rows, at):
        app = self.executor.application
        for row in rows:
            self.clock.advance_to(datetime.fromisoformat(row["available_at"]))
            appended, bindings = append_fixed(
                row,
                self.bindings[row["record_id"]],
                self.catalog,
                tenant=self.state.tenant_id,
                evidence=app.evidence,
                registry=app.objects,
                now=self.clock.now(),
            )
            shared.append(
                self.run / "ingestion.jsonl",
                dict(
                    record_id=row["record_id"],
                    evidence_id=appended.evidence.evidence_id,
                    route=appended.semantic_route.value,
                    binding_count=len(bindings),
                    available_at=row["available_at"],
                ),
            )
        self.clock.advance_to(datetime.fromisoformat(at))
        # Normal durable outboxes are drained only after all fixed bindings complete.
        self.state = self.executor._drain_pending(self.state, self.worker)
        drained = shared.inspect_database(self.connect, self.state.tenant_id)
        if any(batch["status"] != "complete" for batch in drained["batches"]):
            raise RuntimeError("Assimilation still has incomplete batches; checkpoint not advanced")
        self.check_semantic_outcomes()
        self.state = self.state.model_copy(
            update={
                "next_ordinal": self.state.next_ordinal + len(rows),
                "updated_at": self.clock.now(),
            }
        )
        company = next(obj for obj in self.catalog if obj["key"] == "rook")
        company_id = app.objects.register(
            RegisterObjectRequest(
                tenant_id=self.state.tenant_id,
                kind=ObjectKind(company["kind"]),
                canonical_name=company["name"],
            ),
            "rook-fixed-register-rook",
        ).object.object_id
        self.executor._prepare_automatic_learning(
            self.state,
            self.worker,
            self.journal,
            fallback_owner_object_id=company_id,
            through_ordinal=self.state.next_ordinal - 1,
        )
        return shared.inspect_database(self.connect, self.state.tenant_id)

    def drain_learning(self):
        """Drain durable optional work at the checkpoint; failures cannot undo ingestion."""
        if not self.journal.path.exists():
            return
        for event in tuple(iter_execution_events(self.journal.path)):
            if event.event_type != "automatic_learning_obligation":
                continue
            ordinal = event.ordinal
            completed_id = f"automatic-learning-drain-{ordinal:08d}"
            if self.journal._event(completed_id) is not None:
                continue
            state = CorpusExecutionState.model_validate_json(json.dumps(event.details["state"]))
            owner = event.details["fallback_owner_object_id"]
            status, detail = "completed", {}
            try:
                self.executor._run_automatic_learning(
                    state,
                    self.worker,
                    self.journal,
                    fallback_owner_object_id=ObjectId(owner) if owner else None,
                    through_ordinal=ordinal,
                )
            except LearningRunIndeterminate:
                # Unknown physical-call state requires explicit recovery, even for optional work.
                raise
            except Exception as error:
                status, detail = "failed", {"error": type(error).__name__, "message": str(error)}
            self.journal.append(
                "automatic_learning_drain",
                status,
                event_id=completed_id,
                corpus_time=self.clock.now(),
                ordinal=ordinal,
                details=detail,
            )

    def check_semantic_outcomes(self):
        # Worker completion includes abstention. Do not qualify it as formed company State.
        with self.connect() as connection:
            rows = connection.execute(
                """SELECT semantic_run_id,terminal_outcome FROM semantic_runs.runs
                WHERE tenant_id=%s AND mode IN ('assimilate','reconcile')""",
                (str(self.state.tenant_id),),
            ).fetchall()
        for run_id, outcome in rows:
            if outcome and outcome.get("disposition") == "abstained_no_write":
                raise RuntimeError(f"State qualification stopped: {run_id} abstained_no_write")

    def ask(self, question, at):
        self.clock.advance_to(datetime.fromisoformat(at))
        q = dict(
            id=question["question_id"],
            compartments=question["principal_compartments"],
            question=question["question"],
            bootstrap_max_characters=100_000,
        )
        answer = shared.ask_question(self.executor, self.state, q, self.executor._config)
        before = self.calls()
        replay = shared.ask_question(
            self.executor, self.state, q, self.executor._config, snapshot=answer.snapshot
        )
        if not replay.replayed or before != self.calls():
            raise RuntimeError("Question replay was not call-free")
        self.state = self.state.model_copy(update={"updated_at": self.clock.now()})
        return dict(answer=answer.model_dump(mode="json"), replay_call_free=True)


def drive(runtime, rows, ops, run, *, pause_after=None):
    """Only advance the checkpoint after durable work and its review artifact both succeed."""
    cursor_path = run / "cursor.json"
    cursor = read(cursor_path)["next_operation"] if cursor_path.exists() else 0
    runtime.drain_learning()
    for index in range(cursor, len(ops)):
        op = ops[index]
        if op["kind"] == "ingest":
            value = runtime.ingest([rows[i] for i in op["indexes"]], op["at"])
        else:
            value = runtime.ask(op["question"], op["at"])
        write(
            run / f"operation-{index:04}-{uuid.uuid4().hex[:12]}.json",
            dict(operation=op, result=value, execution_state=runtime.state.model_dump(mode="json")),
        )
        write(
            cursor_path, dict(next_operation=index + 1, state=runtime.state.model_dump(mode="json"))
        )
        runtime.drain_learning()
        if (
            pause_after is not None
            and runtime.state.next_ordinal > pause_after
            and (index + 1 == len(ops) or ops[index + 1]["kind"] == "ingest")
        ):
            break


def pilot_inputs(through=None):
    rows = source_rows()
    questions = read(STAGE / "questions.json")
    if through is not None:
        if through not in {q["cutoff"] for q in questions}:
            raise ValueError("Cutoff must be an existing question checkpoint")
        rows = [r for r in rows if r["available_at"] <= through]
        questions = [q for q in questions if q["cutoff"] <= through]
    return rows, questions


def preflight(through=None):
    proof = validate()
    rows, questions = pilot_inputs(through)
    ops = operations(rows, questions)
    return dict(
        **proof,
        runtime_digest=fingerprint(),
        through=through,
        selected_records=len(rows),
        operation_count=len(ops),
        ingestion_chunks=[len(op["indexes"]) for op in ops if op["kind"] == "ingest"],
        question_count=sum(op["kind"] == "question" for op in ops),
        proof_boundary="offline orchestration preflight; no downstream semantic execution",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--preflight", type=Path)
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--max-calls", type=int)
    parser.add_argument("--max-embedding-calls", type=int)
    parser.add_argument("--max-learning-calls", type=int)
    parser.add_argument("--through", help="Freeze inputs through this question cutoff (UTC)")
    parser.add_argument(
        "--pause-after", type=int, help="Pause after this record checkpoint and its questions"
    )
    args = parser.parse_args()
    proof = preflight(args.through)
    if not args.authorize_live:
        if (
            args.resume
            or args.max_calls is not None
            or args.max_embedding_calls is not None
            or args.max_learning_calls is not None
            or args.pause_after is not None
        ):
            parser.error("Execution options require --authorize-live")
        path = RUNS / ("preflight-" + uuid.uuid4().hex[:12] + ".json")
        write(path, proof)
        print(json.dumps(dict(preflight=str(path), **proof), indent=2))
        return
    if (
        not args.max_calls
        or args.max_calls < 1
        or not args.max_embedding_calls
        or args.max_embedding_calls < 1
        or args.max_learning_calls is None
        or args.max_learning_calls < 0
    ):
        parser.error(
            "Live execution requires model, embedding and explicit optional Learning call caps"
        )
    if not args.preflight or any(
        read(args.preflight).get(k) != proof[k]
        for k in ("runtime_digest", "through", "selected_records")
    ):
        parser.error("A matching current offline preflight is required")
    config = CorpusExecutionConfig(
        assimilation_batch_size=20,
        bootstrap_max_characters=100_000,
        search_max_results=100,
        search_max_characters=100_000,
        max_search_rounds=3,
        provider_id="rook-downstream-v1",
        model_version="gpt-5.6-sol",
        live_model_enabled=True,
        reasoning_effort="medium",
        provider_timeout_seconds=300,
        physical_call_limit=args.max_calls,
    )
    rows, questions = pilot_inputs(args.through)
    ops = operations(rows, questions)
    boundaries = {
        max(op["indexes"]) + 1
        for i, op in enumerate(ops)
        if op["kind"] == "ingest" and (i + 1 == len(ops) or ops[i + 1]["kind"] == "question")
    }
    if args.pause_after is not None and args.pause_after not in boundaries:
        parser.error("Pause record count must be an existing question checkpoint")
    run = args.resume or RUNS / ("live-" + uuid.uuid4().hex[:12])
    frozen = dict(
        runtime_digest=proof["runtime_digest"],
        config=config.model_dump(mode="json"),
        embedding_cap=args.max_embedding_calls,
        learning_cap=args.max_learning_calls,
        through=args.through,
        selected_records=len(rows),
    )
    if args.resume:
        old = read(run / "frozen.json")
        if any(old[k] != v for k, v in frozen.items()):
            parser.error("Resume configuration or runtime changed; retain original run")
        database = old["database"]
    else:
        run.mkdir(parents=True, exist_ok=False)
        database = "fyralis_rook_downstream_" + uuid.uuid4().hex[:12]
        write(run / "frozen.json", dict(**frozen, database=database))
    # Check provider credentials before creating a new database. Never log credentials.
    embeddings = Embeddings(run, args.max_embedding_calls, OpenAIEmbeddingTransport())
    transport = DemoTransport(run, args.max_calls, args.max_learning_calls)
    provider = CodexCliProvider(
        CodexCliConfig(model="gpt-5.6-sol", reasoning_effort="medium", timeout_seconds=300),
        runner=transport,
    )
    url = "postgresql:///" + database
    if not args.resume:
        with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))

    def connect():
        return psycopg.connect(url)

    with connect() as connection:
        apply_migrations(connection)
    instant = datetime.fromisoformat(rows[0]["available_at"])
    state = CorpusExecutionState(
        execution_id=run.name,
        corpus_digest=proof["runtime_digest"],
        runtime_digest=proof["runtime_digest"],
        configuration_digest=config.digest(),
        database_identity=hashlib.sha256(url.encode()).hexdigest(),
        partition=CorpusPartition.OPEN,
        company_id=read(STAGE / "manifest.json")["version"],
        tenant_id=TenantId(run.name),
        worker_compartments=tuple(sorted({c for r in rows for c in r["required_compartments"]})),
        total_ordinals=len(rows),
        started_at=instant,
        updated_at=instant,
    )
    if (run / "cursor.json").exists():
        state = CorpusExecutionState.model_validate_json(
            json.dumps(read(run / "cursor.json")["state"])
        )
    clock = MutableCorpusClock(state.updated_at)
    executor = CompanyYearCorpusExecutor.compose(
        connect,
        config=config,
        clock=clock,
        model=provider,
        scientific_learning_model=provider,
        state_embedding_transport=embeddings,
    )
    runtime = Runtime(
        executor, clock, state, run, connect, lambda: (transport.calls, embeddings.calls)
    )
    failure = None
    try:
        drive(runtime, rows, ops, run, pause_after=args.pause_after)
        if fingerprint() != proof["runtime_digest"]:
            raise RuntimeError("Runtime or frozen inputs changed during execution")
    except Exception as error:
        failure = dict(error=repr(error), traceback=traceback.format_exc())
        shared.append(run / "failures.jsonl", failure)
    finally:
        receipt = dict(
            completed=(failure is None and read(run / "cursor.json")["next_operation"] == len(ops)),
            mandatory_status=(
                "failed"
                if failure
                else "complete"
                if read(run / "cursor.json")["next_operation"] == len(ops)
                else "paused"
            ),
            failure=failure,
            database=database,
            physical_calls=transport.calls,
            learning_physical_calls=transport.learning_calls,
            embedding_calls=embeddings.calls,
            runtime_unchanged=fingerprint() == proof["runtime_digest"],
        )
        write(run / ("receipt-" + uuid.uuid4().hex[:12] + ".json"), receipt)
        dump_postgres_database(url, run / ("checkpoint-" + uuid.uuid4().hex[:12] + ".dump"))
        print(json.dumps(dict(run=str(run), **receipt), indent=2))
    if failure:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
