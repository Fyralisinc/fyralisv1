from fyralis.app.company_view import CompanyView
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, RunId
from fyralis.objects import ObjectRegistry
from tests.support.observed_states import _seed_connected_observed_states


def test_company_view_is_portable_and_respects_principal_scope(connection_factory, instant, tenant):
    evidence_ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    object_registry = ObjectRegistry(
        connection_factory, evidence_ledger, clock=FrozenClock(instant)
    )
    principal, _, projects, _ = _seed_connected_observed_states(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        compartments=("engineering",),
        owner_count=1,
    )
    view = CompanyView(connection_factory, principal, "Example Company", RunId("company-view"))
    snapshot = view.snapshot()
    assert snapshot["sources"]
    assert snapshot["counts"]["entries"] > 0
    assert all(
        set(entry["sources"]) <= snapshot["sources"].keys()
        for obj in snapshot["objects"]
        for entry in obj["entries"]
    )
    assert view.history(str(projects[0].object_id))["history"]
    public = CompanyView(
        connection_factory,
        principal.model_copy(update={"compartments": frozenset()}),
        "Example Company",
        RunId("public-company-view"),
    )
    assert public.snapshot()["sources"] == {}
    assert public.snapshot()["counts"]["entries"] == 0
