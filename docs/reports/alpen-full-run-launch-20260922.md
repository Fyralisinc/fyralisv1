# Alpen current-runtime 50 percent launch — 2026-09-22

Operator pause, 2026-09-22: at the user's request, the detached v108 screen received an interrupt
while a model call was in progress. Its process and child model process are gone, and automation
`monitor-alpen-50-assimilation` is PAUSED. The database retains 36 complete batches, one interrupted
`running` batch, 317 published routes, 26,034 pending routes, and zero processing route leases.
The v04 screen log and 28 call artifacts remain; the interrupted command did not write a final v04
receipt. No continuation was launched. Resume must use a new versioned receipt and the durable
checkpoint after reviewing the interrupted batch and the lexical-latency finding below.

## Result

The current v108 company Assimilation runtime is active against a fresh clone of the complete
26,351-record Alpen import. The exact first-stage target preserves the previously frozen 50 percent
membership: 1,746 batches containing 13,158 Evidence records. The original `run5` database, failed
canaries and historical receipts remain unchanged.

The execution database is `fyralis_alpen_full_20260922_v1`. It started with all 118 migrations,
26,351 pending routes, and zero batches, State versions or Goal versions. The frozen preflight is
private at `~/fyralis-company-trial-alpen/full-run-20260922-v1/preflight-v108-batch30-expanded.json`,
SHA-256 `8bd779d6bdd8ad4e5402be3f56ff86fe0d2211b4e3688d3a22559716859d3c73`.

## Failures found before release

The first clean canary stopped before a model call because a seven-record request rendered to
115,070 characters against the old 100,000-character guard. The preflight had bounded mandatory
source context but had not proved the complete provider envelope. That database and failure receipt
are preserved. The executable plan now retains exact membership while allowing a 300,000-character
envelope and 40,000-character bootstrap context.

The first expanded canary then exposed a separate 60-second MCP tool cap during
`apply_identity_decisions`. The model recovered within the same conversation, but the cap was below
an observed valid 67-second identity application in the third canary. The cap now scales with the
provider deadline up to 300 seconds. One focused command-construction regression, Ruff and formatting
pass. A broader provider selection also encountered one pre-existing Scientific Learning prompt
assertion unrelated to this timeout change; it is not counted as a passing gate.

## Live release gate

Three current-runtime batches covering 24 real Alpen records completed with one physical model call
each. All three were semantic successes, with zero abstentions, partials or missing routes. Together
they produced 17 State effects, two Goals with declared and inferred standing, one open Investigation,
and activated Search. Reported usage was 2,056,904 input tokens, 1,837,440 cached input tokens, 27,981
output tokens and 10,613 reasoning-output tokens. These are an expensive quality gate, not a throughput
or cost forecast.

## Active execution

Detached screen `fyralis-alpen-50-v108` runs GPT-5.6-sol at medium reasoning with a 1,200-second
provider timeout, 300-second MCP timeout, 300,000-character rendered-envelope guard and 40,000-character
bootstrap budget. The target permits at most 5,238 physical calls; the full preflight acknowledgment
is 6,567 because its preserved plan also contains the untouched second half. Heartbeat automation
`monitor-alpen-50-assimilation` is active and remains quiet during normal progress.

### Durable recovery after batch 29

The first bulk process completed 29 batches, then batch 30 remained open across a long native tool
conversation until its tenant lease expired. Evidence, the unfinished shared session and every
successful prefix receipt remained durable. Recovery exposed a second defect before publication:
MCP runs callbacks on worker threads, while the first lease-renewal repair tried to renew before
restoring the callback's ownership context. That attempt and its log/call artifacts are preserved.

The repaired callback now establishes the exact tenant/owner context inside the worker thread before
renewal or storage access. Cleanup may renew only a still-matching owner and records this particular
host interruption as retryable; a replacement owner remains fenced. Thirteen PostgreSQL soundness
checks, including a worker-thread regression, plus Ruff and formatting pass. A one-batch recovery
canary for batch 30 completed as `think-50-percent-v108-03-canary` with one physical model call,
seven State effects, three additional Goal versions, and no abstention, partial or failed batch.
The database now has 30 completed prefix batches, 269 published routes, 206 State effects and 27
Goal versions. The remaining 1,716 target batches are running in detached screen
`fyralis-alpen-50-v108` with versioned `think-50-percent-v108-04` output and the same database,
frozen membership, model and limits.

### Lexical latency correction

The earlier performance plan's claim of bounded eight-term lexical execution does not hold for this
current runtime. The batch-36 bootstrap text generated 756 OR terms. On the full 26,351-Evidence
database, `EXPLAIN ANALYZE` measured 53.4 seconds for the lexical query; its broad OR matched every
Evidence row and forced a sequential scan plus ranking and term-frequency work. The actual bootstrap
took 60.9 seconds. A read-only eight-term variant took 1.6 seconds, and a no-lexical bootstrap took
0.94 seconds, but removing lexical changed the selected context (13 versus 18 visible Evidence
entries). These are diagnostic probes, not an approved retrieval-quality replacement. No production
query, schema, model, preflight, or running process was changed. The prior small-corpus gate must not
be cited as proof of full-corpus latency.

## Lifecycle

- Added: fresh migrated execution database, three preserved canary databases, versioned preflights,
  provenance, live receipts/logs, detached run and updated monitor.
- Modified: the Codex MCP tool timeout cap and shared-worker lease renewal/retry cleanup, with
  focused regressions.
- Superseded: the 100,000-character canary plan and historical paused-run continuation for new work.
- Preserved: original import, `run5`, all failed databases and receipts, exact target membership,
  v107 readability, model/reasoning quality, Evidence authority and admission rules.
- Retired: no persisted contract, migration, compatibility path or historical artifact.
- Remaining: finish the active target, verify exact membership and semantic accounting, run the
  representative quality closeout, then process Goal Gap/Next/Outcome and Learning separately.
