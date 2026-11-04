"""External factual reports enter the original Evidence path with human attribution."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any, cast

from psycopg import Connection

from fyralis.answering import (
    GoalOutcomeConflict,
    GoalOutcomeDenied,
    GoalOutcomeObservationRequest,
)
from fyralis.app.goal_declarations import GoalDeclarationAuthorizer
from fyralis.app.goal_feedback import lock_feedback, next_inputs, release_inputs, unique_inputs
from fyralis.app.goal_outcomes import GoalOutcomeService
from fyralis.app.human_goal_evidence import append_human_report
from fyralis.evidence import EvidenceCommandConflict, EvidenceLedger
from fyralis.foundation import Clock, PrincipalContext, RunId
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import goal_digest


def submit_observation(
    service: GoalOutcomeService,
    connect: Callable[[], Connection[Any]],
    principal: PrincipalContext,
    goal_id: str,
    expectation_id: str,
    request: GoalOutcomeObservationRequest,
    *,
    authorizer: GoalDeclarationAuthorizer | None,
    clock: Clock,
) -> dict[str, Any]:
    current = service.read(principal, goal_id, expectation_id)
    row, baseline = service._load(principal, goal_id, expectation_id)
    goal = service._gaps.get(principal, goal_id).goal
    grant = None if authorizer is None else authorizer(principal, goal.owner_object_id)
    if grant is None or not grant.required_compartments <= principal.compartments:
        raise GoalOutcomeDenied("Outcome observation is not authorized")
    command = (
        "goal-outcome-observation:"
        + goal_digest([str(principal.tenant_id), str(principal.principal_id), request.command_id])[
            :32
        ]
    )
    dependencies = next_inputs(baseline)
    if row["latest_assessment_id"]:
        import json

        from fyralis.answering import ReleasedQuestionAnswer

        assessment = service._store.assessment(principal, row["latest_assessment_id"])
        assert assessment is not None and assessment["released"] is not None
        released = ReleasedQuestionAnswer.model_validate_json(json.dumps(assessment["released"]))
        dependencies = unique_inputs((*dependencies, *release_inputs(released)))
    try:
        with connect() as conn, conn.transaction():
            lock_feedback(conn, principal, goal_id)
            prior = conn.execute(
                "SELECT 1 FROM evidence.append_receipts WHERE tenant_id=%s AND command_id=%s",
                (str(principal.tenant_id), command),
            ).fetchone()
            head = conn.execute(
                "SELECT latest_assessment_id FROM semantic_runs.goal_expectations "
                "WHERE tenant_id=%s AND expectation_id=%s FOR UPDATE",
                (str(principal.tenant_id), expectation_id),
            ).fetchone()
            if prior is None and head != (request.expected_assessment_id,):
                raise GoalOutcomeConflict("Observation assessment head changed")

            @contextmanager
            def borrowed() -> Iterator[Connection[Any]]:
                yield conn

            ledger = EvidenceLedger(cast(Any, borrowed), clock=clock)
            if request.corrects_evidence_id is not None:
                records = ledger.get_many(
                    principal.tenant_id, (request.corrects_evidence_id,), principal
                )
                if (
                    len(records) != 1
                    or dict(records[0].candidate.attributes).get("expectation_id") != expectation_id
                ):
                    raise GoalOutcomeDenied(
                        "Correction must reference an accessible observation of this expectation"
                    )
            boot = PostgresRetrieval(cast(Any, borrowed), clock=clock).bootstrap(
                principal.tenant_id,
                principal,
                BootstrapRequest(
                    mode=BootstrapMode.ANSWER,
                    scope_id=RunId(command),
                    question="Authorize an attributed outcome observation.",
                ),
                in_write_transaction=True,
            )
            attributes = (
                ("native_signal_type", "human_goal_outcome.event.content"),
                (
                    "observation_request_digest",
                    goal_digest([expectation_id, request.model_dump(mode="json")]),
                ),
                ("authenticated_principal_id", str(principal.principal_id)),
                ("actor_object_id", str(grant.actor_object_id)),
                ("goal_id", goal_id),
                ("expectation_id", expectation_id),
                ("goal_version_id", current.expectation.context.parent_goal_version_id),
                ("assessment_id", request.expected_assessment_id or ""),
                ("corrects_evidence_id", str(request.corrects_evidence_id or "")),
                ("response_kind", "attributed_outcome_observation_not_goal_revision"),
            )
            appended = append_human_report(
                cast(Any, borrowed),
                conn,
                principal,
                grant,
                clock=clock,
                kind="outcome",
                command=command,
                text=request.text,
                attributes=attributes,
                evidence_ids=tuple(
                    sorted({e for d in dependencies for e in d.evidence_ids}, key=str)
                ),
                object_ids=tuple(sorted({o for d in dependencies for o in d.object_ids}, key=str)),
                snapshot=boot.snapshot,
            )
            if authorizer is None or authorizer(principal, goal.owner_object_id) != grant:
                raise GoalOutcomeDenied("Observation permission changed")
            return {
                "expectation_id": expectation_id,
                "evidence_id": str(appended.evidence.evidence_id),
                "replayed": prior is not None,
                "processing": "awaiting_identity_and_assimilation",
            }
    except EvidenceCommandConflict as error:
        raise GoalOutcomeConflict("Observation command payload changed") from error
    except PermissionError as error:
        raise GoalOutcomeDenied(str(error)) from error
