"""Rehearse a Sunday payment cutoff from an exact isolated post-Kiran restore."""

import argparse
import asyncio
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from contextlib import contextmanager, nullcontext
from pathlib import Path
from unittest.mock import patch

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.migrations import apply_migrations, load_migration_bundle
from fyralis.app.pilot_worker import PilotAutomationLoop
from fyralis.app.runtime_settings import AutomationSettings, RuntimeSettingsService
from fyralis.app.staff_collections_evidence import STAFF_COLLECTIONS_SOURCE
from fyralis.execution import AskTurnIntent
from fyralis.foundation import HandleKind
from fyralis.providers.learning_wire import decode_learning_effect
from fyralis.retrieval import RetrievalSnapshot, make_run_handle
from fyralis.semantic_loop import (
    LearningDiscoveryOutput,
    LearningProposal,
    LearningSeedProposal,
    RunMode,
)
from fyralis.semantic_loop.types import (
    ContinueInvestigationCall,
    ResolveInvestigationCall,
    SemanticTurnResponse,
)
from fyralis_evaluation.learning_meaning_fixture import fixture_output
from scripts.company_work_preview import FiniteWorkLoop
from scripts.migrate import MIGRATIONS
from scripts.serve_company_preview import NoModel
from scripts.serve_shaurya_demo import retire_database
from tests.conftest import _provider_free_popen
from tests.support.jagadamba_photo_rehearsal import _deny_remote
from tests.support.semantic_loop_native_learning_effect import native_effect
from tests.support.shaurya_ceo_workflow_qualification import send_ask
from tests.support.shaurya_followon_live import ALLOWANCES, ScenarioProviders, qualification_scope
from tests.support.shaurya_sunday_ceo import (
    SUNDAY_ASK,
    interpret_sunday_ask,
    reopen_sunday_ceo,
    verify_sunday_ceo,
)
from tests.support.shaurya_sunday_records import (
    SUNDAY_CLOCK,
    SUNDAY_CUTOFF,
    accept_sunday_aging,
    accept_sunday_bank,
    assert_sunday_case,
    exact_sunday_originals,
)
from tests.support.shaurya_tamarind_blind_learning import HUMAN_QUESTIONS, ControlledAssimilation
from tests.support.shaurya_tamarind_models import sha, write_json
from tests.support.shaurya_tamarind_qualification import (
    CEO,
    DEALER,
    IMPORTER,
    INVOICE,
    LEARNING_SETTINGS,
    OUTSIDER,
    OWNER,
    SALES,
    Clock,
    case_at,
    inbox,
    mount,
)
from tests.support.staff_workflow_host import TENANT

SCENARIOS = ("sunday-paid", "sunday-no-match")
SETTLED_KIND = "shaurya-tamarind-blind-learning-v3"
SEED_KIND = "shaurya-tamarind-post-kiran-sunday-v1"
SATURDAY_CLOCK = "2026-12-12T17:10:00+05:45"
WORKER_SECONDS = 1800
AUTOMATION = AutomationSettings(
    enabled=True,
    learning_every_batches=1,
    run_work=False,
    poll_seconds=120,
    lifetime_seconds=WORKER_SECONDS,
)
SETTINGS = LEARNING_SETTINGS.model_copy(update={"automation": AUTOMATION})
CHECKS = frozenset(
    {
        "same_post_kiran_baseline",
        "pending_pair_safe",
        "same_current_cutoff",
        "native_background",
        "same_inquiry",
        "no_duplicate_question",
        "ceo_original",
        "cold_read",
        "work_authority_observed",
        "sticky_ask",
    }
)
CHECKPOINTS = (
    "restored_migrations",
    "baseline",
    "aging_only",
    "accepted_pair",
    "matched_observation",
    "automation",
    "after",
    "cold",
    "ask_response",
    "ask",
    "inquiry_attribution",
)


def installation_digest(directory: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(directory.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"An isolated installation cannot follow external data: {path}")
        if path.is_file():
            digest.update(
                os.fsencode(path.relative_to(directory)) + b"\0" + bytes.fromhex(sha(path))
            )
    return digest.hexdigest()


def verify_database(conn, name, oid) -> None:
    actual = conn.execute(
        "SELECT oid FROM pg_database WHERE datname=%s AND inet_server_addr() IS NULL", (name,)
    ).fetchone()
    if actual != (oid,):
        raise PermissionError(f"The expected local synthetic database identity changed: {name}")


def prepare_seed(v3: Path, output: Path):
    result_path, evidence_path = v3 / "result.json", v3 / "evidence.json"
    result, evidence = (json.loads(path.read_bytes()) for path in (result_path, evidence_path))
    if not (
        result["kind"] == SETTLED_KIND
        and result["status"] == "passed"
        and result["evidence_sha256"] == sha(evidence_path)
        and result["physical_calls"] > 0
        and all(evidence["checks"].values())
    ):
        raise PermissionError("A passing retained signed post-Kiran receipt is required")
    database = evidence["database"]
    name, oid, socket = database["name"], database["oid"], database["socket"]
    if not (
        database["retained"]
        and re.fullmatch(r"fyralis_shaurya_demo_[0-9a-f]{16}", name)
        and Path(socket).is_absolute()
        and "," not in socket
    ):
        raise PermissionError("Use one retained local synthetic endpoint")
    profile = Path(database["installation"]).resolve(strict=True)
    if profile != (v3 / "installation").resolve(strict=True):
        raise PermissionError("The initial installation must belong to the signed receipt")
    points = evidence["checkpoints"]
    cold = points["cold"]
    signed = points["reply"]["signed_receipt"]
    if cold["original"]["evidence_id"] != signed["evidence_id"]:
        raise PermissionError("The cold original must be the signed Kiran report")
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    archive = output / "snapshot.dump"
    with psycopg.connect(
        host=socket, dbname=name, options="-c default_transaction_read_only=on"
    ) as c:
        verify_database(c, name, oid)
        if c.execute("SHOW transaction_read_only").fetchone() != ("on",):
            raise PermissionError("Original snapshot connection must be read-only")
    digest = installation_digest(profile)
    subprocess.run(
        [
            "pg_dump",
            "--no-owner",
            "--no-privileges",
            "--format=custom",
            "--serializable-deferrable",
            "--host",
            socket,
            "--dbname",
            name,
            "--file",
            str(archive),
        ],
        env={**os.environ, "PGOPTIONS": "-c default_transaction_read_only=on"},
        check=True,
    )
    shutil.copytree(profile, output / "installation")
    if digest != installation_digest(profile) or digest != installation_digest(
        output / "installation"
    ):
        raise RuntimeError(
            "The original artifact installation moved while the snapshot was captured"
        )
    with psycopg.connect(
        host=socket, dbname=name, options="-c default_transaction_read_only=on"
    ) as c:
        verify_database(c, name, oid)
    write_json(
        output / "seed.json",
        {
            "kind": SEED_KIND,
            "v3_result_sha256": sha(result_path),
            "v3_evidence_sha256": sha(evidence_path),
            "database": database,
            "archive_sha256": sha(archive),
            "installation_sha256": digest,
            "cold": cold,
            "inquiry_id": signed["investigation_id"],
            "question_id": signed["question_id"],
            "reply_id": signed["evidence_id"],
            "case": points["after"]["finance_case"],
        },
    )


def checked_seed(path: Path):
    value = json.loads(path.read_bytes())
    if not (
        value["kind"] == SEED_KIND
        and value["archive_sha256"] == sha(path.parent / "snapshot.dump")
        and value["installation_sha256"] == installation_digest(path.parent / "installation")
    ):
        raise PermissionError("Sunday requires the exact common post-Kiran snapshot")
    return value


@contextmanager
def restored_database(seed_path, socket, *, retain=False):
    name = "fyralis_shaurya_sunday_" + secrets.token_hex(8)
    with psycopg.connect(host=str(socket), dbname="postgres", autocommit=True) as admin:
        if admin.execute("SELECT inet_server_addr()").fetchone() != (None,):
            raise PermissionError("The Sunday restore is for a local Unix socket")
        admin.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(name)))
        (oid,) = admin.execute("SELECT oid FROM pg_database WHERE datname=%s", (name,)).fetchone()
        restored = False
        try:
            subprocess.run(
                [
                    "pg_restore",
                    "--no-owner",
                    "--no-privileges",
                    "--exit-on-error",
                    "--single-transaction",
                    "--host",
                    str(socket),
                    "--dbname",
                    name,
                    str(seed_path.parent / "snapshot.dump"),
                ],
                check=True,
            )
            verify_database(admin, name, oid)
            restored = True
            yield (
                make_conninfo("", host=str(socket), dbname=name, connect_timeout=5),
                {"name": name, "oid": oid, "socket": str(socket), "retained": retain},
            )
        finally:
            if not (retain and restored):
                retire_database(admin, name, (oid,))


class SundayAssimilation(ControlledAssimilation):
    def __init__(self, *, continue_inquiry):
        super().__init__()
        self.continue_inquiry = continue_inquiry
        self.observations = []
        self.interpretations = []

    def interpret_ask_turn(self, *, message, context):
        assert message == SUNDAY_ASK
        decision = AskTurnIntent.model_validate(interpret_sunday_ask(context))
        self.interpretations.append(decision.model_dump(mode="json"))
        return decision

    def deliberate(self, request):
        response = super().deliberate(request)
        if request.mode != RunMode.ASSIMILATE:
            return response
        handles = request.context.trigger.evidence_handles
        (source,) = (entry for entry in request.context.visible_evidence if entry.handle in handles)
        self.observations.append(source.content)
        matched = f"Matched Finance reporting cutoff: {SUNDAY_CUTOFF}" in source.content
        incomplete = next(
            (line for line in source.content.splitlines() if "Finance coverage is unknown" in line),
            None,
        )
        if not (self.continue_inquiry and (matched or incomplete)):
            return response
        (inquiry,) = request.activated_investigations
        working_state = (
            "The matched 13 December 17:00 Kathmandu review recorded NPR 210,000 in bank "
            "allocations, NPR 1,550,000 overdue, and no allocation since the promise baseline. "
            "It does not establish whether a transfer occurred outside those allocations."
            if matched
            else f"{incomplete} The available Finance records do not verify the promised transfer."
        )
        decision = ContinueInvestigationCall(
            investigation=inquiry.handle,
            reason="This dated Finance observation refines what can be verified for the invoice.",
            evidence_handles=(source.handle,),
            working_state=working_state,
            next_needed="Obtain bank transaction evidence and any later Tamarind account contact.",
        )
        return SemanticTurnResponse(calls=(*response.calls, decision))


class SundayLearning:
    """Exercise the native worker with authored outputs over its actual changed State."""

    def __init__(self, *, settle_inquiry):
        self.settle_inquiry = settle_inquiry
        self.discoveries = []
        self.settlements = []

    def run_learning_pass_with_tools(self, request, select, prepare, **_options):
        self.discoveries.append([entry.entry_version_id for entry in request.frontier_entries])
        current = [
            entry
            for entry in request.frontier_entries
            if f"Matched Finance reporting cutoff: {SUNDAY_CUTOFF}" in entry.statement
        ]
        if not current or not self.settle_inquiry:
            select(LearningDiscoveryOutput())
            return
        (inquiry,) = request.resumable_investigations
        self.settlements.append(inquiry.investigation_id)
        ids = select(
            LearningDiscoveryOutput(
                seeds=(
                    LearningSeedProposal(
                        ordinal=1,
                        hypothesis=inquiry.question,
                        focus_object_ids=inquiry.focus_object_ids,
                        why_useful="Reassess the existing inquiry against the matched exports.",
                        source_entry_version_ids=tuple(
                            sorted(entry.entry_version_id for entry in current)
                        ),
                        resume_investigation_id=inquiry.investigation_id,
                    ),
                )
            )
        )
        (identifier,) = ids
        tool = prepare(identifier)
        context = tool.current()
        refs = {entry.entry_version_id for entry in current}
        settled = all("NPR 0 in overdue balance" in entry.statement for entry in current)
        reason = (
            "The matched Sunday Finance exports show the promised NPR 1,550,000 posted "
            "after the baseline and NPR 0 remaining for Tamarind T-940."
            if settled
            else "The Sunday Finance exports show no further allocation for Tamarind T-940. "
            "NPR 1,550,000 remains outstanding. The delay's cause is still unknown."
        )
        output = fixture_output(
            context,
            decision="investigation",
            reason=reason,
            grounding_trajectory_ids=tuple(t.trajectory_id for t in context.trajectories),
            basis_entry_version_ids=tuple(sorted(refs)),
            proposal=LearningProposal(
                text=inquiry.question,
                resolution_test="Obtain a later matched T-940 posting or a fresh dealer update.",
            ),
        )
        if settled:
            output = output.model_copy(
                update={"decision": "resolve_investigation", "proposal": None}
            )
        tool.explain(reason)
        context = tool.current()
        decoded, issues = decode_learning_effect(
            {"result": native_effect(output, context)}, context
        )
        assert decoded is not None and not issues, issues
        tool.submit(decoded)


async def wait_for(label, read, *, seconds=90):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if value := await read():
            return value
        await asyncio.sleep(0.2)
    raise TimeoutError(f"Background activity did not reach {label}")


def sunday_inquiry_attribution(connect, inquiry, source_id, state_ids, attempts):
    """Require a durable author and a completed background review of the exact new State."""
    inquiry_id = inquiry["investigation_id"]
    resolved = inquiry["status"] == "resolved"
    expected_effect = "resolved" if resolved else "keep_open"
    expected_seed = "inquiry_resolved" if resolved else "investigation"
    attempts_by_run = {attempt["learning_run_id"]: attempt for attempt in attempts}
    with connect() as connection:
        (last_effect, effect_kind, support) = connection.execute(
            "SELECT last_effect_run,last_effect_disposition,state_evidence_ids "
            "FROM semantic_runs.investigations WHERE tenant_id=%s AND investigation_id=%s",
            (str(TENANT), inquiry_id),
        ).fetchone()
        assert effect_kind == expected_effect and source_id in support, (last_effect, support)
        reviews = connection.execute(
            """
            SELECT batch.learning_run_id, batch.model_request,
                   batch.terminal_outcome->>'disposition'
            FROM semantic_runs.background_learning_jobs job
            JOIN semantic_runs.learning_batches batch
              ON (batch.tenant_id,batch.learning_run_id)=(job.tenant_id,job.job_id)
            JOIN semantic_runs.learning_passes pass
              ON (pass.tenant_id,pass.learning_run_id)=(batch.tenant_id,batch.learning_run_id)
            WHERE job.tenant_id=%s AND batch.learning_run_id=ANY(%s) AND
              job.status='completed' AND batch.status='completed' AND pass.status='completed'
              AND batch.provider_calls>0
            """,
            (str(TENANT), list(attempts_by_run)),
        ).fetchall()
        reviews = [
            (run, request, disposition)
            for run, request, disposition in reviews
            if state_ids and state_ids <= set(request["new_entry_version_ids"])
        ]
        assert reviews, "No completed background Learning pass reviewed the exact new State"
        seed = connection.execute(
            "SELECT learning_run_id,seed_id,terminal_outcome "
            "FROM semantic_runs.learning_seeds "
            "WHERE tenant_id=%s AND semantic_run_id=%s AND status='completed'",
            (str(TENANT), last_effect),
        ).fetchone()
        if seed is not None:
            run, seed_id, outcome = seed
            assert any(review[0] == run for review in reviews), seed
            assert outcome["disposition"] == expected_seed, outcome
            assert inquiry_id in outcome["investigation_ids"], outcome
            assert outcome in attempts_by_run[run]["seed_outcomes"], outcome
            return {
                "author": "learning",
                "semantic_run_id": last_effect,
                "learning_run_id": run,
                "seed_id": seed_id,
                "source_id": source_id,
            }
        assimilation = connection.execute(
            """
            SELECT job.event_id, run.terminal_outcome->'investigation_receipt',
                   run.investigation_context, workflow.retrieval_snapshot, response.response_json
            FROM workflow_assimilation.jobs job
            JOIN semantic_runs.runs run USING (tenant_id,semantic_run_id)
            JOIN workflow_assimilation.attempts workflow
              ON (workflow.tenant_id,workflow.event_id,workflow.attempt_number)
                 =(job.tenant_id,job.event_id,job.current_attempt)
            JOIN LATERAL (
                SELECT response_json FROM semantic_runs.attempts a
                WHERE (a.tenant_id,a.semantic_run_id)=(run.tenant_id,run.semantic_run_id)
                  AND a.status='completed'
                ORDER BY attempt_number DESC LIMIT 1
            ) response ON true
            WHERE job.tenant_id=%s AND job.semantic_run_id=%s AND job.evidence_id=%s
              AND job.status='complete' AND workflow.status='complete'
              AND run.mode='assimilate' AND run.status='completed'
              AND EXISTS (
                SELECT 1 FROM semantic_runs.object_local_state_entry_versions entry
                JOIN semantic_runs.object_local_state_effects effect
                  ON (effect.tenant_id,effect.effect_id)=(entry.tenant_id,entry.formation_effect_id)
                WHERE entry.tenant_id=job.tenant_id AND effect.semantic_run_id=job.semantic_run_id
                  AND entry.entry_version_id=ANY(%s)
                  AND job.evidence_id=ANY(entry.basis_evidence_ids)
              )
            """,
            (str(TENANT), last_effect, source_id, sorted(state_ids)),
        ).fetchone()
        effect_key = "resolved_investigation_ids" if resolved else "kept_open_investigation_ids"
        assert assimilation and inquiry_id in assimilation[1][effect_key], last_effect
        event_id, _, activation, snapshot, response = assimilation
        (issued,) = [
            item for item in activation["records"] if item["investigation_id"] == inquiry_id
        ]
        primary_evidence = make_run_handle(
            TENANT,
            RetrievalSnapshot.model_validate_json(json.dumps(snapshot)),
            HandleKind.EVIDENCE,
            source_id,
        )
        decision_type = ResolveInvestigationCall if resolved else ContinueInvestigationCall
        (decision,) = [
            item
            for item in SemanticTurnResponse.model_validate_json(json.dumps(response)).calls
            if isinstance(item, decision_type)
            and item.investigation.token == issued["handle"]["token"]
            and primary_evidence in item.evidence_handles
        ]
        if isinstance(decision, ContinueInvestigationCall):
            assert decision.working_state == inquiry["working_state"], decision
            assert decision.next_needed == inquiry["next_needed"], decision
        return {
            "author": "assimilation",
            "semantic_run_id": last_effect,
            "event_id": event_id,
            "source_id": source_id,
            "investigation_id": inquiry_id,
            "learning_reviews": {run: disposition for run, _, disposition in reviews},
        }


async def run_scenario(connect, directory, scenario, seed, checkpoint, *, providers=None):
    """Signed records are the only stimuli. Both finite workers run from startup."""
    clock = Clock()
    clock.set(SATURDAY_CLOCK)
    settings = RuntimeSettingsService(
        directory / "sunday-settings.json", TENANT, lambda _: False, defaults=SETTINGS
    )
    matched = scenario == "sunday-paid"
    semantic = providers.semantic if providers else SundayAssimilation(continue_inquiry=not matched)
    learning = providers.learning if providers else SundayLearning(settle_inquiry=matched)
    host = mount(connect, directory, semantic, clock, learning, settings, human_learning=True)
    principal = host.principals[OWNER]
    company = host.policies[OWNER].capability_provider_object_id
    ceo, finance, importer, sales, outsider = [
        await host.session(role, shaurya_workspace=True, company_ask_reader=role == CEO)
        for role in (CEO, OWNER, IMPORTER, SALES, OUTSIDER)
    ]
    actors = {CEO: ceo, OWNER: finance, SALES: sales, OUTSIDER: outsider}
    location = seed["cold"]["read_path"]
    reply_path = f"/api/evidence/{seed['reply_id']}"
    with connect() as connection:
        (subscription,) = connection.execute(
            "SELECT subscription_id FROM tool_execution.staff_case_subscriptions "
            "WHERE tenant_id=%s AND principal_id=%s",
            (str(TENANT), OWNER),
        ).fetchone()
        initial_routes = connection.execute(
            "SELECT source_instance_id,status,count(*) FROM evidence.document_route_outbox "
            "WHERE tenant_id=%s GROUP BY 1,2 ORDER BY 1,2",
            (str(TENANT),),
        ).fetchall()

    async def read_inboxes():
        return {
            role: {
                "work": await inbox(session),
                "learning": (await session("GET", HUMAN_QUESTIONS))[0]["items"],
            }
            for role, session in actors.items()
        }

    before, _ = await ceo("GET", location)
    original, _ = await ceo("GET", reply_path)
    old_case = await case_at(finance, subscription)
    (previous_inquiry,) = before["inquiries"]
    baseline_inboxes = await read_inboxes()
    checkpoint(
        "baseline",
        {
            "understanding": before,
            "original": original,
            "case": old_case,
            "inboxes": baseline_inboxes,
            "queued_documents": initial_routes,
            "subscription_id": subscription,
            "read_path": location,
            "reviewed_config": host.reviewed.config.model_dump(mode="json"),
            "reviewed_policy": host.reviewed.policy.model_dump(mode="json"),
            "ceo_policy": host.policies[CEO].model_dump(mode="json"),
            "mailbox_members": sorted(host.mailbox.members),
        },
    )
    assert before == seed["cold"]["understanding"] and original == seed["cold"]["original"]
    assert old_case == seed["case"]
    assert not any(items for inboxes in baseline_inboxes.values() for items in inboxes.values())
    await outsider("GET", location, status=403)
    await outsider("GET", reply_path, status=(403, 404))

    automation = []

    def admit_assimilation(actor, source):
        if actor != principal or source != STAFF_COLLECTIONS_SOURCE:
            raise PermissionError(
                "Sunday Assimilation is limited to the restored exact invoice lane"
            )
        if providers:
            providers.admit_background("assimilation")

    def admit_learning(actor):
        if actor != principal:
            raise PermissionError("Sunday Learning needs the restored Finance writer")
        if providers:
            providers.admit_background("learning")

    work = FiniteWorkLoop(
        host.work,
        principal,
        seconds=WORKER_SECONDS,
        join_timeout=190,
        document_sources=(STAFF_COLLECTIONS_SOURCE,),
        assimilation_admission=admit_assimilation,
    )
    intelligence = PilotAutomationLoop(
        host.runtime,
        principal,
        AUTOMATION,
        authorized=True,
        record=automation.append,
        learning_owner_object_id=company,
        learning_admission=admit_learning,
    )
    waiting = WORKER_SECONDS if providers else 220
    work.start()
    intelligence.start()
    background_error = None
    try:
        clock.set(SUNDAY_CLOCK)
        aging = await accept_sunday_aging(host, importer)

        async def observed_incomplete():
            manifest = host.work.staff_cases.collection_evidence.current(principal, DEALER, INVOICE)
            if manifest is None:
                return None
            (section,) = manifest.sections
            item = host.runtime.evidence.get(principal.tenant_id, section.evidence_id, principal)
            if item:
                content = item.candidate.content
                if SUNDAY_CUTOFF in content and aging["evidence_id"] in content:
                    return content

        missing = await wait_for(
            "a native Sunday observation while only aging is current",
            observed_incomplete,
            seconds=waiting,
        )
        before_bank = await case_at(finance, subscription)
        aging_inboxes = await read_inboxes()
        interim, _ = await ceo("GET", location)
        checkpoint(
            "aging_only",
            {
                "original": aging,
                "observation": missing,
                "case": before_bank,
                "inboxes": aging_inboxes,
                "understanding": interim,
            },
        )
        assert before_bank["status"] == "unknown" and before_bank["value"] is None
        assert before_bank["progress"]["posted"] is None and "coverage is unknown" in missing
        assert interim["inquiries"] == before["inquiries"]
        assert not any(items for inboxes in aging_inboxes.values() for items in inboxes.values())

        bank = await accept_sunday_bank(host, importer, matched=matched)
        checkpoint("accepted_pair", {"aging": aging, "bank": bank})
        originals = await exact_sunday_originals(ceo, outsider, aging, bank, matched=matched)

        async def current_observation():
            manifest = host.work.staff_cases.collection_evidence.current(principal, DEALER, INVOICE)
            if manifest is None:
                return None
            (section,) = manifest.sections
            evidence_id = str(section.evidence_id)
            source, _ = await ceo("GET", f"/api/evidence/{evidence_id}")
            if f"Matched Finance reporting cutoff: {SUNDAY_CUTOFF}." not in source["content"]:
                return None
            if not all(ref["evidence_id"] in source["content"] for ref in (aging, bank)):
                return None
            return evidence_id, source

        source_id, source = await wait_for(
            "the matched invoice observation",
            current_observation,
            seconds=waiting,
        )
        await outsider("GET", f"/api/evidence/{source_id}", status=(403, 404))
        checkpoint("matched_observation", {"source": source, "path": f"/api/evidence/{source_id}"})

        def observed_state():
            with connect() as connection:
                return connection.execute(
                    "SELECT entry_version_id,object_id,statement,learning_sequence FROM "
                    "semantic_runs.object_local_state_entry_versions "
                    "WHERE tenant_id=%s AND formation_mode='observed' "
                    "AND %s=ANY(basis_evidence_ids) ORDER BY entry_version_id",
                    (str(TENANT), source_id),
                ).fetchall()

        async def reviewed_sunday():
            if intelligence.last["status"] in {"failed", "needs_attention"}:
                raise RuntimeError(f"Learning stopped: {intelligence.last}")
            states = observed_state()
            if not states:
                return None
            reviewed = [
                attempt
                for tick in automation
                for attempt in tick.get("learning", {}).get("passes", ())
                if attempt.get("through_learning_sequence", 0) >= max(s[3] for s in states)
            ]
            if reviewed:
                return states, reviewed

        states, attempts = [], []
        try:
            states, attempts = await wait_for(
                "native Learning receipt covering the current matched Finance evidence",
                reviewed_sunday,
                seconds=waiting,
            )
        except Exception as error:
            background_error = error
            states = observed_state()

        new_case = await case_at(finance, subscription)
        new_work = assert_sunday_case(new_case, old_case, aging, bank, matched=matched)

        async def observed_work():
            with connect() as connection:
                frames = connection.execute(
                    "SELECT frame_json FROM tool_execution.work "
                    "WHERE tenant_id=%s AND principal_id=%s AND work_id=ANY(%s)",
                    (str(TENANT), OWNER, new_work),
                ).fetchall()
            for (payload,) in frames:
                frame = json.loads(payload) if isinstance(payload, str) else payload
                if frame["status"] in {"waiting", "needs_attention", "failed", "completed"}:
                    return {
                        "work_id": frame["request"]["command_id"],
                        "status": frame["status"],
                        "results": [
                            {
                                "tool": result["tool"],
                                "status": result["status"],
                                "feedback": result["feedback"],
                            }
                            for result in frame["results"]
                        ],
                    }
            return None

        work_receipt = (
            await wait_for("the separate Sales Work outcome", observed_work, seconds=waiting)
            if new_work
            else None
        )
        after, _ = await ceo("GET", location)
        ((_, support),) = host.runtime.investigations.read_current_with_state_evidence(
            host.principals[CEO],
            (seed["inquiry_id"],),
        )
        questions = await read_inboxes()
        ceo_original, _ = await ceo("GET", reply_path)
        checkpoint(
            "after",
            {
                "understanding": after,
                "case": new_case,
                "inboxes": questions,
                "original": ceo_original,
                "finance_originals": originals,
                "new_assimilated_state": states,
                "reconsideration": attempts,
                "authorized_reconsideration_sources": support,
                "work_receipt": work_receipt,
                "background_error": str(background_error) if background_error else None,
                "read_path": location,
                "clock": clock.now().isoformat(),
            },
        )
    finally:
        work.stopping.set()
        intelligence.close(timeout=190)
        work.close()
        checkpoint(
            "automation",
            {
                "events": automation,
                "work_stopped": not work.thread.is_alive(),
                "learning_stopped": not intelligence.thread.is_alive(),
            },
        )

    async def submit(*args, **kwargs):
        return await send_ask(
            *args, **kwargs, record_response=lambda response: checkpoint("ask_response", response)
        )

    ask_error = None
    ask_receipt = None
    try:
        ask_receipt = await verify_sunday_ceo(
            ceo,
            outsider,
            subscription=subscription,
            aging=aging,
            bank=bank,
            matched=matched,
            submit=submit,
        )
        checkpoint("ask", ask_receipt)
    except Exception as error:
        ask_error = error
        checkpoint("ask_failure", {"type": type(error).__name__, "description": str(error)})
    if not providers:
        checkpoint(
            "native_demand",
            {
                "assimilation": semantic.observations,
                "learning_discovery": learning.discoveries,
                "learning_settlement": learning.settlements,
                "ask_interpretation": semantic.interpretations,
            },
        )
    reopened = mount(connect, directory, NoModel(), clock, settings=settings, human_learning=True)
    cold_ceo = await reopened.session(CEO, shaurya_workspace=True, company_ask_reader=True)
    cold_understanding, _ = await cold_ceo("GET", location)
    cold_original, _ = await cold_ceo("GET", reply_path)
    cold_ask = await reopen_sunday_ceo(cold_ceo, outsider, ask_receipt) if ask_receipt else None
    checkpoint(
        "cold",
        {
            "understanding": cold_understanding,
            "original": cold_original,
            "read_path": location,
            "ceo": cold_ask,
            "profile": {
                "reviewed_config": host.reviewed.config.model_dump(mode="json"),
                "reviewed_policy": host.reviewed.policy.model_dump(mode="json"),
                "ceo_policy": host.policies[CEO].model_dump(mode="json"),
                "semantic_config": host.runtime.config.model_dump(mode="json"),
                "clock": clock.now().isoformat(),
                "mailbox_channel": host.mailbox.channel,
                "mailbox_members": sorted(host.mailbox.members),
                "staff_display_names": {
                    member: host.mailbox.display_name(member)
                    for member in sorted(host.mailbox.members)
                },
            },
        },
    )
    assert cold_understanding["inquiries"] == after["inquiries"], cold_understanding
    assert cold_understanding["inquiry_sources"] == after["inquiry_sources"], cold_understanding
    assert cold_original == original
    if background_error:
        raise background_error
    (inquiry,) = after["inquiries"]
    assert inquiry != previous_inquiry and inquiry["investigation_id"] == seed["inquiry_id"], (
        inquiry
    )
    assert inquiry["status"] == ("resolved" if matched else "open"), inquiry
    assert bool(inquiry["next_needed"]) is not matched, inquiry
    assert source_id in support, support
    checkpoint(
        "inquiry_attribution",
        sunday_inquiry_attribution(
            connect, inquiry, source_id, {state[0] for state in states}, attempts
        ),
    )
    assert ceo_original == original
    assert any(
        item["evidence_id"] == seed["reply_id"]
        for item in after["inquiry_sources"].get(seed["inquiry_id"], ())
    ), after["inquiry_sources"]
    assert all(not value["learning"] for value in questions.values()), questions
    assert all(not value["work"] for role, value in questions.items() if role != SALES), questions
    sales_work = questions[SALES]["work"]
    if work_receipt is None:
        assert not sales_work
    elif work_receipt["status"] == "needs_attention":
        assert not sales_work and any(
            item["tool"]["tool_id"] == "staff.question.send"
            and item["status"] == "rejected"
            and item["feedback"]["code"] == "destination_denied"
            for item in work_receipt["results"]
        ), work_receipt
    else:
        assert work_receipt["status"] == "waiting", work_receipt
        (sales_question,) = sales_work
        assert (
            sales_question["recipient"] == SALES
            and sales_question["case_id"] == new_case["case_id"]
        )
    assert len({item["investigation_id"] for item in after["inquiries"]}) == 1, after["inquiries"]
    if ask_error:
        raise ask_error
    return dict.fromkeys(CHECKS, True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    operation = parser.add_mutually_exclusive_group(required=True)
    operation.add_argument("--prepare-seed-from", type=Path)
    operation.add_argument("--seed", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--scenario", choices=SCENARIOS)
    parser.add_argument("--pg-socket", type=Path, default=Path("/tmp"))
    parser.add_argument("--native-proof", type=Path)
    parser.add_argument("--audit-proof", type=Path)
    parser.add_argument("--allowance")
    args = parser.parse_args()
    os.umask(0o077)
    if args.prepare_seed_from:
        prepare_seed(args.prepare_seed_from.resolve(), args.output.resolve())
        return
    if not args.scenario:
        parser.error("Choose one Sunday branch per isolated run")
    live = args.allowance is not None
    if live and (
        args.allowance != ALLOWANCES[args.scenario] or not args.native_proof or not args.audit_proof
    ):
        parser.error("Live requires the exact scenario allowance and both passing proofs")
    if not live and (args.native_proof or args.audit_proof):
        parser.error("Use both proofs only with an explicit live allowance")
    if not live:
        sys.addaudithook(_deny_remote)
    processes = (
        nullcontext()
        if live
        else patch.object(subprocess, "Popen", _provider_free_popen(subprocess.Popen))
    )
    with processes:
        run_qualified(args, live=live)


def run_qualified(args, *, live):
    seed_path, socket = args.seed.resolve(strict=True), args.pg_socket.resolve(strict=True)
    if not socket.is_dir() or "," in str(socket):
        raise PermissionError("Use one local PostgreSQL Unix socket directory")
    seed = checked_seed(seed_path)
    migrations = load_migration_bundle(MIGRATIONS)
    configuration = {
        "seed_sha256": sha(seed_path),
        "migration_set_digest": migrations.migration_set_digest,
        "settings": SETTINGS.model_dump(mode="json"),
        "clock": SUNDAY_CLOCK,
        "source_instance": str(STAFF_COLLECTIONS_SOURCE),
        "ask_questions": [SUNDAY_ASK],
        "required_lanes": ["assimilation", "learning", "interpretation"],
    }

    def fingerprint():
        return qualification_scope(args.scenario, socket, configuration)

    scope = fingerprint()
    output = args.output.resolve()
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    path = output / "evidence.json"
    evidence = {"checkpoints": {}, "checks": {}}
    providers = None
    status, usage = "failed", {"physical_calls": 0}

    def checkpoint(name, value):
        evidence["checkpoints"][name] = value
        write_json(path, evidence)

    try:
        if live:
            providers = ScenarioProviders(
                output,
                args.native_proof,
                args.audit_proof,
                fingerprint,
                CHECKS,
                scenario=args.scenario,
                allowance=args.allowance,
                required_checkpoints=CHECKPOINTS,
            )
        installation = output / "installation"
        shutil.copytree(seed_path.parent / "installation", installation)
        if seed["installation_sha256"] != installation_digest(installation):
            raise PermissionError("The restored installation does not match the signed snapshot")
        with restored_database(seed_path, socket, retain=live) as (url, database):
            evidence["database"] = database | {"installation": str(installation)}
            write_json(path, evidence)
            with psycopg.connect(url) as clone:
                verify_database(clone, database["name"], database["oid"])
                history = (
                    "SELECT component,migration_id,checksum "
                    "FROM fyralis_migrations.applied_migrations"
                )
                before = set(clone.execute(history).fetchall())
                apply_migrations(clone, migrations)
                after = set(clone.execute(history).fetchall())
            checkpoint(
                "restored_migrations",
                {
                    "database": database["name"],
                    "oid": database["oid"],
                    "migration_set_digest": migrations.migration_set_digest,
                    "new_migrations": sorted(after - before),
                },
            )
            with ConnectionPool(url, min_size=2, max_size=8, reset=reset_pool_connection) as pool:
                evidence["checks"] = asyncio.run(
                    run_scenario(
                        pool.connection,
                        installation,
                        args.scenario,
                        seed,
                        checkpoint,
                        providers=providers,
                    )
                )
        assert scope == fingerprint(), "Sunday qualification inputs changed during the run"
        if providers:
            providers.assert_settled()
        status = "passed"
    except Exception as error:
        evidence["failure"] = {"type": type(error).__name__, "description": str(error)}
        raise
    finally:
        if providers:
            usage = providers.usage()
            providers.close()
            evidence["model_receipts"] = {
                file.name: sha(file) for file in sorted((output / "model").glob("call-*.json"))
            }
        write_json(path, evidence)
        write_json(
            output / "result.json",
            {
                "kind": args.scenario,
                "status": status,
                "scope": scope,
                "usage": usage,
                "physical_calls": usage["physical_calls"],
                "evidence_sha256": sha(path),
            },
        )


if __name__ == "__main__":
    main()
