# Internal Fyralis Goal pilot — 2026-09-16

The user delegated workspace and Goal selection after approving integration, scoped operation and
a pilot. This run uses Fyralis's actual development records in a new isolated PostgreSQL database.
It is an internal project pilot, not external customer deployment or live source-account capture.
Original company/legacy databases and earlier receipts are preserved.

## Sources and authority

Eight frozen originals comprise the explicitly transcribed approval, two Git commits, two repository
status excerpts, the source-access runbook, and two actual local execution records. Every excerpt
matches its frozen source bytes and SHA-256; committed Markdown copies match their named Git blobs.
The host-test receipt is a reconstructed agent execution record, not independently captured customer
proof. Session approval is explicitly transcribed, not externally authenticated. A manually provisioned
local operator Person supplies account attribution; automatic identity discovers the project owner.

This is incremental exposure of historical records. Git timestamps identify revisions; copied receipt
and transcript timestamps identify capture, not independently proven underlying event times. The
held runbook is available to actual Search. The gate checks previously unseen source text, its Search
retrieval and citation; marker absence alone does not prove the whole Evidence identity was absent.

The approved Goal preserves the selected proposal wording: merge the backend, connect authentication
and restricted refresh, and run a pilot measuring usefulness, latency and cost. No UI was requested.

## Execution and results

Run01 stopped during initial ingestion, before Goal creation, after two calls and 268,238 reported
input tokens (179 seconds). A rejected staged terminal identity proposal retained its unpublished
State draft and passed only a digest into the exceptional repair. The corrected terminal then failed
against the old draft. No successful pilot is claimed from this attempt; its failure and full receipts
remain intact. A narrow repair is committed as `acb00925`: restart the unpublished review and pass the full
rejected proposal while preserving accepted identity and requiring fresh comparison. All 68 focused
runtime checks and 18 campaign-accounting checks passed; Ruff and runtime mypy passed. Run02
carries forward the exact run01 counters and their file hash, leaving six calls/331,762 input tokens. The campaign is limited to eight physical calls and 600,000 reported input tokens;
allowances are checked before each call, so an in-flight call can exceed remaining tokens. Exact
requests, output, provider events, runtime/main hashes, source copies and database identity are saved
under `artifacts/goal-internal-pilot-20260916-01/`.

Run02 completed initial identity/State ingestion in one model call, with one actual Search and zero
protocol/semantic repairs. It then stopped on a qualification-script SQL typo (`kind` instead of
the schema column), before Goal creation. The successful ingestion remains persisted. Aggregate
usage is three calls/433,032 input tokens. The corrected harness (`cf646fcf`) passed 20 focused accounting/resume checks plus the actual
read-only SQL query. Run03 verified identical corpus, reused the saved database and replayed the
completed ingestion with exactly zero additional calls. Runtime source matched current local main.

Run03 created the approved Goal through the authenticated API (201), rejected unauthenticated
access (401), read the Goal (200), and queued refresh (202) without inference. The worker used two
model calls and one actual Search to reveal and cite held-original runbook text. Root reviewed the
first answer: intent remains distinct from occurrence, repository reports remain attributed, source
constraints do not imply pilot failure, and three inquiries address merge evidence, scoped activation
and pilot measurements. No timer was invented. Pending-source coverage warnings remain visible.
The first answer consumed 32,433 reported input tokens across its two physical calls.

Run03 then failed during native follow-up State review: Search exposed API-created declaration
Evidence lacking a native signal type. Clarification originals have the same producer-format gap.
No follow-up admission, automatic reassessment or final replay gate completed; all three harness
runs report `mechanical_gate_passed: false`, with zero source drift. The first assessment remains
valid evidence of a reviewed answer, not a successful end-to-end pilot. Its three inquiries remain
unresolved by this run. A rejected follow-up draft's temporal phrasing also needs future semantic
review: capture timestamps alone do not establish that the delegation occurred later.

Measured cumulative use: **6 physical calls, 710,024 input tokens (560,128 cached), 24,512 output
tokens**. The final in-flight call used 244,559 input tokens with 134,535 remaining; it exceeded the
between-call 600,000-token ceiling by 110,024. No further calls were made; the final catalogv9 native-source repair has provider-free proof only,
not a subsequent live follow-up run. Initial successful
assimilation took 137.62 seconds; first gap inference took 61.47 seconds across Search and answer;
failed follow-up took 184.79 seconds. Summed harness elapsed time was 613.10 seconds, including
checkpoint waiting but excluding engineering/debugging time. This single case demonstrates useful
separation of intent, evidence and unknowns, but not acceptable latency/cost or broad semantic quality.

## Local activation

The actual HTTP listener runs at `http://127.0.0.1:8788` against isolated database
`fyralis_internal_goal_c0f4163689bb`, with the pilot's exact principal, actor and project owner.
Credentials are stored outside Git at `~/.config/fyralis/internal-goal-pilot-20260916.token`, mode0600.
No employee SSO, remote exposure, clarification grant or recurring worker was added. The process
uses `--max-calls 1 --max-input-bytes 1 --max-input-tokens 1`: its transport refuses any model request
before execution, while ordinary declaration/read/queue remains available. The bounded worker was
invoked only by the pilot; this listener does not automatically execute queued inference.

Actual network checks: unauthenticated GET401, authenticated Goal GET200, exact declaration replay200
with unchanged GoalVersion and Evidence. Listener model calls remain zero. During follow-up the gap
became unavailable because processing coverage changed; exact principal/access checks still passed.
This correctly withholds the old assessment as a current answer. The listener does not repair the
failed processing or claim a current refreshed gap. Activation receipts and PID are in
`artifacts/goal-internal-pilot-20260916-01/listener01-activation/`. The listener was then restarted
on repaired runtime commit `c6f75d80` (PID22951), preserving the token and all old receipts. The
same actual HTTP401/200/exact-replay200 checks passed with zero calls and unchanged original
GoalVersion/Evidence. Final activation proof is in `listener02-activation/`; gap remains unavailable.

## Lifecycle and proof boundaries

Added two attributed-report signal projections for local repository and session originals, catalog
v8, focused catalog checks, and a reproducible qualification script. Existing ceilings and runtime
paths remain. The native-type repair adds two attributed-report human API projections (catalogv9) and a shared
resolver for the exact existing v1 source IDs. Immutable producer payloads, historical replay and
unknown-source rejection remain intact; no data is rewritten. Retrieval and State admission are
the two raw-type consumers, and both use the resolver. Seventeen focused checks passed, including
actual immutable create/revise/reply Evidence through bootstrap/hydration into native State packets,
attributed-report admission, rejected governing overclaims and exact API replay. Ruff, changed-module
mypy, architecture, contracts and installed-package checks passed. An initial seam fixture included
unrelated untyped synthetic records; its failed log is preserved, and the corrected test uses the
exact real-source hydration packet. No runtime guard was relaxed. The duplicate Retrieval extraction helper
is removed. No schema, migration, provider stack, UI, remote deployment, scheduler or temporary
compatibility path is introduced. Original data and all historical proof remain.

API authentication here is a configured single local operator. The assessment is evidence-grounded
project status, not an audit of customer adoption. One successful case cannot establish population
quality, production throughput, employee ACL synchronization or continuous operation. Replay is
idempotency proof, not an injected crash-recovery test. Token counts and latency are measured; dollar
cost is not inferred from subscription usage.

Records updated: current position, dated journey, material decisions, reusable lessons, pilot plan,
this report and local runbook. todo.md is unchanged: no new scope deferral or cleanup agreement was
made. Remaining work is the explicitly unsuccessful qualification gate, not a hidden implementation
claim. Raw receipts remain untracked local evidence; no remote push was performed.
