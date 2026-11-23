from fyralis.evidence import EvidenceLedger
from fyralis.foundation import PrincipalContext
from tests.support.simulated_founder_sources import FOUNDER, TENANT, ingest


def test_native_simulated_sources_reach_current_routes_and_private_mail_stays_scoped(
    connection_factory, tmp_path
):
    result = ingest(connection_factory, tmp_path)
    assert result["provider_records"] == 20
    assert set(result["source_counts"]) == {"slack", "jira", "notion", "gmail"}
    assert result["canonical_pending_evidence"] >= 20
    ledger = EvidenceLedger(connection_factory)
    owner = PrincipalContext(tenant_id=TENANT, principal_id=FOUNDER, policy_version=1)
    peer = owner.model_copy(update={"principal_id": "principal:taylor@rook.invalid"})
    for source in result["mail_evidence_ids"]:
        assert ledger.get(TENANT, source, owner) is not None
        assert ledger.get(TENANT, source, peer) is None
