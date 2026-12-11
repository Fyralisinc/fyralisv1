"""Conversational teaching, reviewed trials and recoverable native method activation.

The journal owns review custody. Learning owns company meaning; Work owns execution.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import replace
from datetime import datetime
from typing import Any, Literal, cast

from psycopg import Connection
from pydantic import Field, JsonValue, field_serializer, model_validator

from fyralis.app.capability_execution import CapabilityExecutionBinding, StepTool
from fyralis.app.demonstrations import DemoArtifact, DemonstrationImport, DemoStep
from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.app.human_goal_evidence import append_human_report
from fyralis.app.preparation import PreparationOrigin
from fyralis.app.workflow_authoring_store import (
    AuthoringConflict,
    AuthoringFrame,
    AuthoringNotFound,
    PostgresWorkflowAuthoringStore,
    intent_digest,
)
from fyralis.app.workflow_qualification import (
    InvoiceQualificationMismatch,
    WorkflowQualificationCase,
    WorkflowQualificationLabels,
    WorkflowQualificationReader,
    WorkflowQualificationSource,
    invoice_row_differences,
    invoice_rows,
    workflow_method_digest,
)
from fyralis.connectors import CSV, read_table
from fyralis.connectors import (
    INSPECT_INVOICE,
    REPORT_INVOICE,
    REPORTS_RESOURCE,
    InvoiceReport,
    load_invoice,
    resolve_invoice,
)
from fyralis.evidence import (
    Evidence,
    EvidenceCandidate,
    EvidenceKind,
    RevisionCapability,
    SourceDescriptor,
    stable_payload_digest,
)
from fyralis.execution import (
    AskPreparationContext,
    BindingProposal,
    BindingRequest,
    CapabilityBindingRef,
    GoalPreparationContext,
    ParameterizedWorkPreparer,
    PreparationAuthority,
    PreparationCommand,
    PreparationFeedback,
    PreparationInputs,
    PreparationRecipe,
    QualifiedStep,
    RequestPreparationContext,
    TrustedVerificationProfile,
    WorkflowCompilerFeedback,
    WorkflowComponent,
    WorkflowDraft,
    WorkflowTrialPreparationContext,
    WorkFrame,
    WorkInput,
    WorkNotFound,
    bind_values,
    bound_step_key,
    compile_workflow,
    expand_workflow_steps,
    project_workflow_review,
    validate_workflow_reuse,
    validate_workflow_selection,
    workflow_step_requirements,
)
from fyralis.execution import SlotValue
from fyralis.foundation import (
    Contract,
    EvidenceId,
    ObjectId,
    PrincipalContext,
    RunId,
    SourceInstanceId,
)
from fyralis.providers import (
    WorkflowAuthoringRequest,
    WorkflowSelectionCandidate,
    WorkflowSelectionRequest,
    WorkflowTeachingExample,
)
from fyralis.providers import WorkflowAuthoringProposal
from fyralis.semantic_loop import CapabilityReference, WorkflowControlBinding
from fyralis.tools import ArtifactRef, ToolDescription, ToolRef, canonical_json

Key = str


class TrialNeedsInput(ValueError):
    """The preparer returned input feedback before creating Work."""


class WorkflowOperator(Contract):
    principal_id: str = Field(min_length=1, max_length=200)
    actor_object_id: str = Field(min_length=1, max_length=200)
    rights: tuple[Literal["author", "use", "promote"], ...] = Field(min_length=1, max_length=3)


class WorkflowAuthoringPolicy(Contract):
    policy_id: str = Field(min_length=1, max_length=200)
    version: int = Field(ge=1)
    provider_object_id: str = Field(min_length=1, max_length=200)
    operators: tuple[WorkflowOperator, ...] = Field(min_length=1, max_length=64)
    tools: tuple[ToolRef, ...] = Field(min_length=1, max_length=100)
    resource_ids: frozenset[str] = Field(min_length=1, max_length=64)
    profiles: tuple[TrustedVerificationProfile, ...] = Field(min_length=1, max_length=24)
    effects: frozenset[Literal["read", "write"]] = frozenset({"read", "write"})
    max_model_calls: int = Field(default=6, ge=1, le=100)
    max_repairs: int = Field(default=2, ge=0, le=6)
    expires_at: datetime

    @field_serializer("resource_ids", "effects", when_used="json")
    def sorted_sets(self, value: frozenset[str]) -> tuple[str, ...]:
        return tuple(sorted(value))

    @model_validator(mode="after")
    def coherent(self) -> WorkflowAuthoringPolicy:
        if self.expires_at.tzinfo is None:
            raise ValueError("Workflow teaching requires an aware absolute end")
        if len({op.principal_id for op in self.operators}) != len(self.operators):
            raise ValueError("Workflow operator identities must be unique")
        if len(set(self.tools)) != len(self.tools):
            raise ValueError("Workflow tools must use unique exact versions")
        return self


class WorkflowCommand(Contract):
    command_id: str = Field(min_length=1, max_length=200)
    expected_revision: int = Field(ge=1)
    operation: Literal[
        "advance",
        "answer",
        "revise_case",
        "revise_method",
        "approve_trial",
        "qualify_case",
        "save_method",
        "cancel",
    ]
    target_digest: str | None = Field(default=None, max_length=64)
    payload: dict[str, JsonValue] = Field(default_factory=dict, max_length=8)

    @model_validator(mode="after")
    def closed_payload(self) -> WorkflowCommand:
        allowed = {
            "advance": set(),
            "cancel": set(),
            "answer": {"message", "artifacts", "values"},
            "revise_case": {"message", "artifacts", "values"},
            "revise_method": {"message", "artifacts"},
            "approve_trial": {"values"},
            "qualify_case": {"values", "expected_artifacts", "invoice_revision"},
            "save_method": {"scope", "trial_work_id"},
        }
        if (
            set(self.payload) - allowed[self.operation]
            or len(canonical_json(self.payload).encode()) > 128000
        ):
            raise ValueError("Use the closed, bounded workflow command payload")
        return self


class InvoiceCaseExpectation(Contract):
    invoice: ArtifactRef
    invoice_key: str
    as_of: str
    rows: list[dict[str, JsonValue]]


class WorkflowAuthoringService:
    def __init__(
        self,
        installation: Any,
        runtime: Any,
        *,
        policy: WorkflowAuthoringPolicy,
        model: Any,
        qualify: Callable[[PrincipalContext, AuthoringFrame], dict[str, Any]] | None = None,
        publisher: Any = None,
    ):
        self.host, self.runtime, self.policy, self.model = installation, runtime, policy, model
        self.clock, self.store = installation.clock, PostgresWorkflowAuthoringStore(runtime.connect)
        self.qualify = qualify
        self.publisher = publisher
        self.policy_digest = intent_digest(policy.model_dump(mode="json"))
        self._publishing: ContextVar[tuple[str, str] | None] = ContextVar(
            "workflow_binding_publication", default=None
        )
        previous = installation.execution.authorize
        installation.execution.authorize = lambda p, b: (
            previous(p, b) or self.binding_authorized(p, b)
        )
        installation.preparation.install_workflow_authoring(self)

    def operator(
        self, p: PrincipalContext, right: str, *, expired: bool = False
    ) -> WorkflowOperator:
        if p.tenant_id != self.host.tenant_id or (
            not expired and self.clock.now() >= self.policy.expires_at
        ):
            raise PermissionError("Workflow teaching policy is unavailable or expired")
        op = next(
            (
                op
                for op in self.policy.operators
                if op.principal_id == str(p.principal_id) and right in op.rights
            ),
            None,
        )
        if op is None:
            raise PermissionError("This employee does not have this workflow permission")
        if right == "use":
            if (
                self.runtime.objects.get(p.tenant_id, ObjectId(op.actor_object_id), p) is None
                or self.runtime.objects.get(
                    p.tenant_id, ObjectId(self.policy.provider_object_id), p
                )
                is None
            ):
                raise PermissionError("The employee or company source is unavailable")
            return op
        grant = (
            self.runtime.demonstrations.authorize(p, ObjectId(self.policy.provider_object_id))
            if self.runtime.demonstrations
            else None
        )
        if grant is None or str(grant.actor_object_id) != op.actor_object_id:
            raise PermissionError(
                "The current employee attribution or company scope is unavailable"
            )
        if (
            self.runtime.objects.get(p.tenant_id, ObjectId(self.policy.provider_object_id), p)
            is None
        ):
            raise PermissionError("The provider is unavailable")
        return op

    def _source(self, p: PrincipalContext, reference: str) -> Evidence:
        item = self.runtime.evidence.get(p.tenant_id, EvidenceId(reference), p)
        if item is None:
            raise PermissionError("A supporting workflow source is unavailable")
        return cast(Evidence, item)

    def _authorize(
        self,
        p: PrincipalContext,
        frame: AuthoringFrame,
        *,
        right: str = "author",
        current: bool = False,
    ) -> None:
        op = self.operator(
            p, "use" if frame.selection_only and right == "author" else right, expired=not current
        )
        if frame.actor_object_id != op.actor_object_id or frame.policy_digest != self.policy_digest:
            raise PermissionError("Workflow attribution or reviewed policy has changed")
        for source in frame.source_ids:
            self._source(p, source)
        for ref in frame.artifacts:
            if ref.resource_id not in self.policy.resource_ids:
                raise PermissionError("A teaching example exceeds the installed resource scope")
            self.host.artifacts.read(p, ref)
            if current and not self.host.artifacts.is_current(p, ref):
                raise ValueError(
                    "An example changed. Attach its current revision and review again."
                )
        if frame.draft is not None and frame.phase not in {"blocked", "drafting", "needs_input"}:
            self._components(p, self._component_refs(frame.draft), current=current)

    def _save(
        self,
        p: PrincipalContext,
        frame: AuthoringFrame,
        command_id: str,
        digest: str,
        **updates: Any,
    ) -> AuthoringFrame:
        next_frame = frame.model_copy(
            update={**updates, "revision": frame.revision + 1, "updated_at": self.clock.now()}
        )
        return self.store.append(
            p, next_frame, expected_revision=frame.revision, command_id=command_id, digest=digest
        )

    def _human(
        self,
        p: PrincipalContext,
        op: WorkflowOperator,
        *,
        command: str,
        content: dict[str, Any],
        sources: tuple[str, ...] = (),
    ) -> str:
        grant = self.runtime.demonstrations.authorize(p, ObjectId(self.policy.provider_object_id))
        if grant is None and content.get("kind") == "workflow_instruction":
            self.operator(p, "use")
            grant = GoalDeclarationGrant(actor_object_id=ObjectId(op.actor_object_id))
        if grant is None or str(grant.actor_object_id) != op.actor_object_id:
            raise PermissionError("The authenticated employee has changed")
        snapshot = self.runtime.retrieval.freeze_snapshot(
            p.tenant_id, p, RunId(command + ":source")
        )
        with self.runtime.connect() as conn:

            @contextmanager
            def borrowed() -> Iterator[Connection[Any]]:
                yield conn

            result = append_human_report(
                cast(Any, borrowed),
                conn,
                p,
                grant,
                clock=self.clock,
                kind="demonstration",
                command=command,
                text=canonical_json(
                    {
                        **content,
                        "provider_object_id": self.policy.provider_object_id,
                        "actor_object_id": op.actor_object_id,
                        "authenticated_principal_id": str(p.principal_id),
                    }
                ),
                attributes=(
                    ("workflow_custody", "explicit_instruction_not_company_policy"),
                    ("authenticated_principal_id", str(p.principal_id)),
                    ("actor_object_id", op.actor_object_id),
                ),
                evidence_ids=tuple(EvidenceId(s) for s in sources),
                object_ids=(ObjectId(self.policy.provider_object_id), ObjectId(op.actor_object_id)),
                snapshot=snapshot,
            )
        return str(result.evidence.evidence_id)

    def can_author(self, p: PrincipalContext) -> bool:
        if self.host.saved_reads_only:
            return False
        try:
            self.operator(p, "author")
        except PermissionError:
            return False
        return True

    def ask_operations(self, p: PrincipalContext) -> list[str]:
        if self.host.saved_reads_only:
            return []
        operations = []
        for right, route in (("author", "teach_workflow"), ("use", "reuse_workflow")):
            try:
                self.operator(p, right)
            except PermissionError:
                continue
            operations.append(route)
        return operations

    def begin_draft(self, p: PrincipalContext, command: PreparationCommand) -> dict[str, Any]:
        return self.begin(p, command, draft_only=True)

    @staticmethod
    def authoring_id(p: PrincipalContext, command_id: str) -> str:
        return "workflow:" + intent_digest([str(p.tenant_id), str(p.principal_id), command_id])[:32]

    def begin(
        self,
        p: PrincipalContext,
        command: PreparationCommand,
        *,
        draft_only: bool = False,
        saved_method_only: bool = False,
    ) -> dict[str, Any]:
        if self.host.saved_reads_only:
            raise PermissionError("This workspace has saved reads only")
        selection_only = saved_method_only
        if saved_method_only:
            op = self.operator(p, "use")
        else:
            try:
                op = self.operator(p, "author")
            except PermissionError:
                if draft_only:
                    raise
                op = self.operator(p, "use")
                selection_only = True
        if command.context.kind == "workflow_trial":
            raise ValueError("A trial cannot recursively create an authoring session")
        # Resolve native origin now; fulfillment is never replaced with an uncommitted method.
        self.host.preparation._origin(p, command)
        if command.context.kind == "request_fulfillment":
            raise PermissionError(
                "Revise and reassess committed Request terms before teaching a replacement"
            )
        aid = self.authoring_id(p, command.command_id)
        payload = command.model_dump(mode="json")
        if draft_only:
            payload = {"draft_only": True, "command": payload}
        if saved_method_only:
            payload = {"saved_method_only": True, "command": payload}
        digest = intent_digest(payload)
        old = self.store.command(p, aid, command.command_id, digest)
        if old is not None:
            return self.project(p, self.store.read(p, aid))
        if saved_method_only:
            # Use the same recipient-scoped bindings as ordinary Work preparation.
            self.materialize_shared_methods(p)
        source = self._human(
            p,
            op,
            command=aid + ":instruction",
            content={
                "kind": "workflow_instruction",
                "authoring_id": aid,
                "message": command.instruction,
                "origin": command.context.model_dump(mode="json"),
            },
        )
        artifacts = []
        source_ids = [source]
        for resource in sorted(self.policy.resource_ids):
            if resource not in self.host.artifacts.workspaces or not self.host._can_read_workspace(
                p, resource
            ):
                continue
            index = self.host.artifacts.index(p, resource, 0, 100)
            for ref in index.artifacts:
                named = ref.artifact_id in command.values.values() or re.search(
                    r"(?<![\w.-])" + re.escape(ref.artifact_id) + r"(?![\w.-])", command.instruction
                )
                if named:
                    captured = self.host.capture(p, ref)
                    artifacts.append(captured)
                    source_ids.append(captured.evidence_id)
        frame = AuthoringFrame(
            authoring_id=aid,
            revision=1,
            phase="drafting",
            command=command,
            policy_digest=self.policy_digest,
            actor_object_id=op.actor_object_id,
            provider_object_id=self.policy.provider_object_id,
            selection_only=selection_only,
            applicability_checked=draft_only,
            instruction_evidence_id=source,
            source_ids=tuple(source_ids),
            artifacts=tuple(artifacts),
            message="Create a proposed approach from the available tools, then review it.",
            updated_at=self.clock.now(),
        )
        frame = self.store.append(
            p, frame, expected_revision=0, command_id=command.command_id, digest=digest
        )
        return self.project(p, frame)

    def read(self, p: PrincipalContext, aid: str) -> dict[str, Any]:
        return self.project(p, self.store.read(p, aid))

    def project(self, p: PrincipalContext, frame: AuthoringFrame) -> dict[str, Any]:
        self._authorize(p, frame)
        try:
            work = (
                self.host.work.read_saved(p, frame.trial_work_id) if frame.trial_work_id else None
            )
        except WorkNotFound:
            if frame.phase != "trial" or frame.stage_command_id is None:
                raise
            work = None
        review = (
            project_workflow_review(frame.draft).model_dump(mode="json") if frame.draft else None
        )
        phase = (
            "save_review"
            if frame.phase == "trial"
            and frame.draft is not None
            and work is not None
            and work.status == "completed"
            else frame.phase
        )
        op = self.operator(p, "use" if frame.selection_only else "author", expired=True)
        qualification_work = None
        qualification_status = None
        if frame.qualification_trial_id is not None:
            try:
                qualification_work = self.host.work.read_saved(p, frame.qualification_trial_id)
                qualification_status = qualification_work.status
            except WorkNotFound:
                qualification_status = "failed" if frame.qualification_issue_error else "starting"
        can_promote = "promote" in op.rights and self.clock.now() < self.policy.expires_at
        expectation = None
        if can_promote and frame.qualification_expectation_id is not None:
            source, invoice = self._invoice_expectation(p, frame)
            expectation = {
                "evidence_id": str(source.evidence_id),
                "digest": source.stable_payload_digest,
                "invoice_key": invoice.invoice_key,
                "rows": invoice.rows,
            }
        invoice_binding = self._invoice_qualification_binding(frame)
        invoice_report = (
            self._invoice_report(p, work)
            if (invoice_binding is not None or REPORT_INVOICE in self.policy.tools)
            else None
        )
        comparison = None
        if expectation is not None and qualification_status == "completed":
            case_report = self._invoice_report(p, qualification_work)
            if case_report is not None:
                differences = invoice_row_differences(expectation["rows"], case_report["rows"])
                comparison = {
                    "invoice_id": case_report["invoice_id"],
                    "report": case_report,
                    "differences": [item.model_dump(mode="json") for item in differences],
                }
        return {
            "format_version": 1,
            "authoring_id": frame.authoring_id,
            "revision": frame.revision,
            "phase": phase,
            "instruction": frame.command.instruction,
            "draft": frame.draft.model_dump(mode="json") if frame.draft else None,
            "review": review,
            "review_digest": frame.review_digest,
            "question": frame.question,
            "message": frame.message,
            "feedback": [f.model_dump(mode="json") for f in frame.feedback],
            "values": frame.command.values,
            "trial_work_id": frame.trial_work_id,
            "trial_work": work.model_dump(mode="json") if work else None,
            "method": frame.method.model_dump(mode="json") if frame.method else None,
            "can_author": "author" in op.rights and self.clock.now() < self.policy.expires_at,
            "can_continue": self.clock.now() < self.policy.expires_at,
            "selection_only": frame.selection_only,
            "can_promote": can_promote,
            "qualification_trial_id": frame.qualification_trial_id,
            "qualification_status": qualification_status,
            "qualification_issue_error": frame.qualification_issue_error,
            "qualification_work": qualification_work.model_dump(mode="json")
            if qualification_work
            else None,
            "qualification_expectation": expectation,
            "qualification_differences": [
                row.model_dump(mode="json") for row in frame.qualification_differences
            ]
            if can_promote and frame.qualification_differences
            else None,
            "invoice_qualification": invoice_binding,
            **({"invoice_report": invoice_report} if invoice_report is not None else {}),
            **({"invoice_comparison": comparison} if comparison is not None else {}),
            "requires_qualification_case": invoice_binding is not None
            or self.qualify is None
            or (isinstance(self.qualify, WorkflowQualificationReader) and not self.qualify.sources),
            "sources": [s.model_dump(mode="json") for s in frame.draft.context.sources]
            if frame.draft
            else [],
            "policy": {
                "scope": sorted(self.policy.resource_ids),
                "expires_at": self.policy.expires_at.isoformat(),
            },
            "calls_reserved": frame.calls_reserved,
            "pending_control": frame.pending_control_json is not None,
            "preparation_feedback": frame.preparation_feedback.model_dump(mode="json")
            if frame.preparation_feedback
            else None,
        }

    def _invoice_report(self, p: PrincipalContext, work: WorkFrame | None) -> dict[str, Any] | None:
        if work is None or work.status != "completed":
            return None
        reports = [
            result
            for result in work.results
            if result.tool == REPORT_INVOICE
            and result.status == "completed"
            and result.data_json is not None
            and result.command_id not in work.invalidated_commands
        ]
        if len(reports) != 1:
            return None
        data = json.loads(reports[0].data_json or "{}")
        if len(data.get("artifacts", ())) != 1:
            return None
        ref = ArtifactRef.model_validate(data["artifacts"][0])
        try:
            manifest = self.host.artifacts.manifest(p, ref)
            if len(manifest.sources) != 1:
                return None
            invoice = load_invoice(self.host.artifacts, p, manifest.sources[0])
            self.host.artifacts.manifest(p, invoice.source.original)
            rows = invoice_rows(json.loads(self.host.artifacts.read(p, ref)))
        except (KeyError, PermissionError):
            return None
        return {
            "invoice_id": invoice.invoice_id,
            "rows": rows,
            "source": invoice.source.original.model_dump(mode="json"),
            "report": ref.model_dump(mode="json"),
        }

    def command(self, p: PrincipalContext, aid: str, command: WorkflowCommand) -> dict[str, Any]:
        digest = intent_digest(command.model_dump(mode="json"))
        old = self.store.command(p, aid, command.command_id, digest)
        if old is not None:
            frame = self.store.read(p, aid)
            self._authorize(p, frame)
            if (
                command.operation == "qualify_case"
                and frame.qualification_source_id == old.qualification_source_id
                and frame.qualification_source_id is not None
            ):
                return self.project(p, self._issue_qualification(p, frame))
            if frame.binding_pending:
                raise AuthoringConflict("The binding contact is unsettled; preserve its receipt.")
            if frame.pending_control_json is not None:
                pending = json.loads(frame.pending_control_json)
                if pending.get("advance_command_id") == command.command_id:
                    return self._advance_control(p, frame, command, digest)
            if (
                frame.stage_command_id == command.command_id
                and frame.method is not None
                and frame.draft is None
                and frame.applicability_checked
            ):
                return self.project(p, self._prepare_selected(p, frame, command.command_id, digest))
            if (
                frame.stage_command_id is not None
                and frame.phase == "drafting"
                and frame.stage_result_json is not None
                and command.operation == "advance"
            ):
                return self.project(p, self._resume_proposal(p, frame))
            # Publication and Work issuance are native idempotent effects and can recover.
            if frame.stage_command_id == command.command_id and frame.phase in {
                "promotion",
                "verification",
                "trial",
            }:
                frame = (
                    self._promote(p, frame, command.command_id, digest)
                    if frame.phase == "promotion"
                    else self._finish_save(p, frame, command.command_id, digest)
                    if frame.phase == "verification"
                    else self._trial(p, frame, command.command_id, digest)
                )
            return self.project(p, frame)
        frame = self.store.read(p, aid)
        self._authorize(
            p,
            frame,
            right="promote" if command.operation in {"save_method", "qualify_case"} else "author",
            current=True,
        )
        if frame.qualification_case:
            raise AuthoringConflict("Manage this independent case from the original workflow")
        if frame.revision != command.expected_revision:
            raise AuthoringConflict(
                "This plan changed. Review the latest version before approving it."
            )
        if command.operation != "advance" and command.target_digest != frame.review_digest:
            raise AuthoringConflict("The reviewed plan or its inputs changed")
        if frame.pending_control_json is not None and command.operation not in {
            "advance",
            "cancel",
        }:
            pending = json.loads(frame.pending_control_json)
            effect = pending.get("effect", {})
            if effect.get("command_id") != command.command_id:
                raise AuthoringConflict(
                    "Continue or cancel the recorded instruction before changing the plan"
                )
        if command.operation == "cancel":
            frame = self._save(
                p,
                frame,
                command.command_id,
                digest,
                phase="cancelled",
                binding_pending=False,
                pending_control_json=None,
                stage_command_id=None,
                message="Teaching cancelled. Existing work keeps its own Stop control.",
            )
        elif command.operation in {"answer", "revise_case", "revise_method"}:
            if frame.phase in {"cancelled", "promotion"} or (
                frame.phase == "drafting" and frame.stage_command_id
            ):
                raise AuthoringConflict("Recover the pending stage before changing its instruction")
            if command.operation == "answer" and not frame.question:
                raise AuthoringConflict("This workflow has no pending question to answer")
            text = command.payload.get("message")
            if not isinstance(text, str) or not text.strip() or len(text) > 8000:
                raise ValueError("Give the current correction or answer in a short passage")
            artifact_rows = command.payload.get("artifacts", [])
            if not isinstance(artifact_rows, list) or len(artifact_rows) > 16:
                raise ValueError("Choose at most sixteen exact current example revisions")
            refs = tuple(ArtifactRef.model_validate_json(json.dumps(ref)) for ref in artifact_rows)
            if any(ref.resource_id not in self.policy.resource_ids for ref in refs):
                raise PermissionError("A teaching example exceeds the installed resource scope")
            for ref in refs:
                if not self.host.artifacts.is_current(p, ref):
                    raise ValueError("Select the current example revision")
            selected_case = (
                command.operation in {"answer", "revise_case"}
                and frame.method is not None
                and frame.draft is None
                and frame.preparation_feedback is not None
            )
            corrected_values = None
            explicit_values = command.payload.get("values")
            if explicit_values is not None and not selected_case:
                if frame.draft is None or not isinstance(explicit_values, dict):
                    raise AuthoringConflict("Review the current draft's named input contract first")
                if "work_id" in explicit_values:
                    raise ValueError("The native trial identity is assigned during admission")
                origin = self.host.preparation._origin(p, frame.command)
                corrected_values = bind_values(
                    frame.command,
                    PreparationInputs(
                        slots=frame.draft.preparation.slots,
                        values=frame.command.values,
                        locked_values=origin.locked_values,
                    ),
                    BindingProposal(
                        status="ready",
                        values=explicit_values,
                        replaced_keys=tuple(
                            k
                            for k, v in frame.command.values.items()
                            if k not in explicit_values or explicit_values[k] != v
                        ),
                        explanation="Explicit employee correction of the reviewed draft inputs.",
                    ),
                ).values
            if selected_case:
                explicit = command.payload.get("values")
                if explicit is not None:
                    if not isinstance(explicit, dict):
                        raise ValueError("Supply the named input values")
                    inputs = cast(PreparationFeedback, frame.preparation_feedback).inputs
                    if inputs is None:
                        raise AuthoringConflict("Reload the current input contract")
                    corrected_values = bind_values(
                        frame.command,
                        inputs,
                        BindingProposal(
                            status="ready",
                            values=explicit,
                            replaced_keys=tuple(
                                k
                                for k, v in frame.command.values.items()
                                if k not in explicit or explicit[k] != v
                            ),
                            explanation="Explicit employee case correction.",
                        ),
                    ).values
                elif callable(getattr(self.model, "bind", None)):
                    # The exact passage is custody. A later bounded stage interprets it against
                    # the selected schema; it is never parsed as an invented replacement method.
                    corrected_values = frame.command.values
                else:
                    corrected_values = self._selected_answer(p, frame, text)
            op = self.operator(
                p,
                "use"
                if frame.selection_only and (selected_case or command.operation == "answer")
                else "author",
            )
            refs = tuple(self.host.capture(p, ref) for ref in refs)
            source = self._human(
                p,
                op,
                command=aid + ":text:" + command.command_id,
                content={
                    "kind": "workflow_instruction",
                    "authoring_id": aid,
                    "message": text,
                    "question": frame.question,
                    "scope": command.operation,
                },
                sources=(frame.instruction_evidence_id,),
            )
            if selected_case:
                assert corrected_values is not None
                frame = self._save(
                    p,
                    frame,
                    command.command_id,
                    digest,
                    phase="blocked" if frame.stage_command_id else "drafting",
                    command=frame.command.model_copy(update={"values": corrected_values}),
                    employee_message=text,
                    source_ids=tuple(dict.fromkeys((*frame.source_ids, source))),
                    artifacts=tuple(dict.fromkeys((*frame.artifacts, *refs))),
                    question=None,
                    preparation_feedback=None,
                    binding_attempted=False,
                    stage_command_id=frame.stage_command_id if frame.phase == "blocked" else None,
                    message="Your case input is saved. Continue with the same selected method.",
                )
                return self.project(p, frame)
            # A revision keeps its canonical base. A case exception never replaces it.
            draft = frame.draft
            method_sources: tuple[str, ...] = ()
            if draft is None and frame.method is not None:
                draft, method_sources = self._reviewable_method(p, frame.method, frame.authoring_id)
            if draft and frame.method:
                draft = WorkflowDraft.model_validate_json(
                    canonical_json(
                        {
                            **draft.model_dump(mode="json"),
                            "digest": "",
                            "base_method": frame.method.model_dump(mode="json"),
                        }
                    )
                )
            frame = self._save(
                p,
                frame,
                command.command_id,
                digest,
                phase=(
                    "blocked" if frame.phase == "blocked" and frame.stage_command_id else "drafting"
                ),
                command=frame.command.model_copy(update={"values": corrected_values})
                if corrected_values is not None
                else frame.command,
                draft=draft,
                employee_message=text,
                correction_scope="method" if command.operation == "revise_method" else "case",
                source_ids=tuple(
                    dict.fromkeys(
                        (
                            *frame.source_ids,
                            *method_sources,
                            source,
                            *(r.evidence_id for r in refs if r.evidence_id),
                        )
                    )
                ),
                artifacts=tuple(dict.fromkeys((*frame.artifacts, *refs))),
                question=None,
                approval_reference=None,
                approval_revision=None,
                trial_work_id=None,
                review_digest=None,
                stage_command_id=frame.stage_command_id if frame.phase == "blocked" else None,
                method=None,
                teaching_evidence_id=None,
                consent_evidence_id=None,
                qualification_json=None,
                qualification_source_id=None,
                qualification_trial_id=None,
                qualification_issue_error=None,
                qualification_differences=(),
                qualification_invoice_labels_json=None,
                published_capability_id=None,
                published_capability_version=None,
                reuse_scope=None,
                preparation_feedback=None,
                applicability_checked=frame.draft is not None,
                message=(
                    "Your correction is saved. The original model request is still unsettled."
                    if frame.phase == "blocked" and frame.stage_command_id
                    else "Your correction is saved. Create the revised plan for review."
                ),
            )
        elif command.operation == "advance":
            if frame.pending_control_json is not None:
                return self._advance_control(p, frame, command, digest)
            if (
                frame.qualification_trial_id
                and frame.phase in {"trial", "save_review"}
                and frame.stage_command_id is None
            ):
                return self.project(p, self._issue_qualification(p, frame))
            if (
                frame.method is not None
                and frame.draft is None
                and frame.applicability_checked
                and frame.stage_command_id is not None
            ):
                original = frame.stage_command_id
                original_digest = self.store.command_digest(p, aid, original)
                frame = self._save(p, frame, command.command_id, digest)
                return self.project(p, self._prepare_selected(p, frame, original, original_digest))
            if (
                frame.phase in {"verification", "promotion", "trial"}
                and frame.stage_command_id is not None
            ):
                original = frame.stage_command_id
                original_digest = self.store.command_digest(p, aid, original)
                frame = self._save(p, frame, command.command_id, digest)
                frame = (
                    self._promote(p, frame, original, original_digest)
                    if frame.phase == "promotion"
                    else self._finish_save(p, frame, original, original_digest)
                    if frame.phase == "verification"
                    else self._trial(p, frame, original, original_digest)
                )
                return self.project(p, frame)
            if frame.phase not in {"drafting", "needs_input", "blocked"}:
                raise AuthoringConflict("This stage does not need another proposal")
            if frame.stage_command_id is not None:
                if frame.phase == "drafting" and frame.stage_result_json is not None:
                    frame = self._save(p, frame, command.command_id, digest)
                    return self.project(p, self._resume_proposal(p, frame))
                raise AuthoringConflict(
                    "The previous model contact is unsettled. Recover its saved "
                    "receipt before another contact."
                )
            frame = self._propose(p, frame, command.command_id, digest)
        elif command.operation == "approve_trial":
            if frame.phase != "review" or frame.draft is None or frame.feedback or frame.question:
                raise AuthoringConflict(
                    "Resolve the open question or compiler feedback before running"
                )
            values = command.payload.get("values", frame.command.values)
            if canonical_json(values) != canonical_json(frame.command.values):
                raise AuthoringConflict("Changed case values need a new review")
            approval = self._human(
                p,
                self.operator(p, "author"),
                command=aid + ":approval:" + command.command_id,
                content={
                    "kind": "workflow_trial_approval",
                    "authoring_id": aid,
                    "draft_digest": frame.draft.digest,
                    "approved_values": values,
                    "approval_reference": command.command_id,
                    "origin": frame.command.context.model_dump(mode="json"),
                },
                sources=frame.source_ids,
            )
            frame = self._save(
                p,
                frame,
                command.command_id,
                digest,
                phase="trial",
                approval_reference=approval,
                approval_revision=frame.revision + 1,
                stage_command_id=command.command_id,
                source_ids=tuple(dict.fromkeys((*frame.source_ids, approval))),
                trial_work_id=aid + ":trial:" + str(frame.revision + 1),
                message="The exact reviewed trial is admitted; its saved work shows progress.",
            )
            frame = self._trial(p, frame, command.command_id, digest)
        elif command.operation == "qualify_case":
            frame = self._start_qualification(p, frame, command, digest)
        elif command.operation == "save_method":
            if (
                frame.draft is None
                or frame.trial_work_id is None
                or frame.phase not in {"trial", "save_review", "verification"}
            ):
                raise AuthoringConflict("Complete a reviewed trial before saving this method")
            if frame.correction_scope == "case" and frame.draft.base_method is not None:
                raise AuthoringConflict(
                    "This was a case-only exception. Choose a future-method "
                    "correction and review it before replacing the saved method."
                )
            scope = command.payload.get("scope")
            if not isinstance(scope, str) or not scope.strip() or len(scope) > 2000:
                raise ValueError("Confirm the exact future-use scope")
            if command.payload.get("trial_work_id", frame.trial_work_id) != frame.trial_work_id:
                raise AuthoringConflict("Save the method from this exact completed trial")
            self._verified(p, frame)
            if scope != frame.draft.limits.scope:
                raise AuthoringConflict("A changed future-use scope needs a new method review")
            if (
                frame.qualification_source_id
                or frame.qualification_expectation_id
                or self._invoice_qualification_binding(frame)
            ):
                try:
                    self._qualification(p, frame)
                except InvoiceQualificationMismatch as mismatch:
                    frame = self._save(
                        p,
                        frame,
                        command.command_id,
                        digest,
                        phase="save_review",
                        qualification_differences=mismatch.differences,
                        stage_command_id=None,
                        message=str(mismatch),
                    )
                    return self.project(p, frame)
            frame = self._save(
                p,
                frame,
                command.command_id,
                digest,
                phase="verification",
                reuse_scope=scope,
                stage_command_id=command.command_id,
                message="Checking independent cases before publishing this method.",
            )
            frame = self._finish_save(p, frame, command.command_id, digest)

        return self.project(p, frame)

    @staticmethod
    def _invoice_qualification_binding(frame: AuthoringFrame) -> dict[str, str] | None:
        if frame.draft is None:
            return None
        # Only the native invoice report requires a distinct canonical ERP invoice.
        report_steps = {
            step.key for step in frame.draft.method.steps if REPORT_INVOICE in step.tools
        }
        if not report_steps:
            return None
        pointers = {"/invoice": "invoice_slot", "/output_id": "output_slot"}
        preparation = frame.draft.preparation
        slots = {
            pointers[arg.argument_pointer]: arg.source.slot
            for arg in preparation.slot_arguments
            if arg.target_tool == REPORT_INVOICE
            and arg.argument_pointer in pointers
            and isinstance(arg.source, SlotValue)
            and arg.source.field == "value"
        }
        if "invoice_slot" not in slots and len(report_steps) == 1:
            inspection_steps = {
                item.source_step
                for item in preparation.handoffs
                if item.source_tool == INSPECT_INVOICE
                and item.target_tool == REPORT_INVOICE
                and item.target_step in report_steps
                and item.output_pointer == "/revision/artifact_id"
                and item.argument_pointer == "/invoice"
            }
            inputs = {
                arg.source.slot
                for arg in preparation.slot_arguments
                if arg.target_step in inspection_steps
                and arg.target_tool == INSPECT_INVOICE
                and arg.argument_pointer == "/invoice"
                and isinstance(arg.source, SlotValue)
                and arg.source.field == "value"
            }
            if len(inspection_steps) == len(inputs) == 1:
                slots["invoice_slot"] = inputs.pop()
        # Project an incomplete binding during proposal review; admission gives the correction.
        return {**slots, "resource_id": REPORTS_RESOURCE}

    def _invoice_expectation(
        self, p: PrincipalContext, frame: AuthoringFrame
    ) -> tuple[Evidence, InvoiceCaseExpectation]:
        assert frame.qualification_expectation_id is not None
        source = self._source(p, frame.qualification_expectation_id)
        body = json.loads(source.candidate.content)
        if (
            body.get("kind") != "workflow_invoice_expectation"
            or body.get("authoring_id") != frame.authoring_id
            or body.get("authenticated_principal_id") != str(p.principal_id)
        ):
            raise PermissionError("This independent expectation belongs to another review")
        expectation = InvoiceCaseExpectation.model_validate_json(
            frame.qualification_expectation_json or ""
        )
        if body.get("expectation_digest") != intent_digest(expectation.model_dump(mode="json")):
            raise ValueError("The independent expectation differs from its signed submission")
        self.host.artifacts.manifest(p, expectation.invoice)
        return source, expectation

    def _require_fresh_invoice_output(
        self, p: PrincipalContext, resource: str, output: str
    ) -> None:
        if resource not in self.policy.resource_ids:
            raise PermissionError("The expected invoice report is outside the workflow scope")
        try:
            self.host.artifacts.reference(p, resource, output)
        except KeyError:
            return
        raise ValueError("The independent report needs a fresh file name")

    def _invoice_case(
        self,
        p: PrincipalContext,
        frame: AuthoringFrame,
        command: WorkflowCommand,
        primary: WorkFrame,
        trial_id: str,
        binding: dict[str, str],
    ) -> tuple[dict[str, JsonValue], WorkflowQualificationCase, str, InvoiceCaseExpectation]:
        assert frame.draft is not None
        if "invoice_slot" not in binding or "output_slot" not in binding:
            raise ValueError("Bind invoice.report to a reusable invoice input and report name")
        invoice_slot, output_slot = binding["invoice_slot"], binding["output_slot"]
        destination = binding["resource_id"]
        primary_reports = [
            result
            for result in primary.results
            if result.status == "completed"
            and result.tool == REPORT_INVOICE
            and result.command_id not in primary.invalidated_commands
        ]
        if len(primary_reports) != 1 or primary_reports[0].data_json is None:
            raise ValueError("Finish one verified invoice report on the first case")
        reports = json.loads(primary_reports[0].data_json)["artifacts"]
        if len(reports) != 1:
            raise ValueError("The first trial must produce one native invoice report")
        sources = self.host.artifacts.manifest(p, ArtifactRef.model_validate(reports[0])).sources
        if len(sources) != 1:
            raise ValueError("The first report does not cite one exact ERP invoice")
        primary_invoice = load_invoice(self.host.artifacts, p, sources[0])
        primary_query = next(
            item for item in primary.invocations if item.command_id == primary_reports[0].command_id
        )
        as_of = InvoiceReport.model_validate_json(primary_query.arguments_json).as_of.isoformat()
        if frame.qualification_expectation_id is not None:
            if command.payload:
                raise ValueError("Run the saved expectation again without changing its inputs")
            source, expected = self._invoice_expectation(p, frame)
            output_id = "qualification-" + intent_digest(trial_id)[:24] + ".json"
            invoice_ref = resolve_invoice(
                self.host.artifacts,
                p,
                expected.invoice.artifact_id,
                expected.invoice.logical_revision,
            )
            if invoice_ref != expected.invoice or not self.host.artifacts.is_current(
                p, expected.invoice
            ):
                raise ValueError("The approved independent invoice revision changed")
            if as_of != expected.as_of:
                raise ValueError(
                    "Keep the original independent invoice cutoff when correcting the method"
                )
        else:
            values = command.payload.get("values")
            if not isinstance(values, dict) or set(values) != {invoice_slot, output_slot}:
                raise ValueError("Select the invoice and its independent report destination")
            artifact, selected_output = values[invoice_slot], values[output_slot]
            if not isinstance(artifact, str) or not isinstance(selected_output, str):
                raise ValueError("Choose a named ERP invoice and report")
            output_id = selected_output
            revision = command.payload.get("invoice_revision")
            if revision is not None and (type(revision) is not int or revision < 1):
                raise ValueError("Choose a valid ERP invoice revision")
            invoice_ref = resolve_invoice(self.host.artifacts, p, artifact, revision)
            if not self.host.artifacts.is_current(p, invoice_ref):
                raise ValueError("Select the current ERP invoice revision before validating")
            second = load_invoice(self.host.artifacts, p, invoice_ref)
            if primary_invoice.invoice_key == second.invoice_key:
                raise ValueError("Choose a different ERP invoice for independent validation")
            supplied = WorkflowQualificationCase.model_validate_json(
                canonical_json(
                    {
                        "work_id": trial_id,
                        "expected_artifacts": command.payload.get("expected_artifacts", []),
                    }
                )
            )
            if len(supplied.expected_artifacts) != 1:
                raise ValueError("Enter one independent invoice report expectation")
            expected_report = supplied.expected_artifacts[0]
            if (
                expected_report.artifact_id != output_id
                or expected_report.resource_id != destination
                or expected_report.format != "json"
            ):
                raise ValueError(
                    "The independent expectation must describe the selected invoice report"
                )
            self._require_fresh_invoice_output(p, destination, output_id)
            expected = InvoiceCaseExpectation(
                invoice=invoice_ref,
                invoice_key=second.invoice_key,
                as_of=as_of,
                rows=invoice_rows(json.loads(expected_report.expected_json)),
            )
            evidence_id = self._human(
                p,
                self.operator(p, "promote"),
                command=frame.authoring_id + ":invoice-expectation:" + command.command_id,
                content={
                    "kind": "workflow_invoice_expectation",
                    "authoring_id": frame.authoring_id,
                    "invoice_key": expected.invoice_key,
                    "invoice": expected.invoice.model_dump(mode="json"),
                    "expectation_digest": intent_digest(expected.model_dump(mode="json")),
                },
                sources=frame.source_ids,
            )
            source = self._source(p, evidence_id)
        if primary_invoice.invoice_key == expected.invoice_key:
            raise ValueError("Choose a different ERP invoice for independent validation")
        self._require_fresh_invoice_output(p, destination, output_id)
        case = WorkflowQualificationCase.model_validate_json(
            canonical_json(
                {
                    "work_id": trial_id,
                    "invoice": invoice_ref.model_dump(mode="json"),
                    "invoice_as_of": expected.as_of,
                    "expected_artifacts": [
                        {
                            "resource_id": destination,
                            "artifact_id": output_id,
                            "format": "json",
                            "expected_json": canonical_json(expected.rows),
                        }
                    ],
                }
            )
        )
        return (
            {invoice_slot: invoice_ref.artifact_id, output_slot: output_id},
            case,
            str(source.evidence_id),
            expected,
        )

    def _start_qualification(
        self, p: PrincipalContext, frame: AuthoringFrame, command: WorkflowCommand, digest: str
    ) -> AuthoringFrame:
        if (
            frame.draft is None
            or frame.phase not in {"trial", "save_review"}
            or frame.stage_command_id is not None
            or frame.qualification_json is not None
        ):
            raise AuthoringConflict(
                "Complete the reviewed trial before starting an independent case"
            )
        self._authorize(p, frame, current=True)
        primary = self._verified(p, frame)
        if frame.qualification_trial_id and frame.qualification_issue_error is None:
            prior = self.host.work.read_saved(p, frame.qualification_trial_id)
            if prior.status not in {"completed", "cancelled", "failed"}:
                raise AuthoringConflict("Finish or stop the current independent case first")
        child_id = "workflow:" + intent_digest([frame.authoring_id, command.command_id])[:32]
        trial_id = child_id + ":trial:1"
        binding = self._invoice_qualification_binding(frame)
        expectation_id = None
        private_expectation = None
        if binding is not None:
            values, case, expectation_id, private_expectation = self._invoice_case(
                p, frame, command, primary, trial_id, binding
            )
        else:
            if frame.qualification_expectation_id is not None:
                raise ValueError("Retain the invoice report when correcting this workflow")
            if "invoice_revision" in command.payload:
                raise ValueError("Invoice revisions apply only to native invoice reports")
            supplied_values = command.payload.get("values")
            if not isinstance(supplied_values, dict):
                raise ValueError("Enter alternate values for the reviewed case inputs")
            values = supplied_values
            read_tools = {tool.tool for tool in self._tools(p) if tool.effect == "read"}
            read_slots = {
                argument.source.slot
                for argument in frame.draft.preparation.slot_arguments
                if argument.target_tool in read_tools and isinstance(argument.source, SlotValue)
            }
            if not any(
                key in read_slots
                and canonical_json(value) != canonical_json(frame.command.values.get(key))
                for key, value in values.items()
            ):
                raise ValueError("Use at least one fresh input read by this method")
            case = WorkflowQualificationCase.model_validate_json(
                canonical_json(
                    {
                        "work_id": trial_id,
                        "expected_artifacts": command.payload.get("expected_artifacts", []),
                    }
                )
            )
        declared = {slot.key for slot in frame.draft.preparation.slots}
        locked = self.host.preparation._origin(p, frame.command).locked_values
        if not values.keys() <= declared - locked.keys():
            raise ValueError("Enter alternate values for the reviewed case inputs")
        case_command = PreparationCommand.model_validate(
            {
                **frame.command.model_dump(),
                "values": {**frame.command.values, **values},
            }
        )
        normalized = []
        for expectation in case.expected_artifacts:
            if expectation.resource_id not in self.policy.resource_ids:
                raise PermissionError("The expected result is outside the reviewed workflow scope")
            expected = json.loads(expectation.expected_json)
            if expectation.format == "csv" and isinstance(expected, str):
                expected = read_table(expected.encode(), CSV)
            normalized.append(
                expectation.model_copy(update={"expected_json": canonical_json(expected)})
            )
        case = case.model_copy(update={"expected_artifacts": tuple(normalized)})
        labels = WorkflowQualificationLabels(
            kind="workflow_qualification",
            method_digest=workflow_method_digest(frame.draft),
            cases=(case,),
        )
        basis: dict[str, Any]
        if expectation_id:
            basis = {
                "kind": "workflow_invoice_qualification_case",
                "expectation_evidence_id": expectation_id,
                "qualification_label_digest": intent_digest(labels.model_dump(mode="json")),
            }
        else:
            basis = {
                "kind": "workflow_qualification_case",
                "qualification_labels": labels.model_dump(mode="json"),
            }
        source = self._human(
            p,
            self.operator(p, "promote"),
            command=frame.authoring_id + ":qualification:" + command.command_id,
            content={
                "authoring_id": frame.authoring_id,
                "approved_values": case_command.values,
                **basis,
            },
            sources=tuple(
                dict.fromkeys(
                    (
                        *frame.source_ids,
                        *((expectation_id,) if expectation_id else ()),
                    )
                )
            ),
        )
        frame = self._save(
            p,
            frame,
            command.command_id,
            digest,
            qualification_source_id=source,
            qualification_trial_id=trial_id,
            qualification_issue_error=None,
            qualification_expectation_id=expectation_id,
            qualification_expectation_json=private_expectation.model_dump_json()
            if private_expectation
            else None,
            qualification_invoice_labels_json=labels.model_dump_json()
            if private_expectation
            else None,
            qualification_differences=(),
            message="Independent expectations saved. The second case is tracked in Work.",
        )
        return self._issue_qualification(p, frame)

    def _issue_qualification(self, p: PrincipalContext, frame: AuthoringFrame) -> AuthoringFrame:
        assert frame.qualification_source_id and frame.qualification_trial_id and frame.draft
        self._authorize(p, frame, right="promote", current=True)
        if frame.qualification_issue_error is not None or frame.phase not in {
            "trial",
            "save_review",
        }:
            return frame
        try:
            self.host.work.read_saved(p, frame.qualification_trial_id)
            return frame
        except WorkNotFound:
            pass
        child_id = frame.qualification_trial_id.removesuffix(":trial:1")
        source = self._source(p, frame.qualification_source_id)
        approved = json.loads(source.candidate.content)
        intent = intent_digest([frame.qualification_source_id, frame.qualification_trial_id])
        case_approval = self._human(
            p,
            self.operator(p, "promote"),
            command=child_id + ":case-approval",
            content={
                "kind": "workflow_independent_trial_approval",
                "authoring_id": child_id,
                "draft_digest": frame.draft.digest,
                "approved_values": approved["approved_values"],
                "message": (
                    "Run the reviewed workflow with this independent case's approved values. "
                    "Use the issued case inputs and bound arguments for reads and writes."
                ),
            },
            sources=(frame.draft_evidence_id,)
            if frame.qualification_expectation_id and frame.draft_evidence_id
            else (frame.qualification_source_id,),
        )
        child = AuthoringFrame(
            authoring_id=child_id,
            revision=1,
            phase="trial",
            command=PreparationCommand.model_validate(
                {
                    **frame.command.model_dump(),
                    "values": approved["approved_values"],
                }
            ),
            policy_digest=frame.policy_digest,
            actor_object_id=frame.actor_object_id,
            provider_object_id=frame.provider_object_id,
            instruction_evidence_id=case_approval,
            source_ids=tuple(dict.fromkeys((*frame.source_ids, case_approval))),
            artifacts=frame.artifacts,
            draft=frame.draft,
            draft_evidence_id=frame.draft_evidence_id,
            review_digest=frame.review_digest,
            approval_reference=frame.qualification_source_id,
            approval_revision=1,
            trial_work_id=frame.qualification_trial_id,
            qualification_case=True,
            updated_at=self.clock.now(),
        )
        initial = "qualification-approved"
        child = self.store.append(p, child, expected_revision=0, command_id=initial, digest=intent)
        try:
            self._trial(p, child, initial, intent)
        except TrialNeedsInput as error:
            return self._save(
                p,
                frame,
                "qualification-needs-input:" + frame.qualification_source_id,
                intent,
                qualification_issue_error=str(error),
            )
        return frame

    def _qualification(self, p: PrincipalContext, frame: AuthoringFrame) -> dict[str, Any]:
        if frame.qualification_source_id:
            source = self._source(p, frame.qualification_source_id)
            invoice_labels = None
            expectation = None
            if frame.qualification_expectation_id is not None:
                expectation, _ = self._invoice_expectation(p, frame)
                if json.loads(source.candidate.content).get("expectation_evidence_id") != str(
                    expectation.evidence_id
                ):
                    raise ValueError("The trial does not cite the signed independent expectation")
                invoice_labels = WorkflowQualificationLabels.model_validate_json(
                    frame.qualification_invoice_labels_json or ""
                )
            qualification = WorkflowQualificationReader(
                self.host,
                (
                    WorkflowQualificationSource(
                        evidence_id=source.evidence_id,
                        payload_digest=source.stable_payload_digest,
                    ),
                ),
            )(p, frame, invoice_labels=invoice_labels)
            if expectation is not None:
                qualification["source_refs"].append(str(expectation.evidence_id))
            return qualification
        if frame.qualification_expectation_id or self._invoice_qualification_binding(frame):
            raise ValueError("Run a signed independent invoice case before saving this method")
        if self.qualify is None:
            raise ValueError("Run an independent labelled case before saving this method")
        return self.qualify(p, frame)

    def conversation_references(self, p: PrincipalContext, request: Any) -> frozenset[str]:
        # Client text is only a lookup hint. Verify the authoring reference was actually
        # issued by an owned native saved Ask receipt, then authorize its current sources.
        hints = set(re.findall(r"workflow:[a-f0-9]{32}", request.message_context or ""))
        allowed = set()
        for aid in hints:
            try:
                frame = self.store.read(p, aid)
                self._authorize(p, frame)
                row = self.runtime.answering.product_requests.read(p, frame.command.command_id)
                receipt = row.get("message_receipt") or {}
                if receipt.get("workflow", {}).get("authoring_id") == aid:
                    allowed.add(aid)
            except (PermissionError, AuthoringNotFound):
                continue
        return frozenset(allowed)

    def authorized_controls(
        self, p: PrincipalContext, text: str, current_message: str | None = None
    ) -> tuple[WorkflowControlBinding, ...]:
        """Issue bindings from authorized native frames, never from client-supplied JSON."""

        class Hint:
            message_context = text

        # Explicit IDs in this user's current instruction are lookup hints too.
        # Unlike quoted client context, they need not come from a saved Ask receipt;
        # current native authorization still decides which scenes can be issued.
        candidates = self.conversation_references(p, Hint()) | frozenset(
            re.findall(r"workflow:[a-f0-9]{32}", current_message or "")
        )
        parts = []
        for aid in sorted(candidates):
            try:
                frame = self.store.read(p, aid)
                self._authorize(p, frame)
            except (PermissionError, AuthoringNotFound):
                continue
            parts.append(
                WorkflowControlBinding(
                    authoring_id=aid,
                    expected_revision=frame.revision,
                    target_digest=frame.review_digest,
                    description=canonical_json(
                        {
                            "phase": frame.phase,
                            "question": frame.question,
                            "outcome": (
                                frame.draft.outcome.description
                                if frame.draft
                                else frame.command.outcome
                            ),
                        }
                    )[:2000],
                )
            )
        return tuple(parts)

    def record_control(
        self,
        p: PrincipalContext,
        aid: str,
        *,
        command_id: str,
        expected_revision: int,
        target_digest: str | None,
        operation: Literal[
            "answer", "revise_case", "revise_method", "approve_trial", "save_method", "cancel"
        ],
        passage: str,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {}
        if operation in {"answer", "revise_case", "revise_method"}:
            payload = {"message": passage}
        body = WorkflowCommand(
            command_id=command_id,
            expected_revision=expected_revision,
            operation=operation,
            target_digest=target_digest,
            payload=payload,
        )
        if operation in {"answer", "revise_case", "revise_method", "cancel"}:
            return self.command(p, aid, body)
        digest = intent_digest({**body.model_dump(mode="json"), "passage": passage})
        old = self.store.command(p, aid, command_id, digest)
        if old is not None:
            return self.read(p, aid)
        frame = self.store.read(p, aid)
        self._authorize(
            p, frame, right="promote" if operation == "save_method" else "author", current=True
        )
        if frame.revision != expected_revision or frame.review_digest != target_digest:
            raise AuthoringConflict("Review the latest exact plan before approving it")
        if frame.pending_control_json is not None:
            raise AuthoringConflict("Continue or cancel the recorded instruction first")
        if operation == "approve_trial" and (
            frame.phase != "review" or frame.draft is None or frame.feedback or frame.question
        ):
            raise AuthoringConflict("Resolve the current review before approving a trial")
        if operation == "save_method":
            if (
                frame.draft is None
                or frame.trial_work_id is None
                or frame.phase not in {"trial", "save_review"}
                or self.host.work.store.read(p, frame.trial_work_id).status != "completed"
            ):
                raise AuthoringConflict("Complete the reviewed trial before saving its method")
            if frame.correction_scope == "case" and frame.draft.base_method is not None:
                raise AuthoringConflict(
                    "Review a future-method correction before replacing this method"
                )
        source = self._human(
            p,
            self.operator(p, "author"),
            command=aid + ":control:" + command_id,
            content={
                "kind": "workflow_instruction",
                "authoring_id": aid,
                "message": passage,
                "scope": operation,
            },
            sources=frame.source_ids,
        )
        frame = self._save(
            p,
            frame,
            command_id,
            digest,
            pending_control_json=canonical_json(
                {"instruction_command_id": command_id, "operation": operation}
            ),
            source_ids=tuple(dict.fromkeys((*frame.source_ids, source))),
            message="Your instruction is recorded. Continue it here to finish outside "
            "the saved-answer transaction.",
        )
        return self.project(p, frame)

    def _advance_control(
        self, p: PrincipalContext, frame: AuthoringFrame, command: WorkflowCommand, digest: str
    ) -> dict[str, Any]:
        assert frame.pending_control_json is not None
        pending = json.loads(frame.pending_control_json)
        if "effect" not in pending:
            assert frame.draft is not None
            op = pending["operation"]
            payload: dict[str, JsonValue] = (
                {"values": frame.command.values}
                if op == "approve_trial"
                else {"scope": frame.draft.limits.scope, "trial_work_id": frame.trial_work_id}
            )
            effect = WorkflowCommand(
                command_id=pending["instruction_command_id"] + ":effect",
                expected_revision=frame.revision + 1,
                operation=op,
                target_digest=frame.review_digest,
                payload=payload,
            )
            pending = {
                **pending,
                "effect": effect.model_dump(mode="json"),
                "advance_command_id": command.command_id,
            }
            frame = self._save(
                p, frame, command.command_id, digest, pending_control_json=canonical_json(pending)
            )
        effect = WorkflowCommand.model_validate_json(canonical_json(pending["effect"]))
        self.command(p, frame.authoring_id, effect)
        frame = self.store.read(p, frame.authoring_id)
        frame = self._save(
            p,
            frame,
            pending["advance_command_id"] + ":finished",
            self.store.command_digest(p, frame.authoring_id, pending["advance_command_id"]),
            pending_control_json=None,
        )
        return self.project(p, frame)

    def _reviewable_method(
        self, p: PrincipalContext, method: CapabilityBindingRef, draft_id: str
    ) -> tuple[WorkflowDraft, tuple[str, ...]]:
        binding = self.host.execution.read(
            p,
            CapabilityReference(
                capability_id=method.capability_id, version=method.capability_version
            ),
            method.binding_version,
        )
        for _, activation in self.store.capability_activations(
            p, method.capability_id, method.capability_version
        ):
            if activation.draft is None or activation.policy_digest != self.policy_digest:
                continue
            for source in activation.source_ids:
                self._source(p, source)
            if self.program_digest(
                self._binding(p, activation, method.capability_id, method.capability_version)
            ) != self.program_digest(binding):
                continue
            data = activation.draft.model_dump(mode="json")
            data.update(draft_id=draft_id, digest="", base_method=method.model_dump(mode="json"))
            return WorkflowDraft.model_validate_json(canonical_json(data)), activation.source_ids
        raise PermissionError(
            "This saved method has no accessible reviewed authoring basis; "
            "import its supported method before teaching a revision"
        )

    @staticmethod
    def _component_refs(draft: WorkflowDraft) -> tuple[CapabilityBindingRef, ...]:
        return tuple(dict.fromkeys(s.component for s in draft.method.steps if s.component))

    def _components(
        self,
        p: PrincipalContext,
        refs: tuple[CapabilityBindingRef, ...] | None = None,
        *,
        current: bool = True,
    ) -> tuple[WorkflowComponent, ...]:
        return cast(
            tuple[WorkflowComponent, ...],
            self.host.execution.authoring_components(
                p, tools=self._tools(p), refs=refs, current=current
            ),
        )

    def _request(self, p: PrincipalContext, frame: AuthoringFrame) -> WorkflowAuthoringRequest:
        instruction = self._source(p, frame.instruction_evidence_id)
        employee_message_reference = None
        examples = [
            WorkflowTeachingExample(
                reference=frame.instruction_evidence_id,
                description="Authenticated employee instruction, not reported practice",
                content=instruction.candidate.content,
            )
        ]
        for source in frame.source_ids:
            if source != frame.instruction_evidence_id:
                item = self._source(p, source)
                try:
                    body = json.loads(item.candidate.content)
                except ValueError:
                    body = {}
                if isinstance(body, dict) and body.get("kind") == "workflow_instruction":
                    if frame.employee_message and body.get("message") == frame.employee_message:
                        employee_message_reference = source
                    examples.append(
                        WorkflowTeachingExample(
                            reference=source,
                            revision=item.candidate.revision_key,
                            description="Exact attributed teaching/source passage",
                            content=item.candidate.content,
                        )
                    )
        for ref in frame.artifacts:
            raw = self.host.artifacts.read(p, ref)
            if len(raw) > 64000:
                raise ValueError(
                    "Use a bounded representative teaching example; the original remains in Files"
                )
            from fyralis.connectors import (
                extract_document,
            )

            try:
                content = (
                    raw.decode()
                    if ref.media_type
                    in {"text/csv", "text/plain", "text/markdown", "application/json"}
                    else canonical_json(extract_document(raw, ref.media_type))
                )
            except (UnicodeError, ValueError) as exc:
                raise ValueError(
                    "This teaching example needs an installed full-content reader"
                ) from exc
            examples.append(
                WorkflowTeachingExample(
                    reference=ref.evidence_id or ref.artifact_id,
                    revision=str(ref.logical_revision),
                    description=ref.artifact_id,
                    content=content,
                    artifact=ref,
                )
            )
        if len(examples) > 16:
            raise ValueError("Narrow the current teaching sources to sixteen originals")
        tools = self._tools(p)
        return WorkflowAuthoringRequest(
            draft_id=frame.authoring_id,
            provider_object_id=frame.provider_object_id,
            instruction=frame.command.instruction,
            requested_outcome=frame.command.outcome,
            employee_message=frame.employee_message,
            request_source_references={
                "instruction": frame.instruction_evidence_id,
                **(
                    {"employee_message": employee_message_reference}
                    if employee_message_reference
                    else {}
                ),
            },
            current_draft=frame.draft,
            examples=tuple(examples),
            tools=tools,
            resource_references=self.host.workflow_resource_references(p, tools),
            components=self._components(p),
            verification_profiles_json=canonical_json(
                [p.model_dump(mode="json") for p in self.policy.profiles]
            ),
            compiler_feedback=tuple(
                f"{f.path}: {f.message} {f.correction}" for f in frame.feedback
            ),
            values=frame.command.values,
        )

    def _tools(self, p: PrincipalContext) -> tuple[ToolDescription, ...]:
        return tuple(
            tool.model_copy(
                update={
                    "resource_ids": tuple(sorted(set(tool.resource_ids) & self.policy.resource_ids))
                }
            )
            for tool in self.host.dispatcher.discover(p)
            if tool.tool in self.policy.tools
            and tool.effect in self.policy.effects
            and set(tool.resource_ids) & self.policy.resource_ids
        )

    def constrain_authority(
        self, p: PrincipalContext, command: PreparationCommand, allowed: PreparationAuthority
    ) -> PreparationAuthority:
        governed = command.context.kind == "workflow_trial"
        if not governed and command.selection is not None:
            governed = any(
                owner == str(p.principal_id) and frame.policy_digest == self.policy_digest
                for owner, frame in self.store.activations(p, command.selection)
            )
        if not governed:
            return allowed
        tools = {tool.tool for tool in self._tools(p)}
        return replace(
            allowed,
            tools=tuple(tool for tool in allowed.tools if tool in tools),
            resource_ids=allowed.resource_ids & self.policy.resource_ids,
            deadline=min(allowed.deadline, self.policy.expires_at),
        )

    def _selected_answer(
        self, p: PrincipalContext, frame: AuthoringFrame, text: str
    ) -> dict[str, JsonValue]:
        """Fill only the native preparer's pending slot, without interpreting a new method."""
        assert frame.method is not None and frame.preparation_feedback is not None
        binding = self.host.execution.read(
            p,
            CapabilityReference(
                capability_id=frame.method.capability_id,
                version=frame.method.capability_version,
            ),
            frame.method.binding_version,
        )
        slot = (
            next(
                (
                    item
                    for item in binding.preparation.slots
                    if item.key == frame.preparation_feedback.slot
                ),
                None,
            )
            if binding.preparation is not None
            else None
        )
        if slot is None:
            raise AuthoringConflict("Read the current method before answering its missing input")
        value: JsonValue = text.strip()
        if slot.many or slot.type in {"boolean", "integer"}:
            if (
                slot.type == "boolean"
                and not slot.many
                and text.strip().casefold() in {"yes", "no"}
            ):
                value = text.strip().casefold() == "yes"
            else:
                try:
                    value = cast(JsonValue, json.loads(text))
                except ValueError as exc:
                    raise ValueError(
                        f"Answer {slot.key} with its requested {slot.type}"
                        + (" list" if slot.many else " value")
                    ) from exc
        values = value if slot.many else [value]
        if not isinstance(values, list) or not values or len(values) > slot.max_items:
            raise ValueError(f"Provide a bounded nonempty list for {slot.key}")
        if slot.type != "reference":
            validated = [ParameterizedWorkPreparer._literal(slot, item) for item in values]
            value = validated if slot.many else validated[0]
        return {**frame.command.values, slot.key: value}

    def _prepare_selected(
        self, p: PrincipalContext, frame: AuthoringFrame, command: str, digest: str
    ) -> AuthoringFrame:
        """Recover one exact selected method's native preparation without another contact."""
        assert frame.method is not None and frame.draft is None
        self._authorize(p, frame, current=True)
        if frame.binding_pending:
            raise AuthoringConflict("The binding contact is unsettled; preserve its receipt.")
        if frame.stage_command_id is None:
            frame = self._save(
                p,
                frame,
                command,
                digest,
                phase="drafting",
                stage_command_id=command,
                question=None,
                message="Preparing this case using the saved method and current permissions.",
            )
        prepared = frame.command.model_copy(update={"selection": frame.method})
        work = self.host.work.prepare_command(p, prepared)
        if isinstance(work, PreparationFeedback):
            binder = getattr(self.model, "bind", None)
            if (
                work.status == "needs_clarification"
                and work.inputs is not None
                and callable(binder)
                and not frame.binding_attempted
                and frame.calls_reserved < self.policy.max_model_calls
            ):
                binding_inputs = work.inputs
                request = BindingRequest(
                    command=prepared,
                    inputs=binding_inputs,
                    feedback=work,
                    clarification=frame.employee_message,
                )
                frame = self._save(
                    p,
                    frame,
                    command + ":binding",
                    digest,
                    calls_reserved=frame.calls_reserved + 1,
                    binding_pending=True,
                    binding_attempted=True,
                    stage_request_json=request.model_dump_json(),
                    stage_result_json=None,
                    message="Binding this request to the selected method's inputs.",
                )
                try:
                    proposal = binder(request)
                    proposal = BindingProposal.model_validate_json(proposal.model_dump_json())
                    if proposal.status == "needs_input":
                        work = PreparationFeedback(
                            status="needs_clarification",
                            message=cast(str, proposal.question),
                            inputs=binding_inputs,
                        )
                    else:
                        bound = bind_values(frame.command, binding_inputs, proposal)
                        frame = self._save(
                            p,
                            frame,
                            command + ":bound",
                            digest,
                            command=bound,
                            binding_pending=False,
                            stage_result_json=proposal.model_dump_json(),
                        )
                        return self._prepare_selected(p, frame, command, digest)
                except ValueError as error:
                    work = PreparationFeedback(
                        status="needs_clarification",
                        message=str(error),
                        inputs=work.inputs,
                    )
                frame = self._save(
                    p,
                    frame,
                    command + ":binding-feedback",
                    digest,
                    binding_pending=False,
                    stage_result_json=proposal.model_dump_json()
                    if "proposal" in locals()
                    else None,
                )
            return self._save(
                p,
                frame,
                command + ":preparation-feedback",
                digest,
                phase="needs_input" if work.status == "needs_clarification" else "blocked",
                question=work.message if work.status == "needs_clarification" else None,
                preparation_feedback=work,
                stage_command_id=None,
                message=work.message,
            )
        return self._save(
            p,
            frame,
            command + ":prepared",
            digest,
            phase="trial",
            trial_work_id=work.request.command_id,
            stage_command_id=None,
            question=None,
            preparation_feedback=None,
            message="Using the applicable saved method with this case's fresh inputs.",
        )

    def _propose(
        self, p: PrincipalContext, frame: AuthoringFrame, command: str, digest: str
    ) -> AuthoringFrame:
        if frame.method is not None and frame.draft is None and frame.applicability_checked:
            return self._prepare_selected(p, frame, command, digest)
        # Older settled non-draft results could retain the preceding draft's errors.
        # Repair only that proven mismatch; spent contacts/repairs remain unchanged.
        if frame.feedback and frame.stage_command_id is None and frame.stage_result_json:
            try:
                settled = WorkflowAuthoringProposal.model_validate_json(frame.stage_result_json)
            except ValueError:
                settled = None
            if settled is not None and settled.kind in {"unsupported", "needs_input"}:
                frame = self._save(p, frame, command + ":settled-feedback", digest, feedback=())
        if frame.feedback and frame.repairs_reserved >= self.policy.max_repairs:
            raise ValueError("The original bounded compiler-repair allowance is exhausted")
        if frame.calls_reserved >= self.policy.max_model_calls:
            raise ValueError("This teaching session has reached its immutable model allowance")
        if frame.draft is None and not frame.applicability_checked:
            options = self._components(p)
            if options:
                candidates = []
                for definition in options:
                    ref = definition.method
                    candidates.append(
                        WorkflowSelectionCandidate(
                            method=ref,
                            name=definition.name,
                            outcome=definition.outcome,
                            outputs=definition.outputs,
                            inputs=definition.inputs,
                            conditions=definition.conditions,
                            exclusions=definition.exclusions,
                            unknowns=definition.unknowns,
                            source_refs=definition.source_refs,
                        )
                    )
                selection_request = WorkflowSelectionRequest(
                    instruction=frame.command.instruction
                    + (
                        "\nCurrent employee clarification: " + frame.employee_message
                        if frame.employee_message
                        else ""
                    ),
                    requested_outcome=frame.command.outcome,
                    candidates=tuple(candidates),
                    values_json=canonical_json(frame.command.values),
                )
                frame = self._save(
                    p,
                    frame,
                    command,
                    digest,
                    stage_command_id=command,
                    stage_request_json=selection_request.model_dump_json(),
                    stage_result_json=None,
                    calls_reserved=frame.calls_reserved + 1,
                    message="Checking whether a current saved method fits this request.",
                )
                try:
                    selection = self.model.select(selection_request)
                    validate_workflow_selection(selection, tuple(c.method for c in candidates))
                    issued = {c.method: set(c.source_refs) for c in candidates}
                    if any(not set(r.source_refs) <= issued[r.method] for r in selection.reasons):
                        raise ValueError("Cite only this selection's issued method metadata")
                except ValueError as error:
                    return self._save(
                        p,
                        frame,
                        command + ":selection-error",
                        digest,
                        phase="blocked",
                        stage_command_id=None,
                        stage_result_json=canonical_json(
                            {"status": "invalid", "error": str(error)}
                        ),
                        message="The method response needs correction: " + str(error)[:1000],
                        feedback=(
                            WorkflowCompilerFeedback(
                                path="selection",
                                code="invalid_selection",
                                message=str(error)[:1000],
                                correction="Retry explicitly within the existing allowance "
                                "or cancel.",
                            ),
                        ),
                    )
                if selection.status == "applicable":
                    chosen = selection.selection
                    assert chosen is not None
                    frame = self._save(
                        p,
                        frame,
                        command + ":selection",
                        digest,
                        method=chosen,
                        applicability_checked=True,
                        stage_result_json=selection.model_dump_json(),
                        message="The exact applicable method is saved; preparing this case.",
                    )
                    return self._prepare_selected(p, frame, command, digest)
                frame = self._save(
                    p,
                    frame,
                    command + ":selection",
                    digest,
                    stage_command_id=None,
                    applicability_checked=selection.status == "no_applicable_method",
                    stage_result_json=selection.model_dump_json(),
                )
                self._authorize(p, frame, current=True)
                if selection.status == "no_applicable_method" and frame.selection_only:
                    return self._save(
                        p,
                        frame,
                        command + ":unavailable",
                        digest,
                        phase="blocked",
                        applicability_checked=False,
                        message="No applicable saved method is available. You can check again "
                        "after the catalog changes or cancel; authoring is not authorized.",
                    )
                if selection.status != "no_applicable_method":
                    return self._save(
                        p,
                        frame,
                        command + ":question",
                        digest,
                        phase="needs_input",
                        question=(
                            "Clarify the method, scope or inputs before continuing:\n"
                            + "\n".join(reason.reason for reason in selection.reasons)
                            if selection.reasons
                            else "Which applicable method and scope should I use?"
                        ),
                        message="The saved-method assessment needs review before continuing.",
                    )
                command = command + ":draft"
                if frame.calls_reserved >= self.policy.max_model_calls:
                    raise ValueError(
                        "This teaching session has reached its immutable model allowance"
                    )
        if frame.selection_only:
            raise PermissionError(
                "No applicable saved method is available; this employee's policy "
                "permits use, not authoring a replacement"
            )
        request = self._request(p, frame)
        # Persist request and charge before contact. No provider call is made under a DB lock.
        frame = self._save(
            p,
            frame,
            command,
            digest,
            phase="drafting",
            stage_command_id=command,
            stage_request_json=request.model_dump_json(),
            stage_result_json=None,
            calls_reserved=frame.calls_reserved + 1,
            repairs_reserved=frame.repairs_reserved + int(bool(frame.feedback)),
            message="Deriving a proposed method from the disclosed sources and tools.",
        )
        try:
            proposal = self.model.propose(request)
        except Exception as error:
            return self._proposal_failure(p, frame, command, digest, error)
        frame = self._save(
            p, frame, command + ":received", digest, stage_result_json=proposal.model_dump_json()
        )
        return self._resume_proposal(p, frame)

    def _resume_proposal(self, p: PrincipalContext, frame: AuthoringFrame) -> AuthoringFrame:
        command = frame.stage_command_id
        assert command is not None and frame.stage_result_json is not None
        digest = self.store.command_digest(p, frame.authoring_id, command)
        request = WorkflowAuthoringRequest.model_validate_json(frame.stage_request_json or "")
        proposal = WorkflowAuthoringProposal.model_validate_json(frame.stage_result_json)
        try:
            self._authorize(p, frame, current=True)
            if proposal.draft is None:
                return self._save(
                    p,
                    frame,
                    command + ":result",
                    digest,
                    phase="needs_input" if proposal.kind == "needs_input" else "blocked",
                    question=proposal.question,
                    message=proposal.explanation,
                    feedback=(),
                    stage_command_id=None,
                    stage_result_json=proposal.model_dump_json(),
                )
            draft = request.bind_sources(proposal.draft)
            proposal = proposal.model_copy(update={"draft": draft})
            if not set(draft.limits.effects) <= self.policy.effects:
                raise PermissionError("The proposed effects exceed the installed authoring policy")
            if frame.draft and frame.draft.base_method != draft.base_method:
                raise ValueError(
                    "A correction must preserve the exact native base-method reference"
                )
            evidence_id = self._proposal_evidence(p, frame, draft)
            result = compile_workflow(
                draft,
                tools=request.tools,
                profiles=self.policy.profiles,
                draft_evidence_id=evidence_id,
                components=request.components,
            )
            origin = self.host.preparation._origin(p, frame.command)
            declared = {slot.key for slot in draft.preparation.slots}
            retained = declared | set(origin.locked_values)
            values = {
                **{k: v for k, v in frame.command.values.items() if k in retained},
                **proposal.values,
            }
            next_command = bind_values(
                frame.command,
                PreparationInputs(
                    slots=draft.preparation.slots,
                    values=frame.command.values,
                    locked_values=origin.locked_values,
                ),
                BindingProposal(
                    status="ready",
                    values=values,
                    replaced_keys=tuple(
                        k
                        for k, v in frame.command.values.items()
                        if k not in values or canonical_json(values[k]) != canonical_json(v)
                    ),
                    explanation="Bind proposed case values to the reviewed draft's named inputs.",
                ),
            )
            values = next_command.values
            review_digest = intent_digest(
                [
                    draft.digest,
                    values,
                    sorted(frame.source_ids),
                    [r.model_dump(mode="json") for r in frame.artifacts],
                    self.policy_digest,
                ]
            )
            return self._save(
                p,
                frame,
                command + ":result",
                digest,
                phase="review" if result.ok else "blocked",
                draft=draft,
                draft_evidence_id=evidence_id,
                review_digest=review_digest,
                command=next_command,
                feedback=result.feedback,
                question=draft.question,
                source_ids=tuple(dict.fromkeys((*frame.source_ids, evidence_id))),
                stage_command_id=None,
                stage_result_json=proposal.model_dump_json(),
                message=proposal.explanation,
            )
        except AuthoringConflict:
            raise
        except (ValueError, PermissionError) as error:
            return self._proposal_failure(p, frame, command, digest, error)

    def _proposal_failure(
        self, p: PrincipalContext, frame: AuthoringFrame, command: str, digest: str, exc: Exception
    ) -> AuthoringFrame:
        if isinstance(exc, AuthoringConflict):
            raise exc
        unsettled = (
            not isinstance(exc, (ValueError, PermissionError))
            and getattr(exc, "diagnostic_response_bytes", None) is None
        )
        return self._save(
            p,
            frame,
            command + ":failure",
            digest,
            phase="blocked",
            stage_command_id=command if unsettled else None,
            message=(
                "The previous model request has an unsettled outcome. Recover its receipt "
                "before creating another plan."
                if unsettled
                else f"The proposal needs correction: {str(exc)[:1000]}"
            ),
            feedback=(
                WorkflowCompilerFeedback(
                    path="provider.proposal",
                    code="proposal_failed",
                    message=str(exc)[:1000] or type(exc).__name__,
                    correction=(
                        "Recover the original model receipt before continuing."
                        if unsettled
                        else "Correct the proposal within its original allowance."
                    ),
                ),
            ),
            stage_result_json=frame.stage_result_json
            or canonical_json({"error": type(exc).__name__, "message": str(exc)[:1000]}),
        )

    def _proposal_evidence(
        self, p: PrincipalContext, frame: AuthoringFrame, draft: WorkflowDraft
    ) -> str:
        source = SourceInstanceId("fyralis:workflow-proposals:v1")
        self.runtime.evidence.register_source(
            SourceDescriptor(
                tenant_id=p.tenant_id,
                source_instance_id=source,
                descriptor_version=1,
                source_type="workflow_proposal",
                semantic_role="Generated proposal awaiting explicit review",
                authority_notes="Not company practice, policy, execution proof or permission",
                freshness_notes="Immutable exact draft digest",
                revision_capability=RevisionCapability.IMMUTABLE_EVENT,
            )
        )
        from fyralis.foundation import AccessLabel

        basis = intent_digest([draft.digest, frame.source_ids, sorted(p.compartments)])
        candidate = EvidenceCandidate(
            tenant_id=p.tenant_id,
            source_instance_id=source,
            source_item_key=frame.authoring_id + ":" + basis,
            revision_key=draft.digest,
            kind=EvidenceKind.EVENT,
            content=canonical_json(
                {
                    "generated_proposal": draft.model_dump(mode="json"),
                    "supporting_sources": frame.source_ids,
                }
            ),
            source_locator="fyralis://workflow-proposal/" + draft.digest + "/basis/" + basis,
            access=AccessLabel(tenant_id=p.tenant_id, required_compartments=p.compartments),
        )
        item = self.runtime.evidence.append(
            candidate,
            frame.authoring_id + ":proposal:" + stable_payload_digest(candidate),
        ).evidence
        return str(item.evidence_id)

    def _approved(
        self, p: PrincipalContext, context: WorkflowTrialPreparationContext, *, current: bool
    ) -> AuthoringFrame:
        frame = self.store.read(p, context.authoring_id, revision=context.authoring_revision)
        self._authorize(p, frame, current=current)
        if (
            frame.draft is None
            or context.draft_digest != frame.draft.digest
            or context.approval_reference != frame.approval_reference
            or frame.approval_revision != frame.revision
            or context.origin != frame.command.context
        ):
            raise PermissionError("The trial differs from its exact native review and approval")
        if frame.qualification_case:
            self._source(p, frame.approval_reference)
        return frame

    @staticmethod
    def _retained_values(
        values: dict[str, JsonValue], previous: WorkflowDraft | None, current: WorkflowDraft
    ) -> dict[str, JsonValue]:
        retired = (
            {slot.key for slot in previous.preparation.slots}
            - {slot.key for slot in current.preparation.slots}
            if previous is not None
            else set()
        )
        return {key: value for key, value in values.items() if key not in retired}

    def _trial_values(self, frame: AuthoringFrame) -> dict[str, JsonValue]:
        assert frame.draft is not None
        values = frame.command.values
        if not set(values) - {slot.key for slot in frame.draft.preparation.slots}:
            return values
        # Older reviewed corrections kept values for removed steps. Their exact saved
        # request/result proves which prior slots were retired; preserve the journal,
        # approval and arbitrary unknown-input rejection, projecting only those slots out.
        try:
            request = WorkflowAuthoringRequest.model_validate_json(frame.stage_request_json or "")
            proposal = WorkflowAuthoringProposal.model_validate_json(frame.stage_result_json or "")
        except ValueError:
            return values
        if (
            request.draft_id != frame.authoring_id
            or request.provider_object_id != frame.provider_object_id
            or proposal.kind != "draft"
            or proposal.draft != frame.draft
        ):
            return values
        retained = self._retained_values(values, request.current_draft, frame.draft)
        # An explicitly proposed unknown value is not an obsolete inherited value.
        retained.update({key: values[key] for key in proposal.values if key in values})
        return retained

    def trial_origin(
        self, p: PrincipalContext, command: PreparationCommand, *, current: bool = True
    ) -> PreparationOrigin:
        context = command.context
        if (
            not isinstance(context, WorkflowTrialPreparationContext)
            or command.selection is not None
        ):
            raise PermissionError("A draft trial needs its native proposal origin")
        frame = self._approved(p, context, current=current)
        assert frame.draft is not None
        if (
            command.values != self._trial_values(frame)
            or command.outcome != frame.draft.outcome.description
            or command.command_id != frame.trial_work_id
            or command.instruction != frame.command.instruction
        ):
            raise PermissionError("The trial values, result or identity differ from review")
        original = frame.command
        origin = self.host.preparation._origin(p, original, current=current)
        return PreparationOrigin(
            None,
            inputs=origin.inputs,
            deadline=min(origin.deadline, self.policy.expires_at)
            if origin.deadline
            else self.policy.expires_at,
            locked_values=origin.locked_values,
        )

    def _input(self, p: PrincipalContext, reference: str, key: str) -> WorkInput:
        item = self._source(p, reference)
        return WorkInput(
            key="workflow-authoring:" + key,
            kind="evidence",
            reference=reference,
            version=item.stable_payload_digest,
            content_json=item.candidate.content,
            access=item.candidate.access,
        )

    def selected_inputs(
        self, p: PrincipalContext, command: PreparationCommand, *, current: bool = True
    ) -> tuple[WorkInput, ...]:
        """Keep this request's authenticated custody when using a saved method."""
        aid = (
            "workflow:"
            + intent_digest([str(p.tenant_id), str(p.principal_id), command.command_id])[:32]
        )
        try:
            frame = self.store.read(p, aid)
        except AuthoringNotFound:
            return ()
        self._authorize(p, frame, current=current)
        if (
            frame.draft is not None
            or frame.method is None
            or command != frame.command.model_copy(update={"selection": frame.method})
        ):
            raise PermissionError("Selected method inputs must retain the exact native request")
        return tuple(
            self._input(p, source, intent_digest(source)[:24]) for source in frame.source_ids
        )

    def trial_recipe(
        self, p: PrincipalContext, command: PreparationCommand, *, current: bool = True
    ) -> PreparationRecipe:
        context = command.context
        if not isinstance(context, WorkflowTrialPreparationContext):
            raise PermissionError("A workflow trial requires native review custody")
        frame = self._approved(p, context, current=current)
        assert frame.draft is not None and frame.draft_evidence_id is not None
        components = self._components(p, self._component_refs(frame.draft), current=current)
        result = compile_workflow(
            frame.draft,
            tools=self._tools(p),
            profiles=self.policy.profiles,
            draft_evidence_id=frame.draft_evidence_id,
            components=components,
        )
        if result.compiled is None:
            raise PermissionError(
                "The exact reviewed draft no longer compiles with installed tools"
            )
        sources = frame.source_ids
        if frame.qualification_case:
            approval = self._source(p, frame.instruction_evidence_id)
            body = json.loads(approval.candidate.content)
            if isinstance(body, dict) and body.get("kind") == "workflow_independent_trial_approval":
                # The lineage remains authorized in _approved. Work sees the reviewed
                # method, example files and this case's approval without the expected output.
                sources = tuple(
                    dict.fromkeys(
                        (
                            frame.instruction_evidence_id,
                            frame.draft_evidence_id,
                            *(ref.evidence_id for ref in frame.artifacts if ref.evidence_id),
                        )
                    )
                )
        inputs = tuple(self._input(p, source, intent_digest(source)[:24]) for source in sources)
        inputs += self.host.execution.component_inputs(p, components, current=current)
        return PreparationRecipe(
            result.compiled.recipe.template,
            step_bindings=result.compiled.recipe.step_bindings,
            inputs=inputs,
        )

    def authorize_input(self, p: PrincipalContext, item: WorkInput) -> bool:
        if not item.key.startswith("workflow-authoring:") or item.kind != "evidence":
            return False
        try:
            try:
                self.operator(p, "author", expired=True)
            except PermissionError:
                self.operator(p, "use", expired=True)
            return (
                self._input(p, item.reference, item.key.removeprefix("workflow-authoring:")) == item
            )
        except (PermissionError, ValueError):
            return False

    def input_is_current(self, p: PrincipalContext, item: WorkInput) -> bool:
        if not self.authorize_input(p, item):
            return False
        return bool(self.host._source_current(p, self._source(p, item.reference)))

    def _trial(
        self, p: PrincipalContext, frame: AuthoringFrame, command: str, digest: str
    ) -> AuthoringFrame:
        assert (
            frame.draft is not None
            and frame.approval_revision is not None
            and frame.approval_reference is not None
        )
        if not isinstance(
            frame.command.context,
            (AskPreparationContext, GoalPreparationContext, RequestPreparationContext),
        ):
            raise PermissionError("A workflow trial requires its supported native origin")
        context = WorkflowTrialPreparationContext(
            authoring_id=frame.authoring_id,
            authoring_revision=frame.approval_revision,
            draft_digest=frame.draft.digest,
            approval_reference=frame.approval_reference,
            origin=frame.command.context,
        )
        trial = PreparationCommand.model_validate_json(
            canonical_json(
                {
                    **frame.command.model_dump(mode="json"),
                    "command_id": frame.trial_work_id,
                    "context": context.model_dump(mode="json"),
                    "outcome": frame.draft.outcome.description,
                    "selection": None,
                    "values": self._trial_values(frame),
                }
            )
        )
        work = self.host.work.prepare_command(p, trial)
        if isinstance(work, PreparationFeedback):
            raise TrialNeedsInput(work.message)
        return self._save(
            p,
            frame,
            command + ":issued",
            digest,
            stage_command_id=None,
            message="Trial started. The saved work plan controls execution.",
        )

    def _verified(self, p: PrincipalContext, frame: AuthoringFrame) -> WorkFrame:
        self._authorize(p, frame, current=True)
        work = self.host.work.read_saved(p, frame.trial_work_id)
        if work.status != "completed" or not work.completion_commands:
            raise ValueError("This trial has not completed its original independent checks")
        if any(not self.host.work.input_is_current(p, item) for item in work.inputs):
            raise ValueError("A trial source changed; explicitly review a new current case")
        from fyralis.execution import (
            completion_satisfied,
        )

        if not completion_satisfied(work, work.completion_commands):
            raise ValueError("The original completion evidence is not currently valid")
        return cast(WorkFrame, work)

    def _demonstration(self, p: PrincipalContext, frame: AuthoringFrame) -> str:
        assert frame.draft is not None and frame.reuse_scope is not None
        raw = self._source(p, frame.instruction_evidence_id)
        refs = tuple(
            DemoArtifact(
                evidence_id=EvidenceId(source),
                revision=self._source(p, source).candidate.revision_key,
            )
            for source in frame.source_ids[:12]
        )
        return str(
            self.runtime.demonstrations.submit(
                p,
                DemonstrationImport(
                    command_id=frame.authoring_id + ":demo:" + frame.draft.digest,
                    provider_object_id=ObjectId(frame.provider_object_id),
                    demonstrator_object_id=ObjectId(frame.actor_object_id),
                    scope=frame.reuse_scope,
                    raw_evidence_id=raw.evidence_id,
                    raw_payload_digest=raw.stable_payload_digest,
                    steps=tuple(
                        DemoStep(
                            key=s.key,
                            action=s.action,
                            artifacts=refs,
                            rationale="Explicit reviewed instruction with a real locally verified "
                            "trial; no broad performance claim",
                            meaning="observed_practice",
                            omissions=(
                                "Standing company policy and general reliability are not "
                                "established.",
                            ),
                        )
                        for s in frame.draft.method.steps
                    ),
                ),
            )
        )

    def _finish_save(
        self, p: PrincipalContext, frame: AuthoringFrame, command: str, digest: str
    ) -> AuthoringFrame:
        assert frame.draft is not None
        self._authorize(p, frame, right="promote", current=True)
        self._verified(p, frame)
        reuse_feedback = validate_workflow_reuse(frame.draft)
        if reuse_feedback:
            return self._save(
                p,
                frame,
                command + ":reuse-description",
                digest,
                phase="save_review",
                feedback=reuse_feedback,
                stage_command_id=None,
                message=(
                    "Completed Work is saved. Correct the future-method descriptions before reuse."
                ),
            )
        if frame.qualification_json is None:
            qualification = self._qualification(p, frame)
            if (
                qualification.get("valid") is not True
                or not qualification.get("case_ids")
                or not qualification.get("source_refs")
            ):
                raise ValueError("Independent labelled qualification has not passed")
            for source in qualification["source_refs"]:
                self._source(p, source)
            frame = self._save(
                p,
                frame,
                command + ":qualified",
                digest,
                qualification_json=canonical_json(qualification),
                source_ids=tuple(dict.fromkeys((*frame.source_ids, *qualification["source_refs"]))),
            )
        if frame.teaching_evidence_id is None:
            demo = self._demonstration(p, frame)
            frame = self._save(
                p,
                frame,
                command + ":demonstration",
                digest,
                teaching_evidence_id=demo,
                source_ids=tuple(dict.fromkeys((*frame.source_ids, demo))),
            )
        if frame.consent_evidence_id is None:
            assert frame.draft is not None
            consent = self._human(
                p,
                self.operator(p, "promote"),
                command=frame.authoring_id + ":consent:" + command,
                content={
                    "kind": "workflow_future_use",
                    "draft_digest": frame.draft.digest,
                    "trial_work_id": frame.trial_work_id,
                    "scope": frame.reuse_scope,
                    "teaching_evidence_id": frame.teaching_evidence_id,
                },
                sources=frame.source_ids,
            )
            frame = self._save(
                p,
                frame,
                command + ":consent",
                digest,
                consent_evidence_id=consent,
                source_ids=tuple(dict.fromkeys((*frame.source_ids, consent))),
            )
        frame = self._save(
            p,
            frame,
            command + ":promoting",
            digest,
            phase="promotion",
            message="Publishing the exact reviewed method through native Learning.",
        )
        return self._promote(p, frame, command, digest)

    def _promote(
        self, p: PrincipalContext, frame: AuthoringFrame, command: str, digest: str
    ) -> AuthoringFrame:
        assert frame.draft is not None
        self._authorize(p, frame, right="promote", current=True)
        self._verified(p, frame)
        if self.publisher is None:
            from fyralis.app.workflow_learning import WorkflowLearningPublisher

            self.publisher = WorkflowLearningPublisher(self.runtime, self.host.connect, self.clock)
        if frame.teaching_evidence_id is None:
            demo = self._demonstration(p, frame)
            frame = self._save(
                p, frame, command + ":demonstration", digest, teaching_evidence_id=demo
            )
        assert frame.draft is not None
        record = self.publisher.publish(
            p,
            draft=frame.draft,
            teaching_evidence_id=frame.teaching_evidence_id,
            trial_work_id=frame.trial_work_id,
            consent_evidence_id=frame.consent_evidence_id,
            command_id=frame.authoring_id + ":learning:" + frame.draft.digest,
        )
        if frame.published_capability_id is None:
            frame = self._save(
                p,
                frame,
                command + ":meaning",
                digest,
                published_capability_id=record.capability_id,
                published_capability_version=record.version,
            )
        elif (frame.published_capability_id, frame.published_capability_version) != (
            record.capability_id,
            record.version,
        ):
            raise AuthoringConflict(
                "The recovered Learning publication differs from its checkpoint"
            )
        binding = self._binding(p, frame, record.capability_id, record.version)
        token = self._publishing.set((str(p.principal_id), binding.model_dump_json()))
        try:
            published = self.host.execution.publish(p, binding)
        finally:
            self._publishing.reset(token)
        method = CapabilityBindingRef(
            capability_id=record.capability_id,
            capability_version=record.version,
            binding_version=published.version,
        )
        return self._save(
            p,
            frame,
            command + ":activated",
            digest,
            phase="reusable",
            method=method,
            stage_command_id=None,
            message="This reviewed method is saved for the confirmed future-use scope.",
        )

    def _binding(
        self, p: PrincipalContext, frame: AuthoringFrame, capability_id: str, version: int
    ) -> CapabilityExecutionBinding:
        draft = frame.draft
        assert draft is not None and frame.teaching_evidence_id is not None
        components = self._components(p, self._component_refs(draft))
        expanded = expand_workflow_steps(draft, components)
        keys = {
            s.key: bound_step_key(
                s.component
                or QualifiedStep(
                    capability_id=capability_id, capability_version=version, local_step_key=s.key
                )
            )
            for s in expanded
        }
        template = draft.preparation.model_copy(
            update={
                "step_requirements": workflow_step_requirements(expanded, keys),
                "decision_requirements": tuple(
                    r.decision.model_copy(
                        update={
                            "basis_steps": tuple(keys[k] for k in r.decision.basis_steps),
                            "guarded_steps": tuple(keys[k] for k in r.decision.guarded_steps),
                        }
                    )
                    for r in draft.method.rules
                    if r.enforcement == "human_decision" and r.decision is not None
                ),
                "handoffs": tuple(
                    h.model_copy(
                        update={
                            "source_step": keys[h.source_step],
                            "target_step": keys[h.target_step],
                        }
                    )
                    for h in draft.preparation.handoffs
                ),
                "slot_arguments": tuple(
                    a.model_copy(update={"target_step": keys[a.target_step]})
                    for a in draft.preparation.slot_arguments
                ),
            }
        )
        return CapabilityExecutionBinding(
            format_version=1,
            capability=CapabilityReference(capability_id=capability_id, version=version),
            version=1,
            step_tools=tuple(
                StepTool(
                    step_key=s.component.local_step_key if s.component else s.key,
                    capability_id=s.component.capability_id if s.component else None,
                    capability_version=s.component.capability_version if s.component else None,
                    tool=t,
                )
                for s in expanded
                for t in s.tools
            ),
            components=self._component_refs(draft),
            demonstrations=(EvidenceId(frame.teaching_evidence_id),),
            demonstration_bases=(
                self.runtime.demonstrations.basis(p, EvidenceId(frame.teaching_evidence_id)),
            ),
            preparation=template,
        )

    @staticmethod
    def program_digest(binding: CapabilityExecutionBinding) -> str:
        return intent_digest(binding.model_dump(mode="json", exclude={"version"}))

    def materialize_shared_methods(self, p: PrincipalContext) -> None:
        self.operator(p, "use")
        origin = self.host.execution.capability_reader(p)
        views = []
        offset: int | None = 0
        while offset is not None and offset <= 1024:
            page, offset = self.host.execution.capabilities.catalog_page(
                origin, (ObjectId(self.policy.provider_object_id),), offset=offset
            )
            views.extend(page)
        for view in views:
            if view.needs_review or view.record.status != "active":
                continue
            ref = CapabilityReference(
                capability_id=view.record.capability_id, version=view.record.version
            )
            # Native disclosure checks the complete original source closure for this recipient.
            try:
                self.host.execution._current(p, ref.capability_id)
            except PermissionError:
                continue  # An unrelated private method must not block visible company work.
            for owner, activation in self.store.capability_activations(
                p, ref.capability_id, ref.version
            ):
                if (
                    owner == str(p.principal_id)
                    or activation.policy_digest != self.policy_digest
                    or activation.draft is None
                ):
                    continue
                try:
                    for source in activation.source_ids:
                        self._source(p, source)
                    assert activation.method is not None
                    expected = self._binding(p, activation, ref.capability_id, ref.version)
                except PermissionError:
                    continue
                with self.host.connect() as conn:
                    row = conn.execute(
                        "SELECT payload_json,retired FROM "
                        "tool_execution.capability_bindings WHERE tenant_id=%s AND "
                        "principal_id=%s AND capability_id=%s AND capability_version=%s "
                        "AND binding_version=%s",
                        (
                            str(p.tenant_id),
                            owner,
                            ref.capability_id,
                            ref.version,
                            activation.method.binding_version,
                        ),
                    ).fetchone()
                    local = conn.execute(
                        "SELECT max(binding_version) FROM "
                        "tool_execution.capability_bindings WHERE tenant_id=%s AND "
                        "principal_id=%s AND capability_id=%s AND capability_version=%s",
                        (str(p.tenant_id), str(p.principal_id), ref.capability_id, ref.version),
                    ).fetchone()[0]
                if row is None or row[1]:
                    continue
                source_binding = CapabilityExecutionBinding.model_validate_json(row[0])
                if self.program_digest(source_binding) != self.program_digest(expected):
                    raise PermissionError("The source activation differs from its reviewed program")
                aid = (
                    "workflow:materialized:"
                    + intent_digest(
                        [str(p.principal_id), activation.authoring_id, ref.model_dump(mode="json")]
                    )[:24]
                )
                try:
                    saved = self.store.read(p, aid)
                    assert saved.method is not None
                    self.host.execution.read(p, ref, saved.method.binding_version)
                    break
                except AuthoringNotFound:
                    pass
                except PermissionError:
                    continue
                binding = source_binding.model_copy(update={"version": (local or 0) + 1})
                token = self._publishing.set((str(p.principal_id), binding.model_dump_json()))
                try:
                    binding = self.host.execution.publish(p, binding)
                except PermissionError:
                    continue
                finally:
                    self._publishing.reset(token)
                op = self.operator(p, "use")
                method = CapabilityBindingRef(
                    capability_id=ref.capability_id,
                    capability_version=ref.version,
                    binding_version=binding.version,
                )
                materialized = activation.model_copy(
                    update={
                        "authoring_id": aid,
                        "revision": 1,
                        "actor_object_id": op.actor_object_id,
                        "selection_only": True,
                        "command": activation.command.model_copy(update={"values": {}}),
                        "approval_reference": None,
                        "approval_revision": None,
                        "trial_work_id": None,
                        "calls_reserved": 0,
                        "method": method,
                        "activation_source": activation.authoring_id,
                        "message": (
                            "Existing canonical method projected under this employee's "
                            "own use policy."
                        ),
                        "updated_at": self.clock.now(),
                    }
                )
                self.store.append(
                    p,
                    materialized,
                    expected_revision=0,
                    command_id=aid,
                    digest=self.program_digest(binding),
                )
                break

    def binding_authorized(self, p: PrincipalContext, binding: CapabilityExecutionBinding) -> bool:
        if self._publishing.get() == (str(p.principal_id), binding.model_dump_json()):
            return True
        try:
            self.operator(p, "use")
            ref = CapabilityBindingRef(
                capability_id=binding.capability.capability_id,
                capability_version=binding.capability.version,
                binding_version=binding.version,
            )
            for principal_id, frame in self.store.activations(p, ref):
                if principal_id != str(p.principal_id) or frame.policy_digest != self.policy_digest:
                    continue
                for source in frame.source_ids:
                    item = self._source(p, source)
                    if not self.host._source_current(p, item):
                        return False
                if frame.draft and self.program_digest(
                    self._binding(p, frame, ref.capability_id, ref.capability_version)
                ) == self.program_digest(binding):
                    return True
        except (PermissionError, ValueError, AuthoringNotFound):
            return False
        return False
