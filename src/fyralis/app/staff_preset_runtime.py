"""Bind installed Jagadamba workflows to reviewed sources, staff and native Work steps."""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Mapping
from decimal import Decimal
from typing import TYPE_CHECKING, Literal

from pydantic import Field, JsonValue

from fyralis.app.jagadamba_staff_presets import PRESETS, StaffWorkflowPreset, require_daily_opening
from fyralis.app.staff_cases import STAFF_PRESET_PREFIX, CaseSourceSlot, Key, StaffCaseSubscription
from fyralis.app.staff_collection_cutoff import CollectionsCutoff
from fyralis.app.staff_question_work import READ, SEND, SendQuestion
from fyralis.connectors import (
    MEASURE_RECORDS,
    RECORDS_CHECK,
    RECORDS_REPORT,
    VERIFY_RECORDS,
    RecordCheck,
    RecordMeasurements,
    RecordReport,
    RecordResult,
    evaluate_records,
)
from fyralis.connectors import (
    WORKFLOW_REPORTS_RESOURCE as REPORTS_RESOURCE,
)
from fyralis.execution import (
    ArgumentHandoff,
    BoundStep,
    CapabilityBindingRef,
    CompletionCheckTemplate,
    LiteralValue,
    PreparationCommand,
    PreparationRecipe,
    PreparationSlot,
    PreparationTemplate,
    QualifiedStep,
    ResourceSelector,
    SlotArgument,
    StepRequirement,
    bound_step_key,
)
from fyralis.foundation import Contract, PrincipalContext
from fyralis.tools import ArtifactRef, ArtifactStore, ToolInvocation, ToolRef

if TYPE_CHECKING:
    from fyralis.app.company_work_installation import CompanyWorkInstallation
    from fyralis.app.staff_cases import StaffCaseService

SALES_RECOVERY_FLOOR_LABEL = "Recovery floor (75% of baseline)"


class PresetSource(Contract):
    resource_id: Key
    artifact_id: Key


class StaffPresetInputs(Contract):
    sources: dict[Key, PresetSource]
    staff: dict[Key, Key]
    collections_cutoff: CollectionsCutoff | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    collections_promises: PresetSource | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


def _identity(ref: PresetSource | ArtifactRef) -> tuple[str, str]:
    return ref.resource_id, ref.artifact_id


def _case_check(rule: RecordCheck, key: tuple[str, ...]) -> RecordCheck:
    sources = []
    for source in rule.sources:
        selected = dict(zip(source.keys, key, strict=True))
        if any(
            name in selected and selected[name] != value for name, value in source.where.items()
        ):
            raise ValueError("The scheduled record key conflicts with a reviewed filter.")
        sources.append(source.model_copy(update={"where": {**source.where, **selected}}))
    return RecordCheck.model_validate({**rule.model_dump(), "sources": tuple(sources)})


def preset_measurement_checks(
    name: str, refs: Mapping[str, ArtifactRef], *, for_workspace: bool = False
) -> tuple[tuple[str, RecordCheck], ...]:
    preset = PRESETS[name]
    primary, _, settlement, supplemental = preset.checks(refs)
    labels = (preset.primary_label, *preset.measurement_labels)
    rules = (primary, *supplemental)
    if settlement != primary:
        labels += ("Later posted volume gap to the recovery threshold (tonnes)",)
        rules += (settlement,)
    if for_workspace and name == "lost_sales":
        # Evaluate the reviewed weight against the full-precision baseline before display rounding.
        labels += (SALES_RECOVERY_FLOOR_LABEL,)
        rules += (
            RecordCheck(
                sources=(settlement.sources[0],),
                operation="sum",
                comparison="ge",
                threshold="0",
            ),
        )
    return tuple(zip(labels, rules, strict=True))


def measure_reviewed_collections_amounts(
    store: ArtifactStore,
    principal: PrincipalContext,
    refs: tuple[ArtifactRef, ArtifactRef],
    row_numbers: tuple[tuple[int, ...], tuple[int, ...]],
) -> tuple[str, str] | None:
    """Return overdue balance and net postings for the exact cited Collections rows."""
    sources = dict(zip(PRESETS["collections"].sources, refs, strict=True))
    ((_, check),) = preset_measurement_checks("collections", sources, for_workspace=True)
    result = evaluate_records(store, principal, check)
    row = next((row for row in result.rows if row.source_rows == row_numbers), None)
    if row is None or row.value is None or row.operands[1] is None:
        return None
    return row.value if Decimal(row.value) > 0 else "0", row.operands[1]


class StaffPresetRuntime:
    def __init__(
        self,
        host: CompanyWorkInstallation,
        cases: StaffCaseService,
        configs: Mapping[str, StaffPresetInputs],
    ):
        self.host, self.cases = host, cases
        self.configs = {name: config.model_copy(deep=True) for name, config in configs.items()}
        mailbox = host.staff_questions
        if mailbox is None:
            raise ValueError("Install a staff question roster before binding workflow roles.")
        self.mailbox = mailbox
        for name, config in self.configs.items():
            preset = self._definition(STAFF_PRESET_PREFIX + name)
            if set(config.sources) != set(preset.sources) or set(config.staff) != set(preset.roles):
                raise ValueError(
                    "A built-in workflow requires its exact source and staff role bindings."
                )
            if set(config.staff.values()) - mailbox.members:
                raise ValueError("Bind each built-in workflow role to an admitted employee.")
            if len(set(config.staff.values())) != len(preset.roles):
                raise ValueError("Bind separate employees to independently required roles.")
            if len({_identity(source) for source in config.sources.values()}) != len(
                preset.sources
            ):
                raise ValueError("Each reviewed source must identify a separate original.")
            pilot = config.collections_cutoff is not None or config.collections_promises is not None
            if pilot and (
                name != "collections"
                or mailbox.channel != "web"
                or config.collections_cutoff is None
                or config.collections_promises is None
                or _identity(config.collections_promises)
                in {_identity(source) for source in config.sources.values()}
            ):
                raise ValueError("Bind a separate signed Sales record and Collections cutoff.")

    def _definition(self, authoring_id: str) -> StaffWorkflowPreset:
        name = authoring_id.removeprefix(STAFF_PRESET_PREFIX)
        if name == authoring_id or name not in PRESETS or name not in self.configs:
            raise PermissionError("This built-in workflow is unavailable.")
        return PRESETS[name]

    def pin(self, authoring_id: str) -> CapabilityBindingRef:
        version = self._definition(authoring_id).version
        return CapabilityBindingRef(
            capability_id=authoring_id, capability_version=version, binding_version=version
        )

    def title(self, authoring_id: str) -> str:
        return self._definition(authoring_id).label

    def _inputs(self, authoring_id: str) -> StaffPresetInputs:
        return self.configs[authoring_id.removeprefix(STAFF_PRESET_PREFIX)]

    @staticmethod
    def _ref_map(
        preset: StaffWorkflowPreset,
        config: StaffPresetInputs,
        refs: tuple[ArtifactRef, ...],
    ) -> dict[str, ArtifactRef]:
        by_identity = {_identity(ref): ref for ref in refs}
        allowed = {_identity(config.sources[name]) for name in preset.sources}
        if by_identity.keys() != allowed or any(
            ref != by_identity[_identity(ref)] or not ref.evidence_id for ref in refs
        ):
            raise PermissionError("Use the exact accepted originals reviewed for this workflow.")
        return {name: by_identity[_identity(config.sources[name])] for name in preset.sources}

    def _plan(self, authoring_id: str, refs: Mapping[str, ArtifactRef]) -> StaffCaseSubscription:
        preset, config = self._definition(authoring_id), self._inputs(authoring_id)
        _, opening, settlement, _ = preset.checks(refs)
        selectors: dict[ArtifactRef, CaseSourceSlot] = {}
        rules: tuple[tuple[Literal["opening", "settlement"], RecordCheck], ...] = (
            ("opening", opening),
            ("settlement", settlement),
        )
        for name, rule in rules:
            for i, source in enumerate(rule.sources):
                selectors.setdefault(
                    source.source, CaseSourceSlot(check=name, index=i, field="reference_json")
                )
        values: dict[str, JsonValue] = {
            f"recipient{i}": config.staff[role] for i, role in enumerate(preset.roles)
        }
        # Keep legacy plans comparable and require a reviewed web plan after a channel change.
        if self.mailbox.channel == "web":
            values["staff_channel"] = self.mailbox.channel
        return StaffCaseSubscription(
            authoring_id=authoring_id,
            opening=opening,
            settlement=settlement,
            values=values,
            key_slots={f"key{i}": i for i in range(len(opening.sources[0].keys))},
            case_slot="case_id",
            source_slots={
                f"source{i}": selectors[refs[name]] for i, name in enumerate(preset.sources)
            },
            text_slots={f"question{i}": text for i, text in enumerate(preset.questions)},
            progress_source=preset.progress_source,
            follow_up_seconds=86400 if config.collections_cutoff is None else None,
            collections_cutoff=config.collections_cutoff,
            collections_promises=(
                _identity(config.collections_promises) if config.collections_promises else None
            ),
            ends_at=self.cases.authoring.policy.expires_at,
        )

    def _scopes(self, authoring_id: str) -> tuple[frozenset[str], frozenset[str]]:
        config = self._inputs(authoring_id)
        return (
            frozenset(source.resource_id for source in config.sources.values()),
            frozenset(self.mailbox.resource_id(recipient) for recipient in config.staff.values()),
        )

    def _authorize(
        self,
        p: PrincipalContext,
        authoring_id: str,
        *,
        require_sales_report: bool = True,
    ) -> None:
        self.read_authorizer(p)(authoring_id, require_sales_report)

    def read_authorizer(self, p: PrincipalContext) -> Callable[[str, bool], None]:
        """Reuse current discovery within one signed read; never retain it on the service."""
        tools = self.cases.authoring._tools(p)
        scopes = {tool.tool: frozenset(tool.resource_ids) for tool in tools}
        offers: set[tuple[str, str]] | None = None

        def authorize(authoring_id: str, require_sales_report: bool) -> None:
            nonlocal offers
            sources, channels = self._scopes(authoring_id)
            promise = self._inputs(authoring_id).collections_promises
            reports = sources | {REPORTS_RESOURCE}
            required = {
                RECORDS_CHECK: sources,
                MEASURE_RECORDS: sources,
                RECORDS_REPORT: reports,
                VERIFY_RECORDS: reports,
                SEND: channels,
                READ: channels,
            }
            if any(
                not resources <= scopes.get(tool, frozenset())
                for tool, resources in required.items()
            ):
                raise PermissionError(
                    "The reviewed workflow requires current source, report and staff grants."
                )
            if offers is None:
                offers = {
                    (ref.reference_kind, ref.native_id)
                    for ref in self.host.workflow_resource_references(p, tools)
                    if ref.connection_id == self.host.connection_id
                }
            required_refs = {("workspace", name) for name in reports} | {
                ("staff_channel", name) for name in channels
            }
            if promise and require_sales_report:
                preview = ToolRef(tool_id="artifact.preview", version=1)
                if promise.resource_id not in scopes.get(preview, frozenset()):
                    raise PermissionError("The reviewed Sales report source is unavailable.")
                required_refs.add(("workspace", promise.resource_id))
            if not required_refs <= offers:
                raise PermissionError(
                    "The reviewed workflow requires the exact workspace and staff references."
                )
            self.mailbox.actor(p)

        return authorize

    def preview_plan(self, p: PrincipalContext, preset_name: str) -> StaffCaseSubscription:
        if self.host.saved_reads_only:
            raise PermissionError("This installation permits saved reads only.")
        self.cases.authoring.operator(p, "author")
        self.cases.authoring.operator(p, "use")
        authoring_id = STAFF_PRESET_PREFIX + preset_name
        preset, config = self._definition(authoring_id), self._inputs(authoring_id)
        self._authorize(p, authoring_id)
        refs = {}
        for name in preset.sources:
            head = self.host.artifacts.head(p, *_identity(config.sources[name]))
            if head is None:
                raise ValueError(
                    f"Import the reviewed original {name} before previewing this workflow."
                )
            refs[name] = self.cases._accepted(p, head)  # type: ignore[no-untyped-call]
        return self._plan(authoring_id, refs)

    def validate_plan(
        self,
        p: PrincipalContext,
        spec: StaffCaseSubscription,
        *,
        require_sales_report: bool = True,
    ) -> CapabilityBindingRef:
        self.check_plan(spec)
        self._authorize(p, spec.authoring_id, require_sales_report=require_sales_report)
        return self.pin(spec.authoring_id)

    def check_plan(self, spec: StaffCaseSubscription) -> None:
        preset = self._definition(spec.authoring_id)
        refs = self._ref_map(
            preset,
            self._inputs(spec.authoring_id),
            tuple(
                source.source for rule in (spec.opening, spec.settlement) for source in rule.sources
            ),
        )
        if spec.authoring_id == STAFF_PRESET_PREFIX + "daily":
            spec = spec.model_copy(
                update={
                    "opening": require_daily_opening(spec.opening),
                    "settlement": require_daily_opening(spec.settlement),
                }
            )
        if spec != self._plan(spec.authoring_id, refs):
            raise PermissionError("The subscription differs from the reviewed built-in workflow.")

    def measurements(
        self,
        p: PrincipalContext,
        spec: StaffCaseSubscription,
        results: tuple[RecordResult, RecordResult],
        *,
        for_workspace: bool = False,
        workspace_shared_view: bool = False,
    ) -> tuple[tuple[str, RecordResult], ...]:
        preset = self._definition(spec.authoring_id)
        refs = self._ref_map(
            preset,
            self._inputs(spec.authoring_id),
            tuple(ref for row in results for ref in row.sources),
        )
        checks = preset_measurement_checks(
            spec.authoring_id.removeprefix(STAFF_PRESET_PREFIX), refs, for_workspace=for_workspace
        )
        command = RecordMeasurements(checks=tuple(rule for _, rule in checks))
        if for_workspace and workspace_shared_view:
            self.cases._authorize_shared_workspace(p, spec)
        else:
            self.host.dispatcher.reauthorize(
                p,
                ToolInvocation(
                    tool=MEASURE_RECORDS,
                    command_id="staff-case-measurements",
                    arguments_json=command.model_dump_json(),
                ),
                resource_ids=self.cases.authoring.policy.resource_ids,
            )
        if for_workspace:
            return tuple((label, self.cases._compare_records(p, rule)) for label, rule in checks)
        return tuple(
            (label, evaluate_records(self.host.artifacts, p, rule)) for label, rule in checks
        )

    def recipe(self, p: PrincipalContext, command: PreparationCommand) -> PreparationRecipe:
        pin = command.selection
        if pin is None or pin != self.pin(pin.capability_id) or command.kind != "execute":
            raise PermissionError("Use the exact admitted built-in workflow version.")
        authoring_id = pin.capability_id
        preset, config = self._definition(authoring_id), self._inputs(authoring_id)

        slots: list[PreparationSlot] = []

        def text_slot(name: str, max_length: int) -> str:
            value = command.values.get(name)
            if not isinstance(value, str) or not value.strip() or len(value) > max_length:
                raise ValueError(f"The scheduled case requires its exact {name} value.")
            slots.append(PreparationSlot(key=name, type="string", max_length=max_length))
            return value

        case_id = text_slot("case_id", 200)
        if (
            command.context.kind != "ask"
            or command.context.question_run_id != command.command_id
            or case_id != command.command_id.rsplit(":", 1)[0]
        ):
            raise PermissionError("Work belongs to the exact scheduled case.")
        issued_refs = tuple(
            ArtifactRef.model_validate_json(text_slot(f"source{i}", 4000))
            for i in range(len(preset.sources))
        )
        if any(
            _identity(ref) != _identity(config.sources[name])
            for name, ref in zip(preset.sources, issued_refs, strict=True)
        ):
            raise PermissionError("Keep each accepted original in its reviewed source slot.")
        refs = self._ref_map(preset, config, issued_refs)
        primary, _, _, supplemental = preset.checks(refs)
        key = tuple(text_slot(f"key{i}", 2000) for i in range(len(primary.sources[0].keys)))
        primary = _case_check(primary, key)
        measures = RecordMeasurements(
            checks=(primary, *(_case_check(rule, key) for rule in supplemental))
        )
        recipients = tuple(text_slot(f"recipient{i}", 200) for i in range(len(preset.roles)))
        if recipients != tuple(config.staff[role] for role in preset.roles):
            raise PermissionError("Keep the exact approved staff recipients.")
        if self.mailbox.channel == "web" and text_slot("staff_channel", 20) != self.mailbox.channel:
            raise PermissionError("Keep the reviewed staff question channel.")
        questions = tuple(text_slot(f"question{i}", 2000) for i in range(len(preset.roles)))
        sends = tuple(
            SendQuestion(case_id=case_id, recipient=recipient, question=question)
            for recipient, question in zip(recipients, questions, strict=True)
        )
        if command.values.keys() != {slot.key for slot in slots}:
            raise ValueError("Use only the exact inputs reserved for this scheduled case.")

        sources, channels = self._scopes(authoring_id)
        selectors: dict[tuple[str, str], ResourceSelector] = {}
        locked_values: dict[str, JsonValue] = {}
        for kind, resource in (
            *(("workspace", resource) for resource in sorted(sources | {REPORTS_RESOURCE})),
            *(("staff_channel", resource) for resource in sorted(channels)),
        ):
            name = f"scope{len(selectors)}"
            slots.append(PreparationSlot(key=name, type="reference", reference_kind=kind))
            selectors[kind, resource] = ResourceSelector(slot=name)
            locked_values[name] = {
                "connection_id": self.host.connection_id,
                "reference_kind": kind,
                "native_id": resource,
            }

        steps: list[BoundStep] = []
        requirements: list[StepRequirement] = []
        arguments: list[SlotArgument] = []
        checks: list[CompletionCheckTemplate] = []
        handoffs: list[ArgumentHandoff] = []

        def step(
            name: str,
            tool: ToolRef,
            fixed: Mapping[str, JsonValue],
            readiness_check: CompletionCheckTemplate | None = None,
        ) -> str:
            qualified = QualifiedStep(
                capability_id=authoring_id,
                capability_version=pin.capability_version,
                local_step_key=name,
            )
            key = bound_step_key(qualified)
            requirements.append(
                StepRequirement(
                    step_key=key,
                    depends_on=(steps[-1].key,) if steps else (),
                    readiness_checks=(readiness_check.key,) if readiness_check else (),
                )
            )
            steps.append(BoundStep(**qualified.model_dump(), key=key, tools=(tool,)))
            arguments.extend(
                SlotArgument(
                    target_step=key,
                    target_tool=tool,
                    argument_pointer=f"/{field}",
                    source=LiteralValue(value=value),
                )
                for field, value in fixed.items()
            )
            if readiness_check:
                checks.append(readiness_check)
            return key

        step(
            "measure",
            MEASURE_RECORDS,
            measures.model_dump(mode="json"),
            CompletionCheckTemplate(
                key="measure-case",
                description="Read the scheduled case measurement from its accepted originals.",
                tool=MEASURE_RECORDS,
                pointer="/results/0/complete",
                expected=LiteralValue(value=True),
                resources=tuple(selectors["workspace", resource] for resource in sorted(sources)),
            ),
        )
        for i, (role, send) in enumerate(zip(preset.roles, sends, strict=True)):
            send_key = step(f"send-{role}", SEND, send.model_dump(mode="json"))
            read_key = step(
                f"read-{role}",
                READ,
                {"recipient": send.recipient},
                CompletionCheckTemplate(
                    key=f"staff-reply-{i}",
                    description=f"Read a reply from the scheduled {role} employee.",
                    tool=READ,
                    pointer="/recipient",
                    expected=LiteralValue(value=send.recipient),
                    resources=(
                        selectors["staff_channel", self.mailbox.resource_id(send.recipient)],
                    ),
                ),
            )
            handoffs.append(
                ArgumentHandoff(
                    source_step=send_key,
                    target_step=read_key,
                    source_tool=SEND,
                    target_tool=READ,
                    output_pointer="/native_id",
                    argument_pointer="/question_id",
                )
            )
        report = RecordReport(
            request=primary,
            output_id=f"staff-case-{hashlib.sha256(command.command_id.encode()).hexdigest()[:32]}.csv",
        )
        report_key = step("report", RECORDS_REPORT, report.model_dump(mode="json"))
        verify_key = step(
            "verify",
            VERIFY_RECORDS,
            {"request": primary.model_dump(mode="json")},
            CompletionCheckTemplate(
                key="verified-case-report",
                description="Verify the saved report against its exact current originals.",
                tool=VERIFY_RECORDS,
                pointer="/valid",
                expected=LiteralValue(value=True),
                resources=tuple(
                    selectors["workspace", resource]
                    for resource in sorted(
                        {
                            REPORTS_RESOURCE,
                            *(source.source.resource_id for source in primary.sources),
                        }
                    )
                ),
            ),
        )
        handoffs.append(
            ArgumentHandoff(
                source_step=report_key,
                target_step=verify_key,
                source_tool=RECORDS_REPORT,
                target_tool=VERIFY_RECORDS,
                output_pointer="/artifacts/0",
                argument_pointer="/report",
            )
        )
        return PreparationRecipe(
            template=PreparationTemplate(
                slots=tuple(slots),
                resources=tuple(selectors.values()),
                checks=tuple(checks),
                handoffs=tuple(handoffs),
                slot_arguments=tuple(arguments),
                step_requirements=tuple(requirements),
            ),
            selection=pin,
            step_bindings=tuple(steps),
            locked_values=locked_values,
        )
