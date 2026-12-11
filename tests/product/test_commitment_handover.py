"""Isolated shift handover with noisy Opus, real browser roles and late proof."""

import hashlib
import json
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
from fyralis.app.media_reading import CliMediaReader
from fyralis.app.whatsapp_gateway import (
    WHATSAPP_INBOUND_TOPIC_V1,
    WhatsAppGatewayCoreV1,
    WhatsAppGatewayInboundV1,
    WhatsAppGatewayMediaV1,
    WhatsAppGatewayStoreV1,
)
from fyralis.app.whatsapp_intake_review import WhatsAppIntakeReviewApi
from fyralis.app.whatsapp_media_runtime import (
    WhatsAppMediaBridgeV1,
    WhatsAppMediaJobStoreV1,
    WhatsAppMediaWorkerV1,
)
from fyralis.connectors.runtime import RawDeliveryV1
from fyralis.connectors.runtime.fakes import InMemoryRawObjectStore
from fyralis.foundation import PrincipalContext, PrincipalId
from tests.support.analytics_host import AnalyticsHost, mount
from tests.support.packaged_pilot.browser.browser_probe import PilotBrowser
from tests.support.packaged_pilot.browser.pilot_journey import click, contains
from tests.support.packaged_pilot.pilot_host import Session

INPUT = "FYRALIS_COMMITMENT_HANDOVER_INPUT"
OUTPUT = "FYRALIS_COMMITMENT_HANDOVER_OUTPUT"
RECEIVED = datetime(2026, 12, 2, 10, tzinfo=UTC)
DUE = date(2026, 12, 3)
PROOF = "Signed goods receipt for truck 729 and posted weighbridge ticket WB-2048"
FIRST, REDIRECTED = "4" * 64, "5" * 64


def intake_voice(installation, connect, voice, out):
    issuer = installation.issuer
    tenant, name = issuer.tenant_id, "dispatch-handover"
    reviewers = frozenset({str(issuer.principal_id)})
    principal = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("dispatch-media-worker"),
        policy_version=1,
    )
    jobs = WhatsAppMediaJobStoreV1(
        connect,
        tenant_id=str(tenant),
        installation_id=name,
        generation=1,
        intake_audience=reviewers,
    )
    digest = hashlib.sha256(voice).hexdigest()

    class Objects:
        def read_verified(self, message):
            assert message.event_id in {FIRST, REDIRECTED} and message.media.sha256 == digest
            return voice

    class NoOutbound:
        def publish_output_confirmed(self, *args, **kwargs):
            raise AssertionError("The handover rehearsal cannot send WhatsApp messages")

    gateway = WhatsAppGatewayCoreV1(
        WhatsAppGatewayStoreV1(connect, tenant_id=str(tenant)),
        NoOutbound(),
        tenant_id=str(tenant),
        installation_id=name,
        installation_generation=1,
        clock=lambda: RECEIVED,
        intake_allowed_senders=frozenset({"15550000000"}),
        media_bridge=WhatsAppMediaBridgeV1(jobs, principal),
    )
    for event_id, offset in ((FIRST, 1), (FIRST, 1), (REDIRECTED, 2)):
        inbound = WhatsAppGatewayInboundV1(
            tenant_id=str(tenant),
            installation_id=name,
            installation_generation=1,
            event_id=event_id,
            provider_message_id=f"handover-{offset}",
            chat_jid="15550000000@s.whatsapp.net",
            sender_jid="15550000000@s.whatsapp.net",
            admission_mode="bot",
            from_me=False,
            paired_account_digest="a" * 64,
            sender_identity_digest="b" * 64,
            received_at=RECEIVED,
            message_kind="audio",
            media=WhatsAppGatewayMediaV1(
                object_key=f"whatsapp/v1/{tenant}/{name}/generation-1/{event_id}/{digest}",
                sha256=digest,
                byte_count=len(voice),
                mime_type="audio/ogg",
                file_name="handover.ogg",
            ),
        )
        receipt = gateway.process(
            RawDeliveryV1(
                stream_name=WHATSAPP_INBOUND_TOPIC_V1,
                partition=0,
                offset=offset,
                message=inbound.model_dump_json().encode(),
            )
        )
        assert receipt.outcome == "WORK_STORED_PENDING_EXECUTION"
    ledger = installation.roles[0][2].evidence
    worker = WhatsAppMediaWorkerV1(
        jobs,
        Objects(),
        InMemoryRawObjectStore(),
        CliMediaReader(),
        ledger,
        NoOutbound(),
        principal,
        lambda: RECEIVED,
        intake_audience=reviewers,
    )
    for _ in range(12):
        if not worker.run_once():
            break
    else:
        pytest.fail("Audio intake did not finish")
    intake = WhatsAppIntakeReviewApi(jobs, ledger, Objects(), reviewers, lambda *_: False)
    sources = intake.meeting_sources(issuer)
    assert {source.event_id for source in sources} == {FIRST, REDIRECTED}
    assert len({source.text for source in sources}) == 1
    transcript = sources[0].text
    assert "weighbridge" in transcript.casefold() and "thursday" in transcript.casefold(), (
        transcript
    )
    (out / "voice-transcript.txt").write_text(transcript)
    return intake


@pytest.fixture
def handover_input():
    if INPUT not in os.environ:
        pytest.skip("Use the opt-in signed handover rehearsal")
    return Path(os.environ[INPUT])


def test_signed_shift_handover_browser(handover_input, postgres_database_url, pytestconfig):
    source = handover_input
    out = Path(os.environ[OUTPUT])
    now = SimpleNamespace(value=RECEIVED)
    plugin = pytestconfig.pluginmanager.get_plugin("commitment-handover-live")

    def fixture_reader(*, text, local_date, instructions):
        assert text and local_date == RECEIVED.date() and instructions is None
        busy = Session(host, "importer").request(
            "POST",
            "/api/ask/commitments",
            {"event_id": REDIRECTED},
            status=409,
        )
        assert busy["error"] == "commitment_changed"
        return (
            SuggestedCommitment(
                owner="Maya",
                action="Send Finance the signed goods receipt for truck 729",
                due_date=DUE,
                proof=PROOF,
            ),
            SuggestedCommitment(
                owner=None,
                action="Reconcile the night shift weighbridge export",
                due_date=None,
                proof=None,
            ),
        )

    with ConnectionPool(postgres_database_url, min_size=0, max_size=8, open=False) as pool:
        installation = mount(pool.connection, out)
        intake = intake_voice(
            installation, pool.connection, (source / "handover.ogg").read_bytes(), out
        )
        tenant, lead_id = installation.issuer.tenant_id, str(installation.issuer.principal_id)
        maya_id = "jagadamba-analytics-executive-1"
        service = CommitmentTracking(
            pool.connection,
            tenant,
            intake,
            (
                CommitmentMember(principal_id=lead_id, name="Dispatch lead", lead=True),
                CommitmentMember(principal_id=maya_id, name="Maya"),
                CommitmentMember(principal_id="jagadamba-analytics-limited", name="Ramesh"),
            ),
            plugin.reader if plugin else fixture_reader,
            clock=lambda: now.value,
        )
        root = Path(__file__).resolve().parents[2]
        role_names = tuple(name for name, _, _ in installation.roles)
        host = AnalyticsHost(
            out, SimpleNamespace(release_id="jagadamba-handover-rehearsal"), root, roles=role_names
        )
        try:
            host.start(installation, verify_manifest=False, commitment_tracking=service)
            browser = PilotBrowser(
                out / "browser",
                {
                    "origin": host.origin,
                    "roles": list(role_names),
                    **{
                        role: {"credential_file": str(path)}
                        for role, path in host.credentials.items()
                    },
                },
            )
            try:
                run_browser(browser, host, source, out, now, maya_id, service, installation.issuer)
            finally:
                browser.close()
        finally:
            host.stop()


def run_browser(browser, host, source, out, now, maya_id, service, issuer):
    lead = Session(host, "importer")
    maya = Session(host, "executive-1")
    ramesh = Session(host, "limited")
    ask_path, work_path = "/api/ask/commitments", "/api/work/commitments"

    lead_operations = lead.request("GET", "/api/session")["operations"]
    assignee_operations = maya.request("GET", "/api/session")["operations"]
    assert lead_operations["commitment_tracking"] and lead_operations["commitment_review"]
    assert (
        assignee_operations["commitment_tracking"] and not assignee_operations["commitment_review"]
    )

    def phase(name, steps, *, role="importer"):
        response = browser.perform(name, steps, role=role, timeout=110)
        assert not response["errors"], response["errors"]
        return response

    phase(
        "lead-drafts-voice",
        [
            {"do": "login"},
            click("Work"),
            contains("Meeting commitments"),
            {"do": "select", "role": "combobox", "name": "Meeting note", "value": FIRST},
            click("Draft in Ask"),
            {
                "do": "visible",
                **{k: v for k, v in click("Confirm commitments").items() if k != "do"},
                "timeout": 90000,
            },
        ],
    )
    draft = lead.request("POST", ask_path, {"event_id": FIRST})
    (out / "draft.json").write_text(json.dumps(draft, indent=2) + "\n")
    assert lead.request("POST", ask_path, {"event_id": REDIRECTED}) == draft
    candidates = [item for item in draft["items"] if "goods receipt" in item["action"].casefold()]
    assert len(candidates) == 1, draft
    primary = candidates[0]
    original_index = draft["items"].index(primary)
    fields = {
        "principal_id": maya_id,
        "action": primary["action"],
        "due_date": DUE.isoformat(),
        "proof": primary["proof"],
    }
    panel = "fieldset"
    edit_steps = [
        {
            "do": "click",
            "within": ".invoice-detail",
            "css": f"fieldset:nth-of-type({i + 1}) button",
            "name": "Remove",
        }
        for i in range(len(draft["items"]) - 1, -1, -1)
        if i != original_index
    ]
    corrections = []
    if (primary["owner"] or "").casefold() != "maya":
        corrections.append("owner")
        edit_steps.append(
            {
                "do": "select",
                "within": panel,
                "role": "combobox",
                "name": "Who promised?",
                "value": maya_id,
            }
        )
    if primary["due_date"] != fields["due_date"]:
        corrections.append("due date")
        edit_steps.append(
            {"do": "type", "within": panel, "css": "input[type=date]", "value": fields["due_date"]}
        )
    proof = (primary["proof"] or "").casefold()
    if "signed" not in proof or not re.search(r"w\s*b[ -]*2[ -]*0[ -]*4[ -]*8", proof):
        corrections.append("proof")
        fields["proof"] = PROOF
        edit_steps.append(
            {
                "do": "type",
                "within": panel,
                "role": "textbox",
                "name": "What proves it\u2019s done?",
                "value": PROOF,
            }
        )
    phase(
        "lead-confirms-one-task",
        [*edit_steps, click("Confirm commitments"), contains("Commitments are in Work.")],
    )
    (task,) = maya.request("GET", work_path)["tasks"]
    assert (task["assignee_id"], task["due_date"], task["reminder"]) == (
        maya_id,
        DUE.isoformat(),
        "upcoming",
    )
    assert task["proof"] == fields["proof"]
    assert ramesh.request("GET", work_path)["tasks"] == []
    task_url = f"{work_path}/{task['task_id']}"

    now.value = datetime(2026, 12, 3, 10, tzinfo=UTC)
    phase(
        "assignee-sees-due-and-reports",
        [
            {"do": "login"},
            click("Work"),
            contains("Due today"),
            click("Report done"),
            contains("Reported done · proof pending"),
        ],
        role="executive-1",
    )
    (reported,) = maya.request("GET", work_path)["tasks"]
    assert reported["status"] == "reported" and reported["verified_at"] is None

    def receiving(name):
        return json.loads((source / name).read_bytes())

    first, posted = receiving("receiving-first.json"), receiving("receiving-posted.json")
    assert first["truck_id"] == posted["truck_id"] == "729"
    assert first["weighbridge_ticket"] == posted["weighbridge_ticket"] == "WB-2048"
    assert first["ticket_posted"] and not first["goods_receipt_signed"]
    assert posted["ticket_posted"] and posted["goods_receipt_signed"]
    valid_proof = (
        f"Checked signed {posted['goods_receipt']} for truck {posted['truck_id']} and posted "
        f"ticket {posted['weighbridge_ticket']} in the receiving export at {posted['verified_export_at']}."
    )
    maya.request("POST", task_url + "/verify", {"evidence": valid_proof}, status=403)
    now.value = datetime(2026, 12, 4, 4, tzinfo=UTC)
    phase(
        "lead-verifies-after-late-proof",
        [
            {"do": "reload"},
            contains("Overdue for verification"),
            {"do": "click", "text": "Verify completion"},
            {"do": "type", "role": "textbox", "name": "Evidence you checked", "value": valid_proof},
            click("Confirm proof"),
            contains(
                "Evidence reviewed:",
            ),
        ],
    )
    (verified,) = Session(host, "executive-1").request("GET", work_path)["tasks"]
    assert verified["status"] == "verified" and verified["evidence"] == valid_proof
    assert verified["reminder"] is None

    same_message = lead.request("POST", ask_path, {"event_id": FIRST})
    assert same_message["confirmed"] and same_message["draft_id"] == draft["draft_id"]
    phase(
        "lead-reopens-separate-forward",
        [
            {"do": "select", "role": "combobox", "name": "Meeting note", "value": REDIRECTED},
            click("Draft in Ask"),
            contains("Commitments are in Work."),
            {"do": "absent", "name": "Confirm commitments"},
        ],
    )
    duplicate = lead.request("POST", ask_path, {"event_id": REDIRECTED})
    assert duplicate == same_message, (duplicate, same_message)
    duplicate_url = f"{work_path}/{duplicate['draft_id']}/confirm"
    outcome = lead.request("POST", duplicate_url, {"items": [fields]})

    # A lead could have opened this independent draft before recording deduplication shipped.
    (old_source,) = service.intake.meeting_sources(issuer, REDIRECTED)
    with service._db() as cur:
        cur.execute(
            """INSERT INTO tool_execution.commitment_drafts
               (tenant_id,draft_id,event_id,source_digest,drafted_by,suggestions)
               SELECT tenant_id,%s,%s,%s,drafted_by,suggestions
               FROM tool_execution.commitment_drafts WHERE tenant_id=%s AND draft_id=%s""",
            (
                old_source.source_id,
                REDIRECTED,
                old_source.digest,
                str(issuer.tenant_id),
                draft["draft_id"],
            ),
        )
    old_url = f"{work_path}/{old_source.source_id}/confirm"
    assert lead.request("POST", old_url, {"items": [fields]}) == outcome
    lead.request("POST", old_url, {"items": [{**fields, "proof": "Changed proof"}]}, status=409)
    final = maya.request("GET", work_path)["tasks"]
    assert final == [verified] and outcome["tasks"] == final
    (out / "witness.json").write_text(
        json.dumps(
            {
                "draft": draft,
                "second_forward": duplicate,
                "lead_field_corrections": corrections,
                "items_removed_from_batch": len(edit_steps) - len(corrections),
                "reported": reported,
                "verified": verified,
                "separate_forward_result": outcome,
                "task_count_after_separate_forward": len(final),
            },
            indent=2,
        )
        + "\n"
    )
