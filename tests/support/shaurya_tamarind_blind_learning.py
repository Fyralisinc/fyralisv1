"""Rehearse one ordinary Tamarind Learning and signed human-reply cycle."""

import argparse
import asyncio
import hashlib
import json
import os
import subprocess
import sys
import time
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode

from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.runtime_settings import RuntimeSettingsService
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.app.staff_collections_evidence import staff_collection_reference
from fyralis.connectors import normalize_document
from fyralis.evidence import (
    DocumentBlock,
    DocumentBlockKind,
    DocumentEntitlement,
    DocumentOccurrence,
    EntitlementCapability,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import AccessLabel, EvidenceId, SourceInstanceId
from fyralis.objects import (
    AddAliasRequest,
    AddSourceReferenceRequest,
    BindEvidenceRequest,
    Mention,
    NativeIdentityClaim,
    ObjectKind,
    admit_native_identity,
)
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.learning_wire import decode_learning_effect
from fyralis.semantic_loop import (
    CapabilityHumanQuestion,
    LearningDiscoveryOutput,
    LearningProposal,
    LearningSeedProposal,
    RunMode,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryEpistemicForm,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.learning_assessment import LearningObservation
from fyralis.tools import PostgresToolAuthority
from fyralis_evaluation.learning_meaning_fixture import fixture_output
from scripts.serve_company_preview import NoModel
from scripts.serve_shaurya_demo import isolated_database
from tests.capabilities.test_inquiry_loop import AnswerIntake
from tests.conftest import _provider_free_popen
from tests.support.jagadamba_photo_rehearsal import _deny_remote
from tests.support.semantic_loop_native_learning_effect import native_effect
from tests.support.shaurya_tamarind_models import sha, write_json
from tests.support.shaurya_tamarind_qualification import (
    AGING_SOURCE,
    BANK_SOURCE,
    CASES,
    CEO,
    DEALER,
    FRIDAY_CUTOFF,
    IMPORTER,
    INVOICE,
    LEARNING_SETTINGS,
    NOTES,
    NOTES_SOURCE,
    OPENING_CUTOFF,
    OUTSIDER,
    OWNER,
    PROMISE,
    SALES,
    SATURDAY_CUTOFF,
    Clock,
    FixtureAsk,
    activate,
    case_at,
    inbox,
    mount,
    process_observation,
    publish_finance,
    upload,
)
from tests.support.staff_workflow_host import PREVIEW, TENANT

HUMAN_QUESTIONS = "/api/human-questions"
ROLE_MENTIONS = {OWNER: "Kiran Joshi (Finance)", SALES: "Rita Shah (Sales)"}
SOURCES = (AGING_SOURCE, BANK_SOURCE, NOTES_SOURCE)
JOURNAL = SourceInstanceId("synthetic:credit-control-journal:v1")
INVOICE_NAME = "Invoice T-940 for Tamarind in NPR"
ORIGINAL_LOG = (
    "7 December 2026, 17:05 Kathmandu. "
    "Kiran Joshi (Finance) maintains this team's bank allocations and records the daily file "
    "receipts. "
    "Rita Shah (Sales) owns the Tamarind account and logs contacts with its accounts office. "
    "Finance close: bank export received 16:53, aging export 16:57. "
    "Rita recorded the dealer's NPR 1,550,000 transfer promise for Friday 11 December, 17:00.",
    "11 December 2026, 17:05 Kathmandu. Kiran Joshi (Finance), daily close log. "
    "Latest aging export in the register: 11 December 16:57. "
    "Latest bank allocation export in the register: 7 December 16:53.",
    "12 December 2026, 17:06 Kathmandu. Kiran Joshi (Finance), daily close log. "
    "Latest aging export in the register: 12 December 16:58. "
    "Latest bank allocation export in the register: 7 December 16:53. "
    "Most recent Tamarind contact in the shared register: Rita Shah (Sales), 7 December 17:05.",
)
CHECKS = frozenset(
    {
        "ordinary_sources",
        "ordinary_learning",
        "signed_reply",
        "reconsidered",
        "ceo_original",
        "ceo_provenance",
        "ceo_after",
        "finance_unchanged",
        "no_duplicate",
        "cold",
    }
)
NATIVE_CHECKS = CHECKS | {"finance_reply", "v2_draft_replay"}
CHECKPOINTS = (
    "sources",
    "baseline",
    "learning",
    "before",
    "question",
    "reply",
    "review",
    "after",
    "cold",
    "evaluation",
)

# Held out from the model. The two employees can establish different facts.
BUSINESS_CRITERION = {
    OWNER: "Finance can explain the missing bank file or verify ledger posting evidence.",
    SALES: "The documented Sales rep can report dealer contact, promise or revised timing.",
}


class ControlledAssimilation(FixtureAsk):
    """Copy accepted observations verbatim, preserving their issued roster bindings."""

    def deliberate(self, request):
        if request.mode != RunMode.ASSIMILATE:
            return super().deliberate(request)
        trigger = request.context.trigger.evidence_handles
        (source,) = (e for e in request.context.visible_evidence if e.handle in trigger)
        assert DEALER in source.content and INVOICE in source.content
        directory = {item.handle: item.canonical_name for item in request.context.objects}
        (invoice,) = (
            handle for handle in source.bound_object_handles if INVOICE in directory.get(handle, "")
        )
        return SemanticTurnResponse(
            calls=(
                UpdateObjectStateCall(
                    object=invoice,
                    add=(
                        StateEntryAdd(
                            dimension=f"What does this Tamarind T-940 report {source.handle} say?",
                            statement=source.content,
                            epistemic_form=StateEntryEpistemicForm.ATTRIBUTED_REPORT,
                            basis_evidence_handles=(source.handle,),
                        ),
                    ),
                ),
            )
        )


class MechanicalLearning:
    """Authored replies for the zero-contact gate. The live runner uses a separate model."""

    def __init__(self, recipient=SALES):
        self.recipient = recipient

    def run_learning_pass_with_tools(self, request, select, prepare, **options):
        inquiry = next(iter(request.resumable_investigations), None)
        question, initial_need = (
            (
                "What current update has Tamarind T-940's dealer given its Sales rep after Friday?",
                "A dated firsthand update from the Sales rep about the dealer's transfer.",
            )
            if self.recipient == SALES
            else (
                "Can Finance verify a newer bank posting or explain the export for Tamarind T-940?",
                "A dated bank-export update from the Finance custodian.",
            )
        )
        ids = select(
            LearningDiscoveryOutput(
                seeds=(
                    LearningSeedProposal(
                        ordinal=1,
                        hypothesis=inquiry.question if inquiry else question,
                        why_useful="A staff update may explain why payment remains unverified.",
                        focus_object_ids=inquiry.focus_object_ids
                        if inquiry
                        else tuple(sorted({e.object_id for e in request.frontier_entries})),
                        source_entry_version_ids=tuple(
                            sorted(e.entry_version_id for e in request.frontier_entries)
                        ),
                        resume_investigation_id=inquiry.investigation_id if inquiry else None,
                    ),
                )
            )
        )
        (identifier,) = ids
        tool = prepare(identifier)
        context = tool.current()
        references = tuple(e for history in context.trajectories for e in history.entries)
        target = request.human_need
        if target is None or target.answer_evidence_id is None:
            recipient = next(
                p
                for p in context.question_recipients
                if p.object_name == "Employee " + self.recipient
            )
            observed = next(
                e for e in references if e.entry_version_id in recipient.state_entry_version_ids
            )
            need = initial_need
            reason = (
                "The Friday report is historical and current posting verification is still unknown."
            )
            proposed = CapabilityHumanQuestion(
                question=question,
                condition=need,
                recipient_object_id=recipient.object_id,
                routing_reason="The current source documents this staff member's responsibility.",
                routing_observations=(
                    LearningObservation(
                        entry_version_id=observed.entry_version_id,
                        quote=observed.statement,
                    ),
                ),
                value={
                    "expected_understanding": initial_need,
                    "why_it_matters": "A later expectation can explain a shift in timing.",
                    "why_ask_now": "The latest accepted records contain no later contact.",
                },
            )
        else:
            raw = next(
                e.content
                for page in context.source_read_pages
                for e in page.context.evidence
                if e.source_locator.startswith("fyralis://inquiry-answers/")
            )
            need = "Wait for the next accepted matched Finance cutoff to check any actual posting."
            reason = "The employee reports the following. " + raw + " This is an attributed report."
            proposed = None
        output = fixture_output(
            context,
            decision="investigation",
            grounding_trajectory_ids=tuple(t.trajectory_id for t in context.trajectories),
            basis_entry_version_ids=tuple(sorted({entry.entry_version_id for entry in references})),
            proposal=LearningProposal(text=question, resolution_test=need),
            reason=reason,
        )
        tool.explain(reason)
        context = tool.current()
        effect = native_effect(output, context)
        if proposed is not None:
            effect["human_question"] = proposed.model_dump(mode="json")
        decoded, issues = decode_learning_effect({"result": effect}, context)
        assert decoded is not None and not issues, issues
        tool.submit(decoded)


class CapturedFinanceLearning(MechanicalLearning):
    """Replay two unchanged v2 answers through the current production provider."""

    supports_learning_delivery_pages = True

    def __init__(self):
        super().__init__(OWNER)
        fixture = Path(__file__).resolve().parents[1] / "fixtures/tamarind_learning_v2"
        self.responses = {}
        self.receipts = {}
        for phase, digest in (
            ("discovery", "ef13cb220b5867028220ed1d11da7fe0374276d5c2fa66f89458c3519c9f656c"),
            ("settlement", "39d6440bbb9e30ed365e580a22a50b9e67ac207f1687c4fb0cd91291cfb84079"),
        ):
            path = fixture / f"{phase}.json"
            assert sha(path) == digest, path
            self.responses[phase] = json.loads(path.read_bytes())["text"]
            self.receipts[phase] = digest
        settlement = json.loads(json.loads(self.responses["settlement"])["payload_json"])
        self.question = settlement["human_question"]["question"]
        self.replayed = []
        self.provider = CodexCliProvider(
            CodexCliConfig(),
            runner=self.replay_response,
            tool_runner=self.replay_response,
        )

    def replay_response(self, command, prompt, _workspace, _timeout, *_args, **_kwargs):
        schema = Path(command[command.index("--output-schema") + 1]).name
        if schema == "learning-host-discovery-response.schema.json":
            phase = "discovery"
            assert not self.replayed, "Captured discovery may only be replayed once"
        else:
            assert schema == "learning-host-settlement-response.schema.json", schema
            phase = "settlement"
            assert self.replayed == ["discovery"], f"Unexpected stage order: {self.replayed}"
            issued = json.loads(prompt.split("HOST LEARNING INPUT\n", 1)[1])
            assert any(
                person["object_id"] == "O2" and person["object_name"] == "Employee " + OWNER
                for person in issued["question_recipients"]
            ), issued["question_recipients"]
        Path(command[command.index("--output-last-message") + 1]).write_text(self.responses[phase])
        self.replayed.append(phase)
        return subprocess.CompletedProcess(command, 0, "", "")

    def run_learning_pass_with_tools(self, request, select, prepare, **options):
        if request.human_need is not None and request.human_need.answer_evidence_id is not None:
            return super().run_learning_pass_with_tools(request, select, prepare, **options)
        return self.provider.run_learning_pass_with_tools(request, select, prepare, **options)


def configure_roster(host, connect):
    """Grant the shared source scope to the named synthetic roles only."""
    owner = host.principals[OWNER]
    manager = host.principals[IMPORTER]
    authority = PostgresToolAuthority(
        connect,
        can_manage=lambda actor, tenant: actor == manager and tenant == manager.tenant_id,
        publication_fence=host.work.authority.publication_fence,
    )
    grant = authority.grant(owner, PREVIEW)
    assert grant is not None
    ceo = host.principals[CEO]
    authority.put_grant(
        manager,
        grant.model_copy(
            update={
                "grant_id": "tamarind-blind-ceo-original-preview",
                "principal_id": ceo.principal_id,
                "resource_ids": frozenset(SOURCES),
            }
        ),
        expected=authority.grant(ceo, PREVIEW),
    )
    for role, alias in ROLE_MENTIONS.items():
        host.runtime.objects.add_alias(
            AddAliasRequest(
                tenant_id=owner.tenant_id,
                object_id=host.policies[role].actor_object_id,
                alias=alias,
            ),
            f"tamarind-approved-role:{role}",
        )


def publish_original(host, index):
    """Admit an original document from the reviewed credit-control journal."""
    owner = host.principals[OWNER]
    runtime = host.runtime
    text = f"{INVOICE_NAME}. {ORIGINAL_LOG[index]}"
    key = f"tamarind-credit-close-{index + 1}"
    now = host.work.clock.now()
    locator = f"fyralis://credit-control-journal/{key}"
    runtime.evidence.register_source(
        SourceDescriptor(
            tenant_id=owner.tenant_id,
            source_instance_id=JOURNAL,
            descriptor_version=1,
            source_type="credit_control_journal",
            semantic_role="Dated credit-control operating record",
            authority_notes="This source records operating reports and receipt timestamps.",
            freshness_notes="Each report has its own date and source locator.",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    normalized = normalize_document(
        DocumentOccurrence(
            tenant_id=owner.tenant_id,
            source_instance_id=JOURNAL,
            document_key=key,
            revision_key="v1",
            revision_order=1,
            title=f"Credit-control journal {index + 1}",
            source_locator=locator,
            source_updated_at=now,
            mime_type="text/plain",
            access=AccessLabel(tenant_id=owner.tenant_id, required_compartments=owner.compartments),
            entitlement=DocumentEntitlement(
                capability=EntitlementCapability.COARSE_ORGANIZATION,
                tenant_visible=True,
                observed_at=now,
            ),
            raw_content_digest=hashlib.sha256(text.encode()).hexdigest(),
            attributes=(("native_signal_type", "local_repository.record.content"),),
            blocks=(
                DocumentBlock(
                    kind=DocumentBlockKind.PARAGRAPH,
                    text=text,
                    native_block_id="credit-control-original",
                    source_locator=locator,
                ),
            ),
        )
    )
    accepted = runtime.evidence.append_document_revision(normalized, key)
    (source,) = accepted.inserted_evidence
    work_reference = staff_collection_reference(DEALER, INVOICE)
    journal_reference = work_reference.model_copy(update={"source_instance_id": JOURNAL})
    invoice = admit_native_identity(
        runtime.objects,
        source,
        owner,
        NativeIdentityClaim(
            kind=ObjectKind.DOCUMENT,
            canonical_name=INVOICE_NAME,
            source_reference=journal_reference,
        ),
        key + ":invoice",
        source_proof=normalized,
    ).object
    if index == 0:
        runtime.objects.add_source_reference(
            AddSourceReferenceRequest(
                tenant_id=owner.tenant_id,
                object_id=invoice.object_id,
                source_reference=work_reference,
            ),
            key + ":reviewed-exact-work-reference",
        )

    identities = [(INVOICE_NAME, invoice.object_id, journal_reference)]
    identities.extend(
        (name, host.policies[role].actor_object_id, None) for role, name in ROLE_MENTIONS.items()
    )
    for name, object_id, reference in identities:
        start = source.candidate.content.find(name)
        if start < 0:
            continue
        binding = runtime.objects.bind(
            BindEvidenceRequest(
                tenant_id=owner.tenant_id,
                principal=owner,
                evidence_id=source.evidence_id,
                mention=Mention(text=name, start=start, end=start + len(name)),
                resolver_version="tamarind-reviewed-role-directory-v1",
                source_reference=reference,
            ),
            f"{key}:binding:{object_id}",
        ).binding
        assert binding is not None and binding.object_ids == (object_id,)
    manifest = runtime.evidence.document_manifest(owner.tenant_id, JOURNAL, key, owner)
    return manifest, source


HELD_OUT_REPORTS = {
    OWNER: (
        "Shaurya Cement (synthetic Tamarind trial): I checked Tamarind T-940 against the "
        "accepted bank export. The latest matching file has not arrived. Finance opened "
        "feed ticket BANK-883 for Sunday's delivery; I cannot verify a newer posting.",
        "BANK-883",
    ),
    SALES: (
        "Shaurya Cement (synthetic Tamarind trial): Tamarind's accounts clerk told me on "
        "Saturday that its approving signatory is away. The dealer expects to review its "
        "transfer on Monday. I haven't seen payment proof for T-940.",
        "signatory",
    ),
}


async def reviewed_question(path, deadline, deliveries):
    """Review the exact saved question in this running trial without rediscovery."""
    end = min(time.monotonic() + 300, deadline - 180)
    print(f"Awaiting independent review at {path}", flush=True)
    while not path.is_file() and time.monotonic() < end:
        await asyncio.sleep(0.25)
    if not path.is_file():
        raise RuntimeError("No independent verdict received for the persisted issued questions")
    decision = json.loads(path.read_text())
    if not isinstance(decision.get("reason"), str) or not decision["reason"].strip():
        raise ValueError("Review requires a business reason")
    if decision.get("decision") != "accept":
        raise ValueError("Independent review rejected the saved question: " + decision["reason"])
    matches = [
        (role, card)
        for role, card in deliveries
        if card["question_id"] == decision.get("question_id")
    ]
    if len(matches) != 1 or matches[0][0] not in HELD_OUT_REPORTS:
        raise PermissionError(
            "Review must choose an issued question for its actual eligible recipient"
        )
    issued = {card["question_id"] for _, card in deliveries}
    if len(issued) > 1:
        assessments = decision.get("assessments", {})
        if set(assessments) != issued or any(
            not isinstance(item, str) or not item.strip() for item in assessments.values()
        ):
            raise ValueError("Review every issued question and identify any duplicate contact")
    return (*matches[0], decision)


async def journey(
    connect, directory, learning_model, intake_model, checkpoint, *, review_path=None
):
    clock = Clock()
    settings = RuntimeSettingsService(
        directory / "settings.json",
        TENANT,
        lambda _: False,
        defaults=LEARNING_SETTINGS,
    )
    model = ControlledAssimilation()
    host = mount(connect, directory, model, clock, learning_model, settings, human_learning=True)
    configure_roster(host, connect)
    finance, sales, ceo, receiving, importer = [
        await host.session(role, shaurya_workspace=True)
        for role in (OWNER, SALES, CEO, OUTSIDER, IMPORTER)
    ]
    principal = host.principals[OWNER]
    company = host.policies[OWNER].capability_provider_object_id
    cases = host.work.staff_cases
    finance_sources = await publish_finance(host, importer, OPENING_CUTOFF)
    finance_sources[NOTES] = await upload(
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
    first_manifest, first_source = publish_original(host, 0)
    subscription = await activate(finance)
    cases.poll(principal)
    first = await case_at(finance, subscription)
    assert first["value"] == "1550000" and not first["work_ids"], first
    await finance(
        "POST",
        f"{CASES}/{subscription}/{first['case_id']}/promise-review",
        {
            "logical_revision": 1,
            "row_number": 2,
        },
    )
    observations = []
    for index, (revision, cutoff, moment) in enumerate(
        (
            (None, OPENING_CUTOFF, "2026-12-07T17:10:00+05:45"),
            (1, FRIDAY_CUTOFF, "2026-12-11T17:10:00+05:45"),
            (2, SATURDAY_CUTOFF, "2026-12-12T17:10:00+05:45"),
        )
    ):
        clock.set(moment)
        if revision is not None:
            await publish_finance(host, importer, cutoff, revision=revision, bank=False)
        cases.poll(principal)
        manifest, source = (
            (first_manifest, first_source) if index == 0 else publish_original(host, index)
        )
        observed = process_observation(host, connect, model, manifest=manifest)
        original_path = f"/api/evidence/{source.evidence_id}"
        visible, _ = await ceo("GET", original_path)
        permitted, _ = await sales("GET", original_path)
        await receiving("GET", original_path, status=(403, 404))
        assert visible["content"] == permitted["content"] == source.candidate.content
        observations.append({**observed, "exact_original": visible})
    unchanged = await case_at(finance, subscription)
    assert unchanged["status"] == "unknown" and not unchanged["work_ids"], unchanged
    named = cases.collection_evidence.current(principal, DEALER, INVOICE)
    (named_section,) = named.sections
    named_path = f"/api/evidence/{named_section.evidence_id}"
    await ceo("GET", named_path)
    await sales("GET", named_path, status=(403, 404))
    await receiving("GET", named_path, status=(403, 404))
    participants = {OWNER: finance, SALES: sales, CEO: ceo, OUTSIDER: receiving}
    location = "/api/understanding?" + urlencode(
        {"owner_object_id": company, "subject_object_id": observations[-1]["invoice_id"]}
    )

    async def signed_inboxes():
        return {
            role: {
                "work": await inbox(session),
                "human_questions": (await session("GET", HUMAN_QUESTIONS))[0]["items"],
            }
            for role, session in participants.items()
        }

    async def cold_read(original_path=None):
        cold = mount(connect, directory, NoModel(), clock, NoModel(), settings, human_learning=True)
        fresh_ceo = await cold.session(CEO, shaurya_workspace=True)
        persisted, _ = await fresh_ceo("GET", location)
        result = {"understanding": persisted, "read_path": location}
        if original_path is not None:
            original, _ = await fresh_ceo("GET", original_path, status=(200, 403, 404))
            result["original"] = original
        checkpoint("cold", result)
        return result

    checkpoint(
        "sources",
        {
            "opening_originals": finance_sources,
            "observations": observations,
            "before_case": unchanged,
            "roster": ROLE_MENTIONS,
            "named_work_original": named_path,
        },
    )
    baseline, _ = await ceo("GET", location)
    baseline_inboxes = await signed_inboxes()
    checkpoint(
        "baseline",
        {
            "read_path": location,
            "understanding": baseline,
            "inboxes": baseline_inboxes,
        },
    )
    assert not baseline["inquiries"] and not baseline.get("inquiry_sources"), baseline
    assert not any(items for role in baseline_inboxes.values() for items in role.values())

    worker = host.runtime.learning_worker
    assert worker is not None and worker.batches_per_learning == len(observations)
    outcome = worker.run_once(
        principal, fallback_owner_object_id=company, max_passes=1, hold_on_failure=True
    )
    seeds = {item["seed_id"] for item in outcome.get("seed_outcomes", ())}
    run_ids = [item["learning_run_id"] for item in outcome.get("passes", ())]
    with connect() as connection:
        attempts = connection.execute(
            "SELECT semantic_run_id, status, response_json FROM semantic_runs.attempts "
            "WHERE tenant_id=%s AND semantic_run_id IN ("
            " SELECT seed_id FROM semantic_runs.learning_seeds"
            " WHERE tenant_id=%s AND learning_run_id=ANY(%s)) "
            "ORDER BY semantic_run_id, attempt_number",
            (str(principal.tenant_id), str(principal.tenant_id), run_ids),
        ).fetchall()
    authored = [
        (identifier, output) for identifier, status, output in attempts if status == "completed"
    ]
    checkpoint("learning", {"receipt": outcome, "authored": authored, "attempts": attempts})
    before, _ = await ceo("GET", location)
    await receiving("GET", location, status=403)
    checkpoint("before", {"read_path": location, "understanding": before})
    after_discovery = await signed_inboxes()
    deliveries = [
        (role, card) for role, items in after_discovery.items() for card in items["human_questions"]
    ]
    access = {}
    for question_id in sorted(seeds):
        access[question_id] = {}
        for person in (OWNER, SALES):
            try:
                host.runtime.human_inquiries.card(host.principals[person], question_id)
                access[question_id][person] = "readable"
            except (PermissionError, ValueError) as error:
                access[question_id][person] = str(error)
    checkpoint("question", {"deliveries": deliveries, "access": access, "inboxes": after_discovery})
    no_work = not any(items["work"] for items in after_discovery.values())
    if not no_work or outcome["status"] != "completed" or not deliveries:
        persisted = await cold_read()
        assert no_work, "Staff Work independently contacted an employee"
        assert outcome["status"] == "completed", outcome
        if not deliveries:
            checks = dict.fromkeys(CHECKS, False)
            checks.update(
                ordinary_sources=True,
                ordinary_learning=True,
                cold=persisted["understanding"] == before,
            )
            checkpoint(
                "evaluation",
                {
                    "checks": checks,
                    "inquiry_created": bool(before["inquiries"]),
                    "stop_reason": "Learning completed without a signed employee delivery.",
                },
            )
            return checks
    if review_path:
        try:
            role, question, decision = await reviewed_question(
                review_path, learning_model.deadline, deliveries
            )
        except (PermissionError, RuntimeError, ValueError):
            await cold_read()
            raise
        checkpoint("independent_review", decision)
    else:
        (delivery,) = deliveries
        role, question = delivery
        assert role == learning_model.recipient and INVOICE in question["question"], (
            delivery
        )
    qid, inquiry_id = question["question_id"], question["investigation_id"]
    assert qid in seeds, question
    assert question["human_question"]["recipient_object_id"] == host.policies[role].actor_object_id
    text, novel_fact = HELD_OUT_REPORTS[role]
    assert novel_fact not in json.dumps(before), before
    (prior,) = (item for item in before["inquiries"] if item["investigation_id"] == inquiry_id)
    path = f"{HUMAN_QUESTIONS}/{qid}/replies"
    payload = {"command_id": "tamarind-reply-to-issued-question", "response_text": text}
    await participants[SALES if role == OWNER else OWNER]("POST", path, payload, status=403)
    answered, _ = await participants[role]("POST", path, payload)
    repeated, _ = await participants[role]("POST", path, payload)
    assert repeated["replayed"] and repeated["evidence_id"] == answered["evidence_id"]
    assert answered["investigation_id"] == inquiry_id
    pending, _ = await participants[role](
        "GET", f"/api/human-reports/{answered['evidence_id']}/status"
    )
    assert pending["status"] == "pending", pending
    checkpoint(
        "reply", {"signed_receipt": answered, "text": text, "replayed": repeated["replayed"]}
    )
    evidence_id = EvidenceId(answered["evidence_id"])
    intake = intake_model or AnswerIntake()
    intake.company_name = host.policies[OWNER].company_name
    intake.no_state_change = True
    shared = SharedIdentityBatchRunner(host.runtime, intake, host.runtime.config)
    processed = None
    try:
        processed = host.runtime.human_inquiries.process_answer(
            principal, evidence_id, runner=shared
        )
    except Exception as error:
        checkpoint("review", {"error": type(error).__name__, "description": str(error)})
    else:
        checkpoint("review", processed.model_dump(mode="json"))

    after, _ = await ceo("GET", location)
    revised = next(
        (item for item in after["inquiries"] if item["investigation_id"] == inquiry_id), None
    )
    original_path = f"/api/evidence/{evidence_id}"
    original, _ = await ceo("GET", original_path, status=(200, 403, 404))
    await receiving("GET", original_path, status=(403, 404))
    finance_after = await case_at(finance, subscription)
    after_inboxes = await signed_inboxes()
    checkpoint(
        "after",
        {
            "understanding": after,
            "original_path": original_path,
            "original": original,
            "finance_case": finance_after,
            "inboxes": after_inboxes,
        },
    )
    persisted = await cold_read(original_path)
    attached = after.get("inquiry_sources", {}).get(inquiry_id, ())
    checks = {
        "ordinary_sources": True,
        "ordinary_learning": True,
        "signed_reply": True,
        "reconsidered": processed is not None
        and processed.result.status == "completed"
        and processed.investigation_id == inquiry_id,
        "ceo_original": original.get("content") == text
        and original.get("evidence_id") == evidence_id
        and original.get("source_locator", "").startswith("fyralis://inquiry-answers/"),
        "ceo_provenance": any(source["evidence_id"] == evidence_id for source in attached)
        and not before.get("inquiry_sources", {}).get(inquiry_id),
        "ceo_after": revised is not None
        and revised != prior
        and novel_fact.casefold() in json.dumps(revised).casefold(),
        "finance_unchanged": finance_after == unchanged,
        "no_duplicate": all(
            not items["work"]
            and all(
                card["question"].casefold() != question["question"].casefold()
                for card in items["human_questions"]
            )
            for items in after_inboxes.values()
        ),
        "cold": persisted["understanding"] == after and persisted["original"] == original,
    }
    checkpoint(
        "evaluation",
        {
            "checks": checks,
            "recipient": role,
            "finance_custodian_contacted": role == OWNER,
            "signed_report_id": str(evidence_id),
            "inquiry_id": inquiry_id,
            "inquiry_changed": revised is not None and revised != prior,
            "opening_finance_original_ids": sorted(
                ref["evidence_id"]
                for ref in finance_sources.values()
                if ref["resource_id"] in {AGING_SOURCE, BANK_SOURCE}
            ),
        },
    )
    return checks


def main():
    from tests.support.shaurya_tamarind_learning_live import (
        ALLOWANCE,
        KIND,
        LiveLearning,
        learning_scope,
    )
    from tests.support.shaurya_tamarind_models import DispatchProof

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--pg-socket", type=Path, default=Path("/tmp"))
    parser.add_argument("--native-proof", type=Path)
    parser.add_argument("--audit-proof", type=Path)
    parser.add_argument("--allowance", choices=(ALLOWANCE,))
    args = parser.parse_args()
    live = bool(args.allowance)
    if live != bool(args.native_proof) or live != bool(args.audit_proof):
        parser.error(
            "Live Learning requires the exact native proof, full audit and explicit allowance."
        )
    if not args.pg_socket.is_absolute() or "," in str(args.pg_socket):
        parser.error("Specify one local PostgreSQL Unix socket directory.")
    configuration = {
        "lease": "one Tamarind background pass and one native inquiry reconsideration",
        "settings": LEARNING_SETTINGS.model_dump(mode="json"),
        "finance_scope": list(SOURCES),
        "criterion": BUSINESS_CRITERION,
        "transport": "same native production Learning entry point",
    }

    def fingerprint():
        return learning_scope(args.pg_socket, configuration)

    os.umask(0o077)
    args.output = args.output.resolve()
    args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
    start = fingerprint()
    evidence_path = args.output / "evidence.json"
    evidence = {"checkpoints": {}, "checks": {}}

    def run_case(output, trial_model, receipt):
        path = output / "evidence.json"

        def checkpoint(name, data):
            receipt["checkpoints"][name] = data
            write_json(path, receipt)

        with (
            isolated_database(args.pg_socket, preserve_failure=live, preserve_success=live) as url,
            ConnectionPool(url, min_size=2, max_size=8, reset=reset_pool_connection) as pool,
        ):
            with pool.connection() as connection:
                name, oid = connection.execute(
                    "SELECT datname, oid FROM pg_database WHERE datname=current_database()"
                ).fetchone()
            receipt["database"] = {
                "name": name,
                "oid": oid,
                "socket": str(args.pg_socket.resolve()),
                "installation": str(output / "installation"),
                "retained": live,
            }
            write_json(path, receipt)
            receipt["checks"] = asyncio.run(
                journey(
                    pool.connection,
                    output / "installation",
                    trial_model,
                    None,
                    checkpoint,
                    review_path=(output / "human-review.json") if live else None,
                )
            )
            write_json(path, receipt)

    model = None
    status, usage = "failed", {"physical_calls": 0}
    if not live:
        sys.addaudithook(_deny_remote)
    processes = (
        nullcontext()
        if live
        else patch.object(
            subprocess,
            "Popen",
            _provider_free_popen(subprocess.Popen),
        )
    )
    try:
        model = (
            LiveLearning(
                args.output,
                args.native_proof,
                args.audit_proof,
                fingerprint,
                NATIVE_CHECKS,
                allowance=args.allowance,
                required_checkpoints=CHECKPOINTS,
            )
            if live
            else MechanicalLearning()
        )
        with processes:
            run_case(args.output, model, evidence)
            if not live:
                finance_dir = args.output / "finance"
                finance_dir.mkdir()
                finance_receipt = {"checkpoints": {}, "checks": {}}
                replay = CapturedFinanceLearning()
                run_case(finance_dir, replay, finance_receipt)
                evidence["finance"] = finance_receipt
                evidence["checks"]["finance_reply"] = set(
                    finance_receipt["checks"]
                ) == CHECKS and all(finance_receipt["checks"].values())
                issued = finance_receipt["checkpoints"]["question"]["deliveries"]
                evidence["captured_v2"] = {"fixtures": replay.receipts, "stages": replay.replayed}
                evidence["checks"]["v2_draft_replay"] = (
                    replay.replayed == ["discovery", "settlement"]
                    and len(issued) == 1
                    and issued[0][0] == OWNER
                    and issued[0][1]["question"] == replay.question
                )
        assert start == fingerprint(), "Qualification inputs changed during the run"
        if live:
            usage = model.usage()
            assert 0 < usage["physical_calls"] == usage["reported_input_calls"], usage
            assert usage["unknown_input_calls"] == usage["in_flight_calls"] == 0, usage
        status = "passed" if all(evidence["checks"].values()) else "partial"
    except Exception as error:
        evidence["failure"] = {"type": type(error).__name__, "description": str(error)}
        raise
    finally:
        if isinstance(model, LiveLearning):
            usage = model.usage()
            model.close()
            evidence["model_receipts"] = {
                str(path.relative_to(args.output)): sha(path)
                for path in sorted((args.output / "model").glob("call-*.json"))
            }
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
            },
        )
    if not live:
        DispatchProof(
            args.output / "result.json",
            fingerprint,
            NATIVE_CHECKS,
            kind=KIND,
            required_checkpoints=CHECKPOINTS,
        )
    return 0 if status == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
