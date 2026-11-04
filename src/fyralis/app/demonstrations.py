"""Explicitly shared walkthroughs enter the existing attributed Evidence path."""

import hashlib
import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Annotated, Any, Literal, cast

from psycopg import Connection
from pydantic import Field

from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.app.human_goal_evidence import append_human_report
from fyralis.evidence import (
    Evidence,
    EvidenceCandidate,
    EvidenceKind,
    EvidenceLedger,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import (
    AccessLabel,
    Clock,
    Contract,
    EvidenceId,
    ObjectId,
    PrincipalContext,
    RunId,
    SourceInstanceId,
    SystemClock,
    can_read,
)
from fyralis.objects import ObjectKind, ObjectRegistry
from fyralis.retrieval import PostgresRetrieval
from fyralis.tools import ArtifactRef, ToolResult


class DemoArtifact(Contract):
    evidence_id: EvidenceId
    revision: str


class DemoStep(Contract):
    key: str = Field(min_length=1, max_length=200)
    action: str = Field(min_length=1, max_length=2000)
    artifacts: tuple[DemoArtifact, ...] = Field(min_length=1, max_length=12)
    rationale: str = Field(min_length=1, max_length=2000)
    meaning: Literal[
        "observed_practice", "preference", "workaround", "inference", "reported_policy"
    ]
    omissions: tuple[str, ...] = Field(default=(), max_length=12)


class DemonstrationImport(Contract):
    command_id: str = Field(min_length=1, max_length=200)
    provider_object_id: ObjectId
    demonstrator_object_id: ObjectId
    scope: str = Field(min_length=1, max_length=2000)
    raw_evidence_id: EvidenceId
    raw_payload_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    steps: tuple[DemoStep, ...] = Field(min_length=1, max_length=64)
    corrects_evidence_id: EvidenceId | None = None
    correction: str | None = Field(default=None, min_length=1, max_length=4000)


class DemonstrationBasis(Contract):
    root_evidence_id: EvidenceId
    correction_evidence_ids: tuple[EvidenceId, ...] = Field(max_length=256)
    correction_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class TeachingStep(Contract):
    key: str = Field(min_length=1, max_length=200)
    action: str = Field(min_length=1, max_length=2000)
    artifact_indexes: tuple[int, ...] = Field(min_length=1, max_length=12)
    rationale: str = Field(min_length=1, max_length=2000)
    meaning: Literal[
        "observed_practice", "preference", "workaround", "inference", "reported_policy"
    ]
    omissions: tuple[str, ...] = Field(default=(), max_length=12)


class TeachingCapture(Contract):
    command_id: str = Field(min_length=1, max_length=200)
    provider_object_id: ObjectId
    demonstrator_object_id: ObjectId
    scope: str = Field(min_length=1, max_length=2000)
    narration: str = Field(min_length=1, max_length=8000)
    artifacts: tuple[ArtifactRef, ...] = Field(min_length=1, max_length=64)
    steps: tuple[TeachingStep, ...] = Field(min_length=1, max_length=64)
    action_command_ids: tuple[Annotated[str, Field(min_length=1, max_length=200)], ...] = Field(
        default=(), max_length=64
    )
    corrects_evidence_id: EvidenceId | None = None
    correction: str | None = Field(default=None, min_length=1, max_length=4000)


class DemonstrationService:
    def __init__(
        self,
        connect: Callable[[], Connection[Any]],
        *,
        retrieval: PostgresRetrieval,
        evidence: EvidenceLedger,
        authorize: Callable[[PrincipalContext, ObjectId], GoalDeclarationGrant | None],
        clock: Clock | None = None,
        read_artifact: Callable[[PrincipalContext, ArtifactRef], bytes] | None = None,
        capture_artifact: Callable[[PrincipalContext, ArtifactRef, bytes], Evidence] | None = None,
        read_action: Callable[[PrincipalContext, str], ToolResult] | None = None,
    ):
        self.connect, self.retrieval, self.evidence = connect, retrieval, evidence
        self.authorize, self.clock = authorize, clock or SystemClock()
        self.read_artifact, self.capture_artifact, self.read_action = (
            read_artifact,
            capture_artifact,
            read_action,
        )

    def capture(self, principal: PrincipalContext, request: TeachingCapture) -> EvidenceId:
        """Explicit Stop/import action; no recorder daemon and no client-authored proof hashes."""
        grant = self.authorize(principal, request.provider_object_id)
        if grant is None or grant.actor_object_id != request.demonstrator_object_id:
            raise PermissionError("Teaching requires its authenticated demonstrator")
        actor = ObjectRegistry(self.connect, self.evidence).get(
            principal.tenant_id, grant.actor_object_id, principal
        )
        if actor is None or actor.kind != ObjectKind.PERSON or self.read_artifact is None:
            raise PermissionError("Teaching source readers or authenticated Person are unavailable")
        if len(set(request.action_command_ids)) != len(request.action_command_ids):
            raise ValueError("Teaching action identities must be unique")
        if len({s.key for s in request.steps}) != len(request.steps) or any(
            len(set(s.artifact_indexes)) != len(s.artifact_indexes)
            or any(i < 0 or i >= len(request.artifacts) for i in s.artifact_indexes)
            for s in request.steps
        ):
            raise ValueError("Teaching steps require unique keys and exact artifact indexes")
        if {i for step in request.steps for i in step.artifact_indexes} != set(
            range(len(request.artifacts))
        ):
            raise ValueError("Every shared teaching artifact must be included in the step basis")
        artifacts = []
        for ref in request.artifacts:
            raw = self.read_artifact(principal, ref)
            if len(raw) != ref.byte_count or hashlib.sha256(raw).hexdigest() != ref.sha256:
                raise PermissionError("Teaching artifact bytes differ from their exact reference")
            if ref.evidence_id:
                item = self.evidence.get(
                    principal.tenant_id, EvidenceId(ref.evidence_id), principal
                )
                if item is None or item.stable_payload_digest != ref.payload_digest:
                    raise PermissionError("Teaching artifact native custody is unavailable")
            elif self.capture_artifact is not None:
                item = self.capture_artifact(principal, ref, raw)
                native = self.evidence.get(principal.tenant_id, item.evidence_id, principal)
                if item != native:
                    raise PermissionError("Teaching artifact capture must return native Evidence")
            else:
                raise PermissionError("Teaching artifact needs explicit installed native capture")
            artifacts.append(item)
        actions = []
        for command in request.action_command_ids:
            result = self.read_action(principal, command) if self.read_action else None
            if (
                result is None
                or result.command_id != command
                or result.status != "completed"
                or not can_read(result.access, principal)
            ):
                raise PermissionError(
                    "Teaching action requires an authorized completed native receipt"
                )
            actions.append(result.model_dump(mode="json"))
        content = json.dumps(
            {"capture": request.model_dump(mode="json"), "actions": actions}, sort_keys=True
        )
        if len(content.encode()) > 131072:
            raise ValueError("Teaching trace exceeds the bounded capture profile")
        source = SourceInstanceId("fyralis:human-company-demonstration-captures:v1")
        self.evidence.register_source(
            SourceDescriptor(
                tenant_id=principal.tenant_id,
                source_instance_id=source,
                descriptor_version=1,
                source_type="human_demonstration_capture",
                semantic_role="explicitly shared app trace",
                authority_notes=(
                    "Authenticated narration and native receipts; not execution authority"
                ),
                freshness_notes="Immutable explicit capture; not a background recording",
                revision_capability=RevisionCapability.IMMUTABLE_EVENT,
            )
        )
        command = (
            "teaching-capture:"
            + hashlib.sha256(
                f"{principal.tenant_id}:{principal.principal_id}:{request.command_id}".encode()
            ).hexdigest()
        )
        raw_item = self.evidence.append_for_identity(
            EvidenceCandidate(
                tenant_id=principal.tenant_id,
                source_instance_id=source,
                source_item_key=command,
                revision_key="capture-v1",
                kind=EvidenceKind.EVENT,
                content=content,
                author_locator="person-object:" + str(grant.actor_object_id),
                source_locator="fyralis://teaching-captures/" + command,
                access=AccessLabel(
                    tenant_id=principal.tenant_id,
                    required_compartments=principal.compartments | grant.required_compartments,
                ),
                attributes=(("authenticated_principal_id", str(principal.principal_id)),),
            ),
            command,
        ).evidence
        return self.submit(
            principal,
            DemonstrationImport(
                command_id=request.command_id,
                provider_object_id=request.provider_object_id,
                demonstrator_object_id=request.demonstrator_object_id,
                scope=request.scope,
                raw_evidence_id=raw_item.evidence_id,
                raw_payload_digest=raw_item.stable_payload_digest,
                steps=tuple(
                    DemoStep(
                        key=step.key,
                        action=step.action,
                        rationale=step.rationale,
                        meaning=step.meaning,
                        omissions=step.omissions,
                        artifacts=tuple(
                            DemoArtifact(
                                evidence_id=artifacts[i].evidence_id,
                                revision=artifacts[i].candidate.revision_key,
                            )
                            for i in step.artifact_indexes
                        ),
                    )
                    for step in request.steps
                ),
                corrects_evidence_id=request.corrects_evidence_id,
                correction=request.correction,
            ),
        )

    def read(self, principal: PrincipalContext, evidence_id: EvidenceId) -> DemonstrationImport:
        item = self.evidence.get(principal.tenant_id, evidence_id, principal)
        if (
            item is None
            or str(item.candidate.source_instance_id) != "fyralis:human-company-demonstrations:v1"
        ):
            raise PermissionError("Demonstration is unavailable")
        trace = DemonstrationImport.model_validate_json(item.candidate.content.split("\n", 1)[1])
        refs = (
            trace.raw_evidence_id,
            *(ref.evidence_id for step in trace.steps for ref in step.artifacts),
        )
        # A demonstration repeats the same originals across steps. Check their current
        # native visibility in one batch; never retain authorization across read boundaries.
        required = frozenset(refs)
        if (
            self.evidence.visible_ids(
                principal.tenant_id, tuple(sorted(required, key=str)), principal
            )
            != required
        ):
            raise PermissionError("Demonstration source access has changed")
        raw = self.evidence.get(principal.tenant_id, trace.raw_evidence_id, principal)
        if (
            raw is not None
            and raw.candidate.source_instance_id
            == "fyralis:human-company-demonstration-captures:v1"
        ):
            capture = TeachingCapture.model_validate_json(
                json.dumps(json.loads(raw.candidate.content)["capture"])
            )
            if self.read_artifact is None:
                raise PermissionError("Teaching artifact custody reader is unavailable")
            for ref in capture.artifacts:
                contents = self.read_artifact(principal, ref)
                if (
                    len(contents) != ref.byte_count
                    or hashlib.sha256(contents).hexdigest() != ref.sha256
                ):
                    raise PermissionError("Teaching artifact custody changed")
            for command in capture.action_command_ids:
                result = self.read_action(principal, command) if self.read_action else None
                if (
                    result is None
                    or result.command_id != command
                    or result.status != "completed"
                    or not can_read(result.access, principal)
                ):
                    raise PermissionError("Teaching action custody changed")
        if trace.corrects_evidence_id is not None:
            prior = self.evidence.get(principal.tenant_id, trace.corrects_evidence_id, principal)
            if prior is None:
                raise PermissionError("The corrected source is no longer accessible")
        return trace

    def _root(self, principal: PrincipalContext, evidence_id: EvidenceId) -> EvidenceId:
        seen = set()
        current = evidence_id
        for _ in range(257):
            if current in seen:
                raise ValueError("Demonstration correction lineage contains a cycle")
            seen.add(current)
            trace = self.read(principal, current)
            if trace.corrects_evidence_id is None:
                return current
            current = trace.corrects_evidence_id
        raise ValueError("Demonstration correction lineage exceeds its installed bound")

    def _basis_digest(
        self, principal: PrincipalContext, identifiers: tuple[EvidenceId, ...]
    ) -> str:
        pairs = []
        for identifier in sorted(identifiers, key=str):
            self.read(principal, identifier)
            item = self.evidence.get(principal.tenant_id, identifier, principal)
            if item is None:
                raise PermissionError("Demonstration basis is unavailable")
            pairs.append((str(identifier), item.stable_payload_digest))
        return hashlib.sha256(json.dumps(pairs, separators=(",", ":")).encode()).hexdigest()

    def basis(self, principal: PrincipalContext, evidence_id: EvidenceId) -> DemonstrationBasis:
        """Freeze the complete correction family, including concurrent/forked claims."""
        root = self._root(principal, evidence_id)
        with self.connect() as connection:
            rows = connection.execute(
                "WITH RECURSIVE family(evidence_id) AS ("
                " SELECT evidence_id FROM evidence.items WHERE tenant_id=%s AND evidence_id=%s"
                " UNION SELECT i.evidence_id FROM evidence.items i JOIN family f ON "
                "i.attributes @> jsonb_build_array("
                "jsonb_build_array('correction_of',f.evidence_id))"
                " WHERE i.tenant_id=%s AND i.source_instance_id=%s)"
                " SELECT evidence_id FROM family LIMIT 258",
                (
                    str(principal.tenant_id),
                    str(root),
                    str(principal.tenant_id),
                    "fyralis:human-company-demonstrations:v1",
                ),
            ).fetchall()
        if len(rows) > 257:
            raise ValueError("Demonstration correction family exceeds its installed bound")
        identifiers = tuple(sorted((EvidenceId(row[0]) for row in rows), key=str))
        return DemonstrationBasis(
            root_evidence_id=root,
            correction_evidence_ids=tuple(i for i in identifiers if i != root),
            correction_digest=self._basis_digest(principal, identifiers),
        )

    def authorize_basis(self, principal: PrincipalContext, basis: DemonstrationBasis) -> bool:
        """Historical custody only; newer correction claims do not erase earlier receipts."""
        try:
            identifiers = (basis.root_evidence_id, *basis.correction_evidence_ids)
            return (
                len(set(identifiers)) == len(identifiers)
                and all(self._root(principal, i) == basis.root_evidence_id for i in identifiers)
                and self._basis_digest(principal, identifiers) == basis.correction_digest
            )
        except (PermissionError, ValueError):
            return False

    def basis_is_current(self, principal: PrincipalContext, basis: DemonstrationBasis) -> bool:
        try:
            return (
                self.authorize_basis(principal, basis)
                and self.basis(principal, basis.root_evidence_id) == basis
            )
        except (PermissionError, ValueError):
            return False

    def submit(self, principal: PrincipalContext, request: DemonstrationImport) -> EvidenceId:
        grant = self.authorize(principal, request.provider_object_id)
        if grant is None or grant.actor_object_id != request.demonstrator_object_id:
            raise PermissionError("Demonstration requires its authenticated demonstrator and scope")
        raw = self.evidence.get(principal.tenant_id, request.raw_evidence_id, principal)
        if raw is None or raw.stable_payload_digest != request.raw_payload_digest:
            raise PermissionError("Original demonstration custody is absent or changed")
        if len({step.key for step in request.steps}) != len(request.steps):
            raise ValueError("Demonstration step keys must be unique")
        ids = {request.raw_evidence_id}
        for step in request.steps:
            for ref in step.artifacts:
                artifact = self.evidence.get(principal.tenant_id, ref.evidence_id, principal)
                if artifact is None or artifact.candidate.revision_key != ref.revision:
                    raise PermissionError(
                        "Demonstration artifact version is absent or inaccessible"
                    )
                ids.add(ref.evidence_id)
        if bool(request.corrects_evidence_id) != bool(request.correction):
            raise ValueError("A correction requires both its earlier trace and explanation")
        if request.corrects_evidence_id:
            prior = self.evidence.get(principal.tenant_id, request.corrects_evidence_id, principal)
            if (
                prior is None
                or str(prior.candidate.source_instance_id)
                != "fyralis:human-company-demonstrations:v1"
            ):
                raise PermissionError("The earlier demonstration is unavailable")
            prior_trace = self.read(principal, request.corrects_evidence_id)
            if prior_trace.provider_object_id != request.provider_object_id:
                raise PermissionError("A correction must retain the exact demonstrated provider")
            ids.add(request.corrects_evidence_id)
        digest = hashlib.sha256(request.model_dump_json().encode()).hexdigest()
        command = (
            "demonstration:"
            + hashlib.sha256(
                f"{principal.tenant_id}:{principal.principal_id}:{request.command_id}".encode()
            ).hexdigest()
        )
        snapshot = self.retrieval.freeze_snapshot(principal.tenant_id, principal, RunId(command))
        with self.connect() as connection:

            @contextmanager
            def borrowed() -> Iterator[Connection[Any]]:
                yield connection

            result = append_human_report(
                cast(Any, borrowed),
                connection,
                principal,
                grant,
                clock=self.clock,
                kind="demonstration",
                command=command,
                text="Attributed demonstration; one observed case, not execution authority.\n"
                + request.model_dump_json(),
                attributes=(
                    ("request_digest", digest),
                    ("actor_object_id", str(grant.actor_object_id)),
                    ("authenticated_principal_id", str(principal.principal_id)),
                    ("raw_evidence_id", str(request.raw_evidence_id)),
                    ("correction_of", str(request.corrects_evidence_id or "")),
                ),
                evidence_ids=tuple(sorted(ids, key=str)),
                object_ids=(request.provider_object_id, request.demonstrator_object_id),
                snapshot=snapshot,
            )
            if self.authorize(principal, request.provider_object_id) != grant:
                raise PermissionError("Demonstration permission changed during publication")
        return result.evidence.evidence_id
