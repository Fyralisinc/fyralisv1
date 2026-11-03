"""Populate the rich synthetic workspace using actual bounded native local Work."""

from __future__ import annotations

import base64
import json
from pathlib import Path

from fyralis.app.workflow_authoring import WorkflowCommand
from fyralis.execution.preparation_contracts import AskPreparationContext, PreparationCommand
from fyralis.product.artifacts import ArtifactUpload
from tests.support.workflow_teaching_scenarios import independent_supplier_review


def _command(service, principal, frame, operation, **payload):
    return service.command(
        principal,
        frame["authoring_id"],
        WorkflowCommand(
            command_id=f"company-scene:{frame['authoring_id']}:{operation}:{frame['revision']}",
            expected_revision=frame["revision"],
            target_digest=frame.get("review_digest"),
            operation=operation,
            payload=payload,
        ),
    )


def _run(host, principal, work_id):
    for _ in range(24):
        frame = host.work.read_saved(principal, work_id)
        if frame.status in {"completed", "waiting"}:
            return frame
        if frame.status in {"failed", "cancelled", "needs_attention"}:
            raise ValueError(f"Synthetic local Work needs correction: {work_id}: {frame.status}")
        host.work.tick(principal, work_id)
    raise ValueError("Synthetic local Work exceeded its bounded setup ticks")


def prepare_production_style_work(pilot, directory: Path, *, read_only=False):
    """Qualify one saved supplier method and actually render an onboarding handoff."""
    path = directory / "production-work.json"
    if path.exists():
        return json.loads(path.read_text())
    if read_only:
        raise ValueError("Rich readback requires its saved native Work references")
    service, p, host = pilot.runtime.workflow_authoring, pilot.p, pilot.host
    command = PreparationCommand(
        command_id="company-scene:supplier-training",
        instruction=(
            "Reconcile supplier accepted quantities. Use accepted_quantity and flag only "
            "past-due outstanding lines; preserve future and unknown dates in a full audit."
        ),
        outcome="Prepare the current supplier exceptions audit for review.",
        context=AskPreparationContext(question_run_id="company-scene:supplier-training"),
        values={"output": "supplier-exceptions-29-oct.csv"},
    )
    supplier = service.begin(p, command)
    if supplier["phase"] == "drafting":
        supplier = _command(service, p, supplier, "advance")
    if supplier["phase"] == "review":
        supplier = _command(service, p, supplier, "approve_trial")
    first = _run(host, p, supplier["trial_work_id"])
    if first.status != "completed":
        raise ValueError("Supplier scene requires a verified completed local audit")
    supplier_check = independent_supplier_review(host, p, first)
    supplier = service.read(p, supplier["authoring_id"])
    if supplier["phase"] == "save_review":
        supplier = _command(
            service,
            p,
            supplier,
            "save_method",
            scope=supplier["draft"]["limits"]["scope"],
            trial_work_id=supplier["trial_work_id"],
        )
    if supplier["phase"] != "reusable":
        raise ValueError("Supplier scene requires independent qualification and native activation")

    onboarding = service.begin(
        p,
        PreparationCommand(
            command_id="company-scene:onboarding",
            instruction="Prepare an onboarding handoff from the current original guidance.",
            outcome="Prepare Ana's source-linked employee onboarding pack.",
            context=AskPreparationContext(question_run_id="company-scene:onboarding"),
        ),
    )
    if onboarding["phase"] == "drafting":
        onboarding = _command(service, p, onboarding, "advance")
    if onboarding["phase"] == "needs_input":
        original = host.artifacts.head(p, "company-files", "onboarding-source.docx")
        if original is None:
            raise ValueError("Original onboarding document is required")
        onboarding = _command(
            service,
            p,
            onboarding,
            "answer",
            message="Owner: Ana.",
            artifacts=[original.model_dump(mode="json")],
        )
    if onboarding["phase"] == "drafting":
        onboarding = _command(service, p, onboarding, "advance")
    if onboarding["phase"] == "review":
        onboarding = _command(service, p, onboarding, "approve_trial")
    handoff = _run(host, p, onboarding["trial_work_id"])
    if handoff.status != "completed":
        raise ValueError("Onboarding scene requires actual completed local documents")
    document_result = next(
        result for result in handoff.results if result.tool.tool_id == "document.verify_handoff"
    )
    verification = json.loads(document_result.data_json)
    if not verification["valid"]:
        raise ValueError("Onboarding scene must pass full original-content verification")
    result = {
        "synthetic": True,
        "meaning": "Authored approvals/decisions, actual local tools; no external fulfillment.",
        "supplier_authoring_id": supplier["authoring_id"],
        "supplier_method": supplier["method"],
        "supplier_trial_work_id": first.request.command_id,
        "supplier_byte_review": supplier_check,
        "onboarding_authoring_id": onboarding["authoring_id"],
        "onboarding_work_id": handoff.request.command_id,
        "onboarding_verification": verification,
    }
    path.write_text(json.dumps(result, indent=2) + "\n")
    return result


def launch_production_goal_work(pilot, context, directory: Path, *, read_only=False):
    """Launch only saved executable native Next actions; keep the release wait real."""
    path = directory / "production-goal-work.json"
    if path.exists():
        return json.loads(path.read_text())
    if read_only:
        return {}
    launched = {}
    for key in ("supplier", "release"):
        goal_id = context["goal_ids"][key]
        next_id = context.get("next_run_ids", {}).get(key)
        if not next_id:
            continue
        run = pilot.runtime.goal_next.read(pilot.p, goal_id, next_id)
        if run.answer is None or run.answer.goal_next is None:
            continue
        recommendation = run.answer.goal_next.recommendation
        if recommendation is None:
            continue
        if getattr(recommendation, "execution", None) is None:
            continue
        values = (
            {
                "orders_file": "qualification-orders.csv",
                "receipts_file": "qualification-receipts.csv",
                "output": "supplier-next-shift-audit.csv",
                "as_of": pilot.host.clock.now().isoformat(),
            }
            if key == "supplier"
            else {}
        )
        frame = pilot.runtime.goal_next.launch_prepared_work(
            pilot.p,
            goal_id,
            next_id,
            command_id="company-scene:goal-work:" + key,
            proposal_digest=run.proposal_digest,
            values=values,
            execution=pilot.runtime.capability_execution,
        )
        if not hasattr(frame, "request"):
            raise ValueError(
                "Synthetic executable Next needs explicit native preparation: " + str(frame)
            )
        frame = _run(pilot.host, pilot.p, frame.request.command_id)
        if key == "supplier" and frame.status != "completed":
            raise ValueError("Supplier Goal work must complete its local report")
        if key == "release" and frame.status != "waiting":
            raise ValueError("Release Goal work must preserve its missing-test/reviewer wait")
        launched[key] = {
            "goal_id": goal_id,
            "next_run_id": next_id,
            "work_id": frame.request.command_id,
            "seeded_status": frame.status,
        }
    path.write_text(json.dumps(launched, indent=2) + "\n")
    return launched


def upload_production_briefs(pilot, context, directory: Path, *, read_only=False):
    """Readable local copies supplement the native original source reader."""
    path = directory / "production-files.json"
    if path.exists():
        return json.loads(path.read_text())
    if read_only:
        return []
    files = []
    for key, text in context.get("source_texts", {}).items():
        artifact_id = key.replace("_", "-") + "-brief.md"
        raw = (
            "# Alpen demo — "
            + key.replace("_", " ").title()
            + "\n\nSynthetic scenario; no live company facts or external actions.\n\n"
            + text
        ).encode()
        ref = pilot.host.upload(
            pilot.p,
            ArtifactUpload(
                command_id="company-scene:file:" + key,
                resource_id="company-files",
                artifact_id=artifact_id,
                media_type="text/markdown",
                data_base64=base64.b64encode(raw).decode(),
            ),
            raw,
        )
        files.append(ref.model_dump(mode="json"))
    path.write_text(json.dumps(files, indent=2) + "\n")
    return files
