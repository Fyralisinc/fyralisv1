"""Authorized bounded Goal/State/original-source material shared by review and replay."""

import json
import re
from collections.abc import Callable
from typing import Any

from psycopg import Connection

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import EvidenceId, ObjectId, PrincipalContext, RunId
from fyralis.objects import IdentityReviewReader, ObjectRegistry
from fyralis.retrieval import PostgresRetrieval, RetrievalSnapshot
from fyralis.semantic_loop import GoalVersion, PostgresGoalStore, PostgresObjectLocalStateStore


class GoalReviewMaterial:
    def __init__(
        self,
        connect: Callable[[], Connection[Any]],
        principal: PrincipalContext,
        *,
        authorizer: Callable[[PrincipalContext, GoalVersion], bool],
        saved: dict[str, Any] | None = None,
        in_write_transaction: bool = False,
    ) -> None:
        self.connect, self.principal, self.authorizer = connect, principal, authorizer
        self.evidence = EvidenceLedger(connect)
        self.objects = ObjectRegistry(connect, self.evidence)
        self.goals = PostgresGoalStore(connect)
        self.states = PostgresObjectLocalStateStore(
            connect, in_write_transaction=lambda: in_write_transaction
        )
        self.retrieval = PostgresRetrieval(
            connect, in_write_transaction=lambda: in_write_transaction
        )
        self.data = saved or {
            "snapshot": self.retrieval.freeze_snapshot(
                principal.tenant_id, principal, RunId("goal-review")
            ).model_dump(mode="json"),
            "goals": {},
            "objects": {},
            "sources": {},
            "state_entries": {},
            "input_evidence_ids": [],
            "after_goal_id": "",
            "has_more": False,
        }
        self.snapshot = RetrievalSnapshot.model_validate_json(json.dumps(self.data["snapshot"]))

    def prepare(self, after_goal_id: str = "") -> None:
        tenant = self.principal.tenant_id
        # Rotate exact IDs, including inaccessible prefixes. Scouting does not replace fairness.
        with self.connect() as c:
            ids = [
                r[0]
                for r in c.execute(
                    "SELECT e.goal_id FROM semantic_runs.goal_entries e "
                    "JOIN semantic_runs.goal_versions v ON v.tenant_id=e.tenant_id "
                    "AND v.goal_id=e.goal_id AND v.version=e.current_version "
                    "WHERE e.tenant_id=%s AND e.goal_id>%s AND v.record->>'status'='active' "
                    "ORDER BY e.goal_id LIMIT 128",
                    (str(tenant), after_goal_id),
                ).fetchall()
            ]
        anchors: list[GoalVersion] = []
        cursor = after_goal_id
        for start in range(0, len(ids), 32):
            visible = {
                g.goal_id: g
                for g in self.goals.load(
                    tenant,
                    self.principal,
                    self.snapshot,
                    goal_ids=tuple(ids[start : start + 32]),
                    limit=32,
                ).goals
            }
            for goal_id in ids[start : start + 32]:
                cursor = goal_id
                goal = visible.get(goal_id)
                if goal is not None and self.authorizer(self.principal, goal):
                    anchors.append(goal)
                if len(anchors) == 2:
                    break
            if len(anchors) == 2:
                break
        self.data["has_more"] = bool(ids and (cursor != ids[-1] or len(ids) == 128))
        self.data["after_goal_id"] = cursor if self.data["has_more"] else ""
        selected = {g.goal_id: g for g in anchors}
        for anchor in anchors:
            query = self.keywords(anchor.desired_state)
            with self.connect() as c:
                neighbors = [
                    r[0]
                    for r in c.execute(
                        "SELECT e.goal_id FROM semantic_runs.goal_entries e "
                        "JOIN semantic_runs.goal_versions v ON v.tenant_id=e.tenant_id "
                        "AND v.goal_id=e.goal_id AND v.version=e.current_version "
                        "WHERE e.tenant_id=%s AND v.record->>'status'='active' "
                        "ORDER BY ts_rank(to_tsvector('simple',v.record->>'desired_state'), "
                        "websearch_to_tsquery('simple',%s)) DESC, "
                        "(e.owner_object_id=%s) DESC,e.goal_id LIMIT 128",
                        (str(tenant), query, str(anchor.owner_object_id)),
                    ).fetchall()
                ]
            for start in range(0, len(neighbors), 32):
                visible = {
                    g.goal_id: g
                    for g in self.goals.load(
                        tenant,
                        self.principal,
                        self.snapshot,
                        goal_ids=tuple(neighbors[start : start + 32]),
                        limit=32,
                    ).goals
                }
                for goal_id in neighbors[start : start + 32]:
                    if len(selected) >= 8:
                        break
                    g = visible.get(goal_id)
                    if g is not None and self.authorizer(self.principal, g):
                        selected.setdefault(g.goal_id, g)
                    if len(selected) >= 8:
                        break
                if len(selected) >= 8:
                    break
        for g in selected.values():
            self.data["goals"][f"G{len(self.data['goals']) + 1}"] = g.model_dump(mode="json")
            for oid in (g.owner_object_id, *g.grounded_object_ids, *g.contextual_object_ids):
                self._object(oid)
            self._inputs(g.supporting_evidence_ids)
            for eid in g.supporting_evidence_ids[:2]:
                self._source(eid)
        for handle in list(self.data["goals"])[:2]:
            self.search(handle, self.keywords(self.data["goals"][handle]["desired_state"]))

    @staticmethod
    def keywords(text: str) -> str:
        stop = {"the", "and", "with", "for", "that", "will", "have", "from", "this", "into"}
        tokens = list(
            dict.fromkeys(
                t.lower() for t in re.findall(r"\w+", text) if len(t) > 2 and t.lower() not in stop
            )
        )[:6]
        return " OR ".join('"' + t + '"' for t in tokens) or '"goal"'

    def _inputs(self, ids: tuple[EvidenceId, ...]) -> None:
        self.data["input_evidence_ids"] = sorted(set(self.data["input_evidence_ids"]) | set(ids))

    def _object(self, oid: ObjectId) -> str:
        for handle, obj in self.data["objects"].items():
            if obj["object_id"] == str(oid):
                return str(handle)
        obj = self.objects.get(self.principal.tenant_id, oid, self.principal)
        if obj is None:
            raise PermissionError("Goal review Object is inaccessible")
        handle = f"O{len(self.data['objects']) + 1}"
        self.data["objects"][handle] = {
            "object_id": str(oid),
            "name": obj.canonical_name,
            "kind": obj.kind.value,
        }
        return handle

    def _source(self, eid: EvidenceId) -> str:
        for handle, source in self.data["sources"].items():
            if source["evidence_id"] == str(eid):
                return str(handle)
        source = self.evidence.get(self.principal.tenant_id, eid, self.principal)
        if source is None or source.evidence_sequence > self.snapshot.evidence_cutoff_sequence:
            raise PermissionError("Source is inaccessible or newer than the review snapshot")
        handle = f"E{len(self.data['sources']) + 1}"
        self.data["sources"][handle] = {
            "evidence_id": str(eid),
            "text": source.candidate.content[:1200],
            "total_characters": len(source.candidate.content),
            "source_locator": source.candidate.source_locator,
            "source_created_at": (
                source.candidate.source_created_at.isoformat()
                if source.candidate.source_created_at
                else None
            ),
            "source_updated_at": (
                source.candidate.source_updated_at.isoformat()
                if source.candidate.source_updated_at
                else None
            ),
        }
        self._inputs((eid,))
        return handle

    def search(self, goal: str, query: str, *, include_goals: bool = True) -> dict[str, Any]:
        if goal not in self.data["goals"]:
            raise ValueError("Unknown Goal")
        sources = IdentityReviewReader(self.connect, self.evidence, self.objects).search_sources(
            self.principal, query, self.snapshot.evidence_cutoff_sequence
        )
        for source in sources:
            self._source(source.evidence_id)
        selected = self.states.search(
            self.principal.tenant_id,
            self.principal,
            self.snapshot,
            query,
            max_objects=4,
            max_entries=8,
            max_characters=4000,
        )
        for target in selected.targets:
            owner = self._object(target.object_id)
            for entry in () if target.current is None else target.current.active_entries:
                if entry.entry_version_id in {
                    s["entry_version_id"] for s in self.data["state_entries"].values()
                }:
                    continue
                handle = f"S{len(self.data['state_entries']) + 1}"
                self._inputs(entry.full_support_evidence_ids)
                self.data["state_entries"][handle] = {
                    "entry_id": entry.entry_id,
                    "entry_version_id": entry.entry_version_id,
                    "object": owner,
                    "statement": entry.statement,
                    "sources": [self._source(eid) for eid in entry.full_support_evidence_ids[:2]],
                }
        return self.packet(include_goals=include_goals)

    def read(self, handle: str, offset: int) -> dict[str, Any]:
        source = self.data["sources"][handle]
        value = self.evidence.get(
            self.principal.tenant_id, EvidenceId(source["evidence_id"]), self.principal
        )
        if value is None:
            raise PermissionError("Source access changed")
        text = value.candidate.content
        if offset >= len(text):
            raise ValueError("Offset exceeds source length")
        return {
            "handle": handle,
            "text": text[offset : offset + 4000],
            "offset": offset,
            "total_characters": len(text),
        }

    def authorize(self, *, current: bool = True) -> None:
        frozen = tuple(
            GoalVersion.model_validate_json(json.dumps(g)) for g in self.data["goals"].values()
        )
        visible = self.goals.load_versions(
            self.principal.tenant_id,
            self.principal,
            self.snapshot,
            tuple(g.version_id for g in frozen),
        )
        if {g.version_id for g in visible} != {g.version_id for g in frozen} or any(
            not self.authorizer(self.principal, g) for g in visible
        ):
            raise PermissionError("Review input Goal access or permission changed")
        if current and frozen:
            heads = self.goals.load(
                self.principal.tenant_id,
                self.principal,
                self.retrieval.freeze_snapshot(
                    self.principal.tenant_id, self.principal, RunId("goal-review-check")
                ),
                goal_ids=tuple(g.goal_id for g in frozen),
            ).goals
            if {g.version_id for g in heads} != {g.version_id for g in frozen}:
                raise ValueError("Goal changed; start a fresh review")
        for eid in self.data["input_evidence_ids"]:
            if self.evidence.get(self.principal.tenant_id, EvidenceId(eid), self.principal) is None:
                raise PermissionError("Review input Evidence access changed")
        for obj in self.data["objects"].values():
            if (
                self.objects.get(
                    self.principal.tenant_id, ObjectId(obj["object_id"]), self.principal
                )
                is None
            ):
                raise PermissionError("Review input Object access changed")
        if current and self.data["state_entries"]:
            snapshot = self.retrieval.freeze_snapshot(
                self.principal.tenant_id, self.principal, RunId("goal-review-state-check")
            )
            ids = tuple(
                dict.fromkeys(
                    ObjectId(self.data["objects"][s["object"]]["object_id"])
                    for s in self.data["state_entries"].values()
                )
            )
            states = self.states.load(self.principal.tenant_id, self.principal, snapshot, ids)
            active = {
                e.entry_version_id
                for t in states.targets
                if t.current
                for e in t.current.active_entries
            }
            if not {s["entry_version_id"] for s in self.data["state_entries"].values()} <= active:
                raise ValueError("State changed; start a fresh review")

    def packet(self, *, include_goals: bool = True) -> dict[str, Any]:
        def object_handle(oid: str) -> str:
            return str(next(h for h, o in self.data["objects"].items() if o["object_id"] == oid))

        return {
            "coverage": (
                "Two rotating Goals plus up to six ranked neighbors; "
                "bounded Evidence/State search, incomplete."
            ),
            "goals": [
                {
                    "handle": h,
                    "desired_state": g["desired_state"],
                    "owner": object_handle(g["owner_object_id"]),
                    "standing": g["standing"],
                    "sources": [
                        s
                        for s, v in self.data["sources"].items()
                        if v["evidence_id"] in g["supporting_evidence_ids"]
                    ],
                }
                for h, g in self.data["goals"].items()
                if include_goals
            ],
            "sources": [
                {"handle": h, **{k: v for k, v in s.items() if k != "evidence_id"}}
                for h, s in self.data["sources"].items()
            ],
            "objects": [
                {"handle": h, "name": o["name"], "kind": o["kind"]}
                for h, o in self.data["objects"].items()
            ],
            "state_entries": [
                {
                    "handle": h,
                    "object": s["object"],
                    "statement": s["statement"],
                    "sources": s["sources"],
                }
                for h, s in self.data["state_entries"].items()
            ],
        }
