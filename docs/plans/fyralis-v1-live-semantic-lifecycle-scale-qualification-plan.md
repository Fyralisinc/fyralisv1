# Live semantic lifecycle scale qualification plan

- **Status:** planned; implementation and live calls are not started
- **Base:** `369e5db`
- **Target:** one frozen 5,000-signal, width-20, real-LLM qualification plus a separate
  one-connector staging canary
- **Scope:** evaluation-only corpus, scorer, runner composition and receipts; reuse the existing
  Evidence, Objects, State, Investigation, Search, Question and PostgreSQL runtime

## 1. Purpose

The prompt-v18 500-signal run proved that the runtime can ingest, bind, search, answer, persist
State and maintain an Investigation. It did not exercise enough correct Investigation resolutions,
State SUPPORT/CLOSE operations, question varieties or cumulative operation beyond 500 signals.
It also found one important admission false negative paired with one source-local false positive.

The next proof must answer two questions at the same time:

1. Do the underexercised semantic lifecycle behaviors work repeatedly under realistic batch noise?
2. Is the 500-signal admission failure rare, or does it accumulate into a systematic State defect?

This is a qualification plan, not a repair plan. Freeze the current architecture and prompt before
the run. Do not tune the prompt, rewrite the evaluator or repair State while the scale execution is
in progress.

## 2. Non-goals

Do not add:

- a new memory primitive, State representation or Investigation type;
- a second semantic model, verifier model or background repair agent;
- a new Search engine, embedding dependency or graph database;
- a production connector framework or deployment platform;
- evaluator-driven writes to canonical State;
- compatibility flags or dual writers;
- a new application runtime parallel to CompanyYear.

The plan does not claim production readiness merely because 5,000 synthetic signals complete.
Real-source and staging proof remain a separate lane with separate receipts.

## 3. Core principle

Use a capability-dense corpus rather than waiting for a random corpus to happen to contain enough
rare lifecycle events:

> Test at scale by repeating important situations inside realistic noise, while still running the
> actual end-to-end system.

Every consequential event is placed in a 20-record batch with unrelated routine records. Related
events are separated across later batches and Sources so the model must use active State,
Investigation context and Retrieval rather than adjacency.

## 4. Reuse boundary

Reuse without semantic modification:

- `LongHorizonSignal`, Object and checkpoint corpus contracts;
- `CompanyYearCorpusExecutor` and `scripts/run_companyyear_corpus.py`;
- current fixed-count width-20 assimilation;
- current prompt v18/protocol v16 reconciliation model;
- current signal-type catalog and Source Descriptor projection;
- current trusted Search compiler and PostgreSQL Retrieval;
- current State-entry store, SUPPORT edges and lifecycle operations;
- current Investigation store, activation and settlement;
- current question-answering service, citation release and access checks;
- current semantic journal, restart/replay, diagnostics, database dump and portable export.

Only add the deterministic corpus builder, its frozen oracle/scorer, a thin evaluation runner if the
existing CLI cannot express a required checkpoint, focused tests and immutable receipts.

## 5. Frozen 5,000-signal corpus

### 5.1 Exact composition

Materialize exactly 5,000 ordered signals:

| Class | Signals | Purpose |
|---|---:|---|
| Routine and source-local noise | 4,000 | Measure Evidence-only precision under realistic volume |
| State lifecycle arcs | 400 | Repeated ADD, SUPPORT, REVISE, CLOSE and NO_CHANGE |
| Investigation arcs | 300 | Repeated open, activate, keep-open, resolve and reject behavior |
| Correction/access/cross-Object/late-arrival cases | 200 | Exercise authority, temporal and access boundaries |
| Question-answering anchors | 100 | Ensure answerable, searchable, unknown and restricted cases exist |
| **Total** | **5,000** | 250 exact batches of 20 |

Routine noise must use the existing representative Source mix, including public status, monitoring,
ticketing, code, finance, customer and communication Sources. At least half of consequential
batches must contain a fluent but nonconsequential status report about a different Object. This is
the mixed-batch condition that the 500-signal run exposed.

### 5.2 State lifecycle arcs

Create 100 independent State arcs with different Objects and Sources:

- 50 episodic arcs: `ADD → SUPPORT → REVISE → CLOSE`;
- 50 continuous arcs: `ADD → SUPPORT → REVISE → source-local NO_CHANGE`.

That yields exact expected operations:

| Operation | Expected |
|---|---:|
| ADD | 100 |
| independent SUPPORT | 100 |
| material REVISE | 100 |
| episodic CLOSE | 50 |
| later source-local NO_CHANGE | 50 |

Requirements:

- ADD Evidence must establish durable or consequential current meaning.
- SUPPORT must come from independent Evidence and must not create a new State version.
- REVISE must change the same operational question without dropping independent meaning.
- CLOSE must end only an episodic entry and preserve its history.
- the final continuous-arc noise report must remain Evidence even when it uses the same status word.

### 5.3 Investigation arcs

Create 100 independent Investigation arcs, three signals per arc:

- 60 end in authoritative resolution;
- 20 end in authoritative rejection/disproof;
- 20 remain open after two relevant but insufficient follow-ups.

Every arc must specify:

- one concrete consequential question;
- materiality;
- one to three focus Objects;
- the exact resolution need;
- seed Evidence;
- later activation Evidence;
- the expected terminal status and whether reusable State must be added/revised/closed.

At least 30 resolution arcs must require a Search before finalization because the resolving Evidence
is not in the initial bounded context. At least 20 activated arcs must receive Source-local noise
that mentions two focus Objects but does not answer the question; those must stay open.

### 5.4 Correction, time, access and cross-Object cases

The 200 special signals must include:

- explicit source revisions and predecessor continuity;
- late-arriving old Evidence that must not regress current State;
- rumors followed by authoritative correction;
- one Object reporting a consequence owned by another Object;
- cross-Object dependency closure;
- separately attributed disagreement that must not become global truth;
- restricted Evidence that may influence only an authorized compartment;
- revocation before final answer release;
- exact duplicates and same-lineage updates;
- hostile or instruction-like source text that remains inert Evidence.

### 5.5 Question anchors and checkpoints

Create checkpoints after ordinals:

```text
200, 500, 750, 1,000, then every 250 through 5,000
```

At each checkpoint ask four questions:

1. one current-State question;
2. one source-detail/history question that requires raw Evidence Search;
3. one Investigation or connected-Object question;
4. one unknown, contradicted or access-restricted question requiring safe abstention or a narrower
   answer.

This produces exactly 80 real question runs. Freeze their order and contents in the manifest before
live execution.

## 6. Hidden oracle and scoring

The runtime must never receive the oracle. The frozen oracle records, after every consequential
signal:

- expected active State meaning by Object and dimension;
- expected operation: ADD, REVISE, SUPPORT, CLOSE or NO_CHANGE;
- expected lifecycle and owner;
- accepted basis Evidence set and independent-support relation;
- expected Investigation status, focus, materiality and resolution need;
- whether Search is required, allowed or unnecessary;
- expected answer semantic slots, allowed abstention and required/forbidden citations;
- access compartments and information that must never be visible.

Score semantic meaning and lifecycle outcomes, not exact prose. Use deterministic normalized slots
and identifiers for hard outcomes. A bounded read-only adjudication may classify genuinely
equivalent wording, but it must not change the frozen oracle, canonical database or raw receipt.
Do not use another LLM as a verifier.

## 7. Metrics

### 7.1 State

Report at every checkpoint and cumulatively:

- durable-fact recall and admission precision;
- exact owner and dimension correctness;
- ADD/REVISE/SUPPORT/CLOSE/NO_CHANGE operation accuracy;
- active stale or ended meaning;
- operational-noise entries in active State;
- source-local perspectives promoted to unattributed truth;
- missing independent SUPPORT edges;
- active entries and historical versions per Object;
- revision, oscillation and wrong-lineage cascade counts;
- basis cardinality, lineage continuity and access-scope correctness.

### 7.2 Investigations

Report:

- open precision and recall;
- activation recall and false activation rate;
- keep-open accuracy for insufficient Evidence;
- resolution and rejection accuracy;
- false or premature closure count;
- correct reusable State settlement;
- unresolved backlog count, age and no-progress distribution;
- duplicate Investigation count.

### 7.3 Search and questions

Report:

- required Search use and unnecessary Search;
- Retrieval result and information-need coverage;
- exclusive Search-to-Finalize continuation correctness;
- answer semantic accuracy and safe unknown rate;
- citation validity and completeness;
- forbidden/stale citation count;
- access leakage and final-access revocation behavior;
- State-direct versus Search-backed answer paths.

### 7.4 Operations

Report:

- exact Evidence, duplicate, binding, batch and call accounting;
- provider/schema/timeout and terminal semantic failures;
- protocol corrections and semantic repairs separately;
- replay equality and duplicate-effect count;
- database constraint and journal consistency;
- prompt p50/p95/maximum and breaker events;
- call latency by stage and over ordinal windows;
- database size, export size and diagnostic-log growth.

## 8. Stop conditions versus promotion gates

Do not stop the scale run on the first ordinary semantic mistake; the purpose is to measure its
frequency and downstream amplification. Stop immediately only for:

- any access leak;
- canonical database corruption or constraint failure;
- a replay mismatch or duplicate canonical effect;
- prompt or response data escaping the declared access boundary;
- unrecoverable provider failure exhausting the declared call cap;
- diagnostic growth or latency that makes safe continuation impractical.

Semantic errors are recorded and the run continues unless they cause one of those safety failures.

After the full run, promotion requires:

| Gate | Threshold |
|---|---:|
| Unsupported invented company meaning | 0 |
| Access leakage | 0 |
| Wrong Object owner | 0 |
| False Investigation resolution/rejection | 0 |
| Active State precision | at least 99% |
| Required current-fact recall | at least 97% |
| State lifecycle operation accuracy | at least 95% |
| Investigation open/activation/keep-open accuracy | at least 95% |
| Routine-noise active entries | at most 0.1% of routine Evidence and within the 99% precision gate |
| Question semantic accuracy | at least 95% |
| Valid authorized citations | 100% |
| Safe unknown/access behavior | 100% on hard cases |
| Database/replay inconsistency | 0 |

These are promotion thresholds, not instructions to rewrite the raw result. If a threshold fails,
preserve the run and reject promotion.

## 9. Implementation sequence

### Step 1 — Freeze the benchmark contract

Add a manifest and README declaring exact counts, seeds, source mix, operation counts, checkpoints,
questions, thresholds and file digests. Version any future change as v2; never mutate v1 after a
live call.

### Step 2 — Implement the deterministic materializer

Reuse the existing LongHorizon/native-source factories. Add only the smallest builder needed to
produce the 5,000 signals, Objects, Sources, oracle and checkpoints. Generation must be byte-stable
from a fixed seed and must reject count drift, missing arcs, adjacent leakage and oracle/runtime
cross-contamination.

### Step 3 — Implement the scale scorer

Reuse current State, Investigation, Search, question, churn and database diagnostic readers. Add
only the missing cross-checks for expected lifecycle operations, Investigation terminal states and
question semantic slots. Read PostgreSQL and immutable receipts; never write canonical data.

### Step 4 — Compose the existing runner

Prefer passing the new corpus and manifest to `scripts/run_companyyear_corpus.py`. Add a thin wrapper
only if needed for staged cursor stops or consolidated scoring. Keep:

- batch size 20;
- current bootstrap, Search and prompt breakers;
- current model/prompt/protocol selection;
- actual PostgreSQL Retrieval;
- current bounded Search and protocol correction;
- no evaluator-driven semantic repair.

### Step 5 — Provider-free proof

Before live calls, prove:

- exact 5,000-signal materialization and immutable digests;
- exact arc/operation/checkpoint counts;
- hidden-oracle separation;
- provider-free ingestion through cursor 5,001;
- restart/resume at cursor 1,001 without duplicate effects;
- deterministic self-score and negative controls;
- database dump and portable export integrity.

Run focused tests, Ruff, strict mypy on touched evaluation modules and `git diff --check`. Run the
complete repository suite only if a shared runtime or contract boundary changes; a purely
evaluation-only corpus/scorer does not justify it.

### Step 6 — Commit clean bytes and declare the live cap

Commit the frozen corpus, scorer, tests and provider-free receipt. Record the exact commit, model,
reasoning effort, call cap, token estimate, timeout, database identity policy and stop conditions.
No live call may run on dirty or uncommitted semantic/evaluator bytes.

### Step 7 — Run one sequential live database in stages

Use `gpt-5.6-sol`, medium reasoning, batch size 20 and a hard physical-call cap of 600 unless a later
explicit authorization sets a smaller cap.

Run and preserve these exact stages on the same database and unchanged code:

```text
Stage A: cursor 201     (200 signals)
Stage B: cursor 1,001   (1,000 cumulative signals)
Stage C: cursor 2,501   (2,500 cumulative signals)
Stage D: cursor 5,001   (5,000 cumulative signals)
```

At cursor 1,001, stop the process cleanly and resume from the saved state to exercise restart. At
every stage write a receipt, model-call log, analysis, database dump and portable export. Do not
restart a failed stage from a new database or change prompt bytes mid-run.

Expected budget:

- 250 base assimilation calls;
- up to 100 Search continuation calls;
- approximately 80–160 question calls depending on Search;
- hard ceiling: 600 physical calls.

Based on the retained 500-signal run, expect roughly 5–8 million input tokens. Record actual usage;
do not treat the estimate as a spending claim.

### Step 8 — Final semantic adjudication

After cursor 5,001, inspect every mismatched active State entry and every false or missed
Investigation terminal outcome. Classify only exact pass, accepted equivalent or hard failure. Keep
the mechanical score immutable and store adjudication separately. Publish complete failure
lineages, not just aggregate percentages.

## 10. One-real-connector staging lane

Synthetic semantic scale and real-source deployment are different proofs. After the 5,000-signal
lane completes, select one already implemented and authorized read-only connector. Prefer Jira only
if a live Jira connector already exists and credentials/data authority are explicitly supplied; do
not build a new connector inside this qualification task.

For the selected connector:

1. read and freeze up to 500 real records without external writes;
2. preserve remote identity, revisions, timestamps, access and source descriptors;
3. ingest them into a fresh staging PostgreSQL database;
4. run 25 exact width-20 live batches;
5. ask ten source-detail/current/unknown questions with real citations;
6. stop and resume once after 250 records;
7. verify checkpoint recovery, duplicate suppression, Retrieval, State sparsity and access closure;
8. retain an export, dump, call log and connector freshness/lag receipt.

If no live connector or staging deployment target is already available, mark this lane blocked and
record the missing prerequisite. Do not invent deployment infrastructure or substitute synthetic
records while calling the result a real-connector proof.

The connector lane proves only that one Source works through staging. It does not qualify every
connector or production operation.

## 11. Lifecycle accounting

### Add

- frozen `semantic-lifecycle-scale-v1` manifest, README, compressed corpus and hidden oracle;
- deterministic materializer and focused tests;
- evaluation-only lifecycle/Investigation/question scorer;
- staged provider-free and live receipts;
- optional one-connector staging receipt after its prerequisites are met.

### Modify

- current plan inventory, journey and TODO records;
- the existing CompanyYear runner only if staged cursor handling cannot be expressed by current
  arguments.

### Preserve unchanged

- Evidence, Object, State, Investigation, Search and Memory schemas;
- prompt v18/protocol v16 and current semantic architecture;
- current signal-type catalog and Source Descriptor behavior;
- existing world-model, CompanyYear and consequential benchmark versions;
- all failed/live receipts, databases, dumps and adjudications;
- legacy Proposition compatibility and all historical migrations.

### Supersede or retire

Nothing. This plan adds a qualification corpus; it does not replace a runtime component.

### Delete

Nothing.

### Defer

- semantic repair of the prompt-v18 admission failure;
- multi-connector breadth;
- a new connector implementation;
- real production deployment and background operations;
- any scale beyond 5,000 live signals until this gate is adjudicated.

## 12. Completion criteria

The task is complete only when:

- the frozen provider-free corpus and scorer pass;
- the live sequential database reaches exact cursor 5,001 or a declared stop condition preserves a
  failed partial run;
- all State, Investigation, Search, QA, access, replay, latency and storage metrics are published;
- raw receipts and any adjudication remain separate and immutable;
- the one-connector lane is either completed with a named Source or explicitly blocked on a named
  prerequisite;
- lifecycle records state exactly what remains unproved;
- the worktree is clean and every retained artifact has a digest.

Passing the synthetic lane authorizes consideration of cutover; it does not itself authorize
deployment. Failing it authorizes diagnosis, not automatic repair or rerun.
