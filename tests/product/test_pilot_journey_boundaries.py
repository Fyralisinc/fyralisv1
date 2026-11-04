"""Native Ask scope switching and duplicate in-flight intent, without live providers."""

import asyncio
import json
from threading import Event
from types import SimpleNamespace

import pytest

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.app.goal_declarations import CreateGoalRequest, GoalDeclarationGrant
from fyralis.foundation import TenantId
from fyralis.objects import ObjectKind
from fyralis.semantic_loop import AnswerCall, AnswerSegment, SearchCall, SemanticTurnResponse
from fyralis.semantic_loop.types import MessageInterpretation
from tests.product.test_product_human_feedback import browser
from tests.product.test_unified_ask import ask, request
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object


class SourceAuthor:
    def __init__(self):
        self.turns = []
        self.block = False
        self.entered, self.release = Event(), Event()

    def deliberate(self, turn):
        self.turns.append(turn)
        if self.block and not turn.search_results:
            self.entered.set()
            assert self.release.wait(5), "The test must release admitted authoring"
        current = turn.question_user_message or ""
        if "each team" in current:
            subjects = ("Atlas", "Boreal")
        elif "Boreal" in current:
            subjects = ("Boreal",)
        else:
            subjects = ("Atlas",)
        if not turn.search_results:
            return SemanticTurnResponse(calls=(SearchCall(questions=("Rook readiness",)),))
        delivered = (
            *turn.context.visible_evidence,
            *(e for page in turn.search_results for e in page.results.visible_evidence),
        )
        originals = [
            next(e for e in delivered if f"{subject} readiness original:" in e.content)
            for subject in subjects
        ]
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    message_interpretation=MessageInterpretation(),
                    segments=tuple(
                        AnswerSegment(
                            text=e.content,
                            factual=True,
                            citation_handles=(e.handle,),
                        )
                        for e in originals
                    ),
                    coverage_statement="Two bounded synthetic originals; no completion inferred.",
                ),
            )
        )


@pytest.fixture
def scene(connection_factory):
    author = SourceAuthor()
    tenant = TenantId("pilot-journey-boundaries")
    viewer = principal(tenant)
    runtime = compose_runtime(
        connection_factory, author, goal_gap_reader_authorizer=lambda p, g: p == viewer
    )
    actor = register_object(runtime.objects, tenant, "Mara", "actor", kind=ObjectKind.PERSON)
    owner = register_object(runtime.objects, tenant, "Rook", "owner", kind=ObjectKind.ORGANIZATION)
    runtime.goal_declarations._authorizer = lambda p, o: (
        GoalDeclarationGrant(actor_object_id=actor.object_id)
        if p == viewer and o == owner.object_id
        else None
    )
    sources, goals = {}, {}
    for name, need in (("Atlas", "scope confirmation"), ("Boreal", "audit review")):
        project = register_object(runtime.objects, tenant, name, "project-" + name)
        source = commit_evidence(
            runtime.evidence,
            tenant,
            source="readiness",
            item=name,
            content=f"Rook {name} readiness original: {need} is pending; completion is unknown.",
        )
        bind_objects(runtime.objects, source, (owner, project), viewer)
        sources[name] = source
        goals[name] = runtime.goal_declarations.create(
            viewer,
            CreateGoalRequest(
                command_id="declare-" + name,
                owner_object_id=owner.object_id,
                desired_state=f"{name} readiness is verified before release.",
                grounded_object_ids=(project.object_id,),
            ),
        ).goal
    policy = GoalHostPolicy(
        principal=viewer,
        actor_object_id=actor.object_id,
        product_goal_owner_object_ids=frozenset({owner.object_id}),
    )
    app, _, headers = browser(runtime, policy)
    return SimpleNamespace(
        runtime=runtime,
        author=author,
        viewer=viewer,
        app=app,
        headers=headers,
        sources=sources,
        goals=goals,
    )


def message(key, text, goal=None, history=""):
    return {
        "request_id": key,
        "question": text
        + ("\n\nReading context (earlier dialogue):\n" + history if history else ""),
        "message_text": text,
        "message_context": history or None,
        "mode": "auto",
        **({"goal_id": goal.goal_id, "goal_version_id": goal.version_id} if goal else {}),
    }


def citations(answer):
    return {c["evidence_id"] for s in answer["segments"] for c in s["citations"]}


def test_company_question_followup_and_goal_switch_preserve_native_scope(scene):
    async def flow():
        selected = await ask(
            scene.app,
            scene.headers,
            message("atlas", "What does Atlas need?", scene.goals["Atlas"]),
        )
        history = "Question: What does Atlas need?\nAnswer: Atlas scope confirmation is pending."
        followup = await ask(
            scene.app, scene.headers, message("why", "Why?", scene.goals["Atlas"], history)
        )
        wide = await ask(
            scene.app,
            scene.headers,
            message("company", "What does each team need?", history=history),
        )
        switched = await ask(
            scene.app,
            scene.headers,
            message("boreal", "What does Boreal need?", scene.goals["Boreal"], history),
        )
        assert citations(selected) == citations(followup) == {scene.sources["Atlas"].evidence_id}
        assert citations(wide) == {e.evidence_id for e in scene.sources.values()}
        assert citations(switched) == {scene.sources["Boreal"].evidence_id}
        for key, goal, text in (
            ("atlas", scene.goals["Atlas"], "What does Atlas need?"),
            ("why", scene.goals["Atlas"], "Why?"),
            ("company", None, "What does each team need?"),
            ("boreal", scene.goals["Boreal"], "What does Boreal need?"),
        ):
            row = scene.runtime.answering.product_requests.read(scene.viewer, "product-ask:" + key)
            native = row["question_request"]
            assert native.get("goal_id") == (goal.goal_id if goal else None)
            assert native["user_message"] == text
            prepared = row["release_receipt"]["bootstrap"]["question"]
            marker = "Selected pursuit (orientation, not independent Evidence):\n"
            if goal is None:
                assert marker not in prepared
            else:
                orientation, _ = json.JSONDecoder().raw_decode(prepared.split(marker, 1)[1])
                assert orientation["goal_id"] == goal.goal_id
                assert orientation["desired_state"] == goal.desired_state
            if key != "atlas":
                assert native["message_context"] == history
            code, saved = await request(scene.app, scene.headers, "/ask/" + row["request_id"])
            assert code == 200 and saved["goal_id"] == native.get("goal_id")
        assert {t.question_user_message for t in scene.author.turns} == {
            "What does Atlas need?",
            "Why?",
            "What does each team need?",
            "What does Boreal need?",
        }

    asyncio.run(flow())


def test_duplicate_pending_ask_and_conflicting_body_preserve_one_native_run(scene):
    async def flow():
        scene.author.block = True
        body = message("duplicate", "What does Atlas need?", scene.goals["Atlas"])
        try:
            responses = await asyncio.gather(
                *(request(scene.app, scene.headers, "/ask", "POST", body) for _ in range(2))
            )
            assert all(code == 202 for code, _ in responses), responses
            assert await asyncio.to_thread(scene.author.entered.wait, 3)
            assert len(scene.author.turns) == 1
            changed = {
                **body,
                "question": "What does Boreal need?",
                "message_text": "What does Boreal need?",
            }
            code, rejected = await request(scene.app, scene.headers, "/ask", "POST", changed)
            assert (code, rejected) == (422, {"error": "answer_unavailable"})
            assert len(scene.author.turns) == 1
        finally:
            scene.author.release.set()
        code, completed = await request(
            scene.app, scene.headers, "/ask/product-ask:duplicate/events"
        )
        assert code == 200 and completed["status"] == "completed"
        assert citations(completed) == {scene.sources["Atlas"].evidence_id}
        turns = len(scene.author.turns)
        assert turns == 2  # One native Search and one Answer, despite duplicate submissions.
        replay = await ask(scene.app, scene.headers, body)
        assert replay["segments"] == completed["segments"] and len(scene.author.turns) == turns
        with scene.runtime.connect() as c:
            assert c.execute(
                "SELECT count(*) FROM semantic_runs.product_ask_requests WHERE request_id=%s",
                ("product-ask:duplicate",),
            ).fetchone() == (1,)

    asyncio.run(flow())
