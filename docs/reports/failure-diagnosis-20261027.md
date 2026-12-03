# All 99 failures: exact diagnosis, preserved checks and core repair plan

The 99 original failures are fully classified by exact pytest node, with demonstrated causes,
affected producers/consumers, test disposition and a concrete repair recipe in the
[99-case ledger](../../artifacts/failure-diagnosis-20261027/all-99-cases.md) and its
[machine-readable detail](../../artifacts/failure-diagnosis-20261027/all-99-cases.json).
This work implements test maintenance and evidenced retirement. **Runtime repairs below are
specified, not implemented.** The checkout is `codex/alpen-harness-live-loop-20261024` at
`3bdd37ceb5c26fdd11249e066818440daf4e87d3`, including its preserved pre-existing dirty work.

| Original 99 nodes | Current outcome | Meaning |
| --- | ---: | --- |
| Stale fixture, assertion, inventory or golden | 78 pass | Corrected against current intended behavior; substantive checks remain. |
| Retired artificial scenario | 4 retired | One obsolete test function had six parameters: four formerly failed, two formerly passed. Every useful assertion has an executed current replacement. |
| Current Learning validation regression | 15 fail | One shared middleware/operation ownership bug. |
| Current pending-publication regression | 1 fails | Acknowledged research cannot resolve a newly required inquiry review. |
| Current architecture violations | 1 fails | 115 diagnostics across 114 import sites in 55 files; this is real structural debt. |

The investigation also added **four failing generic-repair codec regression parameters**. These
are separate from the original99 and remain ordinary failures, without `xfail`, skip or workaround.
Across the selected current receipts, **384 unique checks ran:363 pass and21 fail, zero skips**.
Every one of the95 surviving original failed nodes has a current executed result; the other four
have explicit retirement mappings. This is scoped verification, not a new full-backend result.
The previous two opt-in live canaries were not enabled or deleted.

No source runtime, migration, application configuration, model allowance or pause changed.
Company APIs/embeddings remained disabled; there were no model/company API calls, full company
copies or Alpen continuation. Parallel owners investigated Learning47, State33, Goals/Work16,
and root architecture/snapshot/tool inventory3. Each diagnosis retains its original inputs and
unsuccessful probes.

## What matters and why

The highest-priority functional failures are the shared Learning callback bypass and publication
race. The generic correction codec mismatch is also a real current defect, although its path is
the retained generic semantic route rather than proof of the latest native Alpen failure.
Architecture debt matters for maintaining these boundaries, but115 import diagnostics are not115
proven causes of model repair. Corrected test failures must not be counted as runtime fixes.

The shared integration failure is that **a logical operation has multiple independently maintained
contracts**: what the host renders, what the tool advertises, what middleware admits, what the
operation preserves, and what publication later requires. Some disagreements existed only in test
producers; others exist in runtime. The repairs should restore those specific agreements using
existing handlers, codecs and journals. A larger retry allowance or another repair model does not
remove an impossible envelope, bypassed handler or changing publication precondition.

This does not establish a single cause for every failure. Source-head replanning, strict migration
prefixes, historical source-local identity, graph fake protocols and wording drift are distinct;
the exact per-node ledger preserves those differences instead of forcing them into one story.

### 1. Learning: generic validation preempts the operation that owns correction

**Requirement.** A valid research account accompanying an invalid proposed effect must survive;
the effect receives precise feedback and can be explicitly corrected within existing limits before
acknowledgement/publication. Invalid effects must never publish.

**Reproduced cause.** `_StrictSearchArguments.intercept_tool_call` routes malformed outer Learning
arguments to the existing `invalid_learning_submit` handler. Its newer nested JSON-schema check
returns generic rejection directly. That bypasses the same handler, so the native account is not
saved and the existing format/correction counter and domain feedback never run. Fifteen existing
successful-correction/recovery assertions fail at that boundary. The unchanged malformed outer
root case now passes after its corrected-final fixture was made valid: that contrast identifies
the bypass rather than blaming the model.

**Historical cause.** September11's unified Learning plan explicitly records the same family:
“shape errors bypassing the Learning handler.” The current nested block is uncommitted hardening
relative to HEAD; the invalid-submission callback predates it. This incident is **not proven to be
a merge omission**. A generic safety improvement was integrated without preserving a stateful
operation's already-defined ordering.

**Smallest fix.** Route nested and outer invalid `submit_learning_result` envelopes through that
existing scope-specific handler. Keep ordinary tools behind generic strict schema validation.
Preserve the native order: selected prepared question -> valid account save -> existing rules and
effect validation -> bounded explicit correction -> acknowledgement -> canonical apply/recovery.
Standalone submission still refuses the unsupported native account argument. Do not turn malformed
payloads into invented findings, relax references or catch every exception as correctable.

**Affected paths.** Native whole-pass and standalone Learning registration in
`providers/codex_search_mcp.py`; invalid submission callbacks and native/standalone format handling
in `providers/codex_cli.py`; ScientificLearningLoop acknowledgement/application and crash recovery;
combined Learning/Goal consumers. This fix needs no new role, transport, store, timeout or allowance.

**Core acceptance gate.** All15 retained failures pass. Exercise outer/nested/placeholder/scalar
invalid effects, with and without a valid account; prove exact account retention, no early writes
or acknowledgement, actionable feedback, explicit corrected publication and provider-forbidden
cold replay. Retain exhaustion, post-ack no-repeat, wrong/unissued/revoked references, semantic
rewrite prohibition and before/after-write faults. A callback that may have committed must never
be called again because a wrapper returned an error.

[Full Learning evidence, scope and provenance](../../artifacts/failure-diagnosis-20261027/learning/report.md).

### 2. Generic repair: the host demonstrates a call its own schema/parser rejects

**Requirement.** The repair call shown to an author must be expressible in the advertised schema
and survive the actual decoder/recombination without changing meaning.

**Reproduced cause.** `_compact_repair_scope` and `_compact_semantic_call` render internal ADD
`lifecycle` and `contextual_objects`; generic `_call_schema` permits only four ADD fields and
`_parse_transport_response` rejects the extras. Nonempty context handles also remain domain
objects instead of wire tokens. Separately, internal exclude-if-empty serialization omits
`withdraw_add`, while the advertised repair envelope requires it. Four new cases compose the
actual producer, schema, parser and scoped recombination for empty/nonempty context and
continuous/episodic lifecycle. All four fail visibly.

**Recommended smallest fix.** Complete the existing generic codec for the State fields its
runtime already supports: current lifecycle enum plus contextual Object-token arrays, alongside
the existing four ADD fields. Render those fields from the actual domain values; decode tokens
through the existing issued Object map and current authority/admission checks. Emit the required
empty withdrawal array explicitly. Keep old four-field saved inputs readable with their existing
domain defaults, while proving current render -> schema -> decode equality. Preserve frozen sibling
metadata in scoped recombination and reject unauthorized changes. Omission must never erase a
nonempty link or convert episodic State into continuous State. This is one codec completed across
its existing producer/consumers, not another transport. Leave the native joint codec unchanged.

**Affected paths.** Generic request rendering -> actual `_call_schema` -> transport parser ->
scoped correction recombination -> admission -> publication/journal replay. Current four-field
July source fixtures now pass, but that does not substitute for fixing the real prompt producer.

**Core acceptance gate.** All four new regression cases pass with exact meaning equality. Cover
absent/empty/nonempty and invalid-null contexts; actual issued tokens and forged/unissued/revoked
ones; unchanged siblings; ordinary-turn withdrawal rejection; withdrawal-only durable reason and
zero-call replay; observed/synthesized authority and failed transactions. Keep current lifecycle
values continuous/episodic; `one_off` remains invalid. Complete an actual generic correction through
publication and cold replay, rather than stopping at schema acceptance.

[Exact counterexample, retirement proof and fix constraints](../../artifacts/failure-diagnosis-20261027/state/report.md).

### 3. Pending publication: frozen research is replayed against mutable admission

**Requirement.** Capacity-delayed research remains immutable, but publication must handle new
current inquiry obligations without duplicating research, losing acknowledged knowledge or
silently merging distinct work.

**Reproduced cause.** Two seeds with the same question/resolution need but different focus Objects
acknowledge research while capacity is full and their inquiry lookup deliveries are empty. When
one slot becomes available, seed1 publishes. That opening becomes a review candidate for seed2.
The writer correctly refuses seed2's unreviewed opening; exact dedup does not apply to its different
focus. `_apply_final_output` handles capacity exhaustion only, while `_prepare_native_question`
replays the completed output. An `InvestigationStoreConflict` escapes instead of producing an
actionable pending publication review. The existing review correction is available before
acknowledgement, not after the output has been sealed.

**Smallest fix, in order.**

1. Build the smallest provider-free core at the real writer boundary: a novelty-review admission
   conflict yields a current authorized review request and preserves publication_pending. Catch
   only that proven condition. Do not classify corruption, revoked source authority, arbitrary
   conflicts or every ValueError as a reviewable case. If current error types cannot distinguish
   it safely, add a narrow reason/code to the existing conflict contract and its actual producer;
   do not dispatch by loose message matching or introduce a generic retry abstraction.
2. Reuse `LearningInquiryReviewRepair`, current lookup delivery receipts and its strict validator.
   Keep the completed attempt, response/digest, research explanation, seed identity and issued
   context unchanged. Permit only reuse/novelty metadata correction tied to the original response
   digest and exact authorized candidate delivery.
3. Once that core proves successful correction, persist this publication-only phase in the
   existing repair journal. Inventory and branch every journal reader/writer explicitly by phase.
   Do not reuse the pre-ack `_prepare_hypothesis_repair` unchanged: it assumes an inflight original
   attempt and records a different charged contact. Preserve historical journal reads.
   The current source-reference inventory is in
   [publication-journal-paths.json](../../artifacts/failure-diagnosis-20261027/publication-journal-paths.json):
   `run_next_seed`, `_acknowledge_batched_hypothesis_outputs`, `_prepare_hypothesis_repair`,
   `_resume_hypothesis_repair`, `_new_inquiry_effect` and `_settled_seed_retry`. Inspect generic
   `_load_attempts` consumers and the observed/completed-input digest readers as well. Historical
   migration032 requires version/status/request_json/request_digest; preserve it. A seed may already
   have a completed pre-ack repair journal: append a separately bound publication phase without
   overwriting its original request, response, status or provenance. Prove coexistence explicitly;
   do not treat every non-null journal as the same kind of pending repair.
4. Restore pending review before completed-output replay in `_prepare_native_question`.
   `_finish_native_pass`, background/standalone consumers and shared Goal reasoning must keep a
   published sibling plus a pending seed as a normal aggregate result. Keep sealed observed-context
   receipts valid as publication alone progresses; do not upgrade them into completed authority.
5. A no-model publication retry remains no-model. Only explicit authorized continuation can expose
   the review through existing native tools and the remaining original allowance. No budget,
   pause or continuation authority is inferred from publication_pending. Without authority, remain
   pending with a concrete next step.
6. Retry through the same transactional writer/admission identity. Recheck source authority and
   current candidates at commit. Changed/closed/inaccessible candidates produce fresh pending
   feedback or the actual authority denial. Do not automatically merge by question text.

**Core acceptance gate.** Preserve the exact two-seed failure. Explicit review -> justified distinct
opening or reviewed reuse -> publication -> cold replay, without fresh discovery/research. Assert
immutable output/context/input digests, exact sibling preservation and no duplicate openings.
Exercise candidate appearance between preflight/commit, closure/revocation after delivery,
concurrent retries, precommit rollback, postcommit acknowledgement loss, process restart and no
unreserved model dispatch. Keep capacity and tenant/access limits enforced.

[Exact seeds, native traces and publication repair matrix](../../artifacts/failure-diagnosis-20261027/goals-work/diagnosis.md).

### 4. Architecture: deliberate seams are missing, not obsolete rules

**Requirement.** Components use deliberate public contracts and declared dependency directions;
transaction/authority invariants cannot be “fixed” by exporting arbitrary private functions.

The [full architecture inventory](../../artifacts/failure-diagnosis-20261027/architecture-root-mapping.json)
accounts for all115 diagnostics, actual symbols and lexical consumers. It distinguishes pure
imports of already-public symbols, missing deliberate domain exports, private authorization,
transaction, identity projection and codec seams, and forbidden dependency directions. The
[13-family plan](../../artifacts/failure-diagnosis-20261027/architecture-root-plan.md) gives fixes and
proof obligations for every group. The checker and negative fixtures remain strict and failing.

Prioritize the authority cases. `tools.authority` currently imports Objects transaction internals.
It takes the registry shared lock **before** its grant lock, allows exact historical grant replay,
then checks unmerged dependencies before append. Exporting those helpers does not resolve the
forbidden tools->Objects direction. Use existing app composition to inject an Objects-owned,
same-transaction fence with the required phases. Prove lock order, idempotent replay, concurrent
merge/issuance and rollback before changing this seam. Keep higher-layer callers on a deliberate
public fence instead of copying its SQL.

For source/embedding adaptation, move ownership into host composition or existing semantic
protocols instead of making providers import retrieval internals. Route already-public value
contracts through their current facades; add coherent domain exports only when their consumers
need that actual contract. Do not blanket-export underscores. Preserve exact receipt/digest bytes:
the scientific `_digest` uses `ensure_ascii=False`, so substituting another existing digest helper
without Unicode parity would change durable identities. Internal parser reuse also needs a
purpose-specific codec boundary, not a second parser.

**Core acceptance gate.** Zero current dependency diagnostics plus all negative boundary fixtures.
For moved behavior, execute its actual affected authorization/transaction/codec/cold-replay gates,
including Unicode digest parity and race proofs. Static clean imports alone cannot prove authority
or runtime preservation. No architecture policy expansion or allowlist suppression is proposed.

## Test cleanup did not remove current guarantees

Only `test_historical_owner_diagnostic_repair_runtime_and_transport` was removed. Its
`HistoricalAdmission` subclass manufactured `object_state_entry_basis_not_bound_to_target`; current
admission no longer requires the cited Evidence to be directly bound to the target State owner.
The compatibility reader/guidance still recognizes old receipts and remains deliberately preserved.
Old files, raw captures and failed receipts remain in the evidence bundle.

The [six-parameter mapping](../../artifacts/failure-diagnosis-20261027/state/cases.json) covers
silent drops, weakened/reordered siblings, unknown/retained withdrawal, bounded correction,
withdrawal-only reason, ordinary-turn prohibition, restart, publication and no-call replay. Current
withdrawal cases use actual unissued-Evidence admission, not the retired injected error. Native
stage/amend/review/publication/cold replay passes in all three identity modes. Other tests with
“legacy,” historical fixture names or alternate transports remain because their APIs/composition
are still reachable. Their age is not a retirement reason.

Other corrections keep their original purpose:

- Native test producers now emit required nullable/empty wire fields rather than mistaking a
  Pydantic persistence dump for a model call. Required independent capability reviews stay
  explicit and evidence-grounded; they were not made optional. Four fresh/targeted × nullable/
  non-null capability tests reach the actual MCP/decoder/domain boundary.
- Source-head change invalidates a Work result and requests replanning; it is distinct from
  revocation. The corrected case proves no stale completion, explicit refresh/replan under the
  same Work and budgets, while dispatch/completion/revocation denials remain.
- Preview upgrades now start from a real migration prefix instead of deleting middle ledger rows.
  Actual gap/checksum rejection remains. Contextual body correction uses the contextual binding
  API; protected native-source identity guards remain independently exercised.
- Graph fakes now exercise current batched search and legal nonempty operations. Exact selected
  roots, three-hop/unrelated exclusions, retained/correction roots and work bounds remain. The
  batched test additionally proves one actual call.
- All72 unique public-schema deltas across37 models received independent intent/validator review
  and executed affected family checks before updating only the reviewed golden entries. Exact
  equality, exported-model coverage and nested self-containment checks remain. This blesses
  intentional contracts, not the unresolved publication defect or semantic quality.
- The actual `read_document_sections` MCP registration now has its scope inventory and local MCP
  wire/host-routing witness, plus the existing real app selective-read/authority/recovery gate.

Three consolidation fingerprints changed only after complete before/after review: two transitive
witness bodies and the orientation fixture input. All named assertions/rejections remain; all24
other guarantee mappings are byte-equivalent as parsed JSON. The27-guarantee checker and its
mutation tests pass. [Review](../../artifacts/failure-diagnosis-20261027/consolidation-witness-review.json).

## Implementation order and prevention gate

| Packet | Scope / ownership | Dependency | Definition of done |
| --- | --- | --- | --- |
| A | MCP Learning routing owner | Test maintenance complete | Existing15 failures pass through save -> explicit correction -> publication/recovery; no relaxed schema/budget. |
| B | Generic codec owner in codex_cli | May run alongside A if file ownership stays explicit | Four producer/schema/parser regressions plus actual generic correction/publication/replay pass with exact metadata. |
| C | ScientificLearning publication owner | Component core can parallel A/B; native full proof requires A | Original pending-seed case and concurrency/authority/digest/rollback matrix pass. Persist only after core succeeds. |
| D | Architecture owners by the13 named families | Isolate authority/codec behavior from pure facade changes | Zero diagnostics; actual moved behavior proves unchanged. Avoid overlapping the codec owner. |
| E | Gate/consolidation owner | Integrate reviewed A-D | Every affected active producer/scope has a named executed contract/interaction witness; no stale target or deleted assertion. |

Packet E should extend the existing gate/inventory, not build another qualification system.
A shared middleware/codec change must run all concretely affected registered scopes, including
Learning and Goals, not only intake fixtures. Bind the recurring account-retention and actual
repair producer/schema/parser witnesses in the existing preservation inventory. Keep explicit
malformed-call correction, exhaustion, authority, commit ambiguity and replay assertions.

The current `test-assimilation-gate` runs fast checks, then type/architecture/contracts, then
integration. A global static failure stops that sequence before its later functional proof.
Have the existing aggregate gate collect the required constituent outcomes even when a preceding
constituent fails, and return failure if any fails. Do not skip static rules or count an unexecuted
integration gate as passing. Keep component checks small and based on concrete shared boundaries;
a broad test count is not an interaction proof.

Feature changes should update current wire producers, consumers, public snapshots, mocks and
behavior mappings together. Do not normalize intentionally invalid inputs in correction tests;
normalize only corrected-final valid fixtures. A retired scenario needs an actual no-producer
inventory and preserved-assertion replacements. A new snapshot or commit ancestry cannot substitute
for behavior preservation. This directly addresses the earlier recurring handler-bypass lesson.

After these provider-free gates pass, fresh model quality still needs separate qualification:
author/reviewer scope convergence and substantive source interpretation remain unproven. The
saved Alpen batch's4->1->4 review findings are a different semantic convergence problem; this
generic codec defect is not proven to have caused it. Do not use current test cleanup to declare
first-attempt model completion or restart Alpen. No fresh model run or allowance is part of this
turn. Existing in-flight token-control and scale/performance limitations also remain as recorded.

## Lifecycle, proof and preservation closeout

Added: exact99-case ledger, four current generic codec regressions, current withdrawal replacements,
nullable wire-producer checks, document MCP wire proof, scoped receipts and this implementation plan.
Modified:32 existing test/helper files, the reviewed public golden and three consolidation witness
fingerprints. Superseded: stale fixtures/expectations and the one artificial admission scenario.
Retired/deleted now: that function's six parameters only. Preserved: all runtime339 Python files,
original dirty work, migrations, schemas, configuration, budgets, pauses, compatibility readers,
historical captures and failed proof. No dual runtime architecture or new compatibility flag exists.

[Executed proof index](../../artifacts/failure-diagnosis-20261027/executed-proof-index.json) lists
all384 unique current outcomes and all21 remaining failure nodes. Scoped lint/whitespace pass;
ten unrelated pre-existing preview lint diagnostics remain unchanged. No frontend/browser work
was needed for these backend contract changes. Global static/runtime defects stay visible.

Fresh read-only after checks match original Alpen22 tables, additional review receipts and10071
bundle files/14 accounting files; the paused candidate's25 tables also match. Earlier frozen/control
files5073, the additional706-file citation qualification and latest system qualification's753 runtime/
control/custody files match. Protected databases retain exact OIDs; no owned synthetic fixture DB
remains. The previous completed system qualification DB remains absent. No full company copy was
created. Current free space was30,087,766,016 bytes at the final catalog check.

Project records updated: current-position, journey and reusable learnings. Decisions did not change:
no runtime architectural option above was implemented/adopted. TODO was not edited because the user
requested a diagnosis/repair plan and test maintenance, not a new agreement to defer existing work.
The plan remains open until its named runtime acceptance gates actually pass.
