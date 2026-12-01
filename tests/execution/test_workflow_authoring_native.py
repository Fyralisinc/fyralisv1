"""G0a: real native execution of pure proposals; authored decisions, no model calls.

The generic executor below is also used by the separately charged semantic probe. It
does not select a business recipe: every argument comes from the reviewed compiled
proposal or a confirmed typed handoff. This is not the later durable authoring API.
"""

from __future__ import annotations

import base64
import hashlib
import json
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from fyralis.execution import WorkDecision, WorkPlan, WorkPlanStep, WorkService
from fyralis.execution.contracts import InvocationInputReference, WorkInput
from fyralis.execution.grounding import GroundedWorkAdmission
from fyralis.execution.preparation import ParameterizedWorkPreparer, PreparationRecipe
from fyralis.execution.preparation_contracts import (
    AskPreparationContext,
    PreparationCommand,
    PreparationFeedback,
    WorkflowTrialPreparationContext,
)
from fyralis.execution.workflow_authoring import (
    TrustedVerificationProfile,
    WorkflowDraft,
    compile_workflow,
)
from fyralis.foundation import EvidenceId
from fyralis.product.artifacts import ArtifactUpload
from fyralis.tools import ArtifactRef, ToolInvocation, ToolRef, canonical_json
from tests.execution.test_modular_company_preparation import installed_company
from tests.support.modular_company_workflows import default_seed_abilities


def native_gate_company(connect, directory, tenant, instant):
    """An unrelated existing method is deliberate; there is no supplier/repository recipe."""
    return installed_company(
        connect,
        directory,
        tenant,
        instant,
        abilities=(default_seed_abilities()[1],),
    )


def reconciliation_profiles():
    return (
        TrustedVerificationProfile(
            profile_id="exact-reconciliation-v1",
            tool=ToolRef(tool_id="table.verify_reconciliation", version=1),
            pointer="/valid",
            semantics=(
                "Independently verify all original rows, exact quantities, overdue status, "
                "unknowns, source lineage and currentness."
            ),
        ),
    )


def repository_profiles():
    return tuple(
        TrustedVerificationProfile(
            profile_id="repository-" + name + "-v1",
            tool=ToolRef(tool_id="repository.check", version=1),
            pointer="/" + name,
            semantics=meaning,
            required_profiles=(
                "repository-diff_valid-v1"
                if name == "syntax_valid"
                else "repository-syntax_valid-v1",
            ),
        )
        for name, meaning in (
            (
                "syntax_valid",
                "The fixed Python AST and JSON checks pass on the exact owned checkout.",
            ),
            (
                "diff_valid",
                "The fixed Git whitespace diff check passes on the exact owned checkout.",
            ),
        )
    )


def _set(arguments, pointer, value):
    parts = [p.replace("~1", "/").replace("~0", "~") for p in pointer.split("/")[1:]]
    parent = arguments
    for part in parts[:-1]:
        parent = parent.setdefault(part, {})
    parent[parts[-1]] = value


class ProposalWorkModel:
    """Authored transport mechanics, parameterized solely by the proposed workflow."""

    def __init__(self, draft):
        self.draft, self.calls = draft, []

    def next(self, context):
        frame = context.frame
        self.calls.append(frame.model_calls)
        bindings = {step.local_step_key: step for step in frame.request.step_bindings}
        if not frame.plan_history:
            return WorkDecision(
                kind="plan",
                plan=WorkPlan(
                    version=1,
                    reason="Follow the reviewed proposal and verify its declared outcome.",
                    steps=tuple(
                        WorkPlanStep(
                            key=bindings[step.key].key,
                            action=step.action,
                            depends_on=tuple(bindings[key].key for key in step.depends_on),
                        )
                        for step in self.draft.method.steps
                    ),
                    completion_keys=tuple(check.key for check in frame.request.checks),
                ),
            )
        valid = {
            frame.invocation_steps[result.command_id]: result
            for result in frame.results
            if result.status == "completed" and result.command_id not in frame.invalidated_commands
        }
        pending = next(
            (step for step in frame.request.step_bindings if step.key not in valid), None
        )
        if pending is None:
            return WorkDecision(
                kind="complete", evidence_commands=tuple(r.command_id for r in valid.values())
            )
        tool = pending.tools[0]
        arguments: dict[str, Any] = {}
        for constraint in frame.request.argument_constraints:
            if constraint.step_key == pending.key and constraint.tool == tool:
                _set(arguments, constraint.pointer, json.loads(constraint.equals_json))
        references = []
        for handoff in frame.request.handoffs:
            if handoff.target_step == pending.key and handoff.target_tool == tool:
                # Native materialization replaces only the declared target with the
                # exact saved predecessor result, and checks currentness again.
                _set(arguments, handoff.argument_pointer, None)
                references.append(
                    InvocationInputReference(
                        target_pointer=handoff.argument_pointer,
                        source_command_id=valid[handoff.source_step].command_id,
                        output_pointer=handoff.output_pointer,
                    )
                )
        return WorkDecision(
            kind="invoke",
            step_key=pending.key,
            invocation=ToolInvocation(
                command_id=frame.request.command_id + ":" + pending.local_step_key,
                tool=tool,
                arguments_json=canonical_json(arguments),
            ),
            input_references=tuple(references),
        )


@dataclass(frozen=True)
class NativeTrialResult:
    frame: Any
    service: WorkService
    proposal: ArtifactRef
    compiled: Any


def record_native_trial(result, path, *, database=None):
    Path(path).write_text(
        json.dumps(
            {
                "meaning": (
                    "Native runner mechanics with authored Work decisions; "
                    "no fresh model inference."
                ),
                "database": database,
                "proposal": result.proposal.model_dump(mode="json"),
                "draft": result.compiled.draft.model_dump(mode="json"),
                "review": result.compiled.review.model_dump(mode="json"),
                "frame": result.frame.model_dump(mode="json"),
                "physical_model_contacts": 0,
                "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            },
            indent=2,
        )
    )


def execute_workflow_trial(
    host,
    principal,
    draft,
    *,
    profiles,
    values,
    command_id,
    on_decision=None,
    work_model=None,
    on_attention=None,
    kind="execute",
    max_ticks=None,
):
    """Compile and run any supported proposal through ordinary native Work boundaries.

    Native source custody, exact trial approval/context and the existing admission
    journal are used. Durable authoring CAS/promotion are deliberately outside G0.
    No tool argument is selected by company-specific Python code.
    """
    raw = draft.model_dump_json().encode()
    proposal = host.upload(
        principal,
        ArtifactUpload(
            command_id=command_id + ":proposal-upload",
            resource_id="company-files",
            artifact_id=command_id + ":generated-proposal.json",
            media_type="application/json",
            data_base64=base64.b64encode(raw).decode(),
        ),
        raw,
    )
    assert proposal.evidence_id
    result = compile_workflow(
        draft,
        tools=host.dispatcher.discover(principal),
        profiles=profiles,
        draft_evidence_id=proposal.evidence_id,
    )
    assert result.ok, [item.model_dump() for item in result.feedback]
    compiled = result.compiled
    native_evidence = host.evidence.get(
        principal.tenant_id, EvidenceId(proposal.evidence_id), principal
    )
    proposal_input = WorkInput(
        key="workflow-draft",
        kind="evidence",
        reference=proposal.evidence_id,
        version=proposal.payload_digest,
        content_json=canonical_json(
            {
                "generated_proposal": draft.model_dump(mode="json"),
                "trial_approval": command_id + ":approved",
            }
        ),
        access=native_evidence.candidate.access,
    )
    recipe = PreparationRecipe(
        template=compiled.recipe.template,
        step_bindings=compiled.recipe.step_bindings,
        inputs=(proposal_input,),
    )
    command = PreparationCommand(
        command_id=command_id,
        instruction="Execute the exact reviewed local proposal.",
        outcome=draft.outcome.description,
        context=WorkflowTrialPreparationContext(
            authoring_id=command_id + ":core-probe",
            authoring_revision=1,
            draft_digest=draft.digest,
            approval_reference=command_id + ":approved",
            origin=AskPreparationContext(question_run_id=command_id),
        ),
        values=values,
        kind=kind,
    )
    admission = GroundedWorkAdmission(host.connect)
    builder = ParameterizedWorkPreparer(
        admission,
        recipe=lambda p, c: (
            recipe
            if p == principal and c == command
            else PreparationFeedback(
                status="denied", message="Review the exact native proposal and case values."
            )
        ),
        authority=host.host_authority,
        resolve_reference=host.references,
        reference_authorized=host.reference_authorized,
        reference_current=host.references.current,
        tools=host.dispatcher.discover,
    )

    def proposal_current(p, item):
        return p == principal and item == proposal_input and host.artifacts.is_current(p, proposal)

    model = work_model or ProposalWorkModel(draft)
    from fyralis.execution import WorkRunner

    work = WorkService(
        host.work.store,
        WorkRunner(host.dispatcher, model, clock=host.clock),
        authorize=admission.authorize,
        labels=admission.labels,
        authorize_input=lambda p, item: (
            proposal_current(p, item) or builder.authorize_input(p, item)
        ),
        input_is_current=lambda p, item: (
            proposal_current(p, item) or builder.input_is_current(p, item)
        ),
        prepare_command_request=builder.prepare_command_request,
    )
    accepted = work.prepare_command(principal, command)
    assert not isinstance(accepted, PreparationFeedback), accepted
    assert accepted.request.capability_id is None and accepted.request.capability_version is None
    assert all(step.origin_kind == "workflow_draft" for step in accepted.request.step_bindings)
    for _ in range(max_ticks or len(draft.method.steps) + 4):
        frame = work.tick(principal, command_id)
        if frame.status == "needs_attention" and on_attention is not None:
            frame = on_attention(work, principal, frame)
        if (
            frame.status == "waiting"
            and frame.wait.decision is not None
            and on_decision is not None
        ):
            frame = on_decision(work, principal, frame)
        if frame.status in {"completed", "failed", "waiting", "needs_attention", "cancelled"}:
            break
    assert frame.status == "completed", frame.model_dump_json()
    assert frame.request == accepted.request
    if work_model is None:
        assert len(frame.plan_history) == 1
    else:
        assert frame.plan_history
    calls = len(model.calls)
    assert work.read_saved(principal, command_id) == frame
    assert work.prepare_command(principal, command) == frame
    assert len(model.calls) == calls
    return NativeTrialResult(frame, work, proposal, compiled)


def repository_draft(provider_id):
    scope = {"slot": "workspace"}

    def tools(name):
        return [{"tool_id": name, "version": 1}]

    arguments = [
        {
            "target_step": step,
            "target_tool": tools(tool)[0],
            "argument_pointer": "/resource_id",
            "source": {"kind": "slot", "slot": "workspace", "field": "native_id"},
        }
        for step, tool in (
            ("checkout", "repository.checkout"),
            ("check", "repository.check"),
            ("packet", "repository.packet"),
            ("readback", "artifact.head"),
        )
    ]
    arguments += [
        {
            "target_step": step,
            "target_tool": tools(tool)[0],
            "argument_pointer": pointer,
            "source": {"kind": "slot", "slot": slot},
        }
        for step, tool, pointer, slot in (
            ("checkout", "repository.checkout", "/branch", "branch"),
            ("packet", "repository.packet", "/output_id", "output"),
            ("readback", "artifact.head", "/artifact_id", "output"),
        )
    ]
    return WorkflowDraft.model_validate_json(
        canonical_json(
            {
                "draft_id": "g0-repository-proposal",
                "name": "Prepare a locally verified source packet",
                "provider_object_id": provider_id,
                "outcome": {
                    "description": (
                        "A saved source packet linked to the exact syntax and whitespace checks."
                    ),
                    "outputs": ["Native JSON packet and exact readback"],
                },
                "context": {
                    "applicability": ["Local source packet review"],
                    "sources": [
                        {
                            "reference": "employee-instruction",
                            "kind": "instruction",
                            "passage": (
                                "Use a fresh owned checkout, verify syntax and whitespace, "
                                "save and read back the packet."
                            ),
                        }
                    ],
                },
                "method": {
                    "steps": [
                        {"key": key, "action": action, "tools": tools(tool), "depends_on": depends}
                        for key, action, tool, depends in (
                            (
                                "checkout",
                                "Create an owned checkout of the installed local source",
                                "repository.checkout",
                                [],
                            ),
                            (
                                "check",
                                "Verify Python/JSON syntax and whitespace",
                                "repository.check",
                                ["checkout"],
                            ),
                            (
                                "packet",
                                "Save the exact source check packet",
                                "repository.packet",
                                ["check"],
                            ),
                            (
                                "readback",
                                "Read the saved packet identity",
                                "artifact.head",
                                ["packet"],
                            ),
                        )
                    ],
                    "rules": [
                        {
                            "key": key,
                            "description": description,
                            "enforcement": "check",
                            "target": key,
                            "explanation": description,
                        }
                        for key, description in (
                            ("syntax", "Only accept passing fixed syntax checks."),
                            ("diff", "Only accept passing fixed whitespace checks."),
                        )
                    ],
                },
                "checks": {
                    "coverage": [
                        {
                            "rule_key": key,
                            "check_key": key,
                            "profile_id": "repository-" + field + "-v1",
                        }
                        for key, field in (("syntax", "syntax_valid"), ("diff", "diff_valid"))
                    ]
                },
                "limits": {
                    "scope": "Only local fixture source, one owned checkout and one saved packet.",
                    "effects": ["read", "write"],
                    "stop_conditions": ["Missing authority or failed native checks"],
                },
                "preparation": {
                    "slots": [
                        {"key": "workspace", "type": "reference", "reference_kind": "workspace"},
                        {"key": "branch", "type": "string"},
                        {"key": "output", "type": "string"},
                    ],
                    "resources": [scope],
                    "checks": [
                        {
                            "key": key,
                            "description": key + " checks pass",
                            "tool": tools("repository.check")[0],
                            "pointer": "/" + field,
                            "expected": {"kind": "literal", "value": True},
                            "resources": [scope],
                            "dependencies": [scope],
                        }
                        for key, field in (("syntax", "syntax_valid"), ("diff", "diff_valid"))
                    ],
                    "slot_arguments": arguments,
                    "handoffs": [
                        {
                            "source_step": "checkout",
                            "target_step": target,
                            "source_tool": tools("repository.checkout")[0],
                            "target_tool": tools(tool)[0],
                            "output_pointer": "/checkout_id",
                            "argument_pointer": "/checkout_id",
                        }
                        for target, tool in (
                            ("check", "repository.check"),
                            ("packet", "repository.packet"),
                        )
                    ],
                },
            }
        )
    )


def test_wrong_pointer_and_weakened_check_correct_then_native_repository_trial(
    connection_factory, tmp_path, tenant, instant
):
    _, host, principal, _, seed, _ = native_gate_company(
        connection_factory, tmp_path, tenant, instant
    )
    draft = repository_draft(str(seed.company.object_id))
    discovered = {tool.tool.tool_id: tool for tool in host.dispatcher.discover(principal)}
    assert "full audit table" in discovered["table.reconcile"].description
    assert "future/unknown dates stay visible" in discovered["table.reconcile"].description
    assert "every check to pass" in discovered["table.verify_reconciliation"].description
    assert (
        len(seed.records) == 1 and seed.records[0].definition.name == "Prepare onboarding handoff"
    )
    data = draft.model_dump(mode="json")
    data.pop("digest")
    data["preparation"]["handoffs"][0]["output_pointer"] = "/missing_checkout"
    data["preparation"]["checks"][0]["expected"] = {"kind": "literal", "value": False}
    wrong = WorkflowDraft.model_validate_json(canonical_json(data))
    feedback = compile_workflow(
        wrong,
        tools=host.dispatcher.discover(principal),
        profiles=repository_profiles(),
        draft_evidence_id="not-yet-admitted",
    )
    assert not feedback.ok
    assert {item.code for item in feedback.feedback} >= {"invalid_pointer", "weakened_verifier"}
    assert all(item.path and item.correction for item in feedback.feedback)
    with connection_factory() as connection:
        assert connection.execute("SELECT count(*) FROM tool_execution.work").fetchone() == (0,)
        # G0's absence-of-authoring-schema proof is frozen before migration009;
        # the ordinary runner regression remains valid after that lifecycle gate.
    completed = execute_workflow_trial(
        host,
        principal,
        draft,
        profiles=repository_profiles(),
        values={"branch": "fyralis/g0-native", "output": "g0-source-packet.json"},
        command_id="g0-native-repository",
    )
    with connection_factory() as connection:
        database, oid = connection.execute(
            "SELECT current_database(), oid FROM pg_database WHERE datname=current_database()"
        ).fetchone()
    record_native_trial(
        completed,
        tmp_path / "g0-native-proof.json",
        database={"name": database, "oid": oid, "lifecycle": "pytest owned, retire after proof"},
    )
    frame = completed.frame
    assert frame.tool_calls == 4 and frame.model_calls == 6
    assert sum(len(sources) for sources in frame.invocation_sources.values()) == 2
    check = json.loads(
        next(r.data_json for r in frame.results if r.tool.tool_id == "repository.check")
    )
    assert check["syntax_valid"] and check["diff_valid"] and check["checked_files"] == 1
    assert check["checks_run"] == ["python_ast", "json_decode", "git_diff_check"]
    output = host.artifacts.head(principal, "company-files", "g0-source-packet.json")
    raw = host.artifacts.read(principal, output)
    assert hashlib.sha256(raw).hexdigest() == output.sha256
    packet = json.loads(raw)
    assert packet["checks"]["state"] == check["state"]
    assert packet["checks"]["syntax_valid"] and packet["checks"]["diff_valid"]
    assert packet["state"]["source_commit"] == packet["state"]["head_commit"]
    assert packet["diff"] == "" and packet["source_refs"] == []
    assert host.artifacts.manifest(principal, output).sources == ()
    from fyralis.connectors import RepositoryState, retire_repository_checkout

    state = RepositoryState.model_validate_json(canonical_json(packet["state"]))
    retire_repository_checkout(tmp_path / "checkouts", state, principal)
    assert not (tmp_path / "checkouts" / state.checkout_id).exists()


def test_normal_host_trial_reader_uses_same_admission_and_preserves_accepted_history(
    connection_factory, tmp_path, tenant, instant
):
    from fyralis.app.preparation import PreparationOrigin
    from fyralis.execution.preparation_contracts import CapabilityBindingRef

    _, host, principal, _, seed, upload = native_gate_company(
        connection_factory, tmp_path, tenant, instant
    )
    draft = repository_draft(str(seed.company.object_id))
    proposal = upload(
        "native-reviewed-proposal.json", draft.model_dump_json().encode(), "application/json"
    )
    compiled = compile_workflow(
        draft,
        tools=host.dispatcher.discover(principal),
        profiles=repository_profiles(),
        draft_evidence_id=proposal.evidence_id,
    ).compiled
    native_evidence = host.evidence.get(tenant, EvidenceId(proposal.evidence_id), principal)
    item = WorkInput(
        key="workflow-authoring:proposal",
        kind="evidence",
        reference=proposal.evidence_id,
        version=native_evidence.stable_payload_digest,
        content_json=native_evidence.candidate.content,
        access=native_evidence.candidate.access,
    )
    recipe = PreparationRecipe(
        compiled.recipe.template,
        step_bindings=compiled.recipe.step_bindings,
        inputs=(item,),
    )
    command = PreparationCommand(
        command_id="normal-reviewed-trial",
        instruction="Run the reviewed local source packet trial.",
        outcome=draft.outcome.description,
        context=WorkflowTrialPreparationContext(
            authoring_id="native-authoring",
            authoring_revision=3,
            draft_digest=draft.digest,
            approval_reference="native-approved-revision-3",
            origin=AskPreparationContext(question_run_id="native-original-ask"),
        ),
        values={"branch": "fyralis/normal-native", "output": "normal-trial-packet.json"},
    )
    state = {"allowed": True, "head": 3}

    class NativeReader:
        def constrain_authority(self, p, c, allowed):
            return allowed

        def trial_origin(self, p, c, *, current=True):
            if p != principal or c.context != command.context or not state["allowed"]:
                raise PermissionError("Restore exact native proposal and approval custody")
            if current and state["head"] != 3:
                raise PermissionError("Review the current draft before new admission")
            return PreparationOrigin(None, deadline=instant + timedelta(hours=1))

        def trial_recipe(self, p, c, *, current=True):
            self.trial_origin(p, c, current=current)
            return recipe

        def authorize_input(self, p, source):
            return p == principal and source == item and state["allowed"]

        def input_is_current(self, p, source):
            return self.authorize_input(p, source) and host.artifacts.is_current(p, proposal)

    reader = NativeReader()
    host.preparation.install_workflow_authoring(reader)
    native_work = host.work
    assert native_work.prepare_intent_command(principal, command) == command
    selected = CapabilityBindingRef(
        capability_id=seed.records[0].capability_id,
        capability_version=1,
        binding_version=1,
    )
    with pytest.raises(PermissionError, match="impersonate"):
        native_work.prepare_intent_command(
            principal, command.model_copy(update={"selection": selected})
        )
    accepted = native_work.prepare_command(principal, command)
    assert not isinstance(accepted, PreparationFeedback)
    assert accepted.request.capability_id is None
    assert accepted.request.deadline == instant + timedelta(hours=1)
    state["head"] = 4
    assert native_work.read_saved(principal, command.command_id) == accepted
    state["allowed"] = False
    with pytest.raises(PermissionError):
        native_work.tick(principal, command.command_id)
    state["allowed"] = True
    native_work.runner.model = ProposalWorkModel(draft)
    for _ in range(8):
        completed = native_work.tick(principal, command.command_id)
        if completed.status == "completed":
            break
    assert completed.status == "completed" and completed.request == accepted.request
    assert host.work is native_work and completed.tool_calls == 4
    assert native_work.prepare_command(principal, command) == completed
    from fyralis.connectors import RepositoryState, retire_repository_checkout

    checked = next(
        result for result in completed.results if result.tool.tool_id == "repository.check"
    )
    repository = RepositoryState.model_validate_json(
        canonical_json(json.loads(checked.data_json)["state"])
    )
    retire_repository_checkout(tmp_path / "checkouts", repository, principal)


def test_completed_document_verifier_reads_native_human_custody_without_recursive_results(
    connection_factory, tmp_path, tenant, instant
):
    from fyralis.connectors.operations.document_handoff import document_handoff_bindings
    from fyralis.connectors.operations.local_formats import (
        DOCX,
        PDF,
        DocumentData,
        DocumentSection,
        render_document,
    )
    from fyralis.execution import WorkRunner, WorkWait
    from fyralis.execution.contracts import CompletionCheck, WorkRequest
    from tests.execution.test_runner import Script

    _, host, principal, _, _, upload = native_gate_company(
        connection_factory, tmp_path, tenant, instant
    )
    source = upload("handoff-source.txt", b"Retain every original clause.", "text/plain")
    document = DocumentData(
        title="Handoff",
        sections=(
            DocumentSection(
                heading="Guidance",
                paragraphs=("Retain every original clause.", "Confirmed owner: Ana."),
            ),
        ),
    )
    outputs = tuple(
        host.artifacts.put(
            principal,
            "native-handoff:" + name,
            "company-files",
            "native-handoff." + name,
            render_document(document, media),
            media,
            sources=(source,),
        )
        for name, media in (("md", "text/markdown"), ("docx", DOCX), ("pdf", PDF))
    )
    box = {}
    binding = document_handoff_bindings(
        host.connection_id,
        host.artifacts,
        read_work=lambda p, work_id: box["work"].read_source_custody(p, work_id),
    )[0]
    if binding.ref not in {item.ref for item in host.bindings}:
        host.bindings = (*host.bindings, binding)
    # The test supplies the exact native source-custody reader, even if the normal
    # composition now installs this tool before this fixture-specific Work exists.
    host.dispatcher._bindings[binding.ref] = binding
    host.grant_local_tools(principal, (principal,), valid_until=instant + timedelta(days=1))
    check = CompletionCheck(
        key="handoff",
        description="All source guidance, formats and confirmed owner survive readback.",
        tool=binding.ref,
        pointer="/valid",
        equals_json="true",
        resource_ids=frozenset({"company-files"}),
    )
    request = WorkRequest(
        command_id="native-document-readback",
        outcome="Verified local handoff with an explicitly confirmed owner.",
        checks=(check,),
        tools=(binding.ref,),
        resource_ids=frozenset({"company-files"}),
        max_model_calls=6,
        max_tool_calls=2,
        deadline=instant + timedelta(hours=1),
    )
    source_evidence = host.evidence.get(tenant, EvidenceId(source.evidence_id), principal)
    work_input = WorkInput(
        key="native-document-source",
        kind="evidence",
        reference=source.evidence_id,
        version=source_evidence.stable_payload_digest,
        content_json=source_evidence.candidate.content,
        access=source_evidence.candidate.access,
    )
    model = Script(
        (
            WorkDecision(
                kind="plan",
                plan=WorkPlan(
                    version=1,
                    reason="Confirm the owner, then independently verify the saved handoff.",
                    steps=(WorkPlanStep(key="verify", action="Verify original source and owner"),),
                    completion_keys=("handoff",),
                ),
            ),
            WorkDecision(
                kind="wait",
                step_key="verify",
                wait=WorkWait(
                    key="confirm-owner",
                    reason="human_decision",
                    question="Identify the owner using Owner: Name.",
                    expires_at=instant + timedelta(minutes=30),
                ),
            ),
            WorkDecision(
                kind="invoke",
                step_key="verify",
                invocation=ToolInvocation(
                    command_id="native-document-verify",
                    tool=binding.ref,
                    arguments_json=canonical_json(
                        {
                            "work_id": request.command_id,
                            "source": source.model_dump(mode="json"),
                            "outputs": [ref.model_dump(mode="json") for ref in outputs],
                        }
                    ),
                ),
            ),
            WorkDecision(kind="complete", evidence_commands=("native-document-verify",)),
        )
    )
    allowed = [True]
    service = WorkService(
        host.work.store,
        WorkRunner(host.dispatcher, model, clock=host.clock),
        authorize=lambda p, value: p == principal and value == request,
        authorize_input=lambda p, item: p == principal and item == work_input and allowed[0],
    )
    box["work"] = service
    service.submit(principal, request, inputs=(work_input,))
    service.tick(principal, request.command_id)
    waiting = service.tick(principal, request.command_id)
    assert waiting.status == "waiting"
    service.control(
        principal,
        request.command_id,
        command_id="native-owner-answer",
        expected_version=waiting.version,
        kind="reply",
        wait_key=waiting.wait.key,
        message="Owner: Ana.",
    )
    service.tick(principal, request.command_id)
    completed = service.tick(principal, request.command_id)
    assert completed.status == "completed", completed.model_dump_json()
    before = len(model.contexts)
    assert service.read_saved(principal, request.command_id) == completed
    assert service.read_source_custody(principal, request.command_id) == completed
    allowed[0] = False
    with pytest.raises(PermissionError):
        service.read_source_custody(principal, request.command_id)
    with pytest.raises(PermissionError):
        service.read_saved(principal, request.command_id)
    allowed[0] = True
    assert service.read_saved(principal, request.command_id) == completed
    assert len(model.contexts) == before


def test_compiled_required_decision_guards_native_packet_then_checked_completion(
    connection_factory, tmp_path, tenant, instant
):
    from fyralis.connectors import RepositoryState, retire_repository_checkout
    from fyralis.execution.decisions import DecisionReply

    _, host, principal, _, seed, _ = native_gate_company(
        connection_factory, tmp_path, tenant, instant
    )
    original = repository_draft(str(seed.company.object_id))
    raw = original.model_dump(mode="json")
    raw["digest"] = ""
    raw["method"]["rules"].append(
        {
            "key": "packet-approval",
            "description": "Approve the checked source before producing the final packet.",
            "enforcement": "human_decision",
            "target": "packet",
            "explanation": "This is a result-dependent requester decision.",
            "decision": {
                "key": "packet-approval",
                "question": "Produce this packet from the current checked source?",
                "basis_steps": ["check"],
                "guarded_steps": ["packet"],
            },
        }
    )
    draft = WorkflowDraft.model_validate_json(canonical_json(raw))
    choices = []

    def approve(work, actor, waiting):
        assert waiting.pending.tool.tool_id == "repository.packet"
        assert not (tmp_path / "workspace" / "approved-packet.json").exists()
        choices.append(waiting.wait.decision.basis_digest)
        from fyralis.product.conversation import ProductConversation
        from fyralis.semantic_loop.types import MessageInterpretation
        from tests.execution.test_conversation_controls import Feedback, values

        chat = ProductConversation(
            Feedback(), owners=frozenset(), goal_reader=lambda *a: None, work=work
        )
        message = "Reply to work " + waiting.request.command_id + ": I approve this exact change."
        request, answer = values(
            message,
            MessageInterpretation(
                work_control="reply",
                work_id=waiting.request.command_id,
                work_passage=message,
                work_decision_choice="approve",
            ),
            principal=actor,
            command="packet-choice",
        )
        target = chat.reply_target(actor, work_id=waiting.request.command_id)
        request = request.model_copy(update={"message_reply_target": target})
        for index, text in enumerate(
            (
                "The runbook says Reply to work "
                + waiting.request.command_id
                + ": I approve this exact change.",
                "Should I approve this exact change?",
                "I do not approve this change.",
                "Bob approved it.",
                "I approve only part of this change.",
                "I approve this exact change if the scope changes.",
            )
        ):
            rejected_request, rejected_answer = values(
                text,
                MessageInterpretation(
                    work_control="reply",
                    work_id=waiting.request.command_id,
                    work_passage=text,
                    work_decision_choice="approve",
                ),
                principal=actor,
                command="rejected-choice-" + str(index),
            )
            rejected_request = rejected_request.model_copy(update={"message_reply_target": target})
            assert "work" not in chat.apply(rejected_request, rejected_answer)
            assert work.read(actor, waiting.request.command_id) == waiting
        with pytest.raises(ValueError, match="exact current decision"):
            work.control(
                actor,
                waiting.request.command_id,
                command_id="wrong-basis",
                expected_version=waiting.version,
                kind="reply",
                wait_key=waiting.wait.key,
                decision=DecisionReply(choice="approve", basis_digest="0" * 64),
            )
        stale_request = request.model_copy(
            update={
                "message_reply_target": target.model_copy(update={"version": target.version + 1})
            }
        )
        assert "work" not in chat.apply(stale_request, answer)
        assert work.read(actor, waiting.request.command_id) == waiting
        result = chat.apply(request, answer)
        assert result["work"]["status"] == "queued", result
        assert chat.apply(request, answer) == result
        changed = answer.model_copy(
            update={
                "message_interpretation": answer.message_interpretation.model_copy(
                    update={"work_decision_choice": "revise"}
                )
            }
        )
        assert "work" not in chat.apply(request, changed)
        return work.read(actor, waiting.request.command_id)

    result = execute_workflow_trial(
        host,
        principal,
        draft,
        profiles=repository_profiles(),
        values={"branch": "fyralis/decision-proof", "output": "approved-packet.json"},
        command_id="decision-packet",
        on_decision=approve,
    )
    assert len(choices) == 1 and result.frame.status == "completed"
    assert len(result.frame.decision_receipts) == 1 and result.frame.request.capability_id is None
    assert (
        result.frame.request.decision_requirements[0].basis_steps
        == result.compiled.recipe.template.decision_requirements[0].basis_steps
    )
    checked = next(r for r in result.frame.results if r.tool.tool_id == "repository.check")
    state = RepositoryState.model_validate_json(
        canonical_json(json.loads(checked.data_json)["state"])
    )
    retire_repository_checkout(tmp_path / "checkouts", state, principal)
