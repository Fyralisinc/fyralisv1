"""An explanation supplies its own State before ordinary inquiry review."""

import json
from pathlib import Path

import pytest

from fyralis.app import compose_runtime
from fyralis.app.goal_clarifications import HumanFeedbackRequest
from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import EvidenceId, FrozenClock, PrincipalId
from fyralis.objects import ObjectKind
from fyralis.providers import IdentityBatchLookup
from fyralis.semantic_loop import reconciliation_request
from tests.capabilities.test_human_inquiry_loop import HumanLearning
from tests.capabilities.test_inquiry_loop import CONFIG, AnswerIntake, NoModel
from tests.retrieval.conftest import principal, register_object
from tests.support.providers_shared_identity_core import final


class WalkthroughIntake(AnswerIntake):
    model_version = "authored-walkthrough-intake-v1"
    company_name = "Alpen"

    def propose_atomic_joint_batch(self, request, sources, search, lookup, current, **kwargs):
        if kwargs["repair_feedback"] is not None:
            return super().propose_atomic_joint_batch(
                request, sources, search, lookup, current, **kwargs
            )
        self.calls += 1
        lookup(
            IdentityBatchLookup.model_validate_json(
                json.dumps(
                    {"sources": [{"source": sources[0]["source"], "names": ["Alpen", "Maya"]}]}
                )
            )
        )
        packet = reconciliation_request(current(), identity_pending=True)
        owner = next(o.object.token for o in packet.object_catalog if o.canonical_name == "Alpen")
        card = sources[0]
        selector = next(c["selector"] for c in card["candidate_links"] if c.get("object") == owner)
        basis = packet.trigger_evidence_handles[0].token
        text = next(e.content for e in packet.evidence if e.handle.token == basis)
        output = final(owner)
        output["identity_batch"] = {
            "sources": [
                {
                    "source": card["source"],
                    "decisions": {
                        "proposals": [
                            {
                                "action": "match",
                                "mention": {
                                    "text": "Alpen",
                                    "passage": card["passages"][0]["handle"],
                                },
                                "targets": [selector],
                                "reason": "Exact named company in this employee explanation.",
                            }
                        ]
                    },
                }
            ],
            "finish": True,
        }
        response = output["response"]
        response.pop("investigation_assessment")
        response.pop("no_change_evidence_handles")
        response["objects"][0]["beliefs"][0].update(
            stable_question="What did Maya report about release completion? " + str(self.calls),
            current_answer="Maya reports: " + text,
            basis_evidence_handles=[basis],
            contextual_objects=[],
        )
        response["goal_updates"] = []
        if self.no_state_change:
            response["objects"] = []
        return output


@pytest.mark.parametrize("needs_context", [False, True])
def test_first_explanation_creates_real_state_and_inquiry(
    connection_factory, tenant, instant, tmp_path, needs_context
):
    learning = HumanLearning()
    actor = None

    def grant(p, owner):
        return (
            GoalDeclarationGrant(actor_object_id=actor.object_id)
            if owner == company.object_id
            else None
        )

    app = compose_runtime(
        connection_factory,
        NoModel(),
        scientific_learning_model=learning,
        identity_model=NoModel(),
        semantic_config=CONFIG,
        goal_clarification_authorizer=grant,
        capability_inquiry_authorizer=grant,
        clock=FrozenClock(instant),
    )
    actor = register_object(app.objects, tenant, "Maya", "maya", kind=ObjectKind.PERSON)
    company = register_object(app.objects, tenant, "Alpen", "alpen", kind=ObjectKind.ORGANIZATION)
    subject = register_object(app.objects, tenant, "Line 2", "line2", kind=ObjectKind.SYSTEM)
    viewer = principal(tenant)
    employee = viewer.model_copy(update={"principal_id": PrincipalId("maya")})
    with connection_factory() as c:
        assert (
            c.execute(
                "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
            ).fetchone()[0]
            == 0
        )
    first = app.goal_clarifications.submit_feedback(
        employee,
        HumanFeedbackRequest(
            command_id="walkthrough",
            owner_object_id=company.object_id,
            subject_object_ids=((company if needs_context else subject).object_id,),
            text="Alpen, Line 2: Maya reports that she completes the issue before releasing; the final acceptance step is discussed in person.",
            context="Explain how this work happens, including cues, choices and exceptions.",
        ),
        owner_object_ids=frozenset({company.object_id}),
    )
    intake = WalkthroughIntake()
    intake.no_state_change = needs_context
    runner = SharedIdentityBatchRunner(app, intake, CONFIG)
    identifier = EvidenceId(first["evidence_id"])
    app.human_inquiries.ingest_report(viewer, identifier, runner=runner)
    if needs_context:
        from fyralis.app.human_inquiry_qualification import (
            CHECKS,
            HumanInquiryDispatchGate,
            source_files,
        )
        from fyralis.app.human_inquiry_worker import HumanInquiryWorker

        root = Path(__file__).resolve().parents[2]
        proof = tmp_path / "authored-gate.json"
        proof.write_text(
            json.dumps(
                {
                    "schema_version": "human-inquiry-native-proof-v1",
                    "checks": dict.fromkeys(CHECKS, True),
                    "source_files": source_files(root),
                }
            )
        )
        worker = HumanInquiryWorker(
            app.human_inquiries,
            runner,
            authorized=True,
            dispatch_gate=HumanInquiryDispatchGate(proof, root),
        )
        assert worker.run_once(viewer)["items"][0]["status"] == "blocked"
        held = app.human_inquiries.report_status(employee, identifier)
        assert held["issue"]["kind"] == "needs_context"
        assert not worker.run_once(viewer)["items"]
        intake.no_state_change = False
        app.goal_clarifications.submit_feedback(
            employee,
            HumanFeedbackRequest(
                command_id="context-correction",
                owner_object_id=company.object_id,
                subject_object_ids=((company if needs_context else subject).object_id,),
                kind="correction",
                corrects_evidence_id=identifier,
                text="Alpen: Maya reports that issue completion precedes release acceptance; this is an account of the actual handover.",
            ),
            owner_object_ids=frozenset({company.object_id}),
        )
        assert worker.run_once(viewer)["items"][0]["status"] == "complete"
        old_grant = app.human_inquiries._authorizer
        app.human_inquiries._authorizer = None
        with pytest.raises(PermissionError):
            app.human_inquiries.reconsider_report(employee, identifier)
        app.human_inquiries._authorizer = old_grant
        assert app.human_inquiries.reconsider_report(employee, identifier).status == "pending"
        assert worker.run_once(viewer)["items"][0]["status"] == "complete"
        assert intake.calls == 2
        return
    result = app.human_inquiries.review_report(viewer, identifier)
    assert result.result.status == "completed" and result.investigation_id and result.question_id
    assert learning.contexts[0].human_need.source_entry_version_ids
    assert app.human_inquiries.review_report(viewer, identifier).result.replayed
    assert learning.calls == 1
    from fyralis.app.capability_inquiries import HumanAnswer

    reply = app.human_inquiries.submit_answer(
        employee,
        HumanAnswer(
            command_id="reply",
            question_id=result.question_id,
            response_text="Alpen: Maya reports that the compatibility check needed an explicit owner, not another deployment.",
        ),
    )
    updated = app.human_inquiries.process_answer(viewer, reply.evidence_id, runner=runner)
    assert updated.investigation_id == result.investigation_id
    assert (
        "compatibility"
        in app.investigations.read_current(viewer, (result.investigation_id,))[0].next_needed
    )
    before = learning.calls
    assert app.human_inquiries.process_answer(
        viewer, reply.evidence_id, runner=runner
    ).result.replayed
    assert learning.calls == before
    from fyralis.answering import QuestionRequest
    from fyralis.foundation import RunId
    from fyralis.semantic_loop import AnswerCall, AnswerSegment, SemanticTurnResponse

    class Reader:
        def deliberate(self, turn):
            source = next(
                e for e in turn.context.visible_evidence if "not another deployment" in e.content
            )
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text=source.content, factual=True, citation_handles=(source.handle,)
                            ),
                        ),
                        coverage_statement="One attributed report, not verified causation.",
                    ),
                )
            )

    reader = compose_runtime(
        connection_factory, Reader(), semantic_config=CONFIG, clock=FrozenClock(instant)
    )
    colleague = viewer.model_copy(update={"principal_id": PrincipalId("colleague")})
    question = QuestionRequest(
        tenant_id=tenant,
        principal=colleague,
        question_run_id=RunId("walkthrough-read"),
        question="What did Maya explain?",
        context_evidence_ids=(reply.evidence_id,),
    )
    answer = reader.answering.ask(question)
    assert answer.segments[0].citations[0].evidence_id == reply.evidence_id
    cold = compose_runtime(
        connection_factory, NoModel(), semantic_config=CONFIG, clock=FrozenClock(instant)
    )
    assert cold.answering.ask(question).replayed
    assert app.human_inquiries.review_report(viewer, identifier).result.replayed
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM semantic_runs.goal_versions").fetchone()[0] == 0


def test_named_team_save_worker_read_and_restart(connection_factory, tenant, instant, tmp_path):
    import asyncio

    import httpx2 as httpx
    from pydantic import SecretStr

    from fyralis.app import GoalHostPolicy
    from fyralis.app.human_inquiry_qualification import (
        CHECKS,
        HumanInquiryDispatchGate,
        source_files,
    )
    from fyralis.app.runtime_settings import AutomationSettings
    from fyralis.product import ProductGoalBrowserHttpApp
    from scripts.company_human_processing import TeamHumanProcessing, install_processing
    from scripts.serve_company_preview import compose_company_profile

    setup = compose_runtime(connection_factory, NoModel(), clock=FrozenClock(instant))
    company = register_object(setup.objects, tenant, "Alpen", "alpen", kind=ObjectKind.ORGANIZATION)
    maya = register_object(setup.objects, tenant, "Maya", "maya", kind=ObjectKind.PERSON)
    noor = register_object(setup.objects, tenant, "Noor", "noor", kind=ObjectKind.PERSON)
    processor = principal(tenant).model_copy(update={"principal_id": PrincipalId("processor")})

    def employee(obj):
        p = processor.model_copy(update={"principal_id": PrincipalId(obj.canonical_name.lower())})
        policy = GoalHostPolicy(
            principal=p,
            actor_object_id=obj.object_id,
            human_report_owner_object_ids=frozenset({company.object_id}),
        )
        runtime = compose_company_profile(
            connection_factory, NoModel(), policy, semantic_config=CONFIG, goal_gap_config=CONFIG
        )
        return ProductGoalBrowserHttpApp(
            runtime,
            policy=policy,
            bearer_secret=SecretStr("team-native-secret-01234567890123456789"),
            origin="http://test",
            secure_cookie=False,
            operation_availability={"ask": False},
        )

    async def authenticated(host, exercise):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=host), base_url="http://test"
        ) as c:
            login = await c.post(
                "/session",
                headers={
                    "Origin": "http://test",
                    "Authorization": "Bearer team-native-secret-01234567890123456789",
                },
            )
            c.headers.update(
                {"Origin": "http://test", "x-fyralis-csrf": login.json()["csrf_token"]}
            )
            await exercise(c)

    original = []

    async def save(c):
        saved = await c.post(
            "/ask/feedback",
            json={
                "command_id": "team-explain",
                "text": "Alpen: Maya completes the issue before release; she checks the final acceptance in person.",
                "owner_object_id": str(company.object_id),
            },
        )
        assert saved.status_code == 201, saved.text
        original.append(saved.json()["evidence_id"])
        assert (await c.get("/human-reports")).json()["items"][0]["status"] == "pending"

    asyncio.run(authenticated(employee(maya), save))

    class Combined(WalkthroughIntake):
        def __init__(self):
            super().__init__()
            self.learning = HumanLearning()

        def run_learning_pass_with_tools(self, *args, **kwargs):
            return self.learning.run_learning_pass_with_tools(*args, **kwargs)

    model = Combined()
    root = Path(__file__).resolve().parents[2]
    path = tmp_path / "authored-team-gate.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": "human-inquiry-native-proof-v1",
                "checks": dict.fromkeys(CHECKS, True),
                "source_files": source_files(root),
            }
        )
    )
    config = TeamHumanProcessing(
        principal=processor,
        owner_object_ids=frozenset({company.object_id}),
        automation=AutomationSettings(enabled=True, run_work=False),
    )
    _worker, loop = install_processing(
        connection_factory,
        config,
        model=model,
        gate=HumanInquiryDispatchGate(path, root),
        compose=compose_company_profile,
        record=lambda _: None,
    )
    assert loop.run_once()["human_replies"]["items"][0]["status"] == "complete"
    assert model.calls == 1 and model.learning.calls == 1

    async def read(c):
        assert (await c.get("/human-reports")).json()["items"] == []
        result = await c.get("/understanding", params={"owner_object_id": str(company.object_id)})
        assert result.status_code == 200, result.text
        assert result.json()["entries"] and result.json()["inquiries"]
        assert any(original[0] in e["evidence_ids"] for e in result.json()["entries"])

    asyncio.run(authenticated(employee(noor), read))

    # A contextual account remains a readable historical answer after the inquiry evolves.
    from fyralis.app import read_understanding
    from fyralis.product.ask import ProductAskHttpApp

    class Reader:
        calls = 0

        def deliberate(self, turn):
            from fyralis.semantic_loop import (
                AnswerCall,
                AnswerSegment,
                SearchCall,
                SemanticTurnResponse,
            )

            self.calls += 1
            sources = [
                *turn.context.visible_evidence,
                *(e for p in turn.search_results for e in p.results.visible_evidence),
            ]
            source = next((e for e in sources if "Maya" in e.content), None)
            if source is None:
                return SemanticTurnResponse(calls=(SearchCall(questions=("Maya release",)),))
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text=source.content, factual=True, citation_handles=(source.handle,)
                            ),
                        ),
                        coverage_statement="The original attributed account.",
                    ),
                )
            )

    reader = Reader()
    reading_runtime = compose_runtime(connection_factory, reader, semantic_config=CONFIG)
    colleague = processor.model_copy(update={"principal_id": PrincipalId("noor")})
    allowed = frozenset({company.object_id})
    reading_http = ProductAskHttpApp(
        reading_runtime.answering,
        authenticate=lambda _: colleague,
        object_reader=reading_runtime.objects,
        understanding_owner_object_ids=allowed,
        understanding_reader=lambda p, c: read_understanding(reading_runtime, p, c, allowed),
    )
    saved = []

    async def ask_original():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=reading_http), base_url="http://test"
        ) as c:
            response = await c.post(
                "/ask",
                json={
                    "question": "What does Maya report about release?",
                    "request_id": "team-account",
                    "mode": "quick_answer",
                    "understanding_context": {"owner_object_id": str(company.object_id)},
                },
            )
            for _ in range(100):
                if response.status_code != 202:
                    break
                await asyncio.sleep(0.05)
                response = await c.get("/ask/product-ask:team-account")
            assert response.status_code == 200, response.text
            saved.append(response.json())

    asyncio.run(ask_original())

    async def reply(c):
        cards = (await c.get("/human-questions")).json()["items"]
        saved = await c.post(
            f"/human-questions/{cards[0]['question_id']}/replies",
            json={
                "command_id": "team-reply",
                "response_text": "Alpen: Maya reports that the compatibility check needed a named owner, not another deployment.",
            },
        )
        assert saved.status_code == 200, saved.text

    asyncio.run(authenticated(employee(maya), reply))
    assert loop.run_once()["human_replies"]["items"][0]["status"] == "complete"
    assert model.calls == 2 and model.learning.calls == 2
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM semantic_runs.investigations").fetchone() == (1,)
    calls_before = reader.calls

    async def read_historical():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=reading_http), base_url="http://test"
        ) as c:
            result = await c.get("/ask/product-ask:team-account")
            assert result.status_code == 200, result.text
            assert result.json()["segments"] == saved[0]["segments"]
            assert reader.calls == calls_before

    asyncio.run(read_historical())
    # Same immutable intake/review receipts are recovered without invoking another provider.
    _worker2, loop2 = install_processing(
        connection_factory,
        config,
        model=model,
        gate=HumanInquiryDispatchGate(path, root),
        compose=compose_company_profile,
        record=lambda _: None,
    )
    assert loop2.run_once()["human_replies"]["items"] == []
    assert model.calls == 2 and model.learning.calls == 2
    with connection_factory() as c:
        assert c.execute(
            "SELECT DISTINCT seed_request->'principal'->>'principal_id' FROM semantic_runs.human_requests"
        ).fetchall() == [("processor",)]
    loop.close()
    loop2.close()
