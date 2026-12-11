"""Exercise the web reader on native DTOs from all six synthetic domain adapters."""

import json
import os
import subprocess
from pathlib import Path

from fyralis.product.workflow_workspace import (
    WorkflowWorkspaceCase,
    WorkflowWorkspaceDetail,
    WorkspaceEvidence,
    WorkspaceMeasure,
    WorkspaceSubscription,
)
from tests.product import test_workflow_workspace_domains as domain_fixtures

domain = domain_fixtures.domain
NOW = domain_fixtures.NOW


def test_six_backend_workflow_envelopes_fit_the_web_reader(domain, tmp_path):
    entries = []
    for kind in ("collections", "orders", "lost_sales", "dispatch", "management", "daily"):
        data = domain(kind)
        assert data is not None and data.records
        record = data.records[0]
        sid = f"reviewed-installation-{kind}"
        selector = f"native-case-{kind}"
        row = WorkflowWorkspaceCase(
            case_id=selector,
            key=record.key,
            status="open",
            due_at=NOW,
            next_actor="Example staff",
            work_ids=(),
            work_links=(),
            evidence=tuple(
                WorkspaceEvidence(
                    evidence_id=f"test-source-{source.artifact_id}",
                    revision=source.logical_revision,
                    rows=source.row_numbers,
                )
                for source in record.source_refs
            ),
            reports=(),
            measures=tuple(
                WorkspaceMeasure(label=cell.label, value=cell.value, unit=cell.unit)
                for cell in record.cells
            ),
            reply_review_available=False,
        )
        page = WorkflowWorkspaceDetail(
            kind=kind,
            label=kind,
            status="available",
            setup_available=False,
            subscriptions=(WorkspaceSubscription(subscription_id=sid, status="active"),),
            subscription_id=sid,
            reporting_timezone="Asia/Kathmandu",
            local_date=NOW.date(),
            as_of=NOW,
            coverage="current",
            source_revision="synthetic-accepted-revision",
            snapshot_id=f"overview-{kind}",
            cases=(row,),
            active_case_ids=(selector,),
            domain=data,
        )
        exact = page.model_copy(
            update={
                "snapshot_id": f"case-{kind}",
                "selection_id": selector,
                "selected_case": row,
            }
        )
        source = page.model_copy(
            update={
                "snapshot_id": f"record-{kind}",
                "selection_id": record.source_record_id,
                "selected_record": record,
            }
        )
        entries.append(
            {
                "kind": kind,
                "subscriptionId": sid,
                "caseId": selector,
                "recordId": record.source_record_id,
                "page": page.model_dump(mode="json"),
                "exact": exact.model_dump(mode="json"),
                "source": source.model_dump(mode="json"),
            }
        )
    wire = tmp_path / "workflow-contract-responses.json"
    wire.write_text(json.dumps(entries))
    web = Path(__file__).resolve().parents[2] / "plugins/web/client"
    subprocess.run(
        [
            "node",
            "./node_modules/vitest/vitest.mjs",
            "run",
            "src/api/workflowWorkspaceContract.test.js",
        ],
        cwd=web,
        env={**os.environ, "FYRALIS_WORKSPACE_CONTRACT_WIRE": str(wire)},
        check=True,
        timeout=60,
    )
