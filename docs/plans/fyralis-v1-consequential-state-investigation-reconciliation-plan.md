# Consequential State and Investigation reconciliation plan

- **Status:** v2 priority/scoring repair passes provider-free; focused live v2 and the explicitly
  authorized 10,000-signal diagnostic remain pending
- **Base:** `39b52502bdb837fdd27f83da3421e0e8a70366f9`
- **Scope:** repair prompt-v16's admission failure by reusing the existing State, Search and
  Investigation components; do not add a memory primitive, semantic verifier or persistence schema

## Goal

Make the State-only company-learning path apply one coherent rule:

> State is consequential current understanding. An Investigation is consequential unresolved
> understanding. Read broadly and write narrowly.

New Evidence must support four independent outcomes:

1. Evidence only.
2. State only.
3. Investigation only.
4. State plus Investigation.

An activated Investigation may later continue, resolve, reject or cool without forcing a State
write.

## Proven failure

The retained prompt-v16 500-signal run was mechanically healthy but semantically imprecise. Nine of
11 active entries were grounded in Evidence explicitly marked operational noise. The statements
often said that a public or operational Source did not establish broader internal status, yet still
persisted the scoped report as `public execution status`. The primary defect was therefore State
admission, not missing attribution, storage capacity or broad connected-State retrieval.

Read-only adjudication classifies the 11 active entries as nine Evidence-only outcomes, one State-
only architecture proposal and one State-plus-Investigation integrated plan. The exact mapping is
preserved beside the historical run bundle in `consequential-admission-forensics.md`.

## Smallest implementation

### Reconciliation contract

Extend the existing evaluation-only `BeliefReconciliationRequest` with activated Investigations,
allowed tools and bounded Search state. Extend its output with existing `InvestigateCall`,
Investigation decision calls and Search questions. Keep State trigger accounting independent from
Investigation use: an Evidence item may be State no-change while opening or advancing an
Investigation.

Every provider-authored State belief also reports a transient admission diagnostic:

- `direct_durable`;
- `existing_consequence`; or
- `new_consequence`;

plus one sentence naming the consequence. Trusted code discards these diagnostics before
persistence; no migration is needed.

### Runtime

Reuse the current trusted Search executor, Investigation store/admission, Object-State store,
journal, access checks and replay. State-only assimilation activates bounded matching
Investigations, loads their focus Objects' current State, and exposes typed focus handles. The
compiler maps the model response deterministically to existing calls in Object order, new-
Investigation order and activated-Investigation order.

Search remains exclusive and bounded. Search and new-Investigation admission are both available in
the first reconciliation turn; choosing Search still returns a Search-only response, while choosing
finalization must account explicitly for Investigation admission. State-only CompanyYear uses
`SEARCH + OBJECT_STATE`, up to two Search rounds/two questions, two new and three activated
Investigations per run. Zero-budget control configurations remain legal.

Reusable Investigation resolution may settle into a related State add, revise, close or support in
the same finalization, as well as the legacy Proposition path. State-only protocol correction and
semantic repair remain on the same reconciliation contract; no older direct-operation prompt is
selected.

### Prompt

Prompt v17 replaces “careful attribution is sufficient” with consequential admission. Novelty,
currentness, disagreement and possible future usefulness are explicitly insufficient. It defines
the four outcomes, bounded Search, selective opening, active-Investigation progress and State-backed
reusable resolution.

## Lifecycle accounting

### Add

- frozen `signal-semantics-plurality-v4`, preserving all 18 v3 cases byte-for-byte and adding ten
  consequential/Investigation cases;
- a provider-free v4 runner receipt;
- exact prompt-v16 500-signal admission forensics;
- focused compiler, provider, Search projection and PostgreSQL State-plus-Investigation tests.

### Modify

- selected belief-reconciliation request/output/compiler;
- selected provider payload, strict schema, parser and prompt;
- State-only runtime Investigation activation, focus-State loading, allowed tools and reusable
  settlement;
- State-only CompanyYear capability/configuration and evaluation runner;
- current lifecycle records.

### Supersede

- State-only prompt v16 with v17 and protocol v14 with v15;
- the State-only suppression of Investigation activation/opening;
- Proposition-only reusable Investigation settlement.

### Preserve

- immutable Evidence, Objects and all current State/Investigation persistence schemas;
- legacy Memory/Proposition runtime behavior;
- access closure, atomic finalization, replay and existing Search implementation;
- migrations, v1-v3 benchmarks, historical databases, failed receipts and exports;
- zero Search/Investigation budgets used by controls and isolated assays.

### Delete or retire

Nothing. There is no feature flag, dual writer, new table, background worker, semantic verifier or
second reasoning model.

### Deliberately postpone

- broad company-wide semantic retrieval and new connected-State graph expansion;
- fuzzy Investigation merging, background Investigation processing and reviewer UI;
- another 500-signal run until focused live v4 and a fresh 100-signal width-20 gate pass.

## Proof sequence

1. Freeze and hash the exact prior-run adjudication and v4 benchmark.
2. Pass all 28 provider-free v4 cases through actual request/output/compiler contracts.
3. Prove Search projection includes newly retrieved Evidence and Source descriptions.
4. Prove PostgreSQL Investigation-only opening, later activation, State-backed reusable resolution,
   restart and replay without any Proposition or migration.
5. Pass focused provider/runtime/Investigation/CompanyYear tests, Ruff, strict mypy and digest checks.
6. Run the complete repository suite once because shared contracts and runtime composition changed.
7. On committed clean bytes, run the ten CS cases live once. Repeat only genuinely unstable roots;
   do not repair the architecture for a defensible equivalent representation.
8. If live roots pass, run a fresh 100-signal width-20 gate before considering another 500-signal
   evaluation.

Provider-free proof does not establish live semantic repeatability, scale, cutover, deployment or
production operation.

Steps 1-6 are complete. The frozen v4 provider-free gate passes 28/28 cases, focused runtime and
PostgreSQL proof passes, and the complete 929-test repository suite passes. Step 7's first raw live
run passed five exact cases; read-only adjudication accepted three equivalent correct outcomes and
identified one genuine source-local admission failure plus one timeout. The admission wording now
states that a Source's routine local view/status is not `direct_durable` without a concrete company
consequence. Only those two blocker roots require a clean-commit rerun. Step 8 and every
scale/cutover claim remain conditional on that result.

The first clean-commit blocker rerun proves CS01 fixed exactly. CS07 no longer timed out but returned
an invalid provider response, so it remains an operational/protocol blocker. One final CS07-only
retry on the same bytes is permitted; no semantic repair follows a repeated transport/protocol
failure.

That final same-byte retry returned the identical
`protocol_belief_reconciliation_response_invalid` category. Live calls stop here. Across responses
that reached semantic scoring, all nine distinct cases now have accepted current meaning: six exact
passes plus three adjudicated equivalents. CS07 has produced no valid semantic response, so step 7
and the 100-signal gate remain blocked on the Search-response protocol boundary.

The reviewed Search repair is now implemented without changing the runtime or persistence model.
The model-facing wire response contains exactly one `response` whose strict `anyOf` branch is either
`kind: search` with questions only or `kind: finalize` with State, Investigation and no-change
arrays. The existing internal reconciliation output, compiler, two-turn runtime, frozen snapshot,
Search executor, journal and stores remain unchanged. Prompt v18/protocol v16 separately render the
Search rule whenever Search itself is allowed; the prior prompt accidentally rendered Search
guidance only when an Investigation tool was also allowed. A diagnostic old-contract CS07 call then
returned a valid but wrong finalization that persisted the missing decision instead of searching,
confirming that the guidance omission was material even though it did not reproduce the earlier
invalid envelope.

Provider-free proof passes the strict phase schema/parser negatives, the existing Search compiler
and replay test, all 28 frozen semantic cases, and a new real PostgreSQL Search-to-finalize assay:
turn one requests the missing Vendor Nova acceptance record, actual Retrieval adds it, and turn two
finalizes the grounded Atlas belief in the same semantic run with two calls, one Search and zero
repair. Five prompt-sensitive Learning preflights were refreshed under new immutable versions.
Ruff, strict mypy, focused tests and the complete 936-test repository suite pass. Live CS07 and the
actual live Search-to-finalize assay remain the next gate; 100/500 signals remain conditional.

The first actual live-assay attempt reached no model reasoning: the provider rejected the new
schema because each `const` discriminator also requires an explicit string `type`. The assay then
exposed its own missing empty-response failure receipt. Both narrow defects are fixed: Search and
Finalize `kind` fields now carry `type: string`, and the assay preserves provider errors and retained
database evidence instead of indexing an absent response. The failed receipt and database dump are
preserved under `consequential-search-live-v1/runs/live-20260827T214338Z/`. The real provider-free
Search loop and 21 focused post-fix tests pass; a clean live retry remains next.

The clean retry completed the entire live loop: turn one returned Search-only, PostgreSQL Retrieval
added the authoritative Vendor Nova acceptance Evidence, and turn two returned Finalize-only with
two calls, one Search and zero repair. The raw assay required a new State entry and therefore marked
the run failed when the model chose `NO_CHANGE`. Separate immutable adjudication accepts that result:
the retrieved record showed the prerequisite was already satisfied, there was no active predecessor
to close, and storing a completed episode would violate currentness. The evaluator now accepts either
grounded active State or an exactly accounted sparse-State finalization. No model, prompt, runtime or
architecture repair followed. Two more identical live repetitions remain before the ten-case gate.

Those two repetitions both pass with grounded State finalizations. Across the three accepted live
executions, every first turn is Search-only, every second turn is Finalize-only, actual PostgreSQL
Retrieval supplies the missing record, and totals are six model calls, three Searches, zero repair
and zero protocol correction. One valid run settled sparsely as `NO_CHANGE`; two wrote grounded
current State. Search-to-finalize repeatability is therefore qualified for this root. The full
ten-case live gate is next; scale remains conditional.

The fresh ten-case live gate completes all ten calls with zero transport/schema failure. Eight pass
the frozen raw scorer exactly, including CS07 Search. Separate v2 adjudication accepts CS03's same
explicitly uncertain State-plus-Investigation representation and CS08's same `corruption`/`corrupts`
lexical equivalent under the rules already frozen in v1. The live semantic gate therefore passes
10/10 adjudicated with no remaining blocker. A fresh 100-signal width-20 run is now authorized; 500
signals remains conditional on that result.

The fresh 100-signal width-20 gate now passes on committed prompt-v18/protocol-v16 bytes. It reached
the exact bounded cursor at ordinal 101 in five batches and six successful medium-reasoning calls,
with 100 append receipts, 99 unique Evidence rows, one exact duplicate, zero semantic failures,
zero Search/repair calls, zero State effects, zero Investigations and no quality stop. All 98 routine
records remained Evidence-only; the one revision also finalized without inventing current State.
The receipt SHA-256 is `48f0aba02c8068ddab3750a2e859c907327f11e296b4c95a12bbacb82080c6ea`.
Its `completed=false` field means only that the deliberate 100-record cap did not exhaust the
52,047-record corpus. This clears the fresh 500-signal width-20 gate and nothing beyond it.

The fresh 500-signal width-20 run completed exact cursor 501 with 32/32 successful calls, three
real Search continuations, zero repair, no quality stop and no high-churn lineage. The final memory
was sparse: two active State entries and one open Investigation across 493 unique Evidence rows.
However, semantic promotion fails. At ordinal 181 the model accounted the frozen authoritative
architecture-migration proposal as `NO_CHANGE`, then persisted an explicitly operational-noise
newsroom status from ordinal 184 and revised that wrong lineage from an operational-noise
Statuspage record at ordinal 417. Both State checkpoints therefore missed their one required fact.
The long-plan State plus Investigation and all three Search continuations were correct, but they do
not offset the false-negative/false-positive pair. Preserve the run and stop without repair or
rerun. Cutover, E040/E100, deployment and production remain blocked.

The later prompt-v19 500-signal run fixed that admission pair but stopped after Search returned its
already-visible trigger Evidence with broader Object bindings. The narrow provider-free repair now
reuses one canonical Evidence merge rule across compact Search, semantic exposure and reconciliation
projection. Immutable-field conflicts still fail closed; binding expansion remains model-visible,
but an already-visible handle contributes no new candidate result or authoritative progress. The
exact PostgreSQL failure shape completes with two turns, one Search, `new_result_count=0`, terminal
`NO_CHANGE` and exact replay. Separately, the exact 13,840-character CompanyYear long-plan record
compiles the intended conservative draft-plan State plus the focused unresolved Vendor-readiness
Investigation. Prompt v19/protocol v16, persistence, schemas, migrations and the retained failed
database are unchanged. Only the bounded clean-commit live Search and three-call long-plan gates may
follow; another scale run and cutover remain blocked.

The one bounded live repeated-Evidence execution crossed the repaired runtime boundary: the first
call requested Search, PostgreSQL returned the same Evidence with expanded bindings and zero new
results, reconciliation accepted it, and the second call began. That final call exceeded the
240-second transport timeout. The run made no State or Investigation write, left zero running
attempts and replays without new provider work. Preserve the failed receipt and do not retry or
repair this Search lane. This proves the deterministic live boundary no longer throws, but not live
Search-to-finalization repeatability. The independent three-call long-plan Investigation gate remains
authorized from clean committed bytes.

That exact long-plan gate then returned three schema-valid finalizations. All three compiled one
correct conservative draft-plan State entry and opened at least one consequential Investigation.
Two selected the documented program-plan versus engineering-tracker dependency-date conflict rather
than the frozen Vendor acceptance-suite target. The third opened three Investigations, including the
exact Vendor target plus the date conflict and customer-telemetry attribution. The raw one-State/
one-Vendor-Investigation gate therefore fails 0/3 even though State meaning and Investigation opening
each occur 3/3. This isolates the remaining semantic boundary as Investigation priority/selectivity
inside a rich document, not failure of the Investigation channel. Preserve the receipt and make no
prompt, scorer, policy or runtime repair without a new reviewed decision. No larger run is
authorized.

The user subsequently authorized one fresh diagnostic 3,000-signal run without reopening the
architecture. On clean commit `94990c1`, all 150 width-20 batches, 21 reconciliation scopes and 178
semantic runs reached terminal status. The run made 187 physical calls: 185 succeeded and two
timeouts recovered durably. Nine Searches finalized, the former signals 481-500 repeated-Evidence
failure did not recur, no semantic repair or quality stop occurred, and exact cursor 3001 was saved.
All five State-aware checkpoints and cited questions pass. Final State is sparse—35 active lineages
from 2,958 unique Evidence rows—with zero high churn and no weak public-status establishing source.

The semantic limit is equally clear. All three long documents formed useful plans/baselines in
State, but the database opened zero Investigations. The run therefore qualifies 3,000-signal
ingestion, batching, persistence, Search, durable retry, checkpoint questions and State admission;
it does not qualify natural-batch Investigation activation, post-1,000 questions, cutover,
deployment or production. Preserve the artifact and make no scale rerun or semantic change without
a new reviewed decision.

## Natural-batch Investigation admission repair

The focused-versus-natural discrepancy was primarily a trusted capability-issuance defect, not a
failure to include Investigation guidance. The isolated assay set `remaining_search_rounds=0`, so
`OPEN_INVESTIGATION` was issued. Normal CompanyYear reconciliation retained an unused Search round,
and trusted runtime code withheld `OPEN_INVESTIGATION`; the model could not open an Investigation in
the calls where the three long documents first formed State.

The smallest repair keeps one Assimilation call and all existing State, Search and Investigation
stores. It makes Search and Investigation opening available together while preserving Search-only
response exclusivity. Every non-Search finalization that can open an Investigation must return one
transient assessment: `open`, `covered_existing` or `none`. Trusted compilation rejects missing,
contradictory or unissued coverage claims and then discards the assessment; no schema migration or
new persistent memory type is introduced. Prompt v20 asks separately for the smallest
highest-consequence unresolved question after State reconciliation and requires consequence,
unresolvedness, realistic resolvability and specificity.

`mandatory-investigation-v1` freezes the exact three missed CompanyYear long documents by signal
and content digest plus ten negative/covered controls. Provider-free reference execution passes all
13 cases while Search remains available in every request. Focused compiler, provider, runtime,
State-admission and public-contract gates pass, including a real runtime request that offers Search
and opening concurrently. Six prompt-sensitive zero-call preflights were refreshed. Full mypy,
architecture, public contracts, I0-I10 and all 966 repository tests pass. The repository-wide format
wrapper remains red only because the installed Ruff version wants to reformat 11 untouched baseline
files; lint and every changed-file format check pass, and those unrelated files remain preserved.
At provider-free close, live repeatability remained a separate clean-commit gate; provider-free
proof alone authorized no 100/500/3,000-signal rerun.

The clean-commit positive live gate then ran all 30 authorized calls and failed raw promotion.
All responses were schema-valid; 29 finalized, all 29 opened exactly one Investigation and formed
correct plan/baseline State, while one chose Search. Read-only adjudication accepts 25/30 exact
Vendor-acceptance outcomes, identifies four supported dependency-date alternatives and one safe but
incomplete Search. Eight of the raw scorer's misses were only brittle contiguous-fragment failures.
Because exact priority repeatability is still 25/30, the negative, lifecycle and scale gates did not
run. Preserve the result and make no post-gate prompt, scorer, schema or runtime repair.

The reviewer-directed unchanged negative gate subsequently ran ten calls before prompt tuning. All
ten opened zero new Investigations; nine returned `none`, and the already-covered case returned
`covered_existing`. Its raw 8/10 score is another v1 evaluator defect: two authoritative records
correctly formed durable State while returning Investigation assessment `none`, but v1 required
`NO_CHANGE` for every negative. Investigation selectivity is therefore 10/10 on this focused set.

V2 preserves every v1 case and receipt. It classifies completed outcomes as `PREFERRED`,
`VALID_SECONDARY` or `INVALID`, marks Search `INCOMPLETE_SEARCH` until continuation, checks normalized
semantic components instead of contiguous prose, and keeps State admission independent from
Investigation admission. Prompt v21 adds one ordered attention rule only: direct gating power,
expected consequence, urgency, concrete resolvability, then specificity. It reuses the existing
assessment `reason` to compare the strongest alternative; no field or protocol was added. The v2
13-case reference, focused tests and six refreshed zero-call guards pass.

After focused v2 live execution, the user explicitly requires one fresh real-LLM 10,000-signal
width-20 diagnostic to reach exact cursor 10,001 even if semantic quality or repair performs poorly.
That run must preserve failures and continue/resume rather than stop on advisory quality. This
authorization does not convert poor results into promotion or authorize deployment/production.

## Post-10,000 semantic-commitment repair

The completed diagnostic exposed five focused inconsistencies without invalidating the execution
architecture: cross-source authority aggregation, belief-topic drift, overall lifecycle currentness,
two answer-path failures, and evaluator blindness to lineage. The approved repair is deliberately
narrow:

- preserve Evidence, State, Investigation, Search, Learning and every persistence schema;
- require every reconciliation belief to state its enduring topic, and reject an existing-belief
  write unless that topic matches the issued predecessor topic;
- aggregate source authority by topic, permitting qualified independent synthesis and explicit
  institutional acts without turning limited reports into unqualified truth;
- keep one continuous overall lifecycle topic while retaining only independently changing active
  conditions separately;
- rank exact Object names and aliases ahead of broad lexical State matches for questions;
- answer supported requested facts without inventing optional prerequisites, while preserving
  stage, date, value and modality;
- preserve the old CompanyYear score and add a separate versioned scorer that reports Object,
  dimension, currentness, meaning, time, support and answer completeness independently.

Historical pre-v22 reconciliation receipts may still deserialize a null redundant topic. Current
provider output and trusted compilation may not omit it. This compatibility exists only for reading
immutable evidence and has no current write authority; it can be removed only if historical receipt
readability is deliberately abandoned, which is not planned.

Provider-free closure requires the frozen five-case source-aggregation assay, exact topic-drift
rejection, exact-alias question selection, versioned semantic-commitment scoring, the existing
PostgreSQL Investigation settlement path, focused lint/type checks, one complete repository suite
and fresh versioned zero-call receipts. Only then may committed clean bytes run bounded live cases;
no new large CompanyYear run is part of this repair.

Implementation outcome: the repair stayed within those boundaries. The final current execution is
State prompt v25/protocol v21 and answer prompt v32. Focused live qualification passes 5/5
independent-source synthesis repetitions, 12/12 root topic/currentness repetitions, 2/2 saved-State
answers against an isolated clone of the retained 10,000-signal database, 3/3 semantic Investigation
resolutions and 5/5 Investigation rejections. The final complete repository suite also passes. Raw
failed receipts remain immutable beside the versioned semantic adjudicators that explain lexical or
representation-equivalent outcomes. No new mixed scale run was performed, and Search continuation,
scale selectivity/lifecycle, cutover, deployment and production remain outside this proof.

The subsequently authorized mixed scale gate ran without changing those bytes. Prompt v25 processed
exactly 500 signals in width-20 batches and reached cursor 501 in 32 calls. State-aware checkpoints
passed 2/2; one answer used real Search continuation and the later answer used State directly; the
intended Vendor acceptance Investigation opened from the natural long-document batch. Promotion is
rejected because two of 25 Assimilation batches exhausted semantic repair, twelve of fifteen active
beliefs are routine perspective-conflict summaries and eight of nine open Investigations are routine
status-ambiguity questions. The bundle and read-only analysis are preserved under
`artifacts/evaluation/companyyear-consequential-search-v25-500x20-v1/`. No repair or larger run is
part of this result.
