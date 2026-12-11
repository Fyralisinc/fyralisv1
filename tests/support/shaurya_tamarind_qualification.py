"""Rehearse Tamarind T-940 against a fresh signed Shaurya installation."""

import argparse
import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
from contextlib import nullcontext
from copy import copy
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode

from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.runtime_settings import (
    AssimilationSettings,
    AutomationSettings,
    RuntimeSettings,
    RuntimeSettingsService,
)
from fyralis.app.staff_preset_runtime import StaffPresetInputs
from fyralis.execution import AskTurnIntent
from fyralis.foundation import EvidenceId
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    CapabilityHumanQuestion,
    RunMode,
    SearchCall,
    SemanticExecutionConfig,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryEpistemicForm,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.capability_inquiries import HumanQuestionValue
from fyralis.semantic_loop.learning_assessment import LearningObservation
from scripts.serve_company_preview import NoModel
from scripts.serve_shaurya_demo import isolated_database
from tests.conftest import _provider_free_popen
from tests.support.jagadamba_photo_rehearsal import _deny_remote
from tests.support.shaurya_tamarind_models import (
    KIND,
    DispatchProof,
    FixtureLearning,
    LiveAsk,
    ReplayedAssimilation,
    SettledRun,
    allowance_claim,
    executable,
    scope,
    sha,
    write_json,
)
from tests.support.shaurya_three_role_pilot import set_ceo_source_access
from tests.support.staff_workflow_host import IMPORTER, TENANT, mount_staff_workflow_host

OWNER, SALES, OUTSIDER = "finance-operator", "sales", "receiving"
CEO = "ceo-reader"
DEALER, INVOICE = "Tamarind", "T-940"
AGING, BANK, NOTES = "aged-bills.csv", "bank-allocations.csv", "sales-promises.csv"
AGING_SOURCE, BANK_SOURCE = "reviewed-tamarind-aging", "reviewed-tamarind-bank"
NOTES_SOURCE = "reviewed-tamarind-sales"
OPENING_CUTOFF = "2026-12-07T17:00:00+05:45"
FRIDAY_CUTOFF = "2026-12-11T17:00:00+05:45"
SATURDAY_CUTOFF = "2026-12-12T17:00:00+05:45"
PROMISE = "Tamarind promised to pay the remaining NPR 1,550,000 on Friday, 11 December 2026."
REPLY = (
    "Tamarind's accounts team confirmed there is no new payment posted. "
    "They now expect a Monday bank transfer."
)
CORRECTION = (
    "Correction from Sales: Tamarind now estimates Tuesday, 15 December. "
    "They gave an estimate. Finance hasn't posted a new payment."
)
ASK_OPEN = (
    "What is still outstanding on Tamarind T-940, and what did Sales say Tamarind committed to? "
    "Show the sources."
)
ASK_PAID = "Did Finance verify Tamarind T-940 is paid at Friday's cutoff? Show the sources."
ASK_UNPAID = (
    "What is still outstanding on Tamarind T-940 at Friday's cutoff, and is the promise verified? "
    "Show the sources."
)
ASK_UNKNOWN = (
    "At the latest cutoff, can Finance verify whether Tamarind T-940 is paid? Show the sources."
)
ASK_QUESTIONS = (ASK_OPEN, ASK_PAID, ASK_UNPAID, ASK_UNKNOWN)
CASES = "/api/work/staff-cases"
INBOX = "/api/work/web-staff-questions"
CHECKS = {
    "accepted_originals",
    "native_assimilation",
    "neutral_company_ask",
    "paid_no_question",
    "corrected_unpaid_single_question",
    "signed_reply_correction_and_replay",
    "missing_cutoff_unknown",
    "native_learning",
    "source_access",
}
CHECKPOINTS = {
    "accepted",
    "opening_state",
    "opening_ask",
    "paid",
    "corrected",
    "reply",
    "missing",
    "learning",
}
LIVE_ALLOWANCE = "tamarind-t940-isolated-signed-qualification"
LEARNING_SETTINGS = RuntimeSettings(
    automation=AutomationSettings(learning_every_batches=3, run_work=False),
    assimilation=AssimilationSettings(batch_size=1),
)


class Clock:
    def __init__(self):
        self.set("2026-12-07T17:10:00+05:45")

    def set(self, instant):
        self.instant = datetime.fromisoformat(instant)

    def now(self):
        return self.instant


class FixtureAsk:
    def __init__(self, assimilation=None):
        self.questions = []
        self.assimilation = assimilation

    def interpret_ask_turn(self, *, message, context):
        assert message in ASK_QUESTIONS and not context.get("workspace")
        records = [
            entry
            for entry in context.get("workspace_records", ())
            if entry["key"] == [DEALER, INVOICE] or entry["key"] == (DEALER, INVOICE)
        ]
        if records and message in {ASK_PAID, ASK_UNPAID}:
            (record,) = records
            cells = {cell["id"]: cell["value"] for cell in record["cells"]}
            value, posted = cells["overdue_balance"], cells["net_posted"]
            reply = (
                f"Tamarind T-940 has NPR {value} outstanding and NPR {posted} posted by Finance."
            )
            if record["status"] == "settled":
                reply += " It is verified paid."
            elif record["status"] == "outstanding":
                assert record["finance_reporting_cutoff"] == FRIDAY_CUTOFF, record
                assert record["reviewed_promise"]["text"] == PROMISE, record
                reply += " The Friday promise is unverified."
                reply += " The matched Finance reporting cutoff was 17:00 Kathmandu time."
            return AskTurnIntent(
                route="workspace_data", reply=reply, workspace_record_refs=(record["ref"],)
            )
        return AskTurnIntent(route="answer", search_question=message)

    def deliberate(self, request):
        if request.mode is RunMode.ASSIMILATE:
            return (
                self.assimilation.deliberate(request)
                if self.assimilation
                else self.assimilate(request)
            )
        text = (
            request.question_user_message
            or (request.context.trigger.question or "").split("\n", 1)[0]
        )
        self.questions.append(
            {
                "text": text,
                "allowed": [str(tool) for tool in request.allowed_tools],
                "bootstrap": [item.content for item in request.context.visible_evidence],
                "search": [
                    [item.content for item in page.results.visible_evidence]
                    for page in request.search_results
                ],
                "issues": [str(issue) for issue in request.protocol_issues],
            }
        )
        assert text in ASK_QUESTIONS
        if not request.search_results:
            return SemanticTurnResponse(calls=(SearchCall(questions=(f"{DEALER} {INVOICE}",)),))
        required_fragment = {ASK_OPEN: PROMISE, ASK_UNKNOWN: SATURDAY_CUTOFF}.get(text, INVOICE)
        originals = {
            str(item.handle): item
            for item in (
                *request.context.visible_evidence,
                *(
                    item
                    for page in request.search_results
                    for item in page.results.visible_evidence
                ),
            )
            if DEALER in item.content
            and INVOICE in item.content
            and required_fragment in item.content
        }
        assert originals, "Neutral Ask did not discover any Tamarind T-940 originals"
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=tuple(
                        AnswerSegment(
                            text=item.content, factual=True, citation_handles=(item.handle,)
                        )
                        for item in originals.values()
                    ),
                    coverage_statement="From the issued Tamarind originals.",
                ),
            )
        )

    @staticmethod
    def assimilate(request):
        trigger = request.context.trigger.evidence_handles
        rows = [item for item in request.context.visible_evidence if item.handle in trigger]
        assert len(rows) == 1 and DEALER in rows[0].content and INVOICE in rows[0].content, rows
        (original,) = rows
        (invoice,) = original.bound_object_handles
        dimension = f"What does Tamarind T-940 observation {original.handle} report?"
        return SemanticTurnResponse(
            calls=(
                UpdateObjectStateCall(
                    object=invoice,
                    add=(
                        StateEntryAdd(
                            dimension=dimension,
                            statement=original.content,
                            epistemic_form=StateEntryEpistemicForm.ATTRIBUTED_REPORT,
                            basis_evidence_handles=(original.handle,),
                        ),
                    ),
                ),
            )
        )


def mount(
    connect,
    directory,
    models,
    clock,
    learning=None,
    settings=None,
    *,
    human_learning=False,
    human_intake=None,
    human_gate=None,
):
    forbidden = NoModel()
    return mount_staff_workflow_host(
        connect,
        directory,
        clock=clock,
        ask_model=models,
        work_model=forbidden,
        author_model=forbidden,
        sources=(AGING_SOURCE, BANK_SOURCE, NOTES_SOURCE),
        staff=(SALES, OUTSIDER, CEO),
        owner=OWNER,
        company_name="Shaurya Cement (synthetic Tamarind trial)",
        staff_channel="web",
        learning_model=learning,
        runtime_settings=settings,
        human_intake_model=human_intake,
        human_processing_gate=human_gate,
        human_processing_authorized=human_intake is not None,
        workflow_evidence_readers=(CEO,),
        workflow_workspace_readers=(CEO,) if human_learning else (),
        human_reporters=(OWNER, SALES) if human_learning else (),
        understanding_readers=(OWNER, CEO) if human_learning else (),
        semantic_config=SemanticExecutionConfig(
            provider_id="tamarind-qualification",
            model_version="gpt-6-sol",
            product_question=True,
        ),
        staff_display_names={SALES: "Rita Shah (Sales)", OWNER: "Kiran Joshi (Finance)"},
        staff_workflow_presets={
            "collections": StaffPresetInputs.model_validate(
                {
                    "sources": {
                        AGING: {"resource_id": AGING_SOURCE, "artifact_id": AGING},
                        BANK: {"resource_id": BANK_SOURCE, "artifact_id": BANK},
                    },
                    "staff": {"sales": SALES},
                    "collections_cutoff": "17:00:00",
                    "collections_promises": {"resource_id": NOTES_SOURCE, "artifact_id": NOTES},
                }
            )
        },
    )


async def upload(host, importer, resource, name, rows, expected_revision=None):
    payload = host.source_payload(resource, name, rows, expected_revision)
    received, _ = await importer(
        "POST", "/api/artifacts", payload.model_dump(mode="json"), status=201
    )
    return received["artifact"]


async def publish_finance(
    host, importer, cutoff, *, revision=None, paid=False, aging=True, bank=True
):
    accepted = {}
    if aging:
        accepted[AGING] = await upload(
            host,
            importer,
            AGING_SOURCE,
            AGING,
            [
                {
                    "account": DEALER,
                    "bill": INVOICE,
                    "overdue_rupees": "1760000",
                    "days_late": {OPENING_CUTOFF: "55", FRIDAY_CUTOFF: "59", SATURDAY_CUTOFF: "60"}[
                        cutoff
                    ],
                    "rep": SALES,
                    "reporting_cutoff": cutoff,
                }
            ],
            revision,
        )
    if bank:
        rows = [
            {
                "account": DEALER,
                "bill": INVOICE,
                "posting": "TR-60",
                "allocated_rupees": "210000",
                "currency": "NPR",
                "reporting_cutoff": cutoff,
            }
        ]
        if paid:
            rows.append(
                {
                    "account": DEALER,
                    "bill": INVOICE,
                    "posting": "TR-61",
                    "allocated_rupees": "1550000",
                    "currency": "NPR",
                    "reporting_cutoff": cutoff,
                }
            )
        accepted[BANK] = await upload(host, importer, BANK_SOURCE, BANK, rows, revision)
    return accepted


async def signed_ask(client, key, question, *, mode="auto"):
    command = {
        "mode": mode,
        "thread_id": "tamarind-" + key,
        "request_id": "tamarind-" + key,
        "message_text": question,
        "question": question,
    }
    result, _ = await client("POST", "/api/ask", command, status=(200, 201, 202))
    while result["status"] in {"running", "pending"}:
        await asyncio.sleep(0.1)
        result, _ = await client("GET", "/api/ask/" + result["conversation_id"], status=(200, 202))
    return command, result


async def check_originals(owner, outsider, result):
    citations = {
        citation["evidence_id"]: citation
        for segment in result["segments"]
        for citation in segment["citations"]
    }
    originals = {}
    for ident, citation in sorted(citations.items()):
        if citation["source_locator"].startswith("workspace-artifact:"):
            path = f"/api/ask/{result['conversation_id']}/evidence/{ident}"
        else:
            path = "/api/evidence/" + ident
        evidence, _ = await owner("GET", path)
        await outsider("GET", path, status=(403, 404))
        assert evidence["evidence_id"] == ident and evidence["content"], evidence
        originals[ident] = evidence
    assert originals, result
    return originals


async def activate(owner):
    setup, _ = await owner("GET", CASES + "/setup/collections")
    review, _ = await owner(
        "POST",
        CASES + "/setup/collections/review",
        {
            "request_id": "tamarind-reviewed-setup",
            "method": setup["method"],
            "sources": {source["key"]: source["reference"] for source in setup["sources"]},
        },
    )
    activated, _ = await owner("POST", CASES + "/confirm", {"token": review["token"]})
    return activated["subscription_id"]


async def case_at(owner, subscription):
    status, _ = await owner("GET", CASES + "/" + subscription)
    (case,) = status["cases"]
    assert case["key"] == [DEALER, INVOICE], case
    return case


def process_observation(host, connect, models, *, expect_new=True, manifest=None):
    from fyralis.app.staff_collections_evidence import staff_collection_reference

    principal = host.principals[OWNER]
    runtime = host.runtime
    if manifest is None:
        manifest = host.work.staff_cases.collection_evidence.current(principal, DEALER, INVOICE)
    assert manifest, "Collections published no accessible Tamarind observation"
    with connect() as connection:
        (event_id,) = connection.execute(
            "SELECT event_id FROM evidence.document_route_outbox "
            "WHERE tenant_id=%s AND source_instance_id=%s AND document_key=%s AND revision_key=%s",
            (
                str(principal.tenant_id),
                str(manifest.source_instance_id),
                manifest.document_key,
                manifest.revision_key,
            ),
        ).fetchone()
    routed = runtime.document_routes.run_once(
        principal.tenant_id, "tamarind-source-route", event_ids=(event_id,)
    )
    assert bool(routed) == expect_new, routed
    assert not runtime.document_routes.run_once(
        principal.tenant_id, "tamarind-source-replay", event_ids=(event_id,)
    )
    if not expect_new:
        return None
    (section,) = manifest.sections
    evidence = runtime.evidence.get(principal.tenant_id, section.evidence_id, principal)
    with connect() as connection:
        (assimilation_event,) = connection.execute(
            "SELECT event_id FROM evidence.route_outbox "
            "WHERE tenant_id=%s AND evidence_id=%s AND semantic_route='assimilate'",
            (str(principal.tenant_id), str(section.evidence_id)),
        ).fetchone()
    admit = models.assimilation_scope(evidence) if isinstance(models, LiveAsk) else nullcontext()
    with admit:
        processed = runtime.assimilation.run_frozen_batch(
            principal.tenant_id, principal, "tamarind-assimilation", (assimilation_event,)
        )
    assert tuple(member.evidence_id for member in processed.batch.members) == (section.evidence_id,)
    outcome = processed.batch.terminal_outcome
    assert processed.acknowledged and outcome and outcome.object_state_receipt, processed
    invoice = runtime.objects.resolve_source_reference(
        principal.tenant_id,
        staff_collection_reference(DEALER, INVOICE),
        principal,
    )
    assert invoice and INVOICE in invoice.canonical_name
    state = outcome.object_state_receipt.updates
    assert any(change.object_id == invoice.object_id for change in state), state
    return {
        "event_id": str(event_id),
        "invoice_id": str(invoice.object_id),
        "batch_id": processed.batch.batch_id,
        "input": str(section.evidence_id),
        "document": manifest.model_dump(mode="json"),
        "terminal": outcome.model_dump(mode="json"),
    }


async def answer_sources(client, outsider, answer):
    if sources := answer.get("workspace_sources"):
        opened = {}
        for source in sources:
            item = source["scope"]
            query = urlencode(
                {"subscription_id": item["subscription_id"], "snapshot_id": item["snapshot_id"]}
            )
            path = (
                f"{CASES}/workspace/{source['kind']}/cases/{item['case_id']}"
                f"/evidence/{source['evidence_id']}?{query}"
            )
            original, _ = await client("GET", path)
            assert original["evidence_id"] == source["evidence_id"] and original["content"], (
                original
            )
            await outsider("GET", path, status=(403, 404))
            opened[source["evidence_id"]] = original
        return opened
    return await check_originals(client, outsider, answer)


async def original_artifacts(client, outsider, originals):
    verified = {}
    for name, ref in originals.items():
        path = f"/api/artifacts/{ref['resource_id']}/{name}?revision={ref['logical_revision']}"
        result, _ = await client("GET", path)
        await outsider("GET", path, status=403)
        preview = result["preview"]
        assert preview["ref"]["sha256"] == ref["sha256"], preview
        verified[name] = preview
    return verified


async def ask_and_verify(client, outsider, key, question, *expected, models=None, mode="auto"):
    admission = models.question_scope(question) if isinstance(models, LiveAsk) else nullcontext()
    with admission:
        command, answer = await asyncio.wait_for(signed_ask(client, key, question, mode=mode), 600)
    prose = (answer.get("answer") or "").casefold().replace(",", "")
    missing = [pattern for pattern in expected if not re.search(pattern, prose)]
    originals = {}
    if answer["status"] != "completed" or not prose:
        missing.append("The signed answer did not complete.")
    elif any(answer.get(name) for name in ("analytics_answer", "work", "goal_id", "workflow")):
        missing.append("The reply crossed its signed neutral scope.")
    else:
        try:
            originals = await answer_sources(client, outsider, answer)
            result, _ = await client("POST", "/api/ask", command)
            if result != answer:
                missing.append("The signed answer changed on replay.")
        except (AssertionError, KeyError) as error:
            missing.append("Signed citation or replay failure: " + str(error)[:700])
    return {
        "command": command,
        "answer": answer,
        "originals": originals,
        "semantic_issues": missing,
    }


async def inbox(staff):
    return (await staff("GET", INBOX))[0]["questions"]


def settle_work(host, case, *, waiting):
    work_id = case["work_ids"][-1]
    principal = host.principals[OWNER]
    for _ in range(15):
        result = host.work.work.tick(principal, work_id)
        if result.status not in {"queued", "running"}:
            break
    assert result.status == ("waiting" if waiting else "completed"), result
    return work_id, result


def verify_learning_question_link(host, connect, question, current, opening):
    principal = host.principals[OWNER]
    with connect() as connection:
        entry = connection.execute(
            "SELECT entry_version_id, statement "
            "FROM semantic_runs.object_local_state_entry_versions "
            "WHERE tenant_id=%s AND object_id=%s AND basis_evidence_ids @> ARRAY[%s] "
            "ORDER BY entry_version_id LIMIT 1",
            (str(principal.tenant_id), current["invoice_id"], current["input"]),
        ).fetchone()
    assert entry, current
    proposed = CapabilityHumanQuestion(
        question=question["question"],
        condition=question["question"],
        recipient_object_id=host.policies[SALES].actor_object_id,
        routing_reason="The signed Sales inbox owns this exact invoice follow-up.",
        routing_observations=(LearningObservation(entry_version_id=entry[0], quote=entry[1]),),
        value=HumanQuestionValue(
            expected_understanding="A dated customer estimate and the payment delay reason.",
            why_it_matters="Finance needs to review the original missed promise.",
            why_ask_now="This is the existing current-cutoff obligation.",
        ),
    )
    linked = host.runtime.human_inquiries.existing_staff_question
    basis = (EvidenceId(current["input"]),)
    assert linked is not None and linked(principal, basis, proposed)
    independent = "Which accepted current cutoff export records the signed bank allocation?"
    assert not linked(
        principal,
        basis,
        proposed.model_copy(
            update={
                "question": independent,
                "condition": independent,
            }
        ),
    )
    assert not linked(
        principal,
        basis,
        proposed.model_copy(
            update={
                "recipient_object_id": host.policies[OUTSIDER].actor_object_id,
            }
        ),
    )
    assert not linked(principal, (EvidenceId(opening["input"]),), proposed)
    return {
        "question_id": question["question_id"],
        "evidence_id": current["input"],
        "state_entry_version_id": entry[0],
    }


def verify_restored_case(settled_run, setup, paid):
    old_opening = settled_run.checkpoints["opening_state"]
    old_paid = settled_run.checkpoints["paid"]
    for old, restored in ((old_opening, setup), (old_paid, paid)):
        assert old["state"]["invoice_id"] == restored["state"]["invoice_id"], restored
        assert old["state"]["input"] == restored["state"]["input"], restored
    assert old_opening["accepted"] == setup["accepted"], setup
    assert old_paid["finance"] == paid["finance"], paid
    assert old_paid["case"]["case_id"] == paid["case"]["case_id"], paid
    assert old_paid["case"]["status"] == paid["case"]["status"] == "verified", paid
    assert not old_paid["case"]["work_ids"] and not paid["case"]["work_ids"], paid


async def signed_roles(host):
    return (
        await host.session(OWNER, shaurya_workspace=True),
        await host.session(CEO, shaurya_workspace=True, company_ask_reader=True),
        await host.session(SALES, shaurya_workspace=True),
        await host.session(OUTSIDER, shaurya_workspace=True),
        await host.session(IMPORTER),
    )


async def signed_answer_only_ceo(host):
    answering = copy(host.runtime.answering)
    answering.ask_turn_interpreter = None
    return await host.session(
        CEO,
        shaurya_workspace=True,
        company_ask_reader=True,
        runtime=replace(host.runtime, answering=answering),
    )


async def journey(connect, directory, models, checkpoint, settled_run=None):
    clock = Clock()
    learning = FixtureLearning()
    settings = RuntimeSettingsService(
        directory / "settings.json", TENANT, lambda _: False, defaults=LEARNING_SETTINGS
    )
    replay = ReplayedAssimilation(settled_run) if settled_run else None
    prefix = FixtureAsk(replay) if replay else models
    host = mount(connect, directory, prefix, clock, learning, settings)
    set_ceo_source_access(host, connect, (AGING_SOURCE, BANK_SOURCE, NOTES_SOURCE))
    owner, ceo, sales, outsider, importer = await signed_roles(host)
    principal = host.principals[OWNER]
    original = await publish_finance(host, importer, OPENING_CUTOFF)
    original[NOTES] = await upload(
        host,
        importer,
        NOTES_SOURCE,
        NOTES,
        [
            {
                "account": DEALER,
                "bill": INVOICE,
                "currency": "NPR",
                "staff": SALES,
                "amount": "1550000",
                "due_at": FRIDAY_CUTOFF,
                "reported_at": "2026-12-07T17:05:00+05:45",
                "text": PROMISE,
            }
        ],
    )
    setup = {"accepted": original}
    checkpoint("accepted", setup)
    subscription = await activate(owner)
    cases = host.work.staff_cases
    cases.poll(principal)
    initial = await case_at(owner, subscription)
    assert (
        initial["status"] == "open" and initial["value"] == "1550000" and not initial["work_ids"]
    ), initial
    review_path = f"{CASES}/{subscription}/{initial['case_id']}/promise-review"
    note = {"logical_revision": 1, "row_number": 2}
    await outsider("POST", review_path, note, status=403)
    reviewed, _ = await owner("POST", review_path, note)
    assert (await owner("POST", review_path, note))[0] == reviewed
    cases.poll(principal)
    opening_state = process_observation(host, connect, prefix)
    assert not await inbox(sales)
    setup["signed_review"] = reviewed
    setup["state"] = opening_state
    checkpoint("opening_state", setup)
    await ceo("GET", "/api/evidence/" + opening_state["input"])
    opening = await ask_and_verify(
        ceo,
        outsider,
        "opening",
        ASK_OPEN,
        r"1550000|1\.55\s*(?:m|million)",
        r"friday|2026-12-11|11 december",
        r"sales|rita",
        r"promis|commit",
        models=prefix,
    )
    opening_text = "\n".join(item["content"] for item in opening["originals"].values())
    assert all(ref["evidence_id"] in opening_text for ref in original.values()), opening_text
    opening["accepted_originals"] = await original_artifacts(ceo, outsider, original)
    checkpoint("opening_ask", opening)

    clock.set("2026-12-11T17:10:00+05:45")
    paid = await publish_finance(host, importer, FRIDAY_CUTOFF, revision=1, paid=True)
    cases.poll(principal)
    paid_case = await case_at(owner, subscription)
    assert paid_case["case_id"] == initial["case_id"] and paid_case["status"] == "verified", (
        paid_case
    )
    assert not paid_case["work_ids"] and not await inbox(sales)
    paid_state = process_observation(host, connect, prefix)
    paid_answer = await ask_and_verify(
        owner,
        outsider,
        "paid",
        ASK_PAID,
        r"paid|settled",
        r"1760000|1\.76\s*(?:m|million)|\b0\b",
        models=prefix,
    )
    paid_answer["accepted_originals"] = await original_artifacts(owner, outsider, paid)
    paid_witness = {"finance": paid, "case": paid_case, "state": paid_state, "ask": paid_answer}
    checkpoint("paid", paid_witness)
    if settled_run:
        verify_restored_case(settled_run, setup, paid_witness)
        checkpoint(
            "restored_prior",
            {
                "original_qualification": str(settled_run.directory / "result.json"),
                "original_opening_answer": settled_run.checkpoints["opening_ask"]["answer"],
                "original_paid_answer": settled_run.checkpoints["paid"]["ask"]["answer"],
                "original_settled_usage": settled_run.usage,
                "earlier_native_actions_rebuilt": True,
                "original_assimilation_replayed_through_paid": replay.replayed.copy(),
            },
        )

    clock.set("2026-12-11T17:15:00+05:45")
    corrected = await publish_finance(
        host, importer, FRIDAY_CUTOFF, revision=2, bank=True, aging=False
    )
    cases.poll(principal)
    unpaid = await case_at(owner, subscription)
    assert unpaid["case_id"] == initial["case_id"] and unpaid["status"] == "open", unpaid
    assert unpaid["value"] == "1550000" and len(unpaid["work_ids"]) == 1, unpaid
    work_id, waiting = settle_work(host, unpaid, waiting=True)
    (question,) = await inbox(sales)
    assert DEALER in question["question"] and INVOICE in question["question"], question
    assert (
        question["case_id"] == initial["case_id"]
        and question["recipient"] == SALES
        and question["channel"] == "web"
    )
    assert not await inbox(outsider)
    cases.poll(principal)
    unpaid_state = process_observation(host, connect, prefix)
    if replay:
        assert replay.replayed == replay.ordinals, replay.replayed
    await ceo("GET", "/api/evidence/" + unpaid_state["input"], status=(403, 404))
    learning_link = verify_learning_question_link(
        host, connect, question, unpaid_state, opening_state
    )
    corrected_native = {
        "finance": corrected,
        "case": unpaid,
        "state": unpaid_state,
        "learning_question_link": learning_link,
        "question": question,
        "work_id": work_id,
    }
    if replay:
        corrected_native["settled_assimilation_contacts_replayed"] = replay.replayed.copy()
    checkpoint("corrected_native", corrected_native)
    if prefix is not models:
        host = mount(connect, directory, models, clock, learning, settings)
        owner, ceo, sales, outsider, importer = await signed_roles(host)
        cases = host.work.staff_cases
        assert (await case_at(owner, subscription))["collection_inquiry_work_id"] == work_id
        assert [row["question_id"] for row in await inbox(sales)] == [question["question_id"]]
    unpaid_answer = await ask_and_verify(
        owner,
        outsider,
        "unpaid",
        ASK_UNPAID,
        r"1550000|1\.55\s*(?:m|million)",
        r"unverified|unfulfilled|unpaid|missed|not (?:paid|verifi|confirm)|does not establish",
        r"17:00|5(?::00)?\s*p\.?m\.?",
        models=models,
    )
    cited = unpaid_answer["originals"]
    if not (
        original[NOTES]["evidence_id"] in cited
        or any(original[NOTES]["evidence_id"] in item["content"] for item in cited.values())
    ):
        unpaid_answer["semantic_issues"].append("The exact Sales promise original was absent.")
    if re.search(
        r"(?:17:15|5:15)(?:\s+(?:p\.?m\.?))?\s+cutoff",
        unpaid_answer["answer"].get("answer", ""),
        re.I,
    ):
        unpaid_answer["semantic_issues"].append("The answer substituted read time for the cutoff.")
    unpaid_answer["accepted_originals"] = await original_artifacts(owner, outsider, corrected)
    checkpoint(
        "corrected",
        {**corrected_native, "ask": unpaid_answer},
    )

    case_reply_path = f"{CASES}/{subscription}/{initial['case_id']}/reply-review"
    reply_path = INBOX + "/" + question["question_id"]
    await outsider("POST", reply_path, {"message_id": "wrong-role", "text": REPLY}, status=403)
    posted = {"message_id": "tamarind-first-status", "text": REPLY}
    prior, _ = await sales("POST", reply_path, posted)
    assert (await sales("POST", reply_path, posted))[0] == prior
    clock.set("2026-12-11T17:20:00+05:45")
    corrected_reply = {"message_id": "tamarind-corrected-status", "text": CORRECTION}
    correction, _ = await sales("POST", reply_path, corrected_reply)
    due = "2026-12-15T17:00:00+05:45"
    await owner(
        "POST",
        case_reply_path,
        {"question_id": question["question_id"], "message_id": posted["message_id"], "due_at": due},
        status=422,
    )
    review = {
        "question_id": question["question_id"],
        "message_id": corrected_reply["message_id"],
        "due_at": due,
    }
    accepted, _ = await owner("POST", case_reply_path, review)
    assert (await owner("POST", case_reply_path, review))[0] == accepted
    assert (await sales("POST", reply_path, corrected_reply))[0] == correction
    assert host.work.staff_question_intake.poll(principal, work_id)
    _, completed = settle_work(host, unpaid, waiting=False)
    assert any(
        result.tool.tool_id == "records.verify" and '"valid":true' in result.data_json
        for result in completed.results
    ), completed
    (report,) = [
        artifact
        for result in completed.results
        if result.tool.tool_id == "records.report"
        for artifact in json.loads(result.data_json)["artifacts"]
    ]
    report_preview = await original_artifacts(owner, ceo, {report["artifact_id"]: report})
    cases.poll(principal)
    assert [row["question_id"] for row in await inbox(sales)] == [question["question_id"]]
    checkpoint(
        "reply",
        {
            "first": prior,
            "correction": correction,
            "review": accepted,
            "waiting": waiting.status,
            "completed": completed.status,
            "finance_report": report_preview,
        },
    )

    clock.set("2026-12-12T17:10:00+05:45")
    latest = await publish_finance(host, importer, SATURDAY_CUTOFF, revision=2, bank=False)
    cases.poll(principal)
    unknown = await case_at(owner, subscription)
    assert unknown["status"] == "unknown" and unknown["work_ids"] == [work_id], unknown
    assert [row["question_id"] for row in await inbox(sales)] == [question["question_id"]]
    missing_state = process_observation(host, connect, models)
    await ceo("GET", "/api/evidence/" + missing_state["input"], status=(403, 404))
    checkpoint("missing_native", {"finance": latest, "case": unknown, "state": missing_state})
    answer_only = bool(settled_run and isinstance(models, LiveAsk))
    missing_reader = await signed_answer_only_ceo(host) if answer_only else ceo
    unknown_answer = await ask_and_verify(
        missing_reader,
        outsider,
        "unknown",
        ASK_UNKNOWN,
        r"unknown|cannot|unable|missing|insufficient|unverified",
        r"cutoff|current|latest",
        models=models,
        mode="quick_answer" if answer_only else "auto",
    )
    if not any(SATURDAY_CUTOFF in item["content"] for item in unknown_answer["originals"].values()):
        unknown_answer["semantic_issues"].append(
            "The answer lacked the exact missing cutoff source."
        )
    if settled_run and not answer_only:
        direct = await signed_answer_only_ceo(host)
        direct_answer = await ask_and_verify(
            direct,
            outsider,
            "unknown-direct",
            ASK_UNKNOWN,
            r"unknown|cannot|unable|missing|insufficient|unverified",
            r"cutoff|current|latest",
            mode="quick_answer",
        )
        assert not direct_answer["semantic_issues"], direct_answer
        checkpoint("missing_direct_native", direct_answer)
    checkpoint(
        "missing",
        {"finance": latest, "case": unknown, "state": missing_state, "ask": unknown_answer},
    )

    learned = host.runtime.learning_worker.run_once(
        principal,
        fallback_owner_object_id=host.policies[OWNER].capability_provider_object_id,
        max_passes=1,
        hold_on_failure=True,
    )
    checkpoint("learning", {"result": learned, "transport": learning.contacts, "physical_calls": 0})
    assert learned["status"] == "completed" and len(learning.contacts) >= 2, learned
    assert any(seed.get("investigation_ids") for seed in learned["seed_outcomes"]), learned
    cases.poll(principal)
    assert [row["question_id"] for row in await inbox(sales)] == [question["question_id"]]
    bad_answers = {
        label: receipt["semantic_issues"]
        for label, receipt in (
            ("opening", opening),
            ("paid", paid_answer),
            ("corrected", unpaid_answer),
            ("unknown", unknown_answer),
        )
        if receipt["semantic_issues"]
    }
    assert not bad_answers, bad_answers
    return dict.fromkeys(CHECKS, True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--pg-socket", type=Path, default=Path("/tmp"))
    parser.add_argument("--native-proof", type=Path)
    parser.add_argument("--allowance", choices=(LIVE_ALLOWANCE,))
    parser.add_argument("--resume-from", type=Path)
    args = parser.parse_args()
    if not args.pg_socket.is_absolute() or "," in str(args.pg_socket):
        parser.error("The qualification requires one absolute PostgreSQL Unix socket directory.")
    if bool(args.native_proof) != bool(args.allowance):
        parser.error(
            "Live dispatch requires a passing native proof and the explicit Tamarind allowance."
        )
    os.umask(0o077)
    args.output = args.output.resolve()
    cli = executable()
    settled_run = SettledRun(args.resume_from, LIVE_ALLOWANCE) if args.resume_from else None

    def fingerprint():
        return scope(
            cli,
            args.pg_socket,
            {
                "questions": list(ASK_QUESTIONS),
                "original_sales_text": PROMISE,
                "opening_cutoff": OPENING_CUTOFF,
                "settlement_cutoff": FRIDAY_CUTOFF,
                "missing_cutoff": SATURDAY_CUTOFF,
                "runtime_settings": LEARNING_SETTINGS.model_dump(mode="json"),
                "roles": [OWNER, CEO, SALES, OUTSIDER],
                "restored_usage": settled_run.files if settled_run else None,
                "live_missing_entry": "answer-only" if settled_run else "ordinary-auto",
            },
        )

    start = fingerprint()
    proof = (
        DispatchProof(args.native_proof, fingerprint, CHECKS, required_checkpoints=CHECKPOINTS)
        if args.native_proof
        else None
    )
    claim = settled_run.claim if settled_run else allowance_claim(LIVE_ALLOWANCE)
    if proof and claim.exists():
        parser.error("The Tamarind live allowance on this receipt has already been reserved.")
    if not proof:
        sys.addaudithook(_deny_remote)
    args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
    evidence = {"checks": {}, "checkpoints": {}}
    evidence_path = args.output / "evidence.json"

    def checkpoint(name, value):
        evidence["checkpoints"][name] = value
        write_json(evidence_path, evidence)
        print(f"Verified Tamarind checkpoint {name}", flush=True)

    models = (
        LiveAsk(
            cli,
            args.output,
            proof,
            (ASK_UNPAID, ASK_UNKNOWN) if settled_run else ASK_QUESTIONS,
            args.allowance,
            settled_run=settled_run,
        )
        if proof
        else FixtureAsk()
    )
    usage = {"physical_calls": 0}
    status = "failed"
    failure = None
    allowed_processes = (
        nullcontext()
        if proof
        else patch.object(subprocess, "Popen", _provider_free_popen(subprocess.Popen))
    )
    database = {}
    try:
        with (
            allowed_processes,
            isolated_database(args.pg_socket, preserve_failure=proof is not None) as url,
            ConnectionPool(url, min_size=2, max_size=8, reset=reset_pool_connection) as pool,
        ):
            with pool.connection() as connection:
                name, oid = connection.execute(
                    "SELECT datname, oid FROM pg_database WHERE datname=current_database()"
                ).fetchone()
            database = {"name": name, "oid": oid}
            evidence["checks"] = asyncio.run(
                journey(
                    pool.connection, args.output / "installation", models, checkpoint, settled_run
                )
            )
        assert start == fingerprint(), (
            "The qualification source or configuration changed during the run"
        )
        if proof:
            usage = models.calls.budget.snapshot()
            assert usage["unknown_input_calls"] == usage["in_flight_calls"] == 0, usage
            assert usage["reported_input_calls"] == usage["physical_calls"], usage
            assert models.called["interpretation"] == len(ASK_QUESTIONS), models.called
            assert models.called["answering"] >= 2 and models.called["assimilation"] >= 3, (
                models.called
            )
        status = "passed"
    except Exception as error:
        failure = {"type": type(error).__name__, "message": str(error)[:1500]}
        raise
    finally:
        if proof:
            usage = models.calls.budget.snapshot() | {"contacts_by_stage": dict(models.called)}
            models.calls.close()
        else:
            evidence["model_boundaries"] = models.questions
        write_json(evidence_path, evidence)
        write_json(
            args.output / "result.json",
            {
                "kind": KIND,
                "status": status,
                "scope": start,
                "evidence_sha256": sha(evidence_path),
                "physical_calls": usage["physical_calls"],
                "usage": usage,
                "learning_transport": "scripted_native",
                "learning_model_contacts": 0,
                "model_ledger": str(models.calls.directory) if proof else None,
                "prior_physical_calls": settled_run.usage["physical_calls"] if settled_run else 0,
                "database": database,
                "free_bytes_after_run": shutil.disk_usage(args.pg_socket).free,
                "failure": failure,
            },
        )
    if proof is None:
        DispatchProof(
            args.output / "result.json", fingerprint, CHECKS, required_checkpoints=CHECKPOINTS
        )


if __name__ == "__main__":
    main()
