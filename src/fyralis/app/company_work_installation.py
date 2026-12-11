"""Explicit installation of local company powers on the existing execution runtime.

Construction never starts a worker, issues a grant, or invokes a model. Hosts supply
their native directory, reviewed admission policy, and company-specific verifiers.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, Protocol, cast

from psycopg import Connection
from pydantic import Field

from fyralis.app.capability_execution import CapabilityExecutionBinding, CapabilityExecutionService
from fyralis.app.condition_observer import ConditionEvidenceObserver, ConditionProbe
from fyralis.app.demonstrations import DemonstrationService
from fyralis.app.improvement import ImprovementResult, ImprovementService
from fyralis.app.preparation import CompanyWorkPreparation
from fyralis.app.work_artifacts import WorkArtifactService, digest
from fyralis.app.work_deferred import DeferredJobIntake
from fyralis.app.work_replies import WorkReplyIntake
from fyralis.connectors import RECORDS_CHECK, local_format_bindings, read_table
from fyralis.evidence import (
    Evidence,
    EvidenceCandidate,
    EvidenceKind,
    EvidenceLedger,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.execution import (
    ConditionAssessment,
    GroundedReference,
    MaintainedCondition,
    NativeSlotResolver,
    PostgresWorkStore,
    PreparationAuthority,
    PreparationCommand,
    PreparationRecipe,
    WorkConflict,
    WorkDecision,
    WorkFrame,
    WorkModel,
    WorkRunner,
    WorkService,
    WorkWorker,
)
from fyralis.foundation import (
    AccessLabel,
    Clock,
    Contract,
    EvidenceId,
    PrincipalContext,
    PrincipalId,
    SourceInstanceId,
    SystemClock,
    TenantId,
    can_read,
)
from fyralis.objects import ObjectPublicationFence
from fyralis.semantic_loop import PostgresCapabilityStore
from fyralis.tools import (
    ArtifactOutput,
    ArtifactQualificationService,
    ArtifactRef,
    ConfirmedReadback,
    PostgresActionExecutor,
    PostgresToolAuthority,
    Reconciliation,
    TabularFixture,
    ToolBinding,
    ToolConnection,
    ToolContext,
    ToolDescription,
    ToolDispatcher,
    ToolGrant,
    ToolInvocation,
    ToolRef,
    ToolRejected,
    ToolResource,
    ToolResult,
    UnknownReadback,
    canonical_json,
    confirmed_readback,
    qualification_bindings,
)

if TYPE_CHECKING:
    from fyralis.app.compose import RuntimeApplication
    from fyralis.app.goal_work import GoalWorkService
    from fyralis.app.staff_cases import StaffCaseService
    from fyralis.app.staff_preset_runtime import StaffPresetInputs, StaffPresetRuntime
    from fyralis.app.staff_question_work import StaffQuestionIntake
    from fyralis.app.staff_questions import StaffQuestions
    from fyralis.app.work_deferred import DeferredJobRoute
    from fyralis.app.work_replies import WorkReplyIntake
    from fyralis.providers import WorkflowResourceReference


class UploadRequest(Protocol):
    command_id: str
    resource_id: str
    artifact_id: str
    media_type: str
    expected_revision: int | None


class UploadIntent(Contract):
    resource_id: str = Field(min_length=1, max_length=200)
    artifact_id: str = Field(min_length=1, max_length=200)
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    byte_count: int = Field(ge=0, le=16 * 1024 * 1024)
    media_type: str = Field(min_length=1, max_length=150)
    expected_revision: int | None = Field(default=None, ge=1)


class CompanyWorkInstallation:
    connection_id = "fyralis-local-company-work-v1"

    def __init__(
        self,
        connect: Callable[[], Connection[Any]],
        *,
        tenant_id: TenantId,
        model: WorkModel,
        workspaces: Mapping[str, tuple[Path, AccessLabel]],
        authority: Callable[[PrincipalContext, PreparationCommand], PreparationAuthority | None],
        references: NativeSlotResolver,
        reference_authorized: Callable[[PrincipalContext, GroundedReference], bool],
        authorize_binding: Callable[[PrincipalContext, CapabilityExecutionBinding], bool],
        can_manage: Callable[[PrincipalContext, TenantId], bool],
        context: Callable[[PrincipalContext], dict[str, Any]] = lambda p: {},
        profiles: Mapping[str, tuple[TabularFixture, ...]] | None = None,
        probes: tuple[ConditionProbe, ...] = (),
        gap_recipe: PreparationRecipe | None = None,
        modules: tuple[Callable[[str, WorkArtifactService], tuple[ToolBinding, ...]], ...] = (),
        clock: Clock | None = None,
        workflow_authoring_policy: Any = None,
        workflow_authoring_model: Any = None,
        workflow_qualify: Any = None,
        knowledge_scopes: Mapping[str, AccessLabel] | None = None,
        reply_poll_seconds: int | None = None,
        staff_questions: StaffQuestions | None = None,
        staff_workflow_presets: Mapping[str, StaffPresetInputs] | None = None,
        workflow_evidence_readers: frozenset[str] = frozenset(),
        workflow_workspace_readers: frozenset[str] = frozenset(),
        workflow_workspace_owner: PrincipalContext | None = None,
        import_targets: frozenset[tuple[str, str]] | None = None,
        deferred_jobs: tuple[DeferredJobRoute, ...] = (),
        goal_completion_scope: str | None = None,
        goal_completion_approvals: Mapping[str, str] | None = None,
        pursuit_gate: Callable[[], None] | None = None,
        pursuit_provider_free: bool = False,
        pursuit_restart_authorizer: Callable[..., Any] | None = None,
        verification_recovery_seconds: int | None = None,
        saved_reads_only: bool = False,
    ):
        self._connect, self.tenant_id, self.model = connect, tenant_id, model
        self.runtime: RuntimeApplication | None = None
        connect = self.connect
        self.saved_reads_only = saved_reads_only
        self.import_targets = import_targets
        self.clock, self.context = clock or SystemClock(), context
        self.authority = PostgresToolAuthority(
            connect,
            can_manage=can_manage,
            publication_fence=ObjectPublicationFence(),
        )
        self.host_authority, self.references = authority, references
        self.reference_authorized, self.authorize_binding = reference_authorized, authorize_binding
        self.profiles, self.probes, self.modules = profiles or {}, probes, modules
        self.gap_recipe = gap_recipe
        self.new_work_limits: tuple[int, int] | None = None
        self.staff_cases: StaffCaseService | None = None
        self.workflow_authoring_policy = workflow_authoring_policy
        self.workflow_authoring_model = workflow_authoring_model
        self.workflow_qualify = workflow_qualify
        self.knowledge_scopes = dict(knowledge_scopes or {})
        self.staff_questions = staff_questions
        self.staff_workflow_presets = dict(staff_workflow_presets or {})
        self.workflow_evidence_readers = workflow_evidence_readers
        self.workflow_workspace_readers = workflow_workspace_readers
        self.workflow_workspace_owner = workflow_workspace_owner
        self.staff_presets: StaffPresetRuntime | None = None
        self.staff_question_intake: StaffQuestionIntake | None = None
        self.reply_poll_seconds = reply_poll_seconds
        self.deferred_jobs = deferred_jobs
        self.goal_completion_scope = goal_completion_scope
        self.goal_completion: GoalWorkService | None = None
        self.deferred_intake: DeferredJobIntake | None = None
        self.reply_intake: WorkReplyIntake | None = None
        self.pursuit_gate, self.pursuit_provider_free = pursuit_gate, pursuit_provider_free
        self.pursuit_restart_authorizer = pursuit_restart_authorizer
        if (
            verification_recovery_seconds is not None
            and not 1 <= verification_recovery_seconds <= 300
        ):
            raise ValueError("Verification recovery requires a window of at most five minutes")
        self.verification_recovery_seconds = verification_recovery_seconds
        self.goal_completion_approvals = dict(goal_completion_approvals or {})
        if any(label.tenant_id != tenant_id for label in self.knowledge_scopes.values()):
            raise ValueError("Company knowledge scopes must belong to the installation tenant")
        self.evidence: EvidenceLedger | None = None
        self.improvement: ImprovementService | None = None
        self._uploads: dict[tuple[str, str, str], bytes] = {}
        self._upload_lock = threading.RLock()
        self.artifacts = WorkArtifactService(
            workspaces,
            authorize=self._can_read_workspace,
            authorize_evidence=self._artifact_evidence,
            authorize_occurrence=self._artifact_occurrence,
        )
        self.dispatcher = ToolDispatcher(
            connections=lambda key: self.authority.connection(tenant_id, key),
            grants=self.authority.grant,
            effects=PostgresActionExecutor(connect),
            clock=self.clock,
            disconnected_since=self.authority.disconnected_since,
        )

    def workflow_resource_references(
        self, p: PrincipalContext, tools: tuple[ToolDescription, ...]
    ) -> tuple[WorkflowResourceReference, ...]:
        from fyralis.providers import WorkflowResourceReference

        allowed = {
            (tool.connection_id, resource) for tool in tools for resource in tool.resource_ids
        }
        if p.tenant_id != self.tenant_id or not allowed:
            return ()
        candidates = self.references.candidates(p)
        if len(candidates) > 256:
            raise ValueError("Native reference discovery must narrow its candidate population")
        offers: dict[tuple[str, str, str], WorkflowResourceReference] = {}
        for candidate in candidates:
            ref = candidate.reference
            if (
                (ref.connection_id, ref.native_id) in allowed
                and can_read(ref.access, p)
                and self.references.current(p, ref)
                and self.reference_authorized(p, ref)
            ):
                key = (ref.connection_id, ref.native_kind, ref.native_id)
                offers.setdefault(
                    key,
                    WorkflowResourceReference(
                        connection_id=ref.connection_id,
                        reference_kind=ref.native_kind,
                        native_id=ref.native_id,
                        name=candidate.aliases[0],
                    ),
                )
        return tuple(offers[key] for key in sorted(offers))

    def _can_read_workspace(self, p: PrincipalContext, resource: str) -> bool:
        if p.tenant_id != self.tenant_id:
            return False
        for binding in self.bindings:
            if binding.effect == "read" and any(
                resource in item.resource_ids
                for item in self.dispatcher.discover(p, refs=frozenset({binding.ref}))
            ):
                return True
        return False

    def authorize_artifact_read(
        self, p: PrincipalContext, resource: str, operation: Literal["index", "preview"]
    ) -> bool:
        return resource in self.artifact_read_resources(p, operation)

    def artifact_read_resources(
        self, p: PrincipalContext, operation: Literal["index", "preview"]
    ) -> frozenset[str]:
        if p.tenant_id != self.tenant_id:
            return frozenset()
        ref = ToolRef(tool_id="artifact." + operation, version=1)
        return frozenset(
            resource
            for item in self.dispatcher.discover(p, refs=frozenset({ref}))
            for resource in item.resource_ids
        )

    @staticmethod
    def artifact_source(resource: str) -> SourceInstanceId:
        return SourceInstanceId(
            "fyralis:workspace:" + hashlib.sha256(resource.encode()).hexdigest()[:32]
        )

    def cited_original(
        self,
        principal: PrincipalContext,
        evidence_id: EvidenceId,
    ) -> tuple[Evidence, ArtifactRef]:
        """Resolve a native import citation under the viewer's whole-file preview grant."""
        from fyralis.app.staff_cases import accepted_staff_case_source

        if self.evidence is None:
            raise PermissionError("The cited original is unavailable.")
        record = self.evidence.get(principal.tenant_id, evidence_id, principal)
        if record is None or record.candidate.author_locator != "fyralis:artifact-custody:v1":
            raise PermissionError("The cited original is unavailable.")
        try:
            original = ArtifactRef.model_validate_json(
                canonical_json(json.loads(record.candidate.content)["artifact"]),
            )
        except (KeyError, TypeError, ValueError) as error:
            raise PermissionError("The cited original is unavailable.") from error
        key = (original.resource_id, original.artifact_id)
        if (
            record.candidate.source_instance_id != self.artifact_source(original.resource_id)
            or (self.import_targets is not None and key not in self.import_targets)
            or not self.authorize_artifact_read(principal, original.resource_id, "preview")
        ):
            raise PermissionError("The cited original is unavailable.")
        try:
            ref = self.artifacts.reference(principal, *key, original.logical_revision)
            accepted = accepted_staff_case_source(self, principal, ref)
        except (LookupError, OSError, ValueError) as error:
            raise PermissionError("The cited original is unavailable.") from error
        if (
            accepted.evidence_id != str(evidence_id)
            or accepted.payload_digest != record.stable_payload_digest
            or self.artifacts._base(accepted) != original
            or not self.authorize_artifact_read(principal, original.resource_id, "preview")
        ):
            raise PermissionError("The cited original is unavailable.")
        return record, accepted

    def _artifact_evidence(self, p: PrincipalContext, ref: ArtifactRef) -> bool:
        if self.evidence is None or ref.evidence_id is None:
            return False
        item = self.evidence.get(p.tenant_id, EvidenceId(ref.evidence_id), p)
        if item is None or item.stable_payload_digest != ref.payload_digest:
            return False
        try:
            saved = ArtifactRef.model_validate(json.loads(item.candidate.content)["artifact"])
            return saved == ref.model_copy(update={"evidence_id": None, "payload_digest": None})
        except (KeyError, ValueError, TypeError):
            return False

    def _artifact_occurrence(self, p: PrincipalContext, ref: ArtifactRef) -> bool:
        """Reauthorize a captured occurrence independently of caller annotations."""
        if self.evidence is None or p.tenant_id != self.tenant_id:
            return False
        with self.connect() as conn:
            saved = conn.execute(
                "SELECT evidence_id FROM evidence.items WHERE tenant_id=%s "
                "AND source_instance_id=%s AND source_item_key=%s AND revision_key=%s",
                (
                    str(p.tenant_id),
                    str(self.artifact_source(ref.resource_id)),
                    ref.artifact_id,
                    f"{ref.logical_revision}:{ref.sha256}",
                ),
            ).fetchone()
        if saved is None:
            return True  # An uncaptured draft remains under workspace/source custody.
        item = self.evidence.get(p.tenant_id, EvidenceId(saved[0]), p)
        if item is None:
            return False
        try:
            captured = ArtifactRef.model_validate(json.loads(item.candidate.content)["artifact"])
            return captured == ref
        except (KeyError, ValueError, TypeError):
            return False

    def capture(
        self, p: PrincipalContext, ref: ArtifactRef, *, native_command: str | None = None
    ) -> ArtifactRef:
        """Server reads exact bytes before attributing a compact native source occurrence."""
        if self.evidence is None:
            raise RuntimeError("Company work has not been composed")
        self.artifacts.read(p, ref)
        base = ref.model_copy(update={"evidence_id": None, "payload_digest": None})
        source = self.artifact_source(ref.resource_id)
        with self.connect() as conn:
            saved = conn.execute(
                "SELECT evidence_id FROM evidence.items WHERE tenant_id=%s "
                "AND source_instance_id=%s "
                "AND source_item_key=%s AND revision_key=%s",
                (
                    str(p.tenant_id),
                    str(source),
                    ref.artifact_id,
                    f"{ref.logical_revision}:{ref.sha256}",
                ),
            ).fetchone()
        if saved is not None:
            prior = self.evidence.get(p.tenant_id, EvidenceId(saved[0]), p)
            if prior is None:
                raise PermissionError("The artifact's original native evidence is inaccessible")
            return base.model_copy(
                update={
                    "evidence_id": str(prior.evidence_id),
                    "payload_digest": prior.stable_payload_digest,
                }
            )
        self.evidence.register_source(
            SourceDescriptor(
                tenant_id=p.tenant_id,
                source_instance_id=source,
                descriptor_version=1,
                source_type="local_artifact",
                semantic_role="Exact company workspace artifact occurrence",
                authority_notes="Native byte readback proves custody, not business correctness",
                freshness_notes="Logical revision and current workspace head must both match",
                revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            )
        )
        item = self.evidence.append(
            EvidenceCandidate(
                tenant_id=p.tenant_id,
                source_instance_id=source,
                source_item_key=ref.artifact_id,
                revision_key=f"{ref.logical_revision}:{ref.sha256}",
                revision_order=ref.logical_revision,
                kind=EvidenceKind.DOCUMENT,
                content=canonical_json(
                    {
                        "artifact": base.model_dump(mode="json"),
                        **(
                            {
                                "native_command": native_command,
                                "native_principal": str(p.principal_id),
                            }
                            if native_command
                            else {}
                        ),
                    }
                ),
                source_locator=f"workspace-artifact:{ref.resource_id}:{ref.artifact_id}:{ref.logical_revision}",
                author_locator="fyralis:artifact-custody:v1",
                access=self.artifacts.label(p, ref.resource_id),
            ),
            "artifact:"
            + hashlib.sha256(canonical_json(base.model_dump(mode="json")).encode()).hexdigest(),
        ).evidence
        return base.model_copy(
            update={
                "evidence_id": str(item.evidence_id),
                "payload_digest": item.stable_payload_digest,
            }
        )

    def _source_current(self, p: PrincipalContext, item: Evidence) -> bool:
        if item.candidate.source_instance_id not in {
            self.artifact_source(resource) for resource in self.artifacts.workspaces
        }:
            return True
        try:
            ref = ArtifactRef.model_validate(json.loads(item.candidate.content)["artifact"])
            if not self.artifacts.is_current(p, ref):
                return False
            command = json.loads(item.candidate.content).get("native_command")
            if command is not None:
                return self._shared_output_current(p, item, command, ref)
            return True
        except (PermissionError, ValueError, KeyError, ToolRejected, OSError):
            return False

    def _condition_source_current(self, p: PrincipalContext, item: Evidence) -> bool:
        # An independent checker needs the current report bytes even when its old
        # computation used a superseded input. That mismatch is the checker's finding,
        # not missing observation. Execution/currentness readers still use the full
        # original action and dependency checks above.
        if item.candidate.source_instance_id not in {
            self.artifact_source(resource) for resource in self.artifacts.workspaces
        }:
            return self._source_current(p, item)
        try:
            ref = ArtifactRef.model_validate(json.loads(item.candidate.content)["artifact"])
            return self.artifacts.snapshot_is_current(p, ref)
        except (PermissionError, ValueError, KeyError, ToolRejected, OSError):
            return False

    def _shared_output_current(
        self, p: PrincipalContext, item: Evidence, command: str, ref: ArtifactRef
    ) -> bool:
        origin = json.loads(item.candidate.content).get("native_principal", str(p.principal_id))
        with self.connect() as conn:
            row = conn.execute(
                "SELECT intent_json,output_json,authority_json,updated_at "
                "FROM tool_execution.actions "
                "WHERE tenant_id=%s AND principal_id=%s AND command_id=%s AND status='confirmed'",
                (str(p.tenant_id), origin, command),
            ).fetchone()
        if row is None:
            return False
        intent, data, authority = json.loads(row[0]), row[1], json.loads(row[2])
        output = json.loads(data)

        def base(value: object) -> ArtifactRef:
            return ArtifactRef.model_validate(value).model_copy(
                update={"evidence_id": None, "payload_digest": None}
            )

        if not any(
            base(value) == base(ref.model_dump(mode="json"))
            for value in output.get("artifacts", ())
        ):
            return False
        invocation = ToolInvocation(
            command_id=command,
            tool=ToolRef.model_validate(intent["tool"]),
            arguments_json=canonical_json(intent["arguments"]),
        )
        resources = tuple(
            ToolResource.model_validate_json(canonical_json(value))
            for value in authority["resources"]
        )
        if invocation.tool == ToolRef(tool_id="artifact.upload", version=1):
            # The immutable receipt proves who imported these bytes. The current
            # employee needs permission to read the original used in this Work.
            if (
                not self.authorize_artifact_read(p, ref.resource_id, "preview")
                or len(resources) != 1
                or resources[0].connection_id != self.connection_id
                or resources[0].resource_id != ref.resource_id
                or resources[0].role != "destination"
                or not can_read(resources[0].label, p)
            ):
                return False
            upload = UploadIntent.model_validate_json(invocation.arguments_json)
            if (
                upload.resource_id != ref.resource_id
                or upload.artifact_id != ref.artifact_id
                or upload.sha256 != ref.sha256
                or upload.byte_count != ref.byte_count
                or upload.media_type != ref.media_type
                or not self.artifacts.is_current(p, ref)
                or self.artifacts.manifest(p, ref).sources
            ):
                return False
            self.artifacts.read(p, ref)
            return True
        result = ToolResult(
            command_id=command,
            tool=invocation.tool,
            status="completed",
            observed_at=row[3],
            access=AccessLabel(
                tenant_id=p.tenant_id,
                required_compartments=frozenset().union(
                    *(resource.label.required_compartments for resource in resources)
                ),
            ),
            resources=resources,
            data_json=data,
        )
        # The creating principal selects the immutable receipt; the CURRENT VIEWER
        # must independently pass every native tool/resource/output authorization.
        return self.dispatcher.result_is_current(p, invocation, result)

    def _upload_binding(self) -> ToolBinding:
        def resolve(ctx: ToolContext, value: Contract) -> tuple[ToolResource, ...]:
            args = cast(UploadIntent, value)
            return (
                ToolResource(
                    connection_id=self.connection_id,
                    resource_id=args.resource_id,
                    role="destination",
                    label=self.artifacts.label(ctx.principal, args.resource_id),
                ),
            )

        def invoke(ctx: ToolContext, value: Contract) -> Contract:
            args = cast(UploadIntent, value)
            raw = self._uploads.get(
                (str(ctx.principal.tenant_id), str(ctx.principal.principal_id), ctx.command_id)
            )
            if raw is None or len(raw) != args.byte_count or digest(raw) != args.sha256:
                raise ToolRejected(
                    "upload_missing", "Select the file again under a new upload command."
                )
            ctx.check_dispatch()
            ref = self.artifacts.put(
                ctx.principal,
                ctx.command_id,
                args.resource_id,
                args.artifact_id,
                raw,
                args.media_type,
                expected_revision=args.expected_revision,
            )
            ctx.acknowledge(ref.model_dump_json())
            return ArtifactOutput(artifacts=(ref,))

        def saved(ctx: ToolContext, value: Contract) -> Contract | None:
            value = cast(UploadIntent, value)
            ref = self.artifacts.receipt(ctx.principal, value.resource_id, ctx.command_id)
            if ref is None:
                return None
            if (
                ref.sha256 != value.sha256
                or ref.byte_count != value.byte_count
                or ref.artifact_id != value.artifact_id
            ):
                raise PermissionError("Upload readback differs from its native intent")
            return ArtifactOutput(artifacts=(ref,))

        return ToolBinding(
            ToolRef(tool_id="artifact.upload", version=1),
            "Import a selected local file",
            "write",
            self.connection_id,
            UploadIntent,
            ArtifactOutput,
            resolve,
            invoke,
            confirmed_readback(saved),
            lambda c, a, o: all(
                bool(self.artifacts.read(c.principal, r)) or r.byte_count == 0
                for r in cast(ArtifactOutput, o).artifacts
            ),
            lambda c, a, o: all(
                self.artifacts.is_current(c.principal, r) for r in cast(ArtifactOutput, o).artifacts
            ),
        )

    def upload(self, p: PrincipalContext, args: UploadRequest, raw: bytes) -> ArtifactRef:
        if (
            self.import_targets is not None
            and (args.resource_id, args.artifact_id) not in self.import_targets
        ):
            raise PermissionError("This file is outside the approved import destinations")
        intent = UploadIntent(
            resource_id=args.resource_id,
            artifact_id=args.artifact_id,
            sha256=digest(raw),
            byte_count=len(raw),
            media_type=args.media_type,
            expected_revision=args.expected_revision,
        )
        key = (str(p.tenant_id), str(p.principal_id), args.command_id)
        with self._upload_lock:
            self._uploads[key] = raw
            try:
                result = self.dispatcher.invoke(
                    p,
                    ToolInvocation(
                        command_id=args.command_id,
                        tool=ToolRef(tool_id="artifact.upload", version=1),
                        arguments_json=intent.model_dump_json(),
                    ),
                )
            finally:
                self._uploads.pop(key, None)
        if result.status != "completed":
            raise (
                ToolRejected(result.feedback.code, result.feedback.message)
                if result.feedback
                else PermissionError("Upload is unconfirmed")
            )
        assert result.data_json is not None
        return ArtifactOutput.model_validate_json(result.data_json).artifacts[0]

    def work_factory(
        self, evidence: EvidenceLedger, capabilities: PostgresCapabilityStore
    ) -> tuple[WorkService, CapabilityExecutionService]:
        from fyralis.connectors import (
            artifact_bindings,
            document_handoff_bindings,
        )

        self.evidence = evidence
        qualification = ArtifactQualificationService(
            self.connect,
            artifacts=self.artifacts,
            profiles=self.profiles,
            authorize=lambda p, r, a: self._can_read_workspace(p, r),
            decode_table=read_table,
        )
        self.bindings = (
            self._upload_binding(),
            *artifact_bindings(
                self.connection_id,
                self.artifacts,
                {key: value[0] for key, value in self.artifacts.workspaces.items()},
            ),
            *local_format_bindings(self.connection_id, self.artifacts),
            *document_handoff_bindings(
                self.connection_id,
                self.artifacts,
                read_work=lambda p, key: self.work.read_source_custody(p, key),
            ),
            *qualification_bindings(self.connection_id, qualification),
        )
        if self.staff_questions is not None:
            from fyralis.app.staff_question_work import staff_question_bindings

            self.bindings += staff_question_bindings(self.connection_id, self.staff_questions)
        self.bindings = tuple(self._capture_outputs(binding) for binding in self.bindings)
        for binding in self.bindings:
            self.dispatcher.register(binding)
        for module in self.modules:
            additions = tuple(
                self._capture_outputs(binding)
                for binding in module(self.connection_id, self.artifacts)
            )
            for binding in additions:
                self.dispatcher.register(binding)
            self.bindings = (*self.bindings, *additions)
        self.observer = ConditionEvidenceObserver(
            evidence, source_current=self._condition_source_current, probes=self.probes
        )
        self.work = WorkService(
            PostgresWorkStore(self.connect),
            WorkRunner(self.dispatcher, self.model, clock=self.clock),
            authorize=lambda p, r: False,
            authorize_input=self.observer.authorize_input,
            input_is_current=self.observer.input_is_current,
            saved_reads_only=self.saved_reads_only,
        )
        self.execution = CapabilityExecutionService(
            self.connect,
            capabilities=capabilities,
            work=self.work,
            tools=self.dispatcher,
            authorize=self.authorize_binding,
            read_demonstration=self._read_demonstration,
            demonstration_basis=lambda p, e: self._demonstrations().basis(p, e),
            authorize_demonstration_basis=lambda p, b: self._demonstrations().authorize_basis(p, b),
            demonstration_basis_is_current=lambda p, b: self._demonstrations().basis_is_current(
                p, b
            ),
        )
        self.preparation = CompanyWorkPreparation(
            self.connect,
            new_work_limits=self.new_work_limits,
            execution=self.execution,
            authority=self.host_authority,
            references=self.references,
            reference_authorized=self.reference_authorized,
            gap_recipe=self.gap_recipe,
        )
        self.preparation.install()

        self.deferred_intake = (
            DeferredJobIntake(self, self.deferred_jobs) if self.deferred_jobs else None
        )
        if self.deferred_intake is not None:
            self.work.runner.is_deferred_wait = self.deferred_intake.is_deferred_wait
            self.work.runner.settle_deferred_status = self.deferred_intake.settle_direct_status
        self.reply_intake = None
        if self.reply_poll_seconds is not None:
            from fyralis.app.work_replies import WorkReplyIntake

            self.reply_intake = WorkReplyIntake(self, interval_seconds=self.reply_poll_seconds)
            intake = self.reply_intake
            self.work.runner.resolve_external_wait = intake.resolve_wait
            previous_input, previous_current = self.work.authorize_input, self.work.input_is_current
            self.work.authorize_input = lambda p, i: (
                intake.authorize_input(p, i)
                if i.key.startswith("provider-reply:")
                else previous_input(p, i)
            )
            self.work.input_is_current = lambda p, i: (
                intake.authorize_input(p, i)
                if i.key.startswith("provider-reply:")
                else previous_current(p, i)
            )
        if self.staff_questions is not None:
            from fyralis.app.staff_question_work import INPUT_PREFIX, StaffQuestionIntake

            staff = self.staff_question_intake = StaffQuestionIntake(self, self.staff_questions)
            settle_deferred = self.work.runner.settle_deferred_status
            self.work.runner.settle_deferred_status = lambda f, r: staff.settle_send(
                settle_deferred(f, r), r
            )
            authorize, current = self.work.authorize_input, self.work.input_is_current
            self.work.authorize_input = lambda p, i: (
                staff.authorize_input(p, i) if i.key.startswith(INPUT_PREFIX) else authorize(p, i)
            )
            self.work.input_is_current = lambda p, i: (
                staff.authorize_input(p, i) if i.key.startswith(INPUT_PREFIX) else current(p, i)
            )
        return self.work, self.execution

    def _capture_outputs(self, binding: ToolBinding) -> ToolBinding:
        if not issubclass(binding.output_type, ArtifactOutput):
            return binding

        def captured(ctx: ToolContext, value: Contract) -> Contract:
            result = cast(ArtifactOutput, binding.invoke(ctx, value))
            return result.model_copy(
                update={
                    "artifacts": tuple(
                        self.capture(
                            ctx.principal,
                            r,
                            native_command=ctx.command_id if binding.effect == "write" else None,
                        )
                        for r in result.artifacts
                    )
                }
            )

        def reconciled(ctx: ToolContext, value: Contract) -> Reconciliation:
            result = binding.reconcile(ctx, value) if binding.reconcile else UnknownReadback()
            if not isinstance(result, ConfirmedReadback):
                return result
            output = cast(ArtifactOutput, result.output)
            return ConfirmedReadback(
                output.model_copy(
                    update={
                        "artifacts": tuple(
                            self.capture(
                                ctx.principal,
                                r,
                                native_command=ctx.command_id
                                if binding.effect == "write"
                                else None,
                            )
                            for r in output.artifacts
                        )
                    }
                )
            )

        return replace(
            binding, invoke=captured, reconcile=reconciled if binding.reconcile else None
        )

    def _read_demonstration(self, p: PrincipalContext, evidence_id: EvidenceId) -> None:
        self._demonstrations().read(p, evidence_id)

    def _demonstrations(self) -> DemonstrationService:
        if self.runtime is None or self.runtime.demonstrations is None:
            raise PermissionError("Native demonstration readers are not installed")
        return self.runtime.demonstrations

    def connect(self) -> Connection[Any]:
        if self.runtime is not None and self.runtime.database_scope.in_publication:
            return self.runtime.database_scope.connect()
        return self._connect()

    def bind(self, runtime: RuntimeApplication) -> RuntimeApplication:
        self.runtime = runtime
        if self.knowledge_scopes:
            from fyralis.app.knowledge_tools import knowledge_bindings

            knowledge = knowledge_bindings(
                runtime.retrieval,
                runtime.evidence,
                runtime.memory,
                connection_id=self.connection_id,
                scopes=self.knowledge_scopes,
                read_work=self.work.read_source_custody,
            )
            for binding in knowledge:
                self.dispatcher.register(binding)
            self.bindings = (*self.bindings, *knowledge)
        self.preparation.install_origins(runtime.goal_next, runtime.capability_request_work)
        self.goal_completion = None
        if self.goal_completion_scope is not None:
            from fyralis.app.goal_work import GoalWorkService

            self.goal_completion = GoalWorkService(self, runtime, self.goal_completion_scope)
            self.goal_completion.install()
        if runtime.demonstrations is not None:
            runtime.demonstrations.read_artifact = self.artifacts.read
            runtime.demonstrations.capture_artifact = self._capture_evidence
            runtime.demonstrations.read_action = self.read_action
        workflow_authoring = None
        if self.workflow_authoring_policy is not None:
            if self.workflow_authoring_model is None:
                raise ValueError(
                    "An explicit workflow proposer is required by the authoring policy"
                )
            from fyralis.app.workflow_authoring import WorkflowAuthoringService

            workflow_authoring = WorkflowAuthoringService(
                self,
                runtime,
                policy=self.workflow_authoring_policy,
                model=self.workflow_authoring_model,
                qualify=self.workflow_qualify,
            )
            from fyralis.app.staff_cases import StaffCaseService

            if RECORDS_CHECK in workflow_authoring.policy.tools and not self.saved_reads_only:
                self.staff_cases = StaffCaseService(self, workflow_authoring)
                if self.staff_workflow_presets:
                    from fyralis.app.jagadamba_staff_runner import staff_workflow_decision
                    from fyralis.app.staff_cases import STAFF_PRESET_PREFIX
                    from fyralis.app.staff_preset_runtime import StaffPresetRuntime

                    presets = self.staff_presets = StaffPresetRuntime(
                        self, self.staff_cases, self.staff_workflow_presets
                    )
                    self.staff_cases.presets = presets
                    if "collections" in self.staff_workflow_presets:
                        from functools import partial

                        from fyralis.app.staff_collections_evidence import StaffCollectionsEvidence
                        from fyralis.app.staff_collections_learning import (
                            already_asked_by_collections,
                        )

                        self.staff_cases.collection_evidence = StaffCollectionsEvidence(
                            self.staff_cases, runtime.objects
                        )
                        runtime.human_inquiries.existing_staff_question = partial(
                            already_asked_by_collections, self.staff_cases.collection_evidence
                        )
                    if self.staff_workflow_presets.keys() - {"collections"}:
                        from fyralis.app.staff_workflow_evidence import StaffWorkflowEvidence

                        self.staff_cases.workflow_evidence = StaffWorkflowEvidence(
                            self.staff_cases, runtime.objects
                        )
                    self.preparation.staff_case_recipe = self.staff_cases.preset_recipe
                    self.preparation.staff_case_authority = self.staff_cases.preset_authority

                    def next_staff_workflow(
                        _principal: PrincipalContext, frame: WorkFrame
                    ) -> WorkDecision | None:
                        request = frame.request
                        capability_id = request.capability_id
                        if capability_id is None or not capability_id.startswith(
                            STAFF_PRESET_PREFIX
                        ):
                            return None
                        pin = presets.pin(capability_id)
                        if (
                            request.preparation_version != 1
                            or request.admission_id is None
                            or request.capability_version != pin.capability_version
                            or request.execution_binding_version != pin.binding_version
                        ):
                            raise PermissionError("Work lacks its built-in workflow admission.")
                        return staff_workflow_decision(frame)

                    self.work.runner.issued_decision = next_staff_workflow
                previous_write_guard = self.work.validate_fresh_write

                def check_subscribed_case(
                    p: PrincipalContext, work: WorkFrame, invocation: ToolInvocation
                ) -> None:
                    previous_write_guard(p, work, invocation)
                    cast("StaffCaseService", self.staff_cases).validate_write(p, work, invocation)

                self.work.validate_fresh_write = check_subscribed_case
        return replace(runtime, work_installation=self, workflow_authoring=workflow_authoring)

    def _capture_evidence(self, p: PrincipalContext, ref: ArtifactRef, raw: bytes) -> Evidence:
        if raw != self.artifacts.read(p, ref) or self.evidence is None:
            raise PermissionError("Teaching artifact changed during capture")
        saved = self.capture(p, ref)
        assert saved.evidence_id is not None
        item = self.evidence.get(p.tenant_id, EvidenceId(saved.evidence_id), p)
        if item is None:
            raise PermissionError("Artifact evidence is unavailable")
        return item

    def grant_local_tools(
        self,
        issuer: PrincipalContext,
        principals: tuple[PrincipalContext, ...],
        *,
        valid_until: datetime,
    ) -> None:
        connection = ToolConnection(
            connection_id=self.connection_id,
            tenant_id=self.tenant_id,
            provider="local_workspace",
            actor_id=str(issuer.principal_id),
            generation=1,
        )
        self.authority.put_connection(issuer, connection)
        for p in principals:
            if p.tenant_id != self.tenant_id:
                raise PermissionError("Company tool grants cannot cross tenants")
            for binding in self.bindings:
                if binding.connection_id != self.connection_id:
                    continue
                old = self.authority.grant(p, binding.ref)
                grant = ToolGrant(
                    grant_id="local:"
                    + hashlib.sha256(
                        canonical_json([str(p.principal_id), binding.ref.model_dump()]).encode()
                    ).hexdigest(),
                    issuer_id=str(issuer.principal_id),
                    tenant_id=p.tenant_id,
                    principal_id=p.principal_id,
                    tool=binding.ref,
                    connection_id=self.connection_id,
                    connection_generation=1,
                    effect=binding.effect,
                    resource_ids=frozenset(self.artifacts.workspaces),
                    valid_until=valid_until,
                )
                self.authority.put_grant(issuer, grant, expected=old)

    def _action_invocation(self, p: PrincipalContext, command: str) -> ToolInvocation:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT intent_json,output_json FROM tool_execution.actions "
                "WHERE tenant_id=%s AND principal_id=%s AND command_id=%s AND status='confirmed'",
                (str(p.tenant_id), str(p.principal_id), command),
            ).fetchone()
        if row is None:
            raise PermissionError("The selected action is not a confirmed native command")
        intent = json.loads(row[0])
        invocation = ToolInvocation(
            command_id=command,
            tool=ToolRef.model_validate(intent["tool"]),
            arguments_json=canonical_json(intent["arguments"]),
        )
        return invocation

    def read_action(self, p: PrincipalContext, command: str) -> ToolResult:
        try:
            invocation = self._action_invocation(p, command)
        except PermissionError:
            return self._read_work_result(p, command)
        result = self.dispatcher.invoke(p, invocation, reconcile=True)
        if result.status != "completed":
            raise PermissionError("The selected action cannot currently be disclosed")
        return result

    def _read_work_result(self, p: PrincipalContext, command: str) -> ToolResult:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT work_id FROM tool_execution.work WHERE tenant_id=%s AND principal_id=%s "
                "AND frame_json::jsonb->'results' @> %s::jsonb LIMIT 2",
                (
                    str(p.tenant_id),
                    str(p.principal_id),
                    canonical_json([{"command_id": command, "status": "completed"}]),
                ),
            ).fetchall()
        if len(rows) != 1:
            raise PermissionError("The command has no unique confirmed native work receipt")
        frame = self.work.read_saved(p, rows[0][0])
        invocation = next((i for i in frame.invocations if i.command_id == command), None)
        result = next(
            (r for r in frame.results if r.command_id == command and r.status == "completed"), None
        )
        if invocation is None or result is None:
            raise PermissionError("The command's native invocation/output is unavailable")
        self.dispatcher.reauthorize(
            p, invocation, result=result, resource_ids=frame.request.resource_ids
        )
        return result

    def observe(self, p: PrincipalContext, work_id: str) -> WorkFrame:
        frame = self.work.store.read(p, work_id)
        if not isinstance(frame.request.maintenance, MaintainedCondition):
            return frame
        previous = (
            frame.outcome.observations if isinstance(frame.outcome, ConditionAssessment) else ()
        )
        probes = tuple(
            probe
            for probe in self.probes
            if probe.subject_id in frame.request.maintenance.subject_ids
            and any(
                check.key == probe.check_key and check.tool == probe.checker
                for check in frame.request.checks
            )
        )
        observations = tuple(
            self.observer.read(
                p,
                probe,
                next(
                    (
                        old
                        for old in previous
                        if old.subject_id == probe.subject_id and old.check_key == probe.check_key
                    ),
                    None,
                ),
            )
            for probe in probes
        )
        if observations == previous:
            return self.work.read(p, work_id)
        command_id = (
            "conditions:"
            + hashlib.sha256(
                canonical_json([o.model_dump(mode="json") for o in observations]).encode()
            ).hexdigest()
        )
        return self.work.observe(
            p,
            work_id,
            command_id=command_id,
            expected_version=frame.version,
            observations=observations,
            authorize_observation=lambda actor, observation: (
                self.observer.authorize_observation(actor, observation)
                and all(self.observer.receipt_is_current(actor, r) for r in observation.sources)
            ),
            inputs=tuple(
                item
                for observation in observations
                if (item := self.observer.work_input(observation)) is not None
            ),
        )

    def read_improvement(self, p: PrincipalContext, identifier: str) -> ImprovementResult:
        if self.improvement is None:
            raise ValueError("A native evaluation manifest has not been installed")
        return self.improvement.read(p, identifier)

    def worker(
        self, *, principal: Callable[[TenantId, PrincipalId], PrincipalContext | None]
    ) -> WorkWorker:
        from fyralis.execution import WorkPoll

        poll = WorkPoll(self.connect)
        maintained = "frame_json::jsonb#>>'{request,maintenance,format_version}'='2'"
        approval = "frame_json::jsonb#>>'{wait,native_decision_id}' IS NOT NULL"
        reply = "frame_json::jsonb#>>'{wait,reason}'='external_event'"
        deferred = "frame_json::jsonb ? 'deferred_waits'"
        terms = [maintained]
        if self.goal_completion is not None:
            terms.append(approval)
        if self.deferred_intake is not None:
            terms.extend((reply, deferred, self.deferred_intake.saved_pending_predicate()))
        elif self.reply_intake is not None or self.staff_question_intake is not None:
            terms.append(reply)
        predicate = "(" + " OR ".join(terms) + ")"
        checked: dict[tuple[datetime, str, str, str], tuple[PrincipalContext, bool]] = {}

        def check_condition(p: PrincipalContext, row: tuple[datetime, str, str, str]) -> bool:
            saved = checked.get(row)
            if saved is not None and saved[0] == p:
                return saved[1]
            _, tenant, actor, work_id = row
            ready = True
            try:
                observed = self.observe(p, work_id)
                if self.goal_completion is not None:
                    self.goal_completion.poll(p, work_id)
                deferred = self.deferred_intake is not None and self.deferred_intake.poll(
                    p, work_id
                )
                staff_wait = (
                    not deferred
                    and self.staff_question_intake is not None
                    and observed.wait is not None
                    and observed.wait.reason == "external_event"
                    and self.staff_question_intake.poll(p, work_id)
                )
                if self.reply_intake is not None and not deferred and not staff_wait:
                    self.reply_intake.poll(p, work_id)
            except (PermissionError, KeyError, WorkConflict):
                # Dispatch retains its existing native handling of these outcomes.
                pass
            except Exception:
                ready = False
                logging.getLogger(__name__).exception(
                    "Work condition poll failed for tenant %s, actor %s, assignment %s",
                    tenant,
                    actor,
                    work_id,
                )
            checked[row] = (p, ready)
            return ready

        def poll_conditions(limit: int) -> None:
            if self.staff_cases is not None:
                self.staff_cases.poll_operators(principal, limit=limit)
            checked.clear()
            rows = poll.page(
                "frame_json::jsonb->>'status' IN ('queued','running','waiting') AND " + predicate,
                (),
                limit,
            )
            for updated, tenant, actor, work_id in rows:
                try:
                    p = principal(TenantId(tenant), PrincipalId(actor))
                except Exception:
                    logging.getLogger(__name__).exception(
                        "Work condition principal lookup failed for %s/%s/%s",
                        tenant,
                        actor,
                        work_id,
                    )
                    continue
                if p is not None:
                    check_condition(p, (updated, tenant, actor, work_id))
            if self.goal_completion is not None:
                self.goal_completion.maintain_pursuits(principal, limit=limit)

        return WorkWorker(
            self.work,
            principal=principal,
            before_poll=poll_conditions,
            condition_predicate=predicate,
            check_condition=check_condition,
        )
