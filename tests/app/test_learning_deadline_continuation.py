"""Native worker deadline continuation under original journals, authority and budgets."""

from unittest.mock import Mock

import pytest

from fyralis.app.learning_receipts import read_learning_result
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock
from fyralis.objects import ObjectRegistry
from fyralis.providers.codex_transport import CodexCliTimeout
from fyralis.providers.conversation_usage import ConversationAllowanceExceeded
from fyralis.retrieval import PostgresRetrieval
from tests.support.app_background_learning import _batches
from tests.support.app_native_learning_worker_pilot import NativePilotWorker
from tests.support.semantic_loop_native_learning_pass import PassModel
from tests.support.semantic_loop_scientific_learning import _runtime


class DeadlineAfterCommit(PassModel):
    def run_learning_pass_with_tools(self, *a, **k):
        super().run_learning_pass_with_tools(*a, **k)
        raise CodexCliTimeout("Original completed contact deadline")


class PausingQuestionModel(PassModel):
    def __init__(self):
        super().__init__()
        self.ids = ()
        self.admission = Mock()

    def preflight_stage(self, stage):
        assert stage == "learning-pass"
        self.admission()

    def run_learning_pass_with_tools(self, request, select, prepare, *, resume_seed_ids=None):
        self.sessions += 1
        if resume_seed_ids is None:
            self.ids = select(self.discover_learning(request))
        ids = self.ids if resume_seed_ids is None else resume_seed_ids
        for seed in ids:
            question = prepare(seed)
            if resume_seed_ids is None and seed == self.ids[1]:
                question.explain("Pending bounded research; no final judgment.")
                question.checkpoint_budget({"tool": "question_completed", "arguments": {}})
                return
            self.write = False
            output = self.test_learning_hypothesis(question.current())
            question.explain(output.reason)
            question.submit(output)


@pytest.fixture
def build(connection_factory, instant, tenant):
    def make(model):
        ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
        objects = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
        loop, _, request = _runtime(
            connection_factory, instant, ledger, objects, tenant, model, fallback_owner=True
        )
        _batches(connection_factory, request.principal, 1, 5)
        worker = NativePilotWorker(connection_factory, loop, PostgresRetrieval(connection_factory))
        return worker, loop, request

    return make


def test_committed_native_pass_advances_despite_physical_timeout_and_cold_replay(
    build, connection_factory
):
    model = DeadlineAfterCommit()
    worker, loop, request = build(model)
    result = worker.run_once(request.principal, max_passes=1)
    assert result["status"] in {"running", "completed"}, result
    assert result["processed_through_sequence"] > 0
    assert result["passes"][-1]["contact_failure"]["error_type"] == "CodexCliTimeout"
    assert result["passes"][-1]["contact_failure"]["error"] == "Original completed contact deadline"
    assert model.sessions == 1
    with connection_factory() as c:
        receipt = c.execute(
            "SELECT result FROM semantic_runs.background_learning_jobs WHERE job_id=%s",
            (result["job_id"],),
        ).fetchone()[0]
        assert receipt["result_format"] == "pass_receipts"
        stored = read_learning_result(receipt)
        assert stored == result
    replay = loop.run_pass_with_tools(*worker.requests)
    assert replay.replayed and model.sessions == 1


def test_normal_checkpoint_continues_same_job_without_manual_resume(build, connection_factory):
    model = PausingQuestionModel()
    worker, _, request = build(model)
    paused = worker.run_once(request.principal, max_passes=1, hold_on_failure=True)
    assert paused["status"] == "budget_paused", paused
    first_id = model.ids[0]
    with connection_factory() as c:
        original = c.execute(
            "SELECT terminal_outcome FROM semantic_runs.learning_seeds WHERE seed_id=%s",
            (first_id,),
        ).fetchone()[0]
    resumed = worker.run_once(request.principal, max_passes=1, hold_on_failure=True)
    assert (
        resumed["status"] in {"running", "completed"} and resumed["job_id"] == paused["job_id"]
    ), resumed
    assert resumed["processed_through_sequence"] > 0 and model.sessions == 2
    with connection_factory() as c:
        assert (
            c.execute(
                "SELECT terminal_outcome FROM semantic_runs.learning_seeds WHERE seed_id=%s",
                (first_id,),
            ).fetchone()[0]
            == original
        )
    # Ordinary checkpoints already live in the native journal; they are not failures.
    assert worker.inspect_job(request.principal, paused["job_id"])["previous_failures"] == []


def test_held_allowance_blocks_checkpoint_continuation_before_journal_mutation(
    build, connection_factory
):
    model = PausingQuestionModel()
    worker, _, request = build(model)
    paused = worker.run_once(request.principal, max_passes=1, hold_on_failure=True)
    before = worker._scoped_job(request.principal, paused["job_id"])
    model.admission.side_effect = ConversationAllowanceExceeded("Original held allowance")
    with pytest.raises(ConversationAllowanceExceeded, match="held allowance"):
        worker.run_once(request.principal, max_passes=1, hold_on_failure=True)
    assert worker._scoped_job(request.principal, paused["job_id"]) == before
    assert model.sessions == 1


@pytest.mark.parametrize("fault", [PermissionError, RuntimeError])
def test_completed_research_does_not_hide_genuine_host_or_authorization_faults(build, fault):
    class FailedContact(PassModel):
        def run_learning_pass_with_tools(self, *args, **kwargs):
            super().run_learning_pass_with_tools(*args, **kwargs)
            raise fault("Original genuine fault")

    model = FailedContact()
    worker, _, request = build(model)
    result = worker.run_once(request.principal, max_passes=1, hold_on_failure=True)
    assert result["status"] == "failed" and result["error_type"] == fault.__name__
    assert result["error"] == "Original genuine fault" and result["seed_outcomes"]
    assert "processed_through_sequence" not in result
    assert worker.run_once(request.principal, hold_on_failure=True)["status"] == "failed"
    assert model.sessions == 1


def test_changed_profile_cannot_automatically_resume_an_ordinary_checkpoint(build):
    model = PausingQuestionModel()
    worker, _, request = build(model)
    paused = worker.run_once(request.principal, max_passes=1, hold_on_failure=True)
    before = worker._scoped_job(request.principal, paused["job_id"])
    worker.execution_profile = {"changed": True}
    assert worker.run_once(request.principal, hold_on_failure=True)["status"] == "settings_mismatch"
    assert worker._scoped_job(request.principal, paused["job_id"]) == before
    assert model.sessions == 1


@pytest.mark.parametrize("restart", [False, True])
@pytest.mark.parametrize("failure", ["IncompleteRead", "TimeoutError"])
def test_truncated_learning_stream_retries_same_question_with_original_charge(
    build,
    tmp_path,
    restart,
    failure,
):
    import json
    from datetime import UTC, datetime, timedelta
    from types import SimpleNamespace

    from fyralis.providers.codex_transport import CodexCliConfig, CodexCliExecutionError
    from fyralis.providers.pursuit_dispatch import PursuitDispatch, PursuitGatewayAllowance
    from scripts.serve_company_preview import AskCalls

    directory = tmp_path / "calls"
    calls = AskCalls(directory, calls=2)
    calls.configure_pursuits(CodexCliConfig(model="synthetic"), lambda: None)

    def contact(question, *, truncated):
        scope = PursuitDispatch(
            "native-learning",
            lambda *_: None,
            lambda *_, **__: None,
            lambda: SimpleNamespace(deadline=datetime.now(UTC) + timedelta(minutes=10)),
            False,
            lambda: None,
        )
        stage = directory / "pursuit-http" / ("failed" if truncated else "retry")
        stage.mkdir(parents=True)
        gateway = PursuitGatewayAllowance(
            scope,
            model="synthetic",
            record_response=lambda key, raw: (stage / (key + ".body")).write_bytes(raw),
            host_reserve=calls.reserve_http,
            host_finish=calls.finish_http,
        )
        prompt = "HOST LEARNING INPUT\n" + json.dumps({"question": question})
        raw = json.dumps(
            {
                "store": False,
                "stream": True,
                "tools": [],
                "tool_choice": "none",
                "input": [{"role": "user", "content": prompt}],
            }
        ).encode()
        key = gateway.reserve("ask", True, raw)
        response = {"id": "resp-first", "status": "in_progress"}
        event = "response.created"
        if not truncated:
            event = "response.completed"
            response = {
                "id": "resp-retry",
                "status": "completed",
                "usage": {"input_tokens": 3, "output_tokens": 4},
            }
        body = ("data: " + json.dumps({"type": event, "response": response}) + "\n\n").encode()
        gateway.finish(key, True, body, 200, failure if truncated else None)
        (stage / "prompt.txt").write_text(prompt)
        (stage / "transport.json").write_text(
            json.dumps({"closed": True, "events": gateway.events})
        )

    class TruncatedModel(PassModel):
        def preflight_stage(self, stage):
            calls.stage_preflight(stage)

        def run_learning_pass_with_tools(self, request, select, prepare, *, resume_seed_ids=None):
            self.sessions += 1
            if resume_seed_ids is None:
                self.ids = select(self.discover_learning(request))
                first = prepare(self.ids[0])
                self.write = False
                outcome = self.test_learning_hypothesis(first.current())
                first.explain(outcome.reason)
                first.submit(outcome)
                second = prepare(self.ids[1])
                contact(second.current().hypothesis, truncated=True)
                if failure == "TimeoutError":
                    raise CodexCliTimeout("Codex CLI exceeded the 10.9s deadline")
                raise CodexCliExecutionError("CLI lost its stream")
            assert resume_seed_ids == self.ids[1:]
            second = prepare(resume_seed_ids[0])
            with pytest.raises(PermissionError, match="only the pending questions"):
                calls.reserve_http(b'{"input":"foreign work"}')
            assert calls.budget.snapshot()["physical_calls"] == 1
            contact(second.current().hypothesis, truncated=False)
            self.write = False
            outcome = self.test_learning_hypothesis(second.current())
            second.explain(outcome.reason)
            second.submit(outcome)

    model = TruncatedModel()
    worker, loop, request = build(model)
    original = {}

    def permit(questions):
        inspection = worker.inspect_job(request.principal, worker.requests[0].learning_run_id)
        original["outcome"] = inspection["result"]["seed_outcomes"][0]
        original["usage"] = calls.budget.snapshot()
        assert original["usage"]["unknown_input_calls"] == original["usage"]["physical_calls"] == 1
        original["receipt"] = (directory / "call-0001-failure.json").read_bytes()
        assert calls.prepare_learning_stream_retry(("foreign question",)) is None
        return calls.prepare_learning_stream_retry(questions)

    try:
        if restart:
            first = worker.run_once(request.principal, max_passes=1, hold_on_failure=True)
            assert first["status"] == "failed"
            assert (
                worker.run_once(request.principal, max_passes=1, hold_on_failure=True)["status"]
                == "failed"
            )
            calls.close()
            calls = AskCalls(directory, calls=2, resume=True)
            calls.configure_pursuits(CodexCliConfig(model="synthetic"), lambda: None)
        result = worker.run_once(
            request.principal,
            max_passes=1,
            hold_on_failure=True,
            recover_truncated_stream=permit,
        )
        assert result["status"] in {"running", "completed"}
        assert result["job_id"] == worker.requests[0].learning_run_id
        assert (
            result["seed_outcomes"][0] == original["outcome"] and len(result["seed_outcomes"]) == 2
        )
        assert result["processed_through_sequence"] > 0 and model.sessions == 2
        assert (directory / "call-0001-failure.json").read_bytes() == original["receipt"]
        final = calls.budget.snapshot()
        assert final["physical_calls"] == 2 and final["reported_input_calls"] == 1
        assert final["unknown_input_calls"] == 1 and final["in_flight_calls"] == 0
        assert final["reserved_input_tokens"] == original["usage"]["reserved_input_tokens"]
        with pytest.raises(ConversationAllowanceExceeded):
            calls.stage_preflight("learning-host-settlement")
        assert loop.run_pass_with_tools(*worker.requests).replayed and model.sessions == 2
    finally:
        calls.close()
