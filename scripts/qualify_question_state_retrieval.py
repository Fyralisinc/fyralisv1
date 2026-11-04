"""Compare the new State reader with immutable first-nine audit receipts, read-only."""

import argparse
import hashlib
import json
import time
from pathlib import Path

import psycopg

from fyralis.foundation import PrincipalContext, PrincipalId, TenantId
from fyralis.retrieval import RetrievalSnapshot
from fyralis.semantic_loop.object_states import PostgresObjectLocalStateStore

# Source-reviewed entry identities; neither their prose nor expected answers are given to Search.
CUMBERLAND = {
    "olste_60620f82a8ac2b38e6eb1b2a80a518b1",
    "olste_bd1a6bf0ebea0a69d8bd6174f7317a6e",
    "olste_18d31b14f46aad68d4ed2ce1cd35061d",
}
BRIDGE = {"olste_7910e1cb5d87097f41d545c35b12de9c", "olste_18d31b14f46aad68d4ed2ce1cd35061d"}
KNOWLEDGE = {"olste_13f0e5edda4ab5bb2f4ef9f39a75fc19"}
PIKACHU = {
    "olste_980e9e230322e7f5e48b0e4595c76cb6",
    "olste_134ccf064071efb982482ce75ddcae62",
    "olste_455b40a7feef23d921de087a493517de",
}
RETH = {
    "olste_ad3b5ae51035488d370224861de85cc1",
    "olste_061da23eacb188696a309c32b72db311",
    "olste_ac000ba6261316cd6901ef5230f9ca5e",
    "olste_25b9c55402c2f63f5f5d77428a9694a4",
}
DB_REFACTOR = {
    "olste_97c53a374f8ffd6dee8b9c97927534e3",
    "olste_f577767be0955e88aa624ff7268481f8",
    "olste_0b40949462742e2db02da0c9164153b9",
}
PARAPHRASES = (
    (
        "Describe Cumberland's settlement requirements and the bridge-liquidity constraint.",
        CUMBERLAND,
    ),
    ("Which prerequisites and data layout are specified in STR-4220?", DB_REFACTOR),
    ("What kept Pikachu shut down, and what is still needed before it can be restarted?", PIKACHU),
    ("Explain reth's startup gossip failure, its workaround and the testing blind spot.", RETH),
    ("What is the planned engineering knowledge transfer?", KNOWLEDGE),
    ("How does the team intend to alleviate bridge liquidity constraints?", BRIDGE),
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", type=Path, required=True)
    parser.add_argument("--database-url", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    prior = json.loads((args.audit / "retrieval-probes.json").read_text())
    wide = json.loads((args.audit / "default-reader-probes.json").read_text())
    snapshot = RetrievalSnapshot.model_validate_json(json.dumps(prior["snapshot"]))
    tenant = TenantId("tenant-alpen")
    principal = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("source-trial-live-think"),
        compartments=frozenset(),
        policy_version=1,
    )

    def connect():
        return psycopg.connect(args.database_url, options="-c default_transaction_read_only=on")

    def accounting():
        with connect() as connection:
            assert connection.execute("SHOW transaction_read_only").fetchone()[0] == "on"
            return tuple(
                connection.execute(
                    "SELECT (SELECT count(*) FROM evidence.items WHERE tenant_id=%s),"
                    "(SELECT count(*) FROM semantic_runs.object_local_state_entry_versions "
                    "WHERE tenant_id=%s),"
                    "(SELECT count(*) FROM semantic_runs.goal_versions WHERE tenant_id=%s)",
                    (str(tenant), str(tenant), str(tenant)),
                ).fetchone()
            )

    store = PostgresObjectLocalStateStore(connect)
    before = accounting()
    requirements = [set(), set(), CUMBERLAND, BRIDGE, KNOWLEDGE, PIKACHU, RETH, DB_REFACTOR]
    cases = [(p["question"], requirements[i], "original", i) for i, p in enumerate(prior["probes"])]
    cases.extend((question, required, "paraphrase", None) for question, required in PARAPHRASES)
    cases.extend(
        (question, set(), "negative", None)
        for question in (
            "ZZNONEXISTENT-987654",
            "zyxnonexistentword",
        )
    )
    results = []
    for question, required, group, index in cases:
        start = time.monotonic()
        found = store.search(tenant, principal, snapshot, question)
        seconds = time.monotonic() - start
        repeated = store.search(tenant, principal, snapshot, question)
        assert repeated == found, "frozen readback changed"
        entries = [e for t in found.targets if t.current for e in t.current.active_entries]
        present = {e.entry_id for e in entries}
        result = {
            "question": question,
            "group": group,
            "entry_count": len(entries),
            "characters": sum(len(e.dimension or "") + len(e.statement) for e in entries),
            "seconds": seconds,
            "required": sorted(required),
            "missing": sorted(required - present),
            "selection_truncated": found.selection_truncated,
            "exact_repeat": True,
            "state": found.model_dump(mode="json"),
        }
        if index is not None:
            old = wide["probes"][index]["state"]
            result["original_default_count"] = sum(
                len(t["current"]["active_entries"]) for t in old["targets"] if t["current"]
            )
            result["original_small_missing"] = sorted(
                required
                - {
                    e["entry_id"]
                    for t in prior["probes"][index]["state"]["targets"]
                    if t["current"]
                    for e in t["current"]["active_entries"]
                }
            )
        assert group != "negative" or not entries, "unrelated negative returned State"
        results.append(result)
        print(json.dumps({k: v for k, v in result.items() if k != "state"}), flush=True)
    after = accounting()
    assert before == after, "canonical accounting changed"
    files = [
        Path("src/fyralis/semantic_loop/object_states.py"),
        Path("src/fyralis/semantic_loop/question_state_selection.py"),
        Path("src/fyralis/semantic_loop/runtime.py"),
        args.audit / "retrieval-probes.json",
        args.audit / "default-reader-probes.json",
    ]
    receipt = {
        "gate": "source-reviewed State coverage on saved questions and six untouched paraphrases",
        "passed": all(not p["missing"] for p in results),
        "model_calls": 0,
        "embedding_calls": 0,
        "database_writes": 0,
        "read_only_enforced": True,
        "accounting_before": before,
        "accounting_after": after,
        "snapshot": prior["snapshot"],
        "hashes": {str(p.resolve()): hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
        "boundaries": [
            "No live answer generation",
            "No identity equivalence correction",
            "No recovery of unassimilated facts or Goals",
            "Broad-query relevance is not certified",
        ],
        "probes": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2) + "\n")
    if not receipt["passed"]:
        raise SystemExit("source-reviewed coverage gate failed; preserve receipt")


if __name__ == "__main__":
    main()
