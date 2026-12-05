"""A captured human correction revises one native ability and transfers to new orders."""

import asyncio
import json
from datetime import UTC, datetime

import pytest

from fyralis.app import TeachingCapture, TeachingStep
from fyralis.connectors import read_table
from fyralis.execution import WorkPreparationNeeded
from fyralis.foundation import EvidenceId, TenantId
from fyralis.product.demonstrations import ProductDemonstrationHttpApp
from tests.execution.test_modular_company_preparation import (
    installed_company,
    run_until_wait_or_terminal,
)
from tests.execution.test_modular_origins import http
from tests.support.modular_company_teaching import (
    SPLIT_DELIVERY_RULE,
    learn_supplier_correction,
    supplier_rule_ability,
)
from tests.support.modular_company_workflows import default_seed_abilities


@pytest.mark.parametrize("check_denials", [False, True], ids=["positive", "denials"])
def test_app_capture_native_state_learning_same_capability_and_held_out_transfer(
    connection_factory, tmp_path, check_denials
):
    now = datetime(2026, 10, 29, 19, tzinfo=UTC)
    abilities = (supplier_rule_ability(False), *default_seed_abilities()[1:])
    runtime, host, p, model, seeded, upload = installed_company(
        connection_factory,
        tmp_path,
        TenantId("supplier-native-teaching"),
        now,
        abilities=abilities,
    )
    original, old_binding = seeded.records[0], seeded.bindings[0]
    assert original.version == old_binding.version == 1
    old_rule_constraints = [
        argument.source.value
        for argument in old_binding.preparation.slot_arguments
        if argument.argument_pointer in {"/overdue_only", "/request/overdue_only"}
    ]
    assert old_rule_constraints == [False, False]

    def inputs(orders, receipts, revision):
        upload(
            "purchase-orders.csv",
            ("order_id,line_id,ordered_quantity,unit,due_at\n" + orders).encode(),
            "text/csv",
            revision=revision,
        )
        upload(
            "goods-receipts.csv",
            ("receipt_id,order_id,line_id,received_quantity,unit\n" + receipts).encode(),
            "text/csv",
            revision=revision,
        )

    def execute(work_id):
        admitted = host.work.prepare_intent(
            p,
            work_id,
            original.definition.name,
            original.definition.outcome,
            "execute",
        )
        assert admitted is not None and admitted.request.preparation_version == 1
        done = run_until_wait_or_terminal(host, p, work_id)
        assert done.status == "completed", done.model_dump_json()
        report = host.artifacts.reference(p, "company-files", work_id + ":supplier-exceptions")
        rows = read_table(host.artifacts.read(p, report), report.media_type, "Results")
        return done, report, {row["order_id"]: row for row in rows}

    inputs(
        "PO100,1,100,kg,2026-10-30T12:00:00-07:00\n"
        "PO200,1,50,kg,2026-10-27T12:00:00-07:00\n"
        "PO400,1,20,kg,\n",
        "GR100,PO100,1,80,kg\nGR200,PO200,1,40,kg\nGR400,PO400,1,10,kg\n",
        1,
    )
    initial, report, rows = execute("teaching-initial-report")
    assert rows["PO100"]["outstanding"] == "20"
    assert rows["PO100"]["status"] == "pending" and rows["PO100"]["exception"] is True
    assert rows["PO200"]["status"] == "overdue" and rows["PO200"]["exception"] is True
    assert rows["PO400"]["status"] == "unknown" and rows["PO400"]["exception"] is True
    initial_source_ids = tuple(
        source.evidence_id
        for source in host.artifacts.manifest(p, report).sources
        if source.evidence_id
    )

    # The product capture reads actual immutable artifact bytes and native action
    # receipts. The browser supplies no raw Evidence, payload digests or proof result.
    capture = TeachingCapture(
        command_id="human-split-delivery-correction",
        provider_object_id=seeded.company.object_id,
        demonstrator_object_id=seeded.actor.object_id,
        scope=original.definition.name,
        narration="The first report flags pending split deliveries; revise this reported method.",
        artifacts=(report,),
        action_command_ids=tuple(
            result.command_id
            for result in initial.results
            if result.status == "completed" and result.tool.tool_id == "table.verify_reconciliation"
        ),
        steps=(
            TeachingStep(
                key="split-delivery-rule",
                action="Classify remaining accepted quantity using the promised date.",
                artifact_indexes=(0,),
                rationale=SPLIT_DELIVERY_RULE,
                meaning="observed_practice",
                omissions=("An absent promised date remains unknown.",),
            ),
        ),
        corrects_evidence_id=seeded.demonstrations[0],
        correction=SPLIT_DELIVERY_RULE,
    )
    assert len(capture.action_command_ids) == 1
    app = ProductDemonstrationHttpApp(runtime.demonstrations, authenticate=lambda headers: p)
    status, response = asyncio.run(
        http(app, "/demonstrations/capture", body=capture.model_dump(mode="json"))
    )
    assert status == 201 and response["status"] == "saved_for_learning"
    correction_id = EvidenceId(response["evidence_id"])
    assert asyncio.run(
        http(app, "/demonstrations/capture", body=capture.model_dump(mode="json"))
    ) == (status, response)
    correction = runtime.demonstrations.read(p, correction_id)
    assert correction.corrects_evidence_id == seeded.demonstrations[0]
    assert runtime.evidence.get(p.tenant_id, correction_id, p).candidate.author_locator == (
        "person-object:" + str(seeded.actor.object_id)
    )
    assert host.work.read(p, initial.request.command_id) == initial
    assert host.execution.read(p, old_binding.capability, 1, current=False) == old_binding
    before_contacts = len(model.calls)
    if check_denials:
        with pytest.raises(PermissionError):
            host.execution.read(p, old_binding.capability, 1)
        with pytest.raises((WorkPreparationNeeded, PermissionError)):
            host.work.prepare_intent(
                p,
                "blocked-before-correction-review",
                original.definition.name,
                original.definition.outcome,
                "execute",
            )
        assert len(model.calls) == before_contacts

    revision = learn_supplier_correction(
        connection_factory,
        p,
        runtime=runtime,
        host=host,
        seeded=seeded,
        correction_evidence_id=correction_id,
        clock=host.clock,
    )
    assert revision.record.capability_id == original.capability_id
    assert revision.record.version == revision.record.definition_version == 2
    assert revision.binding.capability.version == 2 and revision.binding.version == 1
    assert revision.authored_learning_calls == 1
    assert revision.correction_evidence_id in revision.binding.demonstrations
    assert revision.binding.demonstration_bases[0].correction_evidence_ids == (correction_id,)
    corrected_values = [
        argument.source.value
        for argument in revision.binding.preparation.slot_arguments
        if argument.argument_pointer in {"/overdue_only", "/request/overdue_only"}
    ]
    assert corrected_values == [True, True]
    assert {
        view.record.capability_id
        for view in host.execution.capabilities.catalog(p, (seeded.company.object_id,))
    } == {record.capability_id for record in seeded.records}
    assert revision.state_entry_version_id in {
        observation.entry_version_id
        for step in revision.record.definition.steps
        for observation in step.support
    }
    assert correction_id in host.execution.capabilities.source_evidence_ids(
        p, (host.execution.capabilities.current(p, original.capability_id),)
    )
    # No previously admitted work or original receipt has been revised or resumed.
    assert host.work.read(p, initial.request.command_id) == initial
    assert host.artifacts.read(p, report)
    replay = learn_supplier_correction(
        connection_factory,
        p,
        runtime=runtime,
        host=host,
        seeded=seeded,
        correction_evidence_id=correction_id,
        clock=host.clock,
    )
    assert replay.record == revision.record and replay.binding == revision.binding
    assert replay.authored_learning_calls == 0 and len(model.calls) == before_contacts

    # PO500 and PO600 were absent from all demonstrated input/output artifacts.
    # Both use the same ordinary preparer, binding and tool composition.
    for index, (case_id, due, expected_status, flagged) in enumerate(
        (
            ("PO500", "2026-10-30T12:00:00-07:00", "pending", False),
            ("PO600", "2026-10-27T12:00:00-07:00", "overdue", True),
        ),
        start=2,
    ):
        inputs(
            f"{case_id},1,200,kg,{due}\nPO400,1,20,kg,\n",
            f"GR{case_id},{case_id},1,150,kg\nGR400,PO400,1,10,kg\n",
            index,
        )
        done, heldout_report, heldout = execute("held-out:" + case_id)
        assert done.request.capability_id == original.capability_id
        assert done.request.capability_version == 2
        assert done.request.execution_binding_version == 1
        assert heldout[case_id]["outstanding"] == "50"
        assert heldout[case_id]["status"] == expected_status
        assert heldout[case_id]["exception"] is flagged
        assert heldout["PO400"]["status"] == "unknown"
        assert heldout["PO400"]["outstanding"] == "10"
        assert heldout["PO400"]["exception"] is False
        assert all(
            source.evidence_id not in initial_source_ids
            for source in host.artifacts.manifest(p, heldout_report).sources
        )
        verification = json.loads(done.results[-1].data_json)
        assert verification["valid"] is True
        assert done.request.max_model_calls == 50 and done.request.max_tool_calls == 32
    assert host.work.read(p, initial.request.command_id) == initial
