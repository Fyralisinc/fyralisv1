# Post-model latency investigation — 2026-09-30

## Finding

The 42.87-second batch-124 tail is dominated by repeated preparation, not necessary
validation or durable writes. The final path selects State five times, projects six
model turns, repeats admission, and enters the generic conversation setup even though
the model has already finished. A full-batch one-second target is not proven, but the
existing admission/write core is already near that scale.

No product code was changed and no model/embedding provider was called. Original
Alpen databases, workers and receipts remain intact. Measurements below use local
Postgres; they are not a guarantee for a remote production database.

## Method and proof boundary

1. Profiled validation read-only using batch 124's saved request and response.
2. Created a private clone of pre-batch V33 canonical data. Imported only the saved
   V34 workflow checkpoint (one batch, one attempt, twelve members, one session),
   marked incomplete with no terminal result. Warmed derived embedding vectors from
   V34. The saved proposal and frozen source membership were preserved.
3. Ran the actual native publication path against that clone, with provider entry
   points replaced by fail-fast guards. The profiler records only code/timing/SQL
   shapes; saved answer contents were not reviewed.
4. Replay published exact 12/12 routes. All eight new State rows matched V34,
   including IDs and values except timestamps. All three Goal IDs and records
   matched except creation timestamps. No canonical pre-state edits were made.
5. Ran isolated prepared-core and Investigation lookup comparisons, read-only.

The instrumented publication replay took 54.57 seconds, versus the original live
42.87 seconds. cProfile overhead, the reconstructed recovery entry point, warmed
vectors, entry catalog refresh and concurrent read-only diagnostic activity prevent
using that difference as a regression claim. Use its call structure and nested
attribution, not its wall time as a controlled live comparison.

## What actually repeats

| Step after model return | Current behavior | Evidence |
|---|---|---|
| Establish previously seen State/Goals | `session.turn()` rebuilds the context | First preview |
| Apply identity decisions | Identity checks and checkpoint writes | 0.78 s live; 1.07 s profiled |
| Establish post-identity context | Another `session.turn()` | Second preview |
| Fill Investigation reviewed IDs | Lookup wrapper omits its available `turn` parameter, triggering another preview | Third preview |
| Validate proposal | `validate_identity_proposal()` starts by calling `_preview_identity_state()` | Fourth preview |
| Publish | `conversation()` enters `_run_claimed()`, reloads State and replays Search/Goals | Fifth State preparation |
| Admit and apply | `_prepare_finalization()` is repeated after prevalidation discarded its first plan | Two admissions |

The profiled replay recorded 7,462 SQL executions, 211 connections, 100 State
discovery calls, 25 relationship traversals, 119 history loads, 150 Evidence hydration
calls and six `_turn_request()` calls. Connection establishment itself was only
0.51 seconds; a connection pool would not address the main problem.

The main nested totals were 28.79 seconds loading initial State, 8.10 replaying
Search, and 7.19 projecting turns. Do not sum these with their containing stages.

## Concrete cheap experiments

### Existing Investigation API: pass the prepared turn

Same request, lookup payload and prepared view, keeping fresh `expose()` authorization
and the actual Investigation store query:

| Mode | Time | SQL executions | Connections |
|---|---:|---:|---:|
| Current wrapper, reconstruct view | 7.595 s | 1,088 | 102 |
| Supply existing `turn=` | 0.288 s | 84 | 2 |

The complete result SHA256 matched. This is a measured 96.2% reduction for that lookup,
using an already-supported API. It needs wiring and regression tests, not a new cache.

### Actual admission with prepared context

Read-only full validation took 9.39 seconds: 7.80 context preparation, 1.29 turn
projection, 0.293 finalization-plan checks and 0.006 Goal admission. When supplied
the same prepared state and turn, the unchanged admission functions took **0.294,
0.272 and 0.271 seconds** across three samples. All accepted the same saved response.
Preparation is excluded from these samples; they do not prove full commit latency.

### Actual writes

In the private publication replay, `_finalize_transaction()` took **1.008 seconds**,
including its second admission pass, Goal handling and semantic journal completion.
Its State/Investigation `_apply_finalization()` portion took 0.267 seconds. Identity
admission and the outer batch receipt/outbox transaction are outside that one second.
This supports the feasibility of a short commit core, not a claim that the entire
post-model path already completes in one second.

## Recommended simplification

Use one prepared batch context and one admitted write plan through finalization:

`retained prepared context -> fresh dependency/access checks -> apply identity ->`
`refresh affected context if necessary -> normalize once -> admit once ->`
`atomically apply State/Goals + journal + routes`

### 1. Wire Investigation lookup to the current turn

Use the already-supported `turn=` argument for host completion of Investigation
review IDs. Keep the fresh authorization and scoped lookup; do not replace lookup
with blindly copying all catalog IDs. This is the smallest measured improvement.

### 2. Carry the prepared execution state through validation and publication

`prepare_identity_turn()` currently returns the request and rendered turn but discards
the execution state it assembled. Preserve that internal object for this batch's
finalization. Pass it to admission and the canonical execution core. Do not enter the
generic discovery/conversation initialization to publish a response already received.
Use the existing journal, lease, rollback, writer and outbox implementations.

Refactor the shared core so ordinary conversation and native atomic publication use
the same admission/apply functions. Do not build a second writer or bypass validation.
Return the admitted plan and Goal disposition instead of throwing them away and
recomputing them. Project the model-facing turn once per actual context version.

This removes two full preparations and repeated turn ranking. It cannot remove the
post-identity refresh safely without the next step.

### 3. Retain issued context and make identity invalidation precise

The pre-identity step needs the State/Goal IDs the model actually saw. Retain that
issued set as delivery metadata; recomputing retrieval is an expensive way to recover
it. On resumed work, reconstruct it once from durable receipts.

After identity admission, use its actual changes to determine affected context:
new Objects, newly relevant owner links, merges/retargets and changed bindings. A
no-change or provably covered case can keep the prepared context. A changed case
must refresh the dependent owners, relationships, history, Goals and query results.

Object-set equality alone is insufficient: changed bindings can alter relationship
or history selection even when every Object already existed. Preserve the current
new-context review rule. If the model has not seen newly relevant State/Goals, use
the existing localized review path; do not let the host invent that semantic decision.

### 4. Keep one short transaction and batch the remaining checks

At publication, reauthorize the prepared context's dependency set, verify expected
Object/State/Goal versions, then admit and apply once. Reuse verified data only within
that transaction; never hold a transaction open during the model call. Batch repeated
Evidence/alias/Object checks and identity checkpoint persistence where the profile
shows repeated work. Preserve crash recovery and atomic receipt/route publication.

A one-second target requires this common path to do no global discovery, embedding
ranking, history selection or model-packet rebuilding after the response.

## Feasibility and performance gates

- **One-second admission:** directly supported by the prepared-core experiment.
- **Roughly 1–3 seconds for the ordinary full post-model path:** a design target worth
  testing, not a measured result. Existing identity admission and inner finalization
  together consumed 2.07 seconds in the profiled replay, before remaining overhead.
- **One second for every possible batch:** not supported. Newly exposed semantic
  context can require a localized model review, and remote database latency matters.
- Merely moving preparation earlier would make the tail look faster without reducing
  batch time. Require both full-batch and post-model measurements.

Implement in the above order and use provider-free gates first:

1. Same prepared turn/result hashes; exact State/Goal effects and route IDs on saved
   replay, allowing only expected timestamps to differ.
2. No repeated preparation for unchanged context, no discarded/recomputed admission
   plan, no discovery/ranking during the prepared commit fast path.
3. Changed identity context, new owner/relationship, merge, changed State/Goal version,
   revoked alias/Evidence, retained history, incomplete Investigation catalog and
   recovered-session cases exercise the correct refresh/rejection path.
4. Inject failures after identity, State writes, Goal writes and before route publication;
   prove rollback and exactly-once recovery. Access checks must remain fresh.
5. Only after these pass, run one isolated live batch with the existing one-call stop
   guard. Keep model/reasoning/context quality unchanged and measure whole-batch time.

## Proposed lifecycle

Add one internal prepared-context handoff and admission result; modify native
finalization and the shared execution-core consumers. Retire repeated context rebuilds,
repeated packet projection and throwaway admission plans in this path. Preserve
canonical contracts, schema, migrations, model prompt, journal/receipt formats,
ordinary conversation, authorization and all historical runs. No persistent cache,
feature flag or migration is justified by this investigation.

## Evidence

Artifacts: `/Users/rachinkalakheti/fyralis-company-trial-alpen/post-model-latency-audit-20261001`

- `validation-profile.json` / `.txt`
- `publication-profile.json` / `.txt`
- `prepared-core.json`
- `investigation-lookup.json`
- `replay-manifest.json`, `replay-verification.json`
- Reproducible profiling and private-clone preparation scripts.

Product code references (runtime `b163c4b6`):
`app/shared_identity_batch.py` `_run_atomic_native`, `_complete_investigation_review_ids`,
`_BatchSession.turn`, `validate_proposal`, `lookup_investigations`;
`semantic_loop/runtime.py` `prepare_identity_turn`, `lookup_investigations`,
`validate_identity_proposal`, `_run_claimed`, `_prepare_finalization`,
`_finalize_transaction`, `_turn_request`.
