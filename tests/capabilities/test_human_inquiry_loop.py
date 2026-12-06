"Company evidence -> human inquiry -> attributed reply -> native review; providers forbidden."

import pytest

from fyralis.app import compose_runtime
from fyralis.app.capability_inquiries import HumanAnswer
from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.foundation import FrozenClock, PrincipalId
from fyralis.objects import ObjectKind
from fyralis.semantic_loop.capability_inquiries import CapabilityHumanQuestion
from fyralis.semantic_loop.learning_assessment import LearningObservation
from fyralis.semantic_loop.scientific_learning import (
    LearningDiscoveryOutput,
    LearningProposal,
    LearningSeedProposal,
)
from fyralis_evaluation.learning_meaning_fixture import fixture_output
from tests.capabilities.test_inquiry_loop import CONFIG, AnswerIntake, NoModel, observed
from tests.retrieval.conftest import principal, register_object

QUESTION = "What still needed to happen between issue completion and release?"
NEED = "An involved engineer explains the remaining release requirement."


class HumanLearning:
    def __init__(self, *, question=QUESTION, need=NEED,
                 followup_question="How was the compatibility requirement communicated?",
                 followup_need="Explain how the compatibility requirement is communicated."):
        self.calls = 0
        self.contexts = []
        self.question, self.need = question, need
        self.followup_question, self.followup_need = followup_question, followup_need

    def run_learning_pass_with_tools(self, request, select, prepare, **kwargs):
        self.calls += 1
        inv = next(iter(request.resumable_investigations), None)
        ids = select(
            LearningDiscoveryOutput(
                seeds=(
                    LearningSeedProposal(
                        ordinal=1,
                        hypothesis=inv.question if inv else self.question,
                        why_useful="An undocumented release dependency could change how completion is interpreted.",
                        focus_object_ids=inv.focus_object_ids
                        if inv
                        else (
                            request.human_need.focus_object_ids
                            if request.human_need
                            else tuple(sorted({e.object_id for e in request.frontier_entries}))
                        ),
                        source_entry_version_ids=tuple(
                            sorted(e.entry_version_id for e in request.frontier_entries)
                        ),
                        resume_investigation_id=inv.investigation_id if inv else None,
                    ),
                )
            )
        )
        for seed in ids:
            q = prepare(seed)
            c = q.current()
            self.contexts.append(c)
            assert c.capability_need is None
            entry = next(e for t in c.trajectories for e in t.entries if "Maya" in e.statement)
            recipient = next(p for p in c.question_recipients if p.object_name == "Maya")
            has_reply = any(
                e.source_locator.startswith(("fyralis://inquiry-answers/", "fyralis://media/uploads/"))
                for page in c.source_read_pages for e in page.context.evidence
            ) or (c.investigation is not None
                  and c.investigation.next_needed == self.followup_need)
            # A later voluntary report must not reset an already established next step.
            next_need = (
                self.followup_need if has_reply else self.need
            )
            next_question = (
                self.followup_question if has_reply else self.question
            )
            report_text = c.source_read_pages[0].context.evidence[0].content if has_reply else None
            output = fixture_output(
                c,
                decision="investigation",
                grounding_trajectory_ids=tuple(t.trajectory_id for t in c.trajectories),
                basis_entry_version_ids=tuple(
                    e.entry_version_id for t in c.trajectories for e in t.entries
                ),
                proposal=LearningProposal(text=self.question, resolution_test=next_need),
                reason=(
                    "Maya reports: "
                    + report_text
                    + " This is an attributed account, not verified causation."
                    if report_text
                    else "Issue completion does not establish that the remaining release requirement was satisfied."
                ),
            )
            from tests.support.semantic_loop_native_learning_effect import capability_review

            output = output.model_copy(
                update={
                    "capability_review": capability_review(c),
                    "human_question": CapabilityHumanQuestion(
                        question=next_question,
                        condition=next_need,
                        recipient_object_id=recipient.object_id,
                        routing_reason="Maya participated in this release and can explain its remaining requirement.",
                        value={
                            "expected_understanding": next_need,
                            "why_it_matters": "Explain the undocumented prerequisite or how it is coordinated, beyond issue completion.",
                            "why_ask_now": "The release participant can supply firsthand context missing from the available record.",
                        },
                        routing_observations=(
                            LearningObservation(
                                entry_version_id=entry.entry_version_id, quote=entry.statement
                            ),
                        ),
                    ),
                }
            )
            q.explain(output.reason)
            from tests.support.semantic_loop_native_learning_effect import native_effect
            from fyralis.providers.learning_wire import decode_learning_effect

            c = q.current()
            effect = native_effect(output, c)
            effect["human_question"] = output.human_question.model_dump(mode="json")
            decoded, issues = decode_learning_effect({"result": effect}, c)
            assert decoded is not None and not issues, issues
            q.submit(decoded)


@pytest.mark.parametrize("no_state_change", [True, False])
def test_ordinary_company_question_reply_and_no_state_change_reassessment(
    connection_factory, tenant, instant, no_state_change, tmp_path
):
    learning = HumanLearning()

    class ColleagueReader:
        def deliberate(self, turn):
            from fyralis.semantic_loop import AnswerCall, AnswerSegment, SemanticTurnResponse

            report = next(
                e for e in turn.context.visible_evidence if "compatibility check" in e.content
            )
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text="Maya reports: " + report.content,
                                factual=True,
                                citation_handles=(report.handle,),
                            ),
                        ),
                        coverage_statement="An attributed employee report; the wider explanation remains under investigation.",
                    ),
                )
            )

    reader = ColleagueReader()
    actors = {}

    def grant(p, owner):
        return (
            GoalDeclarationGrant(actor_object_id=actors[str(p.principal_id)])
            if str(p.principal_id) in actors
            else None
        )

    def compose():
        return compose_runtime(
            connection_factory,
            reader,
            identity_model=NoModel(),
            scientific_learning_model=learning,
            semantic_config=CONFIG,
            capability_inquiry_authorizer=grant,
            clock=FrozenClock(instant),
        )

    app = compose()
    origin = principal(tenant)
    employee = origin.model_copy(update={"principal_id": PrincipalId("engineer")})
    company = register_object(app.objects, tenant, "Alpen", "company", kind=ObjectKind.ORGANIZATION)
    maya = register_object(app.objects, tenant, "Maya", "engineer", kind=ObjectKind.PERSON)
    actors[str(employee.principal_id)] = maya.object_id
    _ev, _ = observed(
        app,
        origin,
        company,
        (
            "Alpen: Maya implemented the release. The issue was marked complete before "
            "the release shipped."
        ),
        "release-context",
        (maya,),
    )
    # A fresh digital record traverses native identity/Assimilation before discovery.
    from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner

    initial_intake = AnswerIntake()
    initial_intake.company_name = "Alpen"
    staged = app.evidence.append_for_identity(
        _ev.candidate.model_copy(
            update={
                "source_item_key": "native-release-record",
                "revision_key": "1",
                "revision_order": 1,
                "source_locator": "synthetic://alpen/release/1",
                "content": "Alpen: Maya reports that the issue was complete before release; the remaining prerequisite was not recorded.",
            }
        ),
        "native-release-record",
    )
    imported = SharedIdentityBatchRunner(app, initial_intake, CONFIG).run(
        origin, (staged.evidence.evidence_id,)
    )
    assert imported.acknowledged and imported.batch.status == "complete"
    discovered = app.human_inquiries.discover(origin, "release-discovery")
    assert discovered.status == "completed" and len(discovered.outcomes) == 1
    first = app.human_inquiries.get_question(origin, discovered.outcomes[0].seed_id)
    assert first.question == QUESTION
    assert app.human_inquiries is app.capability_inquiries
    assert (
        app.human_inquiries.get_question(employee, first.question_id).investigation_id
        == first.investigation_id
    )
    with pytest.raises(PermissionError):
        app.human_inquiries.submit_answer(
            origin,
            HumanAnswer(command_id="wrong", question_id=first.question_id, response_text="Unknown"),
        )
    answer = HumanAnswer(
        command_id="reply",
        question_id=first.question_id,
        response_text="Alpen: the issue was complete; the compatibility check still needed a maintainer.",
    )
    saved = app.human_inquiries.submit_answer(employee, answer)
    assert learning.calls == 1
    assert app.human_inquiries.submit_answer(employee, answer).replayed
    with pytest.raises(ValueError, match="payload changed"):
        app.human_inquiries.submit_answer(
            employee, answer.model_copy(update={"response_text": "changed"})
        )
    from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner

    intake = AnswerIntake()
    intake.company_name = "Alpen"
    intake.calls = initial_intake.calls  # Unique topic per accepted native source.
    intake.no_state_change = no_state_change
    runner = SharedIdentityBatchRunner(app, intake, CONFIG)
    later = app.human_inquiries.process_answer(origin, saved.evidence_id, runner=runner)
    assert later.investigation_id == first.investigation_id
    assert learning.contexts[-1].source_read_pages
    assert answer.response_text in str(learning.contexts[-1].source_read_pages)
    calls = learning.calls
    app = compose()  # fresh composition, same durable receipts
    assert app.human_inquiries.process_answer(
        origin, saved.evidence_id, runner=SharedIdentityBatchRunner(app, intake, CONFIG)
    ).result.replayed
    assert learning.calls == calls

    # Worker recovery after native review committed but its delivery receipt was still pending.
    from fyralis.app.human_inquiry_worker import HumanInquiryWorker

    import json
    from pathlib import Path
    from fyralis.app.human_inquiry_qualification import (
        HumanInquiryDispatchGate,
        source_files,
        CHECKS,
    )

    root = Path(__file__).resolve().parents[2]
    proof = tmp_path / "authored-admission-control.json"
    # Authored receipt exercises gate mechanics only; official qualification is produced by the runner.
    receipt = {
        "schema_version": "human-inquiry-native-proof-v1",
        "checks": dict.fromkeys(CHECKS, True),
        "source_files": source_files(root),
    }
    proof.write_text(json.dumps(receipt))
    gate = HumanInquiryDispatchGate(proof, root)
    worker = HumanInquiryWorker(
        app.human_inquiries,
        SharedIdentityBatchRunner(app, intake, CONFIG),
        authorized=True,
        dispatch_gate=gate,
        owner_object_ids=frozenset({maya.object_id}),
    )
    assert worker.run_once(origin)["items"] == []
    assert learning.calls == calls
    wired = compose_runtime(
        connection_factory,
        NoModel(),
        identity_model=NoModel(),
        scientific_learning_model=learning,
        semantic_config=CONFIG,
        capability_inquiry_authorizer=grant,
        clock=FrozenClock(instant),
        human_intake_model=intake,
        human_processing_authorized=True,
        human_processing_gate=gate,
        human_processing_owner_object_ids=frozenset({company.object_id}),
    )
    assert wired.human_inquiry_worker is not None
    assert wired.human_inquiry_worker.runner.app is wired
    worker = wired.human_inquiry_worker
    assert worker.run_once(origin)["items"][0]["status"] == "complete"
    assert learning.calls == calls
    assert app.human_inquiries.report_status(employee, saved.evidence_id)["status"] == "complete"
    current = app.human_inquiries.report_status(employee, saved.evidence_id)["current"]
    assert current[0]["investigation_id"] == first.investigation_id
    assert answer.response_text in current[0]["working_state"]
    assert "compatibility" in current[0]["next_needed"]
    assert not worker.run_once(origin)["items"]
    assert len(app.human_inquiries.inbox(employee)) == 1
    with pytest.raises(PermissionError):
        HumanInquiryWorker(
            app.human_inquiries, runner, authorized=False, dispatch_gate=lambda: None
        )

    bad_proof = tmp_path / "failed-proof.json"
    bad_proof.write_text(json.dumps({**receipt, "source_files": {}}))
    failed_gate = HumanInquiryDispatchGate(bad_proof, root)

    # Actual HTTP read/control/save boundary: no inference on any request.
    import asyncio
    import httpx2 as httpx
    from fyralis.product.human_inquiries import ProductHumanInquiryHttpApp

    api = ProductHumanInquiryHttpApp(
        app.human_inquiries,
        authenticate=lambda h: employee if h.get("authorization") == "Bearer engineer" else None,
    )

    async def exercise():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=api),
            base_url="http://test",
            headers={"Authorization": "Bearer engineer"},
        ) as client:
            listed = (await client.get("/human-questions")).json()["items"]
            card = listed[0]
            action = {
                "command_id": "later",
                "expected_revision": card["revision"],
                "action": "snooze",
            }
            first_action = await client.post(
                "/human-questions/" + card["question_id"] + "/actions", json=action
            )
            assert first_action.status_code == 200
            assert (
                await client.post(
                    "/human-questions/" + card["question_id"] + "/actions", json=action
                )
            ).json() == first_action.json()
            assert not (await client.get("/human-questions")).json()["items"]
            data = {
                "command_id": "corrected-answer",
                "response_text": "Alpen: correction: Maya explains that compatibility acceptance was tracked only in the release meeting.",
            }
            url = "/human-questions/" + card["question_id"] + "/replies"
            reply = await client.post(url, json=data)
            assert reply.status_code == 200, reply.text
            assert learning.calls == calls
            assert (await client.post(url, json=data)).json()["replayed"]
            assert (
                await client.get("/human-questions", headers={"Authorization": "Bearer nobody"})
            ).status_code == 401
            return reply.json()["evidence_id"]

    corrected = asyncio.run(exercise())
    with pytest.raises(PermissionError, match="stale or foreign"):
        HumanInquiryWorker(
            app.human_inquiries, runner, authorized=True, dispatch_gate=failed_gate
        ).run_once(origin)
    assert learning.calls == calls
    assert worker.run_once(origin)["items"][0]["evidence_id"] == corrected
    assert learning.calls == calls + 1

    correction = app.human_inquiries.submit_answer(
        employee,
        HumanAnswer(
            command_id="explicit-correction",
            question_id=first.question_id,
            response_text="Alpen: correction to my earlier report: the compatibility check needed an explicit owner.",
            corrects_evidence_id=saved.evidence_id,
        ),
    )
    assert dict(app.evidence.get(tenant, correction.evidence_id, employee).candidate.attributes)[
        "corrects_evidence_id"
    ] == str(saved.evidence_id)
    assert worker.run_once(origin)["items"][0]["evidence_id"] == str(correction.evidence_id)

    # Voluntary input uses the same native intake and does not wait for five batches.
    from fyralis.app.goal_clarifications import HumanFeedbackRequest
    from fyralis.app.goal_clarifications import GoalClarificationService

    feedback = GoalClarificationService(
        connection_factory,
        answering=app.answering,
        store=app.goal_clarifications._store,
        gaps=app.goal_gaps,
        authorizer=grant,
        clock=FrozenClock(instant),
    )
    observation = feedback.submit_feedback(
        employee,
        HumanFeedbackRequest(
            command_id="voluntary",
            text="Alpen: Maya reports that release acceptance ownership is discussed in meetings.",
        ),
        owner_object_ids=frozenset({company.object_id}),
    )
    assert worker.run_once(origin)["items"][0]["evidence_id"] == observation["evidence_id"]
    assert (
        app.human_inquiries.report_status(employee, observation["evidence_id"])["status"]
        == "complete"
    )

    # Canonical meaning is also available to another authorized colleague, without
    # giving that colleague the named person's question/reporting identity.
    from fyralis.semantic_loop.investigations import PostgresInvestigationStore

    colleague = origin.model_copy(update={"principal_id": PrincipalId("colleague")})
    shared = PostgresInvestigationStore(connection_factory).read_current(
        colleague, (first.investigation_id,)
    )
    assert shared[0].status == "open" and "compatibility" in shared[0].next_needed
    from fyralis.answering import QuestionRequest
    from fyralis.foundation import RunId

    read_request = QuestionRequest(
        tenant_id=tenant,
        principal=colleague,
        question_run_id=RunId("colleague-release-read"),
        question="What did Maya report about the compatibility check before release?",
        context_evidence_ids=(saved.evidence_id,),
        context_object_ids=(company.object_id,),
    )
    colleague_answer = app.answering.ask(read_request)
    assert answer.response_text in colleague_answer.rendered_text
    assert colleague_answer.segments[0].citations[0].evidence_id == saved.evidence_id
    assert app.answering.ask(read_request).replayed
    with pytest.raises(PermissionError):
        app.human_inquiries.get_question(colleague, first.question_id)

    # Actual browser session + CSRF + disabled model host can save a voluntary observation.
    from fyralis.app.goal_host import GoalHostPolicy
    from tests.product.test_company_operator_host import native_profile, login, http_invoke

    policy = GoalHostPolicy(
        principal=employee,
        company_name="Alpen",
        actor_object_id=maya.object_id,
        human_report_owner_object_ids=frozenset({company.object_id}),
    )
    browser, disabled = native_profile(
        connection_factory, policy, "human-engineer-secret-0000000000000001"
    )
    from scripts import serve_company_preview as preview
    from fyralis.product import ProductGoalBrowserHttpApp
    from pydantic import SecretStr

    browser = ProductGoalBrowserHttpApp(
        disabled,
        bearer_secret=SecretStr("human-engineer-secret-0000000000000001"),
        policy=policy,
        origin="http://127.0.0.1:5278",
        secure_cookie=False,
        operation_availability={"ask": False, "human_reports": True},
        require_session_context=True,
    )

    browser = preview.preview_host(browser, tmp_path, human_report_writes=True)
    headers, session = login(browser, "human-engineer-secret-0000000000000001")
    assert session["operations"]["ask"] is False
    assert session["operations"]["human_reports"] is True
    status, _, body = http_invoke(
        browser,
        method="POST",
        path="/api/ask/feedback",
        headers=headers,
        body={
            "command_id": "browser-observation",
            "text": "Alpen: Maya reports a useful release checklist.",
            "kind": "update",
        },
    )
    assert status == 201, body
    assert disabled.scientific_learning_loop is None
    status, _, body = http_invoke(browser, method="GET", path="/api/human-reports", headers=headers)
    assert status == 200 and json.loads(body)["items"]


@pytest.mark.parametrize("already_asked", [False, True])
def test_completed_assimilation_batches_issue_one_addressed_learning_question(
    connection_factory, tenant, instant, tmp_path, already_asked
):
    """The ordinary background worker captures only its completed native output."""
    import json

    from pydantic import SecretStr

    from fyralis.app.goal_host import GoalHostPolicy
    from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
    from fyralis.product import ProductGoalBrowserHttpApp
    from scripts.serve_company_preview import preview_host
    from tests.product.test_company_operator_host import ORIGIN, http_invoke, login

    learning = HumanLearning()
    intake = AnswerIntake()
    intake.company_name = "Alpen"
    origin = principal(tenant)
    employee = origin.model_copy(update={"principal_id": PrincipalId("engineer")})
    actors = {}

    def grant(actor, owner):
        if actor == employee and owner == actors.get("owner"):
            return GoalDeclarationGrant(actor_object_id=actors["engineer"])
        return None

    def compose():
        return compose_runtime(
            connection_factory,
            NoModel(),
            identity_model=NoModel(),
            scientific_learning_model=learning,
            semantic_config=CONFIG,
            capability_inquiry_authorizer=grant,
            clock=FrozenClock(instant),
        )

    app = compose()
    company = register_object(app.objects, tenant, "Alpen", "company", kind=ObjectKind.ORGANIZATION)
    maya = register_object(app.objects, tenant, "Maya", "engineer", kind=ObjectKind.PERSON)
    actors.update(owner=company.object_id, engineer=maya.object_id)
    source, _ = observed(
        app,
        origin,
        company,
        "Alpen: Maya reconciles issue completion and checks the actual release handoff.",
        "release-responsibility",
        (maya,),
    )
    inputs = (
        "the code issue was marked done on Monday before the release handoff",
        "the release log still recorded a pending step the following day",
        "the issue record does not name the remaining release requirement",
        "the progress report marks the change complete, with no release link",
        "the release shipped on Friday after the undocumented prerequisite",
    )
    runner = SharedIdentityBatchRunner(app, intake, CONFIG)
    worker = app.learning_worker
    assert worker is not None and worker.batches_per_learning == len(inputs)
    for index, statement in enumerate(inputs, start=1):
        key = f"scheduled-release-{index}"
        staged = app.evidence.append_for_identity(
            source.candidate.model_copy(
                update={
                    "source_item_key": key,
                    "revision_key": "1",
                    "revision_order": 1,
                    "source_locator": f"synthetic://alpen/release/{index}",
                    "content": "Alpen: " + statement + ".",
                }
            ),
            key,
        )
        imported = runner.run(origin, (staged.evidence.evidence_id,))
        assert imported.acknowledged and imported.batch.status == "complete"
        if index < len(inputs):
            assert worker.run_once(origin)["status"] == "not_due"
    assert learning.calls == 0
    assert worker.run_once(employee)["status"] == "not_due"
    if already_asked:
        def existing_staff_question(viewer, evidence_ids, question):
            assert viewer == origin and source.evidence_id in evidence_ids
            assert question.recipient_object_id == maya.object_id and question.question == QUESTION
            return True

        app.human_inquiries.existing_staff_question = existing_staff_question
    completed = worker.run_once(origin, fallback_owner_object_id=company.object_id)
    assert completed["status"] == "completed", completed
    assert completed["through_batch_count"] == len(inputs)
    assert len(completed["seed_outcomes"]) == 1
    question_id = completed["seed_outcomes"][0]["seed_id"]
    investigation_id = completed["seed_outcomes"][0]["investigation_ids"][0]

    recovered = compose()
    assert recovered.learning_worker is not None
    assert recovered.learning_worker.run_once(origin)["status"] == "not_due"
    answer = "Alpen: Maya reports that release still needed a maintainer's compatibility check."

    def signed_request(actor, object_id):
        secret = f"fixture-scheduled-learning-{actor.principal_id}"
        policy = GoalHostPolicy(
            principal=actor,
            company_name="Alpen",
            actor_object_id=object_id,
            human_report_owner_object_ids=frozenset({company.object_id}),
        )
        browser = ProductGoalBrowserHttpApp(
            recovered,
            bearer_secret=SecretStr(secret),
            policy=policy,
            origin=ORIGIN,
            secure_cookie=False,
            require_session_context=True,
            operation_availability={"ask": False, "human_reports": True},
        )
        host = preview_host(browser, tmp_path, human_report_writes=True)
        headers, _ = login(host, secret)

        def request(method, path, body=None, expected=200):
            status, _, raw = http_invoke(host, method=method, path=path, headers=headers, body=body)
            assert status == expected, raw
            return json.loads(raw)

        return request

    observer = origin.model_copy(update={"principal_id": PrincipalId("observer")})
    colleague = register_object(app.objects, tenant, "Ari", "observer", kind=ObjectKind.PERSON)
    other_request = signed_request(observer, colleague.object_id)
    assert other_request("GET", "/api/human-questions")["items"] == []
    request = signed_request(employee, maya.object_id)
    questions = request("GET", "/api/human-questions")["items"]
    url = f"/api/human-questions/{question_id}/replies"
    data = {"command_id": "scheduled-release-reply", "response_text": answer}
    other_request("POST", url, data, expected=403)
    if already_asked:
        assert questions == []
        request("GET", f"/api/human-questions/{question_id}", expected=403)
        request("POST", url, data, expected=403)
        (inquiry,) = recovered.investigations.read_current(origin, (investigation_id,))
        assert inquiry.status == "open"
        assert learning.calls == 1
        return
    (card,) = questions
    assert (card["question_id"], card["question"]) == (question_id, QUESTION)
    saved = request("POST", url, data)
    assert request("POST", url, data)["replayed"]
    assert request("GET", "/api/human-questions")["items"] == []
    assert saved["investigation_id"] == investigation_id
    assert learning.calls == 1
    intake.no_state_change = True
    reviewed = recovered.human_inquiries.process_answer(
        origin, saved["evidence_id"], runner=SharedIdentityBatchRunner(recovered, intake, CONFIG)
    )
    assert reviewed.result.status == "completed" and reviewed.investigation_id == investigation_id
    assert answer in str(learning.contexts[-1].source_read_pages)
