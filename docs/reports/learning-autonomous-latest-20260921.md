# Latest autonomous Learning qualification — 2026-09-21

**Result: autonomous discovery selected four questions, but all four investigations failed at the
provider input-size ceiling before saving a final finding. Deep-insight persistence is not qualified.**
No question or answer hint was supplied. Company source records were not edited. A retrieval
performance defect encountered during execution was repaired with unchanged ranking semantics.

## Frozen scope

Isolated run: `/Users/rachinkalakheti/fyralis-company-trial-alpen/learning-autonomous-latest-20260921-04` (continuing the selected questions from candidate02).
Source snapshot: `fyralis_alpen_20260921_affected_recovery7`, cloned without advancing its intake.
26,351 original Evidence records, 608 observed State versions, three Goal versions, six existing
inquiries; no previous Learning batches. This is previously collected, partially assimilated company
data, not a newly collected corpus. Source/body and State/Goal/inquiry exports are hashed.

Latest Learning v34/prompt42, compiler v4/fusion v5; 355 current source/migration files frozen.
Normal first 64-transition frontier, broader authorized State and source Search available during
investigation. No altered scheduling or target-based filtering. The normal scoped reader delivered
zero Goal leads for these first 64 entries. The snapshot contains no Gap assessments or Next runs;
therefore this run cannot establish Goal/Gap/Next-assisted discovery.

Model: `gpt-5.6-sol:medium`, 900 seconds per model call, 24 physical calls and 4M reported input-token
ceiling checked between calls. One frontier, up to four normal questions; all chosen seeds processed
in their selected order. Seven calls reserved beyond the expected17 primary calls for normal repair.
No success-driven repeat sampling, new intake, held-out future evidence, or operational deployment.
The model's temporary workspace has external web/shell/app tools disabled by the existing provider.
Evaluator notes are not candidate inputs.

## Discovery and preliminary review

The model chose:

1. Whether later staging progress addresses the constraints behind M2 non-deployment, or whether
   review, planning and validation remain distinct constraints.
2. Whether partner delivery is constrained by shared ecosystem gaps or partner-specific integration
   depth, and which post-signing deployments would distinguish them.
3. Whether crash/public-testnet testing covers the particular malicious-sequencer liveness threat.
4. Whether two infrastructure scale-downs show a recurring dependency-aware reclamation practice,
   rather than unrelated retention choices.

The question review was frozen before investigation. All four passed provisional consequence and
grounding checks; the first three have stronger company-level stakes. The fourth must establish
value beyond recognizing an explicit operational routine. The evaluator opportunity note and question
review are agent judgments, not independent human or founder ratings. Questions alone do not count
as hidden insights; repeating already-explicit testing or integration limitations does not pass depth.

## Preserved preflight issues

An export-preparation script initially used `Connection.fetchone` instead of the returned cursor;
exports completed, zero model calls occurred, and preparation resumed from the same exports.
The first isolated attempt then used the small-test principal `learning-qualification`, whose
access-scope digest matched none of this snapshot's State, returning `no_work` without a model call.
That attempt is preserved as `...-01`. Candidate02 uses the snapshot's existing
`source-trial-live-think` reader, matching all608 versions. No permissions or State were rewritten.

## Retrieval blocker, bounded repair and continuation

Candidate02 stalled on its first three-question source Search. Three simultaneous lexical SQL
statements repeatedly scanned roughly50MB temporary working sets under4MB work_mem. They were
cancelled after more than five minutes, preserving the already-completed discovery and first model
Search request. Candidate03 replayed that saved decision without a model call, with128MB work_mem
only in its isolated database. Disk waits disappeared, but repeated scanning remained CPU-heavy.

EXPLAIN identified the defect: a per-candidate correlated lookup rescanned the materialized
`content_matches` relation to retrieve that candidate's text vector. The fix carries that existing
vector through candidate projections and filters only the small term-frequency relation in the
rarity subquery. Ranking, recall, identity, access and budgets are unchanged. No schema, migration,
prompt, versioned contract, new flag or permanent database configuration change was introduced.

Candidate04 freezes this one-file change and continues the same saved questions and cumulative
model-call budget at the original4MB work_mem. The identical three-question source read completes
in9.76 seconds and returns two evidence records under the original8,000-character budget. Exact
ordered retrieval receipts match all four previous frozen corpus probes. All114 Retrieval tests,
Ruff, mypy and contracts pass. The first intermediate SQL edit had a missing UNION projection;
its failed test receipt is retained and the final114-test run has zero failures. No quality-based
rerun of discovery or of the first hypothesis response occurred.

Artifacts: `artifacts/learning-autonomous-latest-20260921/` contains original/optimized EXPLAIN plans,
interruption observations, `search-performance.json`, `parity/verification.json`, and final tests.
Previous private candidates01–03 remain preserved. Candidate03's memory change was diagnostic only.

## Final result and limits

| Question | Completed Searches | Rejected request characters | Distinct State versions / repeated occurrences |
|---|---:|---:|---:|
| Delivery constraints | 2 | 1,049,514 | 214 / 505 |
| Partner deployment | 2 | 1,255,397 | 258 / 614 |
| Sequencer test coverage | 2 | 1,177,554 | 250 / 560 |
| Infrastructure reclamation | 3 | 1,895,546 | 365 / 914 |

The CLI rejects requests over1,048,576 characters before model execution. The current standalone
Learning renderer sends merged trajectories plus full trajectories retained in prior Search rounds.
For the first failure those fields alone account for roughly324K and519K compact-JSON characters;
the rendered request exceeds1MB. This is duplicated context, not only an irreducibly large source.
The background worker calls this same `run_frontier_once` / `run_next_seed` path. A separate native
material-reading API exists but was not substituted mid-test or live-qualified here.

After the first deterministic input rejection, the harness preserved it and attempted all remaining
selected seeds once, without repeating the same oversized input or changing their prompts. All four
failed for the same reason. **Zero new synthesized State or completed inquiry explanations were
saved.** Intermediate reasoning is in immutable model/journal receipts, not a completed learned result.
Existing six inquiries and all608 observed State versions are unchanged. Discovery replay costs zero
calls; completed seed replay cannot be qualified because no seed completed.

14 physical process attempts included four input-size rejections and10 reported model turns;
788,566 reported input and10,290 output tokens. This stayed within the cumulative24-call/4M cap.
No qualification remains running. Frozen input files and all355 runtime/migration hashes verify.
Six files changed concurrently in the shared checkout during execution (State checkpoint/source-trial
work); the frozen run did not adopt them. Retrieval and scientific-Learning modules match the checkout.
Thus the result concerns the frozen latest-at-launch candidate plus its one-file SQL repair, not a
blanket claim about every subsequent shared-checkout change.

Exploratory progress was real but incomplete: the first question recovered a plan separating
regression checks from launch signoff and weakened an initially suspected blocker; the second
separated ordinary signing, deeper integration and a changed mainnet prerequisite; the third
compared crash recovery with adversarial catch-up rather than assuming generic tests cover both;
the fourth questioned whether similarly named completed tests clear a different cleanup dependency.
These are provisional leads, not proven causality, founder-newness or durable discoveries.
See [review packet](learning-autonomous-review-packet-20260921.md).

The next evidenced repair is lossless context delivery: preserve each immutable State record once,
retain round membership/rationale/provenance, and resume the same saved investigations. Do not count
fewer tokens as the goal or weaken evidence/authority to get under the limit. No prompt compression,
source truncation or new selection attempt was used to force this test to pass.

## Lifecycle closeout

Added protocol, isolated snapshots, preliminary question review, immutable failures, qualification
receipts and reviewer packet. Modified one runtime SQL query to remove the quadratic rescan; removed
that rescan with no compatibility branch. Source data, ranking semantics, prompts, schema, migrations,
batch defaults and production configuration are preserved. The diagnostic128MB database setting
remains only in the preserved interrupted candidate03; final candidate04 uses the original4MB.
Current/journey/plan and decision/lesson records document the observed repair. TODO was not edited:
there was no explicit agreement to postpone implementation work. The oversized-context failure is
an open evidenced defect in this report, not a completed fix or a reason to claim insight failure.
