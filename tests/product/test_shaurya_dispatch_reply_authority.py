"""Signed W90 reply and live revocation through native Learning and CEO reads."""

import asyncio
import json
from contextlib import ExitStack
from pathlib import Path
from urllib.parse import urlencode

from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.human_inquiry_qualification import CHECKS, HumanInquiryDispatchGate, source_files
from fyralis.app.pilot_worker import PilotAutomationLoop
from fyralis.app.workflow_evidence_needs import process_workflow_evidence_needs
from fyralis.foundation import EvidenceId
from fyralis.tools import PostgresToolAuthority, canonical_json
from scripts.company_work_preview import FiniteWorkLoop
from scripts.serve_company_preview import NoModel
from tests.support.shaurya_dispatch_ceo import DispatchCEO, _inquiry
from tests.support.shaurya_dispatch_fixtures import DispatchFixtureAsk
from tests.support.shaurya_dispatch_qualification import (
    CEO,
    OUTSIDER,
    OWNER,
    STAFF_WORKFLOW_RECORD_SOURCE,
    START_AT,
    Clock,
    _grant_originals,
    _mount,
    _state_receipt,
    _wait_for_issued_question_id,
    _wait_for_reply,
)
from tests.support.shaurya_dispatch_rehearsal import (
    CASE_KEY,
    DISPATCH,
    HUMAN_INBOX,
    ORIGINALS,
    RECEIVER,
    RECEIVING,
    RECEIVING_REPLY,
    ROSTER_SOURCE,
    WORKSPACE,
    activate_dispatch,
    dispatch_exports,
    publish_reviewed_roles,
    sign_receiving_reply,
    upload_original,
)
from tests.support.staff_workflow_host import IMPORTER, PREVIEW


def _withdraw_receiver_file(host, connect, role):
    importer, reader = (host.principals[name] for name in (IMPORTER, role))
    authority = PostgresToolAuthority(
        connect,
        can_manage=lambda p, tenant: p == importer and tenant == importer.tenant_id,
        publication_fence=host.work.authority.publication_fence,
    )
    grant = authority.grant(reader, PREVIEW)
    assert grant is not None
    authority.put_grant(
        importer,
        grant.model_copy(update={"resource_ids": grant.resource_ids - {ORIGINALS[RECEIVER]}}),
        expected=grant,
    )


def test_signed_puja_reply_updates_the_same_ceo_inquiry_and_tracks_source_revocation(
    postgres_database_url,
    tmp_path,
):
    # The authored receipt is a test fixture for native worker mechanics. The adapters
    # below are in-process fixtures and application startup still verifies exact source.
    root = Path(__file__).resolve().parents[2]
    proof = tmp_path / "provider-free-worker-fixture.json"
    proof.write_text(
        json.dumps(
            {
                "schema_version": "human-inquiry-native-proof-v1",
                "checks": dict.fromkeys(CHECKS, True),
                "source_files": source_files(root),
            }
        )
    )
    gate = HumanInquiryDispatchGate(proof, root)

    class NoDiscovery:
        def run_learning_pass_with_tools(self, _request, select, _prepare, **_options):
            from fyralis.semantic_loop import LearningDiscoveryOutput

            select(LearningDiscoveryOutput())

    async def exercise(connect):
        clock = Clock()
        clock.set(START_AT)
        intake = DispatchFixtureAsk()
        directory = tmp_path / "installation"
        host = _mount(
            connect,
            directory,
            clock,
            intake,
            NoDiscovery(),
            intake=intake,
            gate=gate,
        )
        principal = host.principals[OWNER]
        company = host.policies[OWNER].capability_provider_object_id
        owner, ceo, receiving, dispatch, outsider = [
            await host.session(role, shaurya_workspace=True)
            for role in (OWNER, CEO, RECEIVING, DISPATCH, OUTSIDER)
        ]
        importer = await host.session(IMPORTER)
        _grant_originals(host, connect, CEO)
        work = FiniteWorkLoop(
            host.work,
            principal,
            seconds=90,
            join_timeout=20,
            document_sources=(STAFF_WORKFLOW_RECORD_SOURCE, ROSTER_SOURCE),
            assimilation_admission=lambda _actor, _source: None,
        )
        learning = PilotAutomationLoop(
            host.runtime,
            principal,
            host.runtime.runtime_settings.active.settings.automation,
            authorized=True,
            record=lambda _: None,
            learning_owner_object_id=company,
        )
        executive = DispatchCEO(str(company))
        with ExitStack() as workers:
            workers.callback(work.close)
            workers.callback(learning.close)
            work.start()
            learning.start()
            publish_reviewed_roles(host, OWNER, CEO)
            originals = {
                name: await upload_original(host, importer, name, rows)
                for name, rows in dispatch_exports().items()
            }
            subscription = await activate_dispatch(owner)
            state = await _state_receipt(host, originals, seconds=30)
            scope = {"subscription_id": subscription}
            workspace, _ = await ceo("GET", WORKSPACE + "?" + urlencode(scope))
            (record,) = [
                row for row in workspace["domain"]["records"] if tuple(row["key"]) == CASE_KEY
            ]
            detail_path = WORKSPACE + "?" + urlencode({**scope, "case_id": record["id"]})
            initial_detail, _ = await ceo("GET", detail_path)
            assert initial_detail.get("latest_inquiry_reply") is None
            inbox, _ = await receiving("GET", HUMAN_INBOX)
            assert not inbox["items"]
            lock = canonical_json(
                (
                    "workflow-evidence-need",
                    principal.tenant_id,
                    principal.principal_id,
                    STAFF_WORKFLOW_RECORD_SOURCE,
                )
            )
            with connect() as connection, connection.transaction():
                connection.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (lock,))
                _grant_originals(host, connect, RECEIVING)
                process_workflow_evidence_needs(
                    host.work,
                    host.runtime,
                    principal,
                    STAFF_WORKFLOW_RECORD_SOURCE,
                )
                withheld, _ = await receiving("GET", HUMAN_INBOX)
                assert not withheld["items"]
            question_id = await _wait_for_issued_question_id(
                connect,
                principal,
                learning,
                seconds=30,
            )
            card_path = f"{HUMAN_INBOX}/{question_id}"
            card, _ = await receiving("GET", card_path)
            path, before = await executive._understanding(ceo, outsider, state)
            initial = _inquiry(before, card)

            reply = await sign_receiving_reply(receiving, dispatch, card)
            processing = await _wait_for_reply(
                receiving,
                reply["evidence_id"],
                card["investigation_id"],
                learning,
                seconds=30,
            )
            update = await executive.reconsidered(ceo, outsider, state, card, reply, processing)
            after = _inquiry(update["understanding"], card)
            assert after["investigation_id"] == initial["investigation_id"]
            assert after["working_state"] != initial["working_state"]
            assert RECEIVING_REPLY in after["working_state"] and after["status"] == "open"
            updated_detail, _ = await ceo("GET", detail_path)
            brief_reply = updated_detail["latest_inquiry_reply"]
            assert brief_reply["investigation_id"] == card["investigation_id"]
            assert brief_reply["evidence_id"] == reply["evidence_id"]
            assert brief_reply["text"] == RECEIVING_REPLY
            await outsider("GET", detail_path, status=403)
            await upload_original(
                host,
                importer,
                RECEIVER,
                dispatch_exports(signed_receipt=True)[RECEIVER],
                previous=1,
            )
            async with asyncio.timeout(30):
                while True:
                    same = _inquiry((await ceo("GET", path))[0], card)
                    if same["status"] == "resolved":
                        after = same
                        break
                    await asyncio.sleep(0.1)
            assert not (await receiving("GET", HUMAN_INBOX))[0]["items"]
            reply_path = update["original_path"]

        cold = _mount(connect, directory, clock, NoModel(), NoModel())
        ceo = await cold.session(CEO, shaurya_workspace=True)
        receiving = await cold.session(RECEIVING, shaurya_workspace=True)
        eid = EvidenceId(reply["evidence_id"])
        ceo_principal = cold.principals[CEO]
        assert cold.runtime.evidence.visible_ids(
            ceo_principal.tenant_id, (eid,), ceo_principal
        ) == {eid}

        _withdraw_receiver_file(cold, connect, RECEIVING)
        await receiving("GET", reply_path, status=(403, 404))
        await receiving("GET", f"/api/human-reports/{eid}/status", status=(403, 404))
        await ceo("GET", reply_path)
        assert _inquiry((await ceo("GET", path))[0], card) == after

        _withdraw_receiver_file(cold, connect, CEO)
        await ceo("GET", reply_path, status=(403, 404))
        denied, _ = await ceo("GET", path, status=(200, 403, 404))
        assert card["investigation_id"] not in json.dumps(denied)
        assert RECEIVING_REPLY not in json.dumps(denied)
        assert not cold.runtime.evidence.visible_ids(ceo_principal.tenant_id, (eid,), ceo_principal)
        assert (
            cold.runtime.evidence.get_for_grounding(ceo_principal.tenant_id, eid, ceo_principal)
            is None
        )

        _grant_originals(cold, connect, CEO)
        original, _ = await ceo("GET", reply_path)
        assert original == update["original"]
        assert _inquiry((await ceo("GET", path))[0], card) == after

    with ConnectionPool(
        postgres_database_url,
        min_size=2,
        max_size=8,
        reset=reset_pool_connection,
    ) as pool:
        asyncio.run(exercise(pool.connection))
