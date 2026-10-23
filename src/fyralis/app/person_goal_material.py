"""Authorized complete Goal catalog and original material for personal understanding."""

import json
import re
from collections.abc import Callable
from typing import Any

from psycopg import Connection

from fyralis.app.goal_review_material import GoalReviewMaterial
from fyralis.foundation import EvidenceId, ObjectId, PrincipalContext, RunId
from fyralis.semantic_loop import GoalVersion
from fyralis.semantic_loop.person_goals import PersonGoalSession


def person_excerpts(text: str, name: str) -> list[dict[str, Any]]:
    """Exact, bounded windows across literal name occurrences; no role is inferred here."""
    matches = [m.start() for m in re.finditer(re.escape(name), text, re.IGNORECASE)]
    if not matches:
        return []
    last = len(matches) - 1
    positions = {matches[i] for i in (0, last // 3, 2 * last // 3, last)}
    return [
        {
            "offset": max(0, p - 400),
            "text": text[max(0, p - 400) : p + 800],
            "next_offset": min(len(text), p + 800),
        }
        for p in sorted(positions)
    ]


class PersonGoalMaterial:
    def __init__(
        self,
        connect: Callable[[], Connection[Any]],
        principal: PrincipalContext,
        person_id: ObjectId,
        *,
        authorizer: Callable[[PrincipalContext, GoalVersion], bool],
        saved: dict[str, Any] | None = None,
        in_write_transaction: bool = False,
    ) -> None:
        self._material = GoalReviewMaterial(
            connect,
            principal,
            authorizer=authorizer,
            saved=saved,
            in_write_transaction=in_write_transaction,
        )
        self.person_id = person_id
        self.person_handle = self._material._object(person_id)
        person = self._material.data["objects"][self.person_handle]
        if person["kind"] != "person":
            raise ValueError("A personal Goal view requires a visible canonical Person")
        self.data = self._material.data
        self.principal = principal
        self._authorizer = authorizer
        self._connect = connect
        self.publication_sequence = 0
        if saved:
            self.publication_sequence = saved["goal_publication_sequence"]

    def prepare(self) -> None:
        """Read all frozen, authorized heads; do not narrow to direct Person ownership."""
        with self._connect() as c:
            publication = c.execute(
                "SELECT coalesce(max(publication_sequence),0) FROM semantic_runs.goal_versions "
                "WHERE tenant_id=%s",
                (str(self.principal.tenant_id),),
            ).fetchone()
            assert publication is not None
            self.publication_sequence = publication[0]
            versions = [
                r[0]
                for r in c.execute(
                    "SELECT DISTINCT ON(goal_id) version_id FROM semantic_runs.goal_versions "
                    "WHERE tenant_id=%s AND publication_sequence<=%s "
                    "ORDER BY goal_id,version DESC",
                    (str(self.principal.tenant_id), self.publication_sequence),
                )
            ]
        for start in range(0, len(versions), 32):
            visible = self._material.goals.load_versions(
                self.principal.tenant_id,
                self.principal,
                self._material.snapshot,
                tuple(versions[start : start + 32]),
            )
            for goal in visible:
                if goal.status != "active" or not self._authorizer(self.principal, goal):
                    continue
                handle = f"G{len(self.data['goals']) + 1}"
                self.data["goals"][handle] = goal.model_dump(mode="json")
        self.data["person_id"] = str(self.person_id)
        self.data["goal_publication_sequence"] = self.publication_sequence
        with self._connect() as c:
            related = {
                r[0]
                for r in c.execute(
                    "SELECT DISTINCT b.evidence_id FROM objects.current_evidence_bindings b "
                    "JOIN objects.evidence_binding_decisions d USING(tenant_id,binding_id) "
                    "JOIN objects.evidence_binding_objects o USING(tenant_id,binding_id) "
                    "WHERE b.tenant_id=%s AND o.object_id=%s AND d.binding_sequence<=%s",
                    (
                        str(self.principal.tenant_id),
                        str(self.person_id),
                        self._material.snapshot.binding_cutoff_sequence,
                    ),
                )
            }
        self.data["person_source_associated_goals"] = [
            h
            for h, g in self.data["goals"].items()
            if related.intersection(g["supporting_evidence_ids"])
        ]
        self.search(self.data["objects"][self.person_handle]["name"])

    def packet(self) -> dict[str, Any]:
        return {
            "person": self.data["objects"][self.person_handle]
            | {
                "handle": self.person_handle,
            },
            "coverage": {
                "accessible_active_goal_count": len(self.data["goals"]),
                "catalog_complete_at_publication_sequence": self.publication_sequence,
                "source_evidence_watermark": self._material.snapshot.evidence_cutoff_sequence,
                "original_sources_require_inspection": True,
                "goal_descriptions_are_orientation": True,
                "catalog_outlines_are_truncated_read_full_goals_before_judgment": True,
            },
            "known_person_source_associated_goals": self.data.get(
                "person_source_associated_goals", []
            ),
            "direct_person_goals": [
                h
                for h, g in self.data["goals"].items()
                if str(self.person_id)
                in {
                    g["owner_object_id"],
                    *g["grounded_object_ids"],
                    *g.get("contextual_object_ids", []),
                }
            ],
            "person_name_goal_hints": [
                h
                for h, g in self.data["goals"].items()
                if self.data["objects"][self.person_handle]["name"].split()[0].casefold()
                in g["desired_state"].casefold()
            ],
            "goals": [
                {
                    "handle": handle,
                    "standing": goal["standing"],
                    "outline": goal["desired_state"][:220],
                }
                for handle, goal in self.data["goals"].items()
            ],
            "sources": [
                value | {"handle": handle} for handle, value in self.data["sources"].items()
            ],
            "state_entries": [
                value | {"handle": handle} for handle, value in self.data["state_entries"].items()
            ],
            "objects": [
                value | {"handle": handle} for handle, value in self.data["objects"].items()
            ],
        }

    def read_goal(self, handle: str) -> dict[str, Any]:
        goal = GoalVersion.model_validate_json(json.dumps(self.data["goals"][handle]))
        visible = self._material.goals.load_versions(
            self.principal.tenant_id,
            self.principal,
            self._material.snapshot,
            (goal.version_id,),
        )
        if len(visible) != 1 or not self._authorizer(self.principal, visible[0]):
            raise PermissionError("Goal access changed")
        sources = [self._material._source(eid) for eid in goal.supporting_evidence_ids]
        return {
            "goal": {
                "handle": handle,
                "desired_state": goal.desired_state,
                "standing": goal.standing,
                "status": goal.status,
                "sources": sources,
            },
            "sources": [self._deliver_source(source) for source in sources],
        }

    def _deliver_source(self, handle: str) -> dict[str, Any]:
        source = self.data["sources"][handle]
        if "person_excerpts" not in source:
            original = self._material.evidence.get(
                self.principal.tenant_id, EvidenceId(source["evidence_id"]), self.principal
            )
            if original is None:
                raise PermissionError("Person source access changed")
            source["person_excerpts"] = person_excerpts(
                original.candidate.content, self.data["objects"][self.person_handle]["name"]
            )
        return dict(source) | {"handle": handle}

    def search(self, query: str) -> dict[str, Any]:
        if not self.data["goals"]:
            return {"sources": [], "state_entries": []}
        # Reuse original-source/State retrieval. The chosen handle only anchors its trusted scope.
        self._material.search(next(iter(self.data["goals"])), query, include_goals=False)
        return {
            "sources": [self._deliver_source(h) for h in self.data["sources"]],
            "state_entries": [v | {"handle": h} for h, v in self.data["state_entries"].items()],
            "objects": [v | {"handle": h} for h, v in self.data["objects"].items()],
        }

    def authorize(self, *, strict_snapshot: bool = True) -> None:
        current = self._material.retrieval.freeze_snapshot(
            self.principal.tenant_id,
            self.principal,
            RunId("person-goal-access-check"),
        )
        original = self._material.snapshot
        if current.access_scope_digest != original.access_scope_digest or (
            strict_snapshot
            and current.document_entitlement_version != original.document_entitlement_version
        ):
            raise PermissionError("Personal Goal input authorization changed; prepare fresh inputs")
        obj = self._material.objects.get(
            self.principal.tenant_id,
            self.person_id,
            self.principal,
        )
        if obj is None:
            raise PermissionError("Person access changed")

    def reauthorize_all(self, *, strict_snapshot: bool = True) -> None:
        """Fence the entire delivered catalog and inputs before transport/publication/replay."""
        self.authorize(strict_snapshot=strict_snapshot)
        goals = [
            GoalVersion.model_validate_json(json.dumps(value))
            for value in self.data["goals"].values()
        ]
        for start in range(0, len(goals), 32):
            batch = goals[start : start + 32]
            visible = self._material.goals.load_versions(
                self.principal.tenant_id,
                self.principal,
                self._material.snapshot,
                tuple(goal.version_id for goal in batch),
            )
            if {g.version_id for g in visible} != {g.version_id for g in batch} or any(
                not self._authorizer(self.principal, g) for g in visible
            ):
                raise PermissionError("Personal Goal catalog input access changed")
        for evidence_id in self.data["input_evidence_ids"]:
            if (
                self._material.evidence.get(
                    self.principal.tenant_id,
                    EvidenceId(evidence_id),
                    self.principal,
                )
                is None
            ):
                raise PermissionError("Personal Goal source input access changed")

    def session(self) -> PersonGoalSession:
        return PersonGoalSession(
            self.packet(),
            read_goal=self.read_goal,
            read_source=self._material.read,
            search=self.search,
            authorize=self.authorize,
        )
