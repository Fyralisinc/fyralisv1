"""A simulated Kathmandu collections week using signed Ask and native photo intake."""

import asyncio
import json
import re
from base64 import b64encode
from contextlib import nullcontext
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from subprocess import CompletedProcess
from types import SimpleNamespace
from unittest.mock import patch

from jsonschema import Draft202012Validator

from fyralis.app.receivables_case_evidence import SOURCE, observation_key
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
from fyralis.connectors.operations.local_formats import CSV, write_table
from fyralis.connectors.runtime import RawDeliveryV1
from fyralis.connectors.runtime.fakes import InMemoryRawObjectStore
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import PrincipalContext, PrincipalId
from fyralis.ingestion import (
    MediaFragment,
    MediaInterpretation,
    MediaPosition,
    MediaUnitReading,
    MediaUsage,
)
from fyralis.objects import SourceReferenceInput
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import (
    NoChangeCall,
    ObjectLocalStateRevisionSupportMode,
    RunMode,
    SemanticExecutionConfig,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryEpistemicForm,
    StateEntryRevision,
    UpdateObjectStateCall,
)
from tests.product.test_taught_followups import TEACH_CASH
from tests.support.analytics_host import mount, signed_analytics_session
from tests.support.jagadamba_receivables_fixtures import row

PLUGIN = "noisy-collections-week"
CASE_PROOF_PLUGIN = "noisy-collections-evidence-proof"
PHOTO_DIR = Path(__file__).parents[1] / "fixtures" / "jagadamba_receivables_week"
PHOTOS = (PHOTO_DIR / "receipt-blurred.jpg", PHOTO_DIR / "receipt-resend.jpg")
INVOICE = "JGD-26-01841"
NEIGHBOR = "JGD-26-02841"
SECOND = "JGD-26-09221"
DHR = "DHR-HARDWARE"
BDL = "BDL-TRADERS"
AMBIGUOUS = (
    "Record a follow-up update. DHR ko '841' bill bholi 3 lakh re. Duita 841 bill chha, "
    "they didn't say which one. Don't assume."
)
FIRST = (
    "Record a follow-up update. Confirm bho, JGD-26-01841 ho. DHR le bholi 3 lakh dinchhu bhanyo."
)
CORRECTION = (
    "Record a follow-up update. Correction from DHR for JGD-26-01841. "
    "Bholi 3 lakh haina, budhbar 2.5 lakh chai pakka. Wednesday, not Tuesday."
)
SECOND_NOTE = (
    "Record a follow-up update. BDL's JGD-26-09221, malik says ek lakh assi hazaar Thursday. "
    "Old cheque ko 40k chai count nagarnu."
)
CONTACT = (
    "Log a follow-up. DHR for JGD-26-01841: 'paisa halisake' bhancha. Forwarded two pics; "
    "the first is blurry, the resend says cheque pending. Finance ledger ma dekhiyeko chaina. "
    "Friday check garam, not Thursday."
)
TEXT_MESSAGES = (TEACH_CASH, AMBIGUOUS, FIRST, CORRECTION, SECOND_NOTE, CONTACT)
ROOT = "/api/analytics/receivables"
TENANT_INSTALLATION = "synthetic-receivables-week"
SENDER = "15550000000"
SUBJECT = f"Invoice {INVOICE} for {DHR} in NPR"
DIMENSION = "How much of the current promise has Finance verified?"


class CollectionStateModel:
    def deliberate(self, turn):
        assert turn.mode == RunMode.ASSIMILATE
        for item in turn.context.visible_evidence:
            if (
                item.handle not in turn.context.trigger.evidence_handles
                or SUBJECT not in item.content
            ):
                continue
            match = re.search(
                r"ERP verified NPR ([0-9.]+) toward this promise\. Collection status: ([a-z_]+)",
                item.content,
            )
            if match is None or not item.bound_object_handles:
                continue
            amount, status = match.groups()
            (owner,) = item.bound_object_handles
            promise = re.search(r"The dealer promised NPR ([0-9.]+) by ([0-9-]+)\.", item.content)
            assert (
                promise
                and "cheque pending" in item.content
                and "associated reviewed WhatsApp receipt Evidence" in item.content
            )
            promised, due = promise.groups()
            statement = (
                f"For {SUBJECT}, the confirmed promise is NPR {promised} by {due}. "
                f"Staff reported that the reviewed cheque was pending. Finance verified NPR {amount} "
                f"toward the current promise. The case is {status}."
            )
            fields = {
                "statement": statement,
                "epistemic_form": StateEntryEpistemicForm.ATTRIBUTED_REPORT,
                "basis_evidence_handles": (item.handle,),
            }
            prior = [
                entry
                for state in turn.object_local_states
                if state.object_handle == owner
                for entry in state.entries
                if entry.dimension == DIMENSION
            ]
            if prior:
                return SemanticTurnResponse(
                    calls=(
                        UpdateObjectStateCall(
                            object=owner,
                            revise=(
                                StateEntryRevision(
                                    entry=prior[0].entry,
                                    support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                                    **fields,
                                ),
                            ),
                        ),
                    )
                )
            return SemanticTurnResponse(
                calls=(
                    UpdateObjectStateCall(
                        object=owner,
                        add=(StateEntryAdd(dimension=DIMENSION, **fields),),
                    ),
                )
            )
        return SemanticTurnResponse(
            calls=(NoChangeCall(reason="No change to the selected collections case."),)
        )


def _photo_intake(connect, installation, clock, live):
    operator = next(
        policy.principal for role, policy, _ in installation.roles if role == "executive-1"
    )
    reader = PrincipalContext(
        tenant_id=operator.tenant_id, principal_id=PrincipalId("receipt-reader"), policy_version=1
    )
    tenant = str(operator.tenant_id)
    audience = frozenset({str(operator.principal_id)})
    jobs = WhatsAppMediaJobStoreV1(
        connect,
        tenant_id=tenant,
        installation_id=TENANT_INSTALLATION,
        generation=1,
        intake_audience=audience,
    )
    originals = InMemoryRawObjectStore()
    ledger = EvidenceLedger(connect)
    captured = {}
    readings = {}

    class Photos:
        def read_verified(self, message):
            return captured[message.event_id]

        def read(self, occurrence, content):
            index = next(i for i, path in enumerate(PHOTOS) if path.read_bytes() == content)
            if live:
                interpretation = live.photo(occurrence, content, index)
            else:
                interpretation = MediaInterpretation(
                    occurrence_digest=occurrence.digest,
                    profile_digest="1" * 64,
                    processor="synthetic-receipt",
                    usage=MediaUsage(
                        request_id=None,
                        model="fixture",
                        reported_model=None,
                        input_tokens=None,
                        output_tokens=None,
                        audio_seconds=0,
                        image_count=1,
                        pdf_pages=0,
                    ),
                    units=(
                        MediaUnitReading(
                            position=MediaPosition(kind="whole"),
                            coverage="complete" if index else "limited",
                            limitations=() if index else ("Reference and amount blurred.",),
                            fragments=(
                                MediaFragment(
                                    kind="text",
                                    text="Cheque lodged; clearance pending."
                                    + (
                                        f" Amount NPR 250,000.00, QA-491782, {INVOICE}."
                                        if index
                                        else ""
                                    ),
                                ),
                            ),
                        ),
                    ),
                )
            readings[index] = interpretation.model_dump(mode="json")
            return interpretation

    class NoOutbound:
        def publish_output_confirmed(self, *_args, **_kwargs):
            raise AssertionError("A simulated receipt must never send a message.")

    photos = Photos()
    publisher = NoOutbound()
    bridge = WhatsAppMediaBridgeV1(jobs, reader)
    core = WhatsAppGatewayCoreV1(
        WhatsAppGatewayStoreV1(connect, tenant_id=tenant),
        publisher,
        tenant_id=tenant,
        installation_id=TENANT_INSTALLATION,
        installation_generation=1,
        clock=clock,
        intake_allowed_senders=frozenset({SENDER}),
        media_bridge=bridge,
    )
    reviewer = WhatsAppIntakeReviewApi(
        jobs, ledger, photos, audience, lambda *_: False, clock=clock
    )
    deliveries = []
    for index, photo in enumerate(PHOTOS, 1):
        event = f"{index:064x}"
        content = photo.read_bytes()
        digest = sha256(content).hexdigest()
        captured[event] = content
        inbound = WhatsAppGatewayInboundV1(
            event_id=event,
            tenant_id=tenant,
            installation_id=TENANT_INSTALLATION,
            installation_generation=1,
            provider_message_id=f"simulated-receipt-{index}",
            chat_jid=f"{SENDER}@s.whatsapp.net",
            sender_jid=f"{SENDER}@s.whatsapp.net",
            admission_mode="bot",
            from_me=False,
            paired_account_digest="a" * 64,
            sender_identity_digest="b" * 64,
            received_at=clock(),
            message_kind="file",
            caption="dai bank slip yaha cha, check garnu",
            media=WhatsAppGatewayMediaV1(
                sha256=digest,
                byte_count=len(content),
                mime_type="image/jpeg",
                file_name=photo.name,
                object_key=f"whatsapp/v1/{tenant}/{TENANT_INSTALLATION}/generation-1/{event}/{digest}",
            ),
        )
        delivery = RawDeliveryV1(
            stream_name=WHATSAPP_INBOUND_TOPIC_V1,
            partition=0,
            offset=index,
            message=inbound.model_dump_json().encode(),
        )
        deliveries.append(delivery)
        assert core.process(delivery).outcome == "WORK_STORED_PENDING_EXECUTION"
    worker = WhatsAppMediaWorkerV1(
        jobs,
        photos,
        originals,
        photos,
        ledger,
        publisher,
        reader,
        clock,
        max_visual_calls=2,
        intake_audience=audience,
    )
    for _ in range(12):
        if not worker.run_once():
            break
    else:
        raise AssertionError("Two receipt jobs did not settle.")
    for delivery in deliveries:
        core.process(delivery)
    assert not worker.run_once()
    review_items = reviewer.list_items(operator)
    assert len(review_items) == len(readings) == 2
    assert all(item["state"] == "intake_complete" and item["readings"] for item in review_items), (
        review_items
    )
    assert all(
        reviewer.read_original(operator, event) == content for event, content in captured.items()
    )
    blurred, clear = [readings[i]["units"][0] for i in range(2)]
    blurry_text = json.dumps(blurred).upper()
    clear_text = json.dumps(clear).upper()
    # The reader's coverage describes the visible portion. Even a complete reading
    # must disclose the image limitation and leave the obscured fields unasserted.
    assert any(
        re.search(r"blur|illegible|unreadable|obscur|wash(?:ed)? out|unclear", item, re.I)
        for item in blurred["limitations"]
    ), blurred
    assert (
        "491782" not in blurry_text and "250,000" not in blurry_text and INVOICE not in blurry_text
    ), blurred
    assert "491782" in clear_text and "250,000" in clear_text and INVOICE in clear_text, clear
    assert "PENDING" in clear_text, clear
    return readings, next(
        item["readings"][0]["evidence_id"]
        for item in review_items
        if item["event_id"] == f"{2:064x}"
    )


def test_noisy_signed_collections_week(tmp_path, connection_factory, pytestconfig):
    now = datetime.fromisoformat("2026-12-07T09:00:00+05:45")

    def clock():
        return now

    live = pytestconfig.pluginmanager.get_plugin(PLUGIN)
    case_proof = pytestconfig.pluginmanager.get_plugin(CASE_PROOF_PLUGIN)
    model = live.assimilation_model if live else CollectionStateModel()
    installation = mount(
        connection_factory,
        tmp_path,
        clock=SimpleNamespace(now=clock),
        ask_model=model,
        semantic_config=(
            SemanticExecutionConfig(provider_id="codex-cli", model_version=model.config.model)
            if live
            else None
        ),
    )

    def interpret(*, message, context):
        if live:
            return live.ask.interpret(message=message, context=context)
        scope = context["follow_up"]
        if message == TEACH_CASH:
            output = {
                "proposal": {
                    "operation": "teach",
                    "title": "Collect dealer promises",
                    "preset": "overdue_receivable",
                    "evidence": "posted_cash",
                    "follow_up_days": 2,
                    "comparison_rule": None,
                },
                "question": None,
            }
        elif message == AMBIGUOUS:
            output = {
                "choice": None,
                "date": None,
                "amount": None,
                "question": "Which full invoice number is it?",
            }
        else:
            gate = "can_log" if message == CONTACT else "can_start"
            candidates = [entry for entry in scope["findings"] if entry[gate]]
            target = SECOND if message == SECOND_NOTE else INVOICE
            (choice,) = [
                i
                for i, item in enumerate(candidates, 1)
                if f"Invoice {target} " in item["description"]
            ]
            due, amount = {
                FIRST: ("2026-12-08", "300000"),
                CORRECTION: ("2026-12-09", "250000"),
                SECOND_NOTE: ("2026-12-10", "180000"),
                CONTACT: ("2026-12-11", None),
            }[message]
            output = {"choice": choice, "date": due, "amount": amount, "question": None}

        def runner(command, prompt, _workspace, _timeout):
            schema = Path(command[command.index("--output-schema") + 1])
            if message == TEACH_CASH:
                preset = json.loads(prompt.splitlines()[-1])["presets"]["overdue_receivable"]
                assert "promised amount and date" in preset["case_behavior"]
                assert "exact invoice" in preset["case_behavior"]
            Draft202012Validator(json.loads(schema.read_text())).validate(output)
            Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(output))
            return CompletedProcess(command, 0, "", "")

        return CodexCliProvider(CodexCliConfig(), runner=runner).interpret_ask_turn(
            message=message, context=context
        )

    async def journey():
        nonlocal now
        _, operator_policy, runtime = next(
            item for item in installation.roles if item[0] == "executive-1"
        )
        operator = operator_policy.principal
        document_key = json.dumps(
            [str(operator.principal_id), DHR, "NPR", INVOICE], separators=(",", ":")
        )
        invoice_reference = SourceReferenceInput(
            source_instance_id=SOURCE,
            namespace="erp.receivables.invoice",
            value=json.dumps([DHR, "NPR", INVOICE], separators=(",", ":")),
        )
        finance = await signed_analytics_session(installation, tmp_path, "importer", interpret)
        sales = await signed_analytics_session(installation, tmp_path, "executive-1", interpret)
        limited = await signed_analytics_session(installation, tmp_path, "limited", interpret)
        await limited("GET", ROOT + "/preferences", status=403)
        requests = []
        checkpoints = {}
        explanations = []
        revision = None

        async def ask(message, thread="dhr", parent=None, replay=None):
            payload = replay or {
                "thread_id": thread,
                "request_id": f"week-{len(requests) + 1}",
                "message_text": message,
                "question": message,
                "analytics_context": {"domain": "receivables"},
                **({"parent_request_id": parent["conversation_id"]} if parent else {}),
            }
            if replay is None:
                requests.append(payload)
            reply, _ = await sales("POST", "/api/ask", payload, status=(200, 202))
            for _ in range(650):
                if reply["status"] not in {"running", "pending"}:
                    break
                await asyncio.sleep(0.2)
                reply, _ = await sales("GET", "/api/ask/" + reply["conversation_id"])
            assert reply["status"] == "completed", reply
            return reply

        async def export(when, balance, allocations, controls, *, wrong=False, no_row=False):
            nonlocal revision, now
            now = datetime.fromisoformat(when)
            day = when[:10]
            rows = [
                row(
                    "balance",
                    day,
                    DHR,
                    "NPR",
                    str(value),
                    invoice=invoice,
                    issued="2026-10-20",
                    due="2026-11-23",
                )
                for invoice, value in ((INVOICE, balance), (NEIGHBOR, 410000))
                if not (no_row and invoice == INVOICE)
            ]
            dhr_total = 410000 + (0 if no_row else balance)
            rows += [
                row("control", day, DHR, "NPR", str(dhr_total)),
                row(
                    "balance",
                    day,
                    BDL,
                    "NPR",
                    "682000",
                    invoice=SECOND,
                    issued="2026-10-26",
                    due="2026-11-25",
                ),
                row("control", day, BDL, "NPR", "682000"),
                row(
                    "balance",
                    day,
                    "KSM-SUPPLIERS",
                    "NPR",
                    "925750",
                    invoice="JGD-26-10477",
                    issued="2026-11-05",
                    due="2026-12-05",
                ),
                row("control", day, "KSM-SUPPLIERS", "NPR", "925750"),
            ]
            rows += [
                {
                    **row(
                        "allocation",
                        posted[:10],
                        DHR,
                        "NPR",
                        str(amount),
                        invoice=invoice,
                        allocation=key,
                    ),
                    "posted_at": posted,
                }
                for invoice, key, amount, posted in allocations
            ]
            rows += [
                row("payment_control", date, dealer, "NPR", str(total))
                for dealer, date, total in controls
            ]
            rows = [{"posted_at": "", **item} for item in rows]
            result, _ = await finance(
                "POST",
                ROOT + "/import",
                {
                    "command_id": f"week-{revision}-{'bad' if wrong else 'good'}",
                    "expected_revision": revision,
                    "expected_rows": len(rows),
                    "content_base64": b64encode(write_table(rows, CSV)).decode(),
                    "as_of": when,
                    "media_type": CSV,
                    "expected_total": {"NPR": str(dhr_total + 682000 + 925750)},
                },
                status=422 if wrong else 201,
            )
            if not wrong:
                revision = result["snapshot"]["logical_revision"]
                if revision > 1:
                    ledger_key = json.dumps([DHR, "NPR", INVOICE], separators=(",", ":"))
                    ledger = runtime.evidence.document_manifest(
                        operator.tenant_id, SOURCE, ledger_key, operator
                    )
                    assert ledger is not None and int(ledger.revision_key.split(":")[2]) == revision
            return result

        async def view(client=sales):
            return (await client("GET", ROOT + "/preferences"))[0]

        async def check(name, expected, verified, due, *, client=sales):
            current = (await view(client))["findings"]
            cases = {
                item["collection"]["promise"]["invoice_id"]: item["collection"]
                for item in current
                if item["collection"]
            }
            assert set(cases) == {INVOICE, SECOND}, cases
            result = cases[INVOICE]
            assert (result["state"], result["verified_amount"], result["follow_up_due"]) == (
                expected,
                verified,
                due,
            ), result
            manifest = runtime.evidence.document_manifest(
                operator.tenant_id, SOURCE, document_key, operator
            )
            assert manifest is not None, (name, "signed case missing from Evidence")
            evidence = [
                runtime.evidence.get(operator.tenant_id, section.evidence_id, operator)
                for section in manifest.sections
            ]
            contents = "\n".join(item.candidate.content for item in evidence)
            assert (
                f"ERP verified NPR {verified}" in contents
                and f"Collection status: {expected}" in contents
            )
            assert "promised NPR 250000 by 2026-12-09" in contents and INVOICE in contents
            assert result["source"]["sha256"] in contents
            checkpoints[name] = cases
            return result

        async def check_state(expected, amount):
            manifest = runtime.evidence.document_manifest(
                operator.tenant_id, SOURCE, document_key, operator
            )
            historical = runtime.evidence.document_manifest(
                operator.tenant_id,
                SOURCE,
                observation_key(document_key, manifest.revision_key),
                operator,
            )
            (primary,) = [
                record
                for section in manifest.sections
                if (
                    record := runtime.evidence.get(
                        operator.tenant_id, section.evidence_id, operator
                    )
                )
                and "ERP verified NPR" in record.candidate.content
            ]
            (original,) = [
                record
                for section in historical.sections
                if (
                    record := runtime.evidence.get(
                        operator.tenant_id, section.evidence_id, operator
                    )
                )
                and "ERP verified NPR" in record.candidate.content
            ]
            assert original.candidate.content == primary.candidate.content
            invoice = runtime.objects.resolve_source_reference(
                operator.tenant_id, invoice_reference, operator
            )
            assert invoice is not None and invoice.canonical_name == SUBJECT
            with connection_factory() as conn:
                (route_id,) = conn.execute(
                    "SELECT event_id FROM evidence.document_route_outbox "
                    "WHERE tenant_id=%s AND source_instance_id=%s AND document_key=%s AND revision_key=%s",
                    (
                        str(operator.tenant_id),
                        str(SOURCE),
                        historical.document_key,
                        historical.revision_key,
                    ),
                ).fetchone()
            assert runtime.document_routes.run_once(
                operator.tenant_id, "collection-documents", event_ids=(route_id,)
            )
            assert not runtime.document_routes.run_once(
                operator.tenant_id, "collection-documents-replay", event_ids=(route_id,)
            )
            failures = []
            write = runtime.object_states.apply_effects

            def observe_write(*args, **kwargs):
                try:
                    return write(*args, **kwargs)
                except Exception as error:
                    failures.append(str(error))
                    raise

            admission = live.assimilation_observation(original) if live else nullcontext()
            with admission, patch.object(runtime.object_states, "apply_effects", observe_write):
                (processed,) = runtime.assimilation.run_once(
                    operator.tenant_id, operator, "collection-state", limit=1
                )
            assert processed.job.evidence_id == original.evidence_id
            assert processed.acknowledged, (
                failures,
                processed.job.status,
                processed.job.last_error_code,
            )
            assert (
                processed.job.terminal_outcome
                and processed.job.terminal_outcome.object_state_receipt
            )
            with connection_factory() as conn:
                rows = conn.execute(
                    """WITH latest AS (
                           SELECT active_entry_version_ids FROM semantic_runs.object_local_state_effects
                           WHERE tenant_id=%s AND object_id=%s ORDER BY state_version DESC LIMIT 1
                       ) SELECT entry_version_id, entry_id, statement, basis_evidence_ids
                       FROM semantic_runs.object_local_state_entry_versions
                       WHERE entry_version_id=ANY((SELECT active_entry_version_ids FROM latest)::text[])
                         AND basis_evidence_ids @> ARRAY[%s]""",
                    (str(operator.tenant_id), str(invoice.object_id), str(original.evidence_id)),
                ).fetchall()
            candidates = []
            for state in rows:
                statement = state[2].lower().replace(",", "")
                amount_phrase = rf"(?:verif\w*|post\w*|allocat\w*|paid|received).{{0,70}}\b{amount}\b|\b{amount}\b.{{0,70}}(?:verif\w*|post\w*|allocat\w*|paid|received)"
                if not re.search(amount_phrase, statement):
                    continue
                if expected == "part_paid" and not re.search(
                    r"part|reopen|short|remain|open|outstanding|revers", statement
                ):
                    continue
                if expected == "paid" and not re.search(
                    r"paid|fulfil|satisf|complet|met|covered|closed|settled", statement
                ):
                    continue
                candidates.append(state)
            if explanations:
                candidates = [
                    state for state in candidates if state[1] == explanations[-1]["state_entry_id"]
                ]
            assert candidates, (expected, amount, rows)
            state = candidates[0]
            answer, _ = await sales(
                "POST",
                "/api/ask",
                {
                    "request_id": f"collections-state-{expected}-{manifest.generation}",
                    "question": DIMENSION,
                    "state_entry_version_id": state[0],
                },
            )
            assert answer["status"] == "completed" and answer["segments"][0]["text"] == state[2], (
                answer
            )
            assert str(original.evidence_id) in {
                item["evidence_id"] for item in answer["segments"][0]["citations"]
            }
            explanations.append(
                {
                    "answer": answer["segments"][0],
                    "state_entry_version_id": state[0],
                    "state_entry_id": state[1],
                    "invoice_object_id": str(invoice.object_id),
                    "current_case_document_revision": manifest.revision_key,
                }
            )
            return original.evidence_id

        await export("2026-12-07T09:00:00+05:45", 1250000, (), ())
        taught = await ask(TEACH_CASH, "setup")
        assert taught.get("follow_up", {}).get("phase") == "draft", taught
        assert taught["follow_up"]["preview"]["intent"]["evidence"] == "posted_cash"
        assert (await ask("Publish follow-up workflow", "setup", taught))["follow_up"][
            "phase"
        ] == "published"
        result, _ = await sales("GET", ROOT)
        targets = {
            invoice: next(
                finding["finding_id"]
                for finding in result["findings"]
                if f"Invoice {invoice} " in finding["description"]
            )
            for invoice in (INVOICE, SECOND)
        }

        unclear = await ask(AMBIGUOUS)
        assert "follow_up" not in unclear and "?" in unclear["answer"], unclear
        assert not (await view())["findings"]

        async def promise(message, amount, day, invoice=INVOICE, thread="dhr", parent=None):
            preview = await ask(message, thread, parent)
            reply = preview.get("follow_up", {})
            assert (
                reply.get("phase") == "update_preview" and reply["finding_id"] == targets[invoice]
            ), preview
            intent = reply["preview"]["intent"]
            assert (Decimal(intent["amount"]), intent["due_date"]) == (Decimal(amount), day), (
                preview
            )
            saved = await ask("Confirm follow-up update", thread, preview)
            assert saved["follow_up"]["phase"] == "saved", saved
            assert await ask("", replay=requests[-1]) == saved
            return saved

        first = await promise(FIRST, "300000", "2026-12-08", parent=unclear)
        now = datetime.fromisoformat("2026-12-07T17:40:00+05:45")
        await promise(CORRECTION, "250000", "2026-12-09", parent=first)
        await promise(SECOND_NOTE, "180000", "2026-12-10", SECOND, "bdl")
        monday = await check("monday_corrected", "awaiting_payment", "0", False)
        assert Decimal(monday["promise"]["amount"]) == 250000

        now = datetime.fromisoformat("2026-12-08T16:10:00+05:45")
        # Review the original and its retained reading. The operator supplies one short Ask note.
        images, receipt_id = await asyncio.to_thread(
            _photo_intake, connection_factory, installation, clock, live
        )
        await check("tuesday_after_receipt_photos", "awaiting_payment", "0", False)
        contact = await ask(CONTACT, "contact")
        assert contact.get("follow_up", {}).get("phase") == "update_preview", contact
        assert contact["follow_up"]["preview"]["intent"]["next_follow_up"] == "2026-12-11", contact
        assert (await ask("Confirm follow-up update", "contact", contact))["follow_up"][
            "phase"
        ] == "saved"
        link = {
            "operation": "collection_follow_up",
            "command_id": "link-reviewed-receipt",
            "expected_revision": (await view())["revision"],
            "finding_id": targets[INVOICE],
            "next_follow_up": "2026-12-11",
            "note": CONTACT,
            "receipt_evidence_id": receipt_id,
        }
        await sales(
            "POST", ROOT + "/preferences", link | {"receipt_evidence_id": "absent"}, status=403
        )
        linked = (await sales("POST", ROOT + "/preferences", link))[0]
        assert (await sales("POST", ROOT + "/preferences", link))[0] == linked
        manifest = runtime.evidence.document_manifest(
            operator.tenant_id, SOURCE, document_key, operator
        )
        texts = [
            runtime.evidence.get(
                operator.tenant_id, section.evidence_id, operator
            ).candidate.content
            for section in manifest.sections
        ]
        assert any(
            receipt_id in text and "Finance postings verify cleared cash" in text for text in texts
        )

        other = (NEIGHBOR, "AL-22881", 380000, "2026-12-08T14:30:00+05:45")
        partial = (INVOICE, "AL-23208", 100000, "2026-12-09T14:20:00+05:45")
        rest = (INVOICE, "AL-23519", 150000, "2026-12-10T12:30:00+05:45")
        replacement = (INVOICE, "AL-24002", 150000, "2026-12-13T15:30:00+05:45")
        bdl_controls = [(BDL, f"2026-12-{day:02d}", 0) for day in range(7, 11)]
        await export(
            "2026-12-09T10:00:00+05:45", 0, (other,), [(DHR, "2026-12-08", 380000)], no_row=True
        )
        await check(
            "wednesday_omitted_invoice_and_other_allocation", "awaiting_payment", "0", False
        )
        await export(
            "2026-12-09T17:00:00+05:45",
            1150000,
            (other, partial),
            [
                (DHR, "2026-12-08", 380000),
                (DHR, "2026-12-09", 99999),
            ],
            wrong=True,
        )
        await check("wednesday_rejected_wrong_finance_control", "awaiting_payment", "0", False)
        controlled = [(DHR, "2026-12-08", 380000), (DHR, "2026-12-09", 100000)]
        await export("2026-12-09T17:00:00+05:45", 1150000, (other, partial), controlled)
        await check("wednesday_partial", "part_paid", "100000", False)
        await export(
            "2026-12-10T16:00:00+05:45",
            1000000,
            (other, partial, rest),
            [*controlled, (DHR, "2026-12-10", 150000), *bdl_controls],
        )
        assert (await check("thursday_paid_promise_not_full_invoice", "paid", "250000", False))[
            "source_rows"
        ]
        original_paid = await check_state("paid", "250000")
        corrected = [*controlled, (DHR, "2026-12-10", 0), *bdl_controls]
        await export("2026-12-11T17:00:00+05:45", 1150000, (other, partial), corrected)
        await check("friday_bounced_payment", "part_paid", "100000", True)
        original_reopened = await check_state("part_paid", "100000")
        assert checkpoints["friday_bounced_payment"][SECOND]["state"] == "missed"
        now = datetime.fromisoformat("2026-12-12T12:00:00+05:45")
        await check("saturday_no_erp_delivery", "part_paid", "100000", True)
        await export(
            "2026-12-13T17:00:00+05:45",
            1000000,
            (other, partial, replacement),
            [*corrected, (DHR, "2026-12-13", 150000)],
        )
        reopened = await signed_analytics_session(installation, tmp_path, "executive-1", interpret)
        assert (
            await check("sunday_replacement_payment", "paid", "250000", False, client=reopened)
        )["source_rows"]
        assert checkpoints["sunday_replacement_payment"][SECOND]["state"] == "missed"
        assert not (await view(finance))["findings"]
        manifest = runtime.evidence.document_manifest(
            operator.tenant_id, SOURCE, document_key, operator
        )
        assert (
            runtime.evidence.document_manifest(
                operator.tenant_id, SOURCE, document_key, installation.issuer
            )
            is None
        )
        original_replacement = await check_state("paid", "250000")
        installation.set_access("executive-1", "receivables", granted=False)
        assert all(
            runtime.evidence.get(operator.tenant_id, item.evidence_id, operator) is None
            for item in manifest.sections
        )
        for original in (original_paid, original_reopened, original_replacement):
            assert runtime.evidence.get(operator.tenant_id, original, operator) is None
            assert (
                runtime.evidence.get_for_grounding(operator.tenant_id, original, operator) is None
            )
        await reopened("GET", ROOT + "/preferences", status=403)
        assert installation.model_calls == 0
        if live:
            live.ask.save_witness(
                {"clarification": unclear["answer"], "photos": images, "timeline": checkpoints}
            )
        if case_proof:
            case_proof.save(
                {
                    "reviewed_receipt_evidence_id": receipt_id,
                    "explanations": explanations,
                    "timeline": checkpoints,
                    "revoked_evidence_denied": True,
                }
            )

    asyncio.run(journey())
