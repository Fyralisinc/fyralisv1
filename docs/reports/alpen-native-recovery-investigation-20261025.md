# Alpen failure: native recovery and composition investigation

2026-10-25 UTC. Investigation only: no product code, schema, runtime policy, model allowance,
canonical data or frozen runtime was changed. No worker was resumed and no model/company API
was contacted. The executable reconstruction and this report do not establish a repaired system.

## Conclusion

The deepest demonstrated cause is **fragmented execution contracts**. We hardened individual
validators and some correction paths, but did not establish the successful correction/publication
contract for the exact combined application, enabled reviews and finite budgets used here.

This run contains two distinct failures. Intake used a terminal atomic proposal followed by an
independent review and an external correction stage. Maintenance had a live native submission
tool, but its source-format check and tool allocation made correction impossible at the boundary.
The CLI then allowed that maintenance failure to prevent independent scientific Learning.

Strict admission and budget guards worked: no rejected proposal was published and no unapproved
extra model contact occurred. That is containment. It does not establish a usable bounded workflow.
The target should be no avoidable external mechanical repair calls, actionable correction inside
an admitted interaction, and explicit semantic uncertainty. No model can be guaranteed never to
need a substantive correction. An independent semantic review is itself a model contact, not a
repair contact.

## Provenance and present state

- Failed execution: immutable `runtime-integrated-v7`, originating at bcaae16b plus its declared
  preserved layer. Investigation source: consolidated 5935357a. Relevant review, quote, patch and
  CLI failure mechanisms remain present in current source.
- A separate authorized identity cutover has since selected `runtime-integrated-v8-identity` at
  5935357a and upgraded the existing database schema. This investigation does not undo or extend
  that cutover. V7 is historical failure evidence; do not run its native database readers against
  the upgraded schema. The reconstruction imports only its pure review/patch contracts.
- Target: `fyralis_alpen_integrated_20261024_02`, OID564737031. Explicit SQL inspections use a
  server-enforced read-only transaction. No independent database copy was created.
- There are 1,239 imported completed batches. The first integrated attempt at1240 remains
  retryable/unpublished. Its two new contacts are spent; the original imported contact remains
  charged. One maintenance contact was spent. No scientific Learning job or new capability was
  published by this resumed run. The original221/96 ceilings, pauses and failure holds remain.

## Exact intake chain

1. The first new contact authored a joint proposal: nine State beliefs and no Goal updates.
2. The second contact was the required independent core Goal-selection/participation review.
   It returned four gaps concerning three existing Goals. This was not a second draft or a
   mechanical repair call.
3. `SharedIdentityBatchRunner._run_atomic_native` saved the candidate and review, then requested
   a targeted correction through `CodexCliProvider.review_atomic_joint_proposal`.
4. `ConversationBudget.begin_call` rejected that third new contact before transport. Batch1240
   had only two new contacts remaining. No canonical publication occurred.

With the current separate-stage architecture, the clean path requires draft + review = two
contacts. One corrected proposal with a new independent review requires at least four. The
ordinary three-contact cap therefore does not qualify even one complete correction. Review's
own malformed-output retry and newly exposed context can require more; four is a lower bound,
not a sufficient allowance for every batch. Automatically increasing the allowance or dropping
review would violate the preserved boundary.

### The correction cannot express all the actual gaps

All four saved gaps name append position0 because the draft has no Goal rows. The review feedback
deduplicates them into one `goal_append` target. `native_joint_repair.target_schema` permits at
most one edit for that target; `apply_targets` permits one replacement row and rejects repeated
paths. The actual feedback therefore cannot express updates to all three affected Goals in one
targeted repair. Returning `full_repair_required=true` requests yet another generation stage.

The reconstruction confirms that one append preserves identity/State and that two appends fail
with `path repair exceeds its selected targets`. This is a patch-contract proof, not canonical
admission of the synthetic row. Merely adding contacts would leave this avoidable iteration.

### The reviewer loses the meaning of closed Goals

Canonical `GoalContext` already exposes `close_reason`, version and `superseded_by`. The core
participation packet retains only `status` from that lifecycle context. The author had closure
reasons; the independent reviewer did not.

Two of its four gaps request participation-only revisions to `goal:061df80907f2e9057acb36f6`.
Resolving the issued handle against saved Goal versions gives canonical
`goal:19c35d65fae5eb7b868e66e6261f59d6`, version3, closed with reason `invalidated`. This was an
extraction corrected by the reviewed portfolio, not simply a completed valid pursuit. That
distinction must reach the reviewer. The other two gaps target active fee-model and audit Goals;
restoring closure context does not prove those material omissions disappear. Do not automatically
suppress all closed-Goal participation, reopen an invalidated Goal, or treat this inspection as a
new semantic adjudication.

## Exact maintenance chain

The first maintenance invocation was Goal review, not scientific Learning. The model made four
searches and eleven reads, then submitted at tool action16, the total limit. Its proposal contained
28 pair verdicts,11 connections and30 citations.

Exactly three citation fields were rejected, involving two distinct quotations:

| Path | Source | Submitted start | Delivered start |
| --- | --- | --- | --- |
| `/pairs/20/support/1/quote` | E39 | `it looks like` | `It looks like` |
| `/connections/7/support/1/quote` | E42 | `we suggest` | `We suggest` |
| `/connections/8/support/1/quote` | E39 | `it looks like` | `It looks like` |

The remaining text in each quote is identical to delivered text from that same source. This was
not wrong-source evidence or invented wording. The host returned only the first generic quote
error, without its source or field path. The model then ended with `{"completed":true}` without
an acknowledged submission. The provider correctly raised `CodexCliProtocolError`.

### Executed reconstruction

The private script reconstructs the exact delivered-text closure from saved native events and
calls the frozen v7 admission contract. Search events do not retain their original arguments, so
this is an admission reconstruction, not a new native search or full transport/publication replay.

- The unchanged saved submission reproduces the same quote rejection at action16.
- Correcting it after rejection attempts action17 and reproduces budget exhaustion.
- Restoring only the three first letters to exact source wording before action16 acknowledges
  the complete proposal. All28 pair verdicts and11 connections remain; no judgment is replaced or
  discarded. `canonical_writes=false` is retained.
- Wrong-source, unseen-text, missing-pair and unknown-Object controls remain rejected.
- The canonical failed review saved29 initial sources, while43 source handles were delivered.
  Its durable failure detail is only `CodexCliProtocolError`. The14 additional source mappings
  and exact rejection are recoverable from private events, not its failed material row.
- All695 v7 and701 v8 manifest file hashes and14 original pause/accounting file hashes match.
  No model contact or database write was added.

Executable/receipt:
`/Users/rachinkalakheti/fyralis-company-trial-alpen/integrated-resume-20261024-01/recovery-core-investigation-20261025/{replay.py,replay.json}`.
The receipt binds its script, original prompts/responses/events, usage, manifests and run selection
by SHA256. Passing this counterfactual does not judge the business truth of the pair decisions,
publish connections, restore a failed command, or demonstrate live model reliability.

## Why scientific Learning never started

`BackgroundLearningWorker.run_once` already records Goal-review failure separately and can proceed
with its own claim. `GoalGapWorker.run_once` likewise catches advisory review failure and preserves
due Goal work. However, the `learn` command in `scripts/run_current.py` first runs Goal maintenance,
sets `maintenance_failed`, and substitutes `needs_attention` for calling the Learning worker at all.
The finite supervisor receives exit1 and holds maintenance. No Learning job is created.

The CLI composition contradicts the independent worker boundary. A shared authorization, snapshot
or exhausted-budget failure still must stop affected work. An advisory Goal-review format failure
should retain its own hold without automatically disabling independently eligible scientific
Learning. Pending feedback and a dispatched combined reasoning conversation need separate treatment;
do not indiscriminately remove their existing safety gates or dispatch a second model call after
an indeterminate combined execution.

## Existing machinery, affected paths and what qualification missed

| Boundary | Existing reusable machinery | Gap on the actual path |
| --- | --- | --- |
| Issued context | `GoalContext`, `goal_wire`, source-local evidence/navigation | Participation packet drops closure reason/survivor; full search packets repeat previews. Repetition is measured, not established as the terminal cause. |
| Mechanical source admission | `source_passages` maps supported surfaces to raw spans; Learning already resolves bounded display variants | Goal review, identity review, Person Goals and participation review separately require raw substring equality. Earlier first-letter fixes did not become a shared applicable contract. |
| In-conversation correction | `StateReviewSession` stage/amend/finalize, repair digests, canonical preview | Atomic intake selects lookup/read tools, then terminal output; admission/correction occurs after the author process exits. Existing targeted patches isolate edits, but still cost separate contacts. |
| Semantic review | Exact input-digest-bound participation review, saved candidate/review receipts | Review precedes identity/canonical admission and final context exposure; changing the proposal correctly invalidates approval, exposing an unplanned stage cost. |
| Multiple corrections | Host-selected path patch schema and basis checks | Multiple missing Goal updates collapse to one append slot. Valid sibling preservation exists; complete correction expressivity does not. |
| Bounded Goal review | Exact delivered sources, pair accounting, explicit acknowledgment, authorization | Exploration can consume the total allowance; no correction reserve. Person Goals already separates source/control phases within a finite total. |
| Failure/restart custody | `goal_reviews.material/result/failure`, command IDs, pending holds | Failed review loses expanded material and structured rejection detail; only successful acknowledgment persists expanded material. Existing holds correctly forbid implicit retry. |
| Composition and budgets | Native worker independence, before-contact accounting, frozen configuration/receipts | CLI gates Learning on advisory failure; launch checks do not establish that requested recovery fits the enabled stage graph. |

This is a recurring family, not evidence that every earlier repair is absent. September's
[repair audit](native-repair-workflow-audit-20260927.md) implemented compact exact-session
continuation; that can still involve another physical CLI invocation. The
[v159 investigation](alpen-v159-repair-surface-investigation-20260928.md) already recorded a
first-letter quote rejection and the split between source representations. Current source has
enforced path patches absent from the older atomic design; it has not moved atomic admission
into the author's still-running tool interaction.

Qualification is also partial rather than nonexistent. The current CLI has a scripted real-wire
atomic clean-path test that publishes identity/State/Goal in two contacts and replays in zero.
Goal review has an actual MCP SDK correction test with spare tool actions. Neither covers the
captured30-source profile, multi-Goal omission, review/re-review budget, final-action submission,
or CLI Learning independence. Earlier legacy provider tests cover another selected path. A
frozen manifest proves provenance; it cannot substitute for these successful interaction gates.

## Required repairs and stopping rule

The [core repair plan](../plans/native-recovery-core-20261025.md) specifies small ordered packets,
existing producers/consumers, cleanup accounting and the success gates. Start with executable
captured-failure cases, not another model rerun. Preserve independent semantic review, exact
source provenance, native atomic publication, original charges and durable holds.

No product repair is implemented or promoted by this investigation. No blanket "all possible
gaps closed" or zero semantic correction claim is justified. The plan must be implemented and
its native successful-publication/restart gates passed before a separately authorized bounded
live qualification. Batch1240 also needs an explicit versioned saved-contract/allowance handoff;
the remaining later-batch contacts do not authorize restarting it.

## Closeout

Requirement: an admitted workflow must be able to complete a bounded expected correction while
preserving meaning, authority, costs and canonical atomicity. Affected paths are inventoried above.
Executed proof is saved-admission reconstruction, actual patch-boundary failure, read-only canonical
lifecycle inspection and preservation hashes. Native publication after these fixes, fresh model
judgment, the first scientific Learning/capability pass and production operation remain unproved.

Added: report, repair plan and private executable/receipt. Updated: current position, journey and
the reusable failure lesson. Removed or superseded: nothing. Product code, schemas/migrations,
public/frontend contracts, policy/configuration, tests and runtime artifacts are unchanged. No
application tests were run for this documentation/investigation-only change; scoped diff checks
are the appropriate repository verification. Decisions/TODO were not changed because the repair
design is a recommendation and no implementation or explicit postponement was agreed.
