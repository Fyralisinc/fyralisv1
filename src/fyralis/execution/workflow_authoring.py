"""Pure five-part workflow proposals and compilation into the existing Work engine.

Nothing in this module grants access, creates a capability, or approves execution. The
host supplies discovered tools, trusted verifier meanings and native proposal custody.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.execution.decisions import DecisionRequirementTemplate
from fyralis.execution.preparation import PreparationRecipe
from fyralis.execution.preparation_contracts import (
    BoundStep,
    CapabilityBindingRef,
    DraftBoundStep,
    ExactWriteReadback,
    LiteralValue,
    PreparationTemplate,
    PursuitBoundStep,
    QualifiedStep,
    SlotValue,
    StepRequirement,
)
from fyralis.execution.preparation_validation import (
    PreparationSchemaValidation,
    validate_preparation,
)
from fyralis.foundation import Contract
from fyralis.tools import ToolDescription, ToolRef, canonical_json

Key = Annotated[str, Field(min_length=1, max_length=200)]
Text = Annotated[str, Field(min_length=1, max_length=4000)]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Pointer = Annotated[str, Field(pattern=r"^(/[^/]*)*$", max_length=500)]


class WorkflowSource(Contract):
    reference: Key
    kind: Literal["instruction", "reported_practice", "example", "hypothesis", "unknown"]
    revision: Key | None = None
    passage: Text | None = None


class WorkflowOutcome(Contract):
    description: Text
    outputs: tuple[Text, ...] = Field(min_length=1, max_length=24)


class WorkflowContext(Contract):
    applicability: tuple[Text, ...] = Field(min_length=1, max_length=24)
    exclusions: tuple[Text, ...] = Field(default=(), max_length=24)
    required_roles: tuple[Text, ...] = Field(default=(), max_length=24)
    unknowns: tuple[Text, ...] = Field(default=(), max_length=24)
    sources: tuple[WorkflowSource, ...] = Field(min_length=1, max_length=64)


class WorkflowStep(Contract):
    key: Key
    action: Text
    role: Key = "operator"
    inputs: tuple[Text, ...] = Field(default=(), max_length=24)
    outputs: tuple[Text, ...] = Field(default=(), max_length=24)
    tools: tuple[ToolRef, ...] = Field(default=(), max_length=100)
    component: CapabilityBindingRef | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    depends_on: tuple[Key, ...] = Field(default=(), max_length=12)
    readiness_checks: tuple[Key, ...] = Field(
        default=(), max_length=24, exclude_if=lambda value: not value
    )

    @model_validator(mode="after")
    def unique(self) -> WorkflowStep:
        if (self.component is None) == (not self.tools):
            raise ValueError("Choose local exact tools or one issued component, not both")
        if len(set(self.tools)) != len(self.tools):
            raise ValueError("Step tools must name unique exact installed versions")
        if len(set(self.depends_on)) != len(self.depends_on):
            raise ValueError("Step dependencies must be unique")
        if len(set(self.readiness_checks)) != len(self.readiness_checks) or (
            self.component is not None and self.readiness_checks
        ):
            raise ValueError("Readiness checks must name distinct checks on an exact tool step")
        return self


class WorkflowComponent(Contract):
    """Host-disclosed, currently authorized meaning and executable leaf contract."""

    method: CapabilityBindingRef
    name: Text
    outcome: Text
    outputs: tuple[Text, ...] = Field(default=(), exclude_if=lambda values: not values)
    inputs: tuple[Text, ...] = ()
    conditions: tuple[Text, ...] = ()
    exclusions: tuple[Text, ...] = ()
    unknowns: tuple[Text, ...] = ()
    source_refs: tuple[Key, ...] = Field(min_length=1, max_length=24)
    steps: tuple[BoundStep, ...] = Field(min_length=1, max_length=12)
    preparation: PreparationTemplate


@dataclass(frozen=True)
class WorkflowLeaf:
    key: str
    parent_key: str
    tools: tuple[ToolRef, ...]
    component: QualifiedStep | None = None
    depends_on: tuple[str, ...] = ()
    readiness_checks: tuple[str, ...] = ()


def expand_workflow_steps(
    draft: WorkflowDraft, components: tuple[WorkflowComponent, ...]
) -> tuple[WorkflowLeaf, ...]:
    issued = {c.method: c for c in components}
    leaves: list[WorkflowLeaf] = []
    seen: set[QualifiedStep] = set()
    parent_leaves: dict[str, tuple[str, ...]] = {}
    for step in draft.method.steps:
        parents = tuple(leaf for key in step.depends_on for leaf in parent_leaves[key])
        if step.component is None:
            leaves.append(
                WorkflowLeaf(
                    step.key,
                    step.key,
                    step.tools,
                    depends_on=parents,
                    readiness_checks=step.readiness_checks,
                )
            )
            parent_leaves[step.key] = (step.key,)
            continue
        component = issued.get(step.component)
        if component is None:
            raise ValueError("Use an exact currently issued component/binding reference")
        child_keys = {leaf.key: step.key + "::" + leaf.key for leaf in component.steps}
        requirements = {
            requirement.step_key: requirement
            for requirement in component.preparation.step_requirements
        }
        for leaf in component.steps:
            identity = QualifiedStep(
                capability_id=leaf.capability_id,
                capability_version=leaf.capability_version,
                local_step_key=leaf.local_step_key,
            )
            if identity in seen:
                raise ValueError("Composed steps overlap; use each exact component leaf once")
            seen.add(identity)
            requirement = requirements.get(leaf.key)
            child_dependencies = (
                tuple(child_keys[key] for key in requirement.depends_on) if requirement else ()
            )
            leaves.append(
                WorkflowLeaf(
                    child_keys[leaf.key],
                    step.key,
                    leaf.tools,
                    identity,
                    depends_on=(*parents, *child_dependencies),
                    readiness_checks=requirement.readiness_checks if requirement else (),
                )
            )
        parent_leaves[step.key] = tuple(child_keys.values())
    if len(leaves) > 12 or len({s.key for s in leaves}) != len(leaves):
        raise ValueError("Use at most twelve unique executable leaf steps")
    return tuple(leaves)


def workflow_step_requirements(
    leaves: tuple[WorkflowLeaf, ...], keys: dict[str, str]
) -> tuple[StepRequirement, ...]:
    return tuple(
        StepRequirement(
            step_key=keys[leaf.key],
            depends_on=tuple(keys[key] for key in leaf.depends_on),
            readiness_checks=leaf.readiness_checks,
        )
        for leaf in leaves
        if leaf.depends_on or leaf.readiness_checks
    )


class WorkflowRule(Contract):
    key: Key
    description: Text
    enforcement: Literal["argument", "handoff", "check", "human_decision", "unsupported"]
    target: Key
    explanation: Text
    decision: DecisionRequirementTemplate | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


class WorkflowMethod(Contract):
    steps: tuple[WorkflowStep, ...] = Field(min_length=1, max_length=12)
    rules: tuple[WorkflowRule, ...] = Field(min_length=1, max_length=64)

    @model_validator(mode="after")
    def unique(self) -> WorkflowMethod:
        if len({step.key for step in self.steps}) != len(self.steps):
            raise ValueError("Method local step keys must be unique")
        if len({rule.key for rule in self.rules}) != len(self.rules):
            raise ValueError("Material rule keys must be unique")
        prior: set[str] = set()
        for step in self.steps:
            if not set(step.depends_on) <= prior:
                raise ValueError(f"Step {step.key} dependencies must name preceding local steps")
            prior.add(step.key)
        return self


class WorkflowCheckCoverage(Contract):
    rule_key: Key
    check_key: Key
    profile_id: Key


class WorkflowChecks(Contract):
    coverage: tuple[WorkflowCheckCoverage, ...] = Field(min_length=1, max_length=100)


class WorkflowLimits(Contract):
    scope: Text
    effects: tuple[Literal["read", "write"], ...] = Field(min_length=1, max_length=2)
    stop_conditions: tuple[Text, ...] = Field(min_length=1, max_length=24)
    escalations: tuple[Text, ...] = Field(default=(), max_length=24)

    @model_validator(mode="after")
    def unique(self) -> WorkflowLimits:
        if len(set(self.effects)) != len(self.effects):
            raise ValueError("Requested effect classes must be unique")
        return self


class WorkflowDraft(Contract):
    format_version: Literal[1] = 1
    draft_id: Key
    digest: str = Field(default="", max_length=64)
    name: Key
    provider_object_id: Key
    base_method: CapabilityBindingRef | None = None
    outcome: WorkflowOutcome
    context: WorkflowContext
    method: WorkflowMethod
    checks: WorkflowChecks
    limits: WorkflowLimits
    preparation: PreparationTemplate
    question: Text | None = None

    @model_validator(mode="after")
    def seal(self) -> WorkflowDraft:
        calculated = workflow_draft_digest(self)
        if self.digest and self.digest != calculated:
            raise ValueError("Draft digest does not match its exact five-part proposal")
        object.__setattr__(self, "digest", calculated)
        if len(canonical_json(self.model_dump(mode="json")).encode()) > 192000:
            raise ValueError("Narrow the proposal to the bounded workflow authoring context")
        return self


def workflow_draft_digest(draft: WorkflowDraft) -> str:
    return hashlib.sha256(
        canonical_json(draft.model_dump(mode="json", exclude={"digest"})).encode()
    ).hexdigest()


class WorkflowApplicabilityReason(Contract):
    method: CapabilityBindingRef
    reason: Text
    source_refs: tuple[Key, ...] = Field(min_length=1, max_length=24)


class WorkflowSelection(Contract):
    status: Literal["applicable", "ambiguous", "no_applicable_method", "needs_review"]
    selection: CapabilityBindingRef | None = None
    alternatives: tuple[CapabilityBindingRef, ...] = Field(default=(), max_length=24)
    reasons: tuple[WorkflowApplicabilityReason, ...] = Field(default=(), max_length=24)

    @model_validator(mode="after")
    def coherent(self) -> WorkflowSelection:
        if self.status == "applicable" and self.selection is None:
            raise ValueError("An applicable method requires its exact issued reference")
        if self.status in {"ambiguous", "no_applicable_method"} and self.selection is not None:
            raise ValueError("Unresolved applicability must not select an executable method")
        if self.status == "ambiguous" and len(self.alternatives) < 2:
            raise ValueError("Ambiguous applicability must identify at least two issued methods")
        if self.status == "no_applicable_method" and self.alternatives:
            raise ValueError("No applicable method must not carry execution alternatives")
        if len(set(self.alternatives)) != len(self.alternatives):
            raise ValueError("Method alternatives must be unique")
        return self


def validate_workflow_selection(
    selection: WorkflowSelection, issued: tuple[CapabilityBindingRef, ...]
) -> WorkflowSelection:
    """Validate custody, never infer relevance from candidate count or confer authority."""
    visible = set(issued)
    proposed = set(selection.alternatives)
    if selection.selection is not None:
        proposed.add(selection.selection)
    if not proposed <= visible or any(reason.method not in visible for reason in selection.reasons):
        raise ValueError("Select only exact currently issued method references")
    explained = {reason.method for reason in selection.reasons}
    if not proposed <= explained:
        raise ValueError("Explain applicability against cited issued method metadata")
    return selection


class TrustedVerificationProfile(Contract):
    """Installed verifier meaning. Candidates may reference, but never define, this profile."""

    profile_id: Key
    tool: ToolRef
    pointer: Pointer
    expected: LiteralValue = Field(default_factory=lambda: LiteralValue(value=True))
    semantics: Text
    requires_resources: bool = True
    required_profiles: tuple[Key, ...] = Field(default=(), max_length=24)
    exact_write: ExactWriteReadback | None = Field(default=None, exclude_if=lambda v: v is None)

    @model_validator(mode="after")
    def scoped_exact_write(self) -> TrustedVerificationProfile:
        if self.exact_write is not None and (
            self.exact_write.write_tool == self.tool or not self.requires_resources
        ):
            raise ValueError(
                "An exact-write profile needs an independent tool and pinned resources"
            )
        return self


class WorkflowCompilerFeedback(Contract):
    path: Text
    code: Key
    message: Text
    correction: Text


class WorkflowReview(Contract):
    draft_id: Key
    draft_digest: Digest
    name: Key
    outcome: Text
    actions: tuple[Text, ...] = Field(min_length=1, max_length=4)
    boundary: Text
    question: Text | None = None
    sources: tuple[WorkflowSource, ...] = Field(min_length=1, max_length=64)


def project_workflow_review(draft: WorkflowDraft) -> WorkflowReview:
    """A deterministic review of the sealed draft, including every declared write effect."""
    steps = draft.method.steps
    # Group long methods instead of silently dropping steps or their material effects.
    width = max(1, (len(steps) + 3) // 4)
    actions = tuple(
        "; ".join(step.action for step in steps[start : start + width])
        for start in range(0, len(steps), width)
    )
    boundary = draft.limits.scope
    if "write" in draft.limits.effects:
        boundary += " Declared changes: " + "; ".join(step.action for step in steps)
    required = [
        r.decision.question
        for r in draft.method.rules
        if r.enforcement == "human_decision" and r.decision is not None
    ]
    if required:
        boundary += " Required requester approval: " + "; ".join(required)
    # Keep the same closed display bound even when verbose source proposals are grouped.
    if any(len(action) > 4000 for action in actions) or len(boundary) > 4000:
        raise ValueError("Shorten method actions and scope so every effect fits in the review")
    return WorkflowReview(
        draft_id=draft.draft_id,
        draft_digest=draft.digest,
        name=draft.name,
        outcome=draft.outcome.description,
        actions=actions,
        boundary=boundary,
        question=draft.question,
        sources=draft.context.sources,
    )


@dataclass(frozen=True)
class CompiledWorkflow:
    draft: WorkflowDraft
    recipe: PreparationRecipe
    review: WorkflowReview


@dataclass(frozen=True)
class WorkflowCompilation:
    compiled: CompiledWorkflow | None
    feedback: tuple[WorkflowCompilerFeedback, ...] = ()

    @property
    def ok(self) -> bool:
        return self.compiled is not None


@dataclass(frozen=True)
class WorkflowCanonicalDescriptions:
    inputs: tuple[str, ...]
    conditions: tuple[str, ...]
    exclusions: tuple[str, ...]


class _CanonicalDescriptionError(ValueError):
    def __init__(self, path: str, message: str):
        super().__init__(message)
        self.path = path


def canonical_workflow_descriptions(draft: WorkflowDraft) -> WorkflowCanonicalDescriptions:
    """Preserve all reviewed rules and limits within native capability paragraph bounds.

    The publication adapter reuses this exact projection. Packing is formatting only;
    it never summarizes, truncates or invents a company rule.
    """

    def paragraphs(path: str, label: str, values: tuple[str, ...]) -> tuple[str, ...]:
        packed: list[str] = []
        for value in values:
            if len(value) > 2000:
                raise _CanonicalDescriptionError(
                    path, f"{label}: shorten a description to at most 2,000 characters."
                )
            if packed and len(packed[-1]) + 1 + len(value) <= 2000:
                packed[-1] += "\n" + value
            else:
                packed.append(value)
        if len(packed) > 12:
            raise _CanonicalDescriptionError(
                path, f"{label}: narrow these descriptions to twelve 2,000-character paragraphs."
            )
        return tuple(packed)

    return WorkflowCanonicalDescriptions(
        inputs=paragraphs(
            "preparation.slots",
            "Named typed inputs",
            tuple(
                f"{slot.key}: {'list of ' if slot.many else ''}{slot.type}"
                + (f" ({slot.reference_kind})" if slot.reference_kind else "")
                + (
                    "; supplied by native issuance, not employee input"
                    if slot.key == "work_id"
                    else ("; required" if slot.required else "; optional")
                )
                for slot in draft.preparation.slots
            ),
        ),
        conditions=paragraphs(
            "context.applicability_and_rules",
            "Context applicability and method rules",
            (
                *draft.context.applicability,
                *(f"Rule: {rule.description}" for rule in draft.method.rules),
            ),
        ),
        exclusions=paragraphs(
            "context_and_limits",
            "Context exclusions and stop/escalation limits",
            (
                *draft.context.exclusions,
                *(f"Stop: {value}" for value in draft.limits.stop_conditions),
                *(f"Escalate: {value}" for value in draft.limits.escalations),
            ),
        ),
    )


def draft_step_key(draft: WorkflowDraft, local_step_key: str) -> str:
    return (
        "draft-step:"
        + hashlib.sha256(
            canonical_json([draft.draft_id, draft.digest, local_step_key]).encode()
        ).hexdigest()[:32]
    )


def _preserve_components(
    draft: WorkflowDraft,
    components: tuple[WorkflowComponent, ...],
    installed_profiles: dict[str, TrustedVerificationProfile],
) -> None:
    issued = {c.method: c for c in components}
    arguments = {
        (a.target_step, a.target_tool, a.argument_pointer): a.source
        for a in draft.preparation.slot_arguments
    }
    parent_slots = {s.key: s for s in draft.preparation.slots}
    handoffs = {canonical_json(h.model_dump(mode="json")) for h in draft.preparation.handoffs}
    offered = {
        coverage.check_key: installed_profiles[coverage.profile_id].exact_write
        for coverage in draft.checks.coverage
        if coverage.profile_id in installed_profiles
    }
    for step in draft.method.steps:
        if step.component is None:
            continue
        component = issued[step.component]
        template = component.preparation
        if template.maintenance is not None:
            raise ValueError("A maintained component needs its own explicit finite mandate")
        parent_decisions = tuple(r.decision for r in draft.method.rules if r.decision is not None)
        for decision in template.decision_requirements:
            mapped_decision = decision.model_copy(
                update={
                    "key": step.key + "::" + decision.key,
                    "basis_steps": tuple(step.key + "::" + k for k in decision.basis_steps),
                    "guarded_steps": tuple(step.key + "::" + k for k in decision.guarded_steps),
                }
            )
            if mapped_decision not in parent_decisions:
                raise ValueError(
                    "Preserve every component requester decision and exact result basis"
                )
        slots = {s.key: s for s in template.slots}
        mapped_slots: dict[str, str] = {}
        for argument in template.slot_arguments:
            key = step.key + "::" + argument.target_step
            actual = arguments.get((key, argument.target_tool, argument.argument_pointer))
            expected = argument.source
            if isinstance(expected, LiteralValue):
                if actual != expected:
                    raise ValueError("Preserve the component's exact literal tool arguments")
            elif (
                not isinstance(actual, SlotValue)
                or actual.field != expected.field
                or actual.slot not in parent_slots
                or parent_slots[actual.slot].model_dump(exclude={"key"})
                != slots[expected.slot].model_dump(exclude={"key"})
                or mapped_slots.setdefault(expected.slot, actual.slot) != actual.slot
            ):
                raise ValueError("Preserve component slot types and consistent case-input mapping")
        for handoff in template.handoffs:
            mapped = handoff.model_copy(
                update={
                    "source_step": step.key + "::" + handoff.source_step,
                    "target_step": step.key + "::" + handoff.target_step,
                }
            )
            if canonical_json(mapped.model_dump(mode="json")) not in handoffs:
                raise ValueError("Preserve every exact internal component handoff")
        for check in template.checks:
            resources = tuple(
                r.model_copy(update={"slot": mapped_slots.get(r.slot, r.slot)})
                for r in check.resources
            )
            dependencies = tuple(
                r.model_copy(update={"slot": mapped_slots.get(r.slot, r.slot)})
                for r in check.dependencies
            )
            expected_value = (
                check.expected.model_copy(
                    update={"slot": mapped_slots.get(check.expected.slot, check.expected.slot)}
                )
                if isinstance(check.expected, SlotValue)
                else check.expected
            )
            if not any(
                (c.tool, c.pointer, c.expected) == (check.tool, check.pointer, expected_value)
                and c.resources == resources
                and c.dependencies == dependencies
                and (check.exact_write is None or offered.get(c.key) == check.exact_write)
                for c in draft.preparation.checks
            ):
                raise ValueError("Preserve every original component completion predicate")


def validate_workflow_reuse(draft: WorkflowDraft) -> tuple[WorkflowCompilerFeedback, ...]:
    """Future-method representability is not a prerequisite for a useful current case."""
    feedback: list[WorkflowCompilerFeedback] = []

    def reject(path: str, code: str, message: str, correction: str) -> None:
        feedback.append(
            WorkflowCompilerFeedback(path=path, code=code, message=message, correction=correction)
        )

    # Future-use publication retains its exact existing capability description bounds.
    # These are its current semantic description bounds, not new execution/schema limits.
    def canonical_text(path: str, value: str) -> None:
        if len(value) > 2000:
            reject(
                path,
                "canonical_text_bound",
                "The reusable capability description allows at most 2,000 characters here.",
                "Shorten this description explicitly before saving for reuse; "
                "its meaning will not be truncated.",
            )

    def canonical_list(path: str, values: tuple[str, ...]) -> None:
        if len(values) > 12:
            reject(
                path,
                "canonical_list_bound",
                "The reusable capability description allows at most twelve entries here.",
                "Combine related descriptions or narrow the method before saving for reuse; "
                "no entry is dropped.",
            )
        for index, value in enumerate(values):
            canonical_text(f"{path}[{index}]", value)

    canonical_text("outcome.description", draft.outcome.description)
    canonical_list("outcome.outputs", draft.outcome.outputs)
    canonical_list("context.unknowns", draft.context.unknowns)
    canonical_text("limits.scope", draft.limits.scope)
    try:
        canonical_workflow_descriptions(draft)
    except _CanonicalDescriptionError as error:
        reject(
            error.path,
            "canonical_description_bound",
            str(error),
            "Narrow the reviewed descriptions explicitly; "
            "publication will preserve every rule and limit.",
        )
    for index, step in enumerate(draft.method.steps):
        canonical_text(f"method.steps[{index}].action", step.action)
        canonical_list(f"method.steps[{index}].inputs", step.inputs)
        canonical_list(f"method.steps[{index}].outputs", step.outputs)
    transfers: dict[tuple[str, str], list[str]] = {}
    for handoff in draft.preparation.handoffs:
        transfers.setdefault((handoff.source_step, handoff.target_step), []).append(
            f"{handoff.source_tool.tool_id} v{handoff.source_tool.version} "
            f"{handoff.output_pointer or '<root>'} -> "
            f"{handoff.target_tool.tool_id} v{handoff.target_tool.version} "
            f"{handoff.argument_pointer or '<root>'}"
        )
    if len(transfers) > 32:
        reject(
            "preparation.handoffs",
            "canonical_handoffs_bound",
            "The reusable capability allows at most 32 distinct step-to-step transfers.",
            "Narrow the method or reduce distinct handoff endpoints before saving for reuse.",
        )
    for (source, target), descriptions in transfers.items():
        canonical_text(f"preparation.handoffs.{source}->{target}", "; ".join(descriptions))
    return tuple(feedback)


def compile_workflow(
    draft: WorkflowDraft,
    *,
    tools: tuple[ToolDescription, ...],
    profiles: tuple[TrustedVerificationProfile, ...],
    draft_evidence_id: str,
    proposal_receipt_id: str | None = None,
    components: tuple[WorkflowComponent, ...] = (),
) -> WorkflowCompilation:
    """Validate a proposal and rewrite local keys for the common parameterized preparer.

    Compilation is deliberately insufficient for admission: native approval, source access,
    values and policy ceilings are checked by the existing host-owned preparation boundary.
    """
    feedback: list[WorkflowCompilerFeedback] = []

    def reject(path: str, code: str, message: str, correction: str) -> None:
        feedback.append(
            WorkflowCompilerFeedback(path=path, code=code, message=message, correction=correction)
        )

    # model_copy can skip Pydantic validation; do not trust a copied or changed draft digest.
    if draft.digest != workflow_draft_digest(draft):
        reject(
            "digest",
            "stale_draft",
            "The proposal changed after it was sealed.",
            "Create and review a new sealed draft before compiling it.",
        )
        return WorkflowCompilation(None, tuple(feedback))
    if draft.question is not None:
        reject(
            "question",
            "decision_required",
            draft.question,
            "Resolve this decision in the conversation, then review the revised exact draft.",
        )

    available = {tool.tool: tool for tool in tools}
    installed_profiles = {profile.profile_id: profile for profile in profiles}
    if len(available) != len(tools) or len(installed_profiles) != len(profiles):
        raise ValueError("Native discovered tools and verification profiles must be unique")
    try:
        expanded = expand_workflow_steps(draft, components)
        _preserve_components(draft, components, installed_profiles)
    except ValueError as error:
        reject(
            "method.steps",
            "invalid_component",
            str(error),
            "Use the issued component and preserve its checks, arguments and typed transfers.",
        )
        return WorkflowCompilation(None, tuple(feedback))
    local = {step.key: step for step in expanded}
    keys = {key: draft_step_key(draft, key) for key in local}
    for index, leaf in enumerate(expanded):
        for tool in leaf.tools:
            description = available.get(tool)
            if description is None:
                reject(
                    f"method.steps[{index}].tools",
                    "unavailable_tool",
                    f"{tool.tool_id} version {tool.version} is not currently installed.",
                    "Choose an exact discovered tool version, or state the unsupported operation.",
                )
            elif description.effect not in draft.limits.effects:
                reject(
                    "limits.effects",
                    "hidden_effect",
                    f"Step {leaf.key} uses a {description.effect} tool omitted from the review.",
                    "Declare the material effect and obtain a new review; "
                    "policy still controls permission.",
                )
    checks = {check.key: check for check in draft.preparation.checks}
    rules = {rule.key: rule for rule in draft.method.rules}
    covered_checks: dict[str, set[str]] = {}
    check_profiles: dict[str, str] = {}
    verified_writes = set()
    exact_checks = {}
    fixed_expectations = {}
    reference_slots = {
        slot.key for slot in draft.preparation.slots if slot.type == "reference" and not slot.many
    }
    for index, coverage in enumerate(draft.checks.coverage):
        path = f"checks.coverage[{index}]"
        check = checks.get(coverage.check_key)
        profile = installed_profiles.get(coverage.profile_id)
        if coverage.rule_key not in rules or check is None or profile is None:
            reject(
                path,
                "unknown_check_coverage",
                "Coverage must name a declared rule, check and installed profile.",
                "Use exact rule/check keys and a host-supplied trusted verification profile.",
            )
            continue
        if (
            coverage.check_key in check_profiles
            and check_profiles[coverage.check_key] != coverage.profile_id
        ):
            reject(
                path,
                "conflicting_verifier",
                "One completion check cannot change verification meaning.",
                "Use a distinct completion check for each installed verification profile.",
            )
        check_profiles[coverage.check_key] = coverage.profile_id
        offered = available.get(profile.tool)
        # A case-only identity bound to the verifier's sole authorized resource is
        # equivalent to the installed literal. Keep the resource selector so native
        # preparation still has to resolve and authorize that exact reference.
        scoped_identity = (
            proposal_receipt_id is not None
            and profile.pointer == "/native_id"
            and type(profile.expected.value) is str
            and profile.exact_write is None
            and profile.requires_resources
            and offered is not None
            and offered.effect == "read"
            and offered.resource_ids == (profile.expected.value,)
            and isinstance(check.expected, SlotValue)
            and check.expected.field == "native_id"
            and check.expected.slot in reference_slots
            and len(check.resources) == 1
            and (check.resources[0].slot, check.resources[0].field)
            == (check.expected.slot, "native_id")
        )
        matches_expected = scoped_identity or (
            isinstance(check.expected, LiteralValue)
            and canonical_json(check.expected.value) == canonical_json(profile.expected.value)
        )
        if (
            check.tool != profile.tool
            or check.pointer != profile.pointer
            or not matches_expected
            or (check.exact_write is not None and check.exact_write != profile.exact_write)
        ):
            reject(
                f"preparation.checks.{check.key}",
                "weakened_verifier",
                "The completion predicate differs from the trusted verification meaning.",
                f"Use {profile.tool.tool_id} v{profile.tool.version} "
                f"at {profile.pointer or '<root>'} "
                f"equal to {canonical_json(profile.expected.value)} ({profile.semantics}).",
            )
        elif profile.requires_resources and not check.resources:
            reject(
                f"preparation.checks.{check.key}.resources",
                "unbound_verifier",
                "The verifier must pin its reviewed output or source resources.",
                "Declare reference-slot resource selectors for this independent check.",
            )
        else:
            covered_checks.setdefault(coverage.rule_key, set()).add(coverage.check_key)
            if scoped_identity:
                fixed_expectations[check.key] = profile.expected
            if profile.exact_write is not None:
                verified_writes.add(profile.exact_write.write_tool)
                exact_checks[check.key] = profile.exact_write
    planned = {tool for step in expanded for tool in step.tools}
    missing_writers = {
        profile.exact_write.write_tool.tool_id
        for profile in profiles
        if profile.exact_write is not None
        and profile.exact_write.write_tool in planned - verified_writes
    }
    for tool_id in sorted(missing_writers):
        reject(
            "checks.coverage",
            "exact_readback_required",
            f"{tool_id} requires independent exact readback.",
            "Use the installed exact verification profile for this write before proposing it.",
        )
    used_profiles = set(check_profiles.values())
    for profile_id in used_profiles:
        profile = installed_profiles[profile_id]
        missing = set(profile.required_profiles) - used_profiles
        if missing:
            reject(
                "checks.coverage",
                "incomplete_verifier_coverage",
                f"The trusted profile {profile_id} also requires {', '.join(sorted(missing))}.",
                "Include every companion completion check required by the installed profile.",
            )
    for check_key in checks.keys() - check_profiles.keys():
        reject(
            f"preparation.checks.{check_key}",
            "untrusted_verifier",
            "Every completion check needs an installed verification meaning.",
            "Map the check to a host-supplied trusted profile; "
            "do not grade the candidate with its own claim.",
        )
    argument_targets = {
        f"{argument.target_step}:{argument.argument_pointer}"
        for argument in draft.preparation.slot_arguments
    }
    handoff_targets = {
        f"{handoff.source_step}->{handoff.target_step}:{handoff.argument_pointer}"
        for handoff in draft.preparation.handoffs
    }
    for rule in draft.method.rules:
        path = f"method.rules.{rule.key}"
        if rule.enforcement == "unsupported":
            reject(
                path,
                "unsupported_rule",
                rule.description,
                "Narrow the method or install an operation that supports this rule: "
                f"{rule.explanation}",
            )
        elif rule.enforcement == "human_decision":
            requirement = rule.decision
            if (
                requirement is None
                or requirement.key != rule.key
                or rule.target not in requirement.guarded_steps
                or not set((*requirement.basis_steps, *requirement.guarded_steps)) <= keys.keys()
            ):
                reject(
                    path,
                    "human_decision_required",
                    rule.description,
                    "Declare a requester decision with earlier result-basis steps and exact guarded steps.",
                )
        elif rule.enforcement == "argument" and rule.target not in argument_targets:
            reject(
                path,
                "unbound_rule",
                "This rule does not name a validated tool argument.",
                "Name its enforcement target as local_step:/argument_pointer "
                "and declare that slot argument.",
            )
        elif rule.enforcement == "handoff" and rule.target not in handoff_targets:
            reject(
                path,
                "unbound_rule",
                "This rule does not name a declared typed handoff.",
                "Name its enforcement target as source_step->target_step:/argument_pointer.",
            )
        elif rule.enforcement == "check" and rule.target not in covered_checks.get(rule.key, set()):
            reject(
                path,
                "unbound_rule",
                "This rule is not covered by its trusted completion check.",
                "Name the exact check key and map this rule to its installed verification profile.",
            )
        if rule.enforcement != "human_decision" and rule.decision is not None:
            reject(
                path,
                "unexpected_decision",
                rule.description,
                "Only a human_decision rule carries a decision requirement.",
            )

    def rewrite(key: str, path: str) -> str:
        if key not in keys:
            reject(
                path,
                "unknown_step",
                f"Local step {key} is not declared.",
                "Use a declared local step key from this method.",
            )
            return key
        return keys[key]

    handoffs = tuple(
        item.model_copy(
            update={
                "source_step": rewrite(
                    item.source_step, f"preparation.handoffs[{index}].source_step"
                ),
                "target_step": rewrite(
                    item.target_step, f"preparation.handoffs[{index}].target_step"
                ),
            }
        )
        for index, item in enumerate(draft.preparation.handoffs)
    )
    arguments = tuple(
        item.model_copy(
            update={
                "target_step": rewrite(
                    item.target_step, f"preparation.slot_arguments[{index}].target_step"
                )
            }
        )
        for index, item in enumerate(draft.preparation.slot_arguments)
    )
    steps = tuple(
        PursuitBoundStep(
            local_step_key=step.key,
            proposal_receipt_id=proposal_receipt_id,
            draft_digest=draft.digest,
            key=keys[step.key],
            tools=step.tools,
        )
        if proposal_receipt_id is not None
        else DraftBoundStep(
            local_step_key=step.key,
            draft_evidence_id=draft_evidence_id,
            draft_digest=draft.digest,
            key=keys[step.key],
            tools=step.tools,
        )
        for step in expanded
    )
    declared_decisions = tuple(
        rule.decision
        for rule in draft.method.rules
        if rule.enforcement == "human_decision" and rule.decision is not None
    )
    if (
        draft.preparation.decision_requirements
        and draft.preparation.decision_requirements != declared_decisions
    ):
        reject(
            "preparation.decision_requirements",
            "unbound_decision",
            "Decision declarations must match the reviewed method rules.",
            "Declare each required requester decision in its human_decision rule.",
        )
    decisions = tuple(
        rule.model_copy(
            update={
                "basis_steps": tuple(
                    rewrite(k, "method.rules." + rule.key) for k in rule.basis_steps
                ),
                "guarded_steps": tuple(
                    rewrite(k, "method.rules." + rule.key) for k in rule.guarded_steps
                ),
            }
        )
        for rule in declared_decisions
    )
    template = draft.preparation.model_copy(
        update={
            "checks": tuple(
                check.model_copy(
                    update={
                        "expected": fixed_expectations.get(check.key, check.expected),
                        "exact_write": exact_checks.get(check.key, check.exact_write),
                    }
                )
                for check in draft.preparation.checks
            ),
            "handoffs": handoffs,
            "slot_arguments": arguments,
            "decision_requirements": decisions,
            "step_requirements": workflow_step_requirements(expanded, keys),
        }
    )
    # Resolve pointers separately to return the exact editable proposal path on failure.
    pointer_checks = [
        (f"preparation.checks[{index}].pointer", check.tool, "output_schema_json", check.pointer)
        for index, check in enumerate(template.checks)
    ]
    pointer_checks += [
        (
            f"preparation.slot_arguments[{index}].argument_pointer",
            item.target_tool,
            "input_schema_json",
            item.argument_pointer,
        )
        for index, item in enumerate(template.slot_arguments)
    ]
    for index, item in enumerate(template.handoffs):
        pointer_checks.extend(
            (
                (
                    f"preparation.handoffs[{index}].output_pointer",
                    item.source_tool,
                    "output_schema_json",
                    item.output_pointer,
                ),
                (
                    f"preparation.handoffs[{index}].argument_pointer",
                    item.target_tool,
                    "input_schema_json",
                    item.argument_pointer,
                ),
            )
        )
    for path, tool, schema_field, pointer in pointer_checks:
        description = available.get(tool)
        if description is None:
            continue  # The exact unavailable tool is already reported above.
        try:
            PreparationSchemaValidation.schema_at(
                json.loads(getattr(description, schema_field)), pointer
            )
        except (ValueError, KeyError, TypeError) as error:
            reject(
                path,
                "invalid_pointer",
                f"{pointer or '<root>'}: {error}",
                f"Choose a declared {schema_field.removesuffix('_json')} "
                f"field from {tool.tool_id} v{tool.version}.",
            )
    if not feedback:
        try:
            validate_preparation(template=template, steps=steps, available=available)
        except (ValueError, KeyError, TypeError) as error:
            reject(
                "preparation",
                "incompatible_preparation",
                str(error),
                "Correct the exact tool/step, value type, transfer shape or order "
                "using discovered schemas.",
            )
    if feedback:
        return WorkflowCompilation(None, tuple(feedback))
    try:
        review = project_workflow_review(draft)
    except ValueError as error:
        reject(
            "method.steps",
            "review_too_long",
            str(error),
            "Shorten each employee-facing action without dropping a material effect.",
        )
        return WorkflowCompilation(None, tuple(feedback))
    return WorkflowCompilation(
        CompiledWorkflow(draft, PreparationRecipe(template=template, step_bindings=steps), review)
    )
