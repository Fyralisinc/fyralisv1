# Fyralis v1 Object-State belief-dimensions implementation plan

- Status: implemented, provider-free qualified and bounded-live State-qualified on 2026-08-24;
  State-aware question orientation remains separate.
- Scope: replace report-shaped active State with one fused current belief per stable Object-local
  dimension while reusing the existing State-entry lineage, admission, persistence, history and
  Learning machinery.
- Proof boundary: provider-free implementation and qualification precede one frozen-byte live
  State-quality gate. Question-answering integration, larger scale and production remain separate.

## 1. Diagnosis and target invariant

The stopped 8,000-signal live attempt proved that transport, PostgreSQL, journaling, Object
grounding and State-entry lifecycle were operational, but the State contract still treated an
attributed report as an independently persistent entry. After 200 completed signals it had 141
adds, ten revisions and 117 active entries. The model followed the instruction that parallel
attributed perspectives may be separate State.

The replacement invariant is:

> One active State-entry lineage is the single fused current answer, or compact unresolved answer,
> to one independently changing material question about one Object.

Evidence continues to preserve every source report, actor, timestamp and wording. A new actor,
source or report does not create a new State dimension. It revises an existing dimension only when
it changes the fused answer, material uncertainty or action-relevant disagreement.

The existing `entry_id` is the stable dimension identity. A bounded natural-language `dimension`
describes its question. Trusted code enforces identity and exact normalized active uniqueness but
does not create a global ontology or pretend to solve semantic synonymy deterministically.

## 2. Smallest executable contract

Keep `update_object_state` and its existing add/revise/close lifecycle.

- `add` supplies `dimension`, `statement` and current Evidence.
- `revise` supplies the existing entry handle, a support mode, the new fused statement and current
  Evidence.
- `close` retains its existing shape and inherits the dimension from its predecessor.

Revision support modes are:

- `replace`: current Evidence fully supports the new current belief; predecessor meaning is
  history only.
- `extend`: the new belief retains the predecessor's fused meaning and incorporates current
  Evidence. Trusted authorization and access therefore include the predecessor support closure.

This explicit distinction repairs retained-attribution authority without allowing any new Person
identity that is absent from both retained support and current Evidence.

## 3. Persistence and compatibility

Migration `semantic_runs/013_object_state_dimensions.sql` adds nullable `dimension` and a defaulted
revision support mode to the existing append-only entry-version table. Historical rows remain null
dimension/default support and are never rewritten. Old digests omit those default fields exactly as
before. New additions require a dimension.

No new State Cell table, dimension registry, global key schema, materialized active table, vector
index, compatibility flag or dual write is added. `state_contract_version=2` remains the entry-set
storage shape; prompt/protocol versions and migration 013 identify the new semantic contract.

Legacy dimensionless active entries remain readable and closable but cannot be revised by the new
normal writer. A current replacement may close a legacy entry and add one dimensioned fused entry
atomically. Removal of model-visible legacy handling is deferred until every activated database has
no active dimensionless head; historical readers and evidence remain permanent.

## 4. Trusted invariants

Within the existing Object-head transaction and active working set:

1. A new lineage has a nonblank bounded dimension.
2. Revision and closure preserve the predecessor's exact dimension.
3. No two active dimensioned entries share a normalized dimension within Object and access scope.
4. `replace` authorizes statement identities only from current Evidence.
5. `extend` authorizes retained identities from the predecessor support closure and new identities
   only from current Evidence.
6. The target Object remains bound to current operation Evidence.
7. Full current support is current Evidence for replace and predecessor full support plus current
   Evidence for extend.
8. Current support remains bounded to the existing eight-Evidence limit.
9. Full support governs access visibility, quality flags and effective-time comparison.
10. Existing six-active-entry and 4,000-character limits remain unchanged.

## 5. Prompt and runtime projection

Replace the divergent normal and State-only State definitions with one shared fusion core. It says
that reports are Evidence, State is the fused current result, disagreement lives in one dimension,
repeated agreement normally produces no change and independently changing questions remain
separate. The normal prompt may append Proposition instructions; State-only never receives those
tools or that context.

Model context renders each active entry's stable handle, dimension, fused statement, formation
authority, effective time and quality flags. Dimensionless historical entries are labeled legacy
rather than silently treated as dimensioned State.

## 6. Learning, Retrieval and relationships

Learning trajectories and active synthesized entries carry dimensions. A synthesized add supplies
one dimension; revise/close inherit the target dimension. The existing natural-owner,
counterexample, exact-basis, checkpoint, replay and observed/synthesized authority rules remain.

General Retrieval remains Evidence/Proposition based. Same-Object State history remains local to
the State store. Cross-Object navigation continues to derive from grounded Object references. No
independent Relationship memory is introduced.

## 7. Evaluation sequence

Focused provider-free proof covers tool/provider schema, migration and old-digest compatibility,
transactional uniqueness, replace/extend authority, access, time, replay, Learning and structured
CompanyYear metrics. A deterministic contrast matrix proves repeated agreement, material
disagreement, resolution, late/stale Evidence, independently changing dimensions, closure isolation,
mixed access and legacy close-plus-add.

Then the existing 200-signal CompanyYear rehearsal must pass with zero calls, zero new unlabeled
entries, at most one execution-status dimension per Project, no exact dimension collision,
restart/control parity, fault recovery and exact replay. Because this changes schema, admission,
provider and Learning contracts, the complete repository suite runs once at closeout.

A live gate, if separately authorized on frozen committed bytes, uses one fresh 200-signal run with
hard checkpoints at 20, 50, 100 and 200. It never resumes the stopped database
`fyralis_companyyear_72d8630fde4c`. An 8,000-signal run is allowed only after that compact gate
passes.

## 8. Lifecycle accounting

- Add: migration 013, dimension/support fields, shared fusion prompt, structured dimension metrics,
  focused proofs and versioned artifacts.
- Modify: State tools/types/admission/store/runtime/provider, Learning contracts, CompanyYear
  deterministic model/diagnostics, public contract snapshot and operational records.
- Supersede: perspective-as-State semantics, duplicated State prompt definitions and
  statement-only duplicate metrics.
- Retire: the separate State-only State definition.
- Delete: only superseded duplicated prompt source after replacement.
- Preserve: Evidence, Objects, entry/version IDs, access scopes, add/revise/close store, H2/H3/H4,
  Learning checkpointing, Propositions, all historical migrations, databases, receipts and dumps.
- Defer: ontology/global label reuse, embeddings, semantic compaction, scope-specific projections,
  production activation, legacy-head cleanup and large live scale.

## 9. Provider-free result

Commit `b61c5c2` passes the complete repository suite, strict mypy, Ruff, architecture and public
contract gates. The final H2/H3/H4, Learning runtime/E2E and State-only preflights all pass with
zero model calls.

The clean committed 200-signal rehearsal passed 20 exact batches, staged restart/control parity,
integrated fault recovery, read-only questions and terminal replay with zero provider calls. Its
six State versions all carry the `availability incident status` dimension; one fused entry remains
active, and there are zero dimensionless versions or active normalized-dimension collisions. The
immutable source receipt and separate database adjudication are under
`artifacts/evaluation/company-demo-reliability-v1/`.

## 10. Bounded live result

Commit `e66990d` adds only the smallest live-discovered guidance: source-limited human commentary
must not become unqualified Object truth, and semantic currentness must use the supplied record
timeline rather than the provider wall clock. Focused prompt/provider/runtime tests, Ruff and
strict typing pass. A fresh State-only preflight and fresh 200-signal CompanyYear preflight then
passed with zero provider calls.

The fresh live run completed all 200 signals in 20 batches using 32 successful calls and no failed
calls. Its 199 unique Evidence items produced 85 immutable entry versions but only 34 active entries
across 29 Objects, maximum two per Object. The lifecycle contains 38 adds, 43 revisions and four
closes; 40 revisions extend predecessor support. All 34 active statements passed manual semantic
review, human commentary remained attributed, disagreement was fused into one dimension, and no
active normalized-dimension collision exists. This is a 70.94% active-entry reduction from the
117-entry prior architecture at the same 200-signal boundary.

The State gate passes; the complete question-answering gate does not. Five of six question outcomes
were semantically safe, but the ordinal-80 question omitted its incident Object and two broad
four-result searches did not recover Evidence whose wording lacked the query terms. Question mode
still uses Evidence/Propositions without Object-State orientation. The raw frozen scorer also
mislabels an alert event as a root cause and expects closure text for a root-cause question, so its
0/6 result is preserved rather than used to rewrite the run. The versioned adjudication is
`artifacts/evaluation/company-demo-reliability-v1/live-belief-authority-v28-adjudication-v1.json`.

This result qualifies the fused State representation at 200 signals. It does not authorize the
8,000-signal run, State as answer authority, legacy-head deletion, deployment or production use.
