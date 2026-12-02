"""Corrected proposal history survives the normal app's independent qualification gate."""

import base64
import json
import socket
from types import SimpleNamespace

import pytest

from fyralis.app.workflow_authoring import WorkflowCommand
from fyralis.execution.preparation_contracts import AskPreparationContext, PreparationCommand
from fyralis.execution.workflow_authoring import WorkflowDraft
from fyralis.product.artifacts import ArtifactUpload
from tests.support.workflow_teaching_browser import Pilot
from tests.support.workflow_teaching_scenarios import (
    REUSE_ORDERS,
    REUSE_RECEIPTS,
    independent_supplier_review,
    supplier_case_values,
)


def test_corrected_app_proposal_qualifies_without_discarding_earlier_custody(
    connection_factory, tmp_path, monkeypatch
):
    # The CLI guard lives for one process; this fixture restores the original sockets
    # after checking the same no-outbound host composition in the test process.
    monkeypatch.setattr(socket.socket, "connect", socket.socket.connect)
    monkeypatch.setattr(socket.socket, "connect_ex", socket.socket.connect_ex)
    monkeypatch.setattr(socket, "getaddrinfo", socket.getaddrinfo)
    (tmp_path / "data").mkdir()
    pilot = Pilot(
        connection_factory,
        tmp_path,
        "http://127.0.0.1:5203",
        "native-qualified-history-abcdefghijklmnopqrstuvwxyz0123456789",
    )
    service, principal = pilot.runtime.workflow_authoring, pilot.p
    command_id = "app-corrected-proposal-history"
    frame = service.begin(
        principal,
        PreparationCommand(
            command_id=command_id,
            instruction="Reconcile supplier exceptions.",
            outcome="Reconcile local supplier exceptions.",
            context=AskPreparationContext(question_run_id=command_id),
        ),
    )

    def command(operation, **payload):
        nonlocal frame
        frame = service.command(
            principal,
            frame["authoring_id"],
            WorkflowCommand(
                command_id=command_id + ":" + operation + ":" + str(frame["revision"]),
                expected_revision=frame["revision"],
                target_digest=frame.get("review_digest"),
                operation=operation,
                payload=payload,
            ),
        )

    try:
        command("advance")
        if frame["phase"] == "needs_input":
            command(
                "answer",
                message=(
                    "This is a reusable supplier reconciliation. The exact managed artifact IDs "
                    "in Company files are purchase-orders.csv and goods-receipts.csv. Use "
                    "received_quantity and keep missing due dates visible. Trial the method as of "
                    "2026-10-29T19:00:00Z and save a local supplier-audit.csv."
                ),
            )
            command("advance")
        assert frame["phase"] == "review", frame
        initial_digest = frame["draft"]["digest"]
        command(
            "revise_method",
            message="For future cases count accepted_quantity and flag only past-due "
            "outstanding lines; keep missing dates explicit in a full audit table.",
        )
        command("advance")
        assert frame["phase"] == "review", frame
        corrected_digest = frame["draft"]["digest"]
        assert corrected_digest != initial_digest
        command("approve_trial")
        for _ in range(12):
            work = pilot.host.work.tick(principal, frame["trial_work_id"])
            if work.status == "completed":
                break
        assert work.status == "completed"
        proposals = {
            item.reference: json.loads(item.content_json)["generated_proposal"]
            for item in work.inputs
            if "generated_proposal" in json.loads(item.content_json)
        }
        assert {proposal["digest"] for proposal in proposals.values()} == {
            initial_digest,
            corrected_digest,
        }
        admitted_refs = {step.draft_evidence_id for step in work.request.step_bindings}
        assert len(admitted_refs) == 1
        assert proposals[next(iter(admitted_refs))]["digest"] == corrected_digest
        command(
            "save_method",
            scope=frame["draft"]["limits"]["scope"],
            trial_work_id=frame["trial_work_id"],
        )
        assert frame["phase"] == "reusable" and frame["method"]["capability_version"] == 1
        receipt = pilot.qualifier.receipts[-1]
        assert receipt["valid"] and len(receipt["case_ids"]) == 2
        assert any(case != frame["trial_work_id"] for case in receipt["case_ids"])
        after = pilot.host.work.read_saved(principal, frame["trial_work_id"])
        assert after == work
        assert {item.reference for item in after.inputs} >= set(proposals)

        # Upload a third case after publication. The use-only employee receives
        # the saved binding, with fresh inputs and the reviewed business rules.
        for filename, contents in (
            ("reuse-orders.csv", REUSE_ORDERS),
            ("reuse-receipts.csv", REUSE_RECEIPTS),
        ):
            pilot.host.upload(
                principal,
                ArtifactUpload(
                    command_id="second-employee:" + filename,
                    resource_id="company-files",
                    artifact_id=filename,
                    media_type="text/csv",
                    data_base64=base64.b64encode(contents).decode(),
                ),
                contents,
            )
        authored_before = len(pilot.proposer.calls)
        fresh = PreparationCommand(
            command_id="preview-second-employee-use",
            instruction="Check the newly accepted purchase lines again.",
            outcome="Reconcile supplier accepted quantities and due-date exceptions.",
            context=AskPreparationContext(question_run_id="preview-second-employee-use"),
            values=supplier_case_values(
                WorkflowDraft.model_validate_json(json.dumps(frame["draft"])),
                frame["values"],
                orders="reuse-orders.csv",
                receipts="reuse-receipts.csv",
                output="second-employee-audit.csv",
            ),
        )
        feedback = pilot.host.preparation.select_command(pilot.recipient, fresh)
        assert feedback.slot == "method"
        reused = service.begin(pilot.recipient, fresh)
        assert reused["selection_only"] and not reused["can_author"]
        reused = service.command(
            pilot.recipient,
            reused["authoring_id"],
            WorkflowCommand(
                command_id="preview-select-saved",
                expected_revision=reused["revision"],
                operation="advance",
            ),
        )
        assert reused["phase"] == "trial" and reused["draft"] is None
        reuse_work_id = reused["trial_work_id"]
        for _ in range(12):
            recipient_work = pilot.host.work.tick(pilot.recipient, reuse_work_id)
            if recipient_work.status == "completed":
                break
        assert recipient_work.status == "completed", recipient_work.model_dump_json()
        assert recipient_work.request.capability_id == frame["method"]["capability_id"]
        assert recipient_work.request.capability_version == frame["method"]["capability_version"]
        report = independent_supplier_review(pilot.host, pilot.recipient, recipient_work)
        assert report["passed"] and report["source"] == "reuse-orders.csv"
        assert report["output"]["artifact_id"] == "second-employee-audit.csv"
        assert pilot.host.work.read_saved(pilot.recipient, reuse_work_id) == recipient_work
        assert len(pilot.proposer.calls) == authored_before
        with pytest.raises(PermissionError):
            service.operator(pilot.recipient, "author")
        # Catalog materialization skips inaccessible entries so one private method
        # cannot block other permitted company work. Direct reads still deny access,
        # and a wholly denied reader must gain no binding, journal or tool effect.
        from tests.execution.test_workflow_authoring_service import counters

        before_denial = counters(connection_factory)
        service.materialize_shared_methods(pilot.denied)
        assert counters(connection_factory) == before_denial
        with pytest.raises(PermissionError):
            pilot.host.execution._current(pilot.denied, frame["method"]["capability_id"])
        with connection_factory() as connection:
            assert connection.execute(
                "SELECT count(*) FROM tool_execution.capability_bindings "
                "WHERE tenant_id=%s AND principal_id=%s",
                (str(pilot.denied.tenant_id), str(pilot.denied.principal_id)),
            ).fetchone() == (0,)
        assert not pilot.host.dispatcher.discover(pilot.denied)
        assert pilot.guard.attempts == 0
    finally:
        pilot.snapshot()


def test_authored_preview_obeys_native_search_gate_and_literal_output():
    from tests.support.workflow_teaching_browser import AuthoredAsk

    model = AuthoredAsk()
    text = "Check the newly accepted purchase lines again, output: second-employee.csv."
    request = SimpleNamespace(question_user_message=text, allowed_tools=("search_memory",))
    search = model.deliberate(request)
    assert search.calls[0].tool == "search_memory" and search.calls[0].questions == (text,)
    request.allowed_tools = ("answer", "abstain", "search_memory")
    answer = model.deliberate(request)
    assert answer.calls[0].message_interpretation.work_values["output"] == "second-employee.csv"
    assert len(model.requests) == 2
