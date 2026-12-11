from psycopg_pool import ConnectionPool

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock
from fyralis.objects import BindEvidenceRequest, IdentityService, Mention, ObjectRegistry
from tests.retrieval.conftest import commit_evidence, principal
from tests.support.objects_identity_sequences import output


def test_intake_binds_identity_support_and_replays_with_one_checkout(
    postgres_database_url,
    connection_factory,
    tenant,
    instant,
    record_property,
):
    clock = FrozenClock(instant)
    viewer = principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=clock)
    registry = ObjectRegistry(connection_factory, ledger, clock=clock)

    class Model:
        model_version = "pool-binding-fixture"

        def identify(self, context):
            return output(context, "Cedar")

    original = commit_evidence(
        ledger, tenant, source="notes", item="introduce", content="Cedar launched."
    )
    identified = IdentityService(connection_factory, ledger, registry, Model()).resolve(
        tenant,
        viewer,
        original.evidence_id,
        "introduce-cedar",
    )
    trigger = commit_evidence(
        ledger, tenant, source="notes", item="repeat", content="Cedar expanded."
    )
    request = BindEvidenceRequest(
        tenant_id=tenant,
        principal=viewer,
        evidence_id=trigger.evidence_id,
        mention=Mention(text="Cedar", start=0, end=5),
        resolver_version="pool-binding-v1",
    )
    with ConnectionPool(postgres_database_url, min_size=1, max_size=1, timeout=1) as pool:
        pool.wait()
        pooled = ObjectRegistry(pool.connection, EvidenceLedger(pool.connection), clock=clock)
        bound = pooled.bind(request, "bind-cedar")
        assert bound.binding.object_ids == identified.created_object_ids
        assert pooled.get_binding(tenant, bound.binding.binding_id, viewer) == bound.binding
        assert pooled.bind(request, "bind-cedar") == bound
        assert pooled.current_binding(request) == bound.binding
        with pooled.atomic() as batch:
            assert batch.bind(request, "repeat-cedar").binding == bound.binding
            assert batch.current_binding(request) == bound.binding
        stats = pool.get_stats()
        record_property("pool_checkouts", stats["requests_num"])
        assert stats.get("requests_errors", 0) == 0
        assert stats["pool_available"] == stats["pool_size"] == 1
