# Sparse, demand-driven identity in shared Assimilation — action plan

2026-09-24 integration note: the user subsequently requested sparse-v1 identity
in the rebased semantic workspace, including the latest State update and context
refresh fixes. DEC-20260924-003 supersedes this plan's earlier boundary that
left rebased clients unchanged. The native live semantic failure still stands;
integration is not production promotion, and Alpen v114 remains paused.

2026-09-23. **Status: sparse runtime core implemented; frozen GPT-6 Sol
batch-four semantic gate failed. No promotion or deferral experiment.** See the
[implementation report](../reports/sparse-identity-implementation-20260923.md)
and [live screen](../reports/sparse-identity-gpt6-live-screen-20260923.md).
The user approved keeping deferred identity as a separate experiment, not as the initial
runtime policy. This plan supersedes the *initial candidate-delivery recommendation* in
[identity preparation and repair prevention](fyralis-v1-identity-preparation-and-repair-prevention-20260923.md)
if its gates pass. That plan's exact occurrence, selector, support, recovery and safety
requirements remain. Read [current implementation context](../learnings/current.md), the
[selector qualification](../reports/identity-preparation-latency-qualification-20260923.md),
and the [paused-run latency audit](../reports/alpen-v114-paused-latency-audit-20260923.md)
before implementation. Current code and fresh receipts outrank these proposed steps.

## Objective and boundary

Keep one durable, source-backed identity for an enduring person, organization, project,
system or document when that identity helps cross-source continuity, State, Goals,
Retrieval or correction. Avoid asking the model to classify every noun, manufacture
aliases, or inspect a catalog of unrelated Objects. Minimize **whole-batch** wall time
and normalized model cost while preserving identity and downstream judgment quality.

The first implementation retains the existing shared native conversation, Object
registry, source-qualified candidate selectors, exact occurrence adapter,
`lookup_objects`, trusted identity validation, ordered commits and recovery. It changes
when candidates are prepared and what reaches the model. It does not change the
per-trigger State `source_reviews` requirement, Goal admission or Learning. An
experiment in *deferring more identity work* follows only after the sparse core is
measured. Do not infer permission to resume the operator-paused Alpen v114 run.

### Evidence that shapes the plan

- In the matched 22-Evidence batch-four comparison, selector preparation saved about
  1.75 seconds, but total wall time rose from 347.45 to 421.28 seconds. The selector
  initial request carried 112 candidate choices, 111 documents, plus 124 prepared
  occurrence rows. Identity accepted earlier, then a rejected State stage and repair
  erased that gain. Four people created by control were left unresolved by selectors;
  neither arm's creations have a complete source-grounded correctness adjudication.
- In the five paused-run continuation batches, 3,291.4 of 3,359.5 database seconds
  were in the CLI. Measured MCP work was 293.6 seconds. Repeated large-context turns,
  first-stage deliberation and rejection repair are larger targets than an extra
  second of name-query preparation. Tool-free intervals cannot be attributed solely
  to inference rather than queueing or transport.
- The v119/v120 sparse **State** review experiments were removed after a failed
  throughput gate and divergent State/Goal output. Do not fold State review changes
  into this identity experiment or infer that fewer output rows preserve quality.

## Target ordinary flow

1. **Trusted source facts first.** Evidence text appears once in the shared request.
   Keep its source handle, time, access/snapshot scope, trustworthy native author or
   actor references, and accepted prior bindings. A native author ID establishes
   attribution only; it does not identify every mentioned actor, quoted speaker or
   pronoun. Reuse already accepted exact bindings on replay.
2. **No initial mention census or candidate catalog.** The host does not run
   `_prepared_identity_mentions` or hydrate broad lexical candidates for every
   source. A cheap, already available structured/native reference can be carried as
   a fact. The model is not sent every matching Object or every capitalized span.
   Do not build a universal alias sweep, named-entity model, embedding index, or
   source-wide identity profile to replace the current regex.
3. **Model reads for business meaning once.** While doing the existing State/Goal
   review, it raises only material identity decisions: clear introductions of
   enduring entities, related participants required to preserve a business fact,
   meaningful ambiguity, or a correction. A source with no material identity
   decision takes the existing trusted no-op path. An incidental mention needs no
   explicit `not_entity`; an old wrong binding still needs explicit correction.
4. **Lookup on demand, batched within the conversation.** For plain-text names the
   model requests source-qualified `lookup_objects` for all independent names it
   needs in one call where practical. The host uses existing normalized-name,
   alias and token indexes under each source's tenant, access, support and cutoff.
   Exact name equality gives a candidate, never an automatic semantic match. A
   truncated result never proves novelty. The model may propose a clear new entity
   without an initial card; the existing host-side proposed-name collision check
   must return actual candidates for its judgment before acceptance.
5. **Return only actionable choices.** A routine lookup card contains the issued
   source-qualified selector, kind, canonical name and, if the lookup matched an
   alias, that one matched alias. Do not send raw `obj_` IDs, all aliases, historical
   Evidence, biographies or unrelated documents. Fetch a small authorized source
   excerpt through existing Search/read only when namesakes or conflicting context
   actually require it. Disclose collisions and pagination; never silently drop
   alternatives behind a top-k limit.
6. **Apply sparse decisions through the existing authority path.** Keep
   `mention:{text,occurrence}` and the host's exact-span derivation. Resolve only
   issued source-specific selectors or accepted batch-local creations. The host
   validates support, access, time, registry freshness and source order, then
   persists canonical Objects and bindings. Return mapping and relevant State
   deltas, without repeating source text or full context. Continue the same model
   conversation to ordinary State/Goal review.

Example: the source says “Nora Patel will lead the Atlas launch.” If an authenticated
native user reference identifies Nora, the host uses that reference. Otherwise the
model asks for `Nora Patel` and receives at most a few relevant cards, such as
`S2/C1 | person | Nora Patel`. If no candidate exists, the model can propose a new
person and the host checks that name at acceptance. If two Noras remain plausible,
request distinguishing source context or record uncertainty. The system does not
create aliases `Nora` or `Patel` from this sentence.

## Sequential work packages

### 0. Freeze a comparable baseline before editing behavior

**Owner: implementing agent.** Inventory the active branch, dirty files, prompt and
protocol versions, `SharedIdentityBatchRunner` composition, preflight and saved
recovery rows. Preserve all unrelated dirty work. On fresh isolated clones, capture
the current native selector and the faster legacy-identity control for the exact
frozen batch-four membership; include at least one source-grounded namesake/new-person
case and a later correction/revision case in the qualification set. Do not reuse
the old 347/421-second pair as a current-runtime baseline.

Record exact rendered initial and continuation bytes, duplicate source-text bytes,
candidate query count/rows/hydrated Objects, CLI/MCP/total wall time, internal tool
rounds, identity rejection and State restaging counts, accepted identities,
State/Goals, reported cached/uncached input and output/reasoning tokens, and model
pricing snapshot if normalized monetary cost is calculated. Preserve source hashes,
model/effort, access, database checkpoint, runtime hashes, calls and receipts.

**Exit:** reproducible controls and a source-grounded review rubric exist. If the
control itself cannot complete or the source set does not exercise a novel entity
and a collision, fix the qualification setup before changing runtime behavior.

### 1. Make the initial native packet sparse

**Owner: implementing agent.** In `src/fyralis/app/shared_identity_batch.py`, remove
the active native initial `_prepared_identity_mentions`/regex path and the associated
upfront `preview_compact(names=prepared_names)` candidate hydration. Retain only
authorized trigger/source facts, trusted author and prior-binding hints, accepted
prefix, cutoff and recovery information. Use the existing compact source read with
an explicit empty candidate-name scope where possible; first measure that it does
not hydrate a broad page. Omit initial `prepared_mentions`, `candidate_choices`
and `candidate_choices_truncated` fields. Keep `session.offer_candidates` for
on-demand lookup, including source-specific selector persistence and pagination.

In `src/fyralis/providers/identity_wire.py` and `codex_cli.py`, say plainly that an
absent initial candidate is **not** a reason to leave a clear new entity unresolved.
Remove guidance referring to the initial candidate catalog and prepared occurrence
list. Retain the occurrence adapter: the model can name an exact material span
that was never prepared. Keep source text in the initial request only once; inspect
the exact renderer rather than assuming deduplication. Version the native shared
packet/prompt and freeze a new preflight. Do not alter standalone compact identity
or the rebased experimental path merely to share a wire.

**Exit:** provider-free rendering shows zero initial lexical candidate cards and
zero prepared mention rows, with no broad candidate hydration hidden behind the
smaller prompt. New-entity creation without an initial card and no-op identity both
pass through the existing host authority path.

### 2. Keep on-demand cards minimal and decisions sparse

**Owner: implementing agent.** Reuse `lookup_objects` and its existing 12-source,
12-name-per-source, 64-pair envelope. For a lookup, project only selector, kind,
canonical name and an exact matched alias when useful. Keep full candidate records
and provenance host-side. Reuse a result within the same source/snapshot and do not
reissue identical cards; a result shared across sources must pass each source's
authorization independently. If matching aliases or name tokens yield multiple
possible kinds or namesakes, retain truthful collision/truncation information.
Avoid a new SQL batching layer until query time and row counts justify it.

Keep the existing action set and validation. Tighten model guidance to request one
batched lookup for material unknowns, propose a supported creation when no existing
card is available, keep reasons brief, and omit incidental `not_entity` proposals.
Do **not** auto-add first names, surnames, nicknames or local phrases as global
aliases. Preserve directory-backed full names/handles and typed source references.
Do not auto-match a unique plain-text name: two people can share it.

**Exit:** a material new person is created without a candidate card; an exact
namesake collision returns both choices; a short-name/alias mention remains
contextual; a private or future alias is not exposed. Fewer packet bytes must not
come from hiding an eligible candidate or weakening validation.

### 3. Prove authority, recovery and downstream behavior

**Owner: implementing agent.** Extend focused tests in
`tests/app/test_identity_repair_prevention.py`, `test_shared_identity_batch.py`,
`tests/providers/test_identity_wire.py` and relevant Object tests. Cover an
unprepared new name, same-name distinct people, same text at two occurrences with
different referents, cross-source selector misuse, a source actor versus quoted
speaker, visible and private aliases, a truncated lookup, revision/correction,
interrupted rejection, accepted-prefix replay and exact support/cutoff validation.
Use provider-free tests for mechanics, not as proof that the model chooses correctly.
Check the current State/Goal consumer path on accepted bindings and verify
`source_reviews` still covers each trigger. Run focused static, schema and
contract checks only where this change touches them.

Search all active producers and consumers of the superseded initial packet:
shared-batch coordinator, provider renderer and MCP callbacks, recovery JSON,
workflow classifier/composition root, `scripts/run_current.py`, source-trial
preflights, tests, evaluation adapters, docs and public snapshots. Remove obsolete
native-path fields/fixtures instead of leaving two accidental initial-packet
architectures. Historical migrations and failed receipts remain untouched.

**Exit:** targeted tests pass, zero-call replay matches accepted identity/State,
and no active native consumer still assumes initial candidates or prepared mentions.

### 4. Run the matched live gate; promote or revert on evidence

**Owner: qualification agent; read-only adjudicator if available.** Use fresh
isolated clones of the same checkpoint and the exact same Evidence membership,
model, effort, provider limits, State/Goal contracts, access and source-order
cutoff. Run the candidate against both frozen controls. Adjudicate from source
Evidence, rather than using the legacy arm's creations or a State/Goal count as
gold. Specifically score false merges, unsupported creations, duplicate Objects,
missed enduring participants, wrong unresolved decisions, State/Goal facts and
later correction continuity. Preserve every request, event, review and receipt.

Predeclare before provider calls: candidate must have **zero** new false merges,
unsupported creations, access/time violations or lost material identities, and no
material State/Goal regression. For a speed-and-cost promotion claim, require at
most **90%** median *paired wall-time ratio* **and** **90%** median *paired
normalized-cost ratio* against the faster semantically acceptable control across
at least three matched batches, including a namesake/creation and a correction
case. Adjudicate each pair's semantics before including it in the speed comparison.
Use the same recorded price schedule for both arms; if price data are unavailable, report token
classes separately and make no monetary-cost claim. Treat one passing pair as a
screen, not a latency distribution. A faster but worse arm fails. If the candidate
fails, retain receipts, explain the first cause and remove the unqualified active
candidate path or leave it isolated; do not continue Alpen.

## Separate experiment: defer identity until it has demonstrated use

Run this only after the sparse core has its own result. It is an **isolated
ablation**, not a second architecture quietly added to the default runtime.
Clone the same sparse-core checkpoint into two arms:

- **Sparse eager control:** resolve clear enduring entities and material related
  participants during Assimilation, even when a source yields no new State.
- **Deferred arm:** retain the Evidence and trustworthy native references, but
  postpone plain-text identity decisions unless needed for a proposed State/Goal
  before its admission, a cross-source connection the model is using, an identity
  correction, or an actual query.
  Do not mark the omission as `not_entity` or as evidence that no Object exists.
  When later needed, resolve against the stored original source span through the
  existing trusted service at the then-authorized cutoff, record when the decision
  became known, and never backdate the binding. Verify this late-binding path
  provider-free before any live arm; if the existing service cannot express it
  safely, stop and scope the smallest separate change rather than adding a new
  deferred queue/store. Run late resolution through the existing identity
  application path with the original Evidence, not an unreviewed query-time
  writer. If query-time binding is not already supported, let the query expose
  the uncertainty and use the later Assimilation/correction path for the test.

Use a two-wave frozen corpus: wave one contains apparently incidental names; wave
two makes one important, repeats a namesake, and corrects one attribution. Ask a
blinded cross-source question after wave two. Measure Object/binding volume,
identity/model rounds, full time/cost, missed links, later catch-up work,
Retrieval/State/Goal/answer quality and correction history. Compare both arms
against direct model-plus-same-data access when judging product value. Adopt
deferral only if it actually lowers **two-wave total** cost and latency without
materially losing connected understanding or correction reliability. If it saves
wave-one work but spends more on catch-up or misses a consequential link, keep the
sparse eager policy. Do not add a runtime feature flag merely to stage the ablation;
use isolated versioned snapshots/branches and receipts.

## Replacement and cleanup ledger

| Category | Planned result and removal gate |
| --- | --- |
| Add | Versioned sparse native prompt/packet, focused fixtures and new qualification receipts. No new runtime service, background job or Object profile. |
| Modify | Initial shared identity preparation, lookup card projection/guidance, prompt/preflight version and affected tests. Modify source-trial or script wiring only where the active packet version is consumed. |
| Supersede/retire | Native initial regex mention census and initial source-wide candidate catalog. Remove their active producer, fields and tests after the sparse packet passes provider-free safety. Preserve historical saved requests as evidence. |
| Preserve | Object IDs, canonical/alias/source-reference tables, Evidence-binding history, exact source anchors, access/support/time checks, collision checks, corrections, source-order commits, State/Goal contracts and zero-call replay. |
| Schema/migrations/public API/config | None expected for the sparse core. If a concrete consumer requires one, amend this plan's lifecycle and prove the smallest core before adding it. No persistent deferral schema or default flag is authorized. |
| Compatibility | Existing standalone/rebased identity clients keep their named contracts. Do not add a general dual native path. The batch runner owns any unavoidable versioned recovery read for already started sessions; remove it after those exact sessions are closed or retained only as immutable historical receipts. Never reinterpret a v3 recovery row as the new packet. |
| Postponed work | Automatic nickname learning, global alias sweep, embeddings, profile generation, universal pronoun resolution, State `source_reviews` redesign and broad reconsideration optimization need separate observed failures and gates. The deferral experiment above is the only approved next identity-policy experiment. |

After implementation, update the current-position section and a dated journey entry.
Record a decision if the sparse policy is adopted; record only explicitly deferred
cleanup in `todo.md`, and add to `learnings.md` only for a reusable finding. Close
with an exact inventory of removed native fields/code versus compatibility retained
and why. A passing provider-free gate is mechanics, not live semantic proof; a
passing isolated live gate is not deployment or permission to resume v114.
