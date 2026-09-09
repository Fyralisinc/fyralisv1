import json
from datetime import datetime
from types import SimpleNamespace

import pytest

from fyralis.app.companyyear import (
    CompanyYearCorpusExecutor,
    CorpusExecutionConfig,
    CorpusExecutionState,
    MutableCorpusClock,
)
from fyralis.evaluation.corpus import CorpusPartition
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import TenantId
from fyralis.objects import ObjectKind, ObjectRegistry, RegisterObjectRequest
from scripts.prepare_rook_demo import STAGE, source_rows
from scripts.run_rook_demo import Embeddings, drive, operations, read


def state():
    at = datetime.fromisoformat(source_rows()[0]["available_at"])
    return CorpusExecutionState(
        execution_id="runner-test",
        corpus_digest="a" * 64,
        runtime_digest="b" * 64,
        configuration_digest="c" * 64,
        database_identity="d" * 64,
        partition=CorpusPartition.OPEN,
        company_id="rook",
        tenant_id=TenantId("rook"),
        worker_compartments=("security",),
        total_ordinals=238,
        started_at=at,
        updated_at=at,
    )


def test_schedule_releases_all_sources_once_and_never_leaks_future():
    rows = source_rows()
    questions = read(STAGE / "questions.json")
    ops = operations(rows, questions)
    consumed = []
    asked = []
    for op in ops:
        if op["kind"] == "ingest":
            assert 1 <= len(op["indexes"]) <= 20
            assert op["partial"] == (len(op["indexes"]) < 20)
            consumed.extend(op["indexes"])
        else:
            assert consumed == [i for i, row in enumerate(rows) if row["available_at"] <= op["at"]]
            assert set(op["question"]) == {
                "question_id",
                "cutoff",
                "question",
                "principal_compartments",
                "temporal_mode",
            }
            asked.append(op["question"]["question_id"])
    assert consumed == list(range(238))
    assert sorted(asked) == sorted(q["question_id"] for q in questions)
    assert len(asked) == 66


class FakeRuntime:
    def __init__(self, fail=None):
        self.state = state()
        self.fail = fail
        self.trace = []

    def ingest(self, rows, at):
        self.trace.append(("ingest", [r["record_id"] for r in rows]))
        if self.fail == "ingest":
            raise RuntimeError("injected ingest failure")
        self.state = self.state.model_copy(
            update={
                "next_ordinal": self.state.next_ordinal + len(rows),
            }
        )
        return {"state_snapshot": "controlled"}

    def drain_learning(self):
        pass

    def ask(self, question, at):
        self.trace.append(("ask", question["question_id"]))
        if self.fail == "question":
            raise RuntimeError("injected QA failure")
        return {"answer": "controlled"}


@pytest.mark.parametrize("fail", ["ingest", "question"])
def test_failure_and_resume_do_not_skip_work_or_leak_later_records(tmp_path, fail):
    rows = source_rows()
    q = read(STAGE / "questions.json")[0]
    ops = [
        dict(kind="ingest", indexes=[0], at=rows[0]["available_at"]),
        dict(kind="question", question=q, at=q["cutoff"]),
        dict(kind="ingest", indexes=[1], at=rows[1]["available_at"]),
    ]
    runtime = FakeRuntime(fail)
    with pytest.raises(RuntimeError, match="injected"):
        drive(runtime, rows, ops, tmp_path)
    cursor_path = tmp_path / "cursor.json"
    if fail == "ingest":
        assert not cursor_path.exists()
    else:
        assert read(cursor_path)["next_operation"] == 1
        assert len(runtime.trace) == 2
    resumed = FakeRuntime()
    if cursor_path.exists():
        resumed.state = CorpusExecutionState.model_validate_json(
            json.dumps(read(cursor_path)["state"])
        )
    drive(resumed, rows, ops, tmp_path)
    assert read(cursor_path)["next_operation"] == 3
    assert resumed.state.next_ordinal == 3
    calls = len(resumed.trace)
    drive(resumed, rows, ops, tmp_path)
    assert len(resumed.trace) == calls


def test_embedding_cap_counts_failed_attempts_and_survives_restart(tmp_path):
    calls = []

    def failed(texts):
        calls.append(texts)
        raise RuntimeError("provider failed")

    transport = SimpleNamespace(embed=failed)
    first = Embeddings(tmp_path, 1, transport)
    with pytest.raises(RuntimeError, match="provider failed"):
        first.embed(("question",))
    assert read(next(tmp_path.glob("embedding-*.json")))["status"] == "failed"
    resumed = Embeddings(tmp_path, 1, transport)
    with pytest.raises(RuntimeError, match="budget exhausted"):
        resumed.embed(("question",))
    assert len(calls) == 1


def test_real_composition_wires_workers_qa_and_learning_without_calls(connection_factory):
    class NoCalls:
        model_id = "test"
        model_digest = "a" * 64
        dimensions = 512

        def __getattr__(self, name):
            def forbidden(*args, **kwargs):
                raise AssertionError("Unexpected model or embedding call: " + name)

            return forbidden

    control = NoCalls()
    executor = CompanyYearCorpusExecutor.compose(
        connection_factory,
        config=CorpusExecutionConfig(assimilation_batch_size=20, max_search_rounds=3),
        clock=MutableCorpusClock(state().started_at),
        model=control,
        scientific_learning_model=control,
        state_embedding_transport=control,
    )
    app = executor.application
    assert app.assimilation is not None
    assert app.reconciliation is not None
    assert app.retrieval is not None
    assert app.answering is not None
    assert app.scientific_learning_loop is not None


def test_full_controlled_driver_and_completed_replay(tmp_path):
    rows = source_rows()
    ops = operations(rows, read(STAGE / "questions.json"))
    runtime = FakeRuntime()
    drive(runtime, rows, ops, tmp_path)
    assert runtime.state.next_ordinal == 239
    assert sum(kind == "ask" for kind, _ in runtime.trace) == 66
    assert sum(len(value) for kind, value in runtime.trace if kind == "ingest") == 238
    count = len(runtime.trace)
    drive(runtime, rows, ops, tmp_path)
    assert len(runtime.trace) == count


@pytest.mark.parametrize("batch_status", ["complete", "retryable", "abstained"])
def test_fixed_bindings_finish_before_workers_and_learning(
    tmp_path, monkeypatch, batch_status, connection_factory, tenant
):
    from scripts import run_rook_demo as runner

    trace = []

    def check(self):
        if batch_status == "abstained":
            raise RuntimeError("abstained_no_write")

    monkeypatch.setattr(runner.Runtime, "check_semantic_outcomes", check)
    original = state().model_copy(update={"tenant_id": tenant})
    clock = MutableCorpusClock(original.started_at)
    object_registry = ObjectRegistry(
        connection_factory, EvidenceLedger(connection_factory, clock=clock), clock=clock
    )
    company_request = RegisterObjectRequest(
        tenant_id=tenant, kind=ObjectKind.ORGANIZATION, canonical_name="Rook Systems"
    )
    company_id = object_registry.register(
        company_request, "rook-fixed-register-rook"
    ).object.object_id
    rows = source_rows()[:2]

    def fixed(row, *args, **kwargs):
        trace.append(("fixed", row["record_id"]))
        return SimpleNamespace(
            evidence=SimpleNamespace(evidence_id=row["record_id"]),
            semantic_route=SimpleNamespace(value="assimilate"),
        ), []

    monkeypatch.setattr(runner, "append_fixed", fixed)
    monkeypatch.setattr(
        runner.shared,
        "inspect_database",
        lambda *a: {
            "saved_state": True,
            "batches": [{"status": "complete" if batch_status == "abstained" else batch_status}],
        },
    )

    def drain(current, principal):
        trace.append(("drain", current.next_ordinal))
        return current

    def learn(current, principal, journal, **kwargs):
        trace.append(("prepare_learning", kwargs["through_ordinal"]))
        assert kwargs["fallback_owner_object_id"] == company_id

    executor = SimpleNamespace(
        application=SimpleNamespace(evidence=object(), objects=object_registry),
        _drain_pending=drain,
        _prepare_automatic_learning=learn,
    )
    runtime = runner.Runtime(executor, clock, original, tmp_path, None, lambda: (0, 0))
    if batch_status != "complete":
        with pytest.raises(RuntimeError, match=r"incomplete batches|abstained_no_write"):
            runtime.ingest(rows, rows[-1]["available_at"])
        assert runtime.state.next_ordinal == 1
        assert not any(event[0] == "learning" for event in trace)
        return
    result = runtime.ingest(rows, rows[-1]["available_at"])
    assert result["saved_state"]
    assert trace == [
        ("fixed", rows[0]["record_id"]),
        ("fixed", rows[1]["record_id"]),
        ("drain", 1),
        ("prepare_learning", 2),
    ]


@pytest.mark.parametrize("replayed", [True, False])
def test_qa_uses_principal_and_saved_snapshot_and_checks_replay(tmp_path, monkeypatch, replayed):
    from scripts import run_rook_demo as runner

    seen = []

    def ask(executor, current, q, config, *, snapshot=None):
        seen.append((q, snapshot))
        return SimpleNamespace(
            snapshot="snapshot-1", replayed=replayed, model_dump=lambda **kwargs: {"cited": True}
        )

    monkeypatch.setattr(runner.shared, "ask_question", ask)
    executor = SimpleNamespace(_config=CorpusExecutionConfig())
    original = state()
    runtime = runner.Runtime(
        executor, MutableCorpusClock(original.started_at), original, tmp_path, None, lambda: (0, 0)
    )
    q = next(q for q in read(STAGE / "questions.json") if q["principal_compartments"])
    if replayed:
        assert runtime.ask(q, q["cutoff"])["replay_call_free"]
    else:
        with pytest.raises(RuntimeError, match="call-free"):
            runtime.ask(q, q["cutoff"])
    assert seen[0][0]["compartments"] == q["principal_compartments"]
    assert seen[0][0]["question"] == q["question"]
    assert seen[0][1] is None
    assert seen[1][1] == "snapshot-1"


def test_model_transport_cap_survives_restart(tmp_path, monkeypatch):
    import subprocess

    from scripts import run_changing_company_story as shared
    from scripts.run_changing_company_story import RecordingTransport

    calls = []

    def process(command, prompt, workspace, timeout, **kwargs):
        calls.append(prompt)
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(shared, "_run_process", process)
    run = tmp_path / "run"
    workspace = tmp_path / "workspace"
    run.mkdir()
    workspace.mkdir()
    first = RecordingTransport(run, limit=1)
    first(["unused"], "controlled input", workspace, 1)
    resumed = RecordingTransport(run, limit=1)
    resumed.calls = len(list(run.glob("physical-*")))
    with pytest.raises(RuntimeError, match="budget exhausted"):
        resumed(["unused"], "second input", workspace, 1)
    assert calls == ["controlled input"]


def test_first_checkpoint_is_hard_bounded():
    from scripts.run_rook_demo import pilot_inputs

    rows, questions = pilot_inputs("2026-07-03T23:59:59Z")
    assert len(rows) == 18
    assert [q["question_id"] for q in questions] == ["Q001", "Q002", "Q003"]
    assert all(r["available_at"] <= "2026-07-03T23:59:59Z" for r in rows)
    assert len(operations(rows, questions)) == 4
    with pytest.raises(ValueError, match="existing"):
        pilot_inputs("2026-07-04T23:59:59Z")


@pytest.mark.parametrize(
    "disposition,stops",
    [
        ("abstained_no_write", True),
        ("completed_no_change", False),
        ("completed_with_writes", False),
        ("completed_with_investigations", False),
    ],
)
def test_qualification_rejects_abstention_only(disposition, stops, tmp_path):
    from contextlib import contextmanager

    from scripts.run_rook_demo import Runtime

    @contextmanager
    def connect():
        yield SimpleNamespace(
            execute=lambda *a: SimpleNamespace(
                fetchall=lambda: [("recorded-run", {"disposition": disposition})]
            )
        )

    runtime = Runtime(None, None, state(), tmp_path, connect, lambda: (0, 0))
    if stops:
        with pytest.raises(RuntimeError, match="abstained_no_write"):
            runtime.check_semantic_outcomes()
    else:
        runtime.check_semantic_outcomes()


@pytest.mark.parametrize("crash", [False, True])
def test_durable_optional_failure_never_rewinds_mandatory_cursor(tmp_path, crash):
    from fyralis.app.companyyear_bundle import CorpusExecutionJournal
    from scripts.run_rook_demo import Runtime

    class Crash(BaseException):
        pass

    class OptionalRuntime(FakeRuntime):
        drain_learning = Runtime.drain_learning

        def __init__(self, *, first=False):
            super().__init__()
            self.journal = CorpusExecutionJournal(
                tmp_path / "events.jsonl", self.state.execution_id
            )
            self.worker = object()
            self.clock = SimpleNamespace(now=lambda: self.state.updated_at)
            self.first = first
            self.executor = SimpleNamespace(_run_automatic_learning=self.learn)

        def learn(self, *args, **kwargs):
            assert read(tmp_path / "cursor.json")["next_operation"] == 1
            self.trace.append(("optional", kwargs["through_ordinal"]))
            if self.first and crash:
                raise Crash()
            raise ValueError("Rejected unsupported Learning")

        def ingest(self, rows, at):
            result = super().ingest(rows, at)
            self.journal.append(
                "automatic_learning_obligation",
                "pending",
                event_id="obligation-1",
                ordinal=1,
                details={
                    "state": self.state.model_dump(mode="json"),
                    "fallback_owner_object_id": None,
                },
            )
            return result

    rows = source_rows()[:1]
    ops = [dict(kind="ingest", indexes=[0], at=rows[0]["available_at"])]
    runtime = OptionalRuntime(first=True)
    if crash:
        with pytest.raises(Crash):
            drive(runtime, rows, ops, tmp_path)
    else:
        drive(runtime, rows, ops, tmp_path)
    assert read(tmp_path / "cursor.json")["next_operation"] == 1
    resumed = OptionalRuntime()
    resumed.state = CorpusExecutionState.model_validate_json(
        json.dumps(read(tmp_path / "cursor.json")["state"])
    )
    drive(resumed, rows, ops, tmp_path)
    assert not any(kind == "ingest" for kind, _ in resumed.trace)
    assert resumed.journal._event("automatic-learning-drain-00000001").status == "failed"
    calls = len(resumed.trace)
    drive(resumed, rows, ops, tmp_path)
    assert len(resumed.trace) == calls


def test_staged_pause_continues_same_cursor_without_rereading_sources(tmp_path):
    rows = source_rows()
    ops = operations(rows, read(STAGE / "questions.json"))
    runtime = FakeRuntime()
    drive(runtime, rows, ops, tmp_path, pause_after=18)
    assert runtime.state.next_ordinal == 19
    assert ops[read(tmp_path / "cursor.json")["next_operation"]]["kind"] == "ingest"
    before = len(runtime.trace)
    drive(runtime, rows, ops, tmp_path, pause_after=78)
    assert runtime.state.next_ordinal == 79
    assert all(
        value[0] != rows[0]["record_id"]
        for kind, value in runtime.trace[before:]
        if kind == "ingest"
    )
    drive(runtime, rows, ops, tmp_path)
    assert runtime.state.next_ordinal == 239
    assert sum(len(value) for kind, value in runtime.trace if kind == "ingest") == 238
