"""Native finite supplier mandate: current report, source replacement and bounded repair."""

import json
from datetime import timedelta

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.connectors.operations.local_formats import read_table
from fyralis.execution import CapabilityBindingRef
from fyralis.foundation import FrozenClock
from fyralis.tools import canonical_json
from scripts.company_work_preview import LocalWorkConfig, ReviewedCompanyWork
from tests.execution.test_modular_company_preparation import installed_company
from tests.support.modular_company_conditions import (
    REPORT,
    wrap_maintained_model,
)
from tests.support.modular_company_seed import NoSemanticCalls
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
    source_runtime, source_host, p, model, seed, upload = installed_company(
        connection_factory,
        tmp_path,
        tenant,
        instant,
        wrap_model=wrap_maintained_model,
    )
    source = source_runtime.evidence.get(tenant, seed.sources[0], p)
    name = seed.company.canonical_name
    start = source.candidate.content.index(name)
    config = LocalWorkConfig.model_validate_json(
        canonical_json(
            {
                "policy_id": "normal-maintained-report",
                "policy_version": 1,
                "workspaces": [
                    {"resource_id": "company-files", "root": str(tmp_path / "workspace")}
                ],
                "tools": [
                    b.ref.model_dump()
                    for b in source_host.bindings
                    if b.ref.tool_id.startswith(("artifact.", "table."))
                ],
                "bindings": [
                    CapabilityBindingRef(
                        capability_id=b.capability.capability_id,
                        capability_version=b.capability.version,
                        binding_version=b.version,
                    ).model_dump()
                    for b in seed.bindings[:1]
                ],
                "references": [
                    {
                        "key": "workspace",
                        "native_kind": "workspace",
                        "native_id": "company-files",
                        "canonical_id": str(seed.company.object_id),
                        "evidence_id": str(source.evidence_id),
                        "payload_digest": source.stable_payload_digest,
                        "mention": {"text": name, "start": start, "end": start + len(name)},
                    }
                ],
                "maintained_reconciliations": [
                    {
                        "resource_id": "company-files",
                        "check_key": "reconciliation",
                        "orders_id": "purchase-orders.csv",
                        "receipts_id": "goods-receipts.csv",
                        "report_id": REPORT,
                        "report_sheet": "Results",
                    }
                ],
                "max_model_calls": 50,
                "max_tool_calls": 32,
                "deadline": (instant + timedelta(hours=2)).isoformat(),
            }
        )
    )
    policy = GoalHostPolicy(
        principal=p,
        actor_object_id=seed.actor.object_id,
        capability_provider_object_id=seed.company.object_id,
    )

    def reopen():
        reviewed = ReviewedCompanyWork(
            connection_factory, config, policy, model, clock=FrozenClock(instant)
        )
        runtime = compose_runtime(
            connection_factory,
            NoSemanticCalls(),
            clock=FrozenClock(instant),
            company_work_installation=reviewed.installation,
            demonstration_authorizer=reviewed.demonstration_authorizer,
        )
        reviewed.bind(runtime)
        return reviewed.installation

    host = reopen()
    ability = default_seed_abilities()[0]
    current = host.work.prepare_intent(
        p,
        "maintained-supplier",
        ability.definition.name,
        ability.definition.outcome,
        "maintain_outcome",
        values={"ends_at": (instant + timedelta(hours=2)).isoformat(), "workspace": name},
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
    host = reopen()
    worker = host.worker(principal=lambda t, a: p if a == p.principal_id else None)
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
