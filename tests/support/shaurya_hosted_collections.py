"""Private HTTPS Collections rehearsal using only local simulated records and adapters."""

import asyncio
import http.cookiejar
import json
import os
import secrets
import socket
import ssl
import subprocess
import sys
import threading
from contextlib import ExitStack, contextmanager
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, HTTPSHandler, ProxyHandler, Request, build_opener

import uvicorn
from psycopg_pool import ConnectionPool
from pydantic import SecretStr

from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.human_inquiry_qualification import CHECKS, HumanInquiryDispatchGate, source_files
from fyralis.app.runtime_settings import (
    AssimilationSettings,
    AutomationSettings,
    RuntimeSettings,
    RuntimeSettingsService,
)
from fyralis.app.staff_collections_evidence import staff_collection_reference
from fyralis.execution import AskTurnIntent
from fyralis.product import ProductGoalBrowserHttpApp
from fyralis.product.session import ProductOperatorRouter
from fyralis.semantic_loop import (
    InlineSearchQuestions,
    LearningDiscoveryOutput,
    SemanticExecutionConfig,
)
from fyralis.semantic_loop.belief_reconciliation import reconciliation_request
from fyralis.tools import PostgresToolAuthority
from scripts.company_host_config import CompanyOperator, CompanyOperators
from scripts.company_work_preview import FiniteWorkLoop
from scripts.serve_company_preview import compose_company_profile, preview_host
from scripts.serve_company_work_team import collections_workers, workflow_read_owners
from scripts.serve_shaurya_demo import isolated_database
from tests.capabilities.test_inquiry_loop import AnswerIntake
from tests.conftest import _provider_free_popen
from tests.support.jagadamba_photo_rehearsal import _deny_remote
from tests.support.shaurya_ceo_workflow_qualification import send_ask
from tests.support.shaurya_tamarind_blind_learning import (
    HELD_OUT_REPORTS,
    JOURNAL,
    ControlledAssimilation,
    configure_roster,
    publish_original,
)
from tests.support.shaurya_tamarind_qualification import (
    BANK,
    BANK_SOURCE,
    CASES,
    CEO,
    DEALER,
    FRIDAY_CUTOFF,
    IMPORTER,
    INVOICE,
    NOTES,
    NOTES_SOURCE,
    OPENING_CUTOFF,
    OUTSIDER,
    OWNER,
    PROMISE,
    SALES,
    Clock,
    activate,
    case_at,
    mount,
    publish_finance,
    upload,
)
from tests.support.staff_workflow_host import PREVIEW, TENANT
from tests.support.shaurya_tamarind_learning_live import _source_identity

ROOT = Path(__file__).resolve().parents[2]
HUMAN = "/api/human-questions"
WORKSPACE = "/api/work/staff-cases/workspace"
RELEASE = "shaurya-private-collections-rehearsal"
ASK = (
    "At the latest Finance cutoff, what is verified for Tamarind invoice T-940? "
    "Give the overdue balance and the bank postings supporting it."
)


class RehearsalAssimilation(ControlledAssimilation):
    def interpret_ask_turn(self, *, message, context):
        assert message == ASK
        (record,) = [
            row for row in context["workspace_records"] if tuple(row["key"]) == (DEALER, INVOICE)
        ]
        balance = next(row["value"] for row in record["cells"] if row["id"] == "overdue_balance")
        assert [row["posting"] for row in record["finance_postings"]] == ["TR-60", "TR-61"]
        return AskTurnIntent(
            route="workspace_data",
            reply=f"Tamarind T-940 has NPR {int(balance):,} overdue at the Finance cutoff. "
            "The accepted bank rows record TR-60 for NPR 210,000 and TR-61 for NPR 350,000.",
            workspace_record_refs=(record["ref"],),
        )


class RehearsalIntake(AnswerIntake):
    def propose_atomic_joint_batch(self, request, sources, search, lookup, current, **kwargs):
        if kwargs["repair_feedback"] is None:
            found = search(
                InlineSearchQuestions(
                    questions=(
                        "reviewed-tamarind-bank workspace",
                        "Tamarind T-940 Finance receipt latest bank allocations",
                    )
                )
            )
            workspace = {
                item.handle
                for item in found.search.results.visible_evidence
                if item.signal_type in {"workspace.artifact.custody", "workspace.directory.entry"}
            }
            assert workspace, "The reply search must retrieve native workspace evidence"
            packet = reconciliation_request(current(), identity_pending=True)
            assert workspace <= {item.handle for item in packet.evidence}
            assert packet.trigger_evidence_handles
        return super().propose_atomic_joint_batch(
            request, sources, search, lookup, current, **kwargs
        )


class RehearsalLearning:
    """Keep general discovery quiet. The admitted workflow need must issue the question."""

    def run_learning_pass_with_tools(self, _request, select, _prepare, **_options):
        select(LearningDiscoveryOutput())


@contextmanager
def tls_host(directory, make_app):
    cert, key = directory / "cert.pem", directory / "key.pem"
    with socket.create_server(("127.0.0.1", 0)) as listener:
        origin = f"https://127.0.0.1:{listener.getsockname()[1]}"
        app = make_app(origin)
        server = uvicorn.Server(
            uvicorn.Config(
                app,
                ssl_certfile=str(cert),
                ssl_keyfile=str(key),
                access_log=False,
                proxy_headers=False,
                log_level="warning",
                lifespan="on",
            )
        )
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]})
        thread.start()
        try:
            import time

            deadline = time.monotonic() + 15
            while not server.started and thread.is_alive() and time.monotonic() < deadline:
                time.sleep(0.03)
            if not server.started:
                raise RuntimeError("Private TLS staging listener did not start")
            yield origin, ssl.create_default_context(cafile=str(cert))
        finally:
            server.should_exit = True
            thread.join(15)


def https_request(origin, tls):
    client = build_opener(
        ProxyHandler({}),
        HTTPSHandler(context=tls),
        HTTPCookieProcessor(http.cookiejar.CookieJar()),
    )
    headers = {"Origin": origin}

    def send(method, path, payload, expected, raw):
        body = json.dumps(payload).encode() if payload is not None else None
        request = Request(
            origin + path,
            method=method,
            data=body,
            headers={**headers, "Content-Type": "application/json"},
        )
        try:
            response = client.open(request, timeout=15)
        except HTTPError as error:
            response = error
        with response:
            data = response.read()
            statuses = (expected,) if isinstance(expected, int) else expected
            assert response.status in statuses, (method, path, response.status, data)
            return (data if raw else json.loads(data)), response.headers

    async def signed(method, path, payload=None, *, status=200, raw=False):
        return await asyncio.to_thread(send, method, path, payload, status, raw)

    return headers, signed


async def signed_session(origin, tls, role, secrets_by_role):
    headers, signed = https_request(origin, tls)
    headers["Authorization"] = "Bearer " + secrets_by_role[role].get_secret_value()
    identity, _ = await signed("POST", "/api/session", status=201)
    assert identity["identity"]["principal_id"] == role and identity["release_id"] == RELEASE
    del headers["Authorization"]
    headers.update(
        {
            "X-Fyralis-CSRF": identity["csrf_token"],
            "X-Fyralis-Session-Context": identity["session_context"],
        }
    )
    return signed


async def wait_until(reader, *, worker, seconds=35):
    async with asyncio.timeout(seconds):
        while True:
            result = await reader()
            if result is not None:
                return result
            assert worker.last["status"] not in {"failed", "needs_attention", "stopped"}, (
                worker.last
            )
            await asyncio.sleep(0.25)


async def wait_for_source_routes(connect, worker):
    """Let the current simulated day finish before advancing its business clock."""

    async def idle():
        with connect() as conn:
            (waiting,) = conn.execute(
                """
                SELECT EXISTS (
                    SELECT 1 FROM evidence.document_route_outbox
                    WHERE tenant_id=%s AND source_instance_id=ANY(%s) AND status<>'published'
                    UNION ALL
                    SELECT 1 FROM evidence.route_outbox route
                    JOIN evidence.items item USING (tenant_id,evidence_id)
                    WHERE route.tenant_id=%s AND item.source_instance_id=ANY(%s)
                      AND route.status<>'published'
                )
                """,
                (str(TENANT), ["fyralis:staff-collections-case:v1", str(JOURNAL)]) * 2,
            ).fetchone()
        return True if not waiting else None

    await wait_until(idle, worker=worker)


def chrome_read(origin, secret, marker=None, pending=False):
    result = subprocess.run(
        ["node", str(Path(__file__).with_name("shaurya_hosted_collections_chrome.cjs"))],
        env={
            **os.environ,
            "FYRALIS_COLLECTIONS_ORIGIN": origin,
            "FYRALIS_COLLECTIONS_CEO_TOKEN": secret.get_secret_value(),
            "FYRALIS_COLLECTIONS_REPLY_MARKER": marker or "",
            "FYRALIS_COLLECTIONS_BALANCE_PENDING": "1" if pending else "",
        },
        capture_output=True,
        text=True,
        timeout=65,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip())
    return json.loads(result.stdout)


async def exercise(connect, directory, save, proof):
    clock = Clock()
    clock.set("2026-12-07T17:10:00+05:45")
    runtime_settings = RuntimeSettingsService(
        directory / "settings.json",
        TENANT,
        lambda _: False,
        defaults=RuntimeSettings(
            automation=AutomationSettings(
                enabled=True,
                learning_every_batches=1,
                poll_seconds=1,
                run_work=False,
                lifetime_seconds=210,
            ),
            assimilation=AssimilationSettings(batch_size=1),
        ),
    )
    models = RehearsalAssimilation()
    learning = RehearsalLearning()
    intake = RehearsalIntake()
    intake.company_name = "Shaurya Cement (synthetic Tamarind trial)"
    intake.no_state_change = True
    gate = HumanInquiryDispatchGate(proof, ROOT)
    host = mount(
        connect,
        directory / "profile",
        models,
        clock,
        learning,
        runtime_settings,
        human_learning=True,
        human_intake=intake,
        human_gate=gate,
    )
    configure_roster(host, connect)
    principal = host.principals[OWNER]
    company = host.policies[OWNER].capability_provider_object_id
    roster = CompanyOperators(
        shaurya_workspace=True,
        operators=tuple(
            CompanyOperator(policy=policy, secret_file=Path(role))
            for role, policy in host.policies.items()
        ),
    )
    configs = [
        host.reviewed.config if op.policy.principal == principal else None
        for op in roster.operators
    ]
    readers = workflow_read_owners(roster, configs)
    assert readers == {host.principals[CEO].principal_id: principal.principal_id}
    secrets_by_role = {role: SecretStr(secrets.token_urlsafe(36)) for role in host.policies}
    config = SemanticExecutionConfig(
        provider_id="provider-free", model_version="collections-staging"
    )
    separate_ceo = compose_company_profile(
        connect,
        models,
        host.policies[CEO],
        semantic_config=config,
        goal_gap_config=config,
    )

    def app_for(origin):
        profiles = tuple(
            (
                secret,
                ProductGoalBrowserHttpApp(
                    separate_ceo if role == CEO else host.runtime,
                    policy=host.policies[role],
                    bearer_secret=secret,
                    origin=origin,
                    require_session_context=True,
                    release_id=RELEASE,
                    operation_availability={"ask": role in (OWNER, CEO), "work": role == OWNER},
                    shaurya_workspace=True,
                    shaurya_morning_brief=role == CEO,
                    staff_questions=host.mailbox if role in host.mailbox.members else None,
                    workflow_read_cases=host.work.staff_cases
                    if host.principals[role].principal_id in readers
                    else None,
                ),
            )
            for role, secret in secrets_by_role.items()
        )
        return preview_host(
            ProductOperatorRouter(profiles),
            ROOT / "plugins/web/client/dist",
            work_writes=True,
            human_report_writes=True,
        )

    work, automatic = collections_workers(
        host.work,
        host.runtime,
        host.policies[OWNER],
        runtime_settings.active.settings.automation,
        admit=gate,
        record=lambda status: save("worker_status", status),
        join_timeout=20,
    )

    # The reviewed synthetic roster and close journal is a separate accepted input.
    def admit_journal(actor, source):
        assert actor == principal and source == JOURNAL
        gate()

    journal_worker = FiniteWorkLoop(
        host.work,
        principal,
        seconds=210,
        join_timeout=20,
        document_sources=(JOURNAL,),
        assimilation_admission=admit_journal,
    )

    with tls_host(directory, app_for) as (origin, tls), ExitStack() as workers:
        for worker in (work, journal_worker, automatic):
            workers.callback(worker.close)
            worker.start()
        _, anonymous = https_request(origin, tls)
        await anonymous("GET", WORKSPACE, status=401)
        await anonymous("GET", "/?view=morning-brief", raw=True)
        finance, ceo, sales, outsider, importer = [
            await signed_session(origin, tls, role, secrets_by_role)
            for role in (OWNER, CEO, SALES, OUTSIDER, IMPORTER)
        ]
        originals = await publish_finance(host, importer, OPENING_CUTOFF)
        await upload(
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
        publish_original(host, 0)
        subscription = await activate(finance)

        async def opened():
            status, _ = await finance("GET", CASES + "/" + subscription)
            return status["cases"][0] if len(status["cases"]) == 1 else None

        first = await wait_until(opened, worker=automatic)
        assert first["value"] == "1550000"
        await finance(
            "POST",
            f"{CASES}/{subscription}/{first['case_id']}/promise-review",
            {
                "logical_revision": 1,
                "row_number": 2,
            },
        )
        save("accepted_opening", {"case": first, "originals": originals})
        await wait_for_source_routes(connect, automatic)

        clock.set("2026-12-11T17:10:00+05:45")
        await publish_finance(host, importer, FRIDAY_CUTOFF, revision=1, bank=False)
        publish_original(host, 1)

        async def question():
            inbox, _ = await finance("GET", HUMAN)
            return inbox["items"] or None

        (card,) = await wait_until(question, worker=automatic)
        assert INVOICE in card["question"] and "bank allocation file" in card["question"]
        question_path = f"{HUMAN}/{card['question_id']}"
        await sales("GET", question_path, status=(403, 404))
        await outsider("GET", question_path, status=(403, 404))
        source = host.runtime.objects.resolve_source_reference(
            TENANT,
            staff_collection_reference(DEALER, INVOICE),
            principal,
        )
        understanding_path = "/api/understanding?" + urlencode(
            {
                "owner_object_id": company,
                "subject_object_id": source.object_id,
            }
        )
        initial, _ = await ceo("GET", understanding_path)
        assert any(q["investigation_id"] == card["investigation_id"] for q in initial["inquiries"])
        assert (await case_at(finance, subscription))["status"] == "unknown"
        save("first_question", card)

        # Exercise the persisted effect of a background review rephrasing the same open need.
        alternate_wording = "Check the accepted bank allocation export at Friday's cutoff and review its matched amount."
        with connect() as connection:
            (effect_run,) = connection.execute(
                "UPDATE semantic_runs.investigations SET working_state=%s,next_needed=%s WHERE tenant_id=%s "
                "AND investigation_id=%s AND status='open' RETURNING last_effect_run",
                (
                    "The latest accepted Finance records leave the cutoff unverified.",
                    alternate_wording,
                    str(TENANT),
                    card["investigation_id"],
                ),
            ).fetchone()
        visible, _ = await finance("GET", HUMAN)
        assert [item["question_id"] for item in visible["items"]] == [card["question_id"]]
        inquiries = host.runtime.human_inquiries
        command = card["question_id"].split(":seed:", 1)[0]
        saved = inquiries._saved_requests(principal, command)
        assert saved is not None
        inquiries.requests.retire_unneeded(saved[1], card["investigation_id"], effect_run)
        after_review, _ = await finance("GET", HUMAN)
        assert [item["question_id"] for item in after_review["items"]] == [card["question_id"]]
        save(
            "question_preserved_after_review",
            {"question_id": card["question_id"], "next_needed": alternate_wording},
        )

        text, marker = HELD_OUT_REPORTS[OWNER]
        reply_path = question_path + "/replies"
        post = {"command_id": "private-staging-kiran-friday", "response_text": text}
        await sales("POST", reply_path, post, status=(403, 404))
        reply, _ = await finance("POST", reply_path, post)
        replay, _ = await finance("POST", reply_path, post)
        assert replay["replayed"] and replay["evidence_id"] == reply["evidence_id"]

        async def processed():
            result, _ = await finance("GET", f"/api/human-reports/{reply['evidence_id']}/status")
            assert result["status"] in {"pending", "complete"}, result
            return result if result["status"] == "complete" else None

        await wait_until(processed, worker=automatic, seconds=50)
        fresh_ceo = await signed_session(origin, tls, CEO, secrets_by_role)
        current, _ = await fresh_ceo("GET", understanding_path)
        (updated,) = [
            q for q in current["inquiries"] if q["investigation_id"] == card["investigation_id"]
        ]
        assert marker in updated["working_state"]
        original_path = f"/api/evidence/{reply['evidence_id']}"
        original, _ = await fresh_ceo("GET", original_path)
        assert original["content"] == text
        await outsider("GET", original_path, status=(403, 404))
        save("reply_update", {"reply": reply, "inquiry": updated, "original": original})

        await wait_for_source_routes(connect, automatic)
        clock.set("2026-12-12T08:55:00+05:45")
        save(
            "brief_before_bank",
            await asyncio.to_thread(
                chrome_read,
                origin,
                secrets_by_role[CEO],
                marker,
                True,
            ),
        )
        await upload(
            host,
            importer,
            BANK_SOURCE,
            BANK,
            [
                {
                    "account": DEALER,
                    "bill": INVOICE,
                    "posting": "TR-60",
                    "allocated_rupees": "210000",
                    "currency": "NPR",
                    "reporting_cutoff": FRIDAY_CUTOFF,
                },
                {
                    "account": DEALER,
                    "bill": INVOICE,
                    "posting": "TR-61",
                    "allocated_rupees": "350000",
                    "currency": "NPR",
                    "reporting_cutoff": FRIDAY_CUTOFF,
                    "posted_at": "2026-12-11T16:40:00+05:45",
                },
            ],
            expected_revision=1,
        )
        detail_path = WORKSPACE + "/collections?" + urlencode({"subscription_id": subscription})

        async def reconciled():
            case = await case_at(finance, subscription)
            return case if case["value"] == "1200000" else None

        case = await wait_until(reconciled, worker=automatic)
        await wait_for_source_routes(connect, automatic)
        clock.set("2026-12-12T08:55:00+05:45")
        detail, _ = await fresh_ceo("GET", detail_path)
        (record,) = [r for r in detail["domain"]["records"] if r["key"] == [DEALER, INVOICE]]
        balance = {cell["id"]: cell["value"] for cell in record["cells"]}
        assert balance["overdue_balance"] == "1200000" and balance["net_posted"] == "560000"
        assert detail["read_only"] and detail["finance_reporting_cutoff"] == FRIDAY_CUTOFF
        bank = next(ref for ref in record["source_refs"] if ref["artifact_id"] == BANK)
        assert bank["logical_revision"] == 2 and bank["row_numbers"] == [2, 3]
        save("next_brief_inputs", {"record": record, "case": case, "cutoff": FRIDAY_CUTOFF})

        async def resolved_same_inquiry():
            latest, _ = await fresh_ceo("GET", understanding_path)
            return next(
                (
                    row
                    for row in latest["inquiries"]
                    if row["investigation_id"] == card["investigation_id"]
                    and row["status"] == "resolved"
                ),
                None,
            )

        save("resolved_same_inquiry", await wait_until(resolved_same_inquiry, worker=automatic))
        assert not (await finance("GET", HUMAN))[0]["items"]
        save("chrome", await asyncio.to_thread(chrome_read, origin, secrets_by_role[CEO], marker))
        answer = await send_ask(fresh_ceo, "staging-collections-provider-free", ASK)
        assert "1,200,000" in answer["answer"]
        assert {row["artifact_id"] for row in answer["workspace_sources"]} == {
            "aged-bills.csv",
            BANK,
        }
        save("signed_ask", answer)

        # The reader keeps the invoice grant. Taking only the bank grant away must
        # hide a saved report which shares the first question's bank scope.
        control = PostgresToolAuthority(
            connect,
            can_manage=lambda actor, tenant: (
                actor == host.principals[IMPORTER] and tenant == TENANT
            ),
            publication_fence=host.work.authority.publication_fence,
        )
        reviewer = host.principals[CEO]
        grant = control.grant(reviewer, PREVIEW)
        control.put_grant(
            host.principals[IMPORTER],
            grant.model_copy(update={"resource_ids": grant.resource_ids - {BANK_SOURCE}}),
            expected=grant,
        )
        await fresh_ceo("GET", detail_path, status=(403, 404))
        await fresh_ceo("GET", original_path, status=(403, 404))
        control.put_grant(
            host.principals[IMPORTER], grant, expected=control.grant(reviewer, PREVIEW)
        )
        assert (await fresh_ceo("GET", original_path))[0] == original
        save("grant_recovery", {"revoked": BANK_SOURCE, "original_restored": reply["evidence_id"]})

    return {"tls": True, "physical_calls": 0, "same_inquiry": card["investigation_id"]}


def main():
    directory = Path(sys.argv[1]).resolve(strict=True)
    receipt = {"checkpoints": {}, "source": _source_identity(), "kind": RELEASE}
    path = directory / "provider-free.json"
    receipt_lock = threading.Lock()

    def record(key, value):
        with receipt_lock:
            receipt["checkpoints"][key] = value
            temporary = path.with_suffix(".tmp")
            temporary.write_text(json.dumps(receipt, default=str, indent=2) + "\n")
            temporary.replace(path)

    # This authored receipt is restricted to local scripted adapters. It is never
    # accepted as the installed Human Inquiry or live model qualification.
    fixture = directory / "worker-fixture.json"
    fixture.write_text(
        json.dumps(
            {
                "schema_version": "human-inquiry-native-proof-v1",
                "checks": dict.fromkeys(CHECKS, True),
                "source_files": source_files(ROOT),
            }
        )
    )
    sys.addaudithook(_deny_remote)
    with (
        patch.object(subprocess, "Popen", _provider_free_popen(subprocess.Popen)),
        isolated_database(Path("/private/tmp"), preserve_success=True) as url,
        ConnectionPool(url, min_size=2, max_size=12, reset=reset_pool_connection) as pool,
    ):
        with pool.connection() as conn:
            name, oid = conn.execute(
                "SELECT datname, oid FROM pg_database WHERE datname=current_database()"
            ).fetchone()
        record("database", {"name": name, "oid": oid})
        result = asyncio.run(exercise(pool.connection, directory, record, fixture))
        assert receipt["source"] == _source_identity()
        record("passed", result)


if __name__ == "__main__":
    main()
