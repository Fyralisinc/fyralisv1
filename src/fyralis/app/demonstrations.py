"""Explicitly shared walkthroughs enter the existing attributed Evidence path."""

import hashlib
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Annotated, Any, Literal, cast

from psycopg import Connection
from pydantic import Field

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
from fyralis.retrieval import PostgresRetrieval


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


class DemonstrationService:
    def __init__(
        self,
        connect: Callable[[], Connection[Any]],
        *,
        retrieval: PostgresRetrieval,
        evidence: EvidenceLedger,
        authorize: Callable[[PrincipalContext, ObjectId], GoalDeclarationGrant | None],
        clock: Clock | None = None,
    ):
        self.connect, self.retrieval, self.evidence = connect, retrieval, evidence
        self.authorize, self.clock = authorize, clock or SystemClock()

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
        if any(self.evidence.get(principal.tenant_id, ref, principal) is None for ref in refs):
            raise PermissionError("Demonstration source access has changed")
        if trace.corrects_evidence_id is not None:
            prior = self.evidence.get(principal.tenant_id, trace.corrects_evidence_id, principal)
            if prior is None:
                raise PermissionError("The corrected source is no longer accessible")
        return trace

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
