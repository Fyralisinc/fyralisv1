"""The authoring core proposes and checks methods without inventing canonical identity."""

import json

import pytest
from pydantic import ValidationError

from fyralis.execution.preparation_contracts import (
    ArgumentHandoff,
    CapabilityBindingRef,
    CompletionCheckTemplate,
    LiteralValue,
    PreparationSlot,
    PreparationTemplate,
    ResourceSelector,
    SlotArgument,
    SlotValue,
)
from fyralis.execution.workflow_authoring import (
    TrustedVerificationProfile,
    WorkflowApplicabilityReason,
    WorkflowCheckCoverage,
    WorkflowChecks,
    WorkflowCompilation,
    WorkflowContext,
    WorkflowDraft,
    WorkflowLimits,
    WorkflowMethod,
    WorkflowOutcome,
    WorkflowRule,
    WorkflowSelection,
    WorkflowSource,
    WorkflowStep,
    canonical_workflow_descriptions,
    compile_workflow,
    project_workflow_review,
    validate_workflow_reuse,
    validate_workflow_selection,
)
from fyralis.tools import ToolDescription, ToolRef

RECONCILE = ToolRef(tool_id="table.reconcile", version=1)
VERIFY = ToolRef(tool_id="table.verify_reconciliation", version=1)


def _tool(ref, effect, input_schema, output_schema):
    return ToolDescription(
        tool=ref,
        description=ref.tool_id,
        effect=effect,
        connection_id="local",
        input_schema_json=json.dumps(input_schema),
        output_schema_json=json.dumps(output_schema),
    )


TOOLS = (
    _tool(
        RECONCILE,
        "write",
        {
            "type": "object",
            "properties": {"received_column": {"type": "string"}},
            "required": ["received_column"],
            "additionalProperties": False,
        },
        {
            "type": "object",
            "properties": {
                "rows": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {"count": {"type": "integer"}},
                    },
                }
            },
        },
    ),
    _tool(
        VERIFY,
        "read",
        {"type": "object", "properties": {}},
        {
            "type": "object",
            "properties": {"valid": {"type": "boolean"}},
            "required": ["valid"],
            "additionalProperties": False,
        },
    ),
)
PROFILE = TrustedVerificationProfile(
    profile_id="reconciliation-v1",
    tool=VERIFY,
    pointer="/valid",
    semantics="Independent complete-row reconciliation against exact source revisions.",
)


def draft(**changes):
    value = WorkflowDraft(
        draft_id="native-draft-1",
        name="Supplier exceptions",
        provider_object_id="Alpen",
        outcome=WorkflowOutcome(
            description="Find unaccepted overdue quantities.", outputs=("Exceptions report",)
        ),
        context=WorkflowContext(
            applicability=("Orders and receipt tables with an explicit reporting time",),
            sources=(
                WorkflowSource(
                    reference="employee-message-1",
                    kind="instruction",
                    passage="Count accepted quantity.",
                ),
            ),
        ),
        method=WorkflowMethod(
            steps=(
                WorkflowStep(
                    key="reconcile",
                    action="Compare orders with accepted receipts.",
                    tools=(RECONCILE,),
                ),
                WorkflowStep(
                    key="verify",
                    action="Check every report row against its sources.",
                    tools=(VERIFY,),
                    depends_on=("reconcile",),
                ),
            ),
            rules=(
                WorkflowRule(
                    key="accepted",
                    description="Use accepted quantities.",
                    enforcement="argument",
                    target="reconcile:/received_column",
                    explanation="The installed reconciler accepts a column selector.",
                ),
            ),
        ),
        checks=WorkflowChecks(
            coverage=(
                WorkflowCheckCoverage(
                    rule_key="accepted", check_key="complete", profile_id=PROFILE.profile_id
                ),
            )
        ),
        limits=WorkflowLimits(
            scope="Create a local report only.",
            effects=("read", "write"),
            stop_conditions=("Stop on inaccessible or changed input.",),
        ),
        preparation=PreparationTemplate(
            slots=(PreparationSlot(key="report", type="reference", reference_kind="artifact"),),
            resources=(ResourceSelector(slot="report"),),
            checks=(
                CompletionCheckTemplate(
                    key="complete",
                    description="Verify reconciliation.",
                    tool=VERIFY,
                    pointer="/valid",
                    expected=LiteralValue(value=True),
                    resources=(ResourceSelector(slot="report"),),
                ),
            ),
            slot_arguments=(
                SlotArgument(
                    target_step="reconcile",
                    target_tool=RECONCILE,
                    argument_pointer="/received_column",
                    source=LiteralValue(value="accepted_quantity"),
                ),
            ),
        ),
    )
    if changes:
        return WorkflowDraft.model_validate({**value.model_dump(), **changes, "digest": ""})
    return value


def compile_candidate(value):
    return compile_workflow(
        value, tools=TOOLS, profiles=(PROFILE,), draft_evidence_id="native-evidence-1"
    )


def reuse_candidate(value):
    feedback = validate_workflow_reuse(value)
    return WorkflowCompilation(None, feedback) if feedback else compile_candidate(value)


def test_alp_644_scoped_reference_compiles_to_the_installed_issue_predicate():
    candidate = draft()
    check = candidate.preparation.checks[0].model_copy(
        update={
            "pointer": "/native_id",
            "expected": SlotValue(slot="report", field="native_id"),
        }
    )
    candidate = draft(preparation=candidate.preparation.model_copy(update={"checks": (check,)}))
    offered = TOOLS[-1].model_copy(
        update={
            "resource_ids": ("100",),
            "output_schema_json": '{"type":"object","properties":{"native_id":{"type":"string"}}}',
        }
    )
    profile = PROFILE.model_copy(
        update={"pointer": "/native_id", "expected": LiteralValue(value="100")}
    )

    def compile_scoped(tool, receipt="alp-644-draft"):
        return compile_workflow(
            candidate,
            tools=(TOOLS[0], tool),
            profiles=(profile,),
            draft_evidence_id="alp-644-evidence",
            proposal_receipt_id=receipt,
        )

    compiled = compile_scoped(offered)
    assert compiled.ok, compiled.feedback
    (effective,) = compiled.compiled.recipe.template.checks
    assert effective.expected == profile.expected and effective.resources == check.resources
    assert candidate.preparation.checks == (check,)
    for invalid in (
        compile_scoped(offered, receipt=None),
        compile_scoped(offered.model_copy(update={"resource_ids": ("101",)})),
        compile_scoped(offered.model_copy(update={"resource_ids": ("100", "101")})),
    ):
        assert not invalid.ok and any(row.code == "weakened_verifier" for row in invalid.feedback)


def test_five_parts_compile_to_existing_recipe_without_canonical_capability():
    candidate = draft()
    result = compile_candidate(candidate)
    assert result.ok and result.compiled is not None
    recipe = result.compiled.recipe
    assert recipe.selection is None
    assert len(recipe.step_bindings) == 2
    assert all(step.origin_kind == "workflow_draft" for step in recipe.step_bindings)
    assert all(step.draft_digest == candidate.digest for step in recipe.step_bindings)
    assert not hasattr(recipe.step_bindings[0], "capability_id")
    assert recipe.template.slot_arguments[0].target_step == recipe.step_bindings[0].key
    assert candidate.preparation.slot_arguments[0].target_step == "reconcile"
    assert result.compiled.review.draft_digest == candidate.digest
    assert WorkflowDraft.model_validate_json(candidate.model_dump_json()) == candidate


def test_wrong_pointer_gives_editable_path_then_explicit_correction_compiles():
    candidate = draft()
    old = candidate.preparation.slot_arguments[0]
    mistaken = draft(
        preparation=candidate.preparation.model_copy(
            update={
                "slot_arguments": (
                    old.model_copy(update={"argument_pointer": "/received_quantity"}),
                ),
            }
        )
    )
    result = compile_candidate(mistaken)
    assert not result.ok
    pointer = next(item for item in result.feedback if item.code == "invalid_pointer")
    assert pointer.path == "preparation.slot_arguments[0].argument_pointer"
    assert "declared" in pointer.correction
    assert compile_candidate(candidate).ok
    assert mistaken.digest != candidate.digest


def test_export_revision_guard_requires_destination_evidence():
    from fyralis.connectors.operations.workbench import (
        ArtifactDestination,
        ArtifactExport,
        ArtifactHead,
        DestinationState,
        ExportReceipt,
    )
    from fyralis.tools import ArtifactOutput

    head = ToolRef(tool_id="artifact.head", version=1)
    export = ToolRef(tool_id="artifact.export", version=1)
    destination = ToolRef(tool_id="artifact.destination", version=1)
    available = (
        *TOOLS,
        _tool(head, "read", ArtifactHead.model_json_schema(), ArtifactOutput.model_json_schema()),
        _tool(
            export,
            "write",
            ArtifactExport.model_json_schema(),
            ExportReceipt.model_json_schema(),
        ),
        _tool(
            destination,
            "read",
            ArtifactDestination.model_json_schema(),
            DestinationState.model_json_schema(),
        ),
    )
    original = draft()
    method = original.method.model_copy(
        update={
            "steps": (
                *original.method.steps,
                WorkflowStep(key="source", action="Read the managed artifact.", tools=(head,)),
                WorkflowStep(
                    key="destination",
                    action="Read the destination revision.",
                    tools=(destination,),
                ),
                WorkflowStep(
                    key="export",
                    action="Export to a local file.",
                    tools=(export,),
                    depends_on=("source", "destination"),
                ),
            )
        }
    )
    source = ArgumentHandoff(
        source_step="source",
        source_tool=head,
        output_pointer="/artifacts/0",
        target_step="export",
        target_tool=export,
        argument_pointer="/source",
    )
    wrong = source.model_copy(
        update={
            "output_pointer": "/artifacts/0/sha256",
            "argument_pointer": "/expected_sha256",
        }
    )
    params = original.preparation
    malformed = draft(
        method=method,
        preparation=params.model_copy(
            update={
                "handoffs": (source, wrong),
            }
        ),
    )
    result = compile_workflow(
        malformed, tools=available, profiles=(PROFILE,), draft_evidence_id="native-evidence-1"
    )
    assert not result.ok
    assert any("destination" in item.message for item in result.feedback)

    corrected = draft(
        method=method,
        preparation=params.model_copy(
            update={
                "handoffs": (
                    source,
                    wrong.model_copy(
                        update={
                            "source_step": "destination",
                            "source_tool": destination,
                            "output_pointer": "/sha256",
                        }
                    ),
                ),
            }
        ),
    )
    assert compile_workflow(
        corrected, tools=available, profiles=(PROFILE,), draft_evidence_id="native-evidence-1"
    ).ok


def test_model_cannot_make_wrong_report_pass_by_selecting_false_or_untrusted_check():
    candidate = draft()
    check = candidate.preparation.checks[0]
    weak = draft(
        preparation=candidate.preparation.model_copy(
            update={
                "checks": (check.model_copy(update={"expected": LiteralValue(value=False)}),),
            }
        )
    )
    result = compile_candidate(weak)
    assert not result.ok
    feedback = next(item for item in result.feedback if item.code == "weakened_verifier")
    assert "equal to true" in feedback.correction
    assert compile_candidate(candidate).ok
    unmapped = draft(
        checks=WorkflowChecks(
            coverage=(
                WorkflowCheckCoverage(
                    rule_key="accepted",
                    check_key="complete",
                    profile_id="model-made-profile",
                ),
            )
        )
    )
    assert "untrusted_verifier" in {item.code for item in compile_candidate(unmapped).feedback}


def test_review_has_exact_digest_and_preserves_all_actions_and_material_effects():
    candidate = draft()
    review = project_workflow_review(candidate)
    assert review.draft_digest == candidate.digest
    assert len(review.actions) == 2
    assert "Declared changes" in review.boundary
    assert all(step.action in review.boundary for step in candidate.method.steps)
    changed = candidate.model_copy(update={"name": "Changed without new review"})
    assert compile_candidate(changed).feedback[0].code == "stale_draft"
    with pytest.raises(ValidationError, match="digest"):
        WorkflowDraft.model_validate({**candidate.model_dump(), "name": "Changed"})


def test_unavailable_tool_hidden_effect_and_unsupported_rule_remain_actionable_gaps():
    candidate = draft()
    missing = compile_workflow(
        candidate, tools=TOOLS[1:], profiles=(PROFILE,), draft_evidence_id="native-evidence-1"
    )
    assert "unavailable_tool" in {item.code for item in missing.feedback}
    hidden = draft(limits=candidate.limits.model_copy(update={"effects": ("read",)}))
    assert "hidden_effect" in {item.code for item in compile_candidate(hidden).feedback}
    unsupported_rule = candidate.method.rules[0].model_copy(
        update={
            "enforcement": "unsupported",
            "explanation": "Consignment filtering is not installed.",
        }
    )
    unsupported = draft(method=candidate.method.model_copy(update={"rules": (unsupported_rule,)}))
    feedback = compile_candidate(unsupported).feedback
    assert any(
        item.code == "unsupported_rule" and "Consignment" in item.correction for item in feedback
    )


def test_selection_does_not_choose_lone_unrelated_method_and_rejects_unissued_refs():
    issued = CapabilityBindingRef(
        capability_id="onboarding", capability_version=1, binding_version=1
    )
    none = WorkflowSelection(status="no_applicable_method")
    assert validate_workflow_selection(none, (issued,)) == none
    proposed = WorkflowSelection(status="applicable", selection=issued)
    with pytest.raises(ValueError, match="cited"):
        validate_workflow_selection(proposed, (issued,))
    explained = proposed.model_copy(
        update={
            "reasons": (
                WorkflowApplicabilityReason(
                    method=issued,
                    reason="The request asks for onboarding handoffs.",
                    source_refs=("issued-method:onboarding",),
                ),
            )
        }
    )
    assert validate_workflow_selection(explained, (issued,)) == explained
    with pytest.raises(ValueError, match="issued"):
        validate_workflow_selection(explained, ())


def test_step_dependencies_are_explicit_and_ordered_before_compilation():
    candidate = draft()
    with pytest.raises(ValidationError, match="preceding"):
        WorkflowMethod(steps=tuple(reversed(candidate.method.steps)), rules=candidate.method.rules)


def test_installed_verifier_can_require_companion_coverage_and_unresolved_question_blocks_trial():
    candidate = draft()
    profile = PROFILE.model_copy(update={"required_profiles": ("source-current-v1",)})
    result = compile_workflow(
        candidate, tools=TOOLS, profiles=(profile,), draft_evidence_id="native-evidence-1"
    )
    feedback = next(item for item in result.feedback if item.code == "incomplete_verifier_coverage")
    assert "source-current-v1" in feedback.message
    unresolved = draft(question="Which reporting timezone should apply?")
    assert any(item.code == "decision_required" for item in compile_candidate(unresolved).feedback)


def test_structural_rules_use_native_bindings_without_unrelated_verifier_coverage():
    candidate = draft()
    (original,) = candidate.method.rules
    check_rule = original.model_copy(
        update={
            "key": "source_verified",
            "enforcement": "check",
            "target": candidate.preparation.checks[0].key,
        }
    )
    (coverage,) = candidate.checks.coverage
    revised = draft(
        method=candidate.method.model_copy(update={"rules": (original, check_rule)}),
        checks=candidate.checks.model_copy(
            update={
                "coverage": (coverage.model_copy(update={"rule_key": check_rule.key}),),
            }
        ),
    )
    assert not compile_candidate(revised).feedback
    bad_binding = original.model_copy(update={"target": "reconcile:/missing"})
    invalid = draft(
        method=candidate.method.model_copy(update={"rules": (bad_binding, check_rule)}),
        checks=revised.checks,
    )
    assert any(item.code == "unbound_rule" for item in compile_candidate(invalid).feedback)


def test_check_rule_requires_its_exact_covered_check_not_an_unrelated_positive_predicate():
    candidate = draft()
    check_rule = candidate.method.rules[0].model_copy(
        update={"enforcement": "check", "target": "another_check"}
    )
    revised = draft(method=candidate.method.model_copy(update={"rules": (check_rule,)}))
    assert any(item.code == "unbound_rule" for item in compile_candidate(revised).feedback)


@pytest.mark.parametrize(
    "part,update,path,code",
    (
        ("outcome", {"description": "x" * 2001}, "outcome.description", "canonical_text_bound"),
        (
            "outcome",
            {"outputs": tuple(f"Output {i}" for i in range(13))},
            "outcome.outputs",
            "canonical_list_bound",
        ),
        (
            "context",
            {"exclusions": tuple(f"Excluded case {i} " + "x" * 1900 for i in range(13))},
            "context_and_limits",
            "canonical_description_bound",
        ),
        (
            "limits",
            {
                "stop_conditions": tuple(f"Stop {i} " + "x" * 1900 for i in range(13)),
                "escalations": ("Ask the owner.",),
            },
            "context_and_limits",
            "canonical_description_bound",
        ),
    ),
)
def test_future_use_feedback_preserves_canonical_description_bounds(part, update, path, code):
    original = draft()
    value = draft(**{part: getattr(original, part).model_copy(update=update)})
    assert compile_candidate(value).ok
    result = reuse_candidate(value)
    assert not result.ok
    assert any(item.path == path and item.code == code for item in result.feedback)
    # The employee/provider can explicitly narrow the proposal and run the same compiler.
    assert reuse_candidate(original).ok


def test_future_use_step_action_and_input_descriptions_fit_canonical_publication():
    original = draft()
    first, second = original.method.steps
    step = first.model_copy(
        update={"action": "x" * 2001, "inputs": tuple(f"Input {i}" for i in range(13))}
    )
    value = draft(method=original.method.model_copy(update={"steps": (step, second)}))
    feedback = reuse_candidate(value).feedback
    assert any(item.path == "method.steps[0].action" for item in feedback)
    assert any(item.path == "method.steps[0].inputs" for item in feedback)
    assert reuse_candidate(original).ok


def test_future_use_preserves_64_slots_and_bounds_grouped_canonical_transfer_descriptions():
    original = draft()
    slots = (
        *original.preparation.slots,
        *(PreparationSlot(key=f"input-{i}", type="string", required=False) for i in range(63)),
    )
    many_inputs = draft(preparation=original.preparation.model_copy(update={"slots": slots}))
    result = reuse_candidate(many_inputs)
    assert result.ok and len(result.compiled.recipe.template.slots) == 64
    inputs = canonical_workflow_descriptions(many_inputs).inputs
    assert len(inputs) <= 12 and all(len(value) <= 2000 for value in inputs)
    assert all(f"{slot.key}: {slot.type}" in "\n".join(inputs) for slot in slots)
    transfers = tuple(
        ArgumentHandoff(
            source_step="reconcile",
            target_step="verify",
            source_tool=RECONCILE,
            target_tool=VERIFY,
            output_pointer="/" + "x" * 490,
            argument_pointer="/" + str(i) + "y" * 488,
        )
        for i in range(3)
    )
    too_long = draft(preparation=original.preparation.model_copy(update={"handoffs": transfers}))
    assert any(
        item.path == "preparation.handoffs.reconcile->verify"
        and item.code == "canonical_text_bound"
        for item in reuse_candidate(too_long).feedback
    )
    assert reuse_candidate(original).ok


def test_future_use_reports_input_descriptions_only_when_packed_canonical_bounds_are_exceeded():
    original = draft()
    slots = (
        *original.preparation.slots,
        *(
            PreparationSlot(
                key=f"input-{i}-" + "x" * 190,
                type="reference",
                reference_kind="r" * 200,
                required=False,
            )
            for i in range(63)
        ),
    )
    candidate = draft(preparation=original.preparation.model_copy(update={"slots": slots}))
    assert any(
        item.path == "preparation.slots" and item.code == "canonical_description_bound"
        for item in reuse_candidate(candidate).feedback
    )
    assert reuse_candidate(original).ok


def test_canonical_descriptions_pack_full_rules_and_limits_without_truncation():
    original = draft()
    candidate = draft(
        limits=original.limits.model_copy(
            update={
                "stop_conditions": tuple(f"Stop condition {i}." for i in range(12)),
                "escalations": ("Ask the owner.",),
            }
        ),
        context=original.context.model_copy(
            update={
                "exclusions": tuple(f"Excluded case {i}." for i in range(13)),
            }
        ),
    )
    description = canonical_workflow_descriptions(candidate)
    assert compile_candidate(candidate).ok
    assert len(description.exclusions) <= 12
    assert all(len(value) <= 2000 for value in description.exclusions)
    assert all(value in "\n".join(description.exclusions) for value in candidate.context.exclusions)
    assert all(
        f"Stop: {value}" in "\n".join(description.exclusions)
        for value in candidate.limits.stop_conditions
    )
    assert "Escalate: Ask the owner." in "\n".join(description.exclusions)
    assert "Rule: Use accepted quantities." in "\n".join(description.conditions)


def test_requester_decision_compiles_to_bound_guard_and_is_visible_in_review():
    from fyralis.execution.decisions import DecisionRequirementTemplate

    base = draft()
    approval = WorkflowRule(
        key="approval",
        description="Accept the current reconciled result.",
        enforcement="human_decision",
        target="verify",
        explanation="The requester decides on this exact result.",
        decision=DecisionRequirementTemplate(
            key="approval",
            question="Accept this reconciled report?",
            basis_steps=("reconcile",),
            guarded_steps=("verify",),
        ),
    )
    candidate = WorkflowDraft.model_validate(
        {
            **base.model_dump(),
            "digest": "",
            "method": {**base.method.model_dump(), "rules": (*base.method.rules, approval)},
        }
    )
    result = compile_candidate(candidate)
    assert result.ok, result.feedback
    recipe = result.compiled.recipe
    decision = recipe.template.decision_requirements[0]
    assert decision.basis_steps == (recipe.step_bindings[0].key,)
    assert decision.guarded_steps == (recipe.step_bindings[1].key,)
    assert "Accept this reconciled report?" in result.compiled.review.boundary
    missing = approval.model_copy(update={"decision": None})
    denied = compile_candidate(
        WorkflowDraft.model_validate(
            {
                **base.model_dump(),
                "digest": "",
                "method": {**base.method.model_dump(), "rules": (*base.method.rules, missing)},
            }
        )
    )
    assert not denied.ok and any(f.code == "human_decision_required" for f in denied.feedback)


def test_one_off_case_does_not_require_future_method_description_bounds():
    original = draft()
    case = draft(
        outcome=original.outcome.model_copy(
            update={"description": "A useful current case. " + "x" * 2100}
        )
    )
    result = compile_candidate(case)
    assert result.ok, result.feedback
    assert result.compiled.recipe.selection is None
    assert result.compiled.draft.outcome.description == case.outcome.description


def test_installed_exact_readback_is_required_and_survives_compilation():
    from fyralis.execution.preparation_contracts import BoundStep, ExactWriteReadback, ReadbackField
    from fyralis.execution.workflow_authoring import WorkflowComponent

    relation = ExactWriteReadback(
        write_tool=RECONCILE,
        fields=(
            ReadbackField(
                source="result", source_pointer="/identity", readback_pointer="/identity"
            ),
            ReadbackField(
                source="arguments", source_pointer="/received_column", readback_pointer="/column"
            ),
        ),
    )
    stricter = PROFILE.model_copy(update={"profile_id": "exact-effect", "exact_write": relation})
    writer, reader = TOOLS
    output = json.loads(writer.output_schema_json)
    output["properties"]["identity"] = {"type": "string"}
    written = writer.model_copy(update={"output_schema_json": json.dumps(output)})
    output = json.loads(reader.output_schema_json)
    output["properties"].update(identity={"type": "string"}, column={"type": "string"})
    read = reader.model_copy(update={"output_schema_json": json.dumps(output)})
    original = draft()

    def compile_pair(candidate, tool=read):
        return compile_workflow(
            candidate,
            tools=(written, tool),
            profiles=(PROFILE, stricter),
            draft_evidence_id="exact-shape",
        )

    weak = compile_pair(original)
    assert weak.compiled is None and "exact_readback_required" in {f.code for f in weak.feedback}
    wire = original.model_dump(mode="json")
    wire["digest"] = ""
    wire["checks"]["coverage"][0]["profile_id"] = stricter.profile_id
    proposal = WorkflowDraft.model_validate_json(json.dumps(wire))
    accepted = compile_pair(proposal)
    assert accepted.compiled is not None, accepted.feedback
    assert accepted.compiled.recipe.template.checks[0].exact_write == relation

    child = accepted.compiled.recipe
    component = WorkflowComponent(
        method=CapabilityBindingRef(capability_id="child", capability_version=1, binding_version=1),
        name="Recorded reconciliation",
        outcome="Verify the saved reconciliation.",
        source_refs=("employee-message-1",),
        steps=tuple(
            BoundStep(
                capability_id="child",
                capability_version=1,
                local_step_key=step.local_step_key,
                key=step.key,
                tools=step.tools,
            )
            for step in child.step_bindings
        ),
        preparation=child.template,
    )
    composed = proposal.model_dump(mode="json")
    composed["digest"] = ""
    composed["method"]["steps"] = [
        {
            "key": "reuse",
            "action": "Reuse the verified child.",
            "component": component.method.model_dump(mode="json"),
        },
    ]
    composed["method"]["rules"][0]["target"] = (
        "reuse::" + component.steps[0].key + ":/received_column"
    )
    composed["preparation"]["slot_arguments"][0]["target_step"] = "reuse::" + component.steps[0].key

    def compose_candidate():
        return compile_workflow(
            WorkflowDraft.model_validate_json(json.dumps(composed)),
            tools=(written, read),
            profiles=(PROFILE, stricter),
            draft_evidence_id="combined",
            components=(component,),
        )

    combined = compose_candidate()
    assert combined.ok, combined.feedback
    assert combined.compiled.recipe.template.checks[0].exact_write == relation
    composed["checks"]["coverage"][0]["profile_id"] = PROFILE.profile_id
    weakened = compose_candidate()
    assert weakened.compiled is None and weakened.feedback[0].code == "invalid_component"

    foreign = compile_pair(proposal, read.model_copy(update={"connection_id": "other"}))
    assert foreign.compiled is None and "same scoped account" in foreign.feedback[0].message

    wire["method"]["steps"][1]["depends_on"] = []
    early = compile_pair(WorkflowDraft.model_validate_json(json.dumps(wire)))
    assert early.compiled is None and "must depend on its write step" in early.feedback[0].message
