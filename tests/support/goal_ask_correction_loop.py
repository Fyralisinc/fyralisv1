"""One authored Goal story through ordinary native product and source-processing owners."""

import hashlib
import json
from types import SimpleNamespace

from psycopg import sql
from pydantic import SecretStr

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.app.goal_declarations import CreateGoalRequest, GoalDeclarationGrant
from fyralis.app.goal_feedback_maintenance import GoalFeedbackMaintenance
from fyralis.foundation import FrozenClock
from fyralis.objects import ObjectKind
from fyralis.product import ProductGoalBrowserHttpApp
from fyralis.semantic_loop import AnswerCall, AnswerSegment, SemanticTurnResponse
from fyralis.semantic_loop.types import MessageInterpretation
from fyralis_evaluation.goals.gap_cases import gap_config
from tests.product.test_founder_feedback_loop import (
    FeedbackGapModel,
    FeedbackIdentityModel,
    ProofRunner,
)
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.support.app_identity_ingestion import NoModel
from tests.support.app_shared_identity_batch import CONFIG

SECRET = "synthetic-goal-ask-loop-secret-0123456789"
UPDATE = "Atlas scope confirmation: I confirmed the scope with the team. Launch is not recorded."
CORRECTION = (
    "Correction: Atlas scope confirmation was withdrawn. Mara must confirm revised scope; "
    "launch is unknown."
)
QUESTION = "Has Atlas launch scope been confirmed, and is launch established?"


class LoopModel(FeedbackGapModel):
    """Authored meaning only; all effects/reports still cross the native host."""

    def __init__(self):
        super().__init__()
        self.requests = []

    def deliberate(self, request):
        self.requests.append(request.model_dump(mode="json"))
        message = request.question_user_message
        if message in (UPDATE, CORRECTION):
            self.calls += 1
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        message_interpretation=MessageInterpretation(
                            report_kind="update" if message == UPDATE else "correction",
                            report_passages=(message,),
                        ),
                        segments=(
                            AnswerSegment(
                                text=(
                                    "I'll record this as your report. Its effect on the Goal "
                                    "still needs source processing and reassessment."
                                ),
                                factual=False,
                            ),
                        ),
                        coverage_statement="Attributed human report; no launch approval.",
                    ),
                )
            )
        response = super().deliberate(request)
        if not request.allow_goal_gap:
            response = response.model_copy(
                update={
                    "calls": tuple(
                        call.model_copy(
                            update={
                                "goal_gap": None,
                                "message_interpretation": MessageInterpretation()
                                if message is not None
                                else None,
                            }
                        )
                        if isinstance(call, AnswerCall)
                        else call
                        for call in response.calls
                    )
                }
            )
        return response


def protected(connect):
    with connect() as conn:
        return {
            table: hashlib.sha256(
                json.dumps(
                    conn.execute(
                        sql.SQL(
                            "SELECT row_to_json(t) FROM {} t ORDER BY row_to_json(t)::text"
                        ).format(sql.Identifier("semantic_runs", table))
                    ).fetchall(),
                    default=str,
                ).encode()
            ).hexdigest()
            for table in (
                "learning_passes",
                "background_learning_jobs",
                "capability_versions",
                "capability_publications",
            )
        }


def environment(connect, tenant, now, *, saved=None):
    viewer = principal(tenant, "private")
    model, identity = LoopModel(), FeedbackIdentityModel()
    actor_box = {}
    runtime = compose_runtime(
        connect,
        model,
        clock=FrozenClock(now),
        identity_model=NoModel(),
        belief_reconciliation_model=identity,
        semantic_config=CONFIG,
        goal_gap_config=gap_config().model_copy(update={"bootstrap_max_characters": 16_000}),
        goal_gap_authorizer=lambda p, g: p == viewer,
        goal_gap_reader_authorizer=lambda p, g: p == viewer,
        goal_graph_reader_authorizer=lambda p, g: p == viewer,
        goal_gap_worker_authorizer=lambda p: p == viewer,
        goal_declaration_authorizer=lambda p, owner: (
            GoalDeclarationGrant(actor_object_id=actor_box["actor"].object_id)
            if p == viewer
            else None
        ),
        goal_clarification_authorizer=lambda p, owner: (
            GoalDeclarationGrant(actor_object_id=actor_box["actor"].object_id)
            if p == viewer
            else None
        ),
    )
    assert runtime.learning_worker is None and runtime.scientific_learning_loop is None
    if saved is None:
        owner = register_object(
            runtime.objects, tenant, "Rook", "loop-owner", kind=ObjectKind.ORGANIZATION
        )
        project = register_object(runtime.objects, tenant, "Atlas", "loop-project")
        actor = register_object(
            runtime.objects, tenant, "Mara", "loop-actor", kind=ObjectKind.PERSON
        )
        actor_box["actor"] = actor
        source = commit_evidence(
            runtime.evidence,
            tenant,
            source="launch-scope-record",
            item="initial",
            content=(
                "Rook: Atlas scope confirmation is pending. "
                "Mara must confirm scope; no launch recorded."
            ),
        )
        bind_objects(runtime.objects, source, (owner, project, actor), viewer)
        declaration = runtime.goal_declarations.create(
            viewer,
            CreateGoalRequest(
                command_id="loop-declare-goal",
                owner_object_id=owner.object_id,
                desired_state=(
                    "Atlas launch scope is confirmed and launch readiness is established."
                ),
                grounded_object_ids=(project.object_id, actor.object_id),
            ),
        )
        goal = declaration.goal
        saved = {
            "owner_id": str(owner.object_id),
            "actor_id": str(actor.object_id),
            "goal_id": goal.goal_id,
            "source_id": str(source.evidence_id),
        }
    else:
        from fyralis.foundation import ObjectId

        owner = runtime.objects.get(tenant, ObjectId(saved["owner_id"]), viewer)
        actor = runtime.objects.get(tenant, ObjectId(saved["actor_id"]), viewer)
        actor_box["actor"] = actor
        goal = runtime.goal_gaps.get(viewer, saved["goal_id"]).goal
    policy = GoalHostPolicy(
        principal=viewer,
        company_name="Rook · controlled proof",
        actor_object_id=actor.object_id,
        declaration_owner_object_ids=frozenset({owner.object_id}),
        clarification_owner_object_ids=frozenset({owner.object_id}),
        refresh_owner_object_ids=frozenset({owner.object_id}),
        product_goal_owner_object_ids=frozenset({owner.object_id}),
    )

    def browser(origin, direct=False):
        return ProductGoalBrowserHttpApp(
            runtime,
            bearer_secret=SecretStr(SECRET),
            policy=policy,
            origin=origin,
            secure_cookie=False,
            direct_local_access=direct,
        )

    def maintenance(fault=None):
        runner = ProofRunner(runtime, identity, CONFIG)
        if fault is not None:
            runner.fault = fault
        return GoalFeedbackMaintenance(
            runtime,
            runner,
            owner_object_ids=frozenset({owner.object_id}),
            authorizer=lambda p, g: p == viewer,
        )

    return SimpleNamespace(
        runtime=runtime,
        model=model,
        identity=identity,
        viewer=viewer,
        goal=goal,
        saved=saved,
        browser=browser,
        maintenance=maintenance,
        protected=lambda: protected(connect),
    )
