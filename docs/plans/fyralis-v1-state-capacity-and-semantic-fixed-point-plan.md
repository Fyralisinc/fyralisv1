# Object-State capacity and semantic fixed-point plan

- **Status:** prompt v16 500-signal mechanics passed but semantic scale promotion rejected
- **Base:** `codex/pre-two-stage-build` at `ca64a8e`
- **Live-model authority:** implementation may use live calls only after changed bytes are committed,
  the worktree is clean and the provider-free gates pass

## Goal

Repair the exact failure exposed by the retained 500-signal width-20 run without changing Fyralis's
State architecture. Keep qualification batches at 20 signals, widen one State entry from 1,000 to
1,980 characters, widen one entry's establishing Evidence closure from eight to sixteen, and widen
the complete active State of one Object from 4,000 to 8,000 characters. Make repeated reporting
converge to `NO_CHANGE` or `SUPPORT` instead of chronological perspective rosters.

## Invariants

1. Evidence novelty is not State novelty. Reporter, Source, timestamp or wording novelty alone does
   not change current State.
2. `SUPPORT` leaves the active statement byte-for-byte unchanged and records useful independent
   corroboration separately.
3. `REVISE` is reserved for a changed governing conclusion, materially distinct unresolved
   position, material uncertainty, or changed current decision, risk, dependency, commitment or
   relationship.
4. The complete establishing closure of an entry is bounded to sixteen Evidence items. A
   seventeenth item fails closed unless it is separate corroboration or no durable change.
5. Every assimilation batch remains one atomic unit. The qualification width is twenty; repair may
   change only the diagnosed call and may not drop or rewrite its nineteen siblings.
6. The 100,000-character provider prompt circuit breaker, access checks, immutable Evidence,
   append-only State versions, State identifiers, history and replay remain unchanged.

## Lifecycle accounting

### Add

- migration `015_object_state_entry_capacity.sql`;
- focused capacity, prompt/schema and width-20 atomic saturation regressions;
- a versioned semantic fixed-point benchmark extension and immutable qualification receipts.

### Modify

- canonical State contracts, persistence admission, runtime saturation preflight and question
  projection;
- selected belief-reconciliation and generic State provider schemas;
- the shared State fusion prompt and selected reconciliation prompt;
- Learning and evaluation readers that consume canonical State.

### Supersede

- the active 1,000-character entry ceiling with 1,980;
- the eight-Evidence establishing closure with sixteen;
- the 4,000-character complete active Object-State ceiling with 8,000;
- State-only prompt v13 with v14.

### Preserve

- migrations 001-014 and all prior databases, artifacts, receipts and frozen benchmarks;
- the existing State-entry primitive and ADD/REVISE/SUPPORT/CLOSE/NO_CHANGE operations;
- separate corroborating support, 16 operations per Object update, batch atomicity, protocol v14,
  Search policy, access/citation closure and the 100,000-character prompt limit;
- unrelated eight-item limits for investigations, Learning trajectories, historical windows and
  legacy Memory actions;
- the repository-wide default batch size. Qualification scripts must pass width 20 explicitly.

### Retire or delete

Nothing. There is no feature flag, compatibility writer, dual read or dual write.

### Deliberately postpone

- broad direct basis-Evidence recall;
- a semantic verifier, second reasoning model or new repair operation;
- partial or connected-component batch commits;
- Search-policy and unrelated diagnostic-reporting changes;
- changing the repository-wide default assimilation batch size.

## Proof sequence

1. Prove exact contract boundaries: 1,980/1,981 characters, 16/17 establishing Evidence and
   8,000/8,001 aggregate Object-State characters.
2. Prove the append-only PostgreSQL migration, existing-row preservation, 15+1 extension and 16+1
   rejection.
3. Prove both provider schemas expose the same limits and the prompt states the semantic fixed
   point without report-roster ambiguity.
4. Prove a 20-call batch with one saturated update preserves all nineteen sibling calls and either
   safely supports/no-changes the redundant seventeenth report or rejects the whole batch.
5. Prove State-backed questions can issue and access-check all sixteen establishing Evidence items
   without leaking restricted support or exceeding the unchanged prompt circuit breaker.
6. Run focused tests, Ruff, strict mypy, relevant zero-provider integration gates and the complete
   repository suite once because persistence and shared provider contracts changed.
7. Only on committed clean bytes, run repeated root semantic cases, a fresh 100-signal width-20
   canary and then a fresh 500-signal width-20 evaluation against a new database.

## Prompt v15 live-root correction

The first prompt-v14 live gate completed all twenty physical calls but rejected promotion. SP04 and
SP09 consistently followed an existing conflicting instruction to keep a Project blocker separate
from execution status; SP03 varied between NO_CHANGE and SUPPORT for casual repeated commentary.

Modify only the existing shared and selected reconciliation prompts, their direct assertions, the
evaluation runner's optional case selector, current zero-call preflight receipts and lifecycle
records. Define a dimension by its enduring operational question rather than Source. A Project's
workflow phase and active conditions controlling progress share its execution-status question;
casual repeated commentary is NO_CHANGE absent materially stronger authority. Supersede State-only
prompt v14 with v15. Preserve all schemas, storage, limits, frozen benchmarks, prior receipts,
runtime selection, Search, State topology and atomic writes. Add no verifier, model, memory
primitive, compatibility path or migration.

Provider-free acceptance requires direct prompt assertions, selected SP03/SP04/SP09 contract-perfect
replay, the complete repository suite and five refreshed zero-call Learning preflights. After a
clean commit, run only SP03/SP04/SP09 live for ten repetitions each. Do not advance to 100 signals
unless all thirty exact responses pass.

## Repair-drift diagnostic correction

Prompt v15 passed SP03/SP04/SP09 at 10/10 each and a fresh 100-signal width-20 canary reached cursor
101 with no quality stop. The next fresh 500-signal execution also committed five batches through
cursor 101, then its evaluation-only quality observer crashed. `observations_from_persisted_attempts`
sorted attempts only by attempt number and paired a rejected assimilation attempt with an unrelated
source-reconciliation NO_CHANGE attempt from the same batch. The resulting mixed terminal/effect
response never existed in the runtime.

Modify only the repair-drift evaluation reader and its direct regression. Group persisted attempts
by their existing `semantic_run_id` before comparing consecutive attempts. Preserve unscoped legacy
fixtures as one compatibility group. Change no Semantic Loop execution, admission, State, prompt,
schema, migration, database or frozen artifact. The failed database and receipt remain immutable and
must not resume across changed bytes.

Acceptance requires the focused repair-drift/corpus tests, Ruff, strict mypy, exact read-only replay
of the retained failed event log as five batches with one preserved repair and zero topology drift,
and refreshed zero-call preflights. After a clean commit, start a fresh 500-signal width-20 run on a
new database; repeating the already-passing live root and 100-signal semantics is unnecessary because
the changed bytes are evaluation-only.

## Fresh 500-signal result

Committed clean bytes at `bd1f1c4` processed the exact 500-signal cap in 25 width-20 batches against
a fresh PostgreSQL database. Evidence ingestion, duplicate accounting, Object binding, State-aware
checkpoint scoring, question citations, export and diagnostic reconstruction completed. Four
provider timeouts recovered on batch attempt two. Two other batches, containing 37 routed Evidence
items, ended atomically in `semantic_repair_exhausted` after an unresolved pronoun was repaired into
a trusted temporal regression. No partial State from either batch committed.

The operational-question rule fixed the diagnosed partition: 33 tracked Objects ended with exactly
33 active entries and zero exact dimension collisions. It did not establish the intended semantic
fixed point. The completed batches wrote 190 State versions (33 ADD and 157 REVISE), only one
independent SUPPORT edge, and four lineages crossed the frozen cross-source churn threshold. Active
State held 20,035 characters and the longest entry was 951 characters; the maximum lineage used ten
distinct establishing Evidence items, below the new sixteen-item capacity. Many entries remained
explicitly attributed but accumulated source-by-source disagreement rosters instead of bypassing
routine commentary.

Both State-aware checkpoints passed their current-fact and cited-answer gates. The legacy
Proposition-oriented receipt fields remain failed because this State-only execution intentionally
wrote zero Propositions. Search was available but never invoked. Preserve the raw bundle, retained
database and dump as a rejected scale qualification. Per the user's stop condition, make no
post-run semantic repair or rerun. Cutover, E040/E100, deployment and production remain blocked.

## Prompt v16 semantic admission and reference-repair stability

The rejected prompt-v15 run proved stable belief identity but not stable admission. Related
non-governing status comments repeatedly revised one correctly placed entry even when its compact
governing conclusion, material uncertainty and active implications were already sufficient.

Keep the existing Object-State primitive, selected reconciler, atomic width-20 batch and trusted
admission. Add frozen plurality v3 cases SP11-SP18 for the missing boundary. Modify only the shared
and selected prompts, the evaluation scorer/runner, and the existing local repair recombination.
Supersede State-only prompt v15 with v16. For State updates whose only diagnostic is an unresolved
Object reference, allow repair to rewrite natural-language statement/reason text while freezing
owner, operation topology, lifecycle, dimension, entry handles, support mode and Evidence handles.
All other repair paths remain unchanged.

Preserve all migrations, limits, State schemas, Retrieval/Search policy, Evidence, prior benchmarks,
databases and receipts. Add no verifier, model, memory primitive, deterministic semantic classifier,
partial commit, broad basis recall or compatibility path. Retire nothing. Prompt v15 remains in
historical receipts only; there is no dual active selector.

Provider-free acceptance requires frozen v3 contract-perfect scoring, selected/generic prompt
assertions, strict typing and lint, a PostgreSQL width-20 reference-repair regression that commits
all twenty effects for a prose-only repair and zero effects for semantic drift, refreshed zero-call
Learning preflights, and one complete repository suite. Live promotion then requires repeated root
cases before a fresh 100-signal width-20 run and only then a fresh 500-signal width-20 run.

The committed-clean root gate on `8afe901` passed SP03, SP04, SP09 and SP11-SP18 at 10/10 each:
110/110 high-reasoning calls with zero transport, schema or scoring failure. Receipt SHA-256 is
`d87882f0df228db36ba647ee616ed847b02fa50bf72f5e7300efea4a659270cd`. This authorizes only the
fresh 100-signal width-20 gate; 500 signals remains conditional on that result.

The fresh 100-signal gate on `df92605` reached exact `next_ordinal=101` in five width-20 batches and
six medium-reasoning calls. It preserved 100 appends, 99 Evidence rows, one duplicate, one source
revision and 396 bindings with zero semantic failure, repair, topology drift, Search, State effect,
high-churn lineage or quality stop. All 98 routed records were explicitly routine operational noise,
so zero State effects is the intended precision result rather than missing positive admission; the
root gate separately proves formal blocker, governing transition and useful support. Receipt
SHA-256 is `b6fe95e462854505e3d5a83536d6fce99ceb442f181a8d612b3e5b335f91bbe9`.
This authorizes only a fresh 500-signal width-20 run.

## Prompt v16 fresh 500-signal result

Committed-clean `3ab14f2` reached exact `next_ordinal=501` in 25 width-20 batches against fresh
database `fyralis_companyyear_24369b5b7c98`. All 30 medium-reasoning provider calls succeeded.
The run preserved 500 appends, 493 Evidence rows, seven duplicates and 1,960 Object bindings with
zero ambiguity, unresolved binding, assimilation/reconciliation failure, semantic repair, topology
drift, question error or quality stop. One real Search ran. Both State-aware checkpoints passed;
the legacy Proposition fields remain failed only because State-only execution writes no
Propositions.

Prompt v16 greatly reduced churn relative to prompt v15: State fell from 190 versions and 157
revisions to 16 versions and five revisions, with 11 active lineages, one support edge, zero
high-churn lineage and zero measured oscillation. It did not meet the semantic admission gate.
Read-only database adjudication found that nine of the 11 active entries had latest basis Evidence
explicitly marked `operational_noise=true`; the sole support edge was also routine noise. The model
kept Source attribution correct but promoted weak public/operational labels into durable
`public execution status` perspectives. Only the architecture-migration proposal and detailed
integrated delivery plan were defensible durable State.

The online observer undercounted this failure and did not stop: its maximum per-batch advisory was
one noise copy and two unqualified perspectives. The exact root repetitions and 100-signal
all-noise gate therefore did not prove admission after positive State and mixed-source history
coexisted. Preserve the database and complete artifact bundle as a rejected semantic scale receipt.
Per user direction, make no post-run repair or rerun. Cutover, E040/E100, deployment and production
remain blocked.

## 2026-09-09 — Aggregate capacity policy superseded

User authorized removing the8000-character aggregate per-Object cap after the Rook Harbor failure.
The entry, provenance and selection budgets remain separate. See
`fyralis-v1-state-cap-removal-and-repair-diagnostics.md`. Earlier capacity gates/results above remain
historical evidence; they no longer specify the active aggregate State capacity policy.
