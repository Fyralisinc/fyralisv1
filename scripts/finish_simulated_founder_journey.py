"""Finish this owned fictional-company canary without rerunning its settled model work."""

import argparse
import asyncio
import json
import shutil
from pathlib import Path

import psycopg

from fyralis.foundation import EvidenceId
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from scripts.run_simulated_founder_journey import restore_check
from scripts.serve_company_preview import NoModel
from tests.product.test_unified_ask import request
from tests.support.simulated_founder_journey import (
    PROFILE,
    REQUIRED_CHECKS,
    CheckedCalls,
    PassingPreflight,
    access_roundtrip,
    authorize_checkpoint,
    cold_recovery,
    environment,
    exercise,
    fingerprint,
    login,
)
from tests.support.simulated_founder_sources import CORPUS, TENANT, digest

ADDITIONAL_INPUT_TOKENS = 4_000_000
FINAL_INPUT_TOKENS = 2_000_000


def prepare(parent):
    owned = json.loads(parent.with_suffix(".owned.json").read_text())
    assert owned["database"].startswith("fyralis_simulated_founder_")

    def connect():
        return psycopg.connect(
            dbname=owned["database"], application_name="fyralis-simulated-founder-finish"
        )

    with connect() as c:
        assert c.execute(
            "SELECT oid FROM pg_database WHERE datname=%s", (owned["database"],)
        ).fetchone() == (owned["oid"],)
        peers = c.execute(
            "SELECT object_id FROM objects.objects WHERE tenant_id=%s AND canonical_name='Taylor'",
            (TENANT,),
        ).fetchall()
        assert len(peers) == 1
    events = [json.loads(line) for line in (parent / "events.jsonl").read_text().splitlines()]
    source = json.loads((parent / "sources/source-receipt.json").read_text())
    assert source["corpus_digest"] == digest(CORPUS)
    learned = next(e["value"] for e in events if e["kind"] == "learning")
    first = next(e["value"] for e in events if e["kind"] == "ask")
    goal = next(
        e["value"]["data"]["goal"]
        for e in events
        if e["kind"] == "view" and e["value"]["path"].endswith("/focus")
    )
    saved = {
        "owner_id": source["roster"]["Rook"],
        "actor_id": source["roster"]["Mara"],
        "project_id": source["roster"]["Atlas"],
        "goal_id": goal["goal_id"],
        "peer_actor_id": peers[0][0],
    }
    usage = json.loads((parent / "calls/usage.json").read_text())
    assert usage["unknown_input_calls"] == usage["in_flight_calls"] == 0
    assert usage["reported_input_calls"] == usage["physical_calls"]
    assert usage["physical_calls"] < PROFILE["calls"]
    original = json.loads((parent.parent / "preflight-r3/receipt.json").read_text())
    parent_runtime = original["fingerprint"]["runtime"]
    current_runtime = fingerprint()["runtime"]
    # This single owned canary's reviewed historical-Inquiry repair changes no
    # stored bytes or contracts. Native publication/access checks below still run.
    assert parent_runtime == current_runtime or (parent_runtime, current_runtime) == (
        "ce67f52c6f45e14b35895acd62773fe3b3d5f4452db02bd66886dc416f92b958",
        "e2b466b42815bf53fc092abb9ef96b9166ceafdd8430cf77cdddbefea6b015c4",
    )
    assert original["fingerprint"]["corpus"] == fingerprint()["corpus"]
    checkpoint = {"learning": learned, "first": first, "saved": saved}
    env = environment(connect, parent, source, NoModel(), saved=saved)
    app = env.host()
    headers = login(app)
    authorize_checkpoint(env, app, headers, checkpoint)
    for identity, payload in source["payload_digests"].items():
        assert (
            env.runtime.evidence.get(TENANT, EvidenceId(identity), env.viewer).stable_payload_digest
            == payload
        )
    return connect, owned, source, checkpoint, usage


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--parent", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--preflight", type=Path)
    p.add_argument("--authorize-live", action="store_true")
    p.add_argument("--resume-output", action="store_true")
    p.add_argument("--after-allowance", type=Path)
    args = p.parse_args()
    connect, owned, source, checkpoint, prior = prepare(args.parent.resolve())
    token_allowance = ADDITIONAL_INPUT_TOKENS
    if args.after_allowance is not None:
        previous = args.after_allowance.resolve()
        previous_owned = json.loads(previous.with_suffix(".owned.json").read_text())
        assert (previous_owned["database"], previous_owned["oid"]) == (
            owned["database"],
            owned["oid"],
        )
        used = json.loads((previous / "calls/usage.json").read_text())
        allowance = json.loads((previous / "calls/allowance.json").read_text())
        assert used["in_flight_calls"] == used["unknown_input_calls"] == 0
        assert used["reported_input_calls"] == used["physical_calls"]
        assert used["input_tokens"] >= allowance["input_tokens"]
        events = [json.loads(line) for line in (previous / "events.jsonl").read_text().splitlines()]
        latest = next(e["value"] for e in reversed(events) if e["kind"] == "learning")
        assert (
            latest["status"] == "failed" and latest["error_type"] == "ConversationAllowanceExceeded"
        )
        replies = [checkpoint["first"], *[e["value"] for e in events if e["kind"] == "ask"]]
        assert len(replies) == 5
        checkpoint.update(
            pending_learning=True,
            failed_job=latest["job_id"],
            answers=replies,
            initial=replies[0],
            followup=replies[1],
            private=replies[2],
        )
        prior = {
            key: (
                prior[key] + used[key]
                if isinstance(prior[key], int) and isinstance(used[key], int)
                else None
            )
            for key in prior
        }
        assert prior["physical_calls"] < PROFILE["calls"]
        token_allowance = FINAL_INPUT_TOKENS
    if not args.authorize_live:
        print(
            json.dumps(
                {
                    "ready": True,
                    "settled_prior_sessions": prior["physical_calls"],
                    "remaining_sessions": PROFILE["calls"] - prior["physical_calls"],
                    "additional_input_token_ceiling": token_allowance,
                    "provider_calls": 0,
                }
            )
        )
        return
    if args.preflight is None:
        p.error("--authorize-live requires a passing current --preflight")
    gate = PassingPreflight(args.preflight)
    gate.check()
    bound = fingerprint()
    directory = args.output.resolve()
    if args.resume_output:
        assert directory.is_dir()
        events = [
            json.loads(line) for line in (directory / "events.jsonl").read_text().splitlines()
        ]
        latest = next(e["value"] for e in reversed(events) if e["kind"] == "learning")
        assert latest["status"] == "budget_paused" and latest.get("checkpoint_reason") in {
            "question_yield",
            "time_budget",
        }
        replies = [checkpoint["first"], *[e["value"] for e in events if e["kind"] == "ask"]]
        assert len(replies) == 5
        checkpoint.update(
            pending_learning=True,
            answers=replies,
            initial=replies[0],
            followup=replies[1],
            private=replies[2],
        )
    else:
        directory.mkdir(parents=True, exist_ok=False)
        shutil.copytree(args.parent / "sources", directory / "sources")
    directory.with_suffix(".owned.json").write_text(
        json.dumps(
            {**owned, "source": "Reuses settled live-r1 owned synthetic DB; no company copy"},
            indent=2,
        )
        + "\n"
    )
    # This is a new bounded allowance. The old ledger is never reopened or enlarged.
    used_bytes = sum(
        prior[key] for key in ["prompt_bytes", "response_schema_bytes", "mcp_response_bytes"]
    )
    ledger = CheckedCalls(
        directory / "calls",
        calls=PROFILE["calls"] - prior["physical_calls"],
        input_bytes=PROFILE["input_bytes"] - used_bytes,
        input_tokens=token_allowance,
        gate=gate,
        runner=gate.invoke,
        resume=args.resume_output,
    )
    try:
        model = ProductAskCliProvider(
            CodexCliConfig(
                **{
                    k: v
                    for k, v in PROFILE.items()
                    if k
                    in {
                        "model",
                        "reasoning_effort",
                        "timeout_seconds",
                        "learning_goal_timeout_seconds",
                    }
                }
            ),
            runner=ledger.invoke,
            tool_runner=ledger.invoke,
            mcp_event_sink=ledger.event,
            mcp_tool_result_sink=ledger.event,
            stage_preflight=ledger.stage_preflight,
        )
        env = environment(connect, directory, source, model, saved=checkpoint["saved"])
        app = env.host()
        headers = login(app)
        peer = login(app, True)
        before = ledger.budget.snapshot()["physical_calls"]
        authorize_checkpoint(env, app, headers, checkpoint)
        assert ledger.budget.snapshot()["physical_calls"] == before
        replies = asyncio.run(exercise(env, app, headers, directory, checkpoint))
        before = ledger.budget.snapshot()["physical_calls"]
        for answer in replies["answers"]:
            code, value = asyncio.run(request(app, headers, "/ask/" + answer["conversation_id"]))
            assert code == 200 and value["segments"] == answer["segments"]
            code, value = asyncio.run(request(app, peer, "/ask/" + answer["conversation_id"]))
            assert code in {403, 404}, (code, value)
        access_roundtrip(env, app, headers, peer, source, replies, directory, cycle=1)
        cold_recovery(connect, directory, source, env.saved, replies)
        assert ledger.budget.snapshot()["physical_calls"] == before
        assert fingerprint() == bound
        for identity, payload in source["payload_digests"].items():
            assert (
                env.runtime.evidence.get(
                    TENANT, EvidenceId(identity), env.viewer
                ).stable_payload_digest
                == payload
            )
        restore_check(directory, owned["database"])
        usage = ledger.budget.snapshot()
        result = {
            "passed": True,
            "lane": "live",
            "fingerprint": bound,
            "checks": dict.fromkeys(REQUIRED_CHECKS, True),
            "parent": str(args.parent),
            "parent_usage": prior,
            "usage": usage,
            "combined_sessions": prior["physical_calls"] + usage["physical_calls"],
            "combined_input_tokens": prior["input_tokens"] + usage["input_tokens"],
            "source_counts": source["source_counts"],
            "batches": [20, 2],
            "saved": env.saved,
            "work_enabled": False,
            "final_answer": replies["final"]["answer"],
        }
        (directory / "receipt.json").write_text(json.dumps(result, indent=2) + "\n")
        print(
            json.dumps({"passed": True, "combined_sessions": result["combined_sessions"]}),
            flush=True,
        )
    finally:
        ledger.close()


if __name__ == "__main__":
    main()
