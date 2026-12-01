# Native validator simplification: source location, relationships, and one commit

2026-09-28. **Status: native implementation complete with provider-free gates;
matched live qualification and promotion remain open.** The user paused the full
Alpen v159 run and all scheduled checks. Its 37 published batches/590 records,
batch37 repair receipts, frozen runtime and database remain unchanged. This
plan implements the direction in [DEC-20260928-006](../learnings/decisions.md)
in the active native code path. The [offline implementation report](../reports/native-validator-simplification-offline-20260928.md)
records its test and cleanup boundaries. It replaces the
active native shared Assimilation contract; historical frozen runs keep their
own bytes and receipts. It does not redesign ordinary Search, synthesized
Learning, legacy whole-State v1 or the unpromoted rebased experiment.

## Outcome and exact boundary

The model makes semantic decisions once: which existing or new Object a
material mention denotes; which facts and intended outcomes to save; who owns
them; and which other Objects participate. The host owns source coordinates,
access, versioned references, resource limits and durable publication.

Three relationships must remain distinct:

1. **Source occurrence:** an explicit claim that a particular span in one
   Evidence source refers to an Object. Only this relation needs a source-local
   mention selector and exact raw support. Name equality is a candidate, not
   proof of identity; namesakes require model choice.
2. **Claim basis:** issued, readable Evidence used to support a State or Goal
   proposal. A citation traces the proposal; it does not mechanically prove
   its prose or guarantee that every material idea was extracted.
3. **Contextual participant:** an issued, visible Object the model judges
   relevant to a State entry or Goal. It may be absent from that particular
   cited source. This link is not an assertion that the source names the
   Object, does not create an Evidence identity binding and grants no owner or
   execution authority. The model must preserve uncertainty in the claim.

Keep current State write-owner scope and Goal-owner/lifecycle rules as distinct
checks. The user asked to loosen *participant* linking, not to let any visible
Object become the owner of any source's claim. An explicitly source-bound
participant may also be contextual, but neither link is inferred from the
other by the host.

## Smallest model-facing contract

Issue stable, short passage handles for **delivered** source text (for example
`S4/P7`), tied to the Evidence ID, revision digest, access snapshot and raw
start/end. Reuse the existing Evidence-navigation paragraph/line boundaries;
split an exceptionally long region deterministically. Do not pre-enumerate
every noun or create an exhaustive entity catalog. The model may still ask for
more source text and look up Objects or Goals. A preview that was not read is
not a citable passage.

Submit one compact proposal containing only changes:

```text
mentions: explicit source-occurrence decisions only
  {local_ref, passage, surface, action, existing_candidate_or_new_definition}
state:   {owner, add/revise/close/keep, statement, basis, contextual_objects}
goals:   {owner_or_goal, add/revise/close/reopen, desired_state,
          standing, basis, contextual_objects}
```

`owner`, participant and predecessor references use issued handles or local
new-Object references from the same proposal. The host supplies optional
defaults and groups repeated exact owner handles; the model does not copy a
long quote, count raw character offsets, send no-op rows for every source or
repeat a complete State/Goal catalog. Retain reasons only where they carry
semantic uncertainty or a correction choice. Existing operations and limits
remain typed. The final schema must be derived from one versioned contract,
not a separate prompt-only field list.

Example: a new source says `Prover will rotate the VK` and prior visible
context associates OL with the prover pipeline. The model may bind the source's
`Prover` mention and propose an Alpen Goal that contextually includes OL even
though the new passage never says `OL`. The stored OL relationship must appear
as contextual participation, not as a fabricated source occurrence. If the
model explicitly claims the passage says `OL`, that occurrence claim fails.

## One host path from proposal to publication

1. **Issue one frozen view.** Bind every source passage, Object candidate,
   current State/Goal handle and tool-read result to the principal, tenant,
   revision and retrieval cutoff. Keep current bounded routing and on-demand
   lookup; do not expand an unchanged context on repeated reads.
2. **Normalize representation only.** Parse the versioned wire; fill harmless
   defaults; group repeated exact owner sections; resolve local references.
   Reject an actual conflicting duplicate. Normalization must not choose an
   Object, rewrite meaning, remove a participant or infer a Goal.
3. **Resolve explicit occurrences.** In a selected issued passage, find the
   model's short surface as a whole mention in the displayed text, then map it
   to one canonical raw span. Permit Unicode-normalized, case-folded matching
   of the same words; never substitute altered words or cross token boundaries.
   Use the existing display-to-raw mapping for
   Markdown, transcripts and similar representations. If there is one valid
   occurrence, return its raw support. If there are several, return numbered
   local options for model selection. If none exists, return a precise error;
   never use fuzzy substitution or silently bind a nearby name. Preserve
   explicit occurrence choices and source revision checks.
4. **Validate authority and relationships together.** Verify issued/visible
   Evidence and Objects; creation collisions; exact source bindings; State
   owner and current-entry scope; Goal owner, standing and predecessor;
   citations; contextual Object visibility; action/version/budget limits.
   Do **not** require contextual participants to be bound on any cited source.
   Do not restore the retired complete-Goal-catalog ADD gate. Treat semantic
   novelty and relevance as model judgments, with quality checks below. If a
   tentative new identity reveals a relevant current State entry or Goal the
   model had not seen, roll the attempt back and issue that context for a
   revised proposal; do not commit a partial identity or validate against a
   hidden predecessor.
5. **Commit one accepted decision.** After the model call, run the real
   identity and canonical State/Goal admission code under one caller-owned
   application publication transaction. The existing `RuntimeDatabaseScope`
   can lend one connection and nested savepoints; first prove that the shared
   identity service, semantic journal, State/Goal writers and batch receipt all
   participate. An identity write made during validation rolls back with a
   rejected State/Goal. On success, commit the same accepted operations and
   idempotent receipts once. No model/network wait occurs inside the database
   transaction. If a consumer cannot join this transaction, stop and design a
   recoverable atomic boundary before promotion; never claim atomicity from
   adjacent independent commits.
6. **Repair one decision when needed.** Return `{code, path, source/passage,
   object_ref, options}`. An ambiguous mention asks for a choice; a stale
   version asks for refreshed context; an unauthorized handle rejects. Keep
   accepted semantic decisions in the pending proposal and amend only affected
   paths. Do not silently delete a relationship to make admission pass. The
   candidate must be rechecked against one settled issued view before commit.
7. **Replay exactly.** Persist the contract version, issued-selector digest,
   normalized proposal digest, final operations and route membership. A
   restart must either replay the accepted outcome or recover the still-open
   attempt; it must not re-run model interpretation, duplicate Objects or
   publish a subset of the batch.

The joint transaction is a *single authority path*, not a second validator
that duplicates the canonical binders. Retire the stage/finalize digest dance
for new native batches only after the fault and replay gates below prove the
replacement. Historical versioned sessions remain readable under their pinned
runtime.

## Contextual participant storage and readback

The present `grounded_object_ids` is source-bound at Goal admission **and at
Goal readback**. State's lexical links and its writer also enforce source
bindings. Relaxing only the first Goal check would publish an unreadable Goal;
reusing `grounded_object_ids` for unrelated contextual meaning would mislead
Search, Learning and product readers.

First prove an ephemeral `contextual_objects` proposal on captured cases, with
no migration. If it passes, add a separate versioned contextual Object link to
observed State entries and Goal versions; old rows have an empty link. Keep
existing source-bound IDs for exact links. Validate contextual IDs for
tenant/access/issued scope at write and read. If a contextual Object later
becomes inaccessible, do not leak its link; re-evaluate the record's safe
projection without treating its absence as loss of the cited Evidence. Extend
Object-scoped retrieval, Goal readback, product Goal views, answering and Goal
gap watches to find contextual links while labeling them as interpretive
relationships. Learning and authority code must not treat a contextual link
as direct source binding or permission. The precise additive SQL columns and
indexes are chosen only after the executable core demonstrates value and the
consumer inventory is complete; preserve historical migrations and receipts.

## Implementation sequence and gates

| Stage | Smallest change | Required proof before next stage |
| --- | --- | --- |
| 0. Freeze controls | Collect saved first responses and source/DB receipts from quote repairs, batch24, batch37 and the batch28/30 omissions. Record current call/token/wall costs, including unknown timeout usage. No live call. | Exact source membership and original positive/negative cases are reproducible provider-free; current v159 stays paused. |
| 1. Pure locator | Implement issued passage handles and one display-to-raw resolver in a focused module; no DB write or new prompt. | All captured quote-only first responses locate correctly. Repeated namesakes, wrong source/speaker, changed words, unread previews, stale revisions and invented handles remain rejected. Count false accepts as well as avoided repairs. |
| 2. Pure relationship admission | Separate explicit bindings from contextual participant refs in an ephemeral proposal and run the existing canonical owner/citation/lifecycle checks. | Batch37's OL relationship survives without claiming an S4 OL occurrence; absent-source but relevant State and Goal participants pass; unissued/inaccessible IDs fail. Batch24 is evaluated for semantic precision rather than required to fail mechanically. |
| 3. Transactional core | Wire one existing-Object, one-source proposal through a caller-owned Postgres transaction, then add new-Object and multisource cases. Reuse current State/Goal binders and idempotent command IDs. | Fault injection after identity, State, Goal and route write leaves either no effects or one complete result. Rejection leaves no identity binding. Concurrent registry/Goal changes and lease loss fail safely; restart/replay produces exact hashes. |
| 4. Persist contextual links | Add the smallest append-only migration, versioned wire and actual readback/retrieval changes after stage 2/3 value gates. Historical rows default to no contextual links. | Write/read, access revocation, Object merge, Goal revision/inherited support and State correction work across all named consumers; no contextual link is promoted to source proof or authority. |
| 5. Native contract and cleanup | Replace quote-coordinate output, joint identity-first staging and separate native finalization for **new** batches. Keep Search, on-demand lookup and real ambiguity repair. Advance native prompt/wire versions; do not mutate v159. | One-call normal path, precise repair feedback, unchanged declared budgets, bounded rendered prompt and exact source-to-route replay. Search every superseded producer/consumer before closing. |
| 6. Matched live gate | Only with later user authorization, freeze an isolated candidate and unchanged control on identical sources, checkpoint, model/reasoning, deadline and budgets. Do not run two writers on one target. | Compare source-first identity/State/Goal recall and precision, especially batch24/28/30/37; downstream Search/answers, first-call acceptance, repairs, total paid calls/tokens and whole-batch wall time. No promotion for fewer repairs coupled to more false links or missing Goals. |

The first executable slice is stages 0–2. No migration, feature flag, dual
writer or full-run restart is justified before that gate. If the transaction
topology or source-read contract defeats stage 3, revise the plan from the
failing receipt rather than adding a second validation framework.

## Replacement and cleanup inventory

- **Add after gates:** one host-owned locator, a versioned compact proposal
  contract, a shared transaction coordinator and contextual links only if
  ephemeral proof passes; focused unit/PostgreSQL tests and immutable gate
  artifacts.
- **Modify after gates:** native source delivery and parser
  (`providers/evidence_navigation.py`, `providers/identity_batch.py`,
  `providers/codex_cli.py`); shared coordinator
  (`app/shared_identity_batch.py`); identity service and transaction scope;
  canonical State/Goal admission, writers and readback; retrieval/product/
  answering/Goal-gap consumers that read Object links; tests and native prompt.
- **Supersede/retire for new native runs:** model-authored quote-as-coordinate,
  growing `_wire_span` representation fallback chain, presentation-only repair
  triggers, identity commit before semantic validation and the new-run
  stage/finalize digest loop. Remove the obsolete prompt/tool paths only after
  their producer/consumer scan and paired gate. Historical pinned readers and
  receipts are deliberately preserved.
- **Schemas/migrations/configuration:** no change for stages 0–2. Later
  contextual link persistence is additive and versioned; inspect
  `goal_versions`, observed State entry storage, indexes, readback and public
  snapshots before writing its migration. Keep original budgets and model
  quality. No speculative configuration or background worker.
- **Temporary compatibility:** only explicit old-versus-new protocol versions
  for historical frozen sessions. The shared batch owner is responsible for
  retiring the old path from *new* composition after matched quality and
  latency gates; no indefinite silent dual execution.

## Proof limits and stop conditions

Mechanical acceptance proves authorized, internally consistent publication,
not faithful meaning or complete extraction. Audit original sources against
saved identity, State and Goals independently. The previously omitted
stable-swap/Fluid dependency and CLO-development Goal remain failed semantic
samples until a separate one-call output-contract experiment improves them
without duplication or latency regression. Do not add a mandatory second
model checking pass to compensate for validator omissions.

The paused full 26,351-Evidence/1,313-batch Alpen qualification may continue
only on the user's explicit resume, after a new frozen compatible runtime and
exact completed-prefix/membership parity if any runtime change is selected.
Preserve every failed bundle, paid-call receipt and unknown timeout usage.
