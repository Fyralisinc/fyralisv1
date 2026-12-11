"""Direct Goal admission and native Goal tools on the single Work executor.

Installation supplies no grants and starts no worker. Assessment uses the existing
authorized Goal reasoner, including its host provider/aggregate spending boundary.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import datetime
from typing import TYPE_CHECKING, Any, Literal, cast

from psycopg import Connection
from pydantic import Field

from fyralis.answering import QuestionAnsweringError
from fyralis.app.goal_gaps import GoalGapRead
from fyralis.app.goal_pursuit import GoalPursuitCoordinator
from fyralis.app.preparation import PreparationOrigin
from fyralis.evidence import (
    EvidenceCandidate,
    EvidenceKind,
    EvidenceLedger,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.execution import WorkConflict, WorkFrame, WorkInput, WorkNotFound, WorkWait
from fyralis.execution import GoalCompletionBasis, GoalCriterion
from fyralis.execution import PreparationRecipe
from fyralis.execution import (
    CompletionCheckTemplate,
    GoalCompletionPreparationContext,
    LiteralValue,
    PreparationCommand,
    PreparationFeedback,
    PreparationSlot,
    PreparationTemplate,
    ResourceSelector,
)
from fyralis.foundation import (
    AccessLabel,
    Contract,
    EvidenceId,
    ObjectId,
    PrincipalContext,
    SourceInstanceId,
    can_read,
)
from fyralis.semantic_loop import AuthorityBindingVersion, GoalVersion
from fyralis.tools import (
    ArtifactRef,
    ToolBinding,
    ToolContext,
    ToolInvocation,
    ToolRef,
    ToolResource,
    ToolResult,
    canonical_json,
)

if TYPE_CHECKING:
    from fyralis.app.company_work_installation import CompanyWorkInstallation
    from fyralis.app.compose import RuntimeApplication
    from fyralis.semantic_loop import DecisionVersion


READ = ToolRef(tool_id="goal.read", version=1)
ASSESS = ToolRef(tool_id="goal.assess", version=1)
VERIFY = ToolRef(tool_id="goal.verify", version=1)


class GoalCompletionChanged(WorkConflict):
    def __init__(self, message: str, *, target_changed: bool):
        super().__init__(message)
        self.target_changed = target_changed


def goal_completion_context(
    connect: Callable[[], Connection[Any]],
    p: PrincipalContext,
    goal_id: str,
    goal_version: str,
    *,
    read_work: Callable[[PrincipalContext, str], WorkFrame],
) -> tuple[str, tuple[str, ...]]:
    """Read the same actor's admitted terms, never a second Goal truth store."""
    with connect() as connection:
        row = connection.execute(
            "SELECT frame_json FROM tool_execution.work WHERE tenant_id=%s AND principal_id=%s "
            "AND frame_json::jsonb#>>'{request,goal_id}'=%s "
            "AND frame_json::jsonb#>>'{request,goal_version}'=%s "
            "AND frame_json::jsonb->'request'->'goal_completion' IS NOT NULL "
            "AND frame_json::jsonb->>'status' NOT IN ('cancelled','failed') "
            "ORDER BY updated_at DESC LIMIT 1",
            (str(p.tenant_id), str(p.principal_id), goal_id, goal_version),
        ).fetchone()
    if row is None:
        return "", ()
    frame = WorkFrame.model_validate_json(row[0])
    frame = read_work(p, frame.request.command_id)
    if not all(can_read(label, p) for label in frame.effective_labels()):
        return "", ()
    basis = frame.request.goal_completion
    assert basis is not None
    with connect() as connection:
        declared = connection.execute(
            "SELECT record FROM semantic_runs.goal_versions "
            "WHERE tenant_id=%s AND goal_id=%s AND version_id=%s",
            (str(p.tenant_id), goal_id, goal_version),
        ).fetchone()
    if declared is None:
        raise PermissionError("The admitted Goal declaration is unavailable")
    goal = GoalVersion.model_validate_json(canonical_json(declared[0]))
    terms = [str(e) for e in (*goal.operation_evidence_ids, *goal.supporting_evidence_ids)]
    terms.extend(e for c in basis.criteria for e in c.evidence_ids)
    sources = set(terms)
    for result in frame.results:
        if result.status != "completed" or result.command_id in frame.invalidated_commands:
            continue
        data = json.loads(result.data_json or "null")
        if isinstance(data, dict):
            sources.update(
                str(a["evidence_id"]) for a in data.get("artifacts", ()) if a.get("evidence_id")
            )
    sources.update(
        i.reference
        for i in frame.inputs
        if i.kind == "evidence" and i.key.startswith("provider-reply:")
    )
    priority = [
        *terms,
        *(
            i.reference
            for i in frame.inputs
            if i.kind == "evidence" and i.key.startswith("provider-reply:")
        ),
    ]
    ledger = EvidenceLedger(connect)
    observations: list[tuple[ToolResult, str]] = []
    for result in reversed(frame.results):
        if (
            result.status == "completed"
            and result.command_id not in frame.invalidated_commands
            and result.tool not in (READ, ASSESS, VERIFY)
        ):
            head = ledger.head(
                p.tenant_id, observation_source(frame.request.command_id), result.command_id
            )
            if head is not None:
                sources.add(str(head.evidence_id))
                observations.append((result, str(head.evidence_id)))
            approval = ledger.head(
                p.tenant_id,
                observation_source(frame.request.command_id),
                "approval:" + result.command_id,
            )
            if approval is not None:
                original = ledger.get(p.tenant_id, approval.evidence_id, p)
                if original is None:
                    raise PermissionError("Native approval source is inaccessible")
                receipt = GoalActionApproval.model_validate_json(original.candidate.content)
                sources.add(str(approval.evidence_id))
                sources.update(str(e) for e in receipt.basis_evidence_ids)
                priority.append(str(approval.evidence_id))
    seen: set[tuple[str, int, str | None]] = set()
    for result, evidence_id in observations:
        key = (result.tool.tool_id, result.tool.version, result.data_json)
        if key not in seen:
            seen.add(key)
            priority.append(evidence_id)
    return (
        "\nNative admitted completion basis (acceptance terms, never a grant):\n"
        + canonical_json({"digest": basis.digest(), "basis": basis.model_dump(mode="json")})
        + "\nAssess every admitted criterion with its exact completion_key "
        "and completion_statement. "
        "Set completion_basis_digest to the supplied digest. Keep the full Goal target covered; "
        "additional blockers/unknowns remain conditions. Do not omit a difficult criterion or "
        "infer success from a plan, sent message, artifact existence or Work status. Cite actual "
        "original results and any required authenticated acceptance. "
        "Work-authored plans and reports cannot add acceptance terms. "
        "This response is the current Goal assessment; "
        "goal.verify checks this assessment afterwards. Do not require a previous Goal "
        "assessment or goal.verify result to produce this assessment. Preserve independently "
        "required approvals and business verification.\n",
        tuple(dict.fromkeys((*priority, *sorted(sources)))),
    )


def observation_source(work_id: str) -> SourceInstanceId:
    return SourceInstanceId("goal-work-results:" + hashlib.sha256(work_id.encode()).hexdigest())


class GoalWorkInput(Contract):
    resource_id: str = Field(min_length=1, max_length=200)
    work_id: str = Field(min_length=1, max_length=200)


class GoalWorkOutput(Contract):
    # Old saved outputs remain readable; only the complete current projection is fresh.
    projection_version: Literal[1, 2] = 1
    goal_id: str
    goal_version: str
    basis_digest: str
    assessment_id: str | None
    freshness: str
    achieved: bool
    context_json: str


class GoalActionBasis(Contract):
    work_id: str
    basis: str
    action: ToolInvocation
    authority: AuthorityBindingVersion
    expires_at: datetime
    inputs: tuple[WorkInput, ...]
    results: tuple[ToolResult, ...]


class GoalActionApproval(Contract):
    kind: Literal["native_goal_action_approval"] = "native_goal_action_approval"
    version: Literal[1] = 1
    work_id: str
    goal_id: str
    goal_version: str
    basis_digest: str
    action: ToolInvocation
    approval_frame_version: int = Field(ge=1)
    decision_id: str
    decision_version: int = Field(ge=1)
    authority_binding_id: str
    authority_binding_version: int = Field(ge=1)
    approved_by: ObjectId
    committed_via_delegation_id: str | None
    approved_at: datetime
    approved_artifacts: tuple[ArtifactRef, ...]
    basis_evidence_ids: tuple[EvidenceId, ...]


class GoalWorkService(GoalPursuitCoordinator):
    def __init__(self, host: CompanyWorkInstallation, runtime: RuntimeApplication, scope: str):
        if scope not in host.artifacts.workspaces:
            raise ValueError("Goal execution needs an explicitly installed workspace scope")
        self.host, self.runtime, self.scope = host, runtime, scope

    def basis(self, p: PrincipalContext, goal_id: str) -> GoalCompletionBasis:
        view = self.runtime.goal_gaps.get(p, goal_id, include_connections=False)
        goal, gap = view.goal, view.current_gap
        if goal.status != "active":
            raise PermissionError("Only an active Goal can admit new work")
        sources = tuple(str(e) for e in goal.supporting_evidence_ids)
        if not sources:
            sources = tuple(str(e) for e in goal.operation_evidence_ids)
        criteria = (
            tuple(
                GoalCriterion(
                    key=f"criterion:{index}",
                    statement=(c.label + ": " + c.summary)[:4000],
                    evidence_ids=c.evidence_ids,
                    initial_status=c.status,
                )
                for index, c in enumerate(gap.conditions, 1)
            )
            if gap.freshness == "current" and gap.conditions
            else (
                GoalCriterion(
                    key="criterion:1", statement=goal.desired_state, evidence_ids=sources
                ),
            )
        )
        return GoalCompletionBasis(
            goal_id=goal.goal_id,
            goal_version=goal.version_id,
            desired_state=goal.desired_state,
            assessment_id=gap.assessment_id if gap.freshness == "current" else None,
            approval_bindings=self.host.goal_completion_approvals,
            criteria=criteria,
        )

    def _input(self, p: PrincipalContext, basis: GoalCompletionBasis) -> WorkInput:
        evidence, objects = self._assessment_sources(p, basis.assessment_id)
        evidence.update(EvidenceId(e) for c in basis.criteria for e in c.evidence_ids)
        return WorkInput(
            key="goal-completion:" + basis.goal_id,
            kind="goal",
            reference=basis.goal_id,
            version=basis.goal_version,
            content_json=basis.model_dump_json(),
            access=self._source_label(p, evidence, objects),
        )

    def _assessment_sources(
        self, p: PrincipalContext, assessment_id: str | None
    ) -> tuple[set[EvidenceId], set[ObjectId]]:
        if assessment_id is None:
            return set(), set()
        gaps = self.runtime.goal_gaps
        assessment = gaps._store.get_assessment(p, assessment_id)
        if assessment is None:
            raise PermissionError("Goal assessment source custody is unavailable")
        try:
            gaps.reauthorize_assessment(p, assessment, current=False)
        except QuestionAnsweringError as error:
            raise PermissionError("Goal assessment source custody changed") from error
        receipt = assessment.released.receipt
        return set(receipt.evidence_ids), set(receipt.object_ids)

    def _source_label(
        self, p: PrincipalContext, evidence: set[EvidenceId], objects: set[ObjectId]
    ) -> AccessLabel:
        """A portable Work label cannot encode a named-document-only entitlement."""
        assert self.host.evidence is not None
        originals = self.host.evidence.get_many(p.tenant_id, tuple(evidence), p)
        if {e.evidence_id for e in originals} != evidence:
            raise PermissionError("Goal context sources are inaccessible")
        with self.host.connect() as connection:
            hidden_object = connection.execute(
                "SELECT 1 FROM unnest(%s::text[]) AS item(object_id) "
                "WHERE NOT objects.identity_visible(%s,item.object_id,'',%s) LIMIT 1",
                (list(objects), str(p.tenant_id), sorted(p.compartments)),
            ).fetchone()
            hidden_source = connection.execute(
                "SELECT 1 FROM unnest(%s::text[]) AS item(evidence_id) "
                "WHERE NOT evidence.current_document_evidence_visible(%s,item.evidence_id,'',%s) "
                "LIMIT 1",
                (list(evidence), str(p.tenant_id), sorted(p.compartments)),
            ).fetchone()
        if hidden_object or hidden_source:
            raise PermissionError("Work cannot preserve named-document-only source access")
        return AccessLabel(
            tenant_id=p.tenant_id,
            required_compartments=p.compartments.union(
                *(e.candidate.access.required_compartments for e in originals)
            ),
        )

    def _output_labels(
        self, ctx: ToolContext, args: Contract, output: Contract
    ) -> tuple[AccessLabel, ...]:
        """Reauthorize the exact historical payload, independently of currentness."""
        value = cast(GoalWorkOutput, output)
        data = json.loads(value.context_json)
        goal = GoalVersion.model_validate_json(canonical_json(data["goal"]))
        gap = GoalGapRead.model_validate_json(canonical_json(data["gap"]))
        evidence, objects = self._assessment_sources(ctx.principal, value.assessment_id)
        evidence.update(goal.supporting_evidence_ids)
        objects.update(
            (goal.owner_object_id, *goal.grounded_object_ids, *goal.contextual_object_ids)
        )
        for reply in gap.clarification_replies:
            evidence.add(reply.evidence_id)
            objects.add(reply.actor_object_id)
        for row in data.get("decision_authorities", ()):
            authority = AuthorityBindingVersion.model_validate_json(canonical_json(row))
            evidence.update(authority.basis_evidence_ids)
            objects.add(authority.subject_object_id)
        for row in data.get("committed_decisions", ()):
            decision = self.runtime.decision_service.get(ctx.principal, row["decision_id"])
            evidence.update(decision.basis_evidence_ids)
            if row.get("evidence_id"):
                evidence.add(EvidenceId(row["evidence_id"]))
        for row in data.get("action_approvals", ()):
            approval = GoalActionApproval.model_validate_json(canonical_json(row))
            evidence.update(approval.basis_evidence_ids)
            objects.add(approval.approved_by)
        labels: list[AccessLabel] = []
        for row in data.get("related_work", ()):
            job = self.host.work.read(ctx.principal, row["work_id"])
            evidence.update(EvidenceId(i.reference) for i in job.inputs if i.kind == "evidence")
            labels.extend(job.effective_labels())
        labels.append(self._source_label(ctx.principal, evidence, objects))
        return tuple(dict.fromkeys(labels))

    def authorize_input(self, p: PrincipalContext, item: WorkInput) -> bool:
        try:
            basis = GoalCompletionBasis.model_validate_json(item.content_json)
            self.runtime.goal_gaps.read_goal(p, basis.goal_id)
            return item == self._input(p, basis)
        except (ValueError, PermissionError):
            return False

    def input_is_current(self, p: PrincipalContext, item: WorkInput) -> bool:
        if not self.authorize_input(p, item):
            return False
        goal = self.runtime.goal_gaps.read_goal(p, item.reference)
        return goal.version_id == item.version and goal.status == "active"

    def origin(
        self, p: PrincipalContext, command: PreparationCommand, *, current: bool
    ) -> PreparationOrigin:
        context = command.context
        if not isinstance(context, GoalCompletionPreparationContext):
            raise ValueError("Direct Goal work needs its native completion origin")
        basis = context.basis
        goal = self.runtime.goal_gaps.read_goal(p, basis.goal_id)
        if current and (goal.version_id != basis.goal_version or goal.status != "active"):
            raise PermissionError("The admitted Goal changed")
        if current and self.basis(p, basis.goal_id) != basis:
            raise PermissionError("Goal acceptance changed before admission")
        return PreparationOrigin(None, inputs=(self._input(p, basis),))

    def recipe(
        self, p: PrincipalContext, command: PreparationCommand, *, current: bool
    ) -> PreparationRecipe | PreparationFeedback:
        origin = self.origin(p, command, current=current)
        allowed = self.host.host_authority(p, command)
        if allowed is None or not {READ, ASSESS, VERIFY} <= set(allowed.tools):
            return PreparationFeedback(
                status="denied", message="Install the reviewed Goal tools and scope."
            )
        context = command.context
        assert isinstance(context, GoalCompletionPreparationContext)
        if context.basis.approval_bindings != self.host.goal_completion_approvals:
            return PreparationFeedback(
                status="denied", message="Goal approval policy changed; obtain a new admission."
            )
        selector = ResourceSelector(slot="workspace")
        return PreparationRecipe(
            PreparationTemplate(
                slots=(
                    PreparationSlot(key="workspace", type="reference", reference_kind="workspace"),
                    PreparationSlot(key="work_id", type="string"),
                ),
                resources=(selector,),
                checks=(
                    CompletionCheckTemplate(
                        key="goal-achieved",
                        description="Verify every admitted criterion against current originals.",
                        tool=VERIFY,
                        pointer="/achieved",
                        expected=LiteralValue(value=True),
                        resources=(selector,),
                    ),
                ),
            ),
            inputs=origin.inputs,
            locked_values={"workspace": self.scope, "work_id": command.command_id},
            extra_tools=allowed.tools,
            extra_resource_ids=allowed.resource_ids,
            goal_completion=context.basis,
        )

    def start(
        self,
        p: PrincipalContext,
        question_run_id: str,
        instruction: str,
        goal_id: str,
        expected_version: str | None,
    ) -> WorkFrame | PreparationFeedback:
        view = self.runtime.goal_gaps.get(p, goal_id, include_connections=False)
        if expected_version is not None and view.goal.version_id != expected_version:
            return PreparationFeedback(
                status="needs_clarification",
                message="The Goal changed. Read its current version before starting.",
            )
        work_id = (
            "goal-work:"
            + hashlib.sha256(
                canonical_json(
                    [str(p.tenant_id), str(p.principal_id), goal_id, view.goal.version_id]
                ).encode()
            ).hexdigest()
        )
        # Only native, provider-free preparation runs inside this admission lock.
        with self.host.connect() as connection:
            connection.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (work_id,))
            try:
                prior = self.host.work.read(p, work_id)
            except WorkNotFound:
                pass
            else:
                if not self.host.work.authorize(p, prior.request):
                    raise PermissionError("Existing Goal work has no current execution authority")
                return prior  # Starting again never resumes pauses or replenishes limits.
            basis = self.basis(p, goal_id)
            return self.host.work.prepare_command(
                p,
                PreparationCommand(
                    command_id=work_id,
                    instruction=instruction,
                    outcome=basis.desired_state,
                    context=GoalCompletionPreparationContext(
                        question_run_id=question_run_id, basis=basis
                    ),
                    values={"workspace": self.scope, "work_id": work_id},
                ),
            )

    def _frame(self, ctx: ToolContext, args: GoalWorkInput) -> WorkFrame:
        frame = self.host.work.read_source_custody(ctx.principal, args.work_id)
        if args.resource_id != self.scope or frame.request.goal_completion is None:
            raise PermissionError("Choose this admitted Goal work and its installed scope")
        if not self.host.work.authorize(ctx.principal, frame.request):
            raise PermissionError("Goal execution authority changed")
        return frame

    def output(
        self, p: PrincipalContext, frame: WorkFrame, *, include_related: bool = False
    ) -> GoalWorkOutput:
        basis = frame.request.goal_completion
        assert basis is not None
        view = self.runtime.goal_gaps.get(p, basis.goal_id, include_connections=False)
        gap = view.current_gap
        keyed = {c.completion_key: c for c in gap.conditions if c.completion_key is not None}
        achieved = (
            view.goal.version_id == basis.goal_version
            and view.goal.status == "active"
            and gap.freshness == "current"
            and bool(gap.conditions)
            and gap.completion_basis_digest == basis.digest()
            and set(keyed) == {c.key for c in basis.criteria}
            and len(keyed) == sum(c.completion_key is not None for c in gap.conditions)
            and all(c.status == "satisfied" for c in gap.conditions)
            and all(keyed[c.key].completion_statement == c.statement for c in basis.criteria)
            and all(
                c.initial_status == "satisfied"
                or not set(keyed[c.key].evidence_ids) <= set(c.evidence_ids)
                for c in basis.criteria
            )
            and self.observations_current(
                p, frame, tuple(e for c in gap.conditions for e in c.evidence_ids)
            )
        )
        related: dict[str, Any] = {}
        if include_related:
            with self.host.connect() as connection:
                ids = connection.execute(
                    "SELECT work_id FROM tool_execution.work "
                    "WHERE tenant_id=%s AND principal_id=%s "
                    "AND frame_json::jsonb#>>'{request,goal_id}'=%s AND work_id<>%s "
                    "ORDER BY work_id LIMIT 21",
                    (
                        str(p.tenant_id),
                        str(p.principal_id),
                        basis.goal_id,
                        frame.request.command_id,
                    ),
                ).fetchall()
            jobs = []
            complete = len(ids) <= 20
            for (work_id,) in ids[:20]:
                try:
                    job = self.host.work.read(p, work_id)
                except (PermissionError, WorkNotFound):
                    complete = False
                    continue
                jobs.append(
                    {
                        "work_id": work_id,
                        "status": job.status,
                        "outcome": job.request.outcome,
                        "goal_version": job.request.goal_version,
                        "deadline": job.request.deadline.isoformat(),
                        "completion_commands": job.completion_commands,
                    }
                )
            related = {
                "related_work": jobs,
                "related_work_complete": complete,
                "decision_authorities": [
                    a.model_dump(mode="json")
                    for a in self.runtime.decision_service.available_authorities(p, basis.goal_id)
                ],
                "committed_decisions": self.runtime.decision_service.committed_updates_for_goal(
                    p, basis.goal_id
                ),
                "action_approvals": [
                    approval.model_dump(mode="json")
                    for result in frame.results
                    if result.status == "completed"
                    and result.command_id not in frame.invalidated_commands
                    and (approval := self._approval_receipt(p, frame, result)) is not None
                ],
            }
        return GoalWorkOutput(
            projection_version=2,
            goal_id=basis.goal_id,
            goal_version=basis.goal_version,
            basis_digest=basis.digest(),
            assessment_id=gap.assessment_id,
            freshness=gap.freshness,
            achieved=achieved,
            context_json=canonical_json(
                {
                    "basis": basis.model_dump(mode="json"),
                    "goal": view.goal.model_dump(mode="json"),
                    "gap": gap.model_dump(mode="json"),
                    **related,
                }
            ),
        )

    def bindings(self) -> tuple[ToolBinding, ...]:
        def resolve(ctx: ToolContext, value: Contract) -> tuple[ToolResource, ...]:
            args = cast(GoalWorkInput, value)
            self._frame(ctx, args)
            return (
                ToolResource(
                    connection_id=self.host.connection_id,
                    resource_id=self.scope,
                    role="input",
                    label=self.host.artifacts.label(ctx.principal, self.scope),
                ),
            )

        def read(ctx: ToolContext, args: Contract) -> GoalWorkOutput:
            args = cast(GoalWorkInput, args)
            return self.output(ctx.principal, self._frame(ctx, args))

        def read_goal(ctx: ToolContext, args: Contract) -> GoalWorkOutput:
            return self.output(
                ctx.principal, self._frame(ctx, cast(GoalWorkInput, args)), include_related=True
            )

        def assess(ctx: ToolContext, args: Contract) -> GoalWorkOutput:
            args = cast(GoalWorkInput, args)
            frame = self._frame(ctx, args)
            basis = frame.request.goal_completion
            assert basis is not None
            ctx.check_dispatch()
            refresh = self.runtime.goal_gaps.request_refresh(
                ctx.principal,
                basis.goal_id,
                ctx.command_id,
                expected_goal_version_id=basis.goal_version,
            )
            self.observe(ctx.principal, frame)
            self.runtime.goal_gaps.run_refresh(ctx.principal, refresh.refresh_id)
            return self.output(ctx.principal, frame)

        def current(ctx: ToolContext, args: Contract, output: Contract) -> bool:
            args = cast(GoalWorkInput, args)
            return self.output(ctx.principal, self._frame(ctx, args)) == output

        def identity_current(ctx: ToolContext, args: Contract, output: Contract) -> bool:
            args = cast(GoalWorkInput, args)
            output = cast(GoalWorkOutput, output)
            if output.projection_version != 2:
                return False
            basis = self._frame(ctx, args).request.goal_completion
            assert basis is not None
            goal = self.runtime.goal_gaps.read_goal(ctx.principal, basis.goal_id)
            return (
                goal.version_id == basis.goal_version
                and goal.status == "active"
                and output.basis_digest == basis.digest()
            )

        return tuple(
            ToolBinding(
                ref,
                description,
                "read",
                self.host.connection_id,
                GoalWorkInput,
                GoalWorkOutput,
                resolve,
                invoke,
                output_is_current=current if ref == VERIFY else identity_current,
                authoritative_output_currentness=ref == VERIFY,
                output_labels=self._output_labels,
            )
            for ref, description, invoke in (
                (
                    READ,
                    "Read Goal, criteria, related Work, remaining conditions, authority "
                    "and exact native action approvals",
                    read_goal,
                ),
                (ASSESS, "Reassess Goal against original evidence and admitted criteria", assess),
                (VERIFY, "Verify all admitted Goal criteria; false means work remains", read),
            )
        )

    def observe(self, p: PrincipalContext, frame: WorkFrame) -> None:
        """Publish native readbacks as normal Evidence for Goal reassessment, not a verdict."""
        ledger = self.runtime.evidence
        source = observation_source(frame.request.command_id)
        ledger.register_source(
            SourceDescriptor(
                tenant_id=p.tenant_id,
                source_instance_id=source,
                descriptor_version=1,
                source_type="work_result",
                semantic_role="Native action readback for Goal assessment",
                authority_notes="Operation custody only; no business acceptance or new authority",
                freshness_notes="Final verification rechecks native result and artifact revisions",
                revision_capability=RevisionCapability.IMMUTABLE_EVENT,
            )
        )
        invocations = {i.command_id: i for i in frame.invocations}
        for result in frame.results:
            if (
                result.status != "completed"
                or result.command_id in frame.invalidated_commands
                or result.tool in (READ, ASSESS, VERIFY)
            ):
                continue
            self._observe_approval(p, frame, result)
            if ledger.head(p.tenant_id, source, result.command_id) is not None:
                continue
            self.host.dispatcher.reauthorize(
                p,
                invocations[result.command_id],
                resource_ids=frame.request.resource_ids,
                result=result,
            )
            data = json.loads(result.data_json or "null")
            originals = []
            if isinstance(data, dict):
                for value in data.get("artifacts", ()):
                    ref = ArtifactRef.model_validate(value)
                    if ref.media_type in {
                        "text/plain",
                        "text/markdown",
                        "application/json",
                        "text/csv",
                    }:
                        raw = self.host.artifacts.read(p, ref)
                        if len(raw) <= 400000:
                            originals.append(
                                {
                                    "artifact": ref.model_dump(mode="json"),
                                    "complete": True,
                                    "text": raw.decode("utf-8"),
                                }
                            )
            checks = tuple(
                c
                for c in frame.request.checks
                if c.tool == result.tool and c.equals_json is not None
            )
            verified = result.command_id in frame.completion_commands and (
                result.command_id in frame.verified_checks.values()
                if any(check.exact_write is not None for check in checks)
                else bool(checks)
            )
            content = canonical_json(
                {
                    "work_id": frame.request.command_id,
                    "work_status": frame.status,
                    "completion_commands": list(frame.completion_commands),
                    "goal_step": frame.request.goal_step.model_dump(mode="json")
                    if frame.request.goal_step
                    else None,
                    "record_role": "native_verification" if verified else "execution_record",
                    "result": result.model_dump(mode="json"),
                    "originals": originals,
                }
            )
            ledger.append(
                EvidenceCandidate(
                    tenant_id=p.tenant_id,
                    source_instance_id=source,
                    source_item_key=result.command_id,
                    revision_key=hashlib.sha256(content.encode()).hexdigest(),
                    kind=EvidenceKind.EVENT,
                    content=content,
                    source_locator="fyralis-work:" + result.command_id,
                    author_locator="fyralis:native-work-result:v1",
                    access=AccessLabel(
                        tenant_id=p.tenant_id,
                        required_compartments=p.compartments
                        | frozenset().union(
                            *(label.required_compartments for label in frame.effective_labels())
                        ),
                    ),
                ),
                "goal-observation:" + result.command_id,
            )

    def _approval_receipt(
        self, p: PrincipalContext, frame: WorkFrame, result: ToolResult | ToolInvocation
    ) -> GoalActionApproval | None:
        """Read the actual consumed Decision for this undispatched action from its journal."""
        basis = frame.request.goal_step or frame.request.goal_completion
        if basis is None or result.tool.tool_id not in basis.approval_bindings:
            return None
        with self.host.connect() as connection:
            row = connection.execute(
                "SELECT intent_json,result_json FROM tool_execution.work_commands "
                "WHERE tenant_id=%s AND principal_id=%s AND work_id=%s "
                "AND intent_json::jsonb->>'kind'='native_decision' "
                "AND result_json::jsonb#>>'{pending,command_id}'=%s "
                "AND NOT EXISTS (SELECT 1 FROM jsonb_array_elements("
                "result_json::jsonb->'results') r WHERE r->>'command_id'=%s) "
                "ORDER BY (result_json::jsonb->>'version')::bigint DESC LIMIT 1",
                (
                    str(p.tenant_id),
                    str(p.principal_id),
                    frame.request.command_id,
                    result.command_id,
                    result.command_id,
                ),
            ).fetchone()
        if row is None:
            return None
        intent = json.loads(row[0])
        approved = self.host.work.store.read_approval_basis(row[1])
        decision = self.runtime.decision_service.get(p, intent["decision_id"])
        if (
            decision.version != intent["version"]
            or decision.status != "committed"
            or decision.chosen_option_id != "approve"
            or decision.committed_at is None
            or decision.committed_by is None
            or approved.request != frame.request
        ):
            return None
        prefix = "Exact action and result basis: "
        constraints = [c.removeprefix(prefix) for c in decision.constraints if c.startswith(prefix)]
        if len(constraints) != 1:
            return None
        frozen = constraints[0]
        capture = GoalActionBasis.model_validate_json(frozen)
        action = next((i for i in frame.invocations if i.command_id == result.command_id), None)
        if (
            decision.decision_id != "work-decision:" + hashlib.sha256(frozen.encode()).hexdigest()
            or capture.work_id != frame.request.command_id
            or capture.basis != basis.digest()
            or capture.action != action
            or capture.action != approved.pending
            or capture.inputs != approved.inputs
            # The decision and its consumed command pin the issued basis. Live
            # adapter wiring cannot change which parallel results it included.
            or any(
                saved not in approved.results or saved.command_id in approved.invalidated_commands
                for saved in capture.results
            )
            or capture.expires_at != frame.request.deadline
            or not decision.committed_at
            <= (result.observed_at if isinstance(result, ToolResult) else self.host.clock.now())
            < capture.expires_at
            or decision.authority_binding_id != basis.approval_bindings[result.tool.tool_id]
            or capture.authority.binding_id != decision.authority_binding_id
            or capture.authority.version != decision.authority_binding_version
        ):
            return None
        feedback = self.runtime.decision_service._decisions.feedback_evidence_id(p, decision)
        if feedback is None:
            return None
        artifacts = {}
        for original in capture.results:
            data = json.loads(original.data_json or "null")
            for value in data.get("artifacts", ()) if isinstance(data, dict) else ():
                ref = ArtifactRef.model_validate_json(canonical_json(value))
                artifacts[canonical_json(value)] = ref
        evidence = {feedback, *decision.basis_evidence_ids, *capture.authority.basis_evidence_ids}
        return GoalActionApproval(
            work_id=capture.work_id,
            goal_id=basis.goal_id,
            goal_version=basis.goal_version,
            basis_digest=basis.digest(),
            action=capture.action,
            approval_frame_version=approved.version,
            decision_id=decision.decision_id,
            decision_version=decision.version,
            authority_binding_id=decision.authority_binding_id,
            authority_binding_version=capture.authority.version,
            approved_by=decision.committed_by,
            committed_via_delegation_id=decision.committed_via_delegation_id,
            approved_at=decision.committed_at,
            approved_artifacts=tuple(artifacts.values()),
            basis_evidence_ids=tuple(sorted(evidence)),
        )

    def approval_change_xids(self, p: PrincipalContext, frame: WorkFrame) -> tuple[int, ...]:
        """Only the exact consumed action approvals are this intervention's own changes."""
        from fyralis.semantic_loop import goal_digest

        # A blocked delivery still consumed its exact Decision. Its commit does
        # not become a foreign input change when the action needs correction.
        actions: tuple[ToolResult | ToolInvocation, ...] = (
            *frame.results,
            *((frame.pending,) if frame.pending is not None else ()),
        )
        keys = [
            "decision-feedback:"
            + goal_digest([str(p.tenant_id), receipt.decision_id, receipt.decision_version])[:32]
            for action in actions
            if (receipt := self._approval_receipt(p, frame, action)) is not None
        ]
        if not keys:
            return ()
        with self.host.connect() as connection:
            return tuple(
                row[0]
                for row in connection.execute(
                    "SELECT producer_xid FROM semantic_runs.goal_gap_changes "
                    "WHERE tenant_id=%s AND producer_key=ANY(%s) "
                    "AND event_kind='decision_committed'",
                    (str(p.tenant_id), keys),
                ).fetchall()
            )

    def _observe_approval(self, p: PrincipalContext, frame: WorkFrame, result: ToolResult) -> None:
        key = "approval:" + result.command_id
        source, ledger = observation_source(frame.request.command_id), self.runtime.evidence
        if ledger.head(p.tenant_id, source, key) is not None:
            return
        receipt = self._approval_receipt(p, frame, result)
        if receipt is None:
            return
        label = self._source_label(p, set(receipt.basis_evidence_ids), {receipt.approved_by})
        content = receipt.model_dump_json()
        ledger.append(
            EvidenceCandidate(
                tenant_id=p.tenant_id,
                source_instance_id=source,
                source_item_key=key,
                revision_key=hashlib.sha256(content.encode()).hexdigest(),
                kind=EvidenceKind.EVENT,
                content=content,
                source_locator="fyralis-work:" + key,
                author_locator="fyralis:native-goal-action-approval:v1",
                access=AccessLabel(
                    tenant_id=p.tenant_id,
                    required_compartments=(
                        label.required_compartments
                        | frozenset().union(
                            *(v.required_compartments for v in frame.effective_labels())
                        )
                    ),
                ),
            ),
            "goal-observation:" + key,
        )

    def observations_current(
        self, p: PrincipalContext, frame: WorkFrame, ids: tuple[str, ...]
    ) -> bool:
        invocations = {i.command_id: i for i in frame.invocations}
        results = {r.command_id: r for r in frame.results}
        wanted = tuple(EvidenceId(i) for i in set(ids))
        originals = self.runtime.evidence.get_many(p.tenant_id, wanted, p)
        if len(originals) != len(wanted):
            return False
        for item in originals:
            if item.candidate.source_instance_id != observation_source(frame.request.command_id):
                continue
            value = json.loads(item.candidate.content)
            if value.get("kind") == "native_goal_action_approval":
                receipt = GoalActionApproval.model_validate_json(item.candidate.content)
                result = results.get(receipt.action.command_id)
                if (
                    result is None
                    or item.candidate.source_item_key != "approval:" + receipt.action.command_id
                    or result.command_id in frame.invalidated_commands
                    or self._approval_receipt(p, frame, result) != receipt
                    or any(
                        not self.host.artifacts.is_current(p, ref)
                        for ref in receipt.approved_artifacts
                    )
                ):
                    return False
                for ref in receipt.approved_artifacts:
                    self.host.artifacts.read(p, ref)
                continue
            result = results.get(item.candidate.source_item_key)
            if (
                result is None
                or result.command_id in frame.invalidated_commands
                or value["result"] != result.model_dump(mode="json")
            ):
                return False
            if not self.host.dispatcher.result_is_current(
                p, invocations[result.command_id], result
            ):
                return False
            for original in value["originals"]:
                ref = ArtifactRef.model_validate(original["artifact"])
                if (
                    not self.host.artifacts.is_current(p, ref)
                    or self.host.artifacts.read(p, ref).decode("utf-8") != original["text"]
                ):
                    return False
        return True

    def install(self) -> None:
        from fyralis.app.goal_verification_recovery import compiled_verification

        self.install_pursuits()
        self.runtime.goal_gaps.completion_context_reader = lambda p, g, v: goal_completion_context(
            self.host.connect, p, g, v, read_work=self.host.work.read
        )
        preparation = self.host.preparation
        preparation.goal_completion = self
        preparation.origins["goal_completion"] = lambda p, c: self.origin(p, c, current=True)
        preparation.historical_origins["goal_completion"] = lambda p, c: self.origin(
            p, c, current=False
        )
        self.host.work.prepare_goal = self.start_pursuit
        self.host.work.compiled_verification = lambda p, f: compiled_verification(self, p, f)
        prior_complete = self.host.work.store.before_complete

        def complete(
            connection: Connection[Any], p: PrincipalContext, frame: WorkFrame
        ) -> WorkFrame:
            if frame.request.goal_completion is not None:
                try:
                    self.fence_completion(connection, p, frame)
                except GoalCompletionChanged as error:
                    stale = tuple(r.command_id for r in frame.results if r.tool in (ASSESS, VERIFY))
                    frame = frame.model_copy(
                        update={
                            "status": "needs_attention" if error.target_changed else "running",
                            "phase": "idle",
                            "completion_commands": (),
                            "invalidated_commands": tuple(
                                dict.fromkeys((*frame.invalidated_commands, *stale))
                            ),
                            "plan_needs_revision": True,
                            "messages": (*frame.messages, str(error)),
                        }
                    )
            if prior_complete is not None:
                frame = prior_complete(connection, p, frame)
            return frame

        self.host.work.store.before_complete = complete
        previous = self.host.work.runner.action_decision
        self.host.work.runner.action_decision = lambda p, f: (
            self.action_decision(p, f)
            if f.request.goal_completion is not None or f.request.goal_step is not None
            else previous(p, f)
            if previous is not None
            else None
        )
        additions = self.bindings()
        for binding in additions:
            self.host.dispatcher.register(binding)
        self.host.bindings = (*self.host.bindings, *additions)

    def fence_completion(
        self, connection: Connection[Any], p: PrincipalContext, frame: WorkFrame
    ) -> None:
        from fyralis.answering import gap_principal_digest

        basis = frame.request.goal_completion
        assert basis is not None
        proofs = [
            GoalWorkOutput.model_validate_json(r.data_json)
            for r in frame.results
            if r.tool == VERIFY
            and r.status == "completed"
            and r.command_id in frame.completion_commands
            and r.command_id not in frame.invalidated_commands
            and r.data_json is not None
        ]
        proof = next(
            (
                r
                for r in proofs
                if r.achieved
                and r.basis_digest == basis.digest()
                and r.goal_id == basis.goal_id
                and r.goal_version == basis.goal_version
            ),
            None,
        )
        if proof is None:
            raise WorkConflict("Completion needs the native proof for this exact Goal and criteria")
        goal = connection.execute(
            "SELECT v.version_id,v.record->>'status' FROM semantic_runs.goal_entries e "
            "JOIN semantic_runs.goal_versions v ON v.tenant_id=e.tenant_id "
            "AND v.goal_id=e.goal_id AND v.version=e.current_version "
            "WHERE e.tenant_id=%s AND e.goal_id=%s FOR SHARE OF e",
            (str(p.tenant_id), basis.goal_id),
        ).fetchone()
        gap = connection.execute(
            "SELECT latest_assessment_id,requested_generation=completed_generation "
            "FROM semantic_runs.goal_gap_views WHERE tenant_id=%s AND goal_id=%s "
            "AND principal_digest=%s FOR SHARE",
            (str(p.tenant_id), basis.goal_id, gap_principal_digest(p)),
        ).fetchone()
        if goal != (basis.goal_version, "active"):
            raise GoalCompletionChanged(
                "The Goal target changed; stop and obtain a new admission.", target_changed=True
            )
        if gap != (proof.assessment_id, True):
            raise GoalCompletionChanged(
                "The Goal assessment changed before completion. "
                "Refresh, reassess remaining work and verify again.",
                target_changed=False,
            )

    def _approval_results(self, frame: WorkFrame) -> tuple[ToolResult, ...]:
        deferred = self.host.deferred_intake
        return tuple(
            result
            for result in frame.results
            if result.status == "completed"
            and result.command_id not in frame.invalidated_commands
            and result.tool not in (READ, ASSESS, VERIFY)
            and (deferred is None or not deferred.outside_approval_basis(frame, result))
        )

    def _decision(
        self, p: PrincipalContext, frame: WorkFrame
    ) -> tuple[DecisionVersion, int] | None:
        from fyralis.app.decisions import DecisionWriteRequest
        from fyralis.semantic_loop import Decision, DecisionOption

        basis, action = frame.request.goal_step or frame.request.goal_completion, frame.pending
        if basis is None or action is None or action.tool.tool_id not in basis.approval_bindings:
            return None
        binding_id = basis.approval_bindings[action.tool.tool_id]
        authorities = self.runtime.decision_service.available_authorities(p, basis.goal_id)
        authority = next(
            (a for a in authorities if a.binding_id == binding_id and a.scope == "approval"), None
        )
        if authority is None:
            raise PermissionError("The guarded action needs its current named approval authority")
        frozen = canonical_json(
            {
                "work_id": frame.request.command_id,
                "basis": basis.digest(),
                "action": action.model_dump(mode="json"),
                "authority": authority.model_dump(mode="json"),
                "expires_at": frame.request.deadline.isoformat(),
                "inputs": [i.model_dump(mode="json") for i in frame.inputs],
                "results": [r.model_dump(mode="json") for r in self._approval_results(frame)],
            }
        )
        GoalActionBasis.model_validate_json(frozen)
        digest = hashlib.sha256(frozen.encode()).hexdigest()
        decision_id = "work-decision:" + digest
        if frame.request.goal_step is None:
            self.observe(p, frame)
        sources = (
            set(e for c in basis.criteria for e in c.evidence_ids)
            if isinstance(basis, GoalCompletionBasis)
            else set(
                map(str, self.runtime.goal_gaps.read_goal(p, basis.goal_id).supporting_evidence_ids)
            )
        )
        sources.update(i.reference for i in frame.inputs if i.kind == "evidence")
        deferred = self.host.deferred_intake
        for result in frame.results:
            if (
                result.status == "completed"
                and result.command_id not in frame.invalidated_commands
                and (deferred is None or not deferred.outside_approval_basis(frame, result))
            ):
                head = self.runtime.evidence.head(
                    p.tenant_id, observation_source(frame.request.command_id), result.command_id
                )
                if head is not None:
                    sources.add(str(head.evidence_id))
        decision = self.runtime.decision_service.create(
            p,
            DecisionWriteRequest(
                command_id=decision_id,
                expected_version=0,
                decision=Decision(
                    decision_id=decision_id,
                    question=(
                        f"Approve this exact {action.tool.tool_id} action "
                        f"for Goal {basis.goal_id}? Digest {digest}."
                    ),
                    blocking_reason="This exact action is pending and has not been dispatched.",
                    authority_binding_id=binding_id,
                    authority_binding_version=authority.version,
                    required_scope="approval",
                    related_goal_ids=(basis.goal_id,),
                    constraints=("Exact action and result basis: " + frozen,),
                    options=(
                        DecisionOption(
                            option_id="approve",
                            description="Approve this exact action and result basis.",
                        ),
                        DecisionOption(
                            option_id="revise", description="Revise the result before proceeding."
                        ),
                    ),
                    basis_evidence_ids=tuple(EvidenceId(e) for e in sorted(sources)),
                ),
            ),
        )
        decision = self.runtime.decision_service.get(p, decision.decision_id)
        return decision, authority.version

    def action_decision(self, p: PrincipalContext, frame: WorkFrame) -> WorkWait | None:
        state = self._decision(p, frame)
        if state is None:
            return None
        decision, version = state
        if (
            decision.chosen_option_id == "approve"
            and decision.committed_at is not None
            and decision.committed_at < frame.request.deadline
            and self.runtime.decision_service.choice_is_current(p, decision, version)
        ):
            return None
        return WorkWait(
            key="native-decision:" + decision.decision_id.removeprefix("work-decision:"),
            reason="human_decision",
            question=decision.question,
            expires_at=frame.request.deadline,
            native_decision_id=decision.decision_id,
        )

    def poll(self, p: PrincipalContext, work_id: str) -> None:
        frame = self.host.work.read(p, work_id)
        wait = frame.wait
        if frame.status != "waiting" or wait is None or wait.native_decision_id is None:
            return
        if self.host.clock.now() >= wait.expires_at or not self.host.work.authorize(
            p, frame.request
        ):
            return
        state = self._decision(p, frame)
        if state is None:
            return
        decision, version = state
        if decision.decision_id != wait.native_decision_id:
            replacement = WorkWait(
                key="native-decision:" + decision.decision_id.removeprefix("work-decision:"),
                reason="human_decision",
                question=decision.question,
                expires_at=frame.request.deadline,
                native_decision_id=decision.decision_id,
            )

            def refresh_wait(latest: WorkFrame) -> WorkFrame:
                if (
                    latest.status != "waiting"
                    or latest.wait != wait
                    or latest.pending != frame.pending
                ):
                    raise WorkConflict("The native approval wait changed during refresh")
                return latest.model_copy(
                    update={
                        "wait": replacement,
                        "messages": (
                            *latest.messages,
                            "Approval authority or result basis changed; "
                            "a fresh exact Decision is required.",
                        ),
                    }
                )

            self.host.work.store.command(
                p,
                work_id,
                "refresh:" + decision.decision_id,
                frame.version,
                {"kind": "refresh_native_decision", "decision_id": decision.decision_id},
                refresh_wait,
            )
            return
        if not self.runtime.decision_service.choice_is_current(p, decision, version):
            return
        if decision.committed_at is None or decision.committed_at >= wait.expires_at:
            return

        def resume(latest: WorkFrame) -> WorkFrame:
            if latest.status != "waiting" or latest.wait != wait or latest.pending != frame.pending:
                raise WorkConflict("The native Decision no longer belongs to this wait")
            revise = decision.chosen_option_id == "revise"
            return latest.model_copy(
                update={
                    "status": "queued",
                    "wait": None,
                    "pending": None if revise else latest.pending,
                    "phase": "idle" if revise else latest.phase,
                    "plan_needs_revision": revise or latest.plan_needs_revision,
                    "messages": (
                        *latest.messages,
                        f"Native Decision {decision.decision_id}: {decision.chosen_option_id}",
                    ),
                }
            )

        self.host.work.store.command(
            p,
            work_id,
            "consume:" + decision.decision_id,
            frame.version,
            {
                "kind": "native_decision",
                "decision_id": decision.decision_id,
                "version": decision.version,
            },
            resume,
        )
