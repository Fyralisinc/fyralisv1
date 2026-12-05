"""One authenticated conversation completes through native answer, report and source custody."""

import asyncio
import json
from copy import copy
from dataclasses import replace
from threading import Event

import pytest

from fyralis.answering import PostgresProductRequests
from fyralis.app import GoalHostPolicy
from fyralis.foundation import EvidenceId
from fyralis.semantic_loop import AnswerCall
from fyralis.semantic_loop.types import MessageInterpretation
from tests.goals.test_goal_clarifications import clarifications as clarifications
from tests.product.test_product_human_feedback import browser


async def request(app, headers, path, method="GET", body=None):
    sent = []

    async def receive():
        return {"type": "http.request", "body": json.dumps(body or {}).encode()}

    async def send(message):
        sent.append(message)

    await app(
        {"type": "http", "method": method, "path": path, "headers": list(headers)}, receive, send
    )
    raw = b"".join(m.get("body", b"") for m in sent[1:])
    data = [line[5:].lstrip() for line in raw.splitlines() if line.startswith(b"data:")]
    if data:
        raw = b"\n".join(data)
    return sent[0]["status"], json.loads(raw)


def setup(clarifications, kind, text, *, goal_version=None, report_allowed=True):
    runtime, model, viewer, goal, _, service, _ = clarifications()
    # The assessment fixture's separate writer does not configure runtime's
    # default-denied saved reader, which selected-Goal Ask now uses explicitly.
    runtime.goal_gaps._reader_authorizer = lambda principal, selected: (
        principal == viewer and selected.goal_id == goal.goal_id
    )
    actor = service._authorizer(viewer, goal.owner_object_id).actor_object_id
    policy = GoalHostPolicy(
        principal=viewer,
        actor_object_id=actor,
        clarification_owner_object_ids=frozenset({goal.owner_object_id})
        if report_allowed
        else frozenset(),
        product_goal_owner_object_ids=frozenset({goal.owner_object_id}),
    )
    original = model.deliberate

    def deliberate(turn):
        result = original(turn)
        if turn.question_user_message:
            interpretation = MessageInterpretation(
                report_kind=kind, report_passages=(text,) if kind != "none" else ()
            )
            result = result.model_copy(
                update={
                    "calls": tuple(
                        call.model_copy(update={"message_interpretation": interpretation})
                        if isinstance(call, AnswerCall)
                        else call
                        for call in result.calls
                    )
                }
            )
        return result

    model.deliberate = deliberate
    runtime = replace(runtime, goal_clarifications=service)
    app, _, headers = browser(runtime, policy)
    body = {
        "request_id": "unified-native",
        "question": text,
        "message_text": text,
        "message_context": "A selected overview says certificate confirmation is pending.",
        "goal_id": goal.goal_id,
        "goal_version_id": goal_version or goal.version_id,
    }
    return runtime, model, viewer, goal, app, headers, body


async def ask(app, headers, body):
    status, result = await request(app, headers, "/ask", "POST", body)
    assert status in {200, 202}, result
    if status == 202:
        status, result = await request(
            app, headers, "/ask/" + result["conversation_id"] + "/events"
        )
    assert result.get("status") == "completed", result
    return result


@pytest.mark.parametrize(
    "kind,text",
    [
        ("update", "The certificate was issued yesterday. What remains to verify?"),
        ("correction", "Correction: approval is still pending. What remains?"),
        (
            "suggestion",
            "I suggest verifying the certificate before rollout. What would that clarify?",
        ),
        ("none", "What if the certificate is issued tomorrow?"),
        ("none", "That explanation is too technical; explain simply."),
    ],
)
def test_native_mixed_or_nonreport_turn_replays_and_opens_its_sources(clarifications, kind, text):
    runtime, model, viewer, _goal, app, headers, body = setup(clarifications, kind, text)

    async def workflow():
        answer = await ask(app, headers, body)
        count = model.calls
        assert answer["segments"] and all(
            s["citations"] for s in answer["segments"] if s["factual"]
        )
        report = answer.get("message_receipt", {}).get("report")
        assert bool(report) == (kind != "none")
        if report:
            assert report["status"] == "saved_for_processing"
            status, source = await request(app, headers, "/evidence/" + report["evidence_id"])
            assert status == 200 and source["content"].startswith(text)
            evidence = runtime.evidence.get(
                viewer.tenant_id, EvidenceId(report["evidence_id"]), viewer
            )
            attrs = dict(evidence.candidate.attributes)
            assert attrs["authenticated_principal_id"] == str(viewer.principal_id)
            assert evidence.candidate.author_locator == "person-object:" + attrs["actor_object_id"]
        status, replay = await request(app, headers, "/ask/" + answer["conversation_id"])
        assert status == 200 and replay["segments"] == answer["segments"] and model.calls == count
        if report:
            assert replay["message_receipt"]["report"]["evidence_id"] == report["evidence_id"]
            status, retry = await request(
                app, headers, "/ask/" + answer["conversation_id"] + "/report", "POST", {}
            )
            assert (
                status == 200
                and retry["message_receipt"]["report"]["evidence_id"] == report["evidence_id"]
            )
            with runtime.connect() as c:
                assert (
                    c.execute(
                        "SELECT count(*) FROM evidence.items WHERE source_instance_id='fyralis:human-feedback:v1'"
                    ).fetchone()[0]
                    == 1
                )

    asyncio.run(workflow())


def test_goal_ask_acknowledges_before_saved_context_and_recovers(clarifications, monkeypatch):
    runtime, model, viewer, goal, app, headers, body = setup(
        clarifications,
        "none",
        "What remains to verify about the certificate?",
    )
    body.update(mode="quick_answer", thread_id="goal-ask-ack-thread")
    host = app._app._ask
    authorizer = runtime.goal_gaps._reader_authorizer
    store = runtime.answering.product_requests
    baseline_calls = model.calls

    async def exercise():
        # The accepting host loses its worker. A fresh host resumes the committed request.
        monkeypatch.setattr(
            host,
            "_start_request",
            lambda *args, **kwargs: asyncio.create_task(asyncio.sleep(0)),
        )
        status, ack = await request(app, headers, "/ask", "POST", body)
        assert status == 202 and ack["status"] == "pending", ack
        request_id = ack["conversation_id"]
        row = store.read(viewer, request_id)
        assert row["status"] == "pending" and row["answer"] is None
        queued = row["question_request"]
        assert "goal_saved_context" not in queued
        assert queued["snapshot"] is not None and model.calls == baseline_calls
        assessment_id = queued["goal_saved_selection"]["assessment_id"]
        assert assessment_id

        policy = GoalHostPolicy(
            principal=viewer,
            actor_object_id=host._actor,
            product_goal_owner_object_ids=frozenset({goal.owner_object_id}),
        )
        recovered_app, _, recovered_headers = await asyncio.to_thread(browser, runtime, policy)
        status, completed = await request(
            recovered_app,
            recovered_headers,
            f"/ask/{request_id}/events",
        )
        assert status == 200 and completed["status"] == "completed", completed
        assert completed["segments"] and completed["thread_id"] == body["thread_id"]
        saved = store.read(viewer, request_id)["question_request"]
        assert "goal_saved_selection" not in saved
        assert saved["goal_saved_context"]["goal_version_id"] == goal.version_id
        assert saved["goal_saved_context"]["records"][0]["record_id"] == assessment_id
        calls = model.calls
        status, replay = await request(recovered_app, recovered_headers, "/ask", "POST", body)
        assert status == 200 and replay["segments"] == completed["segments"]
        assert model.calls == calls

        followup = {**body, "request_id": "revoked-before-prep", "thread_id": "revoked-thread"}
        status, queued_again = await request(app, headers, "/ask", "POST", followup)
        assert status == 202
        monkeypatch.setattr(runtime.goal_gaps, "_reader_authorizer", lambda *_: False)
        denied_id = queued_again["conversation_id"]
        status, denied = await request(recovered_app, recovered_headers, f"/ask/{denied_id}/events")
        assert status == 200 and denied["status"] == "failed"
        assert store.read(viewer, denied_id)["error_code"] == "GoalGapDenied"
        assert "segments" not in denied and model.calls == calls
        monkeypatch.setattr(runtime.goal_gaps, "_reader_authorizer", authorizer)

    asyncio.run(exercise())


def test_stale_report_basis_is_corrected_in_place_without_regenerating_answer(clarifications):
    runtime, model, viewer, goal, app, headers, body = setup(
        clarifications,
        "correction",
        "Correction: the certificate is still pending. What remains?",
        goal_version="stale-goal-version",
    )

    async def workflow():
        answer = await ask(app, headers, body)
        calls = model.calls
        assert answer["message_receipt"]["report"]["status"] == "needs_review"
        row = runtime.answering.product_requests.read(viewer, answer["conversation_id"])
        assert row["question_request"]["message_goal_version_id"] == "stale-goal-version"
        assert row["question_request"].get("goal_saved_context") is None
        status, fixed = await request(
            app,
            headers,
            "/ask/" + answer["conversation_id"] + "/report",
            "POST",
            {"goal_version_id": goal.version_id},
        )
        assert (
            status == 200 and fixed["message_receipt"]["report"]["status"] == "saved_for_processing"
        )
        assert fixed["segments"] == answer["segments"] and model.calls == calls
        status, source = await request(
            app, headers, "/evidence/" + fixed["message_receipt"]["report"]["evidence_id"]
        )
        assert status == 200 and body["message_text"] in source["content"]

    asyncio.run(workflow())


def test_report_denial_preserves_answer_and_does_not_append_source(clarifications):
    runtime, _model, _viewer, _goal, app, headers, body = setup(
        clarifications,
        "update",
        "The certificate was issued yesterday. What remains?",
        report_allowed=False,
    )

    async def workflow():
        answer = await ask(app, headers, body)
        assert answer["segments"] and answer["message_receipt"]["report"]["status"] == "not_saved"
        with runtime.connect() as c:
            assert (
                c.execute(
                    "SELECT count(*) FROM evidence.items WHERE source_instance_id='fyralis:human-feedback:v1'"
                ).fetchone()[0]
                == 0
            )

    asyncio.run(workflow())


def test_host_loss_after_native_report_recovers_exact_answer_without_another_model_call(
    clarifications,
):
    from fyralis.answering import QuestionRequest
    from fyralis.product.conversation import ProductConversation

    runtime, model, viewer, goal, _app, _headers, body = setup(
        clarifications, "update", "The certificate is still pending. What remains?"
    )
    native = QuestionRequest(
        tenant_id=viewer.tenant_id,
        principal=viewer,
        question_run_id="product-ask:host-loss",
        question=body["question"],
        user_message=body["message_text"],
        goal_id=goal.goal_id,
        message_goal_version_id=goal.version_id,
        config=runtime.answering.product_config.model_copy(update={"product_question": True}),
    )
    native = native.model_copy(
        update={"snapshot": runtime.answering.freeze_product_request(native)}
    )
    store = runtime.answering.product_requests
    store.submit(native, "a" * 64, None)
    handler = ProductConversation(
        runtime.goal_clarifications,
        owners=frozenset({goal.owner_object_id}),
        goal_reader=lambda *_: None,
    )

    class HostLoss(BaseException):
        pass

    def interrupted(request, answer):
        handler.apply(request, answer)
        raise HostLoss()

    with pytest.raises(HostLoss):
        store.run(runtime.answering, viewer, str(native.question_run_id), finalize=interrupted)
    row = store.read(viewer, str(native.question_run_id))
    calls = model.calls
    assert row["status"] == "running" and row["answer"] is not None
    recovered = store.run(
        runtime.answering, viewer, str(native.question_run_id), finalize=handler.apply
    )
    assert recovered is not None and model.calls == calls
    row = store.read(viewer, str(native.question_run_id))
    assert row["status"] == "completed"
    assert row["message_receipt"]["report"]["replayed"]
    with runtime.connect() as c:
        assert (
            c.execute(
                "SELECT count(*) FROM evidence.items WHERE source_instance_id='fyralis:human-feedback:v1'"
            ).fetchone()[0]
            == 1
        )


def test_lost_report_acknowledgement_recovers_one_native_report_without_new_generation(
    clarifications,
):
    runtime, model, _viewer, _goal, app, headers, body = setup(
        clarifications, "update", "The certificate is still pending. What remains?"
    )
    original = runtime.goal_clarifications.submit_feedback
    attempts = []

    def lost_ack(*args, **kwargs):
        receipt = original(*args, **kwargs)
        attempts.append(receipt)
        if len(attempts) == 1:
            raise RuntimeError("Simulated lost acknowledgement after commit")
        return receipt

    runtime.goal_clarifications.submit_feedback = lost_ack

    async def workflow():
        answer = await ask(app, headers, body)
        calls = model.calls
        assert answer["message_receipt"]["report"]["status"] == "unconfirmed"
        status, recovered = await request(
            app,
            headers,
            "/ask/" + answer["conversation_id"] + "/report",
            "POST",
            {"goal_version_id": "a-later-goal-version"},
        )
        assert (
            status == 200
            and recovered["message_receipt"]["report"]["status"] == "saved_for_processing"
        )
        assert (
            model.calls == calls
            and len(attempts) == 2
            and attempts[0]["evidence_id"] == attempts[1]["evidence_id"]
        )
        assert recovered["message_receipt"]["report"]["replayed"]

    asyncio.run(workflow())


def test_same_report_from_two_signed_hosts_has_one_durable_effect(clarifications, monkeypatch):
    text = "The certificate is still pending. What remains?"
    runtime, model, viewer, goal, app, headers, body = setup(clarifications, "update", text)
    owner = goal.owner_object_id
    policy = GoalHostPolicy(
        principal=viewer,
        actor_object_id=runtime.goal_clarifications._authorizer(viewer, owner).actor_object_id,
        clarification_owner_object_ids=frozenset({owner}),
        product_goal_owner_object_ids=frozenset({owner}),
    )
    second_answering = copy(runtime.answering)
    second_store = PostgresProductRequests(runtime.connect)
    second_answering.product_requests = second_store
    second_app, _, second_headers = browser(replace(runtime, answering=second_answering), policy)

    entered, release, rejected_duplicate = Event(), Event(), Event()
    turns = []
    deliberate = model.deliberate
    second_run = second_store.run

    def pause_first_turn(turn):
        if turn.question_user_message:
            turns.append(turn.question_user_message)
            if len(turns) == 1:
                entered.set()
                assert release.wait(15), "Second host did not reach native Ask"
        return deliberate(turn)

    def observe_second_attempt(*args, **kwargs):
        result = second_run(*args, **kwargs)
        if not kwargs.get("lookup_only") and result is None and not release.is_set():
            rejected_duplicate.set()
        return result

    monkeypatch.setattr(model, "deliberate", pause_first_turn)
    monkeypatch.setattr(second_store, "run", observe_second_attempt)

    async def workflow():
        try:
            status, accepted = await request(app, headers, "/ask", "POST", body)
            assert status == 202
            assert await asyncio.to_thread(entered.wait, 10)
            status, duplicate = await request(second_app, second_headers, "/ask", "POST", body)
            assert status == 202 and duplicate["status"] == "running"
            assert accepted["conversation_id"] == duplicate["conversation_id"]
            assert await asyncio.to_thread(rejected_duplicate.wait, 10)
        finally:
            release.set()

        route = "/ask/" + accepted["conversation_id"]
        ((first_status, first), (second_status, second)) = await asyncio.wait_for(
            asyncio.gather(
                request(app, headers, route + "/events"),
                request(second_app, second_headers, route + "/events"),
            ),
            timeout=15,
        )
        assert first_status == second_status == 200
        assert first["status"] == second["status"] == "completed"
        assert first["segments"] == second["segments"]
        assert first["message_receipt"] == second["message_receipt"]
        assert turns == [text, text]  # One search turn and one answer turn.
        report = first["message_receipt"]["report"]
        assert report["status"] == "saved_for_processing"
        with runtime.connect() as connection:
            assert connection.execute(
                "SELECT evidence_id FROM evidence.items "
                "WHERE tenant_id=%s AND source_instance_id='fyralis:human-feedback:v1'",
                (str(viewer.tenant_id),),
            ).fetchall() == [(report["evidence_id"],)]
        status, original = await request(
            second_app,
            second_headers,
            "/evidence/" + report["evidence_id"],
        )
        assert status == 200 and original["content"].startswith(text)

    asyncio.run(workflow())


def test_bad_message_passage_receives_native_feedback_and_corrects_before_one_report(
    clarifications,
):
    runtime, model, _viewer, _goal, app, headers, body = setup(
        clarifications, "correction", "Correction: the certificate is still pending. What remains?"
    )
    original = model.deliberate
    wrong = []
    feedback = []

    def deliberate(turn):
        response = original(turn)
        if turn.question_user_message and any(isinstance(c, AnswerCall) for c in response.calls):
            if not wrong:
                wrong.append(True)
                return response.model_copy(
                    update={
                        "calls": tuple(
                            c.model_copy(
                                update={
                                    "message_interpretation": MessageInterpretation(
                                        report_kind="correction",
                                        report_passages=("A quote, not the user message.",),
                                    )
                                }
                            )
                            if isinstance(c, AnswerCall)
                            else c
                            for c in response.calls
                        )
                    }
                )
            feedback.extend(i.code for i in turn.protocol_issues)
            if turn.repair_scope:
                feedback.extend(i.code for i in turn.repair_scope.issues)
        return response

    model.deliberate = deliberate

    async def workflow():
        answer = await ask(app, headers, body)
        assert answer["message_receipt"]["report"]["status"] == "saved_for_processing"
        assert any("message_passage_not_verbatim" in code for code in feedback), feedback
        with runtime.connect() as c:
            assert (
                c.execute(
                    "SELECT count(*) FROM evidence.items WHERE source_instance_id='fyralis:human-feedback:v1'"
                ).fetchone()[0]
                == 1
            )

    asyncio.run(workflow())


def test_rescoped_report_attempt_survives_host_loss_and_a_later_goal_version(clarifications):
    from fyralis.product.conversation import ProductConversation

    runtime, model, viewer, goal, app, headers, body = setup(
        clarifications,
        "correction",
        "Correction: the certificate remains pending. What remains?",
        goal_version="stale",
    )
    answer = asyncio.run(ask(app, headers, body))
    calls = model.calls
    handler = ProductConversation(
        runtime.goal_clarifications,
        owners=frozenset({goal.owner_object_id}),
        goal_reader=lambda *_: None,
    )
    store = runtime.answering.product_requests

    class HostLoss(BaseException):
        pass

    def interrupted(request, reply):
        handler.apply(request, reply)
        raise HostLoss()

    with pytest.raises(HostLoss):
        store.retry_message(
            runtime.answering, viewer, answer["conversation_id"], interrupted, goal.version_id
        )
    staged = store.read(viewer, answer["conversation_id"])
    assert staged["question_request"]["message_goal_version_id"] == goal.version_id
    assert staged["message_receipt"]["report"]["status"] == "unconfirmed"
    recovered = store.retry_message(
        runtime.answering, viewer, answer["conversation_id"], handler.apply, "later-version"
    )
    assert recovered["message_receipt"]["report"]["status"] == "saved_for_processing"
    assert recovered["message_receipt"]["report"]["replayed"] and model.calls == calls
    with runtime.connect() as c:
        assert (
            c.execute(
                "SELECT count(*) FROM evidence.items WHERE source_instance_id='fyralis:human-feedback:v1'"
            ).fetchone()[0]
            == 1
        )


@pytest.mark.parametrize("change_existing_processing", [False, True])
def test_question_snapshot_tolerates_later_reports_but_rejects_changed_existing_processing(
    clarifications, change_existing_processing
):
    from fyralis.app.goal_clarifications import HumanFeedbackRequest

    runtime, model, viewer, goal, app, headers, body = setup(
        clarifications, "none", "Explain the certificate evidence and what remains uncertain."
    )
    owners = frozenset({goal.owner_object_id})
    first = runtime.goal_clarifications.submit_feedback(
        viewer,
        HumanFeedbackRequest(
            command_id="before-question",
            text="I reviewed the certificate evidence today.",
            kind="update",
            goal_id=goal.goal_id,
            goal_version_id=goal.version_id,
        ),
        owner_object_ids=owners,
    )
    original = model.deliberate
    changed = []

    def deliberate(turn):
        reply = original(turn)
        if not changed and any(isinstance(c, AnswerCall) for c in reply.calls):
            changed.append(True)
            runtime.goal_clarifications.submit_feedback(
                viewer,
                HumanFeedbackRequest(
                    command_id="during-question",
                    text="I will review the rollout evidence tomorrow.",
                    kind="update",
                    goal_id=goal.goal_id,
                    goal_version_id=goal.version_id,
                ),
                owner_object_ids=owners,
            )
            if change_existing_processing:
                with runtime.connect() as c:
                    c.execute(
                        "UPDATE evidence.route_outbox SET status='published' WHERE evidence_id=%s",
                        (first["evidence_id"],),
                    )
        return reply

    model.deliberate = deliberate

    async def workflow():
        status, result = await request(app, headers, "/ask", "POST", body)
        if status == 202:
            status, result = await request(
                app, headers, "/ask/" + result["conversation_id"] + "/events"
            )
        assert result.get("status") == ("failed" if change_existing_processing else "completed"), (
            result
        )
        if not change_existing_processing:
            assert result["segments"] and not result.get("message_receipt")

    asyncio.run(workflow())


@pytest.mark.parametrize("goals_enabled", [False, True])
def test_report_processing_advertises_only_its_admitted_goal_lookup(
    connection_factory, goals_enabled
):
    from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
    from fyralis.foundation import TenantId
    from fyralis.semantic_loop import RunCapability
    from tests.app.test_atomic_joint_validator import SOURCE, AtomicProposalModel
    from tests.support.app_shared_identity_batch import CONFIG, staged

    caps = frozenset(
        {RunCapability.SEARCH, RunCapability.OBJECT_STATE}
        | ({RunCapability.GOAL} if goals_enabled else set())
    )
    runtime, sources, viewer = staged(
        connection_factory, TenantId("tenant-unified-source"), (SOURCE,), write_capabilities=caps
    )

    class ScopedModel(AtomicProposalModel):
        def propose_atomic_joint_batch(self, request, *args, **kwargs):
            assert (kwargs["lookup_goals"] is not None) == goals_enabled
            proposal = super().propose_atomic_joint_batch(request, *args, **kwargs)
            if not goals_enabled:
                proposal["response"]["goal_updates"] = []
            return proposal

    model = ScopedModel()
    runner = SharedIdentityBatchRunner(runtime, model, CONFIG)
    result = runner.run(viewer, sources)
    assert result.acknowledged and result.batch.terminal_outcome.object_state_receipt
    assert runner.run(viewer, sources).replayed and model.calls == 1


def test_new_named_state_is_discovered_without_being_in_embedding_nominations(clarifications):
    from fyralis.foundation import RunId
    from fyralis.semantic_loop import PostgresObjectLocalStateStore
    from tests.retrieval.conftest import register_object
    from tests.support.semantic_loop_state_discovery import seed

    runtime, _, viewer, *_ = clarifications()
    named = register_object(runtime.objects, viewer.tenant_id, "ERPC", "cold-erpc")
    other = register_object(runtime.objects, viewer.tenant_id, "Other service", "indexed-other")
    seed(
        runtime.connect,
        runtime.evidence,
        runtime.objects,
        viewer.tenant_id,
        other,
        "Production validation is pending.",
    )
    seed(
        runtime.connect,
        runtime.evidence,
        runtime.objects,
        viewer.tenant_id,
        named,
        "Staging validation finished; production promotion remains pending.",
    )
    snapshot = runtime.answering._bootstrapper.freeze_snapshot(
        viewer.tenant_id, viewer, RunId("cold-current-state")
    )
    states = PostgresObjectLocalStateStore(runtime.connect)
    found = states.search(
        viewer.tenant_id,
        viewer,
        snapshot,
        "What is ERPC staging and production status?",
        candidate_entry_version_ids=(str(other.object_id) + "-role-v1",),
        max_objects=1,
        max_entries=1,
    )
    entries = [
        entry
        for target in found.targets
        if target.current
        for entry in target.current.active_entries
    ]
    assert len(entries) == 1 and entries[0].entry_version_id == str(named.object_id) + "-role-v1"
    assert "Staging validation finished" in entries[0].statement
    # The nomination remains usable for an unnamed question; it grants no access.
    other_found = states.search(
        viewer.tenant_id,
        viewer,
        snapshot,
        "Explain the status",
        candidate_entry_version_ids=(str(other.object_id) + "-role-v1",),
        max_objects=1,
        max_entries=1,
    )
    assert other_found.targets[0].object_id == other.object_id


@pytest.mark.parametrize("kind", ["organization", "system"])
def test_company_name_cannot_crowd_out_the_nominated_question_topic(clarifications, kind):
    from fyralis.foundation import RunId
    from fyralis.objects import ObjectKind
    from fyralis.semantic_loop import PostgresObjectLocalStateStore
    from tests.retrieval.conftest import register_object
    from tests.support.semantic_loop_state_discovery import seed

    runtime, _, viewer, *_ = clarifications()
    company = register_object(
        runtime.objects, viewer.tenant_id, "Example Company", "broad-company", kind=ObjectKind(kind)
    )
    policy = register_object(
        runtime.objects, viewer.tenant_id, "Coverage discussions", "specific-policy"
    )
    seed(
        runtime.connect,
        runtime.evidence,
        runtime.objects,
        viewer.tenant_id,
        company,
        "Example Company is building an EVM rollup and preparing DEX liquidity.",
    )
    original = seed(
        runtime.connect,
        runtime.evidence,
        runtime.objects,
        viewer.tenant_id,
        policy,
        "Example Company's bridge insurance remains proposed; no bound policy is recorded.",
    )
    snapshot = runtime.answering._bootstrapper.freeze_snapshot(
        viewer.tenant_id, viewer, RunId("company-topic")
    )
    found = PostgresObjectLocalStateStore(runtime.connect).search(
        viewer.tenant_id,
        viewer,
        snapshot,
        "What is established about Example Company's bridge insurance?",
        seed_object_ids=(company.object_id,),
        candidate_entry_version_ids=(str(policy.object_id) + "-role-v1",),
        max_objects=1,
        max_entries=1,
    )
    assert found.targets[0].object_id == policy.object_id
    entry = found.targets[0].current.active_entries[0]
    assert entry.full_support_evidence_ids == (original.evidence_id,)
    assert "no bound policy" in entry.statement
