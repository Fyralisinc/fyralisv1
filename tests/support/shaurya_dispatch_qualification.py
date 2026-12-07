"""Qualify one signed Dispatch receiving cycle using the installed background workers."""

from __future__ import annotations

import argparse
import asyncio
import os
import shutil
import subprocess
import sys
from contextlib import ExitStack, nullcontext
from pathlib import Path
from unittest.mock import patch

from psycopg_pool import ConnectionPool

import fyralis
from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.human_inquiry_qualification import HumanInquiryDispatchGate
from fyralis.app.pilot_worker import PilotAutomationLoop
from fyralis.app.runtime_settings import (
    AssimilationSettings,
    AutomationSettings,
    RuntimeSettings,
    RuntimeSettingsService,
)
from fyralis.app.staff_preset_runtime import StaffPresetInputs
from fyralis.app.staff_workflow_evidence import (
    STAFF_WORKFLOW_RECORD_SOURCE,
    staff_workflow_record_reference,
)
from fyralis.foundation import RunId
from fyralis.semantic_loop import SemanticExecutionConfig
from fyralis.tools import PostgresToolAuthority
from scripts.company_work_preview import FiniteWorkLoop
from scripts.serve_company_preview import NoModel
from scripts.serve_shaurya_demo import isolated_database
from tests.conftest import _provider_free_popen
from tests.support.jagadamba_photo_rehearsal import _deny_remote
from tests.support.shaurya_dispatch_rehearsal import (
    CASE_KEY,
    COMPANY,
    DISPATCH,
    HUMAN_INBOX,
    OPEN_ASK,
    ORIGINALS,
    RECEIVER,
    RECEIVING,
    ROLE_NAMES,
    ROSTER_SOURCE,
    UPDATED_ASK,
    WORKSPACE,
    activate_dispatch,
    assert_no_dispatch_work,
    await_receiving_learning_question,
    dispatch_exports,
    inspect_dispatch,
    publish_reviewed_roles,
    sign_receiving_reply,
    upload_original,
)
from tests.support.shaurya_followon_live import (
    ALLOWANCES,
    RUN_WINDOW,
    ScenarioProviders,
    qualification_scope,
)
from tests.support.shaurya_tamarind_models import DispatchProof, sha, write_json
from tests.support.shaurya_tamarind_qualification import Clock
from tests.support.staff_workflow_host import IMPORTER, PREVIEW, TENANT, mount_staff_workflow_host

ROOT = Path(fyralis.__file__).resolve().parents[2]
SCENARIO = "dispatch-sequential"
OWNER, CEO, OUTSIDER = "operator", "ceo", "outside"
START_AT = "2026-12-08T08:55:00+05:45"
RECEIPT_AT = "2026-12-08T09:13:00+05:45"
AUTOMATION = AutomationSettings(
    enabled=True,
    learning_every_batches=2,
    learning_max_passes_per_cycle=1,
    run_work=False,
    run_learning=True,
    poll_seconds=1,
    lifetime_seconds=RUN_WINDOW,
)
SETTINGS = RuntimeSettings(
    automation=AUTOMATION,
    assimilation=AssimilationSettings(batch_size=1),
)
STAGES = ("opening", "delivery_denied", "issued", "reply", "reconsidered", "receipt", "cold")
CHECKS = frozenset(STAGES) | {"native_workers", "source_access", "one_employee", "delivery_denied"}


def _mount(connect, directory, clock, semantic, learning, *, intake=None, gate=None):
    settings = RuntimeSettingsService(
        directory / "settings.json",
        TENANT,
        lambda _principal: False,
        defaults=SETTINGS,
    )
    return mount_staff_workflow_host(
        connect,
        directory,
        clock=clock,
        ask_model=semantic,
        work_model=NoModel(),
        author_model=NoModel(),
        sources=tuple(ORIGINALS.values()),
        staff=(CEO, DISPATCH, RECEIVING, OUTSIDER),
        owner=OWNER,
        company_name=COMPANY,
        staff_channel="web",
        staff_display_names=ROLE_NAMES,
        workflow_evidence_readers=(CEO, RECEIVING),
        workflow_workspace_readers=(CEO,),
        understanding_readers=(OWNER, CEO),
        human_reporters=(OWNER, RECEIVING, DISPATCH),
        staff_workflow_presets={
            "dispatch": StaffPresetInputs.model_validate(
                {
                    "staff": {role: role for role in (DISPATCH, RECEIVING)},
                    "sources": {
                        name: {"resource_id": resource, "artifact_id": name}
                        for name, resource in ORIGINALS.items()
                    },
                }
            ),
        },
        semantic_config=SemanticExecutionConfig(
            provider_id="shaurya-dispatch-trial",
            model_version="gpt-6-sol",
            product_question=True,
        ),
        learning_model=learning,
        runtime_settings=settings,
        **(
            {
                "human_intake_model": intake,
                "human_processing_gate": gate,
                "human_processing_authorized": True,
            }
            if intake is not None
            else {}
        ),
    )


def _grant_originals(host, connect, role):
    importer, owner, reader = (host.principals[name] for name in (IMPORTER, OWNER, role))
    authority = PostgresToolAuthority(
        connect,
        can_manage=lambda p, tenant: p == importer and tenant == importer.tenant_id,
        publication_fence=host.work.authority.publication_fence,
    )
    grant = authority.grant(owner, PREVIEW)
    assert grant is not None
    authority.put_grant(
        importer,
        grant.model_copy(
            update={
                "grant_id": f"dispatch-{role}-original-preview",
                "principal_id": reader.principal_id,
                "resource_ids": frozenset(ORIGINALS.values()),
            }
        ),
        expected=authority.grant(reader, PREVIEW),
    )


async def _state_receipt(host, originals, *, seconds):
    """Observe the ordinary worker's committed State on this exact artifact pair."""
    principal = host.principals[OWNER]
    runtime = host.runtime
    reference = staff_workflow_record_reference(
        host.work.connection_id,
        "dispatch",
        tuple(originals[name] for name in ORIGINALS),
        CASE_KEY,
    )
    expected_ids = tuple(ref.evidence_id for ref in originals.values())
    async with asyncio.timeout(seconds):
        while True:
            subject = runtime.objects.resolve_source_reference(
                principal.tenant_id,
                reference,
                principal,
            )
            if subject is not None:
                snapshot = runtime.retrieval.freeze_snapshot(
                    principal.tenant_id,
                    principal,
                    RunId("read-dispatch-background-state"),
                )
                receipt = runtime.object_states.load(
                    principal.tenant_id,
                    principal,
                    snapshot,
                    (subject.object_id,),
                )
                for target in receipt.targets:
                    if target.current is None:
                        continue
                    for entry in target.current.active_entries:
                        for evidence_id in entry.basis_evidence_ids:
                            item = runtime.evidence.get(principal.tenant_id, evidence_id, principal)
                            if (
                                item is not None
                                and item.candidate.source_instance_id
                                == STAFF_WORKFLOW_RECORD_SOURCE
                                and all(ident in item.candidate.content for ident in expected_ids)
                            ):
                                return {
                                    "subject_object_id": str(subject.object_id),
                                    "state_entry_version_id": entry.entry_version_id,
                                    "observation_evidence_id": str(evidence_id),
                                }
            await asyncio.sleep(0.25)


async def _wait_for_reply(receiving, evidence_id, investigation_id, worker, *, seconds):
    """Read processing status; signed page requests cannot advance the inquiry."""
    async with asyncio.timeout(seconds):
        while True:
            result, _ = await receiving("GET", f"/api/human-reports/{evidence_id}/status")
            if result["status"] == "complete":
                assert result["review"]["investigation_id"] == investigation_id, result
                return result
            assert result["status"] == "pending", result
            assert worker.last["status"] not in {"needs_attention", "failed", "stopped"}, (
                worker.last
            )
            await asyncio.sleep(0.25)


async def _wait_for_register_review(host, issued, outcome, worker, *, seconds):
    """Read the durable Learning revision against the exact corrected observation."""
    inquiry_id = issued["investigation_id"]
    evidence_id = outcome["observation_evidence_id"]
    ceo = host.principals[CEO]
    async with asyncio.timeout(seconds):
        while True:
            (current,) = host.runtime.investigations.read_current_with_state_evidence(
                ceo,
                (inquiry_id,),
            )
            inquiry, support = current
            if inquiry.status != "unavailable" and evidence_id in support:
                return {"inquiry": inquiry.model_dump(mode="json"), "evidence_ids": list(support)}
            assert worker.last["status"] not in {"needs_attention", "failed", "stopped"}, (
                worker.last
            )
            await asyncio.sleep(0.25)


async def _wait_for_issued_question_id(connect, principal, worker, *, seconds):
    # The durable question can exist while its addressed staff reader lacks source authority.
    async with asyncio.timeout(seconds):
        while True:
            with connect() as conn:
                rows = conn.execute(
                    "SELECT question_id FROM semantic_runs.human_requests "
                    "WHERE tenant_id=%s AND state='open'",
                    (str(principal.tenant_id),),
                ).fetchall()
            if rows:
                ((question_id,),) = rows
                return question_id
            assert worker.last["status"] not in {"needs_attention", "failed", "stopped"}, (
                worker.last
            )
            await asyncio.sleep(0.25)


def _issued_investigation(connect, principal, question_id):
    with connect() as conn:
        (investigation_id,) = conn.execute(
            "SELECT investigation_id FROM semantic_runs.human_requests "
            "WHERE tenant_id=%s AND question_id=%s",
            (str(principal.tenant_id), question_id),
        ).fetchone()
    return investigation_id


async def _require_one_question(participants, receiving, issued=None):
    seen = {
        role: (await request("GET", HUMAN_INBOX))[0]["items"]
        for role, request in participants.items()
    }
    expected = {issued["question_id"]} if issued is not None else set()
    assert {item["question_id"] for item in seen[receiving]} == expected, seen
    assert all(not items for role, items in seen.items() if role != receiving), seen
    return seen


async def journey(
    connect,
    directory,
    models,
    gate,
    checkpoint,
    worker_record,
    *,
    ceo_verification,
):
    clock = Clock()
    clock.set(START_AT)
    host = _mount(
        connect,
        directory,
        clock,
        models.semantic,
        models.learning,
        intake=models.human_intake,
        gate=gate,
    )
    principal = host.principals[OWNER]
    company = host.policies[OWNER].capability_provider_object_id
    assert company is not None
    ceo_verification = ceo_verification(str(company))
    assert host.runtime.human_inquiry_worker is not None
    _grant_originals(host, connect, CEO)
    participants = {
        role: await host.session(role, shaurya_workspace=True, company_ask_reader=role == CEO)
        for role in (OWNER, CEO, DISPATCH, RECEIVING, OUTSIDER)
    }
    owner, ceo = participants[OWNER], participants[CEO]
    receiving, dispatch, outsider = (participants[role] for role in (RECEIVING, DISPATCH, OUTSIDER))
    importer = await host.session(IMPORTER)
    document_sources = (STAFF_WORKFLOW_RECORD_SOURCE, ROSTER_SOURCE)

    def admit_assimilation(actor, source):
        if actor != principal or source not in document_sources:
            raise PermissionError("Dispatch Assimilation requires the reviewed source and writer")
        models.admit_background("assimilation")

    def admit_learning(actor):
        if actor != principal:
            raise PermissionError("Dispatch Learning requires the reviewed writer")
        models.admit_background("learning")

    work = FiniteWorkLoop(
        host.work,
        principal,
        seconds=RUN_WINDOW,
        join_timeout=220,
        document_sources=document_sources,
        assimilation_admission=admit_assimilation,
    )
    learning = PilotAutomationLoop(
        host.runtime,
        principal,
        host.runtime.runtime_settings.active.settings.automation,
        authorized=True,
        record=worker_record,
        learning_owner_object_id=company,
        learning_admission=admit_learning,
    )
    with ExitStack() as workers:
        workers.callback(work.close)
        workers.callback(learning.close)
        work.start()
        learning.start()
        roster = publish_reviewed_roles(host, OWNER, CEO)
        originals = {
            name: await upload_original(host, importer, name, rows)
            for name, rows in dispatch_exports().items()
        }
        subscription = await activate_dispatch(owner)
        opening = await inspect_dispatch(
            owner, outsider, subscription, originals, signed_receipt=False
        )
        await assert_no_dispatch_work(owner, participants.values(), subscription)
        initial_state = await _state_receipt(host, originals, seconds=420)
        before = await ceo_verification.opening(ceo, outsider, opening, originals, initial_state)
        checkpoint(
            "opening",
            {
                "roster": roster.model_dump(mode="json"),
                "subscription_id": subscription,
                "workspace": opening,
                "state": initial_state,
                "ceo": before,
            },
        )

        question_id = await _wait_for_issued_question_id(connect, principal, learning, seconds=420)
        denied, _ = await receiving("GET", f"{HUMAN_INBOX}/{question_id}", status=403)
        empty = await _require_one_question(participants, RECEIVING)
        checkpoint(
            "delivery_denied", {"question_id": question_id, "response": denied, "inboxes": empty}
        )

        _grant_originals(host, connect, RECEIVING)
        actor = host.policies[RECEIVING].actor_object_id
        try:
            await receiving("GET", f"{HUMAN_INBOX}/{question_id}")
            issued = await await_receiving_learning_question(receiving, str(actor), seconds=30)
        except (AssertionError, TimeoutError) as failure:
            employee = host.principals[RECEIVING]
            try:
                host.runtime.human_inquiries.card(employee, question_id)
            except (LookupError, PermissionError) as cause:
                detail = str(cause)
            else:
                detail = "The exact card was readable but the signed inbox did not deliver it."
            (inquiry,) = host.runtime.investigations.read_current(
                employee,
                (issued_id := _issued_investigation(connect, principal, question_id),),
            )
            checkpoint(
                "delivery_after_grant_failed",
                {
                    "question_id": question_id,
                    "investigation_id": issued_id,
                    "signed_error": str(failure),
                    "authority": detail,
                    "investigation": inquiry.model_dump(mode="json"),
                },
            )
            raise
        assert issued["question_id"] == question_id, issued
        await receiving("GET", f"{WORKSPACE}?subscription_id={subscription}", status=403)
        delivery = await _require_one_question(participants, RECEIVING, issued)
        checkpoint("issued", {"question": issued, "inboxes": delivery})

        reply = await sign_receiving_reply(receiving, dispatch, issued)
        checkpoint("reply", reply)
        reconsidered = await _wait_for_reply(
            receiving,
            reply["evidence_id"],
            issued["investigation_id"],
            learning,
            seconds=600,
        )
        # A firsthand report does not change the signed acceptance register.
        still_open = await inspect_dispatch(
            owner,
            outsider,
            subscription,
            originals,
            signed_receipt=False,
        )
        assert still_open["record"] == opening["record"]
        acknowledged = await ceo_verification.reconsidered(
            ceo,
            outsider,
            initial_state,
            issued,
            reply,
            reconsidered,
        )
        checkpoint("reconsidered", {"processing": reconsidered, "ceo": acknowledged})

        clock.set(RECEIPT_AT)
        confirmed = dispatch_exports(signed_receipt=True)
        originals[RECEIVER] = await upload_original(
            host,
            importer,
            RECEIVER,
            confirmed[RECEIVER],
            previous=originals[RECEIVER].logical_revision,
        )
        corrected = await inspect_dispatch(
            owner,
            outsider,
            subscription,
            originals,
            signed_receipt=True,
        )
        outcome = await _state_receipt(host, originals, seconds=420)
        assert initial_state["subject_object_id"] == outcome["subject_object_id"]
        assert initial_state["observation_evidence_id"] != outcome["observation_evidence_id"]
        outcome["investigation"] = await _wait_for_register_review(
            host,
            issued,
            outcome,
            learning,
            seconds=420,
        )
        updated = await ceo_verification.updated(
            ceo, outsider, corrected, originals, outcome, issued
        )
        await assert_no_dispatch_work(owner, participants.values(), subscription)
        checkpoint("receipt", {"workspace": corrected, "state": outcome, "ceo": updated})

    assert learning.last["status"] == "stopped", learning.last
    final_inboxes = await _require_one_question(participants, RECEIVING)
    with connect() as connection:
        deliveries = connection.execute(
            "SELECT question_id FROM semantic_runs.human_requests WHERE tenant_id=%s",
            (str(principal.tenant_id),),
        ).fetchall()
    assert deliveries == [(issued["question_id"],)], deliveries
    frozen = _mount(connect, directory, clock, NoModel(), NoModel())
    reopened = await frozen.session(CEO, shaurya_workspace=True, company_ask_reader=True)
    cold = await ceo_verification.cold(reopened, outsider, updated, issued, reply)
    checkpoint(
        "cold",
        {
            "ceo": cold,
            "inboxes": final_inboxes,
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
    return dict.fromkeys(CHECKS, True)


def dispatch_scope(pg_socket: Path, human_inquiry_proof_sha256: str) -> dict:
    return qualification_scope(
        SCENARIO,
        pg_socket,
        {
            "ask_questions": [OPEN_ASK, UPDATED_ASK],
            "case": list(CASE_KEY),
            "roles": [OWNER, CEO, DISPATCH, RECEIVING, OUTSIDER],
            "originals": ORIGINALS,
            "clock": [START_AT, RECEIPT_AT],
            "runtime_settings": SETTINGS.model_dump(mode="json"),
            "human_inquiry_proof_sha256": human_inquiry_proof_sha256,
            "runner_sha256": sha(Path(__file__).resolve()),
            "derived_evidence_readers": [CEO, RECEIVING],
            "workspace_reader": CEO,
            "receiving_grant_after_denied_delivery": sorted(ORIGINALS.values()),
            "required_lanes": ["interpretation", "assimilation", "learning"],
        },
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--pg-socket", type=Path, default=Path("/tmp"))
    parser.add_argument("--human-inquiry-proof", type=Path, required=True)
    parser.add_argument("--native-proof", type=Path)
    parser.add_argument("--audit-proof", type=Path)
    parser.add_argument("--allowance", choices=(ALLOWANCES[SCENARIO],))
    parser.add_argument("--completed-sunday", type=Path, nargs=2)
    parser.add_argument("--retain-success", action="store_true")
    args = parser.parse_args()
    live = args.allowance is not None
    if live and not Path(__file__).resolve().is_relative_to(ROOT):
        parser.error("An external synthetic fixture permits provider-free execution only.")
    if not args.pg_socket.is_absolute() or "," in str(args.pg_socket):
        parser.error("Use one absolute local PostgreSQL Unix socket directory.")
    if live != all((args.native_proof, args.audit_proof, args.completed_sunday)) or (
        not live and any((args.native_proof, args.audit_proof, args.completed_sunday))
    ):
        parser.error("Live Dispatch requires native, Learning audit and both Sunday proofs.")

    os.umask(0o077)
    proof_path = args.human_inquiry_proof.resolve(strict=True)
    gate = HumanInquiryDispatchGate(proof_path, ROOT)
    gate()
    args.output = args.output.resolve()

    def fingerprint():
        return dispatch_scope(args.pg_socket, sha(proof_path))

    start = fingerprint()
    args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
    evidence_path = args.output / "evidence.json"
    receipt = {"checks": {}, "checkpoints": {}}
    usage = {"physical_calls": 0}
    failure = database = None
    status = "failed"
    models = None

    def checkpoint(name, value):
        receipt["checkpoints"][name] = value
        write_json(evidence_path, receipt)
        print(f"Verified Dispatch checkpoint {name}", flush=True)

    def record_worker(state):
        write_json(args.output / "worker-status.json", state)

    try:
        if live:
            models = ScenarioProviders(
                args.output,
                args.native_proof,
                args.audit_proof,
                fingerprint,
                CHECKS,
                scenario=SCENARIO,
                allowance=args.allowance,
                required_checkpoints=STAGES,
                completed_sunday=args.completed_sunday,
            )
        else:
            from types import SimpleNamespace

            from tests.support.shaurya_dispatch_fixtures import (
                DispatchFixtureAsk,
                DispatchFixtureLearning,
            )

            semantic = DispatchFixtureAsk()
            models = SimpleNamespace(
                semantic=semantic,
                human_intake=semantic,
                learning=DispatchFixtureLearning(),
                admit_background=lambda _lane: None,
            )
            sys.addaudithook(_deny_remote)

        from tests.support.shaurya_dispatch_ceo import DispatchCEO

        allowed_processes = (
            nullcontext()
            if live
            else patch.object(subprocess, "Popen", _provider_free_popen(subprocess.Popen))
        )
        with (
            allowed_processes,
            isolated_database(
                args.pg_socket,
                preserve_failure=live,
                preserve_success=live or args.retain_success,
            ) as url,
            ConnectionPool(url, min_size=2, max_size=8, reset=reset_pool_connection) as pool,
        ):
            with pool.connection() as connection:
                name, oid = connection.execute(
                    "SELECT datname, oid FROM pg_database WHERE datname=current_database()"
                ).fetchone()
                database = {
                    "name": name,
                    "oid": oid,
                    "socket": str(args.pg_socket.resolve()),
                    "installation": str(args.output / "installation"),
                    "retained": live,
                }
            receipt["checks"] = asyncio.run(
                journey(
                    pool.connection,
                    args.output / "installation",
                    models,
                    gate,
                    checkpoint,
                    record_worker,
                    ceo_verification=DispatchCEO,
                )
            )
        database["retained"] = live or args.retain_success
        assert start == fingerprint(), "Dispatch's source or scope changed during the run"
        if live:
            models.assert_settled()
            intake = models.usage()["human_intake_calls"]
            if not 0 < intake <= models.scope["human_intake_contacts"]:
                raise PermissionError("Dispatch must settle its bounded real human intake.")
        status = "passed"
    except BaseException as error:
        failure = {"type": type(error).__name__, "message": str(error)[:1500]}
        raise
    finally:
        if live and models is not None:
            usage = models.usage()
            models.close()
        write_json(evidence_path, receipt)
        write_json(
            args.output / "result.json",
            {
                "kind": SCENARIO,
                "status": status,
                "scope": start,
                "evidence_sha256": sha(evidence_path),
                "physical_calls": usage["physical_calls"],
                "usage": usage,
                "database": database,
                "failure": failure,
                "free_bytes_after_run": shutil.disk_usage(args.pg_socket).free,
            },
        )
    if not live:
        DispatchProof(
            args.output / "result.json",
            fingerprint,
            CHECKS,
            kind=SCENARIO,
            required_checkpoints=STAGES,
        )


if __name__ == "__main__":
    main()
