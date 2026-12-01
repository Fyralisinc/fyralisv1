"""Public tenant isolation and purpose grants with successful native correction."""

import asyncio
import json
import traceback
from types import SimpleNamespace

from psycopg import sql

from fyralis.answering import PostgresGoalGapStore
from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.app.goal_declarations import CreateGoalRequest, GoalDeclarationGrant
from fyralis.foundation import TenantId
from fyralis.objects import ObjectKind
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    GoalGapAnswerDetails,
    GoalGapBrief,
    GoalGapCondition,
    GoalNextAnswer,
    GoalNextQuestion,
    SearchCall,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.types import MessageInterpretation
from fyralis_evaluation.goals.gap_cases import gap_config
from tests.product.test_pilot_journey_boundaries import message
from tests.product.test_product_human_feedback import browser
from tests.product.test_unified_ask import ask, request
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object


class TenantSourceAuthor:
    """Script only source meaning; actual host owns tenant selection and publication."""

    def __init__(self, marker):
        self.marker, self.turns = marker, []
        self.failure = None

    def deliberate(self, turn):
        try:
            return self._deliberate(turn)
        except Exception:
            self.failure = traceback.format_exc()
            raise

    def _deliberate(self, turn):
        self.turns.append(turn)
        if not turn.search_results:
            return SemanticTurnResponse(
                calls=(SearchCall(questions=("Atlas scope confirmation",)),)
            )
        pages = (turn.context, *(result.results for result in turn.search_results))
        original = next(
            evidence
            for page in pages
            for evidence in page.visible_evidence
            if self.marker in evidence.content
        )
        gap = None
        proposal = None
        if turn.allow_goal_gap:
            gap = GoalGapAnswerDetails(
                brief=GoalGapBrief(
                    title="Launch Atlas",
                    position=original.content,
                    basis_evidence=(original.handle,),
                ),
                conditions=(
                    GoalGapCondition(
                        label="Atlas scope confirmation",
                        summary=original.content,
                        status="unknown",
                        basis_evidence=(original.handle,),
                    ),
                ),
            )
        if turn.goal_next_context is not None:
            project = next(
                obj.handle
                for page in pages
                for obj in page.resolved_objects
                if obj.canonical_name == "Atlas"
            )
            proposal = GoalNextAnswer(
                status="ready",
                recommendation=GoalNextQuestion(
                    purpose="factual",
                    question="Has Mara confirmed Atlas launch scope?",
                    rationale="The source records missing scope confirmation.",
                    materiality="Scope confirmation affects launch readiness.",
                    resolution_need="Mara's authenticated confirmation of the scope.",
                    focus_objects=(project,),
                    basis_evidence=(original.handle,),
                    novelty_reason="No equivalent supporting inquiry is supplied.",
                ),
            )
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(
                            text=original.content,
                            factual=True,
                            citation_handles=(original.handle,),
                        ),
                    ),
                    coverage_statement="The selected tenant's source only; launch remains unknown.",
                    goal_gap=gap,
                    goal_next=proposal,
                    message_interpretation=(
                        MessageInterpretation() if turn.question_user_message is not None else None
                    ),
                ),
            )
        )


def tenant_scene(connect, label):
    tenant = TenantId("pilot-tenant-scope-" + label)
    viewer = principal(tenant)
    author = TenantSourceAuthor("PRIVATE-TENANT-" + label)
    trusted = {}
    runtime = compose_runtime(
        connect,
        author,
        goal_gap_config=gap_config(),
        goal_gap_authorizer=lambda p, g: trusted["policy"].gap_authorizer(p, g),
        goal_gap_reader_authorizer=lambda p, g: trusted["policy"].product_goal_authorizer(p, g),
        goal_graph_reader_authorizer=lambda p, g: trusted["policy"].product_goal_authorizer(p, g),
        goal_next_authorizer=lambda p, g: trusted["policy"].next_authorizer(p, g),
        goal_next_inquiry_authorizer=lambda p, g: trusted["policy"].next_inquiry_authorizer(p, g),
        goal_declaration_authorizer=lambda p, o: (
            GoalDeclarationGrant(actor_object_id=trusted["actor"])
            if p == viewer and o == trusted["owner"]
            else None
        ),
        goal_clarification_authorizer=lambda p, o: trusted["policy"].clarification_authorizer(p, o),
    )
    # The labels and operator identifiers deliberately collide across the two tenants.
    owner = register_object(runtime.objects, tenant, "Rook", "owner", kind=ObjectKind.ORGANIZATION)
    actor = register_object(runtime.objects, tenant, "Mara", "actor", kind=ObjectKind.PERSON)
    project = register_object(runtime.objects, tenant, "Atlas", "project")
    trusted.update(actor=actor.object_id, owner=owner.object_id)
    full = GoalHostPolicy(
        principal=viewer,
        actor_object_id=actor.object_id,
        product_goal_owner_object_ids=frozenset({owner.object_id}),
        refresh_owner_object_ids=frozenset({owner.object_id}),
        next_owner_object_ids=frozenset({owner.object_id}),
        next_inquiry_owner_object_ids=frozenset({owner.object_id}),
        clarification_owner_object_ids=frozenset({owner.object_id}),
    )
    trusted["policy"] = full
    source = commit_evidence(
        runtime.evidence,
        tenant,
        source="launch-scope",
        item="same-item",
        content=(
            "Rook: Atlas scope confirmation is pending. Mara must confirm scope; "
            "no launch recorded. " + author.marker + "."
        ),
    )
    bind_objects(runtime.objects, source, (owner, actor, project), viewer)
    goal = runtime.goal_declarations.create(
        viewer,
        CreateGoalRequest(
            command_id="same-declaration",
            owner_object_id=owner.object_id,
            desired_state="Atlas launch scope is confirmed.",
            grounded_object_ids=(project.object_id, actor.object_id),
        ),
    ).goal
    return SimpleNamespace(
        runtime=runtime,
        viewer=viewer,
        author=author,
        source=source,
        goal=goal,
        owner=owner,
        trusted=trusted,
        full=full,
    )


def test_foreign_goal_denial_then_own_goal_and_purpose_correction_succeed(
    connection_factory,
    monkeypatch,
    tmp_path,
):
    a, b = (tenant_scene(connection_factory, label) for label in ("A", "B"))
    assert a.viewer.principal_id == b.viewer.principal_id
    assert a.viewer.tenant_id != b.viewer.tenant_id
    assert a.owner.canonical_name == b.owner.canonical_name
    assert a.goal.desired_state == b.goal.desired_state
    assert a.goal.goal_id != b.goal.goal_id and a.source.evidence_id != b.source.evidence_id
    assert a.runtime.learning_worker is b.runtime.learning_worker is None
    assert a.runtime.work is b.runtime.work is None

    async def flow():
        a_app, _, a_headers = await asyncio.to_thread(browser, a.runtime, a.full)
        b_app, _, b_headers = await asyncio.to_thread(browser, b.runtime, b.full)
        with connection_factory() as connection:
            before_sources = connection.execute(
                "SELECT tenant_id,count(*) FROM evidence.items "
                "GROUP BY tenant_id ORDER BY tenant_id"
            ).fetchall()
        first = await ask(
            a_app,
            a_headers,
            message(
                "same-saved-id",
                "What does Atlas need?",
                a.goal,
            ),
        )
        assert {
            citation["evidence_id"]
            for segment in first["segments"]
            for citation in segment["citations"]
        } == {str(a.source.evidence_id)}
        calls = (len(a.author.turns), len(b.author.turns))
        # These exact denials come from the existing public route contracts.
        denied_routes = (
            ("/goals/" + a.goal.goal_id + "/focus", 403, {"error": "goal_read_denied"}),
            ("/evidence/" + str(a.source.evidence_id), 404, {"error": "source_not_found"}),
            ("/ask/" + first["conversation_id"], 403, {"error": "navigation_denied"}),
        )
        for path, status, expected in denied_routes:
            code, hidden = await request(b_app, b_headers, path)
            assert (code, hidden) == (status, expected)
            assert a.author.marker not in json.dumps(hidden)
        assert (len(a.author.turns), len(b.author.turns)) == calls

        code, rejected = await request(
            b_app,
            b_headers,
            "/ask",
            "POST",
            message(
                "foreign-selection",
                "What does Atlas need?",
                a.goal,
            ),
        )
        # Fresh selected-Goal Ask reads its authorized saved context before admission.
        # Foreign selection is denied here, without scheduling a native Question.
        assert (code, rejected) == (403, {"error": "navigation_denied"})
        assert not rejected.get("segments") and "answer" not in rejected
        assert a.author.marker not in json.dumps(rejected)
        assert (len(a.author.turns), len(b.author.turns)) == calls
        with connection_factory() as connection:
            assert connection.execute(
                "SELECT count(*) FROM semantic_runs.product_ask_requests "
                "WHERE tenant_id=%s AND request_id=%s",
                (str(b.viewer.tenant_id), "product-ask:foreign-selection"),
            ).fetchone() == (0,)
            assert (
                connection.execute(
                    "SELECT tenant_id,count(*) FROM evidence.items "
                    "GROUP BY tenant_id ORDER BY tenant_id"
                ).fetchall()
                == before_sources
            )

        own = await ask(
            b_app,
            b_headers,
            message(
                "same-saved-id",
                "What does Atlas need?",
                b.goal,
            ),
        )
        assert {
            citation["evidence_id"]
            for segment in own["segments"]
            for citation in segment["citations"]
        } == {str(b.source.evidence_id)}
        assert b.author.marker in own["segments"][0]["text"]
        assert a.author.marker not in json.dumps(own)
        code, saved_a = await request(a_app, a_headers, "/ask/" + first["conversation_id"])
        assert code == 200 and saved_a["segments"] == first["segments"]

        # Generate an actual admitted proposal before restricting the trusted purpose grants.
        failures = []
        for service, method in (
            (b.runtime.goal_gaps, "refresh"),
            (b.runtime.goal_next, "resolve"),
            (b.runtime.goal_graphs, "read"),
        ):
            native = getattr(service, method)

            def observe_failure(*args, _native=native, **kwargs):
                try:
                    return _native(*args, **kwargs)
                except Exception as error:
                    failures.append(
                        {
                            "type": type(error).__name__,
                            "error_code": getattr(error, "error_code", None),
                            "traceback": traceback.format_exc(),
                        }
                    )
                    raise

            monkeypatch.setattr(service, method, observe_failure)
        code, refreshed = await request(
            b_app,
            b_headers,
            "/goals/" + b.goal.goal_id + "/brief/refresh",
            "POST",
            {"command_id": "prepare-next", "expected_goal_version_id": b.goal.version_id},
        )
        assert code == 200 and refreshed["next_status"] == "completed", {
            "response": refreshed,
            "service_failures": failures,
            "author_failure": b.author.failure,
            "durable_diagnostic": str(tmp_path / "native-tenant-scope.json"),
            "last_turns": [
                {
                    "gap": turn.allow_goal_gap,
                    "next": turn.goal_next_context is not None,
                    "issues": [issue.code for issue in turn.protocol_issues],
                }
                for turn in b.author.turns[-4:]
            ],
        }
        code, focus = await request(b_app, b_headers, "/goals/" + b.goal.goal_id + "/focus")
        assert code == 200, {
            "response": focus,
            "service_failures": failures,
            "durable_diagnostic": str(tmp_path / "native-tenant-scope.json"),
        }
        proposal = focus["latest_next"]
        assert proposal["status"] == "completed" and proposal["proposal_digest"]
        acceptance = {
            "command_id": "same-next-acceptance",
            "expected_goal_version_id": b.goal.version_id,
            "expected_gap_assessment_id": proposal["gap_assessment_id"],
            "proposal_digest": proposal["proposal_digest"],
        }
        next_path = "/goals/" + b.goal.goal_id + "/next/runs/" + proposal["run_id"] + "/accept"
        assessment = PostgresGoalGapStore(connection_factory).get_assessment(
            b.viewer,
            proposal["gap_assessment_id"],
        )
        reply = {
            "command_id": "same-source-reply",
            "assessment_id": assessment.assessment_id,
            "goal_version_id": b.goal.version_id,
            "question_id": assessment.root_id,
            "response_text": "Atlas scope remains pending. Controlled operator clarification.",
        }
        reply_path = "/goals/" + b.goal.goal_id + "/gap/clarifications"
        read_only = b.full.model_copy(
            update={
                "refresh_owner_object_ids": frozenset(),
                "next_owner_object_ids": frozenset(),
                "next_inquiry_owner_object_ids": frozenset(),
                "clarification_owner_object_ids": frozenset(),
            }
        )
        b.trusted["policy"] = read_only
        read_app, session, read_headers = await asyncio.to_thread(browser, b.runtime, read_only)
        assert not session["operations"]["next_accept"]
        assert not session["operations"]["clarification"]
        code, visible = await request(
            read_app,
            read_headers,
            "/goals/" + b.goal.goal_id + "/focus",
        )
        assert code == 200 and visible["goal"]["goal_id"] == b.goal.goal_id
        calls = (len(a.author.turns), len(b.author.turns))
        with connection_factory() as connection:
            source_count = connection.execute(
                "SELECT count(*) FROM evidence.items WHERE tenant_id=%s",
                (b.viewer.tenant_id,),
            ).fetchone()[0]
        assert await request(read_app, read_headers, next_path, "POST", acceptance) == (
            403,
            {"error": "goal_gap_denied"},
        )
        assert await request(read_app, read_headers, reply_path, "POST", reply) == (
            403,
            {"error": "goal_gap_denied"},
        )
        with connection_factory() as connection:
            assert (
                connection.execute(
                    "SELECT count(*) FROM evidence.items WHERE tenant_id=%s",
                    (b.viewer.tenant_id,),
                ).fetchone()[0]
                == source_count
            )
        assert (len(a.author.turns), len(b.author.turns)) == calls

        # Explicit trusted regrant changes only these native purposes; the request stays exact.
        b.trusted["policy"] = b.full
        restored_app, _, restored_headers = await asyncio.to_thread(browser, b.runtime, b.full)
        code, accepted = await request(
            restored_app,
            restored_headers,
            next_path,
            "POST",
            acceptance,
        )
        assert code == 200 and accepted["acceptance"]["status"] == "inquiry", accepted
        code, replayed = await request(
            restored_app,
            restored_headers,
            next_path,
            "POST",
            acceptance,
        )
        assert code == 200 and replayed["acceptance"] == accepted["acceptance"]
        code, submitted = await request(restored_app, restored_headers, reply_path, "POST", reply)
        assert code == 201, submitted
        code, original = await request(
            restored_app,
            restored_headers,
            "/evidence/" + submitted["evidence_id"],
        )
        assert code == 200 and original["content"] == reply["response_text"]
        code, replayed_reply = await request(
            restored_app,
            restored_headers,
            reply_path,
            "POST",
            reply,
        )
        assert code == 200 and replayed_reply["evidence_id"] == submitted["evidence_id"]
        with connection_factory() as connection:
            assert (
                connection.execute(
                    "SELECT count(*) FROM evidence.items WHERE tenant_id=%s",
                    (b.viewer.tenant_id,),
                ).fetchone()[0]
                == source_count + 1
            )
        assert (len(a.author.turns), len(b.author.turns)) == calls
        code, hidden = await request(a_app, a_headers, "/evidence/" + submitted["evidence_id"])
        assert code == 404 and hidden == {"error": "source_not_found"}

    try:
        asyncio.run(flow())
    finally:
        # Preserve the actual admission/terminal codes before the owned fixture is retired.
        # Public HTTP intentionally hides these internals; assertions must not diagnose from
        # a truncated pytest repr or weaken the endpoint's nondisclosure contract.
        diagnostic = {"authors": {}, "journal": {}}
        for scene in (a, b):
            diagnostic["authors"][str(scene.viewer.tenant_id)] = {
                "failure": scene.author.failure,
                "turns": [turn.model_dump(mode="json") for turn in scene.author.turns],
            }
        with connection_factory() as connection:
            for table in ("runs", "attempts", "goal_gap_refreshes", "goal_next_runs"):
                diagnostic["journal"][table] = [
                    row[0]
                    for row in connection.execute(
                        sql.SQL("SELECT row_to_json(t) FROM {} t WHERE tenant_id=ANY(%s)").format(
                            sql.Identifier("semantic_runs", table),
                        ),
                        ([str(a.viewer.tenant_id), str(b.viewer.tenant_id)],),
                    ).fetchall()
                ]
        (tmp_path / "native-tenant-scope.json").write_text(
            json.dumps(diagnostic, indent=2, default=str) + "\n"
        )
