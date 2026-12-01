"""Real table-to-document handoffs use native receipts and bounded correction."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from fyralis.app import StepTool
from fyralis.connectors import extract_document, read_table
from fyralis.execution import (
    ArgumentHandoff,
    CompletionCheckTemplate,
    InvocationInputReference,
    LiteralValue,
    PreparationSlot,
    PreparationTemplate,
    ResourceSelector,
    SlotArgument,
    SlotValue,
    WorkDecision,
    WorkPlan,
    WorkPlanStep,
)
from fyralis.execution.handoffs import materialize_handoffs
from fyralis.foundation import TenantId
from fyralis.semantic_loop.capabilities import CapabilityDefinition, CapabilityStep
from fyralis.semantic_loop.learning_assessment import LearningObservation
from fyralis.tools import ToolInvocation, ToolRef, ToolRejected
from tests.execution.test_modular_company_preparation import (
    installed_company,
    run_until_wait_or_terminal,
)
from tests.support.modular_company_seed import SeedAbility

NOW = datetime(2026, 10, 29, 19, tzinfo=UTC)
HEAD, RECONCILE, VERIFY, INSPECT, RENDER, EXTRACT = tuple(
    ToolRef(tool_id=name, version=1)
    for name in (
        "artifact.head",
        "table.reconcile",
        "table.verify_reconciliation",
        "table.inspect",
        "document.render",
        "document.extract",
    )
)
SCOPE = ResourceSelector(slot="workspace")
ACTIONS = (
    ("orders", "Read original purchase orders", HEAD),
    ("receipts", "Read original accepted receipts", HEAD),
    ("reconcile", "Compute current remaining supplier quantities", RECONCILE),
    ("verify", "Independently check actual table arithmetic and coverage", VERIFY),
    ("inspect", "Read the actual calculated workbook rows", INSPECT),
    ("packet", "Render a source-linked Word packet using the native table output", RENDER),
    ("readback", "Read the actual saved Word packet back", EXTRACT),
)


def ability(key, target, *, locked_container=False):
    def handoff(source, dest, source_tool, target_tool, output, argument):
        return ArgumentHandoff(
            source_step=source,
            target_step=dest,
            source_tool=source_tool,
            target_tool=target_tool,
            output_pointer=output,
            argument_pointer=argument,
        )

    template = PreparationTemplate(
        slots=(PreparationSlot(key="workspace", type="reference", reference_kind="workspace"),),
        resources=(SCOPE,),
        checks=(
            CompletionCheckTemplate(
                key="table",
                description="Native reconciliation verified",
                tool=VERIFY,
                pointer="/valid",
                expected=LiteralValue(value=True),
                resources=(SCOPE,),
                dependencies=(SCOPE,),
            ),
            CompletionCheckTemplate(
                key="packet",
                description="Saved Word content read back",
                tool=EXTRACT,
                pointer="/preview_complete",
                expected=LiteralValue(value=True),
                resources=(SCOPE,),
                dependencies=(SCOPE,),
            ),
        ),
        handoffs=(
            handoff("orders", "reconcile", HEAD, RECONCILE, "/artifacts/0", "/orders"),
            handoff("receipts", "reconcile", HEAD, RECONCILE, "/artifacts/0", "/receipts"),
            handoff("orders", "verify", HEAD, VERIFY, "/artifacts/0", "/request/orders"),
            handoff("receipts", "verify", HEAD, VERIFY, "/artifacts/0", "/request/receipts"),
            handoff("reconcile", "verify", RECONCILE, VERIFY, "/artifacts/0", "/report"),
            handoff("reconcile", "inspect", RECONCILE, INSPECT, "/artifacts/0", "/source"),
            handoff("reconcile", "packet", RECONCILE, RENDER, "/artifacts", "/sources"),
            handoff("inspect", "packet", INSPECT, RENDER, "/preview_json", target),
            handoff("packet", "readback", RENDER, EXTRACT, "/artifacts/0", "/source"),
        ),
        slot_arguments=tuple(
            SlotArgument(
                target_step=s,
                target_tool=t,
                argument_pointer="/resource_id",
                source=SlotValue(slot="workspace", field="native_id"),
            )
            for s, t in (("orders", HEAD), ("receipts", HEAD), ("packet", RENDER))
        )
        + (
            (
                SlotArgument(
                    target_step="packet",
                    target_tool=RENDER,
                    argument_pointer="/data",
                    source=LiteralValue(
                        value={
                            "title": "Supplier analysis",
                            "sections": [
                                {
                                    "paragraphs": ["MODEL PLACEHOLDER MUST BE REPLACED"],
                                }
                            ],
                        }
                    ),
                ),
            )
            if locked_container
            else ()
        ),
    )
    support = LearningObservation(entry_version_id="native-seed:1", quote="Reported procedure")
    return SeedAbility(
        key,
        CapabilityDefinition(
            name="Prepare supplier packet " + key,
            outcome="Calculate supplier quantities and render a source-linked Word packet " + key,
            conditions=("Use exact current native artifacts.",),
            exclusions=("No external APIs, model provider or physical-delivery claim.",),
            steps=tuple(
                CapabilityStep(key=s, action=a, role="Preparer", support=(support,))
                for s, a, t in ACTIONS
            ),
        ),
        template,
        tuple(StepTool(step_key=s, tool=t) for s, a, t in ACTIONS),
        "Read purchase-orders.csv and goods-receipts.csv, reconcile into XLSX, "
        "verify arithmetic, inspect the saved rows, transfer the exact saved row text and "
        "report references to document.render, then extract the saved DOCX. "
        "This is a reported bounded local procedure, not independent company performance.",
    )


class AuthoredFormatModel:
    def __init__(self):
        self.calls = []
        self.procedures = {}
        self.attempts = {}

    def install(self, seeded, abilities):
        self.procedures = {
            r.capability_id: a for r, a in zip(seeded.records, abilities, strict=True)
        }

    def next(self, context):
        frame = context.frame
        self.calls.append((frame.request.command_id, frame.model_calls))
        steps = {s.local_step_key: s for s in frame.request.step_bindings}
        if not frame.plan_history:
            previous = None
            planned = []
            for step in frame.request.step_bindings:
                planned.append(
                    WorkPlanStep(
                        key=step.key,
                        action=step.local_step_key,
                        depends_on=(previous,) if previous else (),
                    )
                )
                previous = step.key
            return WorkDecision(
                kind="plan",
                plan=WorkPlan(
                    version=1,
                    reason="Calculate, verify, transfer exact receipts, then render and read back.",
                    steps=tuple(planned),
                    completion_keys=tuple(c.key for c in frame.request.checks),
                ),
            )
        valid = {
            frame.invocation_steps[r.command_id]: r
            for r in frame.results
            if r.status == "completed" and r.command_id not in frame.invalidated_commands
        }
        pending = next((s for s in frame.request.step_bindings if s.key not in valid), None)
        if pending is None:
            return WorkDecision(
                kind="complete", evidence_commands=tuple(r.command_id for r in valid.values())
            )
        work_id = frame.request.command_id
        workspace = next(iter(frame.request.resource_ids))
        reconcile = dict(
            orders={},
            receipts={},
            as_of=NOW.isoformat(),
            output_id=work_id + ":analysis",
            output_format="xlsx",
        )
        local = pending.local_step_key
        args = (
            dict(resource_id=workspace, artifact_id="purchase-orders.csv")
            if local == "orders"
            else dict(resource_id=workspace, artifact_id="goods-receipts.csv")
            if local == "receipts"
            else reconcile
            if local == "reconcile"
            else dict(request=reconcile, report={}, report_sheet="Results")
            if local == "verify"
            else dict(source={}, sheet="Results")
            if local == "inspect"
            else dict(
                resource_id=workspace,
                output_id=work_id + ":packet",
                output_format="docx",
                data=dict(
                    title="Supplier analysis",
                    sections=[
                        dict(
                            heading="Native analysis",
                            paragraphs=["MODEL PLACEHOLDER MUST BE REPLACED"],
                        )
                    ],
                ),
                sources=[],
            )
            if local == "packet"
            else dict(source={})
        )
        refs = []
        if local == "packet" and any(
            c.pointer == "/data" for c in frame.request.argument_constraints
        ):
            # Structured output includes the native default even when the frozen
            # literal omitted it. The fixed semantic value remains empty.
            args["data"]["sections"][0]["heading"] = ""
        attempt = self.attempts.get(work_id, 0)
        incorrect = local == "packet" and attempt == 0
        if local == "packet" and attempt == 1:
            # A handoff never invents missing parent arrays or appends elements.
            args["data"]["sections"] = []
        for handoff in frame.request.handoffs:
            if handoff.target_step != pending.key:
                continue
            source = valid[handoff.source_step]
            if incorrect and handoff.source_tool == INSPECT:
                source = valid[steps["orders"].key]
            refs.append(
                InvocationInputReference(
                    target_pointer=handoff.argument_pointer,
                    source_command_id=source.command_id,
                    output_pointer=handoff.output_pointer,
                )
            )
        if local == "packet":
            self.attempts[work_id] = attempt + 1
        return WorkDecision(
            kind="invoke",
            step_key=pending.key,
            invocation=ToolInvocation(
                command_id=work_id + ":" + local + ":" + str(frame.model_calls),
                tool=pending.tools[0],
                arguments_json=json.dumps(args),
            ),
            input_references=tuple(refs),
        )


@pytest.mark.parametrize(
    "locked_container", [False, True], ids=["free-container", "fixed-container"]
)
def test_native_table_to_document_wrong_source_missing_parent_and_corrected_handoff(
    connection_factory, postgres_database_url, tmp_path, locked_container
):
    with connection_factory() as connection:
        db = connection.execute(
            "select current_database(),oid from pg_database where datname=current_database()"
        ).fetchone()
    root = tmp_path / "proof"
    root.mkdir()
    (root / "database.json").write_text(json.dumps(dict(name=db[0], oid=db[1])))
    abilities = (
        ability("body-array", "/data/sections/0/paragraphs/0", locked_container=locked_container),
    )
    _runtime, host, p, model, seeded, upload = installed_company(
        connection_factory,
        tmp_path,
        TenantId("format-handoff-native"),
        NOW,
        abilities=abilities,
        wrap_model=lambda original: AuthoredFormatModel(),
    )
    upload(
        "purchase-orders.csv",
        b"order_id,line_id,ordered_quantity,unit,due_at\nPO100,1,100,kg,2026-10-27T12:00:00-07:00\n",
        "text/csv",
        revision=1,
    )
    upload(
        "goods-receipts.csv",
        b"receipt_id,order_id,line_id,received_quantity,unit\nGR100,PO100,1,80,kg\n",
        "text/csv",
        revision=1,
    )
    receipts = []
    for index, ability_ in enumerate(abilities):
        work_id = "native-format-" + ability_.key
        admitted = host.work.prepare_intent(
            p, work_id, ability_.definition.name, ability_.definition.outcome, "execute"
        )
        assert admitted is not None and admitted.request.preparation_version == 1
        assert len(admitted.request.handoffs) == 9
        frame = run_until_wait_or_terminal(host, p, work_id, max_ticks=15)
        assert any("Select the exact confirmed predecessor result." in m for m in frame.messages)
        if index == 0:
            assert frame.status == "completed", frame.model_dump_json()
            report = host.artifacts.reference(p, "company-files", work_id + ":analysis")
            packet = host.artifacts.reference(p, "company-files", work_id + ":packet")
            report_rows = read_table(host.artifacts.read(p, report), report.media_type, "Results")
            assert len(report_rows) == 1 and report_rows[0]["outstanding"] == "20"
            assert report_rows[0]["received"] == "80" and report_rows[0]["exception"] is True
            raw = host.artifacts.read(p, packet)
            pages = extract_document(raw, packet.media_type)
            text = "\n".join(page["text"] for page in pages)
            assert "PO100" in text and '"outstanding":"20"' in text and '"received":"80"' in text
            manifest = host.artifacts.manifest(p, packet)
            assert len(manifest.sources) == 1
            source = manifest.sources[0]
            assert source.artifact_id == report.artifact_id and source.sha256 == report.sha256
            assert source.logical_revision == report.logical_revision
            assert source.evidence_id and source.payload_digest
            inspect_result = next(r for r in frame.results if r.tool == INSPECT)
            render_invocation = next(i for i in frame.invocations if i.tool == RENDER)
            assert (
                json.loads(render_invocation.arguments_json)["data"]["sections"][0]["paragraphs"][0]
                == json.loads(inspect_result.data_json)["preview_json"]
            )
            assert "MODEL PLACEHOLDER" not in text
            assert (
                json.loads(next(r for r in frame.results if r.tool == VERIFY).data_json)["valid"]
                is True
            )
            assert len([i for i in frame.invocations if i.tool == RENDER]) == 1
            assert len(frame.invocation_sources) == 7
            assert any(
                "Correct the declared typed source or argument." in m for m in frame.messages
            )
            assert model.attempts[work_id] == 3
            if locked_container:
                for mutate in ("title", "heading"):
                    arguments = json.loads(render_invocation.arguments_json)
                    if mutate == "title":
                        arguments["data"]["title"] = "Changed without approval"
                    else:
                        arguments["data"]["sections"][0]["heading"] = "Changed without approval"
                    with pytest.raises(ToolRejected) as rejected:
                        materialize_handoffs(
                            host.dispatcher,
                            p,
                            frame,
                            render_invocation.model_copy(
                                update={"arguments_json": json.dumps(arguments)}
                            ),
                            frame.invocation_steps[render_invocation.command_id],
                            frame.invocation_sources[render_invocation.command_id],
                        )
                    assert rejected.value.feedback.code == "grounded_argument_changed"
            (root / "packet.docx").write_bytes(raw)
            (root / "analysis.xlsx").write_bytes(host.artifacts.read(p, report))
            (root / "packet-text.json").write_text(json.dumps(pages))
            (root / "packet-manifest.json").write_text(manifest.model_dump_json())
            (root / "report-manifest.json").write_text(
                host.artifacts.manifest(p, report).model_dump_json()
            )
            # A prior published payload may still reach the runtime on authorized
            # historical replay. Both boundaries reject array aliases explicitly.
            binding = seeded.bindings[0]
            for token in ("-1", "01", chr(0x661), "-"):
                pointer = "/data/sections/" + token + "/paragraphs/0"
                invalid_handoffs = tuple(
                    h.model_copy(update={"argument_pointer": pointer})
                    if h.target_tool == RENDER and h.argument_pointer.startswith("/data/")
                    else h
                    for h in binding.preparation.handoffs
                )
                invalid_binding = binding.model_copy(
                    update={
                        "version": 2,
                        "preparation": binding.preparation.model_copy(
                            update={"handoffs": invalid_handoffs}
                        ),
                    }
                )
                with pytest.raises(ValueError, match="canonical array index"):
                    host.execution.publish(p, invalid_binding)
                original = frame.request.handoffs
                runtime_handoffs = tuple(
                    h.model_copy(update={"argument_pointer": pointer})
                    if h.target_tool == RENDER and h.argument_pointer.startswith("/data/")
                    else h
                    for h in original
                )
                refs = tuple(
                    r.model_copy(update={"target_pointer": pointer})
                    if r.target_pointer.startswith("/data/")
                    else r
                    for r in frame.invocation_sources[render_invocation.command_id]
                )
                replay = frame.model_copy(
                    update={
                        "request": frame.request.model_copy(update={"handoffs": runtime_handoffs})
                    }
                )
                with pytest.raises(ToolRejected) as rejected:
                    materialize_handoffs(
                        host.dispatcher,
                        p,
                        replay,
                        render_invocation,
                        frame.invocation_steps[render_invocation.command_id],
                        refs,
                    )
                assert rejected.value.feedback.code == "handoff_pointer_invalid"
            assert host.execution.read(p, binding.capability, 1) == binding
        assert host.work.read(p, work_id) == frame
        (root / (work_id + ".json")).write_text(frame.model_dump_json())
        receipts.append(
            dict(
                work_id=work_id,
                status=frame.status,
                model_calls=frame.model_calls,
                tool_calls=frame.tool_calls,
                messages=frame.messages,
                invocation_source_count=len(frame.invocation_sources),
            )
        )
    paths = (
        "src/fyralis/execution/handoffs.py",
        "src/fyralis/app/capability_execution.py",
        "src/fyralis/connectors/operations/local_formats.py",
        "tests/support/modular_company_seed.py",
        "tests/execution/test_modular_company_preparation.py",
    )
    (root / "proof.json").write_text(
        json.dumps(
            dict(
                provider_calls=0,
                database=dict(name=db[0], oid=db[1]),
                receipts=receipts,
                source_snapshot_time="post-proof, not process-start",
                source_hashes={p: hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in paths},
            ),
            indent=2,
        )
    )
