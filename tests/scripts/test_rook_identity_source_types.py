"""The source-only identity adapter must also satisfy downstream source typing."""

import json
from pathlib import Path

import pytest

from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import RunId
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from scripts.run_rook_identity import source_candidate
from tests.support.objects_postgres_registry import _principal


@pytest.mark.parametrize("source", ["slack", "standup", "jira", "notion"])
def test_source_type_survives_real_evidence_and_retrieval(connection_factory, tenant, source):
    row = json.loads(
        Path(f"benchmarks/rook_company_two_month_v1/sources/{source}.jsonl")
        .read_text()
        .splitlines()[0]
    )
    candidate = source_candidate(row, tenant)
    ledger = EvidenceLedger(connection_factory)
    ledger.register_source(
        SourceDescriptor(
            tenant_id=tenant,
            source_instance_id=candidate.source_instance_id,
            descriptor_version=1,
            source_type=source,
            semantic_role="company source",
            authority_notes="source authored",
            freshness_notes="availability order",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    result = ledger.append(candidate, "source-type")
    context = PostgresRetrieval(connection_factory).bootstrap(
        tenant,
        _principal(tenant, *row["required_compartments"]),
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("source-type"),
            trigger_evidence_id=result.evidence.evidence_id,
        ),
    )
    assert context.visible_evidence
    assert all(e.signal_type == f"rook_fixture.{source}.content" for e in context.visible_evidence)
    assert candidate.content == row["content"]
