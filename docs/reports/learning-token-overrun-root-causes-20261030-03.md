# Why the consolidated Alpen pass used3.01M input tokens — 2026-10-30

The deepest evidenced problem is a mismatch between the lifetime of company knowledge, the
lifetime of the model's working context, and the unit controlled by the allowance. We reuse
prepared host data and emit deltas, but keep discovery, research, Gap and Next inside one model
conversation. That history can contribute input repeatedly. Explicit Goal restores append much
of it again. The allowance admits one CLI process and sees actual tokens only after the work is
finished. Successful publication, small individual packets and zero corrections do not establish
that this composition fits2M.

There is also a concrete handoff gap: the conversation retains Learning's text, but Goal's
original-read ledger starts empty. Two already-read Blockscout originals are marked unread and
read again. This combines the cost of carrying old context with loss of useful read bookkeeping.

This investigation changes no runtime, source data, frozen bundle, allowance or pause. No paid
calls, company APIs, company database connections, data copies, replay writes or worker resumption.
All probes parse saved files or exercise existing accounting/delta/read-rebinding code in memory.
Read-only Codex metadata queries find no per-request history for this ephemeral contact. Separate
concurrent Assimilation edits are preserved; causality uses the exact frozen v74 runtime.

## What is measured, and what is not

| Saved measure | Value |
| --- | ---: |
| Actual reported total input |3,012,198 tokens|
| Cached subset |2,904,320 tokens,96.42%|
| Noncached difference |107,878 tokens|
| Physical CLI contacts |1|
| Captured completed native operations |32|
| Publication corrections |0|
| Original prompt |146,914 UTF8 bytes|
| Of that, frozen discovery JSON |84,039 bytes|
| Remaining prompt instructions/separators |62,875 bytes|
| Captured structured result payloads, compact UTF8 JSON |880,449 bytes|
| Those results: Learning / Gap / Next |242,842 /492,917 /144,690 bytes|
| Goal read snapshots, including first delivery |459,113 bytes across7 reads|
| Host-observed delivered bytes, including protocol responses |1,194,348|
| Host context-work ledger |22,206,910 operation-weighted bytes|

The total is predominantly cached input, not3M new company-data tokens or3M reasoning-output
tokens. Cached input still counts under the existing2M contract. It cannot be subtracted to
declare success. This is not a host byte-to-token calculation: the3,012,198 figure comes from the
CLI's reported usage, and exact replay reproduces it.

All1,194,348 host-observed delivered bytes reconcile:146,914 prompt +142 final-response schema
+159,522 initial protocol responses before the first public agent message +880,449 structured results
+7,321 remaining protocol/serialization bytes. The initial protocol bodies are not separately
captured, so their complete contents are not attributed to schemas. This closes visible byte
accounting without pretending those bytes are an exact backend token bill.

These32 operations are not proven to be32 backend inferences; tools can be batched. Neither the
operation-weighted byte ledger nor payload percentages are backend token attribution. Code-mode
packing, hidden prompts, exact tokenization and any hidden compaction are not reconstructed from
these files. The thread has no saved rollout, thread history or thread log rows; the driver uses
`--ephemeral`. Therefore an exact per-inference/per-phase allocation of all3M tokens, or proof of
why the model privately chose each restore, is unavailable. No truncation/compaction cause is
invented. Complete public client result capture does not itself capture internal backend inputs.

## 1. Deltas replace the working view, not the inference history

The native provider explicitly keeps Learning, Gap and Next in the same conversation. After
Learning settles, its public prompt/results already total389,756 bytes. The18 Goal operations
follow in that same CLI thread. Their actual questions concern senior reliability ownership;
only the relevant completed-Learning outcome and its source closure are needed for that transfer,
not the entire discovery frontier,189-entry research index and every research interaction.

The initial frontier contains64 observations (43,014 bytes),16 resumable investigations
(15,839 bytes),100 open-inquiry questions (14,723 bytes) and Goal orientation (8,999 bytes).
Those are legitimate discovery inputs; this audit does not authorize shrinking the normal
frontier, suppressing contrary evidence or pretending candidates do not exist. Their useful
lifetime for selection is different from their useful lifetime for a later Goal question.

`ReconciliationDelta` changes the model-facing current-view representation. Instructions such as
“discard earlier context” do not implement deletion of earlier messages from the backend's
conversation. CPU/preparation reuse and compact new deltas do not by themselves bound cumulative
inference input. The96.42% cached fraction is consistent with this history-amplification mechanism;
it does not identify which exact cached prefixes account for each token.

Existing boundaries: native `run_learning_pass_with_tools` explicitly requires completing Goal
work in the same conversation; `GoalReasoningSession` and completed Learning inputs retain the
canonical results independently. `run_goal_reasoning_with_tools` already provides a Goal-only
conversation, but current composition reserves it for work where the combined dispatch has not
occurred. It is not automatically a safe retry after a failed combined contact.

## 2. The full-restore escape hatch defeats ordinary delivery reuse

Actual calls15/21/22/23/25/30/31 return full Goal snapshots. Calls21/22/23/25/30/31 explicitly
choose `refresh=true`. The API documents this as recovery of a lost snapshot, not acquisition of
new company facts. Three replies—22,23,31—differ from the preceding Goal read only in
`session_time_budget`. Those three alone emit190,768 bytes.

The code correctly honors the request: `fresh = full or refresh` initializes new empty context
and catalog delivery holders and reissues schema/guidance. Individual views remain below100,000
characters. But every legal full restore can append another59–78KB to the conversation. The
packet limit bounds one response, not the accumulated work of the whole operation.

Concrete unchanged components include a33,433-byte context delta and8,780-byte catalog repeated
across early Gap views, plus10,302-byte instructions and7,760-byte guidance. The same Next
context/capability/lead data is delivered at transition29, then reprinted at reads30 and31.

**Executed counterfactual:** replay the complete saved Goal packet sequence through the existing
`ReconciliationDelta` owner, retain source-read metadata/time, emit changed schemas/guidance, and
reconstruct exactly the same visible context/catalog values. For the six explicit refreshes:

| Same six saved points | Payload bytes |
| --- | ---: |
| Actual full-restore replies |399,916|
| Existing ordinary-delta representation |24,223|
| Repeated representation removed |375,693,93.94%|

Each refreshed context delta can be `{}` because preceding Search/Next transition packets already
delivered the changes. The catalog delta at25 still retains its actual changed row. This proof
assumes an intact receiver view: a genuinely lost or compacted view still needs restoration.
It is not permission to remove restore recovery or current authority/version checks, nor a claim
that actual backend tokens fall by93.94%.

## 3. Learning originals are reread because read knowledge is not handed to Goal

Learning source calls11/12 return complete single-record originals with canonical IDs
`ev_11693d411bcd0473eae4270256c9b2af` and `ev_7f451c28454c434de54662ee42c636ac`.
Goal calls17/16 return byte-identical bodies respectively. They were already delivered in this
same physical conversation, but initial Goal packet15 labels both `complete=false`,
`read_through=0`.

`_goal_reasoning_tools` initializes a private empty `source_reads` map. Its `read_view` correctly
rebinds prior reads across current Goal scopes by canonical Evidence identity plus content
digest, freshly authorizing the current source. Research `read_learning_source` returns its
complete SourceReadPage through another callback and never seeds that map. The previous
Gap→Next continuity fix does not cover this Learning→Gap producer/consumer boundary.

**Executed component proof:** use the actual saved bodies, canonical IDs, Goal scope and read-scope
hashes. Extract the existing native `read_view` closure without starting a semantic turn. Empty
map yields no completed reads; supplied complete Learning receipts rebind both current Goal
handles. The existing code invokes the current-authority callback for both. A fresh denial still
raises; a different canonical ID with the same text is not reused. The authority callback is a
fixture: real SQL authorization is not rerun, and no company DB is opened.

This closes a demonstrated diagnostic gap, not an implemented fix. Other producers of complete
original bodies include Learning `source_searches[*].results.visible_evidence`; previews,
incomplete body pages and mere State support pointers must not be marked complete. A future
handoff fix must inspect those existing producers, preserve exact version/digest and fresh
authorization, and prove native publication and cold replay. Across a fresh model context, old
receipts alone do not show that the new model received the bodies; transfer the required originals.

Two other avoidable exchanges are repeated preparations2/6 even though selection/Search already
supplied the material, and retry28 of the same acquisition-exhausted lead at27. Their small replies
do not make an additional model exchange free: a later inference can still carry a large prefix.
Their exact billed contribution is unknown. The exhausted lead must remain a gap, not become an
absence claim or a reason to raise the acquisition allowance.

## 4. The2M setting is observed after the work, not admitted at each inference

`AskCalls.begin_call` reserves one outer contact with zero input-token reservation. Its20MB bound
counts newly observed prompt/schema/protocol bytes. The loop also has time, Search and tool-count
limits. None is a2M cumulative inference-input bound. `_context_work` is diagnostic only; no
admission decision consumes it. All32 operations happen inside the already admitted CLI process.

Until the single `turn.completed` usage event at434.119s, `input_tokens` and `cached_input_tokens`
are null and reserved input is0. Next has already published. Only then does the real input guard
raise `conversation_input_tokens_exhausted`. Acknowledged recovery retains the published work,
while the qualifier correctly refuses complete success. This is successful containment after
an overrun, not proof that the operation was affordable before dispatch.

**Executed accounting proof:** replay every saved event through the actual frozen
`ConversationBudget` in fresh memory. All saved counters match exactly, and first refusal occurs
at that terminal report. A duplicated terminal report does not charge twice. Removing every new
`native_*` capture event produces exactly the same accounting and work ledger. The new capture
hook, host double counting, a hidden repair contact and a byte/token conversion bug do not explain
this overrun. No original budget file is rewritten.

A hard in-flight2M guarantee cannot be inferred from one aggregate report first emitted after
completion. It would require control/observability at the actual inference request boundary, or
a separately proved conservative bound. Current public traces do not supply that guarantee.

## What survived earlier hardening, and why the audits did not establish affordability

The prior46KB duplicate-preparation schema problem is fixed: calls2/6 contain no unchanged
submission/capability schemas and only3,023/5,425 bytes. Selection delivers the first preparation.
All32 client results have one structured payload and a40-character notice, not a full text echo.
Gap→Next support/read aliases work. First-submission publication/cold replay worked. Nine relevant
current source paths match the frozen run; this is not explained by a missing merge of those fixes.

The remaining proof gap is specific:

- `test_sdk_default_next_search_is_bounded_and_delta_view_matches_fresh_restore` proves an ordinary
  repeat is empty and a full restore reconstructs the same view below100k. It does not bound the
  cost of repeated legal restores in an accumulating Learning→Gap→Next history.
- Shared scripted authors merge the delivered delta themselves and read Goal originals. They do
  not exercise complete Learning original reads followed by immediate Goal read-state reuse.
- `test_saved_total_is_exact_once_and_context_work_is_not_backend_usage` intentionally reproduces
  an older3.73M overrun and checks terminal refusal, not successful full-workflow completion below2M.
- The small transport actor reports a fixed1234 input tokens. It proves capture/accounting
  integrity, not a realistic aggregate cost that grows with context and exchanges.

The earlier audit identified the unit mismatch and added useful accounting/diagnostics. It did
not turn whole-operation feasibility into an executed pre-paid success gate. Those finite
mechanical tests should not have been treated as an affordability claim. The consolidation
closeout itself correctly left the2M target unproven; this run demonstrates that gap persists.

## Simplest complete correction direction — proposed, not implemented

1. **Use the current delta path for ordinary reads.** Treat full restore as explicit lost-view
   recovery, with clear API semantics, not a routine freshness check. Preserve the real restore
   path and its source/schema/currentness controls. Prove repeated no-change reads stay cheap,
   while new relevant State and schema/catalog changes are delivered.
2. **Share useful read facts at the existing operation boundary.** Feed complete delivered
   original receipts into the existing canonical identity/digest rebinding machinery, including
   all relevant complete-body producers. Keep fresh current authorization and incomplete/changed
   body controls. Do not add an authority cache, new registry or reviewer.
3. **Bound the model's context lifetime at the durable handoff.** Company memory stays shared;
   obsolete discovery/research transcript need not become the Goal's working context. Reuse
   `completed_input()`, `GoalReasoningSession` and the existing Goal-only native provider path.
   Deliver the exact sealed Learning input and relevant originals/constraints. Keep Gap and Next
   together where their evidence is actually shared. This would change the current combined-call
   policy; it is not an authorized edit or a way to reopen the old one-contact allowance.
4. **Qualify the composed operation, not merely each packet.** Reuse this saved32-operation
   trace for full-prefix exposure/repeated-read gates and native successful publication/cold
   checks before another paid run. Retain the64-entry frontier, one research question, original
   required dependencies, correction limits and intended aggregate resource bounds. Do not just
   stop passing `goal_reasoning`: that also changes the research question quota1→4 and deadline
   ownership. A phased implementation must deliberately preserve those policies and share one
   cumulative allowance rather than grant every phase a fresh2M.

An illustrative public-history exposure score is16.99MB-operation for the actual sequence,
14.23 after delta representation alone, and6.74 for an idealized scoped handoff plus delta use and
removing three clock-only reads. This is neither tokens nor an observed saving: additional
Goal-only bootstrap/hidden overhead and changed model choices are not measured. It supports a
complete direction, not a claim that the proposed system already meets2M. Do not solve the target
by subtracting cache hits, raising allowance, dropping known progress or removing source checks.

## Executed proof, custody and remaining gaps

Artifacts: `artifacts/learning-token-overrun-investigation-20261030-03/`. The scripts account for
all32 captured public results, replay actual accounting, reconstruct the entire Goal delta
sequence, and exercise the existing read-rebinding kernel with positive/fresh-denial/wrong-ID
controls. They do not rerun model reasoning or company workflow publication.

Protect12,019 older frozen/accounting files,1774 frozen runtime files,28 private receipts and the
prior public run artifacts by exact hashes. Separate concurrent Assimilation changes in the
current checkout are recorded, never restored or overwritten. No old budgets/pauses/data are
written; no company DB is connected. Codex metadata probes use read-only SQLite with exact
thread-ID queries, not broad private-content scans. No full database copy is needed.

This is a saved-run/provider-boundary audit, not all possible Learning interactions. Remaining:
exact backend request attribution/compaction cause, why each private restore choice occurred,
actual token savings/under2M completion after changes, and native integration of the proposed
handoff/delivery changes. No fixes or policy decisions are adopted by this investigation; no
new paid run or continuation is scheduled.
