"""Reviewed local installation policy; company procedures remain native bindings."""

from __future__ import annotations

import hashlib
import logging
import threading
import time
from collections.abc import Callable
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, Literal

from pydantic import Field, model_validator

from fyralis.app import CompanyWorkInstallation, GoalHostPolicy, RuntimeApplication
from fyralis.app.generated_tools import (
    IntegerQualificationProfile,
    IntegerToolInstallation,
    installed_integer_binding,
    integer_qualification_bindings,
)
from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.app.maintained_reports import MaintainedReconciliation, reconciliation_probe
from fyralis.app.operational_accounts import OperationalAccount, operational_bindings
from fyralis.app.staff_preset_runtime import StaffPresetInputs
from fyralis.app.staff_questions import staff_channel_resource
from fyralis.app.workflow_authoring import WorkflowAuthoringPolicy
from fyralis.app.workflow_qualification import (
    WorkflowQualificationSource,
    workflow_qualification_reader,
)
from fyralis.execution import (
    CapabilityBindingRef,
    CompanyReferenceCandidate,
    GroundedReference,
    NativeSlotResolver,
    PreparationAuthority,
    PreparationRecipe,
    WorkModel,
)
from fyralis.foundation import (
    AccessLabel,
    Clock,
    Contract,
    EvidenceId,
    ObjectId,
    PrincipalContext,
    SourceInstanceId,
    SystemClock,
)
from fyralis.objects import BindEvidenceRequest, Mention, ObjectKind
from fyralis.semantic_loop import CapabilityReference
from fyralis.tools import ToolBinding, ToolContext, ToolRef

if TYPE_CHECKING:
    from fyralis.app.staff_questions import StaffQuestions
    from fyralis.app.whatsapp_intake_review import (
        WhatsAppIntakeReviewApi,
        WhatsAppTextReportProfile,
    )

Key = Annotated[str, Field(min_length=1, max_length=200)]


class LocalWorkspace(Contract):
    resource_id: Key
    root: Annotated[str, Field(min_length=1, max_length=4096)]
    required_compartments: frozenset[str] = frozenset()
    repository_root: Annotated[str, Field(min_length=1, max_length=4096)] | None = None


class NativeReferenceMapping(Contract):
    key: Key
    native_kind: Key
    native_id: Key
    canonical_id: ObjectId
    evidence_id: EvidenceId
    payload_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    mention: Mention


class LocalWorkConfig(Contract):
    format_version: Literal[1] = 1
    policy_id: Key
    policy_version: int = Field(ge=1)
    workspaces: tuple[LocalWorkspace, ...] = Field(min_length=1, max_length=32)
    tools: tuple[ToolRef, ...] = Field(min_length=1, max_length=100)
    bindings: tuple[CapabilityBindingRef, ...] = Field(default=(), max_length=64)
    workflow_authoring: WorkflowAuthoringPolicy | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    workflow_record_sources: tuple[Key, ...] = Field(
        default=(), max_length=31, exclude_if=lambda value: not value
    )
    workflow_import_only: bool = Field(default=False, exclude_if=lambda value: not value)
    staff_workflow_presets: dict[Key, StaffPresetInputs] = Field(
        default_factory=dict, max_length=6, exclude_if=lambda value: not value
    )
    workflow_evidence_readers: frozenset[Key] = Field(
        default=frozenset(), max_length=20, exclude_if=lambda value: not value
    )
    workflow_workspace_readers: frozenset[Key] = Field(
        default=frozenset(), max_length=20, exclude_if=lambda value: not value
    )
    web_staff_recipients: tuple[Key, ...] = Field(
        default=(), max_length=20, exclude_if=lambda value: not value
    )
    simulated_staff_recipients: tuple[Key, ...] = Field(
        default=(), max_length=20, exclude_if=lambda value: not value
    )
    workflow_qualifications: tuple[WorkflowQualificationSource, ...] = Field(
        default=(), max_length=24, exclude_if=lambda value: not value
    )
    references: tuple[NativeReferenceMapping, ...] = Field(min_length=1, max_length=256)
    max_model_calls: int = Field(ge=1, le=1000)
    max_tool_calls: int = Field(ge=1, le=10000)
    deadline: datetime
    checkout_root: Annotated[str, Field(min_length=1, max_length=4096)] | None = None
    integer_profiles: tuple[IntegerQualificationProfile, ...] = Field(
        default=(), max_length=4, exclude_if=lambda value: not value
    )
    integer_tools: tuple[IntegerToolInstallation, ...] = Field(
        default=(), max_length=4, exclude_if=lambda value: not value
    )
    operational_accounts: tuple[OperationalAccount, ...] = Field(
        default=(), max_length=2, exclude_if=lambda value: not value
    )
    reply_poll_seconds: int | None = Field(
        default=None, ge=30, le=3600, exclude_if=lambda value: value is None
    )
    maintained_reconciliations: tuple[MaintainedReconciliation, ...] = Field(
        default=(), max_length=8, exclude_if=lambda value: not value
    )
    knowledge_scopes: dict[Key, frozenset[str]] = Field(
        default_factory=dict, max_length=32, exclude_if=lambda value: not value
    )
    gap_binding: CapabilityBindingRef | None = None
    goal_completion_scope: Key | None = None
    verification_recovery_seconds: int | None = Field(
        default=None, ge=1, le=300, exclude_if=lambda value: value is None
    )
    goal_completion_approvals: dict[Key, Key] = Field(default_factory=dict, max_length=100)

    @property
    def staff_recipients(self) -> tuple[str, ...]:
        return self.web_staff_recipients or self.simulated_staff_recipients

    @property
    def staff_channel(self) -> Literal["web", "simulated_whatsapp"]:
        return "web" if self.web_staff_recipients else "simulated_whatsapp"

    def staff_resource(self, member: str) -> str:
        return staff_channel_resource(self.staff_channel, member)

    @property
    def staff_resources(self) -> frozenset[str]:
        return frozenset(self.staff_resource(member) for member in self.staff_recipients)

    @model_validator(mode="after")
    def reviewed(self) -> LocalWorkConfig:
        if self.workflow_import_only:
            allowed = {
                ToolRef(tool_id="artifact." + name, version=1)
                for name in ("upload", "head", "preview", "index")
            }
            required = {
                ToolRef(tool_id="artifact." + name, version=1) for name in ("upload", "preview")
            }
            if (
                not required <= set(self.tools) <= allowed
                or self.bindings
                or self.workflow_authoring
                or self.goal_completion_scope
                or self.staff_recipients
                or self.operational_accounts
                or self.workflow_record_sources
                or self.integer_tools
                or self.checkout_root
                or self.maintained_reconciliations
                or self.integer_profiles
            ):
                raise ValueError(
                    "The import-only profile requires artifact upload and preview for its originals"
                )
        if (
            not self.bindings
            and self.workflow_authoring is None
            and self.goal_completion_scope is None
            and not self.workflow_import_only
        ):
            raise ValueError("Install a reviewed binding or an explicit workflow authoring policy")
        workspace_resources = {w.resource_id for w in self.workspaces}
        if self.goal_completion_scope is not None:
            from fyralis.app.goal_work import ASSESS, READ, VERIFY

            if self.goal_completion_scope not in workspace_resources or not {
                READ,
                ASSESS,
                VERIFY,
            } <= set(self.tools):
                raise ValueError(
                    "Goal completion needs an installed workspace and all native Goal tools"
                )
            if not set(self.goal_completion_approvals) <= {t.tool_id for t in self.tools}:
                raise ValueError("Goal action approvals must name admitted installed tools")
        elif self.goal_completion_approvals:
            raise ValueError("Goal action approvals require direct Goal execution")
        resources = set(workspace_resources)
        if any(s.resource_id not in resources for s in self.maintained_reconciliations) or len(
            {(s.resource_id, s.check_key) for s in self.maintained_reconciliations}
        ) != len(self.maintained_reconciliations):
            raise ValueError(
                "Use unique maintained checks in explicitly configured local workspaces"
            )
        profiles = {p.profile_id: p for p in self.integer_profiles}
        if len(profiles) != len(self.integer_profiles) or len(
            {p.tool for p in self.integer_profiles}
        ) != len(self.integer_profiles):
            raise ValueError("Integer profiles require unique identities and exact tool versions")
        for entry in self.integer_tools:
            if (
                entry.profile_id not in profiles
                or not set(entry.resources) <= workspace_resources
                or entry.source.resource_id not in workspace_resources
            ):
                raise ValueError(
                    "Integer tools require an installed profile and exact local source/execution scopes"
                )
        if len({entry.profile_id for entry in self.integer_tools}) != len(self.integer_tools):
            raise ValueError("Install each exact integer profile/tool once")
        accounts = self.operational_accounts
        if self.reply_poll_seconds is not None and (
            not any(a.provider == "slack" for a in accounts)
            or ToolRef(tool_id="slack.dm.thread.read", version=1) not in self.tools
        ):
            raise ValueError(
                "Reply intake requires an explicit Slack account and admitted thread reader"
            )
        if len({a.provider for a in accounts}) != len(accounts) or len(
            {a.connection_id for a in accounts}
        ) != len(accounts):
            raise ValueError("Each reviewed host supports one exact account per provider")
        operational_resources = {r for a in accounts for r in a.resource_labels}
        if len(operational_resources) != sum(len(a.resource_labels) for a in accounts):
            raise ValueError("Reviewed operational resource identities must be unambiguous")
        if resources & operational_resources or any(
            a.connection_id == CompanyWorkInstallation.connection_id for a in accounts
        ):
            raise ValueError(
                "Operational account resources/connections must be distinct from local workspace identity"
            )
        if not self.knowledge_scopes.keys() <= workspace_resources:
            raise ValueError(
                "Knowledge scopes require an explicitly configured local company scope"
            )
        if self.web_staff_recipients and self.simulated_staff_recipients:
            raise ValueError("Use one staff channel for each reviewed installation")
        staff_resources = self.staff_resources
        if len(staff_resources) != len(self.staff_recipients) or staff_resources & (
            workspace_resources | operational_resources
        ):
            raise ValueError("Staff recipient resources must be distinct from other resources")
        if self.workflow_record_sources and (
            len(set(self.workflow_record_sources)) != len(self.workflow_record_sources)
            or "workflow-reports" in self.workflow_record_sources
            or not {*self.workflow_record_sources, "workflow-reports"} <= workspace_resources
        ):
            raise ValueError("Record checks need distinct reviewed source and report workspaces")
        resources |= operational_resources | staff_resources
        if self.workflow_evidence_readers and not self.staff_workflow_presets:
            raise ValueError("Evidence readers require installed reviewed workflows")
        if not self.workflow_workspace_readers <= self.workflow_evidence_readers:
            raise ValueError("Workflow workspace readers must be reviewed evidence readers")
        if self.staff_workflow_presets:
            from fyralis.app.jagadamba_staff_presets import PRESETS

            authoring = self.workflow_authoring
            if authoring is None or not self.workflow_record_sources or not staff_resources:
                raise ValueError("Built-in workflows require a reviewed records and staff policy")
            required_tools = {
                "records.check",
                "records.measure",
                "records.report",
                "records.verify",
                "staff.question.send",
                "staff.question.read",
            }
            if not required_tools <= {t.tool_id for t in authoring.tools if t.version == 1}:
                raise ValueError("Admit the exact record and staff tools for built-in workflows")
            workspace_references = {
                entry.native_id for entry in self.references if entry.native_kind == "workspace"
            }
            channel_references = {
                entry.native_id for entry in self.references if entry.native_kind == "staff_channel"
            }
            for name, inputs in self.staff_workflow_presets.items():
                preset = PRESETS.get(name)
                scopes = {ref.resource_id for ref in inputs.sources.values()}
                recipients = set(inputs.staff.values())
                channels = {self.staff_resource(member) for member in recipients}
                work_scope = scopes | {"workflow-reports"} | channels
                if (
                    preset is None
                    or set(inputs.sources) != set(preset.sources)
                    or set(inputs.staff) != set(preset.roles)
                    or not scopes <= set(self.workflow_record_sources)
                    or not {*scopes, "workflow-reports"} <= workspace_references
                    or not recipients <= set(self.staff_recipients)
                    or not channels <= channel_references
                    or not work_scope <= authoring.resource_ids
                ):
                    raise ValueError("A built-in source or staff role lacks its reviewed scope")
        if self.workflow_authoring is not None and (
            not self.workflow_authoring.resource_ids <= resources
            or not set(self.workflow_authoring.tools) <= set(self.tools)
            or self.workflow_authoring.expires_at > self.deadline
        ):
            raise ValueError(
                "Workflow authoring must stay inside the normal work resource/tool/deadline ceiling"
            )
        if len(workspace_resources) != len(self.workspaces) or len(set(self.tools)) != len(
            self.tools
        ):
            raise ValueError("Use unique installed resources and exact tool versions")
        if self.deadline.tzinfo is None:
            raise ValueError("Work policy needs an absolute aware deadline")
        if self.gap_binding is not None and self.gap_binding not in self.bindings:
            raise ValueError("The gathering binding must be in the reviewed binding scope")
        if any(w.repository_root for w in self.workspaces) and self.checkout_root is None:
            raise ValueError("Repositories require a separate owned checkout root")
        if any(
            r.native_kind == "workspace" and r.native_id not in workspace_resources
            for r in self.references
        ):
            raise ValueError("Workspace references must name installed resources")
        if any(
            (r.native_kind == "staff" and r.native_id not in self.staff_recipients)
            or (r.native_kind == "staff_channel" and r.native_id not in staff_resources)
            for r in self.references
        ):
            raise ValueError("Staff references must name an explicitly admitted recipient")
        return self


def read_work_config(path: Path) -> tuple[LocalWorkConfig, str]:
    with path.open("rb") as stream:
        raw = stream.read(256 * 1024 + 1)
    if len(raw) > 256 * 1024:
        raise ValueError("Reviewed work configuration exceeds its bound")
    return LocalWorkConfig.model_validate_json(raw), hashlib.sha256(raw).hexdigest()


class ReviewedCompanyWork:
    """Construct normal services without grants, seed writes or model contact."""

    def __init__(
        self,
        connect: Callable[[], Any],
        config: LocalWorkConfig,
        policy: GoalHostPolicy,
        model: WorkModel,
        *,
        clock: Clock | None = None,
        workflow_authoring_model: Any = None,
        pursuit_gate: Callable[[], None] | None = None,
        pursuit_provider_free: bool = False,
        pursuit_restart_authorizer: Callable[..., Any] | None = None,
        saved_reads_only: bool = False,
        invoice_tools: bool = False,
        invoice_review: bool = False,
        whatsapp_text_report_profile: WhatsAppTextReportProfile | None = None,
        staff_questions: StaffQuestions | None = None,
        import_targets: frozenset[tuple[str, str]] | None = None,
    ) -> None:
        if config.workflow_import_only != bool(import_targets):
            raise ValueError(
                "The import-only profile requires exact roster-approved original files"
            )
        if policy.actor_object_id is None:
            raise ValueError("Company work requires an attributed existing operator")
        self.config, self.policy = config, policy
        self.runtime: RuntimeApplication | None = None
        self.clock = clock or SystemClock()
        if not saved_reads_only and config.deadline <= self.clock.now():
            raise ValueError("Reviewed work deadline has already ended")
        workspaces = {}
        repositories = {}
        for workspace in config.workspaces:
            path = self._root(workspace.root)
            label = AccessLabel(
                tenant_id=policy.principal.tenant_id,
                required_compartments=workspace.required_compartments,
            )
            if not label.required_compartments <= policy.principal.compartments:
                raise PermissionError("The host principal cannot read the configured workspace")
            workspaces[workspace.resource_id] = (path, label)
            if workspace.repository_root is not None:
                repositories[workspace.resource_id] = self._root(workspace.repository_root)
        modules: tuple[Callable[[str, Any], tuple[ToolBinding, ...]], ...] = ()
        if repositories:
            from fyralis.connectors.operations.repository import repository_bindings

            assert config.checkout_root is not None
            checkout = Path(config.checkout_root)
            if not checkout.is_absolute() or checkout.is_symlink():
                raise ValueError("Use an absolute separate owned checkout directory")
            if not checkout.parent.is_dir():
                raise ValueError("The owned checkout parent must already exist")
            modules = (lambda cid, store: repository_bindings(cid, store, repositories, checkout),)
        if invoice_tools:
            from fyralis.connectors.operations.jagadamba_invoice import invoice_bindings

            modules += (invoice_bindings,)
        if config.workflow_record_sources:
            from fyralis.connectors.operations.workflow_records import workflow_record_bindings

            modules += (
                partial(
                    workflow_record_bindings,
                    source_resources=frozenset(config.workflow_record_sources),
                ),
            )
        if config.staff_recipients and (
            staff_questions is None
            or staff_questions.tenant != str(policy.principal.tenant_id)
            or staff_questions.channel != config.staff_channel
            or not {str(policy.principal.principal_id), *config.staff_recipients}
            <= staff_questions.members
        ):
            raise ValueError(
                "Staff tools need a sender and recipients enrolled in the reviewed channel"
            )
        allowed_bindings = frozenset(
            (b.capability_id, b.capability_version, b.binding_version) for b in config.bindings
        )
        self.installation: CompanyWorkInstallation = CompanyWorkInstallation(
            connect,
            tenant_id=policy.principal.tenant_id,
            model=model,
            workspaces=workspaces,
            authority=lambda p, command: (
                PreparationAuthority(
                    config.policy_id,
                    config.policy_version,
                    config.tools,
                    frozenset(
                        (
                            *workspaces,
                            *config.staff_resources,
                            *(r for a in config.operational_accounts for r in a.resource_labels),
                        )
                    ),
                    config.max_model_calls,
                    config.max_tool_calls,
                    config.deadline,
                )
                if not saved_reads_only
                and not config.workflow_import_only
                and p == policy.principal
                else None
            ),
            references=NativeSlotResolver(
                candidates=self.candidates, current=self.reference_current
            ),
            reference_authorized=self.reference_authorized,
            authorize_binding=lambda p, b: (
                not saved_reads_only
                and p == policy.principal
                and (b.capability.capability_id, b.capability.version, b.version)
                in allowed_bindings
            ),
            can_manage=lambda p, tenant: False,
            modules=(
                *modules,
                lambda cid, store: self._integer_module(cid, store),
                *(
                    lambda cid, store, account=account: operational_bindings(
                        account,
                        tenant_id=policy.principal.tenant_id,
                        read_connection=lambda key: self.installation.authority.connection(
                            policy.principal.tenant_id, key
                        ),
                    )
                    for account in config.operational_accounts
                ),
            ),
            knowledge_scopes={
                key: AccessLabel(tenant_id=policy.principal.tenant_id, required_compartments=value)
                for key, value in config.knowledge_scopes.items()
            },
            **({"staff_questions": staff_questions} if config.staff_recipients else {}),
            staff_workflow_presets=config.staff_workflow_presets,
            workflow_evidence_readers=config.workflow_evidence_readers,
            workflow_workspace_readers=config.workflow_workspace_readers,
            workflow_workspace_owner=policy.principal,
            import_targets=import_targets,
            reply_poll_seconds=config.reply_poll_seconds,
            goal_completion_scope=config.goal_completion_scope,
            goal_completion_approvals=config.goal_completion_approvals,
            pursuit_gate=pursuit_gate,
            pursuit_provider_free=pursuit_provider_free,
            pursuit_restart_authorizer=pursuit_restart_authorizer,
            verification_recovery_seconds=config.verification_recovery_seconds,
            saved_reads_only=saved_reads_only,
            clock=self.clock,
            workflow_authoring_policy=config.workflow_authoring,
            workflow_authoring_model=workflow_authoring_model,
            workflow_qualify=(
                lambda p, frame: workflow_qualification_reader(
                    self.installation, config.workflow_qualifications
                )(p, frame)
            )
            if not invoice_tools or config.workflow_qualifications
            else None,
            context=lambda p: {
                "actor_object_id": str(policy.actor_object_id),
                "provider_object_id": str(policy.capability_provider_object_id)
                if policy.capability_provider_object_id
                else None,
                "workflow_authoring_available": not saved_reads_only
                and config.workflow_authoring is not None,
                "workspace_ids": [
                    r for r in workspaces if self.installation._can_read_workspace(p, r)
                ],
            },
        )
        self.installation.probes = tuple(
            reconciliation_probe(self.installation, policy.principal, spec)
            for spec in config.maintained_reconciliations
        )
        self.invoice_review: WhatsAppIntakeReviewApi | None = None
        if invoice_review or whatsapp_text_report_profile is not None:
            from fyralis.app.whatsapp_gateway_runtime import (
                compose_environment_whatsapp_intake_review_v1,
            )
            from fyralis.connectors.operations.jagadamba_invoice import resolve_invoice
            from fyralis.connectors.operations.jagadamba_review import reviewed_media_bindings

            def can_read_invoice(p: PrincipalContext, key: str) -> bool:
                try:
                    return bool(resolve_invoice(self.installation.artifacts, p, f"invoice-{key}"))
                except (PermissionError, ValueError):
                    return False

            review = compose_environment_whatsapp_intake_review_v1(
                str(policy.principal.tenant_id),
                can_read_invoice,
                text_report_profile=whatsapp_text_report_profile,
                text_only=not invoice_review,
            )
            self.invoice_review = review
            if invoice_review:
                self.installation.modules += (
                    lambda connection_id, store: reviewed_media_bindings(
                        connection_id, store, review
                    ),
                )

    def _integer_module(self, connection_id: str, store: Any) -> tuple[ToolBinding, ...]:
        profiles = {p.profile_id: p for p in self.config.integer_profiles}
        result = list(
            integer_qualification_bindings(connection_id, store, self.config.integer_profiles)
        )
        if self.config.integer_tools:
            connection = self.installation.authority.connection(
                self.policy.principal.tenant_id, connection_id
            )
            if connection is None:
                raise PermissionError(
                    "Restore the native local artifact account before integer-tool installation"
                )
            context = ToolContext(
                self.policy.principal, "reviewed-integer-installation", connection
            )
            labels = {key: value[1] for key, value in store.workspaces.items()}
            result.extend(
                installed_integer_binding(
                    connection_id, store, entry, profiles[entry.profile_id], context, labels
                )
                for entry in self.config.integer_tools
            )
        return tuple(result)

    @staticmethod
    def _root(raw: str) -> Path:
        path = Path(raw)
        if not path.is_absolute() or path.is_symlink() or not path.is_dir():
            raise ValueError("Reviewed resource roots must be existing absolute directories")
        return path.resolve(strict=True)

    def candidates(
        self,
        principal: PrincipalContext,
        *,
        exact: GroundedReference | None = None,
    ) -> tuple[CompanyReferenceCandidate, ...]:
        if principal != self.policy.principal or self.runtime is None:
            return ()
        result = []
        for mapping in self.config.references:
            if exact is not None and (
                mapping.native_kind != exact.native_kind
                or mapping.native_id != exact.native_id
                or str(mapping.canonical_id) != exact.canonical_id
                or str(mapping.evidence_id) != exact.source_reference
            ):
                continue
            source = self.runtime.evidence.get(principal.tenant_id, mapping.evidence_id, principal)
            obj = self.runtime.objects.get(principal.tenant_id, mapping.canonical_id, principal)
            if (
                source is None
                or obj is None
                or source.stable_payload_digest != mapping.payload_digest
            ):
                continue
            binding = self.runtime.objects.current_binding(
                BindEvidenceRequest(
                    tenant_id=principal.tenant_id,
                    principal=principal,
                    evidence_id=mapping.evidence_id,
                    mention=mapping.mention,
                    resolver_version="reviewed-local-work-reader-v1",
                )
            )
            if binding is None or obj.object_id not in binding.object_ids:
                continue
            ref = GroundedReference(
                key=mapping.key,
                native_kind=mapping.native_kind,
                native_id=mapping.native_id,
                canonical_id=str(obj.object_id),
                connection_id=next(
                    (
                        a.connection_id
                        for a in self.config.operational_accounts
                        if mapping.native_id in a.resource_labels
                    ),
                    self.installation.connection_id,
                ),
                source_reference=str(source.evidence_id),
                revision=source.candidate.revision_key,
                source_version=f"{source.stable_payload_digest}:{obj.object_version}:{binding.binding_id}",
                access=AccessLabel(
                    tenant_id=principal.tenant_id, required_compartments=principal.compartments
                ),
            )
            # Aliases come from authorized native identity. No configuration default or
            # name guess can establish an unspoken company preference.
            result.append(
                CompanyReferenceCandidate(
                    reference=ref,
                    aliases=tuple(dict.fromkeys((obj.canonical_name, *obj.aliases)))[:24],
                    is_default=False,
                )
            )
        return tuple(result)

    def reference_authorized(
        self, principal: PrincipalContext, reference: GroundedReference
    ) -> bool:
        # The preparer relabels a resolved source with the method's slot key.
        # The current reviewed mapping must still match every other reference field.
        return any(
            candidate.reference.model_copy(update={"key": reference.key}) == reference
            for candidate in self.candidates(principal, exact=reference)
        )

    def reference_current(self, principal: PrincipalContext, reference: GroundedReference) -> bool:
        if not self.reference_authorized(principal, reference):
            return False
        assert self.runtime is not None
        source = self.runtime.evidence.get(
            principal.tenant_id, EvidenceId(reference.source_reference), principal
        )
        if source is None:
            return False
        head = self.runtime.evidence.head(
            principal.tenant_id,
            source.candidate.source_instance_id,
            source.candidate.source_item_key,
        )
        return (
            head is not None
            and head.evidence_id == source.evidence_id
            and self.installation._source_current(principal, source)
        )

    def bind(self, runtime: RuntimeApplication) -> None:
        if runtime.work_installation is not self.installation:
            raise ValueError("Use the normal company_work_installation composition slot")
        self.runtime = runtime
        profiles = {p.profile_id: p for p in self.config.integer_profiles}
        for entry in self.config.integer_tools:
            if not entry.enabled:
                self.installation.dispatcher.withdraw(profiles[entry.profile_id].tool)
        assert self.policy.actor_object_id is not None
        actor = runtime.objects.get(
            self.policy.principal.tenant_id, self.policy.actor_object_id, self.policy.principal
        )
        if actor is None or actor.kind != ObjectKind.PERSON:
            raise PermissionError("The configured actor must remain an authorized native Person")
        selected = self.config.gap_binding
        if selected is not None:
            binding = self.installation.execution.read(
                self.policy.principal,
                CapabilityReference(
                    capability_id=selected.capability_id, version=selected.capability_version
                ),
                selected.binding_version,
            )
            if binding.preparation is None:
                raise ValueError("The gathering binding requires an existing preparation template")
            self.installation.preparation.gap_recipe = PreparationRecipe(
                binding.preparation,
                selection=selected,
            )

    def demonstration_authorizer(
        self, principal: PrincipalContext, provider: ObjectId
    ) -> GoalDeclarationGrant | None:
        if principal != self.policy.principal or str(provider) != (
            self.config.workflow_authoring.provider_object_id
            if self.config.workflow_authoring
            else str(self.policy.capability_provider_object_id)
        ):
            return None
        assert self.policy.actor_object_id is not None
        return GoalDeclarationGrant(
            actor_object_id=self.policy.actor_object_id,
            required_compartments=principal.compartments,
        )


class FiniteWorkLoop:
    """Explicit host lifetime; current reservations settle before shutdown completes."""

    def __init__(
        self,
        installation: CompanyWorkInstallation,
        principal: PrincipalContext,
        *,
        seconds: int,
        join_timeout: float,
        document_sources: tuple[SourceInstanceId, ...] = (),
        assimilation_admission: Callable[[PrincipalContext, SourceInstanceId], None] | None = None,
    ) -> None:
        if not 1 <= seconds <= 3600:
            raise ValueError("Choose a finite worker duration from 1 to 3600 seconds")
        if assimilation_admission is not None and not document_sources:
            raise ValueError("Automatic Assimilation requires an exact document source")
        self.worker = installation.worker(
            principal=lambda t, p: (
                principal if (t, p) == (principal.tenant_id, principal.principal_id) else None
            )
        )
        self.evidence_polls: tuple[Callable[[], object], ...] = ()
        if document_sources:
            runtime = installation.runtime
            if runtime is None:
                raise ValueError("Document routing requires the installed runtime")

            def release_documents(source: SourceInstanceId) -> object:
                return runtime.document_routes.run_once(
                    principal.tenant_id,
                    "company-preview-work",
                    source_instance_id=source,
                )

            self.evidence_polls = tuple(
                partial(release_documents, source) for source in document_sources
            )
            if assimilation_admission is not None:

                def assimilate_documents(source: SourceInstanceId) -> None:
                    assimilation_admission(principal, source)
                    runtime.assimilation.run_once(
                        principal.tenant_id,
                        principal,
                        "company-preview-work",
                        limit=1,
                        source_instance_id=source,
                    )

                self.evidence_polls += tuple(
                    partial(assimilate_documents, source) for source in document_sources
                )
                if runtime.human_inquiry_worker is not None:
                    from fyralis.app.staff_collections_evidence import STAFF_COLLECTIONS_SOURCE
                    from fyralis.app.staff_workflow_evidence import STAFF_WORKFLOW_RECORD_SOURCE
                    from fyralis.app.workflow_evidence_needs import process_workflow_evidence_needs

                    def review_evidence_needs(source: SourceInstanceId) -> None:
                        assimilation_admission(principal, source)
                        process_workflow_evidence_needs(installation, runtime, principal, source)

                    self.evidence_polls = (
                        *(
                            partial(review_evidence_needs, source)
                            for source in document_sources
                            if source in {STAFF_COLLECTIONS_SOURCE, STAFF_WORKFLOW_RECORD_SOURCE}
                        ),
                        *self.evidence_polls,
                    )
        self.seconds, self.join_timeout = seconds, join_timeout
        self.stopping = threading.Event()
        self.thread = threading.Thread(target=self._run, name="company-preview-work", daemon=True)

    def _run(self) -> None:
        end = time.monotonic() + self.seconds
        while not self.stopping.is_set() and time.monotonic() < end:
            try:
                self.worker.run_once(limit=1)
                for poll in self.evidence_polls:
                    if self.stopping.is_set() or time.monotonic() >= end:
                        break
                    try:
                        poll()
                    except Exception:
                        logging.exception(
                            "Company evidence poll failed; saved work remains available"
                        )
            except Exception:
                logging.exception("Company work poll failed; saved work remains available")
            self.stopping.wait(1)

    def start(self) -> None:
        self.thread.start()

    def close(self) -> None:
        self.stopping.set()
        if self.thread.ident is not None:
            self.thread.join(timeout=self.join_timeout)
            if self.thread.is_alive():
                raise TimeoutError("Preserve saved work: bounded model contact has not settled")
