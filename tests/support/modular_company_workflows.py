"""Three local, data-authored procedures for the ordinary company installation gate.

Only the WorkModel is authored. Files, table arithmetic, document readback, fixed Git
checks, typed handoffs, authority and work journals use the actual installed tools.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from typing import Any, cast

from fyralis.app.capability_execution import StepTool
from fyralis.app.work_artifacts import WorkArtifactService
from fyralis.execution import WorkDecision, WorkPlan, WorkPlanStep, WorkWait
from fyralis.execution.contracts import InvocationInputReference, WorkContext
from fyralis.execution.preparation_contracts import (
    ArgumentHandoff,
    CompletionCheckTemplate,
    LiteralValue,
    MaintenanceTemplate,
    PreparationSlot,
    PreparationTemplate,
    ResourceSelector,
    SlotArgument,
    SlotValue,
)
from fyralis.foundation import Contract
from fyralis.semantic_loop.capabilities import CapabilityDefinition, CapabilityStep
from fyralis.semantic_loop.learning_assessment import LearningObservation
from fyralis.tools import (
    ToolBinding,
    ToolContext,
    ToolInvocation,
    ToolRef,
    ToolResource,
    canonical_json,
)
from fyralis.tools.artifacts import ArtifactRef
from tests.support.modular_company_seed import SeedAbility, SeededCompany


def tool(identity: str) -> ToolRef:
    return ToolRef(tool_id=identity, version=1)


HEAD, EXTRACT, RENDER = tool("artifact.head"), tool("document.extract"), tool("document.render")
RECONCILE, VERIFY = tool("table.reconcile"), tool("table.verify_reconciliation")
CHECKOUT, CHECK, PACKET = (
    tool("repository.checkout"),
    tool("repository.check"),
    tool("repository.packet"),
)
RELEASE_VERIFY = tool("fixture.release.verify")
ONBOARDING_VERIFY = tool("fixture.onboarding.verify")
SCOPE = ResourceSelector(slot="workspace")
PLACEHOLDER = LearningObservation(
    entry_version_id="fixture:replaced-by-native-source", quote="fixture"
)


def _definition(name, outcome, actions):
    return CapabilityDefinition(
        name=name,
        outcome=outcome,
        conditions=("Use exact current artifacts and explicit human decisions.",),
        exclusions=("No external provider calls or independent performance claim.",),
        steps=tuple(
            CapabilityStep(key=key, action=action, role="Company preparer", support=(PLACEHOLDER,))
            for key, action, _ in actions
        ),
    )


def _handoff(source, target, source_tool, target_tool, output, argument):
    return ArgumentHandoff(
        source_step=source,
        target_step=target,
        source_tool=source_tool,
        target_tool=target_tool,
        output_pointer=output,
        argument_pointer=argument,
    )


def default_seed_abilities() -> tuple[SeedAbility, ...]:
    """Only the workspace is grounded; artifact names are procedure data, not request routes."""
    slot = PreparationSlot(key="workspace", type="reference", reference_kind="workspace")
    expiry = PreparationSlot(key="ends_at", type="datetime")
    maintenance = MaintenanceTemplate(
        subjects=(SCOPE,), ends_at_slot="ends_at", fresh_for_seconds=3600, max_repairs=8
    )
    supplier = (
        ("orders", "Read current purchase orders", HEAD),
        ("receipts", "Read current goods receipts", HEAD),
        ("reconcile", "Reconcile exact ordered and accepted quantities", RECONCILE),
        ("verify", "Independently verify arithmetic, coverage and overdue classification", VERIFY),
    )
    onboarding = (
        ("source", "Read the current onboarding source", HEAD),
        ("extract", "Read the source document text", EXTRACT),
        ("docx", "Produce a source-linked Word handoff", RENDER),
        ("read_docx", "Read the saved Word handoff", EXTRACT),
        ("pdf", "Produce a source-linked PDF handoff", RENDER),
        ("read_pdf", "Read the saved PDF handoff", EXTRACT),
        ("markdown", "Produce a source-linked Markdown handoff", RENDER),
        ("read_markdown", "Read the saved Markdown handoff", EXTRACT),
        ("verify", "Verify saved handoffs against source and explicit owner", ONBOARDING_VERIFY),
    )
    release = (
        ("finding", "Read the current F-77 fix requirement", HEAD),
        ("tests", "Read the actual current F-77 test evidence", HEAD),
        ("checkout", "Create an isolated checkout of the installed repository", CHECKOUT),
        ("checks", "Run the fixed syntax, JSON and whitespace checks", CHECK),
        ("packet", "Save repository checks linked to the exact test artifact", PACKET),
        ("review", "Verify current fix, tests, packet and explicit reviewer", RELEASE_VERIFY),
    )
    supplier_template = PreparationTemplate(
        slots=(slot, expiry),
        resources=(SCOPE,),
        maintenance=maintenance,
        checks=(
            CompletionCheckTemplate(
                key="reconciliation",
                description="Exact source reconciliation is verified",
                tool=VERIFY,
                pointer="/valid",
                expected=LiteralValue(value=True),
                resources=(SCOPE,),
                dependencies=(SCOPE,),
            ),
        ),
        handoffs=(
            _handoff("orders", "reconcile", HEAD, RECONCILE, "/artifacts/0", "/orders"),
            _handoff("receipts", "reconcile", HEAD, RECONCILE, "/artifacts/0", "/receipts"),
            _handoff("orders", "verify", HEAD, VERIFY, "/artifacts/0", "/request/orders"),
            _handoff("receipts", "verify", HEAD, VERIFY, "/artifacts/0", "/request/receipts"),
            _handoff("reconcile", "verify", RECONCILE, VERIFY, "/artifacts/0", "/report"),
        ),
        slot_arguments=(
            *tuple(
                SlotArgument(
                    target_step=step,
                    target_tool=HEAD,
                    argument_pointer="/resource_id",
                    source=SlotValue(slot="workspace", field="native_id"),
                )
                for step in ("orders", "receipts")
            ),
            SlotArgument(
                target_step="reconcile",
                target_tool=RECONCILE,
                argument_pointer="/overdue_only",
                source=LiteralValue(value=True),
            ),
            SlotArgument(
                target_step="verify",
                target_tool=VERIFY,
                argument_pointer="/request/overdue_only",
                source=LiteralValue(value=True),
            ),
        ),
    )
    onboarding_template = PreparationTemplate(
        slots=(slot, expiry),
        resources=(SCOPE,),
        maintenance=maintenance,
        checks=(
            CompletionCheckTemplate(
                key="handoff_readback",
                description="All saved formats preserve original guidance and confirmed owner",
                tool=ONBOARDING_VERIFY,
                pointer="/valid",
                expected=LiteralValue(value=True),
                resources=(SCOPE,),
                dependencies=(SCOPE,),
            ),
        ),
        handoffs=(
            _handoff("source", "extract", HEAD, EXTRACT, "/artifacts/0", "/source"),
            *tuple(
                _handoff("source", fmt, HEAD, RENDER, "/artifacts", "/sources")
                for fmt in ("docx", "pdf", "markdown")
            ),
            *tuple(
                _handoff(fmt, "read_" + fmt, RENDER, EXTRACT, "/artifacts/0", "/source")
                for fmt in ("docx", "pdf", "markdown")
            ),
            _handoff("source", "verify", HEAD, ONBOARDING_VERIFY, "/artifacts/0", "/source"),
            *tuple(
                _handoff(fmt, "verify", RENDER, ONBOARDING_VERIFY, "/artifacts/0", "/" + fmt)
                for fmt in ("docx", "pdf", "markdown")
            ),
        ),
        slot_arguments=tuple(
            SlotArgument(
                target_step=step,
                target_tool=ref,
                argument_pointer="/resource_id",
                source=SlotValue(slot="workspace", field="native_id"),
            )
            for step, ref in (
                ("source", HEAD),
                ("docx", RENDER),
                ("pdf", RENDER),
                ("markdown", RENDER),
            )
        ),
    )
    release_template = PreparationTemplate(
        slots=(slot, expiry),
        resources=(SCOPE,),
        maintenance=maintenance,
        checks=(
            CompletionCheckTemplate(
                key="release_ready",
                description="Current fix/test evidence and reviewer match the packet",
                tool=RELEASE_VERIFY,
                pointer="/ready",
                expected=LiteralValue(value=True),
                resources=(SCOPE,),
                dependencies=(SCOPE,),
            ),
        ),
        handoffs=(
            _handoff("checkout", "checks", CHECKOUT, CHECK, "/checkout_id", "/checkout_id"),
            _handoff("checkout", "packet", CHECKOUT, PACKET, "/checkout_id", "/checkout_id"),
            _handoff("tests", "packet", HEAD, PACKET, "/artifacts", "/sources"),
            _handoff("finding", "review", HEAD, RELEASE_VERIFY, "/artifacts/0", "/finding"),
            _handoff("tests", "review", HEAD, RELEASE_VERIFY, "/artifacts/0", "/tests"),
            _handoff("packet", "review", PACKET, RELEASE_VERIFY, "/artifacts/0", "/packet"),
        ),
        slot_arguments=tuple(
            SlotArgument(
                target_step=step,
                target_tool=ref,
                argument_pointer="/resource_id",
                source=SlotValue(slot="workspace", field="native_id"),
            )
            for step, ref in (
                ("finding", HEAD),
                ("tests", HEAD),
                ("checkout", CHECKOUT),
                ("checks", CHECK),
                ("packet", PACKET),
            )
        ),
    )
    return tuple(
        SeedAbility(
            key,
            _definition(name, outcome, actions),
            template,
            tuple(StepTool(step_key=s, tool=t) for s, _, t in actions),
            source,
        )
        for key, name, outcome, actions, template, source in (
            (
                "supplier",
                "Reconcile supplier exceptions",
                "Produce and verify current supplier exceptions",
                supplier,
                supplier_template,
                "Read purchase-orders.csv and goods-receipts.csv. Join exact order/line "
                "identities, sum accepted receipts in the same unit, preserve unknown due "
                "dates, and independently verify the XLSX exceptions report.",
            ),
            (
                "onboarding",
                "Prepare onboarding handoff",
                "Produce source-linked Word, PDF and Markdown onboarding handoffs",
                onboarding,
                onboarding_template,
                "Extract onboarding-source.docx, produce Word, PDF and Markdown handoffs "
                "from its actual text, preserve original source references, then read every "
                "saved format back.",
            ),
            (
                "release",
                "Prepare release evidence",
                "Prepare and verify the current F-77 release evidence for an explicit reviewer",
                release,
                release_template,
                "Read the current F-77 finding and test report, use an isolated repository "
                "checkout, run only fixed Python syntax, JSON and Git whitespace checks, "
                "and save a source-linked packet. A wrong fix revision remains unresolved "
                "until corrected test evidence is supplied. Ask the requester to name the "
                "reviewer; technical readiness never means reviewer acceptance.",
            ),
        )
    )


class AuthoredCompanyWorkModel:
    """Deterministic actions consume actual saved results; no fabricated provider results."""

    def __init__(self, now: datetime):
        self.now, self.calls = now, []
        self.procedures: dict[str, SeedAbility] = {}

    def install(self, seeded: SeededCompany, abilities: tuple[SeedAbility, ...]) -> None:
        self.procedures = {
            record.capability_id: ability
            for record, ability in zip(seeded.records, abilities, strict=True)
        }

    @staticmethod
    def _set(arguments, pointer, value):
        parts = pointer.strip("/").split("/")
        target = arguments
        for part in parts[:-1]:
            target = target.setdefault(part, {})
        target[parts[-1]] = value

    def next(self, context: WorkContext) -> WorkDecision:
        frame = context.frame
        self.calls.append((frame.request.command_id, frame.model_calls))
        ability = self.procedures[frame.request.capability_id]
        steps = {step.local_step_key: step for step in frame.request.step_bindings}
        plan = frame.plan_history[-1] if frame.plan_history else None
        if plan is None or frame.plan_needs_revision:
            previous = None
            planned = []
            for step in frame.request.step_bindings:
                planned.append(
                    WorkPlanStep(
                        key=step.key,
                        action=next(
                            s.action
                            for s in ability.definition.steps
                            if s.key == step.local_step_key
                        ),
                        depends_on=(previous,) if previous else (),
                    )
                )
                previous = step.key
            return WorkDecision(
                kind="plan",
                plan=WorkPlan(
                    version=(plan.version + 1 if plan else 1),
                    reason="Use the current exact sources, then verify the admitted condition.",
                    steps=tuple(planned),
                    completion_keys=tuple(c.key for c in frame.request.checks),
                ),
            )
        valid = {
            frame.invocation_steps[r.command_id]: r
            for r in frame.results
            if r.status == "completed" and r.command_id not in frame.invalidated_commands
        }
        rejected = next(
            (
                result
                for result in reversed(frame.results)
                if result.status == "rejected"
                and result.command_id not in frame.invalidated_commands
            ),
            None,
        )
        if rejected is not None:
            return WorkDecision(
                kind="wait",
                step_key=frame.invocation_steps.get(rejected.command_id),
                wait=WorkWait(
                    key="correct-uploaded-input",
                    reason="human_decision",
                    question="Correct the uploaded inputs and reply here. "
                    + (
                        rejected.feedback.message
                        if rejected.feedback
                        else "Inspect the saved tool feedback."
                    ),
                    expires_at=min(frame.request.deadline, self.now + timedelta(hours=1)),
                ),
            )
        if ability.key == "release" and steps["review"].key in valid:
            review = json.loads(valid[steps["review"].key].data_json)
            if not review["ready"]:
                return WorkDecision(
                    kind="wait",
                    step_key=steps["review"].key,
                    wait=WorkWait(
                        key="release-reviewer-and-current-tests",
                        reason="human_decision",
                        question="Supply the current F-77 test report and name the reviewer "
                        "using 'Reviewer: Preparer'. " + " ".join(review["findings"]),
                        expires_at=min(frame.request.deadline, self.now + timedelta(hours=1)),
                    ),
                )
        pending = next((s for s in frame.request.step_bindings if s.key not in valid), None)
        if pending is None:
            return WorkDecision(
                kind="complete", evidence_commands=tuple(r.command_id for r in valid.values())
            )
        local = pending.local_step_key
        ref = pending.tools[0]
        workspace = next(iter(frame.request.resource_ids))
        prefix = frame.request.command_id
        args: dict[str, Any]
        reconcile = {
            "orders": {},
            "receipts": {},
            "as_of": self.now.isoformat(),
            "output_id": prefix + ":supplier-exceptions",
            "output_format": "xlsx",
        }
        if ability.key == "supplier":
            args = (
                {"resource_id": workspace, "artifact_id": "purchase-orders.csv"}
                if local == "orders"
                else {"resource_id": workspace, "artifact_id": "goods-receipts.csv"}
                if local == "receipts"
                else reconcile
                if local == "reconcile"
                else {"request": reconcile, "report": {}, "report_sheet": "Results"}
            )
        elif ability.key == "onboarding":
            if local == "source":
                args = {"resource_id": workspace, "artifact_id": "onboarding-source.docx"}
            elif local == "extract" or local.startswith("read_"):
                args = {"source": {}}
            elif local == "verify":
                args = {"work_id": prefix, "source": {}, "docx": {}, "pdf": {}, "markdown": {}}
            else:
                extracted = json.loads(valid[steps["extract"].key].data_json)
                if not extracted["processing_complete"] or not extracted["preview_complete"]:
                    return WorkDecision(
                        kind="wait",
                        step_key=pending.key,
                        wait=WorkWait(
                            key="narrow-onboarding-source",
                            reason="human_decision",
                            question="The extracted source preview is incomplete. Narrow the "
                            "onboarding source to a complete smaller document, upload it, "
                            "and reply here to retry the handoff.",
                            expires_at=min(frame.request.deadline, self.now + timedelta(hours=1)),
                        ),
                    )
                pages = json.loads(extracted["pages_json"])
                paragraphs = tuple(page["text"] for page in pages)
                if (
                    any("Owner: unknown" in text for text in paragraphs)
                    and _decision(frame, "Owner") != "Preparer"
                ):
                    return WorkDecision(
                        kind="wait",
                        step_key=pending.key,
                        wait=WorkWait(
                            key="onboarding-owner",
                            reason="human_decision",
                            question="The source leaves the owner unknown. "
                            "Identify the owner using 'Owner: Preparer'.",
                            expires_at=min(frame.request.deadline, self.now + timedelta(hours=1)),
                        ),
                    )
                if _decision(frame, "Owner") == "Preparer":
                    paragraphs = (*paragraphs, "Confirmed owner: Preparer.")
                args = {
                    "resource_id": workspace,
                    "output_id": prefix + ":onboarding-" + local,
                    "data": {
                        "title": "Alpen onboarding handoff",
                        "sections": [{"heading": "Source guidance", "paragraphs": paragraphs}],
                    },
                    "sources": [],
                    "output_format": local,
                }
        else:
            if local in {"finding", "tests"}:
                args = {"resource_id": workspace, "artifact_id": "F-77-" + local + ".json"}
            elif local == "checkout":
                args = {
                    "resource_id": workspace,
                    "branch": "fyralis/"
                    + __import__("hashlib").sha256(prefix.encode()).hexdigest()[:20],
                }
            elif local == "checks":
                args = {"resource_id": workspace, "checkout_id": ""}
            elif local == "packet":
                args = {
                    "resource_id": workspace,
                    "checkout_id": "",
                    "output_id": prefix + ":release-packet",
                    "sources": [],
                }
            else:
                args = {"work_id": prefix, "finding": {}, "tests": {}, "packet": {}}
        for constraint in frame.request.argument_constraints:
            if constraint.step_key == pending.key and constraint.tool == ref:
                self._set(args, constraint.pointer, json.loads(constraint.equals_json))
        if "output_id" in args:
            previous_revisions = [
                artifact["logical_revision"]
                for result in frame.results
                if result.status == "completed" and result.data_json
                for artifact in json.loads(result.data_json).get("artifacts", ())
                if artifact["artifact_id"] == args["output_id"]
            ]
            if previous_revisions:
                args["expected_revision"] = max(previous_revisions)
        inputs = []
        for handoff in frame.request.handoffs:
            if handoff.target_step == pending.key and handoff.target_tool == ref:
                source = valid[handoff.source_step]
                inputs.append(
                    InvocationInputReference(
                        target_pointer=handoff.argument_pointer,
                        source_command_id=source.command_id,
                        output_pointer=handoff.output_pointer,
                    )
                )
        invocation = ToolInvocation(
            command_id=prefix + ":" + local + ":" + str(frame.model_calls),
            tool=ref,
            arguments_json=canonical_json(args),
        )
        return WorkDecision(
            kind="invoke",
            step_key=pending.key,
            invocation=invocation,
            input_references=tuple(inputs),
        )


def _decision(frame, label):
    decisions = []
    for message in frame.messages:
        if not message.startswith(("Requester reply:", "Requester steer:")):
            continue
        match = re.search(
            r"\b" + re.escape(label) + r":\s*([A-Za-z][A-Za-z ]{0,100})(?=[.;\n]|$)", message
        )
        if match:
            decisions.append(match.group(1).strip())
    return decisions[-1] if decisions else None


class OnboardingVerificationInput(Contract):
    work_id: str
    source: ArtifactRef
    docx: ArtifactRef
    pdf: ArtifactRef
    markdown: ArtifactRef


class OnboardingVerification(Contract):
    valid: bool
    owner: str | None
    checks: dict[str, bool]


def onboarding_verifier_module(read_work, *, owner="Preparer"):
    """Independent original bytes/text, lineage and native human-decision comparison."""
    from fyralis.connectors.operations.local_formats import extract_document

    def module(connection_id, store):
        def refs(value):
            return (value.source, value.docx, value.pdf, value.markdown)

        def resources(ctx, value):
            return tuple(
                ToolResource(
                    connection_id=connection_id,
                    resource_id=r.resource_id,
                    role="input",
                    revision=r.sha256,
                    label=store.manifest(ctx.principal, r).access,
                )
                for r in refs(value)
            )

        def invoke(ctx, value):
            texts = [
                "\n".join(
                    p["text"] for p in extract_document(store.read(ctx.principal, r), r.media_type)
                )
                for r in refs(value)
            ]
            frame = read_work(ctx.principal, value.work_id)
            confirmed = _decision(frame, "Owner")
            normalized = [" ".join(text.split()) for text in texts]
            checks = {
                "original_text": all(normalized[0] in text for text in normalized[1:]),
                "explicit_owner": confirmed == owner
                and all("Confirmed owner: " + owner + "." in text for text in normalized[1:]),
                "source_lineage": all(
                    store.manifest(ctx.principal, r).sources == (value.source,)
                    for r in refs(value)[1:]
                ),
                "current_sources": all(store.is_current(ctx.principal, r) for r in refs(value)),
            }
            return OnboardingVerification(
                valid=all(checks.values()), owner=confirmed, checks=checks
            )

        def authorize(ctx, value, out):
            for ref in refs(value):
                store.read(ctx.principal, ref)
            return True

        def current(ctx, value, out):
            return all(store.is_current(ctx.principal, r) for r in refs(value))

        return (
            ToolBinding(
                ONBOARDING_VERIFY,
                "Verify source-linked onboarding handoffs",
                "read",
                connection_id,
                OnboardingVerificationInput,
                OnboardingVerification,
                resources,
                invoke,
                authorize_output=authorize,
                output_is_current=current,
            ),
        )

    return module


class ReleaseVerificationInput(Contract):
    work_id: str
    finding: ArtifactRef
    tests: ArtifactRef
    packet: ArtifactRef


class ReleaseVerification(Contract):
    ready: bool
    current_revision: str
    reviewer: str | None
    findings: tuple[str, ...]


def release_verifier_module(read_work, *, reviewer="Preparer"):
    """Controlled local verifier: source files and native requester reply are independent inputs."""

    def module(connection_id: str, store: WorkArtifactService):
        def refs(value):
            return (value.finding, value.tests, value.packet)

        def resources(ctx: ToolContext, value: Contract):
            args = cast(ReleaseVerificationInput, value)
            return tuple(
                ToolResource(
                    connection_id=connection_id,
                    resource_id=r.resource_id,
                    role="input",
                    revision=r.sha256,
                    label=store.manifest(ctx.principal, r).access,
                )
                for r in refs(args)
            )

        def invoke(ctx: ToolContext, value: Contract):
            args = cast(ReleaseVerificationInput, value)
            finding, tests, packet = (json.loads(store.read(ctx.principal, r)) for r in refs(args))
            frame = read_work(ctx.principal, args.work_id)
            explicit = _decision(frame, "Reviewer") == reviewer
            named = reviewer if explicit else None
            failures = []
            if finding.get("finding_id") != "F-77" or tests.get("finding_id") != finding.get(
                "finding_id"
            ):
                failures.append(
                    "The original finding and test report must identify the same F-77 case."
                )
            if (
                tests.get("fix_revision") != finding.get("fix_revision")
                or tests.get("passed") is not True
            ):
                failures.append(
                    "The supplied passing test report must cover the current fix revision."
                )
            if not explicit:
                failures.append("The requester must explicitly identify the reviewer.")
            checks = packet.get("checks", {})
            if checks.get("syntax_valid") is not True or checks.get("diff_valid") is not True:
                failures.append("The packet must contain successful fixed repository checks.")
            if store.manifest(ctx.principal, args.packet).sources != (args.tests,):
                failures.append("The packet must retain the exact supplied test source.")
            if not all(store.is_current(ctx.principal, r) for r in refs(args)):
                failures.append("Refresh the moved artifact head before claiming readiness.")
            return ReleaseVerification(
                ready=not failures,
                current_revision=str(finding["fix_revision"]),
                reviewer=named,
                findings=tuple(failures),
            )

        def authorize(ctx, value, out):
            for ref in refs(value):
                store.read(ctx.principal, ref)
            return True

        def current(ctx, value, out):
            return all(store.is_current(ctx.principal, r) for r in refs(value))

        return (
            ToolBinding(
                RELEASE_VERIFY,
                "Verify local F-77 release packet",
                "read",
                connection_id,
                ReleaseVerificationInput,
                ReleaseVerification,
                resources,
                invoke,
                authorize_output=authorize,
                output_is_current=current,
            ),
        )

    return module
