"""Read-only audit of the collected Rook answers; this is not a semantic scorer."""
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

out = Path(__file__).parent
answers = json.loads((out / "answers.json").read_text())
with psycopg.connect(
    "postgresql:///fyralis_rook_related221_c46cc323c8",
    row_factory=dict_row,
    options="-c default_transaction_read_only=on",
) as connection:
    evidence = {
        row["evidence_id"]: row
        for row in connection.execute("select * from evidence.items").fetchall()
    }
    batches = connection.execute(
        "select status, terminal_outcome->>'disposition' disposition, count(*) count "
        "from workflow_assimilation.batches group by status, terminal_outcome->>'disposition'"
    ).fetchall()
    learning_jobs = connection.execute(
        "select job_id,status,through_batch_count,result "
        "from semantic_runs.background_learning_jobs order by through_batch_count"
    ).fetchall()
    learning_seeds = connection.execute(
        "select seed_json,status,terminal_outcome,error_code "
        "from semantic_runs.learning_seeds order by created_at,seed_ordinal"
    ).fetchall()

checks = []
cited_ids = set()
for qid, answer in sorted(answers.items()):
    cutoff = datetime.fromisoformat(answer["question"]["cutoff"].replace("Z", "+00:00"))
    principal = set(answer["question"]["principal_compartments"])
    ids = {
        citation["evidence_id"]
        for segment in answer["answer"]["segments"]
        for citation in segment.get("citations", [])
        if citation.get("evidence_id")
    }
    cited_ids.update(ids)
    missing = sorted(ids - evidence.keys())
    future = sorted(
        eid for eid in ids & evidence.keys() if evidence[eid]["recorded_at"] > cutoff
    )
    access = sorted(
        eid for eid in ids & evidence.keys()
        if not set(evidence[eid]["access_compartments"]).issubset(principal)
    )
    checks.append({
        "question_id": qid,
        "unique_cited_evidence": len(ids),
        "missing_ids": missing,
        "recorded_after_cutoff": future,
        "outside_principal_compartments": access,
    })

summary = {
    "reviewed_at_utc": datetime.now(timezone.utc).isoformat(),
    "database": "fyralis_rook_related221_c46cc323c8",
    "questions_collected": len(answers),
    "evidence_records": len(evidence),
    "unique_cited_evidence": len(cited_ids),
    "explicit_question_searches": sum(q["answer"].get("searches", 0) for q in answers.values()),
    "replay_call_free": sum(bool(q["replay_call_free"]) for q in answers.values()),
    "citation_check": checks,
    "citation_check_limits": "Checks only source identity, recorded availability and compartment eligibility. Does not establish claim entailment, completeness, correct event dating or appropriate use of superseded revisions.",
    "batch_outcomes": batches,
    "learning_job_statuses": dict(Counter(j["status"] for j in learning_jobs)),
    "learning_seed_statuses": dict(Counter(s["status"] for s in learning_seeds)),
    "learning_seed_dispositions": dict(Counter(
        (s["terminal_outcome"] or {}).get("disposition", "unfinished")
        for s in learning_seeds
    )),
}
(out / "audit.json").write_text(json.dumps(summary, indent=2, default=str) + "\n")
(out / "evidence.json").write_text(json.dumps(evidence, indent=2, default=str) + "\n")
(out / "learning-details.json").write_text(json.dumps({
    "jobs": learning_jobs, "seeds": learning_seeds,
}, indent=2, default=str) + "\n")
print(json.dumps({key: value for key, value in summary.items() if key != "citation_check"}, indent=2))
print("citation eligibility exceptions", [row for row in checks if any(
    row[key] for key in ("missing_ids", "recorded_after_cutoff", "outside_principal_compartments")
)])
