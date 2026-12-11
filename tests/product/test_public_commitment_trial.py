"""Historical replay of a public board action and later, separately sourced proof."""

import asyncio
import os
import re
from datetime import UTC, date, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from psycopg_pool import ConnectionPool

from fyralis.app.commitment_tracking import (
    CommitmentMember,
    CommitmentTracking,
    SuggestedCommitment,
)
from fyralis.app.whatsapp_gateway import (
    WHATSAPP_INBOUND_TOPIC_V1,
    WhatsAppGatewayCoreV1,
    WhatsAppGatewayInboundV1,
    WhatsAppGatewayStoreV1,
)
from fyralis.app.whatsapp_intake_review import WhatsAppIntakeReviewApi
from fyralis.app.whatsapp_media_runtime import WhatsAppMediaJobStoreV1
from fyralis.connectors.runtime import RawDeliveryV1
from tests.support.analytics_host import mount, signed_analytics_session

INPUT = "FYRALIS_PUBLIC_MEETING_TRIAL_INPUT"
RECEIVED = datetime(2020, 11, 25, 10, tzinfo=UTC)
DUE = date(2020, 12, 14)
OWNER = "Deputy Chief Executive / Finance Director"
ACTION = "Present the proposed external auditor appointment process to the Council of Governors"
PROOF = "A dated Council meeting record showing the process was presented"
EVIDENCE = (
    "14 December Council minutes, COG/12/2020/9.1\u20139.1.2, record the presentation "
    "and note the process. See https://www.hdft.nhs.uk/wp-content/uploads/2021/03/"
    "CoG-meeting-3-March-2021-PUBLIC-PAPERS-FINAL-V.pdf#page=11"
)
PDFS = ("board-action-log.pdf", "governors-meeting-paper.pdf", "governors-minutes.pdf")


@pytest.fixture
def public_meeting_input():
    if INPUT not in os.environ:
        pytest.skip("Use the opt-in public meeting rehearsal")
    return Path(os.environ[INPUT])


def check_public_records(source):
    from pypdf import PdfReader

    def page(name, number):
        return " ".join(PdfReader(source / name).pages[number - 1].extract_text().split())

    board = page(PDFS[0], 19)
    paper = page(PDFS[1], 93)
    minutes = page(PDFS[2], 11)
    assert all(
        term in board
        for term in ("BoD/07/20/12", "14 December 2020", "Proposed process to be presented")
    )
    assert all(
        term in paper for term in ("Process to Appoint the External Auditor", "14 December 2020")
    )
    assert all(
        term in minutes
        for term in (
            "Mr Coulter",
            "9.1.2",
            "The process for appointment of the External Auditors was noted.",
        )
    )


def test_public_board_commitment_reaches_verified_work(
    public_meeting_input,
    tmp_path,
    postgres_database_url,
    pytestconfig,
):
    check_public_records(public_meeting_input)
    note = (public_meeting_input / "meeting-note.txt").read_text().strip()
    now = SimpleNamespace(value=RECEIVED)
    event_id = "3" * 64
    plugin = pytestconfig.pluginmanager.get_plugin("commitment-tracking-live")

    def fixture_reader(*, text, local_date, instructions):
        assert (text, local_date, instructions) == (note, RECEIVED.date(), None)
        return (SuggestedCommitment(owner=OWNER, action=ACTION, due_date=DUE, proof=None),)

    class NoOutbound:
        def publish_output_confirmed(self, *args, **kwargs):
            raise AssertionError("The intake trial cannot send WhatsApp messages")

    with ConnectionPool(postgres_database_url, min_size=0, max_size=8, open=False) as pool:
        installation = mount(pool.connection, tmp_path)
        lead_id = str(installation.issuer.principal_id)
        owner_id = "jagadamba-analytics-executive-1"
        tenant = installation.issuer.tenant_id
        marker = "public-meeting-replay"
        gateway = WhatsAppGatewayCoreV1(
            WhatsAppGatewayStoreV1(pool.connection, tenant_id=str(tenant)),
            NoOutbound(),
            tenant_id=str(tenant),
            installation_id=marker,
            installation_generation=1,
            clock=lambda: now.value,
            intake_allowed_senders=frozenset({"15550000000"}),
        )
        forwarded = WhatsAppGatewayInboundV1(
            tenant_id=str(tenant),
            installation_id=marker,
            installation_generation=1,
            event_id=event_id,
            provider_message_id="replayed-public-note",
            chat_jid="15550000000@s.whatsapp.net",
            sender_jid="15550000000@s.whatsapp.net",
            admission_mode="bot",
            from_me=False,
            paired_account_digest="a" * 64,
            sender_identity_digest="b" * 64,
            received_at=RECEIVED,
            message_kind="text",
            text=note,
        )
        delivery = RawDeliveryV1(
            stream_name=WHATSAPP_INBOUND_TOPIC_V1,
            partition=0,
            offset=1,
            message=forwarded.model_dump_json().encode(),
        )
        assert gateway.process(delivery).outcome == "NO_ROUTE_COMPLETE"
        assert gateway.process(delivery).outcome == "NO_ROUTE_COMPLETE"
        reviewers = frozenset({lead_id})
        jobs = WhatsAppMediaJobStoreV1(
            pool.connection,
            tenant_id=str(tenant),
            installation_id=marker,
            generation=1,
            intake_audience=reviewers,
        )
        intake = WhatsAppIntakeReviewApi(
            jobs,
            installation.roles[0][2].evidence,
            None,
            reviewers,
            lambda *_: False,
        )
        service = CommitmentTracking(
            pool.connection,
            tenant,
            intake,
            (
                CommitmentMember(principal_id=lead_id, name="Trial meeting lead", lead=True),
                CommitmentMember(principal_id=owner_id, name=OWNER),
            ),
            plugin.reader if plugin else fixture_reader,
            clock=lambda: now.value,
        )

        async def run():
            async def session(role):
                return await signed_analytics_session(
                    installation,
                    tmp_path,
                    role,
                    None,
                    commitment_tracking=service,
                )

            lead, owner = await session("importer"), await session("executive-1")
            sources, _ = await lead("GET", "/api/ask/commitments")
            assert [item["event_id"] for item in sources["sources"]] == [event_id]
            await owner("GET", "/api/ask/commitments", status=403)
            draft, _ = await lead("POST", "/api/ask/commitments", {"event_id": event_id})
            if plugin:
                plugin.witness({"draft": draft}, name="draft.json")
            assert (await lead("POST", "/api/ask/commitments", {"event_id": event_id}))[0] == draft
            assert len(draft["items"]) == 1, draft
            item = draft["items"][0]
            assert "finance director" in (item["owner"] or "").casefold(), item
            assert item["due_date"] == DUE.isoformat(), item
            action = item["action"].casefold()
            assert (
                re.search(r"present|bring|submit|table", action) and "external audit" in action
            ), item
            assert "council" in action and "governor" in action, item
            approval = {
                "items": [
                    {
                        "principal_id": owner_id,
                        "action": item["action"],
                        "due_date": item["due_date"],
                        "proof": PROOF,
                    }
                ]
            }
            confirm = f"/api/work/commitments/{draft['draft_id']}/confirm"
            batch, _ = await lead("POST", confirm, approval)
            assert (await lead("POST", confirm, approval))[0] == batch
            (task,) = batch["tasks"]
            assert task["reminder"] == "upcoming" and task["status"] == "open"

            now.value = datetime(2020, 12, 14, 9, tzinfo=UTC)
            owner = await session("executive-1")
            (due_task,) = (await owner("GET", "/api/work/commitments"))[0]["tasks"]
            assert due_task["reminder"] == "due"
            task_url = f"/api/work/commitments/{task['task_id']}"
            reported, _ = await owner("POST", task_url + "/report", {})
            assert reported["status"] == "reported" and reported["verified_at"] is None

            now.value = datetime(2021, 3, 3, 16, tzinfo=UTC)
            (pending,) = (await lead("GET", "/api/work/commitments"))[0]["tasks"]
            assert pending["status"] == "reported" and pending["reminder"] == "overdue"
            await owner("POST", task_url + "/verify", {"evidence": EVIDENCE}, status=403)
            verified, _ = await lead("POST", task_url + "/verify", {"evidence": EVIDENCE})
            assert verified["status"] == "verified" and verified["reminder"] is None
            assert verified["evidence"] == EVIDENCE and verified["verified_by"] == lead_id
            fresh = await session("executive-1")
            (saved,) = (await fresh("GET", "/api/work/commitments"))[0]["tasks"]
            assert saved == verified
            if plugin:
                plugin.witness(
                    {
                        "draft": draft,
                        "confirmed": task,
                        "due": due_task,
                        "reported": reported,
                        "pending_proof": pending,
                        "verified": saved,
                    }
                )

        asyncio.run(run())
