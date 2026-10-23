"""Bounded outcome work over existing receipts, source fences and Goal review dates."""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import TYPE_CHECKING, Any

from psycopg.rows import dict_row

from fyralis.answering import (
    GoalNextConflict,
    GoalOutcomeConflict,
    GoalOutcomeDenied,
    GoalOutcomeEvaluateRequest,
    ReleasedQuestionAnswer,
    gap_principal_digest,
)
from fyralis.app.goal_next_acceptance import next_change_ids
from fyralis.foundation import FyralisError, PrincipalContext
from fyralis.semantic_loop import goal_digest

_PAGE_SIZE = 128

if TYPE_CHECKING:
    from fyralis.app.goal_outcomes import GoalOutcomeService


def maintain_outcomes(
    service: GoalOutcomeService,
    principal: PrincipalContext,
    *,
    limit: int,
    goal_ids: tuple[str, ...],
) -> tuple[int, int]:
    if not 0 <= limit <= 16:
        raise ValueError("Outcome maintenance limit must be between 0 and 16")
    if not limit or service._authorizer is None:
        return 0, 0
    processed = failed = 0
    # Exact pending commands and completed semantic journals already own their dispatch identity.
    # Failed/indeterminate provider work is deliberately absent from the recovery selection.
    recovery = _pages(
        service,
        """SELECT a.*,e.goal_id,a.created_at AS scan_at,a.assessment_id AS scan_id
           FROM semantic_runs.goal_outcome_assessments a
           JOIN semantic_runs.goal_expectations e USING (tenant_id,expectation_id)
           WHERE a.tenant_id=%s AND a.principal_id=%s
             AND (cardinality(%s::text[])=0 OR e.goal_id=ANY(%s))
             AND (a.status='pending' OR (a.status='completed' AND a.followup='pending')
                  OR (a.status IN ('running','failed') AND EXISTS (
                    SELECT 1 FROM semantic_runs.runs r WHERE r.tenant_id=a.tenant_id
                      AND r.semantic_run_id=a.assessment_id AND r.status='completed'
                      AND r.terminal_outcome->>'disposition'='answered'
                      AND jsonb_typeof(r.terminal_outcome->'answer')='object')))
             AND (%s::timestamptz IS NULL OR (a.created_at,a.assessment_id)>(%s,%s))
           ORDER BY a.created_at,a.assessment_id LIMIT %s""",
        (str(principal.tenant_id), str(principal.principal_id), list(goal_ids), list(goal_ids)),
    )
    recovered = set()
    for row in recovery:
        try:
            goal = service._gaps.get(principal, row["goal_id"]).goal
            if not service._authorizer(principal, goal):
                continue
            if row["status"] == "completed":
                service._follow_up(principal, row["goal_id"], row["assessment_id"])
            else:
                frozen = service._store.frozen(row)
                run = service.evaluate(
                    principal, row["goal_id"], row["expectation_id"], frozen.command
                )
                failed += run.status in {"failed", "indeterminate"}
        except (GoalOutcomeDenied, GoalOutcomeConflict, PermissionError):
            continue
        except Exception:
            failed += 1
        recovered.add(row["expectation_id"])
        processed += 1
        if failed or processed >= limit:
            return processed, failed

    candidates = _pages(
        service,
        """SELECT e.*,v.next_due_at,a.assessment_id AS attempt_id,
                  e.created_at AS scan_at,e.expectation_id AS scan_id
           FROM semantic_runs.goal_expectations e
           JOIN semantic_runs.goal_entries g ON g.tenant_id=e.tenant_id AND g.goal_id=e.goal_id
           JOIN semantic_runs.goal_versions current_goal
             ON current_goal.tenant_id=g.tenant_id AND current_goal.goal_id=g.goal_id
             AND current_goal.version=g.current_version
           LEFT JOIN semantic_runs.goal_gap_views v ON v.tenant_id=g.tenant_id
             AND v.goal_id=g.goal_id AND v.goal_version_id=current_goal.version_id
             AND v.principal_digest=%s
           LEFT JOIN LATERAL (
             SELECT assessment_id FROM semantic_runs.goal_outcome_assessments a
             WHERE a.tenant_id=e.tenant_id AND a.principal_id=e.principal_id
               AND a.expectation_id=e.expectation_id
             ORDER BY a.created_at DESC,a.assessment_id DESC LIMIT 1
           ) a ON true
           WHERE e.tenant_id=%s AND e.principal_id=%s
             AND current_goal.record->>'status'='active'
             AND (cardinality(%s::text[])=0 OR e.goal_id=ANY(%s))
             AND (%s::timestamptz IS NULL OR (e.created_at,e.expectation_id)>(%s,%s))
           ORDER BY e.created_at,e.expectation_id LIMIT %s""",
        (
            gap_principal_digest(principal),
            str(principal.tenant_id),
            str(principal.principal_id),
            list(goal_ids),
            list(goal_ids),
        ),
    )
    for row in candidates:
        if row["expectation_id"] in recovered:
            continue
        try:
            command = _command(service, principal, row)
            if command is None:
                continue
            run = service.evaluate(principal, row["goal_id"], row["expectation_id"], command)
            failed += run.status in {"failed", "indeterminate"}
        except _OutcomeNeedsAttention:
            return processed, failed + 1
        except (GoalOutcomeDenied, GoalOutcomeConflict, GoalNextConflict, PermissionError):
            # No authority, changing inputs, or an existing bounded scan cannot authorize spending.
            continue
        except FyralisError:
            failed += 1
        except Exception:
            # The normal service retains exact failure/journal receipts for inspectable recovery.
            failed += 1
        processed += 1
        if failed or processed >= limit:
            break
    return processed, failed


class _OutcomeNeedsAttention(Exception):
    """An exact saved attempt blocks later spending until explicit correction."""


def _pages(
    service: GoalOutcomeService, query: str, parameters: tuple[Any, ...]
) -> Iterator[dict[str, Any]]:
    """Page metadata without truncating eligibility behind idle/denied earlier records.

    Native authorization and input-change checks remain the spending authority. Total scan work
    follows the scoped expectation count; model attempts retain the explicit per-poll limit.
    """
    after_at = after_id = None
    while True:
        with service._connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            rows = cur.execute(
                query, (*parameters, after_at, after_at, after_id, _PAGE_SIZE)
            ).fetchall()
        yield from rows
        if len(rows) < _PAGE_SIZE:
            return
        after_at, after_id = rows[-1]["scan_at"], rows[-1]["scan_id"]


def _command(
    service: GoalOutcomeService, principal: PrincipalContext, row: dict[str, Any]
) -> GoalOutcomeEvaluateRequest | None:
    goal = service._gaps.get(principal, row["goal_id"]).goal
    assert service._authorizer is not None
    if not service._authorizer(principal, goal):
        return None
    _, baseline = service._load(principal, row["goal_id"], row["expectation_id"])
    attempt = service._store.assessment(principal, row["attempt_id"]) if row["attempt_id"] else None
    check = baseline
    if attempt is not None:
        if (
            attempt["status"] in {"pending", "running"}
            or attempt["failure_code"] == "provider_call_indeterminate"
        ):
            raise _OutcomeNeedsAttention
        frozen = service._store.frozen(attempt)
        check = baseline.model_copy(
            update={
                "frozen": baseline.frozen.model_copy(
                    update={"change_snapshot": frozen.change_snapshot}
                ),
                **(
                    {
                        "released": ReleasedQuestionAnswer.model_validate_json(
                            json.dumps(attempt["released"])
                        )
                    }
                    if attempt["released"] is not None
                    else {}
                ),
            }
        )
    with service._connect() as conn:
        changes = next_change_ids(
            conn, principal, check, capability_reader=service._answering.capability_reader
        )
        # Wait for the report's ordinary identity/assimilation handoff before judging its absence.
        pending = conn.execute(
            "SELECT 1 FROM evidence.items i "
            "JOIN evidence.route_outbox r USING (tenant_id,evidence_id) "
            "WHERE i.tenant_id=%s AND i.source_instance_id='fyralis:human-goal-outcomes:v1' "
            "AND i.attributes @> %s::jsonb AND i.access_compartments <@ %s::text[] "
            "AND r.status<>'published' LIMIT 1",
            (
                str(principal.tenant_id),
                json.dumps([["expectation_id", row["expectation_id"]]]),
                sorted(principal.compartments),
            ),
        ).fetchone()
    if pending:
        return None
    if attempt is not None and attempt["status"] == "failed" and not changes:
        raise _OutcomeNeedsAttention
    due = row["next_due_at"]
    if attempt is not None and attempt["status"] == "completed":
        evaluated_snapshot = service._store.frozen(attempt).question.snapshot
        if due and evaluated_snapshot and due <= evaluated_snapshot.frozen_at:
            due = None  # A successful explicit or automatic evaluation already covered this date.
    timer = (
        due.isoformat() if row["status"] == "open" and due and due <= service._clock.now() else None
    )
    if not changes and timer is None:
        return None
    command = GoalOutcomeEvaluateRequest(
        command_id="automatic-outcome:"
        + goal_digest([row["expectation_id"], "review_at", timer, "changes", list(changes)])[:40],
        expected_assessment_id=row["latest_assessment_id"],
    )
    # A consumed due timer or unchanged failed attempt cannot create a fresh retry identity.
    run_id = (
        "goal-outcome:"
        + goal_digest([str(principal.tenant_id), str(principal.principal_id), command.command_id])[
            :32
        ]
    )
    existing = service._store.assessment(principal, run_id)
    if existing is not None and existing["status"] in {"failed", "running", "pending"}:
        raise _OutcomeNeedsAttention
    return None if existing is not None else command
