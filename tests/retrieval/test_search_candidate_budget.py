"""Default expanded Search reaches its 4x candidate window beyond the former100 cap."""

import pytest
from pydantic import ValidationError

from fyralis.foundation import RunId
from fyralis.retrieval import BootstrapMode, PostgresRetrieval, SearchAnchorSet, SearchRequest
from fyralis.retrieval.types import ProgramReceiptSummary
from tests.retrieval.conftest import commit_evidence, principal


def test_expanded_search_candidate_window_and_metadata_replay(
    connection_factory, evidence_ledger, tenant
):
    for i in range(165):
        commit_evidence(
            evidence_ledger,
            tenant,
            source="capacity",
            item=str(i),
            content=f"Needletoken operation {i}.",
        )
    viewer = principal(tenant)
    retrieval = PostgresRetrieval(connection_factory)
    snapshot = retrieval.freeze_snapshot(tenant, viewer, RunId("expanded-candidate-budget"))
    request = SearchRequest(
        questions=("Needletoken",),
        snapshot=snapshot,
        anchors=SearchAnchorSet(mode=BootstrapMode.ANSWER),
    )
    result = retrieval.search(tenant, viewer, request)
    receipts = result.information_needs[0].program_receipts
    assert max(p.candidate_count for p in receipts) == 160
    assert len(result.results.visible_evidence) == 40
    assert result.results.budget_report.consumed_characters <= 40_000
    assert PostgresRetrieval(connection_factory).search(tenant, viewer, request) == result
    assert (
        ProgramReceiptSummary(
            program_id="p", pathway="lexical", candidate_count=200
        ).candidate_count
        == 200
    )
    with pytest.raises(ValidationError):
        ProgramReceiptSummary(program_id="p", pathway="lexical", candidate_count=201)
