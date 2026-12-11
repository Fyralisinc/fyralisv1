"""An approved ordinary worker releases Collections evidence for scoped processing."""

import asyncio
from threading import Event

from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.staff_collections_evidence import (
    STAFF_COLLECTIONS_SOURCE,
    staff_collection_reference,
)
from fyralis.connectors import normalize_document
from fyralis.tools import PostgresToolAuthority
from scripts.company_work_preview import FiniteWorkLoop
from tests.product.test_staff_workflow_presets import _start
from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence
from tests.support.shaurya_tamarind_qualification import (
    AGING,
    AGING_SOURCE,
    BANK,
    BANK_SOURCE,
    DEALER,
    INVOICE,
    OPENING_CUTOFF,
    OWNER,
    SALES,
    Clock,
    FixtureAsk,
    mount,
)
from tests.support.staff_workflow_host import IMPORTER, PREVIEW


def test_reviewed_worker_releases_staff_evidence_for_exact_owner(
    postgres_database_url,
    tmp_path,
):
    async def journey(connect):
        requests = []

        class RecordingAsk(FixtureAsk):
            def deliberate(self, request):
                requests.append(request)
                return super().deliberate(request)

        host = mount(connect, tmp_path, RecordingAsk(), Clock())
        app = host.runtime
        owner = host.principals[OWNER]
        host.source(
            AGING_SOURCE,
            AGING,
            [
                {
                    "account": DEALER,
                    "bill": INVOICE,
                    "overdue_rupees": "1760000",
                    "days_late": "55",
                    "rep": SALES,
                    "reporting_cutoff": OPENING_CUTOFF,
                }
            ],
        )
        host.source(
            BANK_SOURCE,
            BANK,
            [
                {
                    "account": DEALER,
                    "bill": INVOICE,
                    "posting": "TR-60",
                    "allocated_rupees": "210000",
                    "currency": "NPR",
                    "reporting_cutoff": OPENING_CUTOFF,
                }
            ],
        )
        browser = await host.session(OWNER, shaurya_workspace=True)
        preview = (await _start(browser, "collections"))["staff_case_preview"]
        await browser("POST", "/api/work/staff-cases/confirm", {"token": preview["token"]})
        _ledger(connect, owner.tenant_id)
        document = normalize_document(
            _occurrence(owner.tenant_id, _entitlement(str(owner.principal_id)))
        )
        unrelated = app.evidence.append_document_revision(document, "unrelated-worker-document")
        foreign_ids = tuple(item.evidence_id for item in unrelated.inserted_evidence)

        def statuses(evidence_id):
            with connect() as conn:
                return conn.execute(
                    "SELECT status, attempts FROM evidence.route_outbox "
                    "WHERE tenant_id=%s AND evidence_id=%s",
                    (owner.tenant_id, evidence_id),
                ).fetchone()

        worker = FiniteWorkLoop(
            host.work,
            owner,
            seconds=20,
            join_timeout=5,
            document_sources=(STAFF_COLLECTIONS_SOURCE,),
        )
        worker.start()
        try:
            async with asyncio.timeout(15):
                while True:
                    manifest = host.work.staff_cases.collection_evidence.current(
                        owner,
                        DEALER,
                        INVOICE,
                    )
                    if manifest and statuses(manifest.sections[0].evidence_id):
                        break
                    await asyncio.sleep(0.1)
        finally:
            worker.close()
        evidence_id = manifest.sections[0].evidence_id
        assert statuses(evidence_id) == ("pending", 0)
        assert foreign_ids and all(statuses(foreign_id) is None for foreign_id in foreign_ids)
        assert unrelated.route_event_id is not None
        assert app.document_routes.run_once(
            owner.tenant_id,
            "other-document-worker",
            event_ids=(unrelated.route_event_id,),
        )
        assert all(statuses(foreign_id) == ("pending", 0) for foreign_id in foreign_ids)

        assert not app.assimilation.run_once(
            owner.tenant_id,
            host.principals[SALES],
            "wrong-owner",
            limit=1,
            source_instance_id=STAFF_COLLECTIONS_SOURCE,
        )
        assert statuses(evidence_id) == ("pending", 0)
        importer = host.principals[IMPORTER]
        authority = PostgresToolAuthority(
            connect,
            can_manage=lambda caller, tenant: caller == importer and tenant == owner.tenant_id,
            publication_fence=host.work.authority.publication_fence,
        )
        grant = authority.grant(owner, PREVIEW)
        revoked = grant.model_copy(update={"revoked": True})
        authority.put_grant(importer, revoked, expected=grant)
        assert not app.assimilation.run_once(
            owner.tenant_id,
            owner,
            "revoked-source",
            limit=1,
            source_instance_id=STAFF_COLLECTIONS_SOURCE,
        )
        assert statuses(evidence_id) == ("pending", 0)
        authority.put_grant(importer, grant, expected=revoked)

        def assimilation_worker(*, proof, allowance):
            checked = Event()

            def admit(principal, source):
                assert (principal, source) == (owner, STAFF_COLLECTIONS_SOURCE)
                checked.set()
                if not proof or not allowance:
                    raise PermissionError("The synthetic stage needs its own proof and allowance")

            return FiniteWorkLoop(
                host.work,
                owner,
                seconds=20,
                join_timeout=5,
                document_sources=(STAFF_COLLECTIONS_SOURCE,),
                assimilation_admission=admit,
            ), checked

        for proof, allowance in ((False, True), (True, False)):
            blocked, checked = assimilation_worker(proof=proof, allowance=allowance)
            blocked.start()
            try:
                assert checked.wait(5)
            finally:
                blocked.close()
            assert statuses(evidence_id) == ("pending", 0)
            assert not requests
            assert not requests

        approved, checked = assimilation_worker(proof=True, allowance=True)
        approved.start()
        try:
            async with asyncio.timeout(15):
                while statuses(evidence_id) != ("published", 1):
                    await asyncio.sleep(0.1)
        finally:
            approved.close()
        assert checked.is_set() and requests
        invoice = app.objects.resolve_source_reference(
            owner.tenant_id,
            staff_collection_reference(DEALER, INVOICE),
            owner,
        )
        assert invoice is not None
        with connect() as connection:
            (event_id,) = connection.execute(
                "SELECT event_id FROM evidence.route_outbox WHERE tenant_id=%s AND evidence_id=%s",
                (owner.tenant_id, evidence_id),
            ).fetchone()
            assert connection.execute(
                "SELECT 1 FROM workflow_assimilation.learning_pending_receipts "
                "WHERE tenant_id=%s AND receipt_id=%s",
                (owner.tenant_id, f"single:{event_id}"),
            ).fetchone() == (1,)
        saved = app.assimilation_jobs.get_job(owner.tenant_id, event_id)
        assert saved and saved.evidence_id == evidence_id and saved.terminal_outcome
        receipt = saved.terminal_outcome.object_state_receipt
        assert receipt and any(update.object_id == invoice.object_id for update in receipt.updates)
        assert statuses(evidence_id) == ("published", 1)
        assert all(statuses(foreign_id) == ("pending", 0) for foreign_id in foreign_ids)
        assert not app.assimilation.run_once(
            owner.tenant_id,
            owner,
            "reviewed-owner-replay",
            limit=1,
            source_instance_id=STAFF_COLLECTIONS_SOURCE,
        )

    with ConnectionPool(postgres_database_url, reset=reset_pool_connection) as pool:
        asyncio.run(journey(pool.connection))
