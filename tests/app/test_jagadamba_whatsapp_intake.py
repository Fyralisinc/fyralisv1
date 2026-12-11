from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from base64 import b64encode
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import quote, urlparse

import pytest

from fyralis.answering.product_requests import PostgresProductRequests
from fyralis.app.whatsapp_gateway import (
    WHATSAPP_ACK_TOPIC_V1,
    WHATSAPP_DLQ_TOPIC_V1,
    WHATSAPP_INBOUND_TOPIC_V1,
    WhatsAppGatewayCoreV1,
    WhatsAppGatewayInboundV1,
    WhatsAppGatewayMediaV1,
    WhatsAppGatewayStoreV1,
)
from fyralis.app.whatsapp_intake_review import WhatsAppIntakeReviewApi
from fyralis.app.whatsapp_media_runtime import (
    S3WhatsAppObjectReaderV1,
    WhatsAppMediaBridgeV1,
    WhatsAppMediaJobStoreV1,
    WhatsAppMediaWorkerV1,
)
from fyralis.connectors.operations.jagadamba_invoice import REPORT_INVOICE
from fyralis.connectors.operations.local_formats import CSV, read_table, write_table
from fyralis.connectors.runtime import (
    KafkaConfirmedPublisher,
    KafkaManualConsumer,
    KafkaRuntimeConfig,
    RawDeliveryV1,
    S3RawObjectStore,
    S3RawObjectStoreConfig,
)
from fyralis.connectors.runtime.fakes import InMemoryRawObjectStore
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import EvidenceId, PrincipalContext, PrincipalId, TenantId
from fyralis.ingestion import (
    MediaFragment,
    MediaInterpretation,
    MediaPosition,
    MediaUnitReading,
    MediaUsage,
)
from fyralis.semantic_loop import SemanticExecutionConfig
from fyralis.tools import ArtifactRef
from tests.tools.test_jagadamba_invoice import export
from tests.tools.test_jagadamba_review import (
    drive_reconciliation,
    install_reconciliation_fixture,
    make_reconciliation_fixture,
    signed_reconciliation_requests,
)

FIXTURES = Path(__file__).parents[1] / "fixtures" / "whatsapp_media_ask"
INVOICE_PHOTO = FIXTURES / "jagadamba_invoice.png"
PHOTO_REHEARSAL_PLUGIN = "jagadamba_live_invoice_photo"
TENANT = "jagadamba-whatsapp"
INSTALLATION = "jagadamba-intake"
NOW = datetime(2026, 12, 2, tzinfo=UTC)


def _edge_deliveries(connection_factory, request, tmp_path):
    import boto3
    from botocore.config import Config

    endpoint = os.environ["FYRALIS_WHATSAPP_SIMULATED_S3"]
    addresses = os.environ["FYRALIS_WHATSAPP_SIMULATED_KAFKA"]
    if (
        urlparse(endpoint).hostname != "127.0.0.1"
        or urlparse(f"kafka://{addresses}").hostname != "127.0.0.1"
    ):
        pytest.fail("The simulated gateway infrastructure must bind to loopback")
    bucket = "jagadamba-whatsapp-rehearsal"
    client = boto3.client(
        "s3",
        aws_access_key_id="simulated-jagadamba",
        aws_secret_access_key="simulated-jagadamba",
        endpoint_url=endpoint,
        region_name="us-east-1",
        config=Config(s3={"addressing_style": "path"}),
    )
    client.create_bucket(Bucket=bucket)
    request.addfinalizer(client.close)
    originals = S3RawObjectStore(
        S3RawObjectStoreConfig(
            endpoint_url=endpoint,
            bucket=bucket,
            region="us-east-1",
            allow_insecure_http=True,
            addressing_style="path",
            retention_class="whatsapp-media",
        ),
        client=client,
    )
    originals.check_ready()
    objects = S3WhatsAppObjectReaderV1(client, bucket=bucket)
    kafka_config = KafkaRuntimeConfig(
        bootstrap_servers=addresses,
        client_id="jagadamba-test",
        security_protocol="PLAINTEXT",
        allow_insecure_plaintext=True,
        poll_timeout_seconds=1,
    )
    publisher = KafkaConfirmedPublisher(kafka_config)
    request.addfinalizer(publisher.close)
    publisher.check_ready(
        topics=(
            WHATSAPP_INBOUND_TOPIC_V1,
            WHATSAPP_ACK_TOPIC_V1,
            WHATSAPP_DLQ_TOPIC_V1,
        )
    )
    with connection_factory() as conn:
        user = quote(conn.info.user, safe="")
        db = quote(conn.info.dbname, safe="")
        database = f"postgresql://{user}@127.0.0.1:{conn.info.port}/{db}"
    gateway = Path(__file__).resolve().parents[2] / "plugins" / "whatsapp" / "edge"
    environment = {
        **os.environ,
        "FYRALIS_WHATSAPP_SIMULATED_FIXTURES": str(FIXTURES.resolve()),
        "FYRALIS_TENANT_ID": TENANT,
        "FYRALIS_WHATSAPP_INSTALLATION_ID": INSTALLATION,
        "FYRALIS_WHATSAPP_INSTALLATION_GENERATION": "1",
        "FYRALIS_WHATSAPP_MODE": "bot",
        "FYRALIS_WHATSAPP_INTAKE_ONLY": "true",
        "FYRALIS_WHATSAPP_ALLOWED_USERS": "15550000000",
        "FYRALIS_WHATSAPP_CUSTODY_KEY": "Zml4dHVyZS1jdXN0b2R5LWtleS0xMjM0NTY3ODkwMTI=",
        "FYRALIS_WHATSAPP_CUSTODY_KEY_ID": "fixture",
        "FYRALIS_WHATSAPP_STATE_ROOT": str(tmp_path / "edge"),
        "FYRALIS_DATABASE_URL": database,
        "FYRALIS_KAFKA_BOOTSTRAP_SERVERS": addresses,
        "FYRALIS_WHATSAPP_S3_BUCKET": bucket,
        "FYRALIS_WHATSAPP_S3_ENDPOINT": endpoint,
        "FYRALIS_WHATSAPP_S3_ALLOW_INSECURE_HTTP": "true",
        "AWS_ACCESS_KEY_ID": "simulated-jagadamba",
        "AWS_SECRET_ACCESS_KEY": "simulated-jagadamba",
        "AWS_SESSION_TOKEN": "",
        "AWS_EC2_METADATA_DISABLED": "true",
    }
    node = subprocess.run(
        ["node", "--test", "dist/intake-simulation.test.js"],
        cwd=gateway,
        env=environment,
        capture_output=True,
        text=True,
        timeout=50,
    )
    assert node.returncode == 0, node.stdout + node.stderr
    consumer = KafkaManualConsumer(
        kafka_config,
        topics=(WHATSAPP_INBOUND_TOPIC_V1,),
        group_id="jagadamba-intake-test",
    )
    request.addfinalizer(consumer.close)
    consumer.check_ready()
    return originals, objects, consumer


@pytest.mark.postgres
@pytest.mark.parametrize(
    "edge",
    [
        False,
        pytest.param(
            True,
            marks=pytest.mark.skipif(
                not {"FYRALIS_WHATSAPP_SIMULATED_S3", "FYRALIS_WHATSAPP_SIMULATED_KAFKA"}
                <= os.environ.keys(),
                reason="Requires isolated loopback Kafka, S3 and a compiled gateway",
            ),
        ),
    ],
    ids=["native-core", "simulated-handset-through-gateway"],
)
def test_intake_custody_evidence_denial_and_replay_without_whatsapp_sends(
    connection_factory, request, tmp_path, edge
):
    reader = PrincipalContext(
        tenant_id=TenantId(TENANT), principal_id=PrincipalId("media-reader"), policy_version=1
    )
    reviewer = reader.model_copy(update={"principal_id": PrincipalId("finance-reviewer")})
    work_reader = reader.model_copy(update={"principal_id": PrincipalId("invoice-work-reader")})
    executive = reader.model_copy(update={"principal_id": PrincipalId("invoice-executive")})
    denied = reader.model_copy(update={"principal_id": PrincipalId("unrelated")})
    audience = frozenset({"finance-reviewer", "invoice-work-reader"})
    jobs = WhatsAppMediaJobStoreV1(
        connection_factory,
        tenant_id=TENANT,
        installation_id=INSTALLATION,
        generation=1,
        intake_audience=audience,
    )
    captured = {}
    adapter_reads = []
    live_photo = request.config.pluginmanager.get_plugin(PHOTO_REHEARSAL_PLUGIN)
    if live_photo is not None:
        assert not edge

    class Objects:
        def read_verified(self, message):
            return captured[message.event_id]

    class ScriptedReader:
        def read(self, occurrence, content):
            assert hashlib.sha256(content).hexdigest() == occurrence.inspection.content_digest
            adapter_reads.append(occurrence.media_key)
            kind = occurrence.inspection.kind
            if not edge and kind == "image" and live_photo is not None:
                return live_photo.read(occurrence, content)
            positions = (
                tuple(
                    MediaPosition(kind="page", page=number)
                    for number in range(1, occurrence.inspection.unit_count + 1)
                )
                if kind == "pdf"
                else (MediaPosition(kind="whole"),)
            )
            return MediaInterpretation(
                occurrence_digest=occurrence.digest,
                processor="scripted-jagadamba-intake",
                profile_digest="1" * 64,
                units=tuple(
                    MediaUnitReading(
                        position=position,
                        coverage="complete",
                        limitations=(),
                        fragments=(
                            MediaFragment(
                                kind="text",
                                text=(
                                    "Invoice G1-DAILY. Billed quantity: 17.0 tonnes."
                                    if not edge and kind == "image"
                                    else "Invoice reading 17.8 t"
                                ),
                            ),
                        ),
                    )
                    for position in positions
                ),
                usage=MediaUsage(
                    request_id=None,
                    model="fixture",
                    reported_model=None,
                    input_tokens=None,
                    output_tokens=None,
                    audio_seconds=occurrence.inspection.audio_seconds or 0,
                    image_count=int(kind == "image"),
                    pdf_pages=occurrence.inspection.unit_count if kind == "pdf" else 0,
                ),
            )

    class NoOutbound:
        def publish_output_confirmed(self, *_args, **_kwargs):
            pytest.fail("internal WhatsApp intake must never publish a control send")

    ledger = EvidenceLedger(connection_factory)
    originals = InMemoryRawObjectStore()
    objects = Objects()
    if edge:
        originals, objects, consumer = _edge_deliveries(connection_factory, request, tmp_path)
    publisher = NoOutbound()

    def make_core():
        return WhatsAppGatewayCoreV1(
            WhatsAppGatewayStoreV1(connection_factory, tenant_id=TENANT),
            publisher,
            tenant_id=TENANT,
            installation_id=INSTALLATION,
            installation_generation=1,
            clock=lambda: NOW,
            intake_allowed_senders=frozenset({"15550000000"}),
            media_bridge=WhatsAppMediaBridgeV1(jobs, reader),
        )

    def make_worker():
        return WhatsAppMediaWorkerV1(
            jobs,
            objects,
            originals,
            ScriptedReader(),
            ledger,
            publisher,
            reader,
            lambda: NOW,
            max_visual_calls=2,
            intake_audience=audience,
        )

    def envelope(
        offset, message_kind, mime, filename, content, number="15550000000", *, chat_jid=None
    ):
        digest = hashlib.sha256(content).hexdigest()
        event = f"{offset:064x}"
        envelope = WhatsAppGatewayInboundV1(
            event_id=event,
            tenant_id=TENANT,
            installation_id=INSTALLATION,
            installation_generation=1,
            provider_message_id=f"simulated-{offset}",
            chat_jid=chat_jid or f"{number}@s.whatsapp.net",
            sender_jid=f"{number}@s.whatsapp.net",
            admission_mode="bot",
            from_me=False,
            paired_account_digest="a" * 64,
            sender_identity_digest="b" * 64,
            received_at=NOW,
            message_kind=message_kind,
            voice_note=message_kind == "audio",
            caption="@ask-fyralis do not run a question from this caption",
            media=WhatsAppGatewayMediaV1(
                sha256=digest,
                byte_count=len(content),
                mime_type=mime,
                file_name=filename,
                object_key=f"whatsapp/v1/{TENANT}/{INSTALLATION}/generation-1/{event}/{digest}",
            ),
        )
        captured[event] = content
        return RawDeliveryV1(
            stream_name=WHATSAPP_INBOUND_TOPIC_V1,
            partition=0,
            offset=offset,
            message=envelope.model_dump_json().encode(),
        )

    deliveries = (
        []
        if edge
        else [
            envelope(
                1, "audio", "audio/wav", "voice.wav", (FIXTURES / "audio_document.wav").read_bytes()
            ),
            envelope(
                2, "file", "application/pdf", "invoice.pdf", (FIXTURES / "bounded.pdf").read_bytes()
            ),
            envelope(3, "file", "image/png", "invoice.png", INVOICE_PHOTO.read_bytes()),
            envelope(4, "video", "video/mp4", "unsupported.mp4", b"unsupported original"),
        ]
    )
    if edge:
        for _ in range(20):
            delivery = consumer.poll()
            if delivery is not None:
                deliveries.append(delivery)
                message = WhatsAppGatewayInboundV1.model_validate_json(delivery.message)
                captured[message.event_id] = objects.read_verified(message)
                receipt = make_core().process(delivery)
                assert receipt.outcome == "WORK_STORED_PENDING_EXECUTION"
                consumer.commit_durable(receipt)
            if len(deliveries) == 4:
                break
        assert len(deliveries) == 4
    for delivery in deliveries:
        assert make_core().process(delivery).outcome == "WORK_STORED_PENDING_EXECUTION"
    assert (
        make_core()
        .process(
            envelope(
                5,
                "file",
                "image/png",
                "invoice.png",
                b"denied original",
                "15550000001",
            )
        )
        .outcome
        == "NO_ROUTE_COMPLETE"
    )
    group_delivery = envelope(
        6, "file", "image/png", "invoice.png", b"group original", chat_jid="120000001@g.us"
    )
    assert make_core().process(group_delivery).outcome == "NO_ROUTE_COMPLETE"
    # Restart the worker at each checkpoint to test durable recovery rather than in-process state.
    for _ in range(20):
        if not make_worker().run_once():
            break
    else:
        pytest.fail("intake jobs never reached terminal states")
    for delivery in deliveries:
        make_core().process(delivery)
    assert not make_worker().run_once()
    assert len(adapter_reads) == 3

    with connection_factory() as conn:
        conn.execute("SELECT set_config('fyralis.tenant_id', %s, true)", (TENANT,))
        rows = conn.execute(
            """SELECT state, evidence_ids, reply_payload, command_disposition, failure_category
            FROM connector_runtime.whatsapp_media_jobs WHERE tenant_id=%s ORDER BY event_id""",
            (TENANT,),
        ).fetchall()
    assert sorted(row[0] for row in rows) == ["intake_complete"] * 3 + ["intake_failed"]
    assert all(row[2:4] == (None, "non_command") for row in rows)
    assert [row[-1] for row in rows if row[0] == "intake_failed"] == ["unsupported_video"]
    for index, row in enumerate(rows):
        state, evidence_ids, *_ = row
        if state != "intake_complete":
            continue
        assert evidence_ids
        for item in evidence_ids:
            record = ledger.get(TenantId(TENANT), EvidenceId(item), reviewer)
            assert record is not None
            if edge or index != 2:
                assert "17.8 t" in record.candidate.content
            assert ledger.get(TenantId(TENANT), EvidenceId(item), denied) is None

    invoice_store, query = make_reconciliation_fixture(
        tmp_path, reviewer, signed_import=True, readers=(executive,)
    )
    invoice_key = query.invoice.removeprefix("invoice-")
    current_grants = {invoice_key}
    reviewer_api = WhatsAppIntakeReviewApi(
        jobs,
        ledger,
        objects,
        frozenset({"finance-reviewer"}),
        lambda _principal, invoice: invoice in current_grants,
        clock=lambda: NOW,
    )
    work, controller = install_reconciliation_fixture(
        connection_factory, invoice_store, reviewer, reviewer_api
    )
    signed_finance = signed_reconciliation_requests(
        invoice_store, reviewer, work, controller, reviewer_api, tmp_path
    )
    other_actors = {
        actor.principal_id: signed_reconciliation_requests(
            invoice_store, actor, work, None, reviewer_api, tmp_path
        )
        for actor in (work_reader, denied)
    }
    start = f"/api/invoices/{query.invoice}/reconcile"
    admission = query.model_dump(mode="json")
    assert other_actors[work_reader.principal_id]("POST", start, admission)[0] == 403
    status, _, body = signed_finance("POST", start, admission)
    assert status == 202, body
    work_id = json.loads(body)["work"]["request"]["command_id"]
    waiting = drive_reconciliation(work, reviewer, work_id, "waiting")
    status, _, body = signed_finance("GET", f"/api/work/{work_id}")
    assert status == 200 and json.loads(body)["work"]["status"] == "waiting"

    def request(method, path, actor, body=None):
        signed = signed_finance if actor == reviewer else other_actors[actor.principal_id]
        status, _, result = signed(method, f"/api/jagadamba/whatsapp/intake{path}", body)
        return status, result

    status, response = request("GET", "", reviewer)
    assert status == 200
    result = json.loads(response)["items"]
    assert len(result) == 4
    assert request("GET", "", denied)[0] == 403
    photo = next(item for item in result if item["media_kind"] == "image")
    photo_id = photo["event_id"]
    assert request("GET", f"/{photo_id}/original", reviewer) == (200, captured[photo_id])
    if not edge:
        reading = "\n".join(item["text"] for item in photo["readings"])
        assert re.search(r"\bG1[- ]DAILY\b", reading, re.I), reading
        quantity = re.compile(r"\b17(?:\.0+)?[\s|,]*?(?:tonnes\b|t\b)", re.I)
        photo_reading = next(
            (item for item in photo["readings"] if quantity.search(item["text"])), None
        )
        assert photo_reading is not None, reading
    else:
        photo_reading = photo["readings"][0]
    daily_rows = read_table(
        export(
            "G1-DAILY",
            "1",
            [
                ("invoice", "line-1", "", "17", "t", "2026-12-02T14:00:00+05:45"),
                ("receipt", "line-1", "daily-1", "15.5", "t", ""),
                ("receipt_control", "line-1", "", "15.5", "t", ""),
            ],
        ),
        CSV,
    )
    daily_cutoff = query.as_of.isoformat()
    daily_rows[-1].update(posted_at=daily_cutoff, movement_count="1")
    daily_path = "/api/invoices/daily"
    daily_importer = signed_reconciliation_requests(
        invoice_store, reviewer, work, None, None, tmp_path, importer=True
    )
    status, _, body = daily_importer(
        "POST",
        daily_path,
        {
            "plant": "PLANT-1",
            "as_of": daily_cutoff,
            "invoices": b64encode(write_table(daily_rows[:1], CSV)).decode(),
            "movements": b64encode(write_table(daily_rows[1:2], CSV)).decode(),
            "controls": b64encode(write_table(daily_rows[2:], CSV)).decode(),
        },
    )
    assert status == 201, body
    photo_work, photo_controller = install_reconciliation_fixture(
        connection_factory, invoice_store, reviewer, reviewer_api, document_only=True
    )
    photo_session = signed_reconciliation_requests(
        invoice_store, reviewer, photo_work, photo_controller, reviewer_api, tmp_path
    )
    status, _, body = photo_session(
        "GET", daily_path + "?plant=PLANT-1&as_of=" + quote(daily_cutoff, safe="")
    )
    assert status == 200, body
    daily_brief = json.loads(body)
    status, _, body = photo_session(
        "POST",
        daily_path + "/exception",
        {
            "plant": "PLANT-1",
            "revision": daily_brief["revision"]["logical_revision"],
            "finding_id": daily_brief["report"]["findings"][0]["finding_id"],
        },
    )
    assert status == 200, body
    daily_case = json.loads(body)
    current_grants.add(daily_case["invoice"]["key"])
    daily_ref = daily_case["invoice"]["revision"]
    status, _, body = photo_session(
        "POST",
        f"/api/invoices/{daily_ref['artifact_id']}/reconcile",
        {
            "invoice": daily_ref["artifact_id"],
            "invoice_revision": daily_ref["logical_revision"],
            "as_of": daily_case["as_of"],
        },
    )
    assert status == 202, body
    photo_command = json.loads(body)["work"]["request"]["command_id"]
    assert photo_command != work_id
    photo_wait = drive_reconciliation(photo_work, reviewer, photo_command, "waiting")
    assert (
        request(
            "POST",
            f"/{photo_id}/review",
            reviewer,
            {
                "expected_revision": 0,
                "invoice_key": daily_case["invoice"]["key"],
                "evidence_id": photo_reading["evidence_id"],
                "value": "Finance confirmed invoice G1-DAILY billed 17.0 tonnes",
            },
        )[0]
        == 200
    )
    status, _, body = photo_session(
        "POST",
        f"/api/work/{photo_command}/control",
        {
            "command_id": "daily-photo-reviewed",
            "expected_version": photo_wait.version,
            "kind": "reply",
            "message": "Invoice photo reviewed",
            "wait_key": photo_wait.wait.key,
        },
    )
    assert status == 200, body
    done = drive_reconciliation(photo_work, reviewer, photo_command, "completed")
    review_result = next(
        r for r in reversed(done.results) if r.tool.tool_id == "invoice.reviewed_media"
    )
    assert [s["event_id"] for s in json.loads(review_result.data_json)["sources"]] == [photo_id]
    late_cutoff = "2026-12-03T10:00:00+00:00"
    late_rows = [{**row, "export_revision": "2"} for row in daily_rows]
    late_rows[-1].update(quantity="17", posted_at=late_cutoff, movement_count="2")
    late_movement = {
        **late_rows[1],
        "receipt_id": "daily-late",
        "quantity": "1.5",
        "posted_at": late_cutoff,
    }
    status, _, body = daily_importer(
        "POST",
        daily_path,
        {
            "plant": "PLANT-1",
            "as_of": late_cutoff,
            "expected_revision": daily_brief["revision"]["logical_revision"],
            "invoices": b64encode(write_table(late_rows[:1], CSV)).decode(),
            "movements": b64encode(write_table([late_rows[1], late_movement], CSV)).decode(),
            "controls": b64encode(write_table(late_rows[2:], CSV)).decode(),
        },
    )
    assert status == 201, body
    status, _, body = photo_session(
        "GET", daily_path + "?plant=PLANT-1&as_of=" + quote(late_cutoff, safe="")
    )
    assert status == 200, body
    (cleared,) = json.loads(body)["report"]["findings"]
    assert cleared["finding_id"] == daily_brief["report"]["findings"][0]["finding_id"]
    assert (cleared["status"], cleared["gap"]) == ("cleared", "0")
    assert work.read(reviewer, work_id).status == "waiting"
    invoice = next(item for item in result if item["media_kind"] == "pdf")
    event_id = invoice["event_id"]
    assert request("GET", f"/{event_id}/original", reviewer) == (200, captured[event_id])
    assert request("GET", f"/{event_id}/original", work_reader)[0] == 403
    chosen = invoice["readings"][0]
    assert "#page=1" in chosen["source_locator"]
    review_command = {
        "expected_revision": 0,
        "invoice_key": invoice_key,
        "evidence_id": chosen["evidence_id"],
        "value": "Invoice reading 17.0 t",
    }
    status, response = request("POST", f"/{event_id}/review", reviewer, review_command)
    assert status == 200
    corrected = json.loads(response)
    assert corrected["revision"] == 1
    assert corrected["source_locator"] == chosen["source_locator"]
    assert corrected["observed_value"] == chosen["text"]
    assert "Invoice reading 17.8 t" in corrected["observed_value"]
    assert corrected["value"] == "Invoice reading 17.0 t"
    assert corrected["reviewer_id"] == reviewer.principal_id
    assert request("POST", f"/{event_id}/review", reviewer, review_command)[0] == 409
    assert request("POST", f"/{event_id}/review", work_reader, review_command)[0] == 403
    assert request("GET", f"/{event_id}/original", work_reader) == (200, captured[event_id])
    linked_items = reviewer_api.reviewed_for_invoice(work_reader, invoice_key)
    assert {item["event_id"] for item in linked_items} == {event_id}
    linked = next(item for item in linked_items if item["event_id"] == event_id)
    assert (linked["event_id"], linked["media_kind"], linked["sender_jid"], linked["value"]) == (
        event_id,
        "pdf",
        "15550000000@s.whatsapp.net",
        "Invoice reading 17.0 t",
    )
    current_grants.remove(invoice_key)
    assert request("GET", f"/{event_id}/original", reviewer)[0] == 403
    assert request("GET", f"/{event_id}/original", work_reader)[0] == 403
    assert event_id not in request("GET", "", reviewer)[1].decode()
    current_grants.add(invoice_key)
    assert request("GET", f"/{event_id}/original", reviewer) == (200, captured[event_id])
    voice = next(item for item in result if item["media_kind"] == "audio")
    status, _ = request(
        "POST",
        f"/{voice['event_id']}/review",
        reviewer,
        {
            **review_command,
            "value": "Partial delivery confirmed",
            "evidence_id": voice["readings"][0]["evidence_id"],
        },
    )
    assert status == 200
    assert waiting.wait is not None
    status, _, body = signed_finance(
        "POST",
        f"/api/work/{work_id}/control",
        {
            "command_id": "reviewed-real-custody",
            "expected_version": waiting.version,
            "kind": "reply",
            "message": "Both originals reviewed",
            "wait_key": waiting.wait.key,
        },
    )
    assert status == 200, body
    for _ in range(20):
        written = work.tick(reviewer, work_id)
        if any(entry.tool == REPORT_INVOICE for entry in written.results):
            break
    else:
        pytest.fail("Work never wrote the reviewed reconciliation")
    assert written.status == "running" and not written.completion_commands
    work, controller = install_reconciliation_fixture(
        connection_factory, invoice_store, reviewer, reviewer_api
    )
    signed_finance = signed_reconciliation_requests(
        invoice_store, reviewer, work, controller, reviewer_api, tmp_path
    )
    completed = drive_reconciliation(work, reviewer, work_id, "completed")
    assert len(completed.completion_commands) == 2
    (report,) = [entry for entry in completed.results if entry.tool == REPORT_INVOICE]
    ref = ArtifactRef.model_validate(json.loads(report.data_json)["artifacts"][0])
    status, _, body = signed_finance(
        "GET",
        f"/api/artifacts/{ref.resource_id}/{ref.artifact_id}"
        f"?revision={ref.logical_revision}&download=1",
    )
    assert status == 200
    assert json.loads(body) == [
        {
            "gap": "1.5",
            "line_id": "line-1",
            "receipt_ids": ["shipment-1"],
            "unit": "t",
        }
    ]

    def reopen():
        return signed_finance("GET", f"/api/work/{work_id}")

    status, _, body = reopen()
    assert status == 200 and json.loads(body)["work"]["status"] == "completed"
    current_grants.clear()
    assert reopen()[0] == 403
    current_grants.add(invoice_key)
    status, _, body = reopen()
    assert status == 200 and json.loads(body)["work"]["status"] == "completed"

    answering = SimpleNamespace(
        product_requests=PostgresProductRequests(connection_factory),
        product_config=SemanticExecutionConfig(provider_id="none", model_version="none"),
    )
    signed_executive = signed_reconciliation_requests(
        invoice_store, executive, work, None, None, tmp_path, answering=answering
    )
    question = "Which receipts make up the posted quantity?"
    invoice_question = {
        "thread_id": "executive-invoice-original",
        "request_id": "executive-invoice-original",
        "question": question,
        "message_text": question,
        "invoice_context": {
            "invoice": query.invoice,
            "as_of": query.as_of.isoformat(),
        },
    }
    status, _, body = signed_executive("POST", "/api/ask", invoice_question)
    assert status == 200, body
    answer = json.loads(body)
    assert "15.5 t net received, 1.5 t billed above receipts" in answer["answer"]
    assert answer["invoice_answer"]["rows"][-1] == {
        "line_id": "line-1",
        "row": 3,
        "receipt_id": "shipment-1",
    }
    assert answer["semantic_calls"] == 0
    exact_source = ArtifactRef.model_validate(answer["invoice_answer"]["source"])
    status, _, original_bytes = signed_executive(
        "GET",
        f"/api/artifacts/{exact_source.resource_id}/{exact_source.artifact_id}"
        f"?revision={exact_source.logical_revision}&download=1",
    )
    assert status == 200 and b"shipment-1" in original_bytes
    assert hashlib.sha256(original_bytes).hexdigest() == exact_source.sha256
    late_revision = export(
        "G1-A",
        "2",
        [
            ("invoice", "line-1", "", "17", "t", "2026-12-02T14:00:00+05:45"),
            ("receipt", "line-1", "shipment-1", "15.5", "t", ""),
            ("receipt", "line-1", "shipment-late", "1.5", "t", ""),
        ],
    )
    signed_importer = signed_reconciliation_requests(
        invoice_store, reviewer, work, None, None, tmp_path, importer=True
    )
    status, _, body = signed_importer(
        "POST",
        "/api/invoices/import",
        {
            "command_id": "import-g1-late-receipt",
            "content_base64": b64encode(late_revision).decode(),
            "media_type": "text/csv",
            "expected_total": "17",
            "expected_invoice": query.invoice,
            "expected_revision": query.invoice_revision,
        },
    )
    assert status == 201, body
    old_status, _, old_body = signed_executive("GET", f"/api/ask/{answer['conversation_id']}")
    assert old_status == 200 and json.loads(old_body) == answer
    status, _, body = signed_executive(
        "POST",
        "/api/ask",
        {
            **invoice_question,
            "request_id": "executive-invoice-fresh",
            "thread_id": "executive-invoice-fresh",
        },
    )
    assert status == 200
    fresh = json.loads(body)
    assert "17 t net received, no difference" in fresh["answer"]
    assert fresh["invoice_answer"]["rows"][-1] == {
        "line_id": "line-1",
        "row": 4,
        "receipt_id": "shipment-late",
    }
    assert fresh["invoice_answer"]["context"]["revision"] == 2
    assert reopen()[0] == 200
