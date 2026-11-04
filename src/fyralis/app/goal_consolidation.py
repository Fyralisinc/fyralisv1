"""Authorized consolidation through the existing atomic Goal version writer."""

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from itertools import combinations
from typing import Any, cast

from psycopg import Connection

from fyralis.answering import PostgresGoalGapStore
from fyralis.app.goal_review_material import GoalReviewMaterial
from fyralis.foundation import Clock, EvidenceId, PrincipalContext, RunId
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    GoalDisposition,
    GoalOperation,
    GoalReviewOutput,
    GoalVersion,
    PostgresGoalGraphStore,
    PostgresGoalStore,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticRunOutcome,
    SemanticRunRequest,
    goal_digest,
)


def consolidate_goals(
    connect: Callable[[], Connection[Any]],
    principal: PrincipalContext,
    saved: dict[str, Any],
    pair_handle: str,
    survivor_goal_id: str,
    *,
    authorizer: Callable[[PrincipalContext, GoalVersion], bool] | None,
    review_authorizer: Callable[[PrincipalContext, GoalVersion], bool],
    clock: Clock,
) -> dict[str, Any]:
    output = GoalReviewOutput.model_validate_json(json.dumps(saved["result"]))
    decision = next((p for p in output.pairs if p.pair == pair_handle), None)
    if decision is None or decision.verdict != "duplicate":
        raise ValueError("Only an explicitly supported duplicate nomination can consolidate")
    material = saved["material"]
    pairs = {f"P{i}": p for i, p in enumerate(combinations(material["goals"], 2), 1)}
    pair = tuple(
        GoalVersion.model_validate_json(json.dumps(material["goals"][h]))
        for h in pairs[pair_handle]
    )
    if survivor_goal_id not in {g.goal_id for g in pair}:
        raise ValueError("Survivor must be one of the reviewed Goals")
    survivor = next(g for g in pair if g.goal_id == survivor_goal_id)
    source = next(g for g in pair if g.goal_id != survivor_goal_id)
    if authorizer is None or any(not authorizer(principal, g) for g in pair):
        raise PermissionError("Goal consolidation requires separate authority for both pursuits")
    if (source.owner_object_id, source.standing) != (survivor.owner_object_id, survivor.standing):
        raise ValueError("Consolidation preserves owner and declared/inferred standing")
    basis = tuple(
        sorted({EvidenceId(material["sources"][s.source]["evidence_id"]) for s in decision.support})
    )
    if any(not set(basis).intersection(g.supporting_evidence_ids) for g in pair):
        raise ValueError("Consolidation requires original support for both Goals")
    run_id = RunId(
        "goal-consolidation:"
        + goal_digest([saved["review_id"], pair_handle, survivor_goal_id])[:32]
    )
    tenant = principal.tenant_id
    with connect() as c, c.transaction():
        c.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (f"goal-publication:{tenant}",)
        )

        @contextmanager
        def borrowed() -> Iterator[Connection[Any]]:
            yield c

        GoalReviewMaterial(
            cast(Any, borrowed),
            principal,
            authorizer=review_authorizer,
            saved=material,
            in_write_transaction=True,
        ).authorize(current=False)
        store = PostgresGoalStore(borrowed, clock=clock)
        replay = store.receipt_for_run(tenant, principal, run_id)
        if replay is not None:
            return {
                "status": "consolidated",
                "survivor_goal_id": survivor_goal_id,
                "source_goal_id": source.goal_id,
                "replayed": True,
                "receipt": replay.model_dump(mode="json"),
            }
        retrieval = PostgresRetrieval(cast(Any, borrowed))
        context = retrieval.bootstrap(
            tenant,
            principal,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=run_id,
                trigger_evidence_id=basis[0],
            ),
            in_write_transaction=True,
        )
        current = store.load(
            tenant, principal, context.snapshot, goal_ids=tuple(g.goal_id for g in pair)
        )
        if {g.version_id for g in current.goals} != {g.version_id for g in pair}:
            raise ValueError("Reviewed Goal changed; obtain a fresh duplicate judgment")
        PostgresGoalGraphStore(borrowed).validate_consolidation(
            tenant, source.goal_id, survivor.goal_id
        )
        # Never retarget accepted work or historical assessment pins. Only canonical pursuit
        # continuity changes; original versions and their dependent records remain immutable.
        union = tuple(
            sorted(
                set(source.supporting_evidence_ids)
                | set(survivor.supporting_evidence_ids)
                | set(basis)
            )
        )
        grounded = tuple(
            sorted(set(source.grounded_object_ids) | set(survivor.grounded_object_ids))
        )
        contextual = tuple(
            sorted(set(source.contextual_object_ids) | set(survivor.contextual_object_ids))
        )
        operations = (
            GoalOperation(
                goal_id=survivor.goal_id,
                operation="revise",
                ordinal=1,
                expected_version=survivor.version,
                owner_object_id=survivor.owner_object_id,
                desired_state=survivor.desired_state,
                standing=survivor.standing,
                grounded_object_ids=grounded,
                contextual_object_ids=contextual,
                operation_evidence_ids=union,
                supporting_evidence_ids=union,
                inherit_prior_support=True,
                reason="Consolidated equivalent pursuit: " + decision.reason,
                access_scope_digest=context.snapshot.access_scope_digest,
            ),
            GoalOperation(
                goal_id=source.goal_id,
                operation="close",
                ordinal=2,
                expected_version=source.version,
                owner_object_id=source.owner_object_id,
                desired_state=source.desired_state,
                standing=source.standing,
                status="closed",
                close_reason="superseded",
                superseded_by_goal_id=survivor.goal_id,
                grounded_object_ids=source.grounded_object_ids,
                contextual_object_ids=source.contextual_object_ids,
                operation_evidence_ids=union,
                supporting_evidence_ids=union,
                inherit_prior_support=True,
                reason="Consolidated equivalent pursuit: " + decision.reason,
                access_scope_digest=context.snapshot.access_scope_digest,
            ),
        )
        request = SemanticRunRequest(
            tenant_id=tenant,
            semantic_run_id=run_id,
            principal=principal,
            mode=RunMode.ASSIMILATE,
            capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
            context=context,
            config=SemanticExecutionConfig(
                provider_id="goal-reconciliation", model_version="review-v1"
            ),
        )
        journal = PostgresRunJournal(cast(Any, borrowed), clock=clock)
        journal.begin_or_load(request)
        with journal.claim(request) as lease:
            journal.record_goal_context(request, lease, current)
            journal.record_goal_disposition(
                request,
                lease,
                GoalDisposition(
                    operations=operations,
                    scope_object_ids=grounded,
                    visibility_evidence_ids=union,
                ),
            )
            if any(not authorizer(principal, g) for g in pair):
                raise PermissionError("Goal consolidation authority changed")
            receipt = store.apply(
                tenant,
                run_id,
                principal,
                operations,
                expected_publication_sequence=current.publication_sequence,
            )
            journal.mark_terminal(
                request,
                lease,
                SemanticRunOutcome(
                    tenant_id=tenant,
                    semantic_run_id=run_id,
                    mode=RunMode.ASSIMILATE,
                    disposition=SemanticDisposition.COMPLETED_WITH_WRITES,
                    semantic_calls=0,
                    searches=0,
                    repairs=0,
                    goal_receipt=receipt,
                ),
            )
        gaps = PostgresGoalGapStore(borrowed, clock=clock)
        target = receipt.versions[0]
        gaps.enqueue(principal, target, str(run_id))
        return {
            "status": "consolidated",
            "survivor_goal_id": survivor_goal_id,
            "source_goal_id": source.goal_id,
            "replayed": False,
            "receipt": receipt.model_dump(mode="json"),
        }
