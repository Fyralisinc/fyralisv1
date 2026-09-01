# Fyralis v1 State-backed question-answering implementation plan

- Status: implemented, provider-free qualified and bounded-live qualified on 2026-08-24. Both
  live-discovered boundary failures and their repairs remain preserved as versioned evidence.
- Scope: let read-only question turns retrieve and answer from authorized active Object State while
  retaining immutable Evidence as the citation and audit receipt.
- Proof boundary: provider-free qualification precedes one fresh bounded live CompanyYear canary.
  Larger live scale, production activation, legacy cleanup and State embeddings remain separate.

## 1. Target invariant

Active dimensioned State is the compact read model for what Fyralis currently believes about an
Object. A present-tense question may answer from a relevant active State entry without rendering its
raw Evidence again, but every factual segment must cite that entry's complete authorized Evidence
support. Evidence remains the immutable provenance, quotation and audit authority.

When current State lacks the requested meaning, it may identify the Object and narrow ordinary
Evidence Search. Exact source wording, history, source comparison and audits still require Evidence.
Legacy dimensionless State is not answerable. Synthesized State must remain explicitly identified
as inference.

## 2. Smallest implementation

1. Add one bounded read-only `ObjectLocalStateStore.search_current(...)` method which returns the
   existing `ObjectLocalStateSnapshot` shape. It selects only active v2 entries visible under the
   frozen tenant, principal, snapshot and support-Evidence closure.
2. Rank exact seed Objects first, then deterministic lexical matches over Object names, dimensions
   and statements. Bound selection to four Objects, eight entries and 4,000 statement characters.
3. Permit question turns to receive `object_local_states` but never State mutation targets or tools.
   Freeze the selected snapshot in the existing semantic journal for exact replay.
4. Restore opaque State support handles at the entry level, using the current entry's full support
   closure. Support Evidence content is not automatically projected to the model.
5. Allow answer citations to use either normally retrieved Evidence handles or frozen State-support
   handles. Trusted release maps both to canonical Evidence IDs and performs the existing final
   access recheck.
6. Add State-selected Object handles to existing Search anchors. If exactly one candidate Object
   remains, use the existing hard-Object Search scope; otherwise require a named Search question.
7. Update the question prompt to prefer complete current State, Search for missing meaning or source
   detail, qualify ambiguous or synthesized State, and abstain when neither State nor Evidence is
   sufficient.

No second answering service, State table, global ontology, relationship primitive, background
worker or new Search tool is added.

## 3. Conservative State completeness

Conservatism removes duplicate reports and routine administration; it must not discard a material
current explanation, decision, owner, obligation, blocker or outcome merely because it is
provisional or attributed. A provisional causal attribution remains qualified current State when it
materially changes the answer. A later correction revises the same causal dimension rather than
adding a parallel report entry.

The normal current-State projection must no longer categorically ban current causes. It still omits
transition narration and previous values unless they are necessary to express the current corrected
belief.

## 4. Provider-free gates

- Snapshot, access, support-visibility, active-head, closed-entry, legacy and bound tests.
- Question/provider tests proving State is read-only, support handles are opaque and directly
  citable, arbitrary handles fail, raw support contents remain absent, and final access revocation
  blocks release.
- Search fallback, one-candidate Object narrowing, multiple-candidate non-guessing and exact replay.
- Deterministic CompanyYear checkpoints through ordinal 130: safe ordinal-20 abstention; qualified
  ordinal-80 provisional cause; ordinal-110 unknown cause where appropriate; ordinal-130 corrected
  expired-credential answer; restricted/public nonleakage; one causal lineage.
- Focused Ruff and strict typing, then the complete provider-free repository suite once because the
  shared runtime/provider/public contract changes.

## 5. Performance and live gate

Measure the State query on the largest retained database. Add an index only if the measured plan
scans historical State unnecessarily or misses the bounded latency requirement. Do not add State
embeddings without a demonstrated post-repair semantic-recall failure.

After committed provider-free bytes pass, run one fresh real-model CompanyYear execution through
ordinal 130 with fixed checkpoints and a fixed physical-call cap. Do not resume an old database
across the prompt/runtime change. Larger live scale is authorized only if direct State answering,
Evidence fallback, access closure, compactness and replay all pass.

## 6. Lifecycle accounting

- Add: bounded State question selection, entry support handles, State-backed citation admission,
  focused proofs and versioned receipts.
- Modify: State reader, semantic runtime/types/provider/prompt, trusted question release, public
  snapshot and operational records. The composition root is deliberately unchanged because it
  already injects the State store. Question release keeps its existing canonical access check and
  now reuses the existing reserved-citation stripper before exposing model-authored text.
- Supersede: Evidence-only present-tense answers and the blanket ban on State as an answer source.
- Retire: question-mode validation that rejects all Object State.
- Delete: only superseded validation/prompt text; no historical schema or artifact.
- Preserve: Evidence, Objects, Propositions, State entry lineage, migrations, Search, access,
  snapshots, journals, replay, databases and immutable receipts.
- Defer: legacy-head cleanup, global dimension ontology, State vector indexing, historical-State
  answering, larger live scale, deployment and production operation.

## 7. Provider-free result

The implementation reuses the existing Object-local State store, Semantic journal, opaque run
handles, Search anchors and final citation recheck. No schema, cache, embedding path, second answer
service or background worker was added. The one query repair removes a redundant Object join and an
entry-scope predicate that prevented primary-key lookup.

The fresh 130-signal PostgreSQL run reaches all four required checkpoints with zero external calls.
Ordinal 20 safely reports that no cause is established; ordinals 80, 110 and 130 answer directly
from active State with one authorized Evidence receipt and zero Search. The cause is one
`add -> revise -> revise` lineage, Propositions remain zero, and 129 Evidence rows leave 26 active
State entries. The legacy Proposition-oriented scorer's raw 0/4 remains immutable; the separate
invariant adjudication records why that score is not the State question gate.

On a disposable clone of the retained 8,818-version database, five seeded State queries took
8.48-16.30 ms and five unseeded lexical queries took 74.53-81.26 ms after the query repair, versus
roughly 270-296 ms before it. No new index was necessary. Exact journal replay passes when the
same frozen request is repeated. Reusing only a saved-query ID while taking a new Retrieval
snapshot is deliberately not exact replay and fails closed.

Strict mypy passes all 114 source files; architecture and public contracts pass; the complete
833-test repository suite passes. Five dependent Learning/shadow-Learning freshness guards were
regenerated as new immutable zero-call receipts rather than rewriting their prior versions. The
repository-wide format gate still reports nine unrelated pre-existing files; every file touched by
this change passes Ruff format and lint.

## 8. First live attempt and release repair

The first committed live attempt completed three ten-signal batches and the ordinal-20 question in
five successful physical calls. The semantic result was correct and carried two valid structured
Evidence citations after one Search. It also copied two opaque run handles into the human-readable
sentence. The run was stopped, not resumed: the retained database contains 40 Evidence rows while
the saved cursor is at ordinal 31 because interruption landed during the fourth batch's model call.

The smallest repair changes only trusted answer release: call the existing `strip_citations` helper
when constructing a released segment. Structured citations and canonical access checks are
unchanged. Focused release/replay, State-support revocation, CompanyYear ordinal-130 and five fresh
zero-call runtime-digest preflights pass on the repaired bytes. The next corpus attempt must use a
fresh database.

## 9. Bounded live result and source-detail enforcement

The fresh `gpt-5.6-sol`/medium corpus run processed the intended 130 signals in 20 successful calls
under a cap of 28. It had zero assimilation, reconciliation or question failures; zero ambiguous or
unresolved bindings; zero Propositions; and no quality stop. All four questions were answered with
authorized Evidence citations. Ordinals 80, 110 and 130 answered directly from State with zero
Search, public ordinal 110 disclosed neither restricted cause, and the cause remained one
`add -> revise -> revise` lineage. The database holds 129 Evidence rows, 71 State entry versions and
42 active entries across 35 Objects, with average 1.20 and maximum two entries per active Object.

The successful corpus checkpoints also exposed one boundary not covered by those present-tense
questions. A live request for exact source wording quoted the compact State statement without
rendering raw Evidence. The words happened to match its receipt, but the authority path was wrong.
The smallest trusted repair recognizes only explicit source-detail, history, comparison and audit
requests, requires their first action to use the existing Search, and admits their citations only
when the corresponding raw Evidence handle was actually model-visible. It adds no classifier
service, schema, tool or retrieval path.

On committed repair `47ef252`, the same live question took two successful calls: one Object-scoped
PostgreSQL Search and one cited final answer containing the exact source sentence. Canonical counts
were unchanged. All 833 tests, strict mypy over 114 source files, architecture/contracts and five
fresh zero-call dependency preflights pass. The immutable raw Proposition-oriented 0/4 remains
preserved; the versioned live adjudication has SHA-256
`53b8a59e421b6b5e831024a23aa93a959d66129397ebac0be47f52e42142a5c3` and records the State-specific
gates and the weak relevance of the otherwise safe ordinal-20 answer. Larger scale,
historical-State answers, State embeddings, legacy cleanup, deployment and production remain
separate.
