# Full Alpen run: audit of every repair continuation

2026-09-28. Read-only audit after the user's pause. The active v149 worker was
interrupted during batch 17; no semantic writer remains. Sixteen of the original
1,313 batches and 284 of 26,351 records are published. Batch 17 is retryable,
with no published route or reported provider usage. The failed terminal and
original receipts remain preserved. The heartbeat is paused. This report audits
the actual full-run lineage from v133 through v149, not separate prompt trials
or zero-call diagnostics. Copied receipts were deduplicated by physical call ID.

## Count and cost

Nine terminal-rejection episodes were found. Three stopped before a second
provider call because the repair prompt overflowed. Six used a second paid
Sol/high call: four then published in that attempt, while v145 batch 13 and
v147 batch 15 failed after their one allowed repair. Those six second calls
reported **685.1 seconds of provider execution**, **4,538,572 input tokens**
(3,872,000 cached), **95,535 output tokens** and **31,216 reasoning output
tokens**. These are provider-reported usage, not a bill or a measured saving
available from any proposed fix. Failed and interrupted calls without terminal
usage remain unknown. The entire cost of a failed attempt also includes its
first call and later retry; the six-call sum does not capture that.

## Every terminal-rejection episode

| Run/batch | What triggered repair | Could it have been avoided? | Outcome |
| --- | --- | --- | --- |
| v133/1 | STR-4219 Jira link rendered the same URL as target and label. Quote uniqueness rejected a supported occurrence. The rebuilt repair prompt was 303,655 characters, above 300,000. | **Yes, host defects.** Treat identical target/label within one link as one logical occurrence; avoid repeating full context in repair. Both were later fixed. | One paid initial call; no paid repair call. Captured terminal later recovered without another call. |
| v134/8 | STR-1449's one Jira smart link repeated the issue key as target and label. A second raw mention-uniqueness guard rejected the unambiguous link. Repair rendering reached 311,931 characters. | **Yes, host defects.** Coalesce the same link before both quote and mention uniqueness; compact proven duplicate repair context. Fixed in v135. | One paid initial call; no paid repair call. |
| v135/10 | The model chose an OL identity quote that did not contain `OL`. The then-current repair rebuilt a huge fresh context and reached 328,944 characters. | **Mixed.** The locator rejection was correct; the oversized repair was avoidable host design. Exact-session compact continuation replaced full-context rebuilding in v136. | One paid initial call; no paid repair call. |
| v143/9 | New company Goal was proposed without complete owner Goal catalog. On the second call, the model read 27 Goals. Host had erased the pending rejected draft, so its valid repair digest was rejected as stale. | **Partly.** Model could have looked up the catalog before first submission. The stale digest was a host bug, fixed in v144. | Two paid calls; batch published after full restage. |
| v145/13 | First response had genuinely inexact Privy/Tenor locators. The second fixed them but used the visible rendering of one Markdown-linked Strata sentence; raw-only quote/support checks rejected it. | **Partly.** First rejection was justified. Unique inline-link rendering can be mapped to raw source offsets/support without inventing identity; fixed in v146. | Two paid calls; batch failed and was retried. |
| v146/13 | The previous failed attempt left a pending S15 Strata match. Fresh response created a distinct Strata bridge Object but omitted disposition of that prior mention. | **Potential workflow reduction, no proven false rejection.** The model had pending-decision instructions. A clean-prefix retry might avoid inherited pending state, but would need a new response and its quality is unproven. Silently dropping the old mention risks identity loss. | Two paid calls; second retained both distinct bindings and published. |
| v147/15 | Initial Morpho quote was inexact. Second response repaired identity but added five Goals without complete existing-owner catalogs; there was no third repair. | **Partly.** First rejection was justified. Supplying complete scoped Goal catalogs before the one repair, while keeping model comparison, prevents this second independent failure; fixed in v148/v149. | Two paid calls; batch failed and was retried from a clean prefix. |
| v149/15 | First response omitted words from Stefano and Tarek quotes. Second corrected both. The host also fetched complete Alpen Labs and Morpho Goal catalogs again after the model had already read them. | **Mixed.** Exact-quote rejection was correct. Repeated catalog reads were avoidable overhead, not the cause of the repair. A narrow speaker-label anchor might reduce such errors but needs negative cases. | Two paid calls; batch published and replayed exactly. |
| v149/16 | Model proposed Stefano and Alpen Labs Goals without complete owner catalogs. Host fetched the 1-Goal Stefano page and two Alpen Labs pages (32+1). During the second call, the model submitted two incorrectly shaped `amend_state_changes` requests before a digest-only amendment settled. | **Partly.** The current catalog gate predictably costs a continuation when the model skips lookup. Both tool rejections matched the documented shape; a typed amendment schema may reduce wasted in-call attempts. Merely accepting the model's first malformed amendment could have removed a supported redirect Goal, so permissive normalization is unsafe. | Two paid calls; batch published and replayed exactly. |

Source evidence: each listed batch's `think.calls/call-*-review.jsonl`, provider
events, failed terminal and execution summary. V146/13, v149/15 and v149/16
also have `repair-audit.json`; the Jira, native repair, Markdown and v143
reports preserve the earlier root-cause tests and versioned fixes.

## Core findings

1. **Most costly early failures were host representation and repair-transport
   defects.** The Jira and Markdown cases were supported source references
   rejected because the host treated rendered text as independent raw
   occurrences. The v133/v134/v135 repair prompts exceeded the unchanged
   300,000-character limit before a second paid call. These defects have
   versioned fixes; the current v149 runtime does not rebuild full repair
   context.
2. **The complete-owner Goal catalog rule is the remaining recurring repair
   trigger.** It caused v143/9, contributed to v147/15 failure and caused
   v149/16. The check establishes that the model could see an entire owner's
   prior Goals before ADD; it does not itself decide whether a new Goal is a
   semantic duplicate. On v149/16, Alpen Labs required two pages for 33 Goals.
   Reading every owner catalog up front would enlarge ordinary calls, while
   removing the gate without a measured duplicate-quality comparison could
   fragment Goals. This is a workflow design tradeoff, not proof that the
   current rejection is wrong.
3. **Exact-source locator checks still catch real model mistakes.** The v135 OL
   quote, v145 Privy/Tenor, v147 Morpho and v149 speaker-quote errors should
   not be accepted unchanged. For recurring speaker labels, a narrowly scoped
   raw-source anchor normalization is testable; it must keep true ambiguous or
   absent mentions rejected.
4. **Tool repair ergonomics waste context but also protected meaning once.**
   The v143 stale digest was a host bug and is fixed. V149/16's two malformed
   amendment requests were model errors against documented syntax. Their
   attempted replacement would have dropped the redirect Goal; blindly
   accepting alternate shapes might have made the outcome worse.
5. **Mechanical acceptance does not imply Goal coverage.** Batch 16 saved the
   stated Bitcoin fee-control pursuit in State but omitted it from Goals,
   despite the exact source sentence in the first prompt. That is a separate
   model coverage failure, not a repair or validator rejection. Full-run
   publication must not be called semantic success.

Related single-call tool failures are separate from repair continuations:
v144/10 had three rejected `lookup_goals` calls because the host required
documented optional fields; v145 fixed the parser. V146/14 rejected an
authorized read end beyond the 7,207-character source; v147 capped the end to
source length. V135/9 also recorded an invalid-range evidence read in an
attempt that timed out; its cause is not isolated by that receipt. These were
not counted among the six second paid calls.

## Priority before any resumption

First, preserve the paused checkpoint and do not silently rerun batch 17. The
next design decision is whether an existing-owner Goal ADD truly needs a hard
full-catalog gate. Compare the current gate with a bounded, source-first
candidate-Goal exposure on the actual missed/duplicate cases, measuring Goal
duplicates, missing distinct outcomes, time and tokens under the same model.
Do not weaken the gate from this audit alone. If retained, reuse already
complete owner lookup receipts before fetching again and make the amendment
tool's accepted path shape explicit in its schema. Separately test narrow
speaker-anchor normalization against genuine ambiguity. Any runtime change
requires a new frozen compatible continuation; all historical databases,
receipts and the original membership remain untouched. No code or model setting
was changed in this read-only audit.
