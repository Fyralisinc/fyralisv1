"""Durable, scoped Goal maintenance feeding the existing Gap assessment worker."""

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import timedelta
from typing import Any, cast
from uuid import uuid4

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.answering import GapWatch, PostgresGoalGapStore, gap_principal_digest
from fyralis.app.goal_review_material import GoalReviewMaterial
from fyralis.foundation import Clock, PrincipalContext, RunId, SystemClock
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import (
    GoalReviewModel,
    GoalReviewOutput,
    GoalReviewSession,
    GoalVersion,
    PostgresGoalStore,
    goal_digest,
)

GoalReviewAuthorizer = Callable[[PrincipalContext, GoalVersion], bool]


class GoalReviewService:
    def __init__(
        self,
        connect: Callable[[], Connection[Any]],
        *,
        model: GoalReviewModel | None = None,
        authorizer: GoalReviewAuthorizer | None = None,
        consolidation_authorizer: GoalReviewAuthorizer | None = None,
        clock: Clock | None = None,
    ) -> None:
        self._connect, self._model = connect, model
        self._authorize = authorizer
        self._consolidation_authorizer = consolidation_authorizer
        self._clock = clock or SystemClock()

    @property
    def configured(self) -> bool:
        return self._model is not None and self._authorize is not None

    def _allowed(self, principal: PrincipalContext, goal: GoalVersion) -> bool:
        return self._authorize is not None and self._authorize(principal, goal)

    def _material(
        self,
        principal: PrincipalContext,
        saved: dict[str, Any] | None = None,
        connect: Callable[[], Connection[Any]] | None = None,
    ) -> GoalReviewMaterial:
        return GoalReviewMaterial(
            connect or self._connect,
            principal,
            authorizer=self._allowed,
            saved=saved,
            in_write_transaction=connect is not None,
        )

    @contextmanager
    def _lock(self, principal: PrincipalContext) -> Iterator[bool]:
        key = f"goal-review:{principal.tenant_id}:{gap_principal_digest(principal)}"
        with self._connect() as c:
            c.autocommit = True
            row = c.execute(
                "SELECT pg_try_advisory_lock(hashtextextended(%s,0))", (key,)
            ).fetchone()
            assert row is not None
            acquired = bool(row[0])
            try:
                yield acquired
            finally:
                if acquired:
                    c.execute("SELECT pg_advisory_unlock(hashtextextended(%s,0))", (key,))

    def run_once(self, principal: PrincipalContext) -> dict[str, Any]:
        """One bounded pass per poll; rotating daily sweeps also catch late commits/old misses."""
        if not self.configured:
            return {"status": "not_configured"}
        with self._lock(principal) as acquired:
            if not acquired:
                return {"status": "busy"}
            tenant, scope, now = (
                str(principal.tenant_id),
                gap_principal_digest(principal),
                self._clock.now(),
            )
            with self._connect() as c, c.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    "INSERT INTO semantic_runs.goal_review_scopes "
                    "(tenant_id,principal_digest,next_due_at) VALUES (%s,%s,%s) ON "
                    "CONFLICT DO NOTHING",
                    (tenant, scope, now),
                )
                cur.execute(
                    "SELECT * FROM semantic_runs.goal_review_scopes WHERE "
                    "tenant_id=%s AND principal_digest=%s",
                    (tenant, scope),
                )
                state = cur.fetchone()
                assert state is not None
                # This is a wakeup hint, never a completeness or commit-order cursor.
                cur.execute(
                    "SELECT COALESCE(max(evidence_sequence),0) AS n FROM "
                    "evidence.items WHERE tenant_id=%s",
                    (tenant,),
                )
                evidence_row = cur.fetchone()
                assert evidence_row is not None
                sequence = evidence_row["n"]
                pending = state["pending_review_id"]
                if pending:
                    cur.execute(
                        "SELECT command_id,status,material,failure FROM semantic_runs.goal_reviews "
                        "WHERE tenant_id=%s AND review_id=%s",
                        (tenant, pending),
                    )
                    prior = cur.fetchone()
                    if prior is not None and prior["status"] in {"running", "failed"}:
                        self._material(principal, prior["material"]).authorize(current=False)
                        return {
                            "status": "needs_attention",
                            "review_id": pending,
                            "failure": prior["failure"],
                            "diagnostics": prior["material"].get("review_diagnostics"),
                        }
                    command = prior["command_id"] if prior else "automatic:" + uuid4().hex
                elif now < state["next_due_at"] and sequence <= state["evidence_sequence"]:
                    return {"status": "not_due"}
                else:
                    command = "automatic:" + uuid4().hex
            result = self._review(principal, command, state["after_goal_id"])
            if self._consolidation_authorizer is not None:
                result["consolidations"] = self._consolidate_nominations(
                    principal, result["review_id"]
                )
                with self._connect() as c:
                    c.execute(
                        "UPDATE semantic_runs.goal_review_scopes SET pending_review_id=NULL "
                        "WHERE tenant_id=%s AND principal_digest=%s AND pending_review_id=%s",
                        (tenant, scope, result["review_id"]),
                    )
            return result

    def _consolidate_nominations(
        self, principal: PrincipalContext, review_id: str
    ) -> list[dict[str, Any]]:
        from itertools import combinations

        saved = self._row(principal, review_id=review_id)
        assert saved is not None and self._consolidation_authorizer is not None
        candidates = saved["material"]["goals"]
        pairs = {f"P{i}": pair for i, pair in enumerate(combinations(candidates, 2), 1)}
        results: list[dict[str, Any]] = []
        for decision in saved["result"]["pairs"]:
            if decision["verdict"] != "duplicate":
                continue
            goals = [
                GoalVersion.model_validate_json(json.dumps(candidates[h]))
                for h in pairs[decision["pair"]]
            ]
            if not all(self._consolidation_authorizer(principal, g) for g in goals):
                continue
            survivor = min(goals, key=lambda g: (g.created_at, g.goal_id))
            try:
                results.append(
                    self.consolidate(principal, review_id, decision["pair"], survivor.goal_id)
                )
            except (ValueError, PermissionError) as error:
                results.append(
                    {"status": "requires_review", "pair": decision["pair"], "error": str(error)}
                )
        if any(r["status"] == "consolidated" for r in results):
            with self._connect() as c:
                c.execute(
                    "UPDATE semantic_runs.goal_review_scopes SET next_due_at=%s WHERE "
                    "tenant_id=%s AND principal_digest=%s",
                    (self._clock.now(), str(principal.tenant_id), gap_principal_digest(principal)),
                )
        return results

    def review(self, principal: PrincipalContext, command_id: str) -> dict[str, Any]:
        if not command_id.strip() or len(command_id) > 200:
            raise ValueError("Review command ID must be nonempty and at most 200 characters")
        if not self.configured:
            raise PermissionError("Goal review model and authority are required")
        with self._lock(principal) as acquired:
            if not acquired:
                return {"status": "busy"}
            return self._review(principal, command_id, "")

    def _row(
        self,
        principal: PrincipalContext,
        *,
        command_id: str | None = None,
        review_id: str | None = None,
    ) -> dict[str, Any] | None:
        with self._connect() as c, c.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT * FROM semantic_runs.goal_reviews WHERE tenant_id=%s AND "
                "principal_digest=%s "
                "AND ((%s::text IS NOT NULL AND command_id=%s) OR (%s::text IS NOT "
                "NULL AND review_id=%s))",
                (
                    str(principal.tenant_id),
                    gap_principal_digest(principal),
                    command_id,
                    command_id,
                    review_id,
                    review_id,
                ),
            )
            return cur.fetchone()

    def _review(self, principal: PrincipalContext, command_id: str, after: str) -> dict[str, Any]:
        saved = self._row(principal, command_id=command_id)
        if saved is not None:
            if saved["status"] == "completed":
                self._material(principal, saved["material"]).authorize(current=False)
                return {
                    "status": "completed",
                    "review_id": saved["review_id"],
                    "replayed": True,
                    "result": saved["result"],
                }
            if saved["result"] is None:
                raise ValueError(
                    "Interrupted review has no acknowledged result; use a new "
                    "explicit command within an authorized budget"
                )
            return self._publish(principal, saved)
        material = self._material(principal)
        material.prepare(after)
        review_id = (
            "gr_"
            + goal_digest([str(principal.tenant_id), gap_principal_digest(principal), command_id])[
                :32
            ]
        )
        now = self._clock.now()
        with self._connect() as c:
            c.execute(
                "INSERT INTO semantic_runs.goal_review_scopes "
                "(tenant_id,principal_digest,next_due_at) "
                "VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                (str(principal.tenant_id), gap_principal_digest(principal), now),
            )
            c.execute(
                "INSERT INTO semantic_runs.goal_reviews "
                "(tenant_id,principal_digest,review_id,command_id,status,material,created_at) "
                "VALUES (%s,%s,%s,%s,'running',%s,%s)",
                (
                    str(principal.tenant_id),
                    gap_principal_digest(principal),
                    review_id,
                    command_id,
                    Jsonb(material.data),
                    now,
                ),
            )
            c.execute(
                "UPDATE semantic_runs.goal_review_scopes SET pending_review_id=%s "
                "WHERE tenant_id=%s AND principal_digest=%s",
                (review_id, str(principal.tenant_id), gap_principal_digest(principal)),
            )

        def acknowledge(result: GoalReviewOutput) -> None:
            material.authorize()
            with self._connect() as c:
                changed = c.execute(
                    "UPDATE semantic_runs.goal_reviews SET "
                    "status='submitted',material=%s,result=%s "
                    "WHERE tenant_id=%s AND review_id=%s AND status='running'",
                    (
                        Jsonb(material.data),
                        Jsonb(result.model_dump(mode="json")),
                        str(principal.tenant_id),
                        review_id,
                    ),
                ).rowcount
                if changed != 1:
                    raise ValueError("Review acknowledgment changed")

        session = GoalReviewSession(
            material.packet(),
            search=material.search,
            read=material.read,
            authorize=material.authorize,
            acknowledge=acknowledge,
        )
        try:
            if material.data["goals"]:
                assert self._model is not None
                self._model.review_goals(session)
                session.completed_result()
            else:
                acknowledge(GoalReviewOutput(pairs=(), connections=()))
        except Exception as error:
            material.data["review_diagnostics"] = session.diagnostics()
            with self._connect() as c:
                c.execute(
                    "UPDATE semantic_runs.goal_reviews SET status=CASE WHEN result IS "
                    "NULL THEN 'failed' ELSE status END, "
                    "material=CASE WHEN result IS NULL THEN %s ELSE material END, "
                    "failure=%s WHERE tenant_id=%s AND review_id=%s",
                    (
                        Jsonb(material.data),
                        json.dumps({"type": type(error).__name__, "message": str(error)[:4000]}),
                        str(principal.tenant_id),
                        review_id,
                    ),
                )
            raise
        saved = self._row(principal, review_id=review_id)
        assert saved is not None
        return self._publish(principal, saved)

    def _publish(self, principal: PrincipalContext, saved: dict[str, Any]) -> dict[str, Any]:
        result = GoalReviewOutput.model_validate_json(json.dumps(saved["result"]))
        tenant, scope = str(principal.tenant_id), gap_principal_digest(principal)
        with self._connect() as c, c.transaction():
            # Same Goal publication fence as ordinary assimilation and consolidation.
            c.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                (f"goal-publication:{tenant}",),
            )

            @contextmanager
            def borrowed() -> Iterator[Connection[Any]]:
                yield c

            # Repositories consume a context-managed factory; borrow without committing it.
            material = self._material(principal, saved["material"], cast(Any, borrowed))
            material.authorize()
            gaps = PostgresGoalGapStore(borrowed, clock=self._clock)
            changed_goals: set[str] = set()
            for link in result.connections:
                raw_goal = material.data["goals"][link.goal]
                goal = GoalVersion.model_validate_json(json.dumps(raw_goal))
                state_objects = [
                    material.data["state_entries"][h]["object"] for h in link.state_entries
                ]
                record = {
                    "goal_id": goal.goal_id,
                    "goal_version_id": goal.version_id,
                    "object_ids": sorted(
                        {
                            material.data["objects"][h]["object_id"]
                            for h in (*link.objects, *state_objects)
                        }
                    ),
                    "state_entry_version_ids": [
                        material.data["state_entries"][h]["entry_version_id"]
                        for h in link.state_entries
                    ],
                    "relation": link.relation,
                    "reason": link.reason,
                    "evidence_ids": sorted(
                        {material.data["sources"][s.source]["evidence_id"] for s in link.support}
                    ),
                    "citations": [
                        {
                            "evidence_id": material.data["sources"][s.source]["evidence_id"],
                            "quote": s.quote,
                        }
                        for s in link.support
                    ],
                }
                # Equal wording with different authorized inputs is a new derivation. Otherwise
                # a revoked old input would hide a freshly supported connection forever.
                input_identity = {
                    "goals": sorted(g["version_id"] for g in material.data["goals"].values()),
                    "evidence": material.data["input_evidence_ids"],
                    "objects": sorted(o["object_id"] for o in material.data["objects"].values()),
                    "states": sorted(
                        s["entry_version_id"] for s in material.data["state_entries"].values()
                    ),
                }
                connection_id = "gc_" + goal_digest([record, input_identity])[:32]
                inserted = c.execute(
                    "INSERT INTO semantic_runs.goal_connections VALUES "
                    "(%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                    (
                        tenant,
                        scope,
                        connection_id,
                        goal.goal_id,
                        goal.version_id,
                        saved["review_id"],
                        Jsonb(record),
                        self._clock.now(),
                    ),
                ).rowcount
                view = gaps.ensure_view(principal, goal)
                watches = (
                    *[GapWatch(kind="object", key=key) for key in record["object_ids"]],
                    *[GapWatch(kind="evidence", key=key) for key in record["evidence_ids"]],
                    *[
                        GapWatch(kind="state_entry", key=key)
                        for key in record["state_entry_version_ids"]
                    ],
                )
                gaps.add_watches(principal, view.view_id, watches)
                if inserted:
                    gaps.invalidate(principal, view_ids=(view.view_id,))
                    gaps.enqueue(
                        principal, goal, "goal-review:" + saved["review_id"] + ":" + goal.goal_id
                    )
                    changed_goals.add(goal.goal_id)
            c.execute(
                "UPDATE semantic_runs.goal_reviews SET "
                "status='completed',completed_at=%s WHERE tenant_id=%s AND "
                "review_id=%s",
                (self._clock.now(), tenant, saved["review_id"]),
            )
            # Continue a bounded sweep on the next worker poll; wait a day once it wraps.
            due = self._clock.now() + (
                timedelta(0) if material.data["has_more"] else timedelta(days=1)
            )
            c.execute(
                "UPDATE semantic_runs.goal_review_scopes SET "
                "after_goal_id=%s,evidence_sequence=%s,next_due_at=%s,pending_review_id=%s "
                "WHERE tenant_id=%s AND principal_digest=%s",
                (
                    material.data["after_goal_id"],
                    material.snapshot.evidence_cutoff_sequence,
                    due,
                    saved["review_id"]
                    if saved["command_id"].startswith("automatic:")
                    and self._consolidation_authorizer is not None
                    else None,
                    tenant,
                    scope,
                ),
            )
        return {
            "status": "completed",
            "review_id": saved["review_id"],
            "replayed": False,
            "changed_goals": sorted(changed_goals),
            "result": saved["result"],
        }

    def connections(self, principal: PrincipalContext, goal_id: str) -> tuple[dict[str, Any], ...]:
        snapshot = PostgresRetrieval(self._connect).freeze_snapshot(
            principal.tenant_id, principal, RunId("goal-connection-read")
        )
        family = PostgresGoalStore(self._connect).consolidation_family(
            principal.tenant_id, principal, snapshot, goal_id
        )
        with self._connect() as c, c.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT c.*,r.material FROM semantic_runs.goal_connections c "
                "JOIN semantic_runs.goal_reviews r USING (tenant_id,review_id) "
                "WHERE c.tenant_id=%s AND c.principal_digest=%s AND c.goal_id=ANY(%s) "
                "ORDER BY c.created_at DESC,c.connection_id LIMIT 32",
                (str(principal.tenant_id), gap_principal_digest(principal), list(family)),
            )
            rows = cur.fetchall()
        result = []
        authorized: dict[str, bool] = {}
        for row in rows:
            material = self._material(principal, row["material"])
            if row["review_id"] not in authorized:
                try:
                    material.authorize(current=False)
                    authorized[row["review_id"]] = True
                except (PermissionError, ValueError):
                    authorized[row["review_id"]] = False
            if not authorized[row["review_id"]]:
                continue
            result.append(
                row["record"]
                | {
                    "connection_id": row["connection_id"],
                    "review_id": row["review_id"],
                    "recorded_at": row["created_at"].isoformat(),
                    "input_evidence_ids": material.data["input_evidence_ids"],
                    "input_object_ids": [o["object_id"] for o in material.data["objects"].values()],
                }
            )
        return tuple(result)

    def consolidate(
        self, principal: PrincipalContext, review_id: str, pair: str, survivor_goal_id: str
    ) -> dict[str, Any]:
        from fyralis.app.goal_consolidation import consolidate_goals

        saved = self._row(principal, review_id=review_id)
        if saved is None or saved["status"] != "completed":
            raise ValueError("Consolidation requires a completed accessible review")
        material = self._material(principal, saved["material"])
        material.authorize(current=False)
        return consolidate_goals(
            self._connect,
            principal,
            saved,
            pair,
            survivor_goal_id,
            authorizer=self._consolidation_authorizer,
            review_authorizer=self._allowed,
            clock=self._clock,
        )
