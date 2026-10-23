# Alpen full-run repair surface: paused investigation

2026-09-28. This is a read-only analysis of the user-authorized full-run
lineage from v133 through v159. The v159 worker has exited, its progress is
`repair_audit_required` at batch 37, and the `audit-full-alpen-v133-run`
heartbeat is `PAUSED`. No model call, database write, frozen-runtime edit, or
continuation was made for this investigation. The original plan still contains
26,351 Evidence records in 1,313 batches. Only 37 batches/590 records have
published; this count says nothing by itself about semantic completeness.

## What the receipts establish

The [earlier complete repair audit](alpen-full-run-repair-audit-20260928.md)
found **nine terminal-rejection episodes** through v149 batch 16. Three could
not reach a second provider call because repair rendering exceeded the original
300,000-character limit. Six made a second paid call; their reported input was
4,538,572 tokens, of which 3,872,000 were cached. They include failed attempts
that were later retried, not nine distinct published batches.

The subsequent **21 published batches, 17–37**, used 30 physical calls. **Nine
batches (21, 24, 25, 28, 29, 30, 32, 35, 37) needed a second call**; 12 used
one. Their nine second calls reported 6,337,692 input tokens, 5,425,792 cached,
123,534 output, and 45,424 reasoning-output tokens. Their 21 whole-batch wall
times total 7,772 seconds; the nine repaired batches account for 3,754 seconds
of that total, which is *not* the isolated incremental repair time. The two
cohorts together establish 18 observed terminal-rejection episodes and 15
completed second calls. Unfinished/timed-out provider usage is still unknown.
These early, ordered batches are not a random sample from the remaining corpus;
43% repaired in batches 17–37 is an observation, not a forecast.

Compact *new* repair text does not make the second provider invocation cheap.
Batch 37's second rendered prompt was 7,186 characters, but the continued
conversation reported 952,696 input tokens, 847,104 cached. The receipt does
not separate source reasoning from service replay cost, but it shows that
localized feedback alone cannot remove the cost of another call.

Version numbers also overstate the number of distinct model errors. The frozen
continuations preserve failed runs and exact completed prefixes; a new version
often reflects one host correction plus a parity clone. Nevertheless, each
second call and each stopped batch above was real.

### Terminal-rejection inventory

| Batch/attempt | Immediate rejection | Attribution and disposition |
| --- | --- | --- |
| v133/1, v134/8 | One Jira smart link rendered the same target and label twice; a supported mention looked ambiguous. Repair prompt overflowed. | Host source-representation and full-context repair defects. Logical-link coalescing and compact same-session repair were later fixed. |
| v135/10 | OL quote did not contain OL; repair prompt overflowed. | Quote rejection was justified; repair transport was defective and replaced. |
| v143/9 | Existing-owner Goal ADD without complete catalog; then the host erased a pending draft and rejected its own repair digest. | Catalog gate was a costly policy, later removed; digest reset was a host bug, fixed. |
| v145/13 | First Privy/Tenor quotes were inexact; repaired response used a uniquely rendered Markdown link that raw-only validation rejected. | Model error followed by host representation restriction; rendered-link mapping fixed. |
| v146/13 | A retry omitted disposition of a previously valid pending Strata mention. | Justified pending-identity protection; second call retained the distinct bindings. |
| v147/15 | Inexact Morpho quote; repaired response then hit the complete-owner Goal-catalog gate. | Model locator error plus restrictive catalog workflow. The gate and automatic sweep were subsequently retired. |
| v149/15 | Two transcript speaker quotes omitted lead-in words. | Model could have copied the raw lines; bounded unique-speaker mapping was later added. The repair also redundantly fetched complete Goal catalogs. |
| v149/16 | Incomplete owner Goal catalogs; two malformed amendment-tool calls occurred during repair. | Catalog gate retired; typed amendment shape exposed. The malformed edits were rejected correctly. |
| v154/21 | Circle quote omitted one comma. | Host required byte-identical punctuation for one unique unchanged word sequence. General raw-span mapping fixed in v155. |
| v155/24 | Goal linked a separate Alpen system Object absent from its cited source bindings. | Correct rejection of an unproved graph edge; second call removed only that edge. |
| v155/25 | Two independent OL State questions were emitted as separate groups with the same Object handle. | Presentation-only parser rejection. V156 groups equal handles before the existing duplicate/conflict checks. |
| v156/28 | “Agora signed.” occurred twice; Fluid quote omitted Fluid. | Both locators were genuinely ambiguous/absent. The second call supplied unique quotes. The same batch also omitted a material stable-swap dependency from saved meaning. |
| v156/29 | `btcio` quote selected an adjacent sentence without `btcio`. | Correct whole-token rejection; second call changed the quote. |
| v156/30 | Unique Morpho Midnight quote was exact, but title-case mention differed from lowercase transcript words. | Restrictive host locator, fixed in v157. During repair, a near-duplicate Grafana ADD became REVISE after Goal lookup; the distinct CLO-development Goal remained absent. |
| v157/32 | Unique Fluid quote differed only in first-letter case. | Restrictive host locator, fixed in v158. |
| v158/35 | Unique Stefano speaker passage omitted `So `; an arbitrary 48-character minimum rejected its remaining 31-character, seven-word body. | Restrictive host threshold, boundedly widened in v159. |
| v159/37 | Goal included OL as an extra grounded Object, but its cited VK-rotation source had no OL identity binding. | Canonical Goal rejection was consistent with its rule. The model had an issued S4/C5 OL candidate and an explicit OL source mention but omitted the S4 binding. Generic feedback did not identify the missing source/Object pair; repair removed OL from the Goal. This is a supported-relationship loss, not a solved semantic case. |

The batch-21 through batch-35 classifications follow their saved `repair-audit.json`
files and frozen source/response receipts. Batch 37 is newly inspected here:
`full-run-20260928-v159/batch-0037/think.calls`, `original-sources.json`,
`readback.json`, and the current database's
`objects.current_evidence_bindings`. A completed source-first review and
zero-call replay of batch 37 have **not** yet been recorded.

### Other errors that were not terminal second-call repairs

| Failure | Mechanism | Status |
| --- | --- | --- |
| v144/10 three Goal lookups | Tool required optional query fields that its typed API said could be omitted. | Defaulting fixed in v145; scope checks retained. |
| v146/14 evidence read | Authorized read end 8,000 exceeded a 7,207-character source; the model retried inside one call. | End is now capped at authorized source length; invalid start and access still reject. |
| v147→v148/15 retry | Copying a partial rejected identity state into the fixed runtime produced a >300,000-character prompt before a new call. | v149 resumed from a clean completed prefix; failure preserved. |
| v149→v150/17 | A copied retryable batch retained immutable prompt configuration from v149 while v150 requested v142. | Correct configuration rejection; v151 used a clean completed prefix. |
| v151/17 | State review staged a digest over one context, then `finalize` refreshed a changed context and rejected that digest after one paid call. | v152 stabilized the issued view and validation/finalization contract. Exact differing live field was not saved, but the general mutation class was reproduced. |
| v152/17 mixed Search | One shorthand Slack URI was wrong; all-or-nothing multi-question execution discarded two valid sibling results. | Model locator error plus host aggregation defect; v153 preserves valid siblings and reports the missing need explicitly. |
| v153/18 pre-call prompt cap | Repeated State previews granted their retained entries a fresh routing allowance; 149 beliefs produced a 312,578-character prompt. | v154 fixed the routing fixed point; captured request fell to 193,545 characters under unchanged cap. |
| v135/9 timeout and isolated hybrid timeouts | Provider calls did not return complete terminal usage; the isolated hybrid pair timed out before validation. | Not evidence of validator rejection. Usage remains partly or wholly unknown; no cause should be fabricated. |

Sources include the [v143](alpen-v143-repair-goal-review-20260927.md),
[v147](alpen-v147-evidence-read-bound-20260927.md),
[v152](alpen-v152-review-context-root-cause-20260928.md),
[v153](alpen-v153-mixed-source-search-20260928.md), and
[v154](alpen-v154-state-routing-fixed-point-20260928.md) reports and the
preserved frozen receipts. A driver stop on a *successful* repair is an audit
gate; it is not a failed publication. A failed tool result, pre-call prompt cap,
provider timeout, and material omission are different outcomes and are counted
separately above.

## Why another error appeared after each fix

**The deepest demonstrated cause is a contract split, not one bad validator.**
The model reads a source and proposes identity, State, and Goals together, but
the host checks them in stages against different representations and snapshots:
model-written visible quotation versus raw source bytes and offsets; source
candidate versus durable identity binding; issued Object versus Object bound
to the *cited* Evidence; State review's issued view versus refreshed view; and
Goal novelty orientation versus hard admission. A correct semantic intention
can cross most boundaries and fail the last one. Every such failure invokes an
expensive full-conversation repair, even when one punctuation mark or one list
grouping is all that changed.

The quote failures make the split concrete. v133/v134 saw Jira link renderings;
v145 saw rendered Markdown; v149/v158 saw speaker lead-ins; v154 saw punctuation;
v156/v157 saw case. The successive corrections handle legitimate source
formats, but their growing collection in `_wire_span` and `_raw_support_quote`
still asks the model to provide **text as a coordinate**. Exact source
selection is a host responsibility. Changed words, ambiguous occurrences and
wrong-source mentions must remain rejected; punctuation, case, link display,
and discourse lead-ins should not each need a paid model continuation.

The workflow split also explains batch 37. The VK-rotation source explicitly
names OL. The initial request issued OL as S4/C5. The first response wrote an
OL State entry and a company Goal with OL as a grounded participant, but its
S4 identity decisions matched Prover and never bound OL. The database confirms
that source has bindings for its author, Prover, and the document, but not OL.
Goal admission requires an extra Goal Object to be bound to cited Evidence, so
its rejection protected the graph. The repair feedback reported only
`goal_object_not_grounded` with no Goal path, missing Object or source; the
second call removed OL. The Goal text and OL State still describe the work,
but the explicit Goal→OL edge was lost. The trace proves the mismatch and the
repair outcome; it does **not** prove why the model chose removal rather than
the available identity-correction tool. This differs from batch 24, where the
extra Object had no evidenced source binding and removal was right.

The system also has **two separate quality problems that validators cannot
solve**. Batch 28's source-visible USDC/AuSD, BTD and bCLO/USDC stable-swap and
Fluid dependency was omitted from State and Goals. Batch 30's CLO-development
pursuit was saved in State but omitted from Goals. Earlier batches missed named
ecosystem arrangements, knowledge sharing, a CLO liquidity backstop, borsh,
and fee-control Goals. Exact routes, citations, digest checks and zero-call
replay all pass even when a material meaning was never proposed. A stricter
structural validator increases repair calls without detecting those omissions.

The initial qualification gates proved one or a few captured forms at a time.
They did not exercise the diversity of 26,351 original records or all
cross-boundary interactions. The first 37 batches are only about 2.8% of the
planned batches. This explains discovery of *new* formats and combinations;
it is not evidence that every earlier fix regressed. Conversely, focused tests
do not establish that the growing fallback chain will remain safe or fast.

## A smaller validator and workflow: proposed direction, not an edit

Preserve a small **authority kernel**: visible and issued Evidence/Object
handles, source-specific unique referent, access/snapshot/version fences,
supported cited relationships, bounded budgets, one writer, atomic publication
and exact replay. These checks protect truth and isolation. Retire byte-copy,
redundant grouping, default-field and avoidable read-range mistakes as model
repair triggers; normalize them deterministically before the authority kernel.

The smallest candidate worth proving is **one host-owned source locator**.
Issue bounded source-local passage/mention selectors with the content; let the
model select a referent and Object, while the host owns raw offsets and support
quotes. A displayed Slack/Jira/Markdown or transcript representation maps to
the same raw selector. For unseen names, use a bounded on-demand selector
lookup. Ambiguous, absent or conflicting mentions return candidate selectors
for an explicit model choice. This replaces the growing quote-special-case
chain, rather than adding another fallback to it. It must not automatically
equate namesakes or invent a binding from nearby words.

Next, preflight **the complete identity+State+Goal proposal against one frozen
source view before committing identity**. In particular, a Goal participant
must point to a source-qualified identity decision in the same proposal or an
already accepted binding. Return one structured error containing the exact
Goal path, Object, cited source, and missing/ambiguous binding. Once it passes,
commit the same prepared decision; do not rebuild a different context for
finalization. This addresses batch 37 and the v151 digest class at their shared
phase boundary. It is a proposed contract change requiring proof, not a claim
that the present transaction can be safely rewritten in one patch.

Keep **semantic completeness** outside mechanical admission. Compare the
original sources with saved State and Goals on a bounded, representative
sample, then use downstream Search/answer questions that do not themselves
provide the missing meaning. A matched one-call output-contract candidate may
improve coverage; it must be measured for omissions, false additions,
duplicates, tokens and wall time before promotion. No mandatory exhaustive
second model pass is justified by these receipts.

### First executable gate while the full run stays paused

1. Replay the *original first responses* from every quoted-location repair
   through a provider-free candidate locator, plus the genuine negatives
   (v135/10, v156/28 and v156/29, repeated namesakes, wrong speaker and
   altered words). Count avoided rejections and false accepts, retaining raw
   support parity. Do not change frozen runs or spend provider calls.
2. Replay batch 24 and 37 as distinct Goal-grounding controls. Batch 24 must
   still reject its unbound optional Object. Batch 37 must report the exact
   missing S4→OL binding and allow an explicit correction without silently
   dropping the Goal edge. Assert the State/Goal result and source binding in
   the same candidate view.
3. Measure one unchanged-context stage/finalize path and context budget on
   captured batch 17/18 requests. A repeated preview must not change the
   proposal's authority or expand its prompt. Preserve the original cap.
4. Only after these provider-free gates, run a **matched small live test** on
   unchanged sources, prefix, model and budgets. Compare first-call acceptance,
   total calls, meaning coverage, relationship preservation, input/output
   tokens and wall time. Leave the full 1,313-batch worker paused until the
   user explicitly resumes it.

No validator or workflow code was changed in this investigation. No decision
to remove canonical grounding, authorization, version checks, or quality gates
has been made. Historical bundles, databases, failed attempts and unknown
timeout usage remain preserved.

## Subsequent design clarification

The user later rejected the proposed requirement that every State or Goal
participant be literally bound on its cited source. A visible Object may be a
contextual or inferred participant even when that source does not name it.
Its Object reference does not claim an exact source occurrence or grant
execution authority. The earlier proposed batch24 mandatory-rejection gate
is therefore superseded: batch24 is now a semantic precision control for the
new design, while incorrect source-occurrence claims remain mechanical
negatives. This clarification does not change the historical attribution of
the v159 validator's rejection or any frozen runtime. See
[DEC-20260928-006](../learnings/decisions.md).
