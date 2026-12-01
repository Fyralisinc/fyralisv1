# Assimilation latency: the unit of work is broader than the unit of change

## Finding

The remaining problem is architectural: several selective, entry-level operations still work
through whole-owner or whole-batch views. Incremental handoff exists, but work inside that handoff
can still scale with old facts, every source and every exposed identity. Optimizing those loops
preserves the excessive dependencies unless their meaning is challenged as well.

One dependency is demonstrably semantically wrong: exposing an unrelated identity name can erase
the lexical match between an unchanged source and an unchanged fact. This was reproduced both in
the current router and its preserved pre-workspace implementation. This is not just a cache miss.

The 45-second target remains unmet. Functional correction, publication, factual preservation and
cold replay pass for saved Alpen decisions; no new model behavior is qualified. No runtime source
was changed during this investigation.

## Measurement and its boundaries

The latest owned isolated Alpen run uses the actual `SharedIdentityBatchRunner`, native MCP tools,
canonical writers and saved real-model choices. The physical model runner is forbidden. It injects
one malformed-envelope request, accepts the explicit corrected submission, publishes once, then
replays in a fresh process. Company APIs remain disabled.

| Disjoint outer interval | Seconds |
| --- | ---: |
| Initial `prepare_context` | 23.477 |
| Accepted native tool calls | 36.380 |
| Atomic publication | 11.064 |
| Other runner/startup/host work | 6.972 |
| Complete entry-to-runner-return | **77.892** |

The native tool total omits the untimed injected refusal, which is included in the other interval.
Created-identity preparation takes 5.657 seconds **inside** publication, not in addition to it.
The 37 fresh stamps total 0.266 seconds and overlap the intervals above. The new revision mechanism
has addressed that previously expensive boundary; stamps no longer explain the remaining delay.

Copying, migrations, route issuance, readback and cold replay are measured separately. The proof
does not reproduce the entire operational CLI allowance/accounting envelope, launch fresh inference
or measure production load. The previous complete saved-choice attempt took 83.046 seconds.

Readback preserves all prior immutable rows and human holds, adding 14 State versions, eight State
heads and three Goal versions. The factual comparison matches the prior saved result after uniquely
mapping three created identity IDs. The same unique, above-baseline Learning sequence cohort is
preserved; three within-cohort row allocations differ and are recorded separately. Cold replay
returns the same completed batch without model calls or canonical/history writes.

Private evidence root:
`/Users/rachinkalakheti/.local/share/fyralis/qualifications/assimilation-workspace-20261028-02/`.
Relevant receipts: `run.json`, `readback.json`, `replay.json`, `facts-comparison-final.json`,
`qualified-source-delta.json`, `read-profile-01/profile.json` and
`projection-profile-01/projections.json`. Exact qualified source is preserved under
`qualified-source/`; the current 15 named files still match it.

## 1. Whole-owner loading is being used for selective entry updates

`runtime._read_initial_object_state` first calls `_load_prepared_state_targets`.
`PostgresObjectLocalStateStore.load` obtains each head's complete `active_entry_version_ids`, then
passes all of them to `_visible_entry_records_at_snapshot` before routing chooses the model's
working set. Bodies bring their support and contextual identity projections with them.

Alpen has a 1,417-entry company head and 7,727 active memberships in the recorded discovery corpus.
An operation can therefore expand a large historical working set to expose only a few entries.

This is partly inherited from a legitimate requirement: omitted siblings must not disappear when
an update is published. The September 3 State selection plan explicitly retained complete snapshots
for preservation, duplicate checks and replay. It was a conservative initial implementation.

The existing contracts already distinguish membership from materialized bodies:

- `ObjectLocalStateRecord.unique_support` permits `active_entries` to be a subset of the complete
  `active_entry_version_ids`.
- `admission.bind_object_states` starts preservation from that complete membership.
- Search already produces partial authorized State records.
- Completed replay reauthorizes saved reads and returns the saved result without reranking all
  current State.

Consequently, lossless updates do not inherently require materializing every sibling's full body
for every read. However, membership plus changed bodies alone is insufficient: normalized statement
and dimension conflicts, touched predecessor support, lifecycle/capability checks, private origins,
merge intermediates, current and frozen authority and explicit whole-owner read/count semantics
must remain. The writer currently also hydrates the full prior set in `_validate_state_entry_effect`.
Its necessary structural/conflict checks must be distinguished from full reasoning materialization.

## 2. Incidental name exposure changes the meaning of old text

`_object_local_state_contexts` combines State target labels with currently exposed resolved Object
metadata. `_score_active_state_entries` collects every such name and alias; `_tokens` removes those
phrases from every candidate and signal before lexical matching.

This catalog is the currently exposed read view, not a stable canonical ontology. Two read
trajectories at the same company snapshot can therefore reinterpret the same old text differently.

Controlled provider-free reproduction:

| Input change | Result for the unchanged fact |
| --- | --- |
| Fact: `Approval remains pending.`; question: `Is approval granted?` | Selected through lexical match |
| Expose unrelated Object named `Separate workstream` | Still selected |
| Expose unrelated Object named `Approval` | Omitted with `no_match` |

The fact, owner, support, question and budgets are identical. The signal has no bound Object IDs;
the added Object supplies no structural match. Global name removal erases the useful overlap.
The same counterexample fails in the preserved, hash-verified pre-workspace router. This is a
controlled semantic counterexample, not a claim that this exact wording occurred in Alpen.

The original requirement in `DEC-20260903-262` was to avoid awarding an identity mention both an
Object/relationship vote and an independent lexical vote. That is a candidate-signal-local concern.
Global name removal creates a much broader dependency than that requirement entails.

Actual read traces show unchanged candidate inputs plus five, one and two newly exposed names.
All 40 signal scores are invalidated in each case. The broader projection work accounts for about
10.6 seconds of CPU in the instrumented read reconstruction, not the whole 77.9-second operation.
The exact final run does not separately attribute every second to these projections.

Stable text features plus local duplicate-credit handling would remove the accidental dependency.
An identity must actually supply the relevant structural match; merely sharing a common noun or
appearing in metadata is not evidence that an occurrence refers to that identity. Existing source
bindings remain the stronger basis. This correction changes semantic selection policy deliberately;
it must not be disguised as fresh/reused parity with the existing mask.

Executable diagnostic and receipt:
`artifacts/assimilation-workspace-20261028/name_scope_counterexample.py` and
`name-scope-counterexample.json`. The script asserts reproduction of the violation and makes no
database or provider call; its successful execution is not a passing correctness gate.

## 3. Candidate gathering completes one selector before another selector starts

The current assimilation path uses generic single-question State search for batch discovery:

1. When related owners exceed `DEFAULT_QUESTION_STATE_OBJECTS` (20), runtime constructs 40 separate
   questions from trigger/context bodies and supplies all 56 batch root Objects to each.
2. SQL marks all entries belonging to any seed as eligible for every question, although direct
   owner State was already loaded. The recorded plan includes roughly 117,000 forced eligible
   entry/question pairs; total eligibility is 221,765 pairs.
3. PostgreSQL ranks independently in English and returns up to 1,024 rows per question: 40,960
   rows in this case. `_pack_lexical_rows` then applies per-question packing.
4. Runtime selects related owners, loads/merges State and runs the Python multi-path selector.
   That selector uses different lexical rules, plus ownership, relationships, provenance and
   correction paths. The recorded initial model packet contains nine selected entries.

The first selector's membership/order constrain the second, but its numeric relevance scores do
not feed the final scoring. This is useful indexed recall wrapped in an additional complete
selection process. An output budget bounds what is displayed, not the work to construct it.

This was not entirely an accidental merge artifact. Final Python selection is visible in the
September 5 source history; the September 30 precise-context plan introduced ranked discovery
before full hydration. `DEC-20261026-INCREMENTAL-LEXICAL` deliberately preserves SQL ranking and
per-question limits. The current size-triggered fallback is uncommitted in this checkout, so Git
does not reliably establish its original introduction.

One candidate union need not mean pooled source votes. Independent source attribution/fairness,
explicit owner reads, corrections, synthesized governing entries and all authority checks remain
requirements. Replacing the intermediate ranking/packing contract needs explicit discovery and
omission qualification; exact intermediate parity cannot simultaneously be its acceptance goal.

## 4. Small lifecycle changes still rebuild overlapping views

The runner initially bootstraps to establish a frozen session snapshot. Exact source identity
nomination then adds seeded roots, clears `_bootstrap_context`, and triggers another bootstrap.
The read-only profile records two startup bootstraps, taking 3.282 and 1.773 seconds. Later Object
lookups cause two more. Different roots can genuinely change retrieval; blindly reusing a packet
would be incorrect. The unnecessary part is constructing a full first packet before nomination
has finished determining the initial roots.

Publication already uses one atomic admission path. It is not repeating the retired writer
rehearsal or an independent LLM reviewer. Creating identities changes the governed read recipe;
fresh source/identity/State validation is necessary, while broad unchanged history/text/routing
reconstruction is an implementation choice. The current 5.657-second created-identity refresh
illustrates that distinction.

Identity helpers also evaluate nested current/frozen label and source predicates. Fewer client
queries do not necessarily reduce their inner work. The trace groups repeated SQL by hash and
stores only the first parameter sample: it cannot establish repeated identical ID sets or count
all scalar policy evaluations. A large query containing a label function is not proof that its
entire duration belongs to that function. No evidence currently justifies duplicating the policy
into a new bulk-authorizer migration as the solution to the whole delay.

## Why the audits repeatedly missed this

The central audit mistake was treating the current implementation's outputs and invalidation
rules as the full requirement, then proving their efficient preservation component by component.

- Fresh/reused parity can faithfully preserve a semantic defect. A current invalidation test even
  expects a newly introduced name to remove a lexical match; it tests the mechanism, not whether
  that broad interpretation is justified.
- Outer reuse is real: all 35 advances in the profile reuse successfully. That does not bound
  full scoring, tokenization, hydration or nested database work inside an advance.
- The synthetic full-flow gate exercises 30 sources and 3,121 entries, but regular owner heads,
  repetitive short statements and simpler identity support do not reproduce Alpen's skew and
  40 long distinct questions. Counting SQL or final displayed entries misses internal fan-out.
- Exact preservation of SQL top-1,024/packing made an intermediate mechanism an optimization
  acceptance contract without independently demonstrating its necessity.
- Recent SQL regressions came from severely underestimated intermediate relations and repeated
  nested scans. Work counts and the actual Alpen shape exposed them; small fixtures did not.

Earlier lost consolidation optimizations were real and were repaired. They must not become the
default explanation for every later failure. Known advancement and lexical reuse paths are
present and exercised here. This investigation does not demonstrate another missing merge.

The earlier V47 41.577-second result was tool intervals only; its inspected bundle also records
35.944 seconds outside the provider, totaling 77.521 seconds of observed host/tool work. That
receipt does not establish an equivalent complete sub-45-second baseline. This corrects the
comparison boundary; it does not excuse today's failed target or prove that no other faster
historical run exists.

## Smallest defensible correction direction

Use the existing entry/head records, prepared workspace, source bindings, indexes, patch admission
and canonical writer. Do not introduce another planner, service, reviewer or authority policy.

1. Correct the semantic dependency first: immutable text features; duplicate identity credit
   handled only for the relevant candidate/signal structural match. Prove unrelated metadata
   cannot hide unchanged knowledge and that actual identity-only double votes remain suppressed.
2. Make assimilation candidate gathering indexed recall into one deduplicated pool, followed by
   one existing per-source multi-path selection. Retire redundant intermediate selection only
   after proving source fairness, missing-connection recall and protected correction/governing
   behavior. Keep the public whole-question Search contract where it is still needed.
3. Preserve full head membership and necessary conflict metadata, hydrate selected reasoning
   entries and touched predecessor/support dependencies. Preserve deliberate full-owner reads.
   Prove hidden siblings survive, hidden duplicates conflict and inaccessible facts never leak.
4. Finish initial identity nomination before building the first complete packet. During later
   reads/publication, refresh actual changed dependencies under existing current-rights and
   transaction checks; preserve cold recovery rather than persisting permission decisions.
5. Gate complete actual-data-shaped work, not only warm-container counts: new/unchanged text,
   matching pairs, hydrated entries/supports, rows ranked and whole operation time. Include
   unrelated-name/order invariance alongside legitimate binding/rename/revocation changes.

These are recommendations from this investigation, not completed semantic changes or a proven
sub-45-second result. They deliberately remove dependencies before adding more cache machinery.

## Lifecycle, executed proof and remaining gaps

- Added here: pure counterexample script/receipt, source custody receipt and this investigation.
  Updated Current/Journey and the reusable lesson. No runtime, schema, public contract, config,
  model policy or migration was changed during diagnosis. No migration 103 was created.
- Preserved: the preceding partial workspace implementation, append-only 101/102 migrations,
  scoped passing mechanical gates, both complete failed-performance receipts, failed approaches,
  exact sources, saved model/tool decisions, canonical custody and replay receipts.
- Removed here: only the completed owned isolated database, after compact custody and exact
  OID/no-client retirement. No source, historical receipt, test or frozen runtime was deleted.
- Requirement → affected paths → proof: complete correction/publication/preservation/replay crosses
  runner, native tools, State/Goal writers and cold receipt recovery; saved-choice functional proof
  passes. Selective discovery crosses loaders, SQL packing and Python routing; controlled metadata
  invariance fails. Complete host latency is 77.892 seconds and fails 45 seconds.
- Final protection reads: all four paused databases / 97 scopes and 14,195 unique protected files
  match their retained baselines, including original runtime, accounting and run artifacts.
- Remaining: implement/qualify the semantic and selective-work changes above, measure exact
  per-dependency authority work if it remains material, then rerun the complete performance gate.
  Fresh-model quality, production load and the irreducible latency floor remain unqualified.

No new feature deferral agreement or adopted semantic decision occurred; TODO/Decisions are not
rewritten as if these recommendations were implemented. Original Alpen stays paused; company APIs,
existing model allowances, budgets and human holds remain unchanged.
