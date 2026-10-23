"""Prepare personal views from canonical core Goal relationships without changing them."""

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any, Protocol, cast
from uuid import uuid4

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.app.person_goal_material import PersonGoalMaterial
from fyralis.foundation import Clock, EvidenceId, ObjectId, PrincipalContext, SystemClock
from fyralis.semantic_loop import (
    GoalVersion,
    goal_digest,
)
from fyralis.semantic_loop.object_states import _access_scope_digest
from fyralis.semantic_loop.person_goals import (
    PERSON_GOALS_VERSION,
    PersonGoalCoverageReview,
    PersonGoalSession,
    PersonGoalUnderstanding,
)


class PersonGoalModel(Protocol):
    def prepare_person_goals(self, session: PersonGoalSession) -> dict[str, Any]: ...


class PersonGoalService:
    def __init__(
        self,
        connect: Callable[[], Connection[Any]],
        *,
        owner_object_ids: frozenset[ObjectId] = frozenset(),
        reader_authorizer: Callable[[PrincipalContext, GoalVersion], bool] | None = None,
        model: PersonGoalModel | None = None,
        authorizer: Callable[[PrincipalContext, ObjectId], bool] | None = None,
        person_object_id: ObjectId | None = None,
        clock: Clock | None = None,
    ) -> None:
        self._connect, self._owners = connect, owner_object_ids
        self._reader, self._model = reader_authorizer, model
        self._authorize = authorizer
        self._person = person_object_id
        self._clock = clock or SystemClock()

    @property
    def configured(self) -> bool:
        return bool(self._model and self._authorize and self._owners and self._person)

    def run_once(self, principal: PrincipalContext) -> dict[str, Any]:
        """Existing maintenance host owns invocation and physical inference budget."""
        if not self.configured or self._person is None:
            raise PermissionError("Personal Goal maintenance is not configured")
        person = self._person
        if self._authorize is None or not self._authorize(principal, person):
            raise PermissionError("Personal Goal maintenance is not authorized")
        with self._connect() as c, c.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT * FROM semantic_runs.person_goal_views WHERE tenant_id=%s AND "
                "scope_digest=%s AND person_id=%s ORDER BY created_at DESC,view_id DESC LIMIT 1",
                (str(principal.tenant_id), self._scope(principal), str(person)),
            )
            row = cur.fetchone()
        if row and row["status"] in {"running", "failed"}:
            return {
                "status": "attention_required",
                "view_id": row["view_id"],
                "reason": "An interrupted or failed command requires explicit correction.",
            }
        if row and row["status"] == "submitted":
            return self.prepare(principal, person, row["command_id"])
        saved = self.read(principal, person) if row else None
        if saved and saved["freshness"] == "current":
            return {"status": "idle", "view_id": saved["view_id"]}
        return self.prepare(principal, person, "maintenance:" + uuid4().hex)

    def _scope(self, principal: PrincipalContext) -> str:
        return goal_digest([_access_scope_digest(principal), sorted(self._owners, key=str)])

    def _allowed(self, principal: PrincipalContext, goal: GoalVersion) -> bool:
        return (
            goal.owner_object_id in self._owners
            and self._reader is not None
            and self._reader(principal, goal)
        )

    def _material(
        self,
        principal: PrincipalContext,
        person: ObjectId,
        saved: dict[str, Any] | None = None,
        connect: Callable[[], Connection[Any]] | None = None,
    ) -> PersonGoalMaterial:
        return PersonGoalMaterial(
            connect or self._connect,
            principal,
            person,
            authorizer=self._allowed,
            saved=saved,
            in_write_transaction=connect is not None,
        )

    def prepare(
        self, principal: PrincipalContext, person: ObjectId, command_id: str
    ) -> dict[str, Any]:
        if self._model is None or self._authorize is None or not self._authorize(principal, person):
            raise PermissionError("Personal Goal preparation requires separate inference authority")
        if not self._owners:
            raise PermissionError(
                "Personal Goal preparation requires an explicit readable owner scope"
            )
        with self._connect() as lock:
            lock.autocommit = True
            key = f"person-goals:{principal.tenant_id}:{self._scope(principal)}:{person}"
            acquired = lock.execute(
                "SELECT pg_try_advisory_lock(hashtextextended(%s,0))", (key,)
            ).fetchone()
            if not acquired or not acquired[0]:
                return {"status": "busy"}
            try:
                return self._prepare_locked(principal, person, command_id)
            finally:
                lock.execute("SELECT pg_advisory_unlock(hashtextextended(%s,0))", (key,))

    def _prepare_locked(
        self, principal: PrincipalContext, person: ObjectId, command_id: str
    ) -> dict[str, Any]:
        scope, tenant = self._scope(principal), str(principal.tenant_id)
        with self._connect() as c, c.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT * FROM semantic_runs.person_goal_views WHERE tenant_id=%s "
                "AND scope_digest=%s AND person_id=%s AND command_id=%s",
                (tenant, scope, str(person), command_id),
            )
            row = cur.fetchone()
        if row:
            if row["status"] == "submitted":
                return self._publish(principal, person, row)
            if row["status"] == "completed":
                self._material(principal, person, row["material"]).reauthorize_all(
                    strict_snapshot=False
                )
                return {"status": "completed", "view_id": row["view_id"], "replayed": True}
            raise ValueError("A failed or indeterminate command needs explicit new authorization")
        material = self._material(principal, person)
        with self._connect() as c:
            snapshot = c.execute("SELECT txid_current_snapshot()::text").fetchone()
            assert snapshot is not None
        material.prepare()
        material.data["change_snapshot"] = snapshot[0]
        view_id = "pgv_" + uuid4().hex
        with self._connect() as c:
            c.execute(
                "INSERT INTO semantic_runs.person_goal_views "
                "(tenant_id,scope_digest,person_id,view_id,command_id,status,material,created_at) "
                "VALUES (%s,%s,%s,%s,%s,'running',%s,%s)",
                (
                    tenant,
                    scope,
                    str(person),
                    view_id,
                    command_id,
                    Jsonb(material.data),
                    self._clock.now(),
                ),
            )
        try:
            material.reauthorize_all()
            session = material.session()
            assert self._model is not None
            result = self._model.prepare_person_goals(session)
            released = session.released_result().model_dump(mode="json")
            if result != released:
                raise ValueError("Only the independently reviewed native result can publish")
            assert session.review is not None
            material.data["person_goal_coverage_review"] = session.review.model_dump(mode="json")
            material.data["person_goal_review_feedback"] = session.feedback
            material.data["person_goal_contract"] = PERSON_GOALS_VERSION
            material.reauthorize_all()
            with self._connect() as c:
                c.execute(
                    "UPDATE semantic_runs.person_goal_views SET status='submitted',material=%s,"
                    "result=%s WHERE tenant_id=%s AND view_id=%s",
                    (Jsonb(material.data), Jsonb(result), tenant, view_id),
                )
        except BaseException as error:
            with self._connect() as c:
                c.execute(
                    "UPDATE semantic_runs.person_goal_views SET status='failed',failure=%s "
                    "WHERE tenant_id=%s AND view_id=%s",
                    (type(error).__name__, tenant, view_id),
                )
            raise
        row = {"view_id": view_id, "material": material.data, "result": result}
        return self._publish(principal, person, row)

    def _publish(
        self, principal: PrincipalContext, person: ObjectId, row: dict[str, Any]
    ) -> dict[str, Any]:
        review = PersonGoalCoverageReview.model_validate_json(
            json.dumps(row["material"]["person_goal_coverage_review"])
        )
        if not review.complete or review.missing_or_incorrect:
            raise ValueError("An incomplete source review cannot publish a personal view")
        result = PersonGoalUnderstanding.model_validate_json(json.dumps(row["result"]))
        with self._connect() as c, c.transaction():
            c.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                (f"goal-publication:{principal.tenant_id}",),
            )

            @contextmanager
            def borrowed() -> Iterator[Connection[Any]]:
                yield c

            material = self._material(principal, person, row["material"], cast(Any, borrowed))
            material.reauthorize_all()
            goals = {
                handle: GoalVersion.model_validate_json(json.dumps(g))
                for handle, g in material.data["goals"].items()
            }
            source_ids = {
                h: EvidenceId(s["evidence_id"]) for h, s in material.data["sources"].items()
            }
            xid = c.execute("SELECT txid_current()::text").fetchone()
            assert xid is not None
            cards = []
            for rank, card in enumerate(result.cards, 1):
                goal = goals[card.goal]
                if person not in {
                    goal.owner_object_id,
                    *goal.grounded_object_ids,
                    *goal.contextual_object_ids,
                }:
                    raise ValueError(
                        "Core Goal participation is missing; "
                        "reprocess the source through core assimilation"
                    )
                value = card.model_dump(mode="json")
                for field in (
                    "relationship_support",
                    "priority_support",
                    "status_support",
                    "next_support",
                ):
                    value[field] = [
                        {
                            "evidence_id": str(source_ids[citation["source"]]),
                            "quote": citation["quote"],
                            "source_locator": material.data["sources"][citation["source"]][
                                "source_locator"
                            ],
                            "source_updated_at": material.data["sources"][citation["source"]].get(
                                "source_updated_at"
                            ),
                            "source_created_at": material.data["sources"][citation["source"]].get(
                                "source_created_at"
                            ),
                        }
                        for citation in value[field]
                    ]
                cards.append(
                    value
                    | {
                        "goal_id": goal.goal_id,
                        "goal_version_id": goal.version_id,
                        "person_id": str(person),
                        "rank": rank,
                        "standing": goal.standing,
                    }
                )
            record = {
                "person_id": str(person),
                "person_name": material.data["objects"][material.person_handle]["name"],
                "view_id": row["view_id"],
                "cards": cards,
                "coverage": result.coverage,
                "unresolved_goal_count": sum(
                    len(d.goals) for d in result.dispositions if d.disposition == "unresolved"
                ),
                "reviewed_goal_count": len(goals),
                "prepared_at": self._clock.now().isoformat(),
                "contract": material.data["person_goal_contract"],
                "change_snapshot": material.data["change_snapshot"],
                "publication_xid": xid[0],
            }
            c.execute(
                "UPDATE semantic_runs.person_goal_views SET status='completed',record=%s,"
                "completed_at=%s WHERE tenant_id=%s AND view_id=%s",
                (Jsonb(record), self._clock.now(), str(principal.tenant_id), row["view_id"]),
            )
        return {"status": "completed", "view_id": row["view_id"], "canonical_goal_writes": 0}

    def read(self, principal: PrincipalContext, person: ObjectId) -> dict[str, Any] | None:
        with self._connect() as c, c.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT * FROM semantic_runs.person_goal_views WHERE tenant_id=%s AND "
                "scope_digest=%s AND person_id=%s AND status='completed' "
                "ORDER BY completed_at DESC,view_id DESC LIMIT 1",
                (str(principal.tenant_id), self._scope(principal), str(person)),
            )
            row = cur.fetchone()
        if row is None:
            return None
        material = self._material(principal, person, row["material"])
        material.reauthorize_all(strict_snapshot=False)
        with self._connect() as c:
            changed = c.execute(
                "SELECT EXISTS(SELECT 1 FROM semantic_runs.goal_gap_changes WHERE tenant_id=%s "
                "AND producer_xid<>%s::bigint AND NOT txid_visible_in_snapshot(producer_xid,"
                "%s::txid_snapshot))",
                (
                    str(principal.tenant_id),
                    row["record"]["publication_xid"],
                    row["record"]["change_snapshot"],
                ),
            ).fetchone()
            assert changed is not None
        return dict(row["record"]) | {"freshness": "stale" if changed[0] else "current"}
