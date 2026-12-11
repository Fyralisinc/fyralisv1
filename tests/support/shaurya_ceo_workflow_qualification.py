"""Exercise signed CEO Ask and the six native Shaurya workflows on synthetic exports."""

from __future__ import annotations

import argparse
import asyncio
import base64
import hashlib
import json
import os
import re
import sys
from contextlib import nullcontext
from dataclasses import dataclass, replace
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlencode

import psycopg
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.staff_preset_runtime import StaffPresetInputs
from fyralis.connectors.operations.workflow_records import RECORDS_CHECK
from fyralis.execution import AskTurnIntent
from fyralis.foundation import FrozenClock
from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    AnswerCall,
    AnswerSegment,
    InlineSearchQuestions,
    RunMode,
    SearchCall,
    SemanticExecutionConfig,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryEpistemicForm,
    UpdateObjectStateCall,
)
from fyralis.tools import ArtifactRef, PostgresToolAuthority, canonical_json
from scripts.serve_company_preview import NoModel
from scripts.serve_shaurya_demo import COMMANDS, DEMO_STAFF_NAMES, MORNING, ROOT, isolated_database
from tests.support.shaurya_brief_morning import changed_morning_exports
from tests.support.staff_workflow_host import IMPORTER, PREVIEW, mount_staff_workflow_host
from tests.support.staff_workflow_qualification_journey import records

EXPORTS = ROOT / "tests/fixtures/staff_taught_workflows/six_cases.json"
WORKSPACE = "/api/work/staff-cases/workspace"
CEO = "ceo-reader"
SENIOR = "executive-oversight"
MEETING = "What are the three things I should bring up at this morning\u2019s meeting, and why?"
PROOF_KIND = "shaurya-signed-six-workflow-ceo-v1"
LIVE_ALLOWANCE = "shaurya-synthetic-six-workflow-ceo-20261204"
SEMANTIC_CONFIG = SemanticExecutionConfig(
    provider_id="shaurya-six-workflow",
    model_version="gpt-6-sol",
    product_question=True,
    prompt_version=INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    protocol_version=INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
)
ASSIMILATION_CALLS_PER_RUN = (
    1
    + SEMANTIC_CONFIG.max_search_rounds
    + SEMANTIC_CONFIG.max_protocol_corrections
    + SEMANTIC_CONFIG.max_semantic_repairs
)
REQUIRED_CHECKS = frozenset(
    (
        "ordinary_signed_meeting",
        "employee_source_and_thread_denial",
        "scope_revocation_restore",
        "missing_count",
        "stock_shortage_to_surplus",
        "signed_employee_work_all_workflows",
        "native_assimilation_five_workflows",
        "independent_executive_search_state_and_revocation",
        *COMMANDS,
    )
)


@dataclass(frozen=True)
class ExpectedRecord:
    kind: str
    key: tuple[str, ...]
    status: str
    cells: dict[str, str | None]
    sources: dict[str, tuple[int, ...]]


TAMARIND = ExpectedRecord(
    "collections",
    ("Tamarind", "T-940"),
    "outstanding",
    {"aged_amount": "1760000", "net_posted": "210000", "overdue_balance": "1550000"},
    {"aged-bills.csv": (5,), "bank-allocations.csv": (7,)},
)
SORA = ExpectedRecord(
    "orders",
    ("Sora", "N-47", "3"),
    "partial",
    {
        "requested": "88",
        "cleared": "61",
        "arrived": "58",
        "accepted": "41",
        "remaining_demand": "47",
    },
    {"demand-book.csv": (2,), "signed-acceptances.csv": (2, 3)},
)
ORIEL = ExpectedRecord(
    "lost_sales",
    ("Oriel", "North"),
    "recovered",
    {
        "baseline_volume": "84",
        "review_volume": "51",
        "volume_decline": "33",
        "recovery_threshold": "63",
        "later_posted": "70",
    },
    {"outlet-months.csv": (2, 3, 4, 5, 6, 7, 8), "later-trading.csv": (2,)},
)
W90 = ExpectedRecord(
    "dispatch",
    ("W90", "2"),
    "mismatch",
    {"shipped": "800", "unloaded": "800", "accepted": "300", "awaiting_acceptance": "500"},
    {"gate-loads.csv": (3,), "receiver-notes.csv": (5,)},
)
LARCH = ExpectedRecord(
    "management",
    ("Larch",),
    "measured",
    {
        "prior_intensity": "20",
        "current_intensity": "22",
        "billed_change": "17040",
        "tariff_effect": "6160",
        "remaining_bill_change": "10880",
    },
    {"meter-bills.csv": (2, 3), "plant-output.csv": (2, 3)},
)
REWA_D9 = ExpectedRecord(
    "daily",
    ("Rewa", "D9"),
    "matched",
    {"expected_ledger": "377", "reported_count": "377", "ledger_less_count": "0"},
    {"yard-movements.csv": (2, 3, 4, 5), "physical-survey.csv": (2,)},
)
REWA_D8 = ExpectedRecord(
    "daily",
    ("Rewa", "D8"),
    "unknown",
    {
        "net_recorded_movement": "-10",
        "expected_ledger": None,
        "reported_count": None,
        "ledger_less_count": None,
    },
    {"yard-movements.csv": (6,)},
)
MORNING_RECORDS = (TAMARIND, SORA, ORIEL, W90, LARCH, REWA_D9, REWA_D8)
MEETING_CHOICES = (TAMARIND, W90, REWA_D8)
ASSIMILATION_TARGETS = (SORA, ORIEL, W90, LARCH, REWA_D9)
EXECUTIVE_QUESTIONS = {
    f"What can I verify from the current records for {' / '.join(item.key)}?": item
    for item in ASSIMILATION_TARGETS
}
CONTACTS = {
    "interpretation": 7,
    "assimilation": len(ASSIMILATION_TARGETS) * ASSIMILATION_CALLS_PER_RUN,
}
# Tamarind used 179,552 input tokens and 235,619 prompt/schema bytes across eight contacts.
# The six-lane ceiling allows 32 contacts with room for wider prompts and native Search.
INPUT_BYTES = 4_000_000
INPUT_TOKENS = 1_200_000


@dataclass(frozen=True)
class RevisionProbe:
    before: ExpectedRecord
    after: ExpectedRecord
    filename: str
    # CSV position includes the header. None appends a new row or an empty row tuple removes one.
    position: int | None
    row: tuple[str, ...]
    question: str
    follow_up: str


REVISION_PROBES = (
    RevisionProbe(
        TAMARIND,
        replace(
            TAMARIND,
            cells=TAMARIND.cells | {"net_posted": "180000", "overdue_balance": "1580000"},
            sources=TAMARIND.sources | {"bank-allocations.csv": (7, 8)},
        ),
        "bank-allocations.csv",
        None,
        ("Tamarind", "T-940", "TR-REV", "-30000", "NPR"),
        "What do Finance's original postings and aging say about Tamarind invoice T-940?",
        "Finance corrected a posting. What do its latest originals say Tamarind still owes?",
    ),
    RevisionProbe(
        SORA,
        replace(
            SORA,
            cells=SORA.cells | {"arrived": "70", "accepted": "52", "remaining_demand": "36"},
            sources=SORA.sources | {"signed-acceptances.csv": (2, 3, 5)},
        ),
        "signed-acceptances.csv",
        None,
        ("Sora", "N-47", "3", "TC", "12", "11", "bags"),
        "For Sora order N-47 line 3, how many bags were requested, cleared, arrived and signed?",
        "A later signed note arrived for the same Sora line. What demand is still unfulfilled?",
    ),
    RevisionProbe(
        ORIEL,
        replace(ORIEL, status="decline", cells=ORIEL.cells | {"later_posted": "48"}),
        "later-trading.csv",
        2,
        ("Oriel", "North", "S0", "48", "28", "8"),
        "How did Oriel North's volume compare to its six-period baseline and recovery floor?",
        "What does the corrected Oriel trade posting show against the recovery floor?",
    ),
    RevisionProbe(
        W90,
        replace(
            W90,
            status="reconciled",
            cells=W90.cells | {"accepted": "800", "awaiting_acceptance": "0"},
        ),
        "receiver-notes.csv",
        5,
        ("W90", "2", "WH-1", "800", "800", "bags"),
        "How much of shipment W90, line 2, was unloaded and how much has signed acceptance?",
        "The W90 receiver replaced the withdrawn note. What can the dispatch evidence now verify?",
    ),
    RevisionProbe(
        LARCH,
        replace(LARCH, cells=LARCH.cells | {"current_intensity": "20"}),
        "plant-output.csv",
        3,
        ("Larch", "current", "308"),
        "What did the Larch electricity investigation find about its use per tonne and bills?",
        "Production corrected the Larch output. How did that affect the electricity comparison?",
    ),
    RevisionProbe(
        REWA_D9,
        replace(
            REWA_D9,
            status="surplus",
            cells=REWA_D9.cells | {"reported_count": "380", "ledger_less_count": "-3"},
        ),
        "physical-survey.csv",
        2,
        ("Rewa", "D9", "C8", "380"),
        "Compare Rewa yard's D9 ledger with the physical count at that cutoff.",
        "A corrected D9 physical survey arrived. Is Rewa over or short, and by how much?",
    ),
)

INCOMPLETE_RECORDS = {
    "collections": (
        "bank-allocations.csv",
        (7,),
        replace(
            TAMARIND,
            status="unknown",
            cells=TAMARIND.cells | {"net_posted": None, "overdue_balance": None},
            sources={"aged-bills.csv": (5,)},
        ),
    ),
    "orders": (
        "signed-acceptances.csv",
        (2, 3),
        replace(
            SORA,
            status="awaiting_acceptance",
            cells=SORA.cells | {"accepted": None, "arrived": None, "remaining_demand": None},
            sources={"demand-book.csv": (2,)},
        ),
    ),
    "lost_sales": (
        "outlet-months.csv",
        (7,),
        replace(
            ORIEL,
            status="unknown",
            cells=ORIEL.cells
            | {
                "baseline_volume": None,
                "volume_decline": None,
                "recovery_threshold": None,
            },
            sources=ORIEL.sources | {"outlet-months.csv": (2, 3, 4, 5, 6, 7)},
        ),
    ),
    "dispatch": (
        "receiver-notes.csv",
        (5,),
        replace(
            W90,
            status="missing_receipt",
            cells=W90.cells | {"unloaded": None, "accepted": None, "awaiting_acceptance": None},
            sources={"gate-loads.csv": (3,)},
        ),
    ),
    "management": (
        "plant-output.csv",
        (3,),
        replace(
            LARCH,
            status="unknown",
            cells=LARCH.cells | {"current_intensity": None},
            sources=LARCH.sources | {"plant-output.csv": (2,)},
        ),
    ),
    "daily": (
        "physical-survey.csv",
        (2,),
        replace(
            REWA_D9,
            status="unknown",
            cells=REWA_D9.cells | {"reported_count": None, "ledger_less_count": None},
            sources={"yard-movements.csv": (2, 3, 4, 5)},
        ),
    ),
}

REWA_MISSING_COUNT = "Do we know Rewa yard's physical stock count at cutoff D8?"
LIVE_DOMAIN_ASKS = {
    probe.before.kind: probe.question for probe in REVISION_PROBES if probe.before.kind != "daily"
} | {"daily": "What can you verify about stock reconciliation for Rewa at cutoffs D8 and D9?"}
LIVE_DOMAIN_TERMS = {
    "collections": (
        r"Tamarind",
        r"T-940",
        r"1550000|1\.550*\s*(?:million|m\b)|15\.50*\s*(?:lakh|lac)",
        r"overdue|owes",
    ),
    "orders": (r"Sora", r"N-47", r"88", r"61", r"58", r"41", r"47", r"credit|cleared", r"signed"),
    "lost_sales": (r"Oriel", r"84", r"51", r"63", r"70", r"threshold|floor", r"later|subsequent"),
    "dispatch": (r"W90", r"800", r"300", r"500", r"unloaded|arrived", r"signed|signature"),
    "management": (r"Larch", r"20", r"22", r"17040", r"6160", r"tariff"),
    "daily": (r"Rewa", r"D8", r"D9", r"377", r"missing|unknown|unavailable|no (?:physical )?count"),
}
BUSINESS_CUTOFF_CLOCK = re.compile(
    r"\bcut[ -]?off\s*(?:(?:was|is|of|at|on)\s+)?[(:]?\s*"
    r"(?:\d{1,2}:\d{2}|\d{1,2}\s*(?:a\.?m\.?|p\.?m\.?)\b|\d{4}-\d{2}-\d{2}"
    r"|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2}\b"
    r"|\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\b)"
    r"|\b\d{1,2}:\d{2}\s*(?:[ap]\.?m\.?\s*)?(?:business\s+|finance\s+)?cut[ -]?off\b",
    re.I,
)
STAFF_ATTRIBUTION = re.compile(
    r"\b(?:according to|per) (?:the )?"
    r"(?:sales|finance|dispatch|stores|engineering|production|receiving)\b"
    r"(?!['\u2019]s\s+(?:accepted|reviewed|posted|current|signed|matched|original)|"
    r"\s+(?:records|exports|notes|ledger|postings|report)\b)"
    r"|\b(?:sales|finance|dispatch|stores|engineering|production|receiving) "
    r"(?:rep(?:resentative)?\s+)?"
    r"(?:said|told|estimates?|claimed|promised|explained)\b",
    re.I,
)


class ExpectedWorkspaceSelection(NoModel):
    """The provider-free interpreter checks the actual shared Ask prompt and selects issued refs."""

    def __init__(self):
        self.checks = {}
        self.turns = []
        self.executive_turns = {}

    def supports_inline_search(self, request):
        return True

    def deliberate_with_search(self, request, execute_search, current_turn, **callbacks):
        if request.mode == RunMode.QUESTION and not request.search_results:
            (search,) = self._answer_executive(request).calls
            execute_search(InlineSearchQuestions(questions=search.questions))
            request = current_turn()
        return self.deliberate(request)

    def expect(self, message, selected):
        self.checks[message] = selected

    def interpret_ask_turn(self, *, message, context):
        if message in EXECUTIVE_QUESTIONS:
            assert not context.get("workspace_records"), context
            return AskTurnIntent(route="answer", search_question=message)
        expected = self.checks.pop(message)
        candidates = {
            (record["domain"], tuple(record["key"])): record
            for record in context["workspace_records"]
        }
        chosen = []
        for item in expected:
            record = candidates[item.kind, item.key]
            cells = {cell["id"]: cell["value"] for cell in record["cells"]}
            assert {key: cells[key] for key in item.cells} == item.cells, record
            assert record["status"] == item.status, record
            chosen.append(record)
        self.turns.append((message, tuple(record["ref"] for record in chosen)))
        return {
            "route": "workspace_data",
            "workspace_record_refs": [record["ref"] for record in chosen],
            "reply": "\n".join(
                record["label"]
                + ": "
                + ", ".join(
                    f"{cell['label']} = {cell['value'] if cell['value'] is not None else 'unknown'}"
                    for cell in record["cells"]
                )
                for record in chosen
            ),
        }

    def deliberate(self, request):
        if request.mode is RunMode.QUESTION:
            return self._answer_executive(request)
        assert request.mode is RunMode.ASSIMILATE, request.mode
        trigger = request.context.trigger.evidence_handles
        (original,) = [item for item in request.context.visible_evidence if item.handle in trigger]
        (subject,) = original.bound_object_handles
        return SemanticTurnResponse(
            calls=(
                UpdateObjectStateCall(
                    object=subject,
                    add=(
                        StateEntryAdd(
                            dimension="Current accepted workflow observation",
                            statement=original.content,
                            epistemic_form=StateEntryEpistemicForm.ATTRIBUTED_REPORT,
                            basis_evidence_handles=(original.handle,),
                        ),
                    ),
                ),
            )
        )

    def _answer_executive(self, request):
        question = (
            request.question_user_message
            or (request.context.trigger.question or "").split("\n", 1)[0]
        )
        expected = EXECUTIVE_QUESTIONS[question]
        if not request.search_results:
            return SemanticTurnResponse(calls=(SearchCall(questions=(" ".join(expected.key),)),))
        entry = next(
            item
            for state in request.object_local_states
            for item in state.entries
            if all(key in item.statement for key in expected.key)
        )
        self.executive_turns[expected.kind] = entry.entry_version_id
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(
                            text=entry.statement,
                            factual=True,
                            citation_handles=entry.supporting_evidence_handles,
                            state_entry_version_ids=(entry.entry_version_id,),
                        ),
                    ),
                    coverage_statement="The current admitted workflow observation.",
                ),
            )
        )


def _resource(filename: str) -> str:
    return "shaurya-" + filename.removesuffix(".csv")


def mount(connect, directory: Path, ask_model, cases):
    """Compose a new or retained installation under the same signed CEO policy."""
    filenames = tuple(name for case in cases for name in case["fresh"])
    staff = {role for case in cases for role in case["staff"]} | {SENIOR, "sales"}
    names = {role: name for role, name in DEMO_STAFF_NAMES.items() if role in staff}
    names[CEO] = "Anil Karki (CEO)"
    names[SENIOR] = "Maya Bhandari (Executive oversight)"
    return mount_staff_workflow_host(
        connect,
        directory,
        clock=FrozenClock(MORNING + timedelta(days=1)),
        ask_model=ask_model,
        work_model=NoModel(),
        author_model=NoModel(),
        semantic_config=SEMANTIC_CONFIG,
        sources=tuple(map(_resource, filenames)),
        staff=tuple(sorted(staff)),
        owner=CEO,
        workflow_evidence_readers=(SENIOR,),
        staff_display_names=names,
        company_name="Shaurya Cement (synthetic CEO qualification)",
        staff_channel="web",
        staff_workflow_presets={
            case["id"]: StaffPresetInputs.model_validate(
                {
                    "sources": {
                        filename: {"resource_id": _resource(filename), "artifact_id": filename}
                        for filename in case["fresh"]
                    },
                    "staff": {role: role for role in case["business_checks"]["required_roles"]},
                }
            )
            for case in cases
        },
    )


async def seed(connect, directory: Path, ask_model, *, reopen=False, case_kinds=tuple(COMMANDS)):
    """Provision independent source resources and confirm routines through the signed setup API."""
    cases = [case for case in json.loads(EXPORTS.read_text()) if case["id"] in case_kinds]
    exports = {name: table for case in cases for name, table in case["fresh"].items()}
    host = mount(connect, directory, ask_model, cases)
    ceo = await host.session(CEO, shaurya_workspace=True)
    importer = await host.session(IMPORTER, shaurya_workspace=True)
    sales = await host.session("sales", shaurya_workspace=True)
    originals = {}

    async def publish(filename):
        previous = originals.get(filename)
        payload = host.source_payload(
            _resource(filename),
            filename,
            records(exports[filename]),
            previous.logical_revision if previous else None,
        )
        body, _ = await importer(
            "POST",
            "/api/artifacts",
            payload.model_dump(mode="json"),
            status=201,
        )
        originals[filename] = ArtifactRef.model_validate(body["artifact"])

    if reopen:
        changed = changed_morning_exports()
        exports.update(changed)
        index, _ = await ceo("GET", WORKSPACE)
        subscriptions = {}
        for entry in index["workflows"]:
            kind = entry["kind"]
            (installed,) = entry["subscriptions"]
            assert installed["status"] == "active", entry
            subscriptions[kind] = installed["subscription_id"]
            setup, _ = await ceo("GET", "/api/work/staff-cases/setup/" + kind)
            for item in setup["sources"]:
                assert item["status"] == "ready", item
                ref = ArtifactRef.model_validate(item["reference"])
                assert ref.evidence_id, ref
                originals[ref.artifact_id] = ref
        assert set(subscriptions) == set(COMMANDS) and originals.keys() == exports.keys()
        for filename, table in exports.items():
            resource = _resource(filename)
            ref = originals[filename]
            encoded = host.source_payload(resource, filename, records(table)).data_base64
            assert ref.resource_id == resource
            assert ref.sha256 == hashlib.sha256(base64.b64decode(encoded)).hexdigest(), filename
            assert ref.logical_revision == (2 if filename in changed else 1), ref
        return host, ceo, sales, importer, exports, originals, subscriptions, publish

    for filename in exports:
        await publish(filename)
    subscriptions = {}
    for kind in case_kinds:
        path = "/api/work/staff-cases/setup/" + kind
        setup, _ = await ceo("GET", path)
        review, _ = await ceo(
            "POST",
            path + "/review",
            {
                "request_id": "ceo-workflow-setup-" + kind,
                "method": setup["method"],
                "sources": {source["key"]: source["reference"] for source in setup["sources"]},
            },
        )
        confirm, _ = await ceo(
            "POST",
            "/api/work/staff-cases/confirm",
            {
                "token": review["token"],
            },
        )
        subscriptions[kind] = confirm["subscription_id"]
    host.work.staff_cases.poll(host.principals[CEO])
    return host, ceo, sales, importer, exports, originals, subscriptions, publish


async def changed_morning(exports, publish):
    """Apply the same changed-morning source rows as the signed demonstration."""
    for filename, table in changed_morning_exports().items():
        if filename in exports:
            exports[filename] = table
            await publish(filename)


async def employee_workflows(host, ceo, originals, subscriptions):
    """Run the reviewed workflows through the signed employee inbox."""
    from tests.product.test_staff_workflow_presets import _run_work

    cases = json.loads(EXPORTS.read_text())
    employees = {
        role: await host.session(role, shaurya_workspace=True)
        for role in sorted({role for case in cases for role in case["staff"]})
    }
    receipts = {}
    for fixture in cases:
        kind = fixture["id"]
        subscription = "/api/work/staff-cases/" + subscriptions[kind]
        listing, _ = await ceo("GET", subscription)
        record = next(
            case for case in listing["cases"] if case["key"] == fixture["expected"]["key"]
        )
        path = subscription + "/" + record["case_id"]
        setup, _ = await ceo("GET", "/api/work/staff-cases/setup/" + kind)
        work_id = record["work_ids"][-1]
        await _run_work(
            host,
            ceo,
            employees,
            work_id,
            path,
            fixture,
            {name: originals[name] for name in fixture["fresh"]},
            setup["method"],
        )
        questions, _ = await ceo("GET", path + "/questions")
        receipts[kind] = {"work_id": work_id, "questions": questions["questions"]}
        print(f"Verified signed employee lifecycle for {kind}", flush=True)
    return receipts


async def reopen_employee_workflows(host, ceo, subscriptions):
    """Reopen the exact signed provider-free Work after a stopped qualification run."""
    cases = json.loads(EXPORTS.read_text())
    principal = host.principals[CEO]
    receipts = {}
    for fixture in cases:
        kind = fixture["id"]
        subscription = "/api/work/staff-cases/" + subscriptions[kind]
        listing, _ = await ceo("GET", subscription)
        record = next(
            case for case in listing["cases"] if case["key"] == fixture["expected"]["key"]
        )
        work_id = record["work_ids"][0]
        visible, _ = await ceo("GET", "/api/work/" + work_id)
        frame = host.work.work.read_saved(principal, work_id)
        assert visible["work"]["status"] == frame.status == "completed" and not frame.model_calls
        questions, _ = await ceo("GET", subscription + "/" + record["case_id"] + "/questions")
        issued = [
            json.loads(result.data_json)
            for result in frame.results
            if result.tool.tool_id == "staff.question.send"
            and result.status == "completed"
            and result.command_id not in frame.invalidated_commands
        ]
        assert [item["recipient"] for item in issued] == fixture["business_checks"][
            "required_roles"
        ]
        transcript = {question["question_id"]: question for question in questions["questions"]}
        for issued_question in issued:
            signed = transcript[issued_question["native_id"]]
            recipient = signed["recipient"]
            assert recipient == issued_question["recipient"]
            assert [reply["text"] for reply in signed["replies"]] == [
                text for role, text in fixture["replies"] if role == recipient
            ]
        verification = next(
            result
            for result in frame.results
            if result.tool.tool_id == "records.verify"
            and result.status == "completed"
            and result.command_id not in frame.invalidated_commands
        )
        assert json.loads(verification.data_json)["valid"], verification
        receipts[kind] = {"work_id": work_id, "questions": questions["questions"]}
        print(f"Reopened completed signed employee lifecycle for {kind}", flush=True)
    return receipts


def _record_path(kind, sid, selector=None):
    query = {"subscription_id": sid}
    if selector is not None:
        query["case_id"] = selector
    return f"{WORKSPACE}/{kind}?{urlencode(query)}"


def _source_path(kind, scope, evidence_id):
    query = urlencode({name: scope[name] for name in ("subscription_id", "snapshot_id")})
    return f"{WORKSPACE}/{kind}/cases/{scope['case_id']}/evidence/{evidence_id}?{query}"


async def read_record(ceo, sales, originals, subscriptions, expected):
    sid = subscriptions[expected.kind]
    listing, _ = await ceo("GET", _record_path(expected.kind, sid))
    record = next(row for row in listing["domain"]["records"] if tuple(row["key"]) == expected.key)
    selector = record["id"]
    page = _record_path(expected.kind, sid, selector)
    detail, _ = await ceo("GET", page)
    await sales("GET", page, status=403)
    assert detail["selected_record"] == record and detail["selection_id"] == selector
    assert not detail["stale"] and detail["local_date"] == "2026-12-08"
    assert record["status"] == expected.status, record
    cells = {cell["id"]: cell["value"] for cell in record["cells"]}
    assert {key: cells[key] for key in expected.cells} == expected.cells, record
    scope = {"subscription_id": sid, "snapshot_id": detail["snapshot_id"], "case_id": selector}
    linked = {item["artifact_id"]: item for item in record["source_refs"] if item["row_numbers"]}
    assert set(linked) == set(expected.sources), record
    opened = {}
    for filename, rows in expected.sources.items():
        ref = originals[filename]
        assert ref.evidence_id and linked[filename]["evidence_id"] == ref.evidence_id
        assert linked[filename]["logical_revision"] == ref.logical_revision
        assert tuple(linked[filename]["row_numbers"]) == rows, record
        path = _source_path(expected.kind, scope, ref.evidence_id)
        source, _ = await ceo("GET", path)
        await sales("GET", path, status=403)
        assert source["evidence_id"] == ref.evidence_id
        assert re.findall(r"(?m)^Row (\d+)$", source["content"]) == list(map(str, rows)), source
        heading = f"{filename}\nAccepted revision {ref.logical_revision}\n"
        assert source["content"].startswith(heading)
        assert all(f": {key}" in source["content"] for key in expected.key), source
        opened[filename] = {"path": path, "source": source}
    return {"record": record, "scope": scope, "coverage": detail["coverage"], "originals": opened}


async def send_ask(ceo, receipt_id, question, *, thread_id=None, parent=None, record_response=None):
    """Use the ordinary conversation request. Test records never supply request selectors."""
    body = {
        "mode": "auto",
        "request_id": receipt_id,
        "question": question,
        "message_text": question,
    }
    if thread_id is not None:
        body["thread_id"] = thread_id
    if parent is not None:
        body["parent_request_id"] = parent
    response, _ = await ceo("POST", "/api/ask", body, status=(200, 202))
    try:
        async with asyncio.timeout(180):
            while response.get("status") in {"pending", "running"}:
                await asyncio.sleep(0.25)
                response, _ = await ceo(
                    "GET",
                    "/api/ask/" + response["conversation_id"],
                    status=(200, 202),
                )
    finally:
        if record_response is not None:
            record_response(response)
    assert response.get("status") == "completed", response
    assert not response.get("workspace_scope"), response
    return response


async def check_citations(ceo, sales, response, joined):
    wanted = {
        (ref["source"]["evidence_id"], record["scope"]["case_id"]): (record["scope"], ref)
        for record in joined
        for ref in record["originals"].values()
    }
    obtained = {}
    for citation in response.get("workspace_sources", ()):
        scope = citation["scope"]
        pin = (citation["evidence_id"], scope["case_id"])
        expected_scope, expected = wanted[pin]
        original, _ = await ceo("GET", expected["path"])
        await sales("GET", expected["path"], status=403)
        assert original == expected["source"]
        assert re.findall(r"(?m)^Row (\d+)$", original["content"]) == list(
            map(str, citation["rows"])
        )
        assert f"Accepted revision {citation['revision']}\n" in original["content"]
        assert scope == expected_scope
        assert pin not in obtained, citation
        obtained[pin] = original
    assert set(obtained) == set(wanted), response
    return list(obtained.values())


async def morning_records(ceo, sales, originals, subscriptions):
    return {
        (expected.kind, expected.key): await read_record(
            ceo,
            sales,
            originals,
            subscriptions,
            expected,
        )
        for expected in MORNING_RECORDS
    }


async def run_assimilation(
    host,
    connect,
    ceo,
    sales,
    originals,
    subscriptions,
    model,
    admitted=None,
    *,
    targets=ASSIMILATION_TARGETS,
):
    from fyralis.app.staff_workflow_evidence import (
        STAFF_WORKFLOW_RECORD_SOURCE,
        staff_workflow_record_reference,
    )

    runtime = host.runtime
    owner = host.principals[CEO]
    tenant = owner.tenant_id
    source = STAFF_WORKFLOW_RECORD_SOURCE
    result = {}
    for expected in targets:
        kind = expected.kind
        keys = set.intersection(
            *(
                set(
                    runtime.evidence.current_document_keys_by_attribute(tenant, source, name, value)
                )
                for name, value in (
                    ("staff_workflow_kind", kind),
                    ("staff_record_key", canonical_json(expected.key)),
                    ("staff_observation_scope", canonical_json((CEO, subscriptions[kind]))),
                    ("staff_record_audience", "business"),
                )
            )
        )
        manifests = [runtime.evidence.document_manifest(tenant, source, key, owner) for key in keys]
        manifest = max((item for item in manifests if item), key=lambda item: item.catalog_version)
        (section,) = manifest.sections
        original = runtime.evidence.get(tenant, section.evidence_id, owner)
        assert original and all(key in original.candidate.content for key in expected.key)
        evidence_path = "/api/evidence/" + str(section.evidence_id)
        read, _ = await ceo("GET", evidence_path)
        await sales("GET", evidence_path, status=(403, 404))
        assert read["evidence_id"] == str(section.evidence_id)
        with connect() as connection:
            (event_id,) = connection.execute(
                "SELECT event_id FROM evidence.document_route_outbox WHERE tenant_id=%s "
                "AND source_instance_id=%s AND document_key=%s AND revision_key=%s",
                (str(tenant), str(source), manifest.document_key, manifest.revision_key),
            ).fetchone()
        assert runtime.document_routes.run_once(tenant, "ceo-six-route", event_ids=(event_id,))
        assert not runtime.document_routes.run_once(tenant, "ceo-six-replay", event_ids=(event_id,))
        with connect() as connection:
            (assimilation_event,) = connection.execute(
                "SELECT event_id FROM evidence.route_outbox WHERE tenant_id=%s AND evidence_id=%s "
                "AND semantic_route='assimilate'",
                (str(tenant), str(section.evidence_id)),
            ).fetchone()
        if admitted is not None:
            admitted.add(original.candidate.content)
            before_contacts = model.called["assimilation"]
        try:
            with model.assimilation_scope(original) if admitted is not None else nullcontext():
                batch = runtime.assimilation.run_frozen_batch(
                    tenant,
                    owner,
                    "ceo-six-assimilation",
                    (assimilation_event,),
                )
        finally:
            if admitted is not None:
                admitted.remove(original.candidate.content)
        assert tuple(member.evidence_id for member in batch.batch.members) == (section.evidence_id,)
        outcome = batch.batch.terminal_outcome
        assert batch.acknowledged and outcome and outcome.object_state_receipt, batch
        refs = tuple(originals[name] for name in expected.sources)
        subject = runtime.objects.resolve_source_reference(
            tenant,
            staff_workflow_record_reference(host.work.connection_id, kind, refs, expected.key),
            owner,
        )
        assert subject is not None, manifest
        assert any(
            change.object_id == subject.object_id for change in outcome.object_state_receipt.updates
        )
        receipt = {
            "event_id": str(event_id),
            "batch_id": batch.batch.batch_id,
            "input": read,
            "terminal": outcome.model_dump(mode="json"),
        }
        if admitted is not None:
            from tests.support.shaurya_tamarind_models import write_json

            used = model.called["assimilation"] - before_contacts
            assert 1 <= used <= ASSIMILATION_CALLS_PER_RUN, receipt
            receipt["provider_contacts"] = used
            write_json(host.web.parent / ("assimilation-" + kind + ".json"), receipt)
        result[kind] = receipt
        print(f"Verified native Assimilation outcome for {kind}", flush=True)
    return result


async def independent_executive_reads(host, connect, sales, originals, assimilation, model):
    owner = host.principals[CEO]
    reader = host.principals[SENIOR]
    issuer = host.principals[IMPORTER]
    authority = PostgresToolAuthority(
        connect,
        can_manage=lambda actor, tenant: actor == issuer and tenant == issuer.tenant_id,
        publication_fence=host.work.authority.publication_fence,
    )
    reviewed = authority.grant(owner, PREVIEW)
    assert authority.grant(reader, PREVIEW) is None and reviewed is not None
    resources = frozenset(
        originals[filename].resource_id
        for item in ASSIMILATION_TARGETS
        for filename in item.sources
    )
    grant = reviewed.model_copy(
        update={
            "grant_id": "six-workflow-independent-executive-originals",
            "principal_id": reader.principal_id,
            "resource_ids": resources,
        }
    )
    authority.put_grant(issuer, grant, expected=None)
    executive = await host.session(SENIOR, shaurya_workspace=True, company_ask_reader=True)
    listing, _ = await executive("GET", WORKSPACE)
    assert not any(entry["subscriptions"] for entry in listing["workflows"]), listing
    receipts = {}
    for question, item in EXECUTIVE_QUESTIONS.items():
        thread = "ceo-independent-" + item.kind
        response = await send_ask(executive, thread, question, thread_id=thread)
        assert not response.get("workspace_sources"), response
        citations = {
            citation["evidence_id"]
            for segment in response["segments"]
            for citation in segment["citations"]
        }
        input_id = assimilation[item.kind]["input"]["evidence_id"]
        assert citations == {input_id} and item.kind in model.executive_turns, response
        path = "/api/evidence/" + input_id
        original, _ = await executive("GET", path)
        assert original["evidence_id"] == input_id
        await sales("GET", path, status=(403, 404))
        raw_originals = {}
        for filename in item.sources:
            ref = originals[filename]
            url = f"/api/artifacts/{ref.resource_id}/{filename}?revision={ref.logical_revision}"
            raw, _ = await executive("GET", url)
            assert raw["preview"]["ref"]["sha256"] == ref.sha256
            raw_originals[filename] = raw["preview"]["ref"]
            await sales("GET", url, status=(403, 404))
        receipts[item.kind] = {
            "question": question,
            "answer": response,
            "observation": original,
            "state_entry_version_id": model.executive_turns[item.kind],
            "originals": raw_originals,
        }
        print(f"Verified independent executive State and originals for {item.kind}", flush=True)

    ref = originals["signed-acceptances.csv"]
    narrowed = grant.model_copy(update={"resource_ids": resources - {ref.resource_id}})
    authority.put_grant(issuer, narrowed, expected=grant)
    evidence_id = receipts["orders"]["observation"]["evidence_id"]
    await executive("GET", "/api/evidence/" + evidence_id, status=(403, 404))
    order_thread = "/api/ask/threads/ceo-independent-orders"
    blocked, _ = await executive("GET", order_thread)
    assert blocked["messages"][-1]["saved_reply_unavailable"]
    # The saved semantic packet includes other source support that may have changed with the grant.
    # The unrelated Management record must remain usable in a current signed request.
    management = receipts["management"]
    unaffected, _ = await executive(
        "GET", "/api/evidence/" + management["observation"]["evidence_id"]
    )
    assert unaffected["evidence_id"] == management["observation"]["evidence_id"]
    current_management = await send_ask(
        executive,
        "ceo-independent-management-current",
        management["question"],
    )
    assert management["observation"]["evidence_id"] in {
        citation["evidence_id"]
        for segment in current_management["segments"]
        for citation in segment["citations"]
    }
    authority.put_grant(issuer, grant, expected=narrowed)
    restored, _ = await executive("GET", order_thread)
    order_answer = restored["messages"][-1]
    if order_answer.get("saved_reply_unavailable"):
        order_answer = await send_ask(
            executive,
            "ceo-independent-orders-restored",
            receipts["orders"]["question"],
        )
    assert evidence_id in {
        citation["evidence_id"]
        for segment in order_answer["segments"]
        for citation in segment["citations"]
    }
    return {
        "reads": receipts,
        "management_after_orders_revocation": current_management,
        "orders_after_scope_restore": order_answer,
    }


async def native_gate(connect, directory, *, reopen=False):
    model = ExpectedWorkspaceSelection()
    host, ceo, sales, importer, exports, originals, subscriptions, publish = await seed(
        connect,
        directory,
        model,
        reopen=reopen,
    )
    principal = host.principals[CEO]
    if reopen:
        employee_work = await reopen_employee_workflows(host, ceo, subscriptions)
        initial_survey, _ = await ceo(
            "GET",
            "/api/artifacts/shaurya-physical-survey/physical-survey.csv?revision=1",
        )
        assert "Rewa,D9,C8,363" in initial_survey["preview"]["text"], initial_survey
        stock_before = {"original": initial_survey["preview"], "work": employee_work["daily"]}
    else:
        stock_before = await read_record(
            ceo,
            sales,
            originals,
            subscriptions,
            replace(
                REWA_D9,
                status="shortage",
                cells=REWA_D9.cells | {"reported_count": "363", "ledger_less_count": "14"},
            ),
        )
        employee_work = await employee_workflows(host, ceo, originals, subscriptions)
        await changed_morning(exports, publish)
        host.work.staff_cases.poll(principal)
    ready = await morning_records(ceo, sales, originals, subscriptions)
    assimilation = await run_assimilation(
        host, connect, ceo, sales, originals, subscriptions, model
    )
    independent = await independent_executive_reads(
        host,
        connect,
        sales,
        originals,
        assimilation,
        model,
    )
    await importer(
        "GET", ready["collections", TAMARIND.key]["originals"]["aged-bills.csv"]["path"], status=403
    )

    first_work, _ = await ceo("GET", "/api/work")
    first_inbox, _ = await sales("GET", "/api/work/web-staff-questions")
    model.expect(MEETING, MEETING_CHOICES)
    meeting = await send_ask(ceo, "ceo-morning-meeting", MEETING, thread_id="ceo-morning-meeting")
    citeable = [ready[expected.kind, expected.key] for expected in MEETING_CHOICES]
    await check_citations(ceo, sales, meeting, citeable)
    await sales("GET", "/api/ask/threads/ceo-morning-meeting", status=403)

    model.expect(REWA_MISSING_COUNT, (REWA_D8,))
    missing = await send_ask(ceo, "ceo-rewa-missing-count", REWA_MISSING_COUNT)
    await check_citations(ceo, sales, missing, [ready["daily", REWA_D8.key]])
    assert (await ceo("GET", "/api/work"))[0] == first_work
    assert (await sales("GET", "/api/work/web-staff-questions"))[0] == first_inbox

    revisions = {}
    baseline_tables = {}
    for probe in REVISION_PROBES:
        kind = probe.before.kind
        thread = "ceo-revision-" + kind
        previous = ready[kind, probe.before.key]
        model.expect(probe.question, (probe.before,))
        baseline = await send_ask(ceo, thread + "-original", probe.question, thread_id=thread)
        await check_citations(ceo, sales, baseline, [previous])
        revisions[kind] = {"before": baseline}

    for missing_file, positions, _ in INCOMPLETE_RECORDS.values():
        saved_table = exports[missing_file]
        baseline_tables[missing_file] = saved_table
        exports[missing_file] = [
            row for index, row in enumerate(saved_table, 1) if index not in positions
        ]
        await publish(missing_file)
    for probe in REVISION_PROBES:
        previous = ready[probe.before.kind, probe.before.key]
        missing_file = INCOMPLETE_RECORDS[probe.before.kind][0]
        await ceo("GET", previous["originals"][missing_file]["path"], status=409)
    host.work.staff_cases.poll(principal)

    for kind, (_, _, incomplete) in INCOMPLETE_RECORDS.items():
        thread = "ceo-revision-" + kind
        missing_record = await read_record(ceo, sales, originals, subscriptions, incomplete)
        subject = " / ".join(incomplete.key)
        gap_question = (
            f"Which facts can we still verify for {subject} after the latest export changed?"
        )
        model.expect(gap_question, (incomplete,))
        gap = await send_ask(
            ceo,
            thread + "-incomplete",
            gap_question,
            thread_id=thread,
            parent=revisions[kind]["before"]["conversation_id"],
        )
        await check_citations(ceo, sales, gap, [missing_record])
        revisions[kind]["incomplete"] = gap

    for probe in REVISION_PROBES:
        kind = probe.before.kind
        missing_file = INCOMPLETE_RECORDS[kind][0]
        exports[missing_file] = baseline_tables[missing_file]
        if missing_file != probe.filename:
            await publish(missing_file)
        table = exports[probe.filename]
        if probe.position is None:
            table.append(list(probe.row))
        else:
            table[probe.position - 1 : probe.position] = [list(probe.row)] if probe.row else []
        await publish(probe.filename)
    host.work.staff_cases.poll(principal)

    for probe in REVISION_PROBES:
        kind = probe.before.kind
        thread = "ceo-revision-" + kind
        previous = ready[kind, probe.before.key]
        old_original_path = previous["originals"][probe.filename]["path"]
        current = await read_record(ceo, sales, originals, subscriptions, probe.after)
        assert current["scope"]["case_id"] == previous["scope"]["case_id"]
        assert current["scope"]["snapshot_id"] != previous["scope"]["snapshot_id"]
        model.expect(probe.follow_up, (probe.after,))
        updated = await send_ask(
            ceo,
            thread + "-corrected",
            probe.follow_up,
            thread_id=thread,
            parent=revisions[kind]["incomplete"]["conversation_id"],
        )
        await check_citations(ceo, sales, updated, [current])
        reopened, _ = await ceo("GET", "/api/ask/threads/" + thread)
        assert reopened["messages"][0]["saved_reply_unavailable"]
        assert reopened["messages"][-1]["conversation_id"] == updated["conversation_id"]
        assert reopened["messages"][-1]["answer"] == updated["answer"]
        await ceo("GET", old_original_path, status=409)
        revisions[kind].update(corrected=updated, record=current)
        print(f"Verified signed incomplete and corrected originals for {kind}", flush=True)

    issuer = host.principals[IMPORTER]
    authority = PostgresToolAuthority(
        connect,
        can_manage=lambda p, tenant: p == issuer and tenant == issuer.tenant_id,
        publication_fence=host.work.authority.publication_fence,
    )
    grant = authority.grant(principal, RECORDS_CHECK)
    assert grant is not None
    denied_source = _resource("signed-acceptances.csv")
    reduced = grant.model_copy(update={"resource_ids": grant.resource_ids - {denied_source}})
    orders = revisions["orders"]
    orders_thread = "/api/ask/threads/ceo-revision-orders"
    authority.put_grant(issuer, reduced, expected=grant)
    blocked, _ = await ceo("GET", orders_thread)
    assert blocked["messages"][-1]["saved_reply_unavailable"]
    assert not blocked["messages"][-1].get("workspace_sources")
    authority.put_grant(issuer, grant, expected=reduced)
    restored, _ = await ceo("GET", orders_thread)
    assert restored["messages"][-1]["answer"] == orders["corrected"]["answer"]
    await check_citations(ceo, sales, restored["messages"][-1], [orders["record"]])
    assert not model.checks and len(model.turns) == 2 + 3 * len(REVISION_PROBES)
    return {
        "status": "pass",
        "checks": dict.fromkeys(REQUIRED_CHECKS, True),
        "meeting": {"question": MEETING, "response": meeting},
        "stock_initial_shortage": stock_before,
        "missing_count": missing,
        "employee_work": employee_work,
        "assimilation": assimilation,
        "independent_executive": independent,
        "records": list(ready.values()),
        "revisions": revisions,
        "signed_employee_source_and_thread_denial": True,
        "signed_scope_revocation_and_restore": True,
        "provider_contacts": 0,
    }


async def live_read_ask(
    ceo,
    sales,
    originals,
    subscriptions,
    native,
    output,
    name,
    question,
    model,
):
    from tests.support.shaurya_tamarind_models import write_json

    thread = "ceo-real-" + name

    def save(response):
        write_json(output / (thread + ".json"), {"question": question, "response": response})

    with model.question_scope(question):
        response = await send_ask(ceo, thread, question, thread_id=thread, record_response=save)
    citations = response.get("workspace_sources")
    assert citations, response
    selected = {}
    for item in citations:
        kind = item["kind"]
        scope = item["scope"]
        assert scope["subscription_id"] == subscriptions[kind], item
        pin = (scope["subscription_id"], scope["case_id"])
        if pin not in selected:
            page = _record_path(kind, *pin)
            detail, _ = await ceo("GET", page)
            row = detail["selected_record"]
            assert row is not None and detail["snapshot_id"] == scope["snapshot_id"], item
            known = native.get((kind, tuple(row["key"])))
            if known is None:
                expected = ExpectedRecord(
                    kind,
                    tuple(row["key"]),
                    row["status"],
                    {},
                    {
                        ref["artifact_id"]: tuple(ref["row_numbers"])
                        for ref in row["source_refs"]
                        if ref["row_numbers"]
                    },
                )
                known = await read_record(ceo, sales, originals, subscriptions, expected)
            selected[pin] = (kind, known)
    checked = await check_citations(
        ceo, sales, response, [record for _, record in selected.values()]
    )
    reopened, _ = await ceo("GET", "/api/ask/threads/" + thread)
    assert reopened["messages"][-1]["workspace_sources"] == citations
    await sales("GET", "/api/ask/threads/" + thread, status=403)
    return {
        "question": question,
        "response": response,
        "originals": checked,
        "selected_records": [
            {"workflow": kind, "record": item["record"]} for kind, item in selected.values()
        ],
    }


def qualified_live_domain(result, kind, meeting=None):
    if not result:
        return False
    expected = {item.key for item in MORNING_RECORDS if item.kind == kind}
    cited = {
        tuple(item["record"]["key"])
        for item in result["selected_records"]
        if item["workflow"] == kind
    }

    def issued_sources(reply):
        return {
            canonical_json(source)
            for source in reply["response"].get("workspace_sources", ())
            if source["kind"] == kind
        }

    text = result["response"]["answer"]
    if meeting and issued_sources(result) and issued_sources(result) == issued_sources(meeting):
        text += "\n" + meeting["response"]["answer"]
    answer = re.sub(r"(?<=\d)[,\u202f\u00a0](?=\d)", "", text)

    def mentions(term):
        pattern = (
            rf"(?<![\w.\-]){term}(?:\.0+)?(?!\w|[.\-]\d)"
            if term.isdecimal()
            else r"(?<!\w)(?:" + term + r")(?!\w)"
        )
        return re.search(pattern, answer, re.I) is not None

    return expected <= cited and all(mentions(term) for term in LIVE_DOMAIN_TERMS[kind])


def check_meeting_attribution(result):
    """The fixture supplies business cutoff labels and signed replies, with separate custody."""
    answer = result["response"]["answer"]
    if BUSINESS_CUTOFF_CLOCK.search(answer):
        return "The answer stated a reporting date or clock cutoff absent from its originals."
    if STAFF_ATTRIBUTION.search(answer):
        return "An attributed staff statement requires a signed reply original in the answer."
    return None


async def live_meeting(connect, directory, ask_model, admitted):
    """Read all six domains using genuine signed Ask on the same synthetic exports."""
    host, ceo, sales, _importer, exports, originals, subscriptions, publish = await seed(
        connect,
        directory,
        ask_model,
    )
    await changed_morning(exports, publish)
    host.work.staff_cases.poll(host.principals[CEO])
    native = await morning_records(ceo, sales, originals, subscriptions)
    failures = {}
    assimilation = {}
    for target in ASSIMILATION_TARGETS:
        try:
            assimilation.update(
                await run_assimilation(
                    host,
                    connect,
                    ceo,
                    sales,
                    originals,
                    subscriptions,
                    ask_model,
                    admitted=admitted,
                    targets=(target,),
                )
            )
        except AssertionError as error:
            failures[f"assimilation-{target.kind}"] = str(error)
    prior_work, _ = await ceo("GET", "/api/work")
    prior_inbox, _ = await sales("GET", "/api/work/web-staff-questions")

    async def accepted_reply(name, question):
        try:
            result = await live_read_ask(
                ceo,
                sales,
                originals,
                subscriptions,
                native,
                directory.parent,
                name,
                question,
                ask_model,
            )
            if problem := check_meeting_attribution(result):
                failures[name] = problem
                return None
            return result
        except (AssertionError, LookupError, TimeoutError) as error:
            failures[name] = str(error)
            return None

    meeting = await accepted_reply("morning-meeting", MEETING)
    print("Completed the real CEO meeting request", flush=True)
    if meeting and len(meeting["selected_records"]) < 3:
        failures["morning-meeting"] = "Fewer than three distinct signed records were cited."
    supported = {}
    follow_ups = {}
    for kind, question in LIVE_DOMAIN_ASKS.items():
        if qualified_live_domain(meeting, kind):
            supported[kind] = "meeting"
        else:
            result = await accepted_reply(kind, question)
            follow_ups[kind] = result
            if qualified_live_domain(result, kind, meeting=meeting):
                supported[kind] = kind
            elif kind not in failures:
                failures[kind] = "The reply omitted a required figure, qualification or original."
            print(f"Retained the real CEO read for {kind}", flush=True)
    assert (await ceo("GET", "/api/work"))[0] == prior_work
    assert (await sales("GET", "/api/work/web-staff-questions"))[0] == prior_inbox
    return {
        "native_originals": "pass" if not failures else "incomplete",
        "meeting": meeting,
        "additional_workflow_questions": follow_ups,
        "workflow_evidence": supported,
        "assimilation": assimilation,
        "semantic_review": "pending",
        "failures": failures,
    }


async def reopen_paid_meeting(connect, directory, expected):
    """Open the paid reply and its exact sources under a new host with generation disabled."""
    host = mount(connect, directory, NoModel(), json.loads(EXPORTS.read_text()))
    ceo = await host.session(CEO, shaurya_workspace=True)
    view, _ = await ceo("GET", "/api/ask/threads/ceo-real-morning-meeting")
    (message,) = view["messages"]
    assert message["conversation_id"] == expected["conversation_id"]
    assert message["answer"] == expected["answer"]
    assert message["workspace_sources"] == expected["workspace_sources"]
    for source in message["workspace_sources"]:
        path = _source_path(source["kind"], source["scope"], source["evidence_id"])
        original, _ = await ceo("GET", path)
        assert original["evidence_id"] == source["evidence_id"]
    return message


def restore_native_checkpoint(socket, manifest):
    """Use only a recorded disposable database with the completed signed employee check."""
    checkpoint = json.loads(manifest.read_text())
    database = checkpoint["database"]
    installation = Path(checkpoint["installation"]).resolve(strict=True)
    checkpoint_log = Path(checkpoint["log"]).resolve(strict=True)
    if not re.fullmatch(r"fyralis_shaurya_demo_[0-9a-f]{16}", database):
        raise PermissionError("The checkpoint must identify this runner's synthetic database")
    if not (
        installation.is_relative_to(manifest.parent)
        and checkpoint_log.is_relative_to(manifest.parent)
    ):
        raise PermissionError("The checkpoint must own its installation and prior native log")
    log = checkpoint_log.read_text()
    if any(f"Verified signed employee lifecycle for {kind}\n" not in log for kind in COMMANDS):
        raise PermissionError("The checkpoint lacks completed signed employee lifecycles")
    identity = (checkpoint["oid"],)
    with psycopg.connect(host=str(socket), dbname="postgres", autocommit=True) as conn:
        assert conn.execute("SELECT inet_server_addr()").fetchone() == (None,)
        assert (
            conn.execute("SELECT oid FROM pg_database WHERE datname=%s", (database,)).fetchone()
            == identity
        )
        assert conn.execute(
            "SELECT count(*) FROM pg_stat_activity WHERE datid=%s", identity
        ).fetchone() == (0,)
    url = make_conninfo(
        host=str(socket),
        dbname=database,
        connect_timeout=5,
        application_name="fyralis-shaurya-native-reopen",
        options="-c statement_timeout=10000",
    )
    return url, installation, checkpoint_log


def main():
    from tests.support.shaurya_tamarind_models import (
        DispatchProof,
        LiveAsk,
        allowance_claim,
        executable,
        scope,
        sha,
        write_json,
    )

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("native", "real"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--pg-socket", type=Path, default=Path("/tmp"))
    parser.add_argument("--native-proof", type=Path)
    parser.add_argument("--native-checkpoint", type=Path)
    parser.add_argument("--allowance", choices=(LIVE_ALLOWANCE,))
    args = parser.parse_args()
    if (args.mode == "real") != (args.native_proof is not None and args.allowance is not None):
        parser.error(
            "Real requires the passing exact-source receipt and explicit six-workflow allowance"
        )
    if args.mode == "native" and (args.native_proof is not None or args.allowance is not None):
        parser.error("Native verification does not consume a real model allowance")
    if args.mode == "real" and args.native_checkpoint is not None:
        parser.error("A retained provider-free database cannot serve a real dispatch")
    if not args.pg_socket.is_absolute() or "," in str(args.pg_socket):
        parser.error("Use one absolute PostgreSQL Unix socket path")
    cli = executable()
    python = Path(sys.executable).resolve()

    def fingerprint():
        return scope(
            cli,
            args.pg_socket,
            {
                "question": MEETING,
                "workflow_questions": LIVE_DOMAIN_ASKS,
                "principal": CEO,
                "python": {"path": str(python), "version": sys.version, "sha256": sha(python)},
                "runtime": SEMANTIC_CONFIG.model_dump(mode="json"),
            },
            paths=(
                "tests/support/shaurya_ceo_workflow_qualification.py",
                "tests/product/test_company_ask_workflow_discovery.py",
                "tests/product/test_staff_workflow_presets.py",
                "tests/support/staff_workflow_qualification_journey.py",
                str(EXPORTS.relative_to(ROOT)),
            ),
            limits=CONTACTS,
            input_bytes=INPUT_BYTES,
            input_tokens=INPUT_TOKENS,
        )

    if args.native_proof is not None:
        proof = DispatchProof(args.native_proof, fingerprint, REQUIRED_CHECKS, kind=PROOF_KIND)
        if allowance_claim(args.allowance).exists():
            parser.error("The named six-workflow live allowance was already reserved")
    else:
        proof = None
    starting_scope = fingerprint()
    os.umask(0o077)
    args.directory = args.directory.resolve()
    args.directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    installation = args.directory / "installation"
    database = isolated_database(
        args.pg_socket,
        preserve_failure=proof is not None,
        preserve_success=proof is not None,
    )
    checkpoint_log = None
    if args.native_checkpoint is not None:
        url, installation, checkpoint_log = restore_native_checkpoint(
            args.pg_socket,
            args.native_checkpoint.resolve(strict=True),
        )
        database = nullcontext(url)
    with (
        database as url,
        ConnectionPool(url, min_size=2, max_size=8, reset=reset_pool_connection) as pool,
    ):
        pool.wait(timeout=15)
        if proof is None:
            result = asyncio.run(
                native_gate(
                    pool.connection,
                    installation,
                    reopen=checkpoint_log is not None,
                )
            )
            if checkpoint_log is not None:
                result["employee_checkpoint_sha256"] = sha(checkpoint_log)
        else:
            with pool.connection() as conn:
                (oid,) = conn.execute(
                    "SELECT oid FROM pg_database WHERE datname=current_database()"
                ).fetchone()
            location = conninfo_to_dict(url)
            write_json(
                args.directory / "retained-database.json",
                {
                    "database": location["dbname"],
                    "socket": location["host"],
                    "oid": oid,
                    "installation": str(installation),
                    "operator": CEO,
                    "thread_id": "ceo-real-morning-meeting",
                },
            )
            admitted = set()
            ask = LiveAsk(
                cli,
                args.directory,
                proof,
                (MEETING, *LIVE_DOMAIN_ASKS.values()),
                args.allowance,
                limits=CONTACTS,
                input_bytes=INPUT_BYTES,
                input_tokens=INPUT_TOKENS,
                allows_assimilation=admitted.__contains__,
            )
            try:
                result = asyncio.run(live_meeting(pool.connection, installation, ask, admitted))
                usage = ask.calls.budget.snapshot()
                interpretation_count = 1 + len(result["additional_workflow_questions"])
                if not result["failures"]:
                    assert ask.called["interpretation"] == interpretation_count, usage
                    assert ask.called["assimilation"] == sum(
                        step["provider_contacts"] for step in result["assimilation"].values()
                    ), usage
                assert usage["physical_calls"] == sum(ask.called.values()), usage
                if usage["physical_calls"] != usage["reported_input_calls"]:
                    result["failures"]["provider-accounting"] = (
                        "Some charged model requests lack reported input usage."
                    )
                result["provider_usage"] = usage
            finally:
                ask.calls.close()
            if result["meeting"] is not None:
                result["cold_saved_meeting"] = asyncio.run(
                    reopen_paid_meeting(
                        pool.connection,
                        installation,
                        result["meeting"]["response"],
                    )
                )
    assert starting_scope == fingerprint(), "The source changed during signed qualification"
    evidence_path = args.directory / "evidence.json"
    write_json(evidence_path, result)
    if proof is not None and result["failures"]:
        raise SystemExit("Some live checks did not qualify. See the retained signed replies.")
    if proof is None:
        write_json(
            args.directory / "proof.json",
            {
                "kind": PROOF_KIND,
                "status": "passed",
                "scope": starting_scope,
                "physical_calls": result["provider_contacts"],
                "evidence_sha256": sha(evidence_path),
            },
        )


if __name__ == "__main__":
    main()
