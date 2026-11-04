# Varied native live qualification — 2026-09-26

## Result

Three sequential GPT-6 Sol/high batches published the exact 22 + 19 + 13 incoming
records: 81 State versions, ten new Goals, 19 Objects and 141 binding rows. Each
used one physical model invocation, two actual Search rounds and zero validation
repairs. Exact replay spent zero additional calls. These are incoming routes;
some material was previously visible through Search.

The broader Goal coverage gate **failed**. Mainnet readiness was recovered after
a general prompt clarification, but HR-system migration remained State-only.
Telemetry implementation/comparison and recruiting outcomes require pursuit
classification review. A single-source HR reassessment also proposed no Goal.
Do not call the whole Alpen corpus or production qualified. Production v114
remains paused and untouched.

## Frozen attempts and provenance

- Control: `fyralis_varied_v130_20260926_01`, cloned the completed fresh 18-record
  checkpoint `fyralis_fresh_v130_20260926_02`; ran only preflight index 3.
- Candidate: `fyralis_varied_v131_20260926_01`, cloned the same pre-batch checkpoint;
  reran exact index 3, then indexes 4 and 5 sequentially.
- Diagnostic: `fyralis_varied_source_only_20260926_01`, cloned the completed candidate
  and reassessed the original HR source without an external question or a named
  missing pursuit. This later context differs from the original mixed batch.
- Preserved [control bundle](/Users/rachinkalakheti/fyralis-company-trial-alpen/qualification-20260926-varied-v130/)
  and [candidate bundle](/Users/rachinkalakheti/fyralis-company-trial-alpen/qualification-20260926-varied-v131/):
  selections, original sources, source expectations outside the model prompt,
  runtime/driver hashes, per-batch baselines, requests, MCP receipts, proposals,
  readbacks, deltas and source audits. Earlier failed runs remain unchanged.
- Current versions: State v120/native v131, native batch wire v12; model GPT-6 Sol,
  high reasoning. No migration, schema or configuration-shape change.

## Source quality findings

This is a source-first working-agent audit, not a blinded independent evaluation
or a proof that every source detail was retained. No confirmed false claim or
wrong owner was found in the reviewed output. Important qualifications survived:

| Batch | Observed retention | Remaining limitation |
| --- | --- | --- |
| 22 records | Mainnet hardening/readiness pursuit; Oshi partnership effort; UI and bridge work; security work; draft OL limitations and unfinished proving; uncertain timelines | Control retained DV circuit numerical counts that the retry omitted. Bridge ownership remains uncertain. Individual versus company UI Goal attribution differs. |
| 19 records | Unsigned Earn terms; unfinished handoff/code salvage; Mosaic security work; removed RPC endpoint versus unresolved IAM/crashloop; sustained writer starvation; trademark application versus registration | HR migration was saved in State without a Goal. Koshi was not automatically equated with Kochi/Oshi from spelling alone; identity remains unresolved. |
| 13 records | Reth forwarding/catchup and bypass limitations; parked Grafana work and opnet exception; unsigned Ledger terms; prospective hiring/start dates; illustrative liquidity size; proof/recovery and operator assumptions | Telemetry implementation/comparison is State-only. Recruiting pursuit classification remains a review candidate. Stipend count/type ambiguity is preserved. |

The matched 22-record control saved six Goals but omitted the core readiness
pursuit in `ev_a4079dd4c43fd06017138810a17810ac`. Candidate v131 saved that pursuit
and six other source-supported pursuits. Outputs also differ in State detail and
attribution, so this is neither full semantic parity nor proof of a sole causal
prompt fix. There was no attempted readiness Goal rejected by the validator.

## Prompt change and unresolved diagnosis

The rendered v130 guidance placed readiness among State duties and illustrated
inferred plans mostly through products and integrations. Revised shared Goal
guidance distinguishes **current readiness** from an **intended future readiness
or reliability outcome** being pursued by a grounded owner. Native source-reading
guidance now includes engineering and readiness plans. State/native versions
advance to v120/v131; saved live rendering verifies delivery.

No per-source reasoning-justification rows or missing-Goal semantic veto were added.
The model still owns pursuit classification and uncertainty. The HR source
(`ev_02de4e5fb396aeec964ef34c0ed89582`) describes moving from HiBob to Vacation
Tracker, but both the mixed and uncued single-source proposals leave that change
only in State. Simply reducing batch size did not demonstrate a remedy. We cannot
infer the model's private reason from an absent update. Distinguishing a lasting
project outcome from a one-off action, together with ownership, is the next
bounded semantic question; more validator relaxation does not address this omission.

## Every repair and amendment

1. The v130 control and all three v131 mixed batches had **zero validator repairs**.
2. Batch 4 voluntarily amended its settled State draft: corrected a naming/trademark
   statement and added announcement-readiness and OL structural-limit State.
   Goals were unchanged. This was not a host rejection or an additional model call.
3. The single-source diagnostic settled a no-change proposal. After the CLI ended,
   the shared provider applied empty identity finalization again, reissued retained
   context, and treated those upserts as unread. It attempted terminal identity
   repair; the one-call guard blocked a second invocation. Original `failure.json`,
   logs, first request, settled proposal and draft digest remain preserved.
4. Fixed that observed host bug: when identity is already ready and the reviewed
   submission has `identity_batch:null`, finalize its semantic payload without
   another empty apply. Genuine terminal identity submissions still apply and
   retain their unread-context gate; canonical admission and snapshot fences remain.
5. Recovered the **unchanged captured diagnostic proposal**, then exact-replayed
   it with **zero model calls**. State versions remained 174, Goal versions 21 and
   Objects 2,982 before/after recovery. No missing Goal was inserted by the harness.
   See [recovery proof](/Users/rachinkalakheti/fyralis-company-trial-alpen/qualification-20260926-varied-v131/source-only/batch-6/captured-recovery-proof.json).

## Actual usage

Provider-reported tokens are actual, not estimates. CLI totals include internal
conversation/tool context; one physical invocation is not one minimal prompt.
`cost_microusd:0` is unpriced accounting, not evidence of free usage. Search counts
below come from actual tool receipts; the driver's inline-search counters omit
these shared-session calls.

| Attempt | Input | Cached subset | Output | CLI seconds | Physical calls |
| --- | ---: | ---: | ---: | ---: | ---: |
| v130 control, 22 | 841,876 | 733,696 | 10,511 | 367.403 | 1 |
| v131, 22 | 647,307 | 546,048 | 9,306 | 328.286 | 1 |
| v131, 19 | 737,867 | 631,296 | 13,097 | 449.321 | 1 |
| v131, 13 | 755,334 | 664,704 | 7,932 | 290.927 | 1 |
| Single-source diagnostic | 180,554 | 125,440 | 1,066 | 45.126 | 1 |
| All attempts | 3,162,938 | 2,701,184 | 41,912 | 1,481.063 | 5 |

The three v131 mixed batches alone consumed 2,140,508 input tokens, including
1,842,048 cached and 298,460 uncached; 30,335 output tokens and 1,068.534 CLI
seconds. High cached input persisted with no mixed-batch repair calls, so repairs
are not necessary to produce this usage. This single matched retry does not
establish stable latency or token savings.

## Verification and lifecycle

- Prompt/Goal tests: 78 checks passed across topology, Goal reconciliation and
  direct State/Goal decisions. Actual live request contains the new guidance.
- 82 focused host/native/PostgreSQL checks passed. Terminal regression covers
  changed and unaffected State with retained upserts,
  plus genuine new State that must be reviewed before a changed draft settles.
  The PostgreSQL captured-proposal proof exercises durable publication/replay.
- Native MCP fixtures now return the real identity receipt's empty
  `local_to_object_ids` map. The old terminal-double-apply expectation is retired.
  Standalone unread-context rejection remains covered.
- Scoped Ruff and `git diff --check` pass. Final host regression result is recorded
  in the bundle's terminal engineering checks.
- Active producer/consumer scan: shared batch runner, CompanyTrialProvider,
  qualification adapters, native/shared MCP tests and shared Goal composition.
  No active src/tests/scripts producer retains v119/v130 prompt constants.
  Standalone identity finalization is unchanged; historical versions/receipts remain.

Added isolated proof/audit bundles and this report/plan; modified Goal wording,
native guidance, prompt versions, shared terminal handling, focused fixtures/tests
and learning records. Removed ambiguous readiness wording and redundant terminal
empty apply. No new background work, flags, dual paths, schemas or migrations.
No temporary compatibility cleanup is postponed. Full source coverage, pursuit
quality, downstream qualification and production remain existing open gates.
