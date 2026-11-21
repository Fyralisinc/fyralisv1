"""Verify completed fictional-company model outputs through native reads, never inference."""

import argparse
import asyncio
import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import psycopg

from fyralis.app.gmail_access import GmailMessageAccessService
from fyralis.connectors import GmailInstallationConfigV1, GmailMessageDocumentV1
from fyralis.foundation import EvidenceId
from scripts.run_simulated_founder_journey import restore_check
from tests.product.test_unified_ask import request
from tests.support.simulated_founder_cold import NoCalls
from tests.support.simulated_founder_journey import cold_recovery, environment, fingerprint, login
from tests.support.simulated_founder_sources import TENANT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--generation-preflight", type=Path, required=True)
    args = parser.parse_args()
    base = args.directory.resolve()
    owned = json.loads(base.with_suffix(".owned.json").read_text())
    assert owned["database"].startswith("fyralis_simulated_founder_")

    def connect():
        return psycopg.connect(
            dbname=owned["database"], application_name="fyralis-final-native-proof"
        )

    with connect() as connection:
        assert connection.execute(
            "SELECT oid FROM pg_database WHERE datname=%s", (owned["database"],)
        ).fetchone() == (owned["oid"],)
        peer = connection.execute(
            "SELECT object_id FROM objects.objects WHERE tenant_id=%s AND canonical_name='Taylor'",
            (TENANT,),
        ).fetchall()
        assert len(peer) == 1
    source = json.loads((base / "sources/source-receipt.json").read_text())
    events = [json.loads(line) for line in (base / "events.jsonl").read_text().splitlines()]
    focus = next(
        e["value"]["data"]
        for e in reversed(events)
        if e["kind"] == "view" and e["value"]["path"].endswith("/focus")
    )
    saved = dict(
        owner_id=source["roster"]["Rook"],
        actor_id=source["roster"]["Mara"],
        project_id=source["roster"]["Atlas"],
        goal_id=focus["goal"]["goal_id"],
        peer_actor_id=peer[0][0],
    )
    answers = json.loads((base / "answers.json").read_text())
    assert len(answers) == 6
    env = environment(connect, base, source, NoCalls(), saved=saved)
    app = env.host()
    owner_headers = login(app)
    peer_headers = login(app, True)
    usage_paths = [
        base.parent / name / "calls/usage.json" for name in ["live-r1", "live-r2", "live-r3"]
    ]
    usage_before = {str(path): path.read_bytes() for path in usage_paths}

    def get(headers, path):
        return asyncio.run(request(app, headers, path))

    def exact_answers():
        for answer in answers:
            code, value = get(owner_headers, "/ask/" + answer["conversation_id"])
            assert code == 200 and value["segments"] == answer["segments"], (code, value)
            code, value = get(peer_headers, "/ask/" + answer["conversation_id"])
            assert code in {403, 404}, (code, value)

    exact_answers()
    config = GmailInstallationConfigV1.model_validate_json(
        (base / "sources/gmail-config.json").read_text()
    )
    adapted = [
        GmailMessageDocumentV1.model_validate_json(path.read_text())
        for path in sorted((base / "sources").glob("gmail-adapted-*.json"))
    ]
    denial_statuses = {}
    observation = datetime.now(UTC)
    cycle = uuid4().hex
    try:
        for index, document in enumerate(adapted):
            GmailMessageAccessService(env.runtime.evidence).apply_current(
                document,
                config.model_copy(update={"enabled": False}),
                observed_at=observation,
                command_id=f"final-native-withdraw-{cycle}-{index}",
            )
        for answer in answers:
            code, value = get(owner_headers, "/ask/" + answer["conversation_id"])
            assert code in {200, 422}, (answer["conversation_id"], code, value)
            if code == 422:
                assert value == {"error": "answer_unavailable"}, value
            denial_statuses[answer["conversation_id"]] = code
        assert denial_statuses["product-ask:private-question"] == 422
        for identity in source["mail_evidence_ids"]:
            assert get(owner_headers, "/evidence/" + identity)[0] in {403, 404}
            assert get(peer_headers, "/evidence/" + identity)[0] in {403, 404}
    finally:
        for index, document in enumerate(adapted):
            GmailMessageAccessService(env.runtime.evidence).apply_current(
                document,
                config,
                observed_at=observation + timedelta(microseconds=1),
                command_id=f"final-native-restore-{cycle}-{index}",
            )
    exact_answers()
    original_events = [
        json.loads(line) for line in (base.parent / "live-r1/events.jsonl").read_text().splitlines()
    ]
    acknowledged = [e["value"] for e in original_events if e["kind"] == "assimilation"]
    assert all(value["acknowledged"] for value in acknowledged)
    batches = [len(value["batch"]["members"]) for value in acknowledged]
    assert batches == [20, 2]
    # Those exact native batches already replayed before ACL changes. Active
    # frozen-search replay remains snapshot-strict across an ACL epoch change;
    # historical saved-answer recovery below is the affected founder lifecycle.
    for identity, payload in source["payload_digests"].items():
        assert (
            env.runtime.evidence.get(TENANT, EvidenceId(identity), env.viewer).stable_payload_digest
            == payload
        )
    for path in [
        "/company/home",
        "/company/personal-goals",
        "/goals/" + saved["goal_id"] + "/focus",
    ]:
        code, value = get(owner_headers, path)
        assert code == 200, (code, value)
    cold_recovery(connect, base, source, saved, {"answers": answers})
    restore_check(base, owned["database"])
    assert all(path.read_bytes() == usage_before[str(path)] for path in usage_paths)
    generation = json.loads(args.generation_preflight.read_text())
    assert generation["passed"] and generation["lane"] == "provider_free"
    usage = [json.loads(data) for data in usage_before.values()]
    assert all(row["unknown_input_calls"] == row["in_flight_calls"] == 0 for row in usage)
    receipt = {
        "passed": True,
        "lane": "real_model_generated_native_recovery",
        "model_generation_fingerprint": generation["fingerprint"],
        "recovery_fingerprint": fingerprint(),
        "verification_script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "source_counts": source["source_counts"],
        "batches": batches,
        "answers": len(answers),
        "combined_sessions": sum(row["physical_calls"] for row in usage),
        "combined_input_tokens": sum(row["input_tokens"] for row in usage),
        "combined_cached_input_tokens": sum(row["cached_input_tokens"] or 0 for row in usage),
        "new_model_calls_for_recovery": 0,
        "work_enabled": False,
        "saved": saved,
        "withdrawal_statuses": denial_statuses,
        "saved_reply_restoration": "exact",
        "cold_and_backup_restore": True,
        "source_payloads": "unchanged",
        "final_goal_position": focus["gap"]["brief"]["position"],
        "final_answer": "\n\n".join(segment["text"] for segment in answers[-1]["segments"]),
    }
    (base / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(
        json.dumps(
            {
                key: receipt[key]
                for key in [
                    "passed",
                    "combined_sessions",
                    "combined_input_tokens",
                    "new_model_calls_for_recovery",
                ]
            }
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
