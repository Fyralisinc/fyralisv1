import asyncio
import json
import time

import pytest

from fyralis.execution import AskTurnIntent
from fyralis.providers.ask_turn import ask_turn_schema


def test_generic_workflow_routes_require_signed_operator_rights():
    for allowed in ([], ["reuse_workflow"], ["teach_workflow", "reuse_workflow"]):
        context = {"workflows": allowed} if allowed else {}
        routes = ask_turn_schema(context)["properties"]["route"]["enum"]
        assert set(routes) & {"teach_workflow", "reuse_workflow"} == set(allowed)
        for route in allowed:
            assert AskTurnIntent(route=route).route == route


def test_signed_natural_ask_previews_installed_workflow_after_source_correction(
    connection_factory,
    tmp_path,
    instant,
):
    from pathlib import Path
    from subprocess import CompletedProcess

    from jsonschema import validate

    from fyralis.app.staff_preset_runtime import StaffPresetInputs
    from fyralis.foundation import FrozenClock
    from fyralis.providers import CodexCliConfig, CodexCliProvider
    from scripts.serve_company_preview import NoModel
    from tests.support.staff_workflow_host import IMPORTER, mount_staff_workflow_host
    from tests.support.staff_workflow_qualification import CORPUS
    from tests.support.staff_workflow_qualification_journey import upload_set

    (case,) = [item for item in json.loads(Path(CORPUS).read_text()) if item["id"] == "daily"]
    wording = "Could you set up a review of the daily finished-stock balance?"
    calls = []

    def runner(command, prompt, workspace, timeout):
        packet = json.loads(prompt.rsplit("\n", 1)[-1])
        assert packet["message"] == wording
        assert set(packet["context"]["staff_presets"]) == {"daily"}
        assert "for explicit confirmation only" in prompt
        calls.append(packet)
        response = AskTurnIntent(route="staff_preset", staff_preset="daily").model_dump(mode="json")
        schema = Path(command[command.index("--output-schema") + 1])
        validate(response, json.loads(schema.read_text()))
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(response))
        usage = {"type": "turn.completed", "usage": {"input_tokens": 10, "output_tokens": 5}}
        return CompletedProcess(command, 0, json.dumps(usage) + "\n", "")

    host = mount_staff_workflow_host(
        connection_factory,
        tmp_path,
        clock=FrozenClock(instant),
        ask_model=CodexCliProvider(CodexCliConfig(), runner=runner),
        work_model=NoModel(),
        author_model=NoModel(),
        sources=("company-records",),
        staff=tuple(case["staff"]),
        staff_workflow_presets={
            "daily": StaffPresetInputs.model_validate(
                {
                    "sources": {
                        name: {"resource_id": "company-records", "artifact_id": "fresh-" + name}
                        for name in case["fresh"]
                    },
                    "staff": {role: role for role in case["business_checks"]["required_roles"]},
                }
            ),
        },
    )

    async def journey():
        owner = await host.session("operator")

        async def submit(request_id, parent_request_id=None):
            row, _ = await owner(
                "POST",
                "/api/ask",
                {
                    "thread_id": "daily-setup",
                    "request_id": request_id,
                    "question": wording,
                    "message_text": wording,
                    "parent_request_id": parent_request_id,
                },
                status=(200, 202),
            )
            deadline = time.monotonic() + 60
            while row["status"] in {"pending", "running"} and time.monotonic() < deadline:
                await asyncio.sleep(0.15)
                row, _ = await owner("GET", "/api/ask/" + row["conversation_id"], status=(200, 202))
            assert row["status"] == "completed", row
            return row

        missing = await submit("missing-source")
        assert "Import the reviewed original" in missing["answer"]
        assert "staff_case_preview" not in missing
        importer = await host.session(IMPORTER)
        await upload_set(host, importer, case["fresh"], "fresh")
        reviewed = await submit("after-import", missing["conversation_id"])
        assert reviewed["semantic_calls"] == 1
        assert reviewed["staff_case_preview"]["method"]["capability_id"] == "jagadamba-staff:daily"
        assert reviewed["staff_case_preview"]["title"] == "Daily stock reconciliation"
        reopened, _ = await owner("GET", "/api/ask/threads/daily-setup")
        assert reopened["messages"][-1] == reviewed
        assert len(calls) == 2
        before, _ = await owner("GET", "/api/work/staff-cases")
        assert before["subscription_ids"] == []
        token = reviewed["staff_case_preview"]["token"]
        enabled, _ = await owner("POST", "/api/work/staff-cases/confirm", {"token": token})
        assert enabled["subscription_id"] == token

    asyncio.run(journey())


def test_proposed_subscription_can_only_bind_issued_sources_and_columns():
    from fyralis.app.staff_subscription_plans import IssuedTable, bind_check
    from fyralis.execution.staff_subscription import ProposedCheck
    from fyralis.tools import ArtifactRef

    def source(i, value):
        return {"table": i, "keys": ["doc"], "value": value}

    tables = [
        IssuedTable(
            ref=ArtifactRef(
                resource_id="warehouse",
                artifact_id=f"source-{i}.csv",
                logical_revision=2,
                sha256="0" * 64,
                byte_count=20,
                media_type="text/csv",
            ),
            columns=("doc", column),
        )
        for i, column in enumerate(("requested", "reported"))
    ]
    check = dict(
        sources=[source(1, "requested"), source(2, "reported")],
        operation="difference",
        comparison="gt",
        threshold="0",
    )
    native = bind_check(ProposedCheck.model_validate_json(json.dumps(check)), tables)
    assert tuple(item.source for item in native.sources) == tuple(item.ref for item in tables)
    with pytest.raises(ValueError, match="column"):
        bind_check(
            ProposedCheck.model_validate_json(
                json.dumps({**check, "sources": [source(1, "invented"), source(2, "reported")]})
            ),
            tables,
        )
    with pytest.raises(ValueError, match="table"):
        bind_check(
            ProposedCheck.model_validate_json(
                json.dumps({**check, "sources": [source(3, "requested"), source(2, "reported")]})
            ),
            tables,
        )


def test_signed_staff_teaching_and_reuse_reopen_same_native_draft(
    connection_factory, tmp_path, instant
):
    from fyralis.foundation import FrozenClock
    from scripts.serve_company_preview import NoModel
    from tests.support.staff_workflow_host import mount_staff_workflow_host

    class StaffRoutes:
        def __init__(self):
            self.calls = 0

        def interpret_ask_turn(self, *, message, context):
            self.calls += 1
            route = "reuse_workflow" if message.startswith("Apply") else "teach_workflow"
            assert route in context["workflows"]
            return AskTurnIntent(route=route)

    model = StaffRoutes()
    host = mount_staff_workflow_host(
        connection_factory,
        tmp_path,
        clock=FrozenClock(instant),
        ask_model=model,
        work_model=NoModel(),
        author_model=NoModel(),
        sources=("warehouse",),
        staff=("clerk",),
    )

    async def submit(request, body):
        row, _ = await request("POST", "/api/ask", body, status=(200, 202))
        for _ in range(120):
            if row["status"] not in {"pending", "running"}:
                break
            await asyncio.sleep(0.05)
            row, _ = await request("GET", "/api/ask/" + row["conversation_id"], status=(200, 202))
        assert row["status"] == "completed", row
        return row["message_receipt"]["workflow"]

    async def journey():
        owner = await host.session("operator")
        for method, instruction in (
            ("teach", "Teach a method to compare requested and supplied quantities."),
            ("use", "Apply the saved comparison method to today's delivery."),
        ):
            body = {
                "thread_id": method,
                "request_id": method,
                "question": instruction,
                "message_text": instruction,
                "mode": "auto",
            }
            workflow = await submit(owner, body)
            assert workflow["phase"] == "drafting" and workflow["instruction"] == instruction
            assert workflow["selection_only"] == (method == "use")
            assert await submit(owner, body) == workflow
            reloaded, _ = await owner("GET", "/api/workflows/authoring/" + workflow["authoring_id"])
            assert reloaded["workflow"] == workflow
            assert host.runtime.workflow_authoring.ask_operations(host.principals["clerk"]) == []
            clerk = await host.session("clerk")
            await clerk(
                "GET", "/api/workflows/authoring/" + workflow["authoring_id"], status=(403, 404)
            )
        assert model.calls == 2

    asyncio.run(journey())


def test_activation_proposal_uses_native_columns_and_issued_reference(
    connection_factory, tmp_path, instant, monkeypatch
):
    from datetime import timedelta
    from pathlib import Path
    from subprocess import CompletedProcess

    from fyralis.app.staff_subscription_plans import plan_subscription
    from fyralis.foundation import FrozenClock
    from fyralis.providers import CodexCliConfig, CodexCliProvider
    from scripts.serve_company_preview import NoModel
    from tests.support.staff_workflow_host import mount_staff_workflow_host

    calls = []
    issued = {}

    def runner(command, prompt, workspace, timeout):
        payload = json.loads(prompt[prompt.rindex('\n{"instruction"') + 1 :])
        context = payload["context"]
        calls.append(context)
        assert "secret-job-number" not in prompt
        tables = {i["artifact"]: i["table"] for i in context["tables"]}
        slots = [
            r
            for r in context["references"]
            if r["kind"] == "workspace" and r["identity"] == "plant"
        ]
        selected = slots[0]["reference"]
        check = dict(
            sources=[
                {
                    "table": tables["ordered.csv"],
                    "keys": ["code"],
                    "value": "ordered",
                    "where_numeric": [{"column": "ordered", "comparison": "gt", "threshold": "0"}],
                },
                {
                    "table": tables["received.csv"],
                    "keys": ["code"],
                    "value": "received",
                    "row_id": "period",
                    "row_id_scope": "group",
                    "aggregate": "sum",
                },
            ],
            operation="difference",
            comparison="gt",
            threshold="0",
        )
        result = {
            "opening": check,
            "settlement": {**check, "comparison": "le"},
            "duration_seconds": 86400,
            "max_cases": 3,
            "max_runs": 8,
            "progress_source": 1,
            "reference_slots": [{"slot": "workspace", "reference": selected}],
        }
        issued.update(result)
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(result))
        return CompletedProcess(command, 0, "", "")

    model = CodexCliProvider(CodexCliConfig(), runner=runner)
    host = mount_staff_workflow_host(
        connection_factory,
        tmp_path,
        clock=FrozenClock(instant),
        ask_model=model,
        work_model=NoModel(),
        author_model=NoModel(),
        sources=("plant",),
        staff=("clerk",),
    )
    host.source("plant", "ordered.csv", [{"code": "secret-job-number", "ordered": "12"}])
    host.source(
        "plant", "received.csv", [{"code": "secret-job-number", "period": "1", "received": "4"}]
    )
    authoring = host.runtime.workflow_authoring
    # The signed publication/trial path has its own end-to-end gate. Here a saved frame
    # isolates the subsequent authority, catalog disclosure, provider and compile boundary.
    monkeypatch.setattr(
        authoring,
        "read",
        lambda _p, _aid: {
            "phase": "reusable",
            "method": {"capability_id": "method"},
            "review": {"name": "Delivery"},
            "draft": {
                "preparation": {
                    "slots": [
                        {
                            "key": "workspace",
                            "type": "reference",
                            "reference_kind": "workspace",
                            "required": True,
                        },
                    ]
                }
            },
        },
    )
    proposer = host.runtime.answering.staff_subscription_proposer
    with pytest.raises(PermissionError):
        plan_subscription(
            authoring, host.principals["clerk"], "saved", "Schedule delivery checks", proposer
        )
    assert calls == []
    result = plan_subscription(
        authoring,
        host.principals["operator"],
        "saved",
        "Schedule delivery checks in the plant workspace for one day.",
        proposer,
    )
    assert len(calls) == 1
    assert result.values["workspace"]["native_id"] == "plant"
    assert result.ends_at == instant + timedelta(days=1)
    assert result.opening.sources[0].where_numeric[0].column == "ordered"
    progress_source = result.settlement.sources[result.progress_source]
    assert progress_source.source.artifact_id == "received.csv"
    assert (progress_source.row_id, progress_source.row_id_scope) == ("period", "group")
    from fyralis.execution.staff_subscription import StaffSubscriptionDraft

    with pytest.raises(ValueError, match="existing settlement source"):
        StaffSubscriptionDraft.model_validate_json(json.dumps({**issued, "progress_source": 2}))


def test_independent_case_preserves_versioned_directory_source_custody(
    connection_factory, tmp_path, instant
):
    from fyralis.app.workflow_qualification import WorkflowQualificationReader
    from fyralis.execution.preparation import ParameterizedWorkPreparer
    from fyralis.foundation import EvidenceId, FrozenClock
    from scripts.serve_company_preview import NoModel
    from tests.support.staff_workflow_host import mount_staff_workflow_host

    host = mount_staff_workflow_host(
        connection_factory,
        tmp_path,
        clock=FrozenClock(instant),
        ask_model=NoModel(),
        work_model=NoModel(),
        author_model=NoModel(),
        sources=("plant",),
        staff=("clerk",),
    )
    p = host.principals["operator"]
    installation = host.work
    ref = next(
        candidate.reference
        for candidate in installation.references.candidates(p)
        if candidate.reference.native_id == "plant"
    )
    item = ParameterizedWorkPreparer.reference_input(ref)
    evidence = installation.evidence.get(p.tenant_id, EvidenceId(item.reference), p)
    assert item.version != evidence.stable_payload_digest
    reader = WorkflowQualificationReader(installation, ())
    assert reader._case_evidence(p, item, set()) == evidence
    with pytest.raises(PermissionError):
        reader._case_evidence(host.principals["clerk"], item, set())
    for changed in (
        item.model_copy(update={"version": evidence.stable_payload_digest}),
        item.model_copy(update={"key": "prepared_value"}),
    ):
        with pytest.raises(PermissionError):
            reader._case_evidence(p, changed, set())
    with pytest.raises(PermissionError):
        reader._case_evidence(p, item, {item.reference})


def test_taught_scope_and_identity_are_bound_to_issued_table_columns():
    from fyralis.app.staff_subscription_plans import IssuedTable, bind_check
    from fyralis.execution.staff_subscription import ProposedCheck
    from fyralis.tools import ArtifactRef

    ref = ArtifactRef(
        resource_id="plant",
        artifact_id="throughput.csv",
        logical_revision=1,
        sha256="1" * 64,
        byte_count=42,
        media_type="text/csv",
    )
    tables = [IssuedTable(ref=ref, columns=("line", "week", "units", "days", "shifts"))]

    def compile_scope(column, factor):
        source = {
            "table": 1,
            "keys": ["line"],
            "value": "units",
            "row_id": "week",
            "row_id_scope": "group",
            "aggregate": "average",
            "expected_rows": 4,
            "where_numeric": [{"column": column, "comparison": "ge", "threshold": "5"}],
            "multiply_by": factor,
        }
        check = {
            "sources": [source, {**source, "weight": "0.75"}],
            "operation": "sum_products",
            "products": [[0, 1]],
            "comparison": "gt",
            "threshold": "1",
        }
        return bind_check(ProposedCheck.model_validate_json(json.dumps(check)), tables)

    compiled = compile_scope("days", "shifts")
    assert compiled.products == ((0, 1),)
    bound = compiled.sources[0]
    assert (bound.row_id_scope, bound.aggregate, bound.expected_rows) == ("group", "average", 4)
    assert bound.where_numeric[0].column == "days" and bound.where_numeric[0].threshold == "5"
    assert bound.multiply_by == "shifts"
    with pytest.raises(ValueError, match="column"):
        compile_scope("not-issued", "shifts")
    with pytest.raises(ValueError, match="column"):
        compile_scope("days", "not-issued")
