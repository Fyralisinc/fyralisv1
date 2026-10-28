"""Native finite supplier mandate: current report, source replacement and bounded repair."""

import json
from datetime import timedelta

from fyralis.connectors.operations.local_formats import read_table
from tests.execution.test_modular_company_preparation import installed_company
from tests.support.modular_company_conditions import (
    REPORT,
    install_supplier_condition,
    wrap_maintained_model,
)
from tests.support.modular_company_workflows import default_seed_abilities


def ready(host, worker, p, work_id, *, after_revision=0):
    for _ in range(24):
        worker.run_once(limit=1)
        value = host.work.read(p, work_id)
        if value.status == "waiting" and value.outcome and value.outcome.condition == "ready":
            report = host.artifacts.head(p, "company-files", REPORT)
            if report is not None and report.logical_revision > after_revision:
                return value, report
        assert value.status not in {"needs_attention", "failed", "cancelled"}, (
            value.status,
            value.messages,
            tuple(result.feedback for result in value.results if result.feedback),
        )
    raise AssertionError("The original finite mandate did not reach verified ready")


def test_native_worker_keeps_supplier_report_current_with_original_mandate(
    connection_factory,
    tmp_path,
    tenant,
    instant,
):
    _, host, p, model, _, upload = installed_company(
        connection_factory,
        tmp_path,
        tenant,
        instant,
        wrap_model=wrap_maintained_model,
    )
    install_supplier_condition(host, p)
    ability = default_seed_abilities()[0]
    current = host.work.prepare_intent(
        p,
        "maintained-supplier",
        ability.definition.name,
        ability.definition.outcome,
        "maintain_outcome",
        values={"ends_at": (instant + timedelta(hours=2)).isoformat()},
    )
    worker = host.worker(
        principal=lambda tenant, actor: (
            p if (tenant, actor) == (p.tenant_id, p.principal_id) else None
        )
    )
    initial, first = ready(host, worker, p, current.request.command_id)
    initial_rows = read_table(host.artifacts.read(p, first), first.media_type, "Results")
    assert next(row for row in initial_rows if row["order_id"] == "PO-1")["outstanding"] == "5"
    original_reconciliation = next(
        result.command_id
        for result in initial.results
        if result.tool.tool_id == "table.reconcile" and result.status == "completed"
    )
    version, calls = initial.version, len(model.calls)
    worker.run_once(limit=1)
    stable = host.work.read(p, current.request.command_id)
    assert stable.version == version and len(model.calls) == calls
    upload(
        "goods-receipts.csv",
        b"receipt_id,order_id,line_id,received_quantity,unit\nGR-1,PO-1,1,4,kg\nGR-2,PO-1,1,1,kg\nGR-3,PO-1,1,2,kg\n",
        "text/csv",
        revision=1,
    )
    changed = host.observe(p, current.request.command_id)
    assert changed.outcome.condition == "needs_work"
    assert original_reconciliation in changed.invalidated_commands
    assert changed.request == current.request
    repaired, second = ready(
        host, worker, p, current.request.command_id, after_revision=first.logical_revision
    )
    rows = read_table(host.artifacts.read(p, second), second.media_type, "Results")
    assert next(row for row in rows if row["order_id"] == "PO-1")["outstanding"] == "3"
    assert second.sha256 != first.sha256 and host.artifacts.read(p, first)
    assert (
        repaired.request == current.request
        and repaired.model_calls < 50
        and repaired.tool_calls < 32
    )
    assert repaired.repairs <= current.request.maintenance.max_repairs
    assert repaired.plan_history[-1].version > initial.plan_history[-1].version
    assert json.loads(repaired.results[-1].data_json)["valid"] is True
