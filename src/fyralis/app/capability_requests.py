"""Small operational coordinator over native capabilities, human Evidence and Learning."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any, cast
from uuid import uuid4

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import Field

from fyralis.app.capability_inquiries import (
    CapabilityHumanAnswer,
    CapabilityInquiryReview,
    CapabilityInquiryService,
)
from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.app.human_goal_evidence import append_human_report
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import (
    Clock,
    Contract,
    EvidenceId,
    ObjectId,
    PrincipalContext,
    RunId,
    SystemClock,
)
from fyralis.objects import ObjectPublicationFence, ObjectRegistry
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import (
    CapabilityNeed,
    CapabilityOperationCommand,
    CapabilityReference,
    CapabilityRequest,
    CapabilityRequestConflict,
    CapabilityRequestTerms,
    CapabilityView,
    CreateCapabilityRequest,
    RequestAssessment,
    Role,
    assessment_transition,
    goal_digest,
    new_request,
    resource_conflicts,
    transition,
)

if TYPE_CHECKING:
    from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner


class CapabilityOperationGrant(GoalDeclarationGrant):
    roles: frozenset[Role] = frozenset()
    resource_object_ids: frozenset[ObjectId] = frozenset()


OperationAuthorizer = Callable[[PrincipalContext, ObjectId], CapabilityOperationGrant | None]


class CapabilityRequestReceipt(Contract):
    request: CapabilityRequest
    replayed: bool = False


class CapabilityReviewCommand(Contract):
    command_id: str = Field(min_length=1, max_length=200, pattern=r"\S")
    expected_version: int = Field(ge=1)
    evidence_id: EvidenceId | None = None


class CapabilityReplyCommand(Contract):
    command_id: str = Field(min_length=1, max_length=200, pattern=r"\S")
    expected_version: int = Field(ge=1)
    response_text: str = Field(min_length=1, max_length=20_000, pattern=r"\S")


ROLE_FOR_ACTION: dict[str, Role] = {
    "revise": "request",
    "commit": "plan",
    "start": "execute",
    "report": "execute",
    "accept": "accept",
    "reject": "accept",
    "fail": "plan",
    "cancel": "plan",
}


class CapabilityRequestService:
    def __init__(
        self,
        connect: Callable[[], Connection[Any]],
        *,
        inquiries: CapabilityInquiryService,
        retrieval: PostgresRetrieval,
        evidence: EvidenceLedger,
        objects: ObjectRegistry,
        authorizer: OperationAuthorizer | None = None,
        learning_principal: PrincipalContext | None = None,
        clock: Clock | None = None,
    ) -> None:
        self._connect, self._inquiries, self._retrieval, self._evidence = (
            connect,
            inquiries,
            retrieval,
            evidence,
        )
        self._authorizer, self._clock = authorizer, clock or SystemClock()
        self._learning_principal = learning_principal
        self._objects = objects
        self._capabilities = inquiries._loop.capabilities

    def grant(
        self, principal: PrincipalContext, provider: ObjectId, role: Role | None = None
    ) -> CapabilityOperationGrant:
        grant = None if self._authorizer is None else self._authorizer(principal, provider)
        if (
            grant is None
            or not grant.required_compartments <= principal.compartments
            or (role is not None and role not in grant.roles)
        ):
            raise PermissionError(
                "This authenticated person has no provider permission for this operation"
            )
        return grant

    @staticmethod
    def _decode(row: Any) -> tuple[CapabilityRequest, PrincipalContext]:
        return (
            CapabilityRequest.model_validate_json(json.dumps(row[0])),
            PrincipalContext.model_validate_json(json.dumps(row[1])),
        )

    def _load(
        self, connection: Connection[Any], principal: PrincipalContext, request_id: str
    ) -> tuple[CapabilityRequest, PrincipalContext]:
        row = connection.execute(
            "SELECT record,origin_principal FROM semantic_runs.capability_request_versions "
            "WHERE tenant_id=%s AND request_id=%s ORDER BY version DESC LIMIT 1",
            (str(principal.tenant_id), request_id),
        ).fetchone()
        if row is None:
            raise PermissionError("Request is absent or inaccessible")
        record, origin = self._decode(row)
        self._authorize_record(principal, record, origin)
        return record, origin

    def _authorize_record(
        self, principal: PrincipalContext, record: CapabilityRequest, origin: PrincipalContext
    ) -> None:
        with self._capabilities.authorization_boundary():
            self.grant(principal, record.terms.provider_object_id)
            self._inquiries.authorize_capability_disclosure(
                origin, principal, record.terms.capability
            )
            for review in (record.assessment, record.feedback):
                if review:
                    self._inquiries.authorize_review_disclosure(origin, principal, review.seed_id)
            # Operational evidence pins its original inputs. Revocation of an uncited ancestor
            # must not be bypassed by the human report or an old saved version.
            pending = list(record.evidence_ids)
            seen = set()
            object_ids = {record.requester_object_id, record.terms.provider_object_id}
            while pending:
                identifier = pending.pop()
                if identifier in seen:
                    continue
                seen.add(identifier)
                evidence = self._evidence.get(
                    principal.tenant_id, EvidenceId(identifier), principal
                )
                if evidence is None:
                    raise PermissionError("Request original evidence is inaccessible")
                attrs = dict(evidence.candidate.attributes)
                pending.extend(json.loads(attrs.get("operation_input_evidence_ids", "[]")))
                object_ids.update(json.loads(attrs.get("operation_input_object_ids", "[]")))
            with self._connect() as c:
                hidden = c.execute(
                    "SELECT 1 FROM unnest(%s::text[]) AS named(id) "
                    "WHERE NOT objects.identity_visible(%s,named.id,'',%s) LIMIT 1",
                    (
                        list(map(str, object_ids)),
                        str(principal.tenant_id),
                        sorted(principal.compartments),
                    ),
                ).fetchone()
            if hidden:
                raise PermissionError("Request input identity is inaccessible")

    def presentation(
        self, principal: PrincipalContext, record: CapabilityRequest
    ) -> dict[str, Any]:
        """Names/source choices for an authorized record; no inference or raw ID entry."""
        self.get(principal, record.request_id)
        grant = self.grant(principal, record.terms.provider_object_id)
        names = {}
        selected = {record.requester_object_id, grant.actor_object_id}
        if record.commitment:
            selected.add(record.commitment.actor_object_id)
            selected.update(r.resource_object_id for r in record.commitment.resources)
        if record.report:
            selected.add(record.report.actor_object_id)
        if record.acceptance:
            selected.add(record.acceptance.actor_object_id)
        if record.assessment and record.assessment.human_question:
            selected.add(record.assessment.human_question.recipient_object_id)
        for oid in selected | set(grant.resource_object_ids):
            obj = self._objects.get(principal.tenant_id, oid, principal)
            if obj:
                names[str(oid)] = obj.canonical_name
        with self._connect() as c:
            _, origin = self._load(c, principal, record.request_id)
        references = {record.terms.capability}
        states: set[str] = set()
        for review in (record.assessment, record.feedback):
            if review:
                references.add(review.assessment.capability)
                states.update(o.entry_version_id for o in review.assessment.observations)
                if review.human_question:
                    states.update(
                        o.entry_version_id for o in review.human_question.routing_observations
                    )
        views = tuple(
            self._capabilities.get(origin, reference, review=False)
            for reference in sorted(references, key=lambda ref: (ref.capability_id, ref.version))
        )
        ids = set(record.evidence_ids) | set(self._capabilities.source_evidence_ids(origin, views))
        with self._connect() as c, c.cursor(row_factory=dict_row) as cursor:
            ids.update(
                EvidenceId(eid)
                for eid in self._capabilities._state_evidence_ids(cursor, origin, states)
            )
        sources = []
        for eid in sorted(ids, key=str):
            evidence = self._evidence.get(principal.tenant_id, eid, principal)
            if evidence:
                label = evidence.candidate.content.replace("\n", " ")[:160]
                if (
                    str(evidence.candidate.source_instance_id)
                    == "fyralis:human-capability-operations:v1"
                ):
                    original = json.loads(evidence.candidate.content)
                    cmd = original.get("human_command", {})
                    report = cmd.get("report") or {}
                    label = (
                        f"{cmd.get('action', 'Request')} — "
                        f"{report.get('note', 'Human operational declaration')}"
                    )
                sources.append({"evidence_id": str(eid), "label": label})
        return {
            "roles": sorted(grant.roles),
            "actor_object_id": str(grant.actor_object_id),
            "names": names,
            "resources": [
                {"object_id": str(oid), "name": names[str(oid)]}
                for oid in sorted(grant.resource_object_ids, key=str)
                if str(oid) in names
            ],
            "sources": sources,
        }

    def original_source(
        self, principal: PrincipalContext, request_id: str, evidence_id: EvidenceId
    ) -> dict[str, Any]:
        record = self.get(principal, request_id)
        choices = self.presentation(principal, record)["sources"]
        if str(evidence_id) not in {item["evidence_id"] for item in choices}:
            raise PermissionError("Select an original source disclosed by this request")
        source = self._evidence.get(principal.tenant_id, evidence_id, principal)
        if source is None:
            raise PermissionError("Original request source is inaccessible")
        candidate = source.candidate
        return {
            "evidence_id": str(evidence_id),
            "content": candidate.content,
            "source_locator": candidate.source_locator,
            "recorded_at": source.recorded_at.isoformat(),
        }

    def operator_context(self, principal: PrincipalContext, provider: ObjectId) -> dict[str, Any]:
        grant = self.grant(principal, provider)
        actor = self._objects.get(principal.tenant_id, grant.actor_object_id, principal)
        resources = []
        for oid in sorted(grant.resource_object_ids, key=str):
            resource = self._objects.get(principal.tenant_id, oid, principal)
            if resource:
                resources.append({"object_id": str(oid), "name": resource.canonical_name})
        return {
            "roles": sorted(grant.roles),
            "actor_object_id": str(grant.actor_object_id),
            "actor_name": actor.canonical_name if actor else "Operator",
            "resources": resources,
        }

    def get(self, principal: PrincipalContext, request_id: str) -> CapabilityRequest:
        with self._connect() as connection:
            return self._load(connection, principal, request_id)[0]

    def get_version(
        self, principal: PrincipalContext, request_id: str, version: int
    ) -> CapabilityRequest:
        """Exact native history for a work input; current permission still applies."""
        with self._connect() as c:
            row = c.execute(
                "SELECT record,origin_principal FROM semantic_runs.capability_request_versions "
                "WHERE tenant_id=%s AND request_id=%s AND version=%s",
                (str(principal.tenant_id), request_id, version),
            ).fetchone()
        if row is None:
            raise PermissionError("Request version is absent or inaccessible")
        record, origin = self._decode(row)
        self._authorize_record(principal, record, origin)
        return record

    def catalog(
        self, principal: PrincipalContext, provider: ObjectId
    ) -> tuple[CapabilityView, ...]:
        self.grant(principal, provider)
        origin = self._learning_principal or principal
        if origin.tenant_id != principal.tenant_id:
            raise PermissionError("Company Learning identity belongs to another tenant")
        result = []
        for view in self._capabilities.catalog(origin, (provider,)):
            try:
                self._inquiries.authorize_capability_disclosure(
                    origin,
                    principal,
                    CapabilityReference(
                        capability_id=view.record.capability_id, version=view.record.version
                    ),
                )
            except PermissionError:
                continue
            result.append(view)
        return tuple(result)

    def history(
        self, principal: PrincipalContext, request_id: str
    ) -> tuple[CapabilityRequest, ...]:
        self.get(principal, request_id)
        with self._connect() as c:
            rows = c.execute(
                "SELECT record,origin_principal FROM semantic_runs.capability_request_versions "
                "WHERE tenant_id=%s AND request_id=%s ORDER BY version",
                (str(principal.tenant_id), request_id),
            ).fetchall()
        values = []
        for row in rows:
            record, origin = self._decode(row)
            self._authorize_record(principal, record, origin)
            values.append(record)
        return tuple(values)

    def list(
        self, principal: PrincipalContext, provider: ObjectId
    ) -> tuple[CapabilityRequest, ...]:
        self.grant(principal, provider)
        with self._connect() as c:
            rows = c.execute(
                "SELECT DISTINCT ON(request_id) record,origin_principal,request_id,version "
                "FROM semantic_runs.capability_request_versions WHERE tenant_id=%s AND "
                "provider_object_id=%s "
                "ORDER BY request_id,version DESC LIMIT 100",
                (str(principal.tenant_id), str(provider)),
            ).fetchall()
        result = []
        for row in rows:
            record, origin = self._decode(row)
            try:
                self._authorize_record(principal, record, origin)
            except PermissionError:
                continue
            result.append(record)
        return tuple(result)

    def _lock(
        self, c: Connection[Any], principal: PrincipalContext, provider: ObjectId, command_id: str
    ) -> None:
        # Human operational Evidence also installs a native author reference here.
        ObjectPublicationFence.acquire(c, principal.tenant_id)
        for key in (
            f"capability-provider:{principal.tenant_id}:{provider}",
            f"capability-command:{principal.tenant_id}:{principal.principal_id}:{command_id}",
        ):
            c.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (key,))

    def _replay(
        self, c: Connection[Any], principal: PrincipalContext, command_id: str, digest: str
    ) -> CapabilityRequestReceipt | None:
        row = c.execute(
            "SELECT record,origin_principal,command_digest FROM "
            "semantic_runs.capability_request_versions WHERE tenant_id=%s AND "
            "principal_id=%s AND command_id=%s",
            (str(principal.tenant_id), str(principal.principal_id), command_id),
        ).fetchone()
        if row is None:
            return None
        if row[2] != digest:
            raise CapabilityRequestConflict("Command ID payload changed")
        record, origin = self._decode(row)
        self._authorize_record(principal, record, origin)
        return CapabilityRequestReceipt(request=record, replayed=True)

    def _save(
        self,
        c: Connection[Any],
        principal: PrincipalContext,
        origin: PrincipalContext,
        grant: CapabilityOperationGrant,
        command_id: str,
        digest: str,
        action: str,
        record: CapabilityRequest,
    ) -> CapabilityRequestReceipt:
        ObjectPublicationFence.check(
            c,
            principal.tenant_id,
            [record.model_dump(mode="json"), str(grant.actor_object_id)],
            CapabilityRequestConflict,
        )
        c.execute(
            "INSERT INTO semantic_runs.capability_request_versions "
            "(tenant_id,request_id,version,provider_object_id,origin_principal,principal_id,actor_object_id,"
            "command_id,command_digest,action,record,created_at) "
            "VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (
                str(principal.tenant_id),
                record.request_id,
                record.version,
                str(record.terms.provider_object_id),
                Jsonb(origin.model_dump(mode="json")),
                str(principal.principal_id),
                str(grant.actor_object_id),
                command_id,
                digest,
                action,
                Jsonb(record.model_dump(mode="json")),
                self._clock.now(),
            ),
        )
        if self.grant(principal, record.terms.provider_object_id) != grant:
            raise PermissionError("Operational permission changed during publication")
        return CapabilityRequestReceipt(request=record)

    def _human_evidence(
        self,
        c: Connection[Any],
        principal: PrincipalContext,
        origin: PrincipalContext,
        grant: CapabilityOperationGrant,
        request_id: str,
        command: CreateCapabilityRequest | CapabilityOperationCommand,
        terms: CapabilityRequestTerms,
        record: CapabilityRequest | None = None,
    ) -> EvidenceId:
        @contextmanager
        def borrowed() -> Iterator[Connection[Any]]:
            yield c

        view = self._capabilities.get(origin, terms.capability, review=False)
        inputs = set(self._capabilities.source_evidence_ids(origin, (view,)))
        objects = {terms.provider_object_id, grant.actor_object_id}
        if record:
            inputs.update(record.evidence_ids)
        if isinstance(command, CapabilityOperationCommand):
            if command.commitment:
                inputs.update(command.commitment.inventory_evidence_ids)
                objects.update(r.resource_object_id for r in command.commitment.resources)
            if command.report:
                inputs.update(command.report.source_evidence_ids)
        if any(self._evidence.get(principal.tenant_id, e, principal) is None for e in inputs):
            raise PermissionError("Operational source evidence is inaccessible")
        snapshot = self._retrieval.freeze_snapshot(
            principal.tenant_id, principal, RunId("operation:" + request_id)
        )
        key = (
            "capability-operation:"
            + goal_digest(
                [str(principal.tenant_id), str(principal.principal_id), command.command_id]
            )[:32]
        )
        text = json.dumps(
            {
                "request_id": request_id,
                "actor_object_id": str(grant.actor_object_id),
                "request_terms": terms.model_dump(mode="json"),
                "human_command": command.model_dump(mode="json"),
                "meaning": "Human operational declaration/report, not independent "
                "verification or standing Goal intent.",
            },
            indent=2,
        )
        appended = append_human_report(
            cast(Any, borrowed),
            c,
            principal,
            grant,
            clock=self._clock,
            kind="capability_operation",
            command=key,
            text=text,
            evidence_ids=tuple(sorted(inputs, key=str)),
            object_ids=tuple(sorted(objects, key=str)),
            snapshot=snapshot,
            attributes=(
                ("native_signal_type", "human_capability_operation.event.content"),
                ("authenticated_principal_id", str(principal.principal_id)),
                ("actor_object_id", str(grant.actor_object_id)),
                ("capability_request_id", request_id),
                ("operation_input_evidence_ids", json.dumps(sorted(inputs, key=str))),
                ("operation_input_object_ids", json.dumps(sorted(objects, key=str))),
                ("response_kind", "attributed_operational_declaration_not_verified_performance"),
            ),
        )
        return appended.evidence.evidence_id

    def create(
        self, principal: PrincipalContext, command: CreateCapabilityRequest
    ) -> CapabilityRequestReceipt:
        grant = self.grant(principal, command.terms.provider_object_id, "request")
        origin = self._learning_principal or principal
        if origin.tenant_id != principal.tenant_id:
            raise PermissionError("Company Learning identity belongs to another tenant")
        self._inquiries.authorize_capability_disclosure(origin, principal, command.terms.capability)
        view = self._capabilities.get(origin, command.terms.capability)
        if (
            view.record.status != "active"
            or view.record.provider_object_id != command.terms.provider_object_id
        ):
            raise CapabilityRequestConflict(
                "Select an active capability belonging to this provider"
            )
        digest = goal_digest(["create", command.model_dump(mode="json")])
        with self._connect() as c, c.transaction():
            self._lock(c, principal, command.terms.provider_object_id, command.command_id)
            replay = self._replay(c, principal, command.command_id, digest)
            if replay:
                return replay
            request_id = "request:" + uuid4().hex
            ev = self._human_evidence(
                c, principal, origin, grant, request_id, command, command.terms
            )
            record = new_request(
                request_id,
                command,
                actor=grant.actor_object_id,
                at=self._clock.now(),
                evidence_id=ev,
            )
            return self._save(
                c, principal, origin, grant, command.command_id, digest, "create", record
            )

    def _inputs_current(
        self, c: Connection[Any], origin: PrincipalContext, record: CapabilityRequest
    ) -> bool:
        if record.assessment is None:
            return False
        ref = record.assessment.assessment.capability
        latest = self._capabilities.current(origin, ref.capability_id)
        if (
            latest.record.version != ref.version
            or latest.record.status != "active"
            or latest.needs_review
        ):
            return False
        context = self._inquiries.authorize_review_disclosure(
            origin, origin, record.assessment.seed_id
        )
        versions: dict[ObjectId, int] = {}
        for trajectory in (
            *context.trajectories,
            *(t for r in context.search_rounds for t in r.trajectories),
        ):
            for e in trajectory.entries:
                versions[e.object_id] = max(versions.get(e.object_id, 0), e.state_version)
        rows = c.execute(
            "SELECT e.object_id,max(f.state_version) FROM "
            "semantic_runs.object_local_state_entry_versions e JOIN "
            "semantic_runs.object_local_state_effects f "
            "ON f.tenant_id=e.tenant_id AND f.effect_id=e.formation_effect_id "
            "WHERE e.tenant_id=%s AND e.access_scope_digest=%s AND e.formation_mode='observed' "
            "AND e.object_id=ANY(%s) GROUP BY e.object_id",
            (*self._capabilities._scope(origin), list(map(str, versions))),
        ).fetchall()
        return all(version <= versions.get(obj, 0) for obj, version in rows)

    def _collision(
        self,
        c: Connection[Any],
        principal: PrincipalContext,
        record: CapabilityRequest,
        command: CapabilityOperationCommand,
    ) -> bool:
        if command.commitment is None:
            return False
        rows = c.execute(
            "SELECT DISTINCT ON(request_id) record FROM "
            "semantic_runs.capability_request_versions WHERE tenant_id=%s AND "
            "provider_object_id=%s "
            "AND request_id<>%s ORDER BY request_id,version DESC",
            (str(principal.tenant_id), str(record.terms.provider_object_id), record.request_id),
        ).fetchall()
        for (raw,) in rows:
            other = CapabilityRequest.model_validate_json(json.dumps(raw))
            if (
                other.commitment
                and other.status not in {"failed", "cancelled"}
                and (
                    other.commitment.reservation_reference
                    == command.commitment.reservation_reference
                    or resource_conflicts(other.commitment.resources, command.commitment.resources)
                )
            ):
                return True
        return False

    def operate(
        self, principal: PrincipalContext, request_id: str, command: CapabilityOperationCommand
    ) -> CapabilityRequestReceipt:
        record = self.get(principal, request_id)
        requester_action = command.action == "revise" or (
            command.action == "cancel" and record.commitment is None
        )
        grant = self.grant(
            principal,
            record.terms.provider_object_id,
            None
            if command.action == "note"
            else ("request" if requester_action else ROLE_FOR_ACTION[command.action]),
        )
        if command.action == "note" and not grant.roles:
            raise PermissionError("Adding information requires an explicit contributor role")
        if requester_action and grant.actor_object_id != record.requester_object_id:
            raise PermissionError("Only the requester can revise or withdraw uncommitted terms")
        if (
            command.commitment
            and not {r.resource_object_id for r in command.commitment.resources}
            <= grant.resource_object_ids
        ):
            raise PermissionError(
                "Book only the provider resources in this planner's explicit grant"
            )
        digest = goal_digest([request_id, command.model_dump(mode="json")])
        with self._connect() as c, c.transaction():
            self._lock(c, principal, record.terms.provider_object_id, command.command_id)
            replay = self._replay(c, principal, command.command_id, digest)
            if replay:
                return replay
            record, origin = self._load(c, principal, request_id)
            current = (
                self._inputs_current(c, origin, record)
                if command.action in {"commit", "start"}
                else True
            )
            # Validate before appending the human source; later failure rolls back both.
            probe = transition(
                record,
                command,
                actor=grant.actor_object_id,
                at=self._clock.now(),
                evidence_id=EvidenceId("not-published"),
                inputs_current=current,
                resource_collision=self._collision(c, principal, record, command),
            )
            ev = self._human_evidence(
                c, principal, origin, grant, request_id, command, probe.terms, record
            )
            result = transition(
                record,
                command,
                actor=grant.actor_object_id,
                at=self._clock.now(),
                evidence_id=ev,
                inputs_current=current,
                resource_collision=False,
            )
            return self._save(
                c, principal, origin, grant, command.command_id, digest, command.action, result
            )

    @staticmethod
    def _need(record: CapabilityRequest) -> CapabilityNeed:
        terms = record.terms
        return CapabilityNeed(
            capability=terms.capability,
            requested_outcome=terms.assessment_text(),
            materiality="Assess prospective feasibility before a human commitment, not "
            "whether delivery "
            "has already happened. Dated authoritative reports may support current "
            "request conditions "
            "without independently verifying performance; keep that limit explicit. "
            "Future delivery "
            "acceptance happens after execution, so do not require its receipt before "
            "assessing feasibility. "
            "Resolve only decision-relevant present conditions for these terms. "
            "Assessment is neither a "
            "commitment nor a guarantee. Wider company benefits are not acceptance criteria.",
        )

    def _before_review(
        self,
        principal: PrincipalContext,
        request_id: str,
        command: CapabilityReviewCommand | CapabilityReplyCommand,
        action: str,
    ) -> tuple[
        CapabilityRequest | CapabilityRequestReceipt,
        PrincipalContext | None,
        CapabilityOperationGrant | None,
        str | None,
        CapabilityNeed | None,
    ]:
        record = self.get(principal, request_id)
        # Answering an issued question adds evidence; it grants no planning authority.
        # Native submission below separately enforces the exact named recipient.
        grant = self.grant(
            principal, record.terms.provider_object_id, None if action == "answer" else "plan"
        )
        digest = goal_digest([action, request_id, command.model_dump(mode="json")])
        with self._connect() as c:
            replay = self._replay(c, principal, command.command_id, digest)
            if replay:
                return replay, None, None, None, None
            if command.expected_version != record.version:
                raise CapabilityRequestConflict("Request changed; reload before assessment")
            _, origin = self._load(c, principal, request_id)
        return record, origin, grant, digest, self._need(record)

    def _link_review(
        self,
        principal: PrincipalContext,
        origin: PrincipalContext,
        grant: CapabilityOperationGrant,
        record: CapabilityRequest,
        command: CapabilityReviewCommand | CapabilityReplyCommand,
        digest: str,
        action: str,
        review: CapabilityInquiryReview,
        *,
        feedback: bool = False,
        human_evidence_id: EvidenceId | None = None,
    ) -> CapabilityRequestReceipt:
        if any(o.disposition == "admission_rejected" for o in review.result.outcomes):
            raise CapabilityRequestConflict(
                "Native assessment was rejected. Reload current capabilities and run a new "
                f"assessment; the failed run is preserved: {review.learning_run_id}"
            )
        if (
            review.result.status != "completed"
            or review.assessment is None
            or len(review.result.outcomes) != 1
        ):
            raise CapabilityRequestConflict(
                "Native assessment is incomplete; preserve its run for explicit recovery"
            )
        linked = RequestAssessment(
            learning_run_id=str(review.learning_run_id),
            terms_version=record.terms_version,
            assessment=review.assessment,
            seed_id=review.result.outcomes[0].seed_id,
            question_id=review.question_id,
            investigation_id=review.investigation_id,
            human_question=review.human_question,
        )
        # The new review may have acquired inputs absent from the old request/capability.
        # Reauthorize its complete basis before either storing or returning it to this person.
        self._inquiries.authorize_review_disclosure(origin, principal, linked.seed_id)
        with self._connect() as c, c.transaction():
            self._lock(c, principal, record.terms.provider_object_id, command.command_id)
            replay = self._replay(c, principal, command.command_id, digest)
            if replay:
                return replay
            current, _ = self._load(c, principal, record.request_id)
            if current.version != record.version:
                raise CapabilityRequestConflict(
                    "Request changed while assessing; the native result is preserved"
                )
            assessed = current.model_copy(update={"assessment": linked})
            updated = assessment_transition(
                current,
                linked,
                feedback=feedback,
                inputs_current=feedback or self._inputs_current(c, origin, assessed),
            )
            if human_evidence_id is not None:
                updated = updated.model_copy(
                    update={"evidence_ids": (*updated.evidence_ids, human_evidence_id)}
                )
            return self._save(
                c, principal, origin, grant, command.command_id, digest, action, updated
            )

    def assess(
        self, principal: PrincipalContext, request_id: str, command: CapabilityReviewCommand
    ) -> CapabilityRequestReceipt:
        record, origin, grant, digest, need = self._before_review(
            principal, request_id, command, "assess"
        )
        if isinstance(record, CapabilityRequestReceipt):
            return record
        assert origin is not None and grant is not None and digest is not None and need is not None
        if command.evidence_id is not None:
            raise ValueError("Use learn for outcome evidence")
        if record.status in {
            "in_progress",
            "awaiting_acceptance",
            "fulfilled",
            "failed",
            "cancelled",
        }:
            raise CapabilityRequestConflict("Use outcome feedback after work has started")
        review = self._inquiries.review(
            origin, need, "operation-assess:" + goal_digest([request_id, command.command_id])[:32]
        )
        return self._link_review(
            principal, origin, grant, record, command, digest, "assess", review
        )

    def answer(
        self,
        principal: PrincipalContext,
        request_id: str,
        command: CapabilityReplyCommand,
        *,
        runner: SharedIdentityBatchRunner,
    ) -> CapabilityRequestReceipt:
        record, origin, grant, digest, need = self._before_review(
            principal, request_id, command, "answer"
        )
        if isinstance(record, CapabilityRequestReceipt):
            return record
        assert origin is not None and grant is not None and digest is not None and need is not None
        if record.assessment is None or record.assessment.question_id is None:
            raise CapabilityRequestConflict("There is no issued human question to answer")
        # Native custody enforces the exact model-selected recipient, beyond provider role.
        answer = self._inquiries.submit_answer(
            principal,
            CapabilityHumanAnswer(
                command_id=command.command_id,
                question_id=record.assessment.question_id,
                response_text=command.response_text,
            ),
        )
        review = self._inquiries.process_answer(origin, answer.evidence_id, runner=runner)
        if not isinstance(review, CapabilityInquiryReview):
            raise CapabilityRequestConflict("Capability clarification requires its own assessment")
        return self._link_review(
            principal,
            origin,
            grant,
            record,
            command,
            digest,
            "answer",
            review,
            feedback=record.status
            in {"in_progress", "awaiting_acceptance", "fulfilled", "failed", "cancelled"},
            human_evidence_id=answer.evidence_id,
        )

    def learn(
        self,
        principal: PrincipalContext,
        request_id: str,
        command: CapabilityReviewCommand,
        *,
        runner: SharedIdentityBatchRunner,
    ) -> CapabilityRequestReceipt:
        record, origin, grant, digest, need = self._before_review(
            principal, request_id, command, "learn"
        )
        if isinstance(record, CapabilityRequestReceipt):
            return record
        assert origin is not None and grant is not None and digest is not None and need is not None
        if command.evidence_id is None or command.evidence_id not in record.evidence_ids:
            raise ValueError("Select an original human operation report from this request")
        source = self._evidence.get(principal.tenant_id, command.evidence_id, principal)
        if source is None or str(source.candidate.source_instance_id) != (
            "fyralis:human-capability-operations:v1"
        ):
            raise ValueError("Select this request's original operational outcome report")
        original = json.loads(source.candidate.content)
        if original.get("request_id") != request_id or original.get("human_command", {}).get(
            "action"
        ) not in {"report", "accept", "reject", "fail", "cancel", "note"}:
            raise ValueError("Intent or commitment is not an execution outcome")
        return self._learn_evidence(
            principal, origin, grant, record, command, digest, need, runner=runner, action="learn"
        )

    def _learn_evidence(
        self,
        principal: PrincipalContext,
        origin: PrincipalContext,
        grant: CapabilityOperationGrant,
        record: CapabilityRequest,
        command: CapabilityReviewCommand,
        digest: str,
        need: CapabilityNeed,
        *,
        runner: SharedIdentityBatchRunner,
        action: str,
    ) -> CapabilityRequestReceipt:
        """One intake/review path after the caller verifies the original source's custody."""
        request_id = record.request_id
        assert command.evidence_id is not None
        with self._connect() as c:
            rows = c.execute(
                "SELECT r.identity_ready,b.status,r.event_id,r.status FROM evidence.route_outbox r "
                "LEFT JOIN workflow_assimilation.batch_members m USING(tenant_id,event_id) "
                "LEFT JOIN workflow_assimilation.batches b USING(tenant_id,batch_id) "
                "WHERE r.tenant_id=%s AND r.evidence_id=%s AND r.semantic_route='assimilate'",
                (str(origin.tenant_id), str(command.evidence_id)),
            ).fetchall()
        if len(rows) != 1:
            raise CapabilityRequestConflict("Outcome requires its one original native intake route")
        route = rows[0]
        if route[1] is not None and route[1] != "complete":
            raise CapabilityRequestConflict(
                "Unfinished native intake needs explicit recovery; no automatic continuation"
            )
        if route[1] != "complete" or route[3] != "published":
            result = runner.run(
                origin,
                (command.evidence_id,),
                **({"route_event_ids": (route[2],)} if route[0] else {}),
            )
            if not result.acknowledged or result.batch.status != "complete":
                raise CapabilityRequestConflict(
                    "Native outcome intake did not complete; no Learning dispatch"
                )
        resume = None
        if record.assessment and record.assessment.investigation_id:
            with self._connect() as c:
                inquiry = c.execute(
                    "SELECT status FROM semantic_runs.investigations "
                    "WHERE tenant_id=%s AND investigation_id=%s",
                    (str(origin.tenant_id), record.assessment.investigation_id),
                ).fetchone()
                if inquiry and inquiry[0] == "open":
                    resume = record.assessment.investigation_id
        prospective = record.status in {
            "requested",
            "needs_information",
            "ready",
            "committed",
            "needs_reconfirmation",
        }
        need = need.model_copy(
            update={
                "answer_evidence_id": command.evidence_id,
                "resume_investigation_id": resume,
                "materiality": self._need(record).materiality
                if prospective
                else "Review the attributed execution/acceptance evidence for this exact work "
                "request. Update bounded capability understanding and episode progress; preserve "
                "what remains unverified. A reported or accepted delivery is not "
                "independent physical "
                "measurement, a general reliability result or proof of future availability.",
            }
        )
        review_command = (
            "operation-" + action + ":" + goal_digest([request_id, command.command_id])[:32]
        )
        prior = self._inquiries._saved_requests(
            origin, self._inquiries._review_run_id(origin, review_command)
        )
        if prior is not None:
            saved_need = prior[0].capability_need
            if (
                saved_need is None
                or saved_need.model_copy(
                    update={"resume_investigation_id": need.resume_investigation_id}
                )
                != need
            ):
                raise CapabilityRequestConflict("Review command payload changed")
            # This review may have closed its own inquiry before request linking failed.
            # Preserve its frozen command; only the derived open/closed decision can differ.
            need = saved_need
        review = self._inquiries.review(origin, need, review_command)
        return self._link_review(
            principal,
            origin,
            grant,
            record,
            command,
            digest,
            action,
            review,
            feedback=not prospective,
            human_evidence_id=command.evidence_id if action != "learn" else None,
        )
