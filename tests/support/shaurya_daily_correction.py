"""Re-ask the approved Rewa reconciliation question against the retained synthetic installation."""

import argparse
import asyncio
import json
import os
import re
from pathlib import Path

from psycopg.conninfo import make_conninfo
from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from fyralis.connectors.operations.workflow_records import RECORDS_CHECK
from fyralis.tools import ArtifactRef, PostgresToolAuthority
from scripts.serve_company_preview import NoModel
from tests.support import shaurya_ceo_workflow_qualification as six
from tests.support.shaurya_tamarind_models import (
    DispatchProof,
    LiveAsk,
    allowance_claim,
    executable,
    scope,
    sha,
    write_json,
)

QUESTION = six.LIVE_DOMAIN_ASKS["daily"]
KIND = "shaurya-signed-daily-correction-v1"
ALLOWANCE = "shaurya-synthetic-daily-correction-20261204"
LIMITS = {"interpretation": 1}
INPUT_BYTES, INPUT_TOKENS = 256_000, 60_000
CHECKS = frozenset(
    (
        "signed_unscoped_question",
        "d8_unknown",
        "d9_matched",
        "originals",
        "revocation_restore",
        "original_meeting_reopens",
    )
)


def retained(run):
    files = tuple(
        run / name
        for name in (
            "retained-database.json",
            "evidence.json",
            "ceo-real-daily.json",
            "ceo-real-morning-meeting.json",
        )
    )
    database, result, old_daily, meeting = (json.loads(path.read_text()) for path in files)
    assert database["operator"] == six.CEO and database["thread_id"] == "ceo-real-morning-meeting"
    assert old_daily["question"] == QUESTION and old_daily["response"]["status"] == "completed"
    assert result["cold_saved_meeting"]["answer"] == meeting["response"]["answer"]
    assert (
        result["cold_saved_meeting"]["workspace_sources"]
        == meeting["response"]["workspace_sources"]
    )
    assert re.fullmatch(r"fyralis_shaurya_demo_[0-9a-f]{16}", database["database"])
    assert Path(database["installation"]).resolve(strict=True) == run / "installation"
    socket = Path(database["socket"]).resolve(strict=True)
    return database, socket, files


class FixtureAsk(NoModel):
    def interpret_ask_turn(self, *, message, context):
        assert message == QUESTION, message
        records = {
            tuple(row["key"]): row
            for row in context["workspace_records"]
            if row["domain"] == "daily"
        }
        incomplete, complete = (records[item.key] for item in (six.REWA_D8, six.REWA_D9))
        assert incomplete["workflow_coverage"] == complete["workflow_coverage"] == "unknown"
        assert incomplete["record_coverage"] == "unknown" and complete["record_coverage"] == "known"
        observed = {cell["id"]: cell["value"] for cell in incomplete["cells"]}
        assert observed["net_recorded_movement"] == "-10"
        assert all(
            observed[key] is None
            for key in ("expected_ledger", "reported_count", "ledger_less_count")
        )
        observed = {cell["id"]: cell["value"] for cell in complete["cells"]}
        assert (
            observed["expected_ledger"],
            observed["reported_count"],
            observed["ledger_less_count"],
        ) == (
            "377",
            "377",
            "0",
        )
        return {
            "route": "workspace_data",
            "workspace_record_refs": [incomplete["ref"], complete["ref"]],
            "reply": (
                "D8 has no verified closing stock or physical count. D9 matches at 377 tonnes."
            ),
        }


async def scene(connect, installation, model):
    host = six.mount(connect, installation, model, json.loads(six.EXPORTS.read_text()))
    ceo = await host.session(six.CEO, shaurya_workspace=True)
    sales = await host.session("sales", shaurya_workspace=True)
    index, _ = await ceo("GET", six.WORKSPACE)
    (subscription,) = next(entry for entry in index["workflows"] if entry["kind"] == "daily")[
        "subscriptions"
    ]
    assert subscription["status"] == "active"
    ids = {"daily": subscription["subscription_id"]}
    setup, _ = await ceo("GET", "/api/work/staff-cases/setup/daily")
    originals = {
        row["key"]: ArtifactRef.model_validate(row["reference"])
        for row in setup["sources"]
        if row["status"] == "ready"
    }
    assert set(originals) == {"yard-movements.csv", "physical-survey.csv"}
    expected = [
        await six.read_record(ceo, sales, originals, ids, record)
        for record in (six.REWA_D8, six.REWA_D9)
    ]
    return host, ceo, sales, originals, expected


async def exercise(connect, installation, output, model, prior_reply, prior_meeting, *, real):
    host, ceo, sales, originals, expected = await scene(connect, installation, model)
    thread = "ceo-real-daily-corrected" if real else "ceo-native-daily-corrected"
    before, _ = await ceo("GET", "/api/work")

    def retain(reply):
        write_json(output / "signed-reply.json", {"question": QUESTION, "response": reply})

    if real:
        with model.question_scope(QUESTION):
            answer = await six.send_ask(
                ceo, thread, QUESTION, thread_id=thread, record_response=retain
            )
    else:
        answer = await six.send_ask(ceo, thread, QUESTION, thread_id=thread, record_response=retain)
    checked = await six.check_citations(ceo, sales, answer, expected)

    def native_source_ids(reply):
        return {
            (source["evidence_id"], source["revision"], tuple(source["rows"]))
            for source in reply["workspace_sources"]
        }

    assert native_source_ids(answer) == native_source_ids(prior_reply)
    await sales("GET", "/api/ask/threads/" + thread, status=403)
    if not real:
        principal, issuer = (host.principals[key] for key in (six.CEO, six.IMPORTER))
        authority = PostgresToolAuthority(
            connect,
            can_manage=lambda actor, tenant: actor == issuer and tenant == issuer.tenant_id,
            publication_fence=host.work.authority.publication_fence,
        )
        grant = authority.grant(principal, RECORDS_CHECK)
        assert grant is not None
        ref = originals["physical-survey.csv"]
        narrowed = grant.model_copy(update={"resource_ids": grant.resource_ids - {ref.resource_id}})
        authority.put_grant(issuer, narrowed, expected=grant)
        try:
            blocked, _ = await ceo("GET", "/api/ask/threads/" + thread)
            assert blocked["messages"][-1]["saved_reply_unavailable"]
            assert not blocked["messages"][-1].get("workspace_sources")
        finally:
            authority.put_grant(issuer, grant, expected=narrowed)
    reopened, _ = await ceo("GET", "/api/ask/threads/" + thread)
    assert reopened["messages"][-1]["workspace_sources"] == answer["workspace_sources"]
    meeting, _ = await ceo("GET", "/api/ask/threads/ceo-real-morning-meeting")
    (saved_meeting,) = meeting["messages"]
    assert saved_meeting["answer"] == prior_meeting["answer"]
    assert saved_meeting["workspace_sources"] == prior_meeting["workspace_sources"]
    assert (await ceo("GET", "/api/work"))[0] == before
    return {"answer": answer, "records": expected, "originals": checked, "meeting_reopened": True}


async def cold_read(connect, installation, result):
    host, ceo, sales, _, expected = await scene(connect, installation, NoModel())
    assert host.owner == six.CEO
    thread, _ = await ceo("GET", "/api/ask/threads/ceo-real-daily-corrected")
    (message,) = thread["messages"]
    assert message["answer"] == result["answer"]["answer"]
    assert message["workspace_sources"] == result["answer"]["workspace_sources"]
    await six.check_citations(ceo, sales, message, expected)
    return message


def daily_answer_issues(answer):
    text = answer.casefold().replace("\u2212", "-")
    paragraphs = {}
    for match in re.finditer(r"\b(d8|d9)\b(.*?)(?=\bd[89]\b|$)", text, re.S):
        paragraphs[match[1]] = " ".join((paragraphs.get(match[1], ""), match[2]))
    d8, d9 = (paragraphs.get(key, "") for key in ("d8", "d9"))
    issues = []
    if not (
        re.search(r"opening|clos(?:e|ing) (?:stock|ledger|total)", d8)
        and re.search(r"physical|survey|count", d8)
        and re.search(r"missing|no\b|unknown|unavailable|cannot|can.t|not verified", d8)
    ):
        issues.append("D8 must communicate the unverified closing balance and physical count.")
    if re.search(
        r"(?:clos(?:e|ing) (?:stock|ledger|total)|expected stock)\b[^.\n]{0,28}"
        r"(?:of|is|was|shows|at|:)\s*-10\b",
        d8,
    ):
        issues.append("D8 treats the recorded movement as closing stock.")
    if not (
        re.search(r"\b377\b", d9)
        and re.search(r"ledger|closing stock", d9)
        and re.search(r"physical|survey|count", d9)
        and re.search(r"match|zero|0-tonne|both|no (?:difference|variance|discrepancy)", d9)
    ):
        issues.append("D9 has a sourced 377-tonne ledger and physical count that match.")
    if re.search(r"(?:its|d9.s) (?:source )?coverage\b[^.\n]{0,30}(?:unknown|incomplete)", d9):
        issues.append("D9 inherits an uncertainty that applies to the full workflow.")
    return issues


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("native", "real"))
    parser.add_argument("retained_run", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--native-proof", type=Path)
    parser.add_argument("--allowance", choices=(ALLOWANCE,))
    args = parser.parse_args()
    real = args.mode == "real"
    if real and not (args.native_proof and args.allowance):
        parser.error("The exact Daily proof and separate one-question allowance are required")
    if not real and (args.native_proof or args.allowance):
        parser.error("Native verification consumes no real allowance")
    run = args.retained_run.resolve(strict=True)
    output = args.output.resolve()
    if output.is_relative_to(run):
        parser.error("Keep correction receipts beside the original run")
    database, socket, prior = retained(run)
    cli = executable()

    def fingerprint():
        return scope(
            cli,
            socket,
            {
                "question": QUESTION,
                "database": database,
                "retained": {str(p): sha(p) for p in prior},
            },
            paths=(
                "tests/support/shaurya_daily_correction.py",
                "tests/support/shaurya_ceo_workflow_qualification.py",
                "tests/product/test_daily_ask_evidence.py",
            ),
            limits=LIMITS,
            input_bytes=INPUT_BYTES,
            input_tokens=INPUT_TOKENS,
        )

    proof = DispatchProof(args.native_proof, fingerprint, CHECKS, kind=KIND) if real else None
    if args.allowance and allowance_claim(args.allowance).exists():
        parser.error("The one-question allowance has already been reserved")
    source = fingerprint()
    os.umask(0o077)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    installation = Path(database["installation"])
    original_daily = json.loads((run / "ceo-real-daily.json").read_text())["response"]
    original_meeting = json.loads((run / "ceo-real-morning-meeting.json").read_text())["response"]
    url = make_conninfo(
        host=str(socket),
        dbname=database["database"],
        application_name=KIND,
        connect_timeout=5,
        options="-c statement_timeout=10000",
    )
    with ConnectionPool(url, min_size=2, max_size=6, reset=reset_pool_connection) as pool:
        pool.wait(timeout=15)
        with pool.connection() as conn:
            assert conn.execute("SELECT inet_server_addr()").fetchone() == (None,)
            assert conn.execute(
                "SELECT oid FROM pg_database WHERE datname=current_database()"
            ).fetchone() == (database["oid"],)
        model = (
            LiveAsk(
                cli,
                output,
                proof,
                (QUESTION,),
                args.allowance,
                limits=LIMITS,
                input_bytes=INPUT_BYTES,
                input_tokens=INPUT_TOKENS,
                allows_assimilation=lambda _: False,
            )
            if real
            else FixtureAsk()
        )
        try:
            result = asyncio.run(
                exercise(
                    pool.connection,
                    installation,
                    output,
                    model,
                    original_daily,
                    original_meeting,
                    real=real,
                )
            )
        finally:
            if real:
                usage = model.calls.budget.snapshot()
                write_json(output / "provider-usage.json", usage)
                model.calls.close()
        if real:
            assert usage["physical_calls"] == usage["reported_input_calls"] == 1, usage
            assert not usage["unknown_input_calls"] and not usage["in_flight_calls"], usage
            result["cold_saved_correction"] = asyncio.run(
                cold_read(pool.connection, installation, result)
            )
    assert fingerprint() == source
    evidence = output / "evidence.json"
    if real:
        result["provider_usage"] = usage
        result["semantic_issues"] = daily_answer_issues(result["answer"]["answer"])
    else:
        result["checks"] = dict.fromkeys(CHECKS, True)
    write_json(evidence, result)
    if not real:
        write_json(
            output / "proof.json",
            {
                "kind": KIND,
                "status": "passed",
                "physical_calls": 0,
                "scope": source,
                "evidence_sha256": sha(evidence),
            },
        )
    elif result["semantic_issues"]:
        raise SystemExit("The retained live Daily answer needs semantic review")


if __name__ == "__main__":
    main()
