# Why the Learning conversation optimization failed

The proposal optimized **how long research stays in a conversation**. The failed run spent
much more on **acquiring and examining new research**. Shorter conversation boundaries did not
control that larger expense. The candidate also introduced preparation work and lost truthful
whole-pass resource orientation. A separate coverage-receipt mismatch appeared at the final
submission: the model had already received the complete source, but the host required another
delivery through a different tool.

This was a plausible optimization hypothesis, not an established optimization. Recommending
conversation partitioning as the strongest solution was too confident before measuring its
effect on research behavior. The live gate caught the regression; the split producer was retired.
Current v45/prompt58 remains the restored continuous producer. This investigation makes no
runtime change and launches no model, database operation or Alpen continuation.

## What was actually controlled

The original screen used two exact copies of the 335-batch owned Alpen target, the same three
fixed previously selected topics, frozen membership and permissions, GPT-6 Sol/high, and the
same Search acquisition policy, publication rules, 128-tool allowance and 1,800-second provider
deadline. It compared v43 continuous research with v44/prompt56 fresh conversations. Both had
complete preparation and untruncated requests. Topic selection was supplied identically before
provider contact; this screen did not test autonomous discovery.

It did **not** hold the model's research trajectory fixed. The candidate changed instructions,
initial context placement, visibility of the remaining selected questions, conversation-local
catalogs, prior-account access and orchestration. One stochastic pair cannot isolate the causal
effect of partitioning from those changes or ordinary model variation.

The audit reads the original requests, ordered tool arguments/results, terminal usage, process
diagnostics, saved conversation exports and closed ledger. Its
[executable receipt analysis](artifacts/learning-session-split-investigation-20261011/audit_receipts.py)
reconciles all operations and normalized reply bytes with the original comparison, checks
specific complete-body equalities, and verifies all 19 input-file hashes remain unchanged.
[The derived receipt](artifacts/learning-session-split-investigation-20261011/receipt-audit.json)
contains counts, timings, hashes and limits. Full company accounts and operation bodies remain
in the private run bundle's `deep-audit` directory.

## The largest measured change was research acquisition

| Measure | Continuous | Split |
| --- | ---: | ---: |
| Accepted investigations | 3 | 2; third unacknowledged |
| Research operations / inquiry lookups | 55 / 5 | 113 / 5 |
| Search attempts / successful Search rounds | 6 / 6 | 20 / 17 |
| History pages | 2 | 23 |
| Successful original-source pages | 25 | 42 |
| Source-page attempts | 25 | 44; two unavailable |
| Structured State entry reads, including history pages | 63 | 204 |
| Distinct statement-and-lineage pairs among those reads | 59 | 170 |
| Index rows delivered across conversation frames | 634 | 1,826 |
| Identical index rows redelivered within a frame | 0 | 0 |
| Same metadata redelivered across fresh frames, ignoring two local aliases | 0 | 687 rows; 392,911 bytes |
| Normalized research reply bytes | 1,159,623 | 3,125,620 |
| Search reply bytes | 544,954 | 2,016,340 |
| Whole pass | 899.9 seconds | 1,876.2 seconds; deadline failure |

Replies grew 169.5%. Search contributes **74.8% of the additional reply bytes**. Of its own
growth, new index metadata adds 668,275 bytes and source-search packets add 640,438 bytes.
The index cache worked inside each frame. Resetting it at the conversation boundary, however,
caused 687 rows to repeat identical metadata with new local State/Object aliases, about 393KB.
There are 1,139 distinct metadata rows after excluding only those two aliases, versus 634 in
the control. Thus both **broader acquisition** and **lost reuse across related investigations**
contributed. This comparison preserves every other metadata field, including history IDs,
dimension, version and preview; it is not a semantic deduplication or a canonical-ID count.

The seed boundary also was not a boundary between unrelated evidence. M2 and deposit research
share OL/EE architecture, tests, deployment and recovery records. Using each seed as an isolated
conversation prevented unrelated history carriage, but also reset reuse for this connected
material. Only two successful source pages repeat across candidate topics; wholesale repeated
source-page reading is therefore not the main observed expense. Metadata reuse and renewed
State acquisition are larger effects.

Both variants retain ordinal widening: the first successful Search uses width 1, the second 2,
and later ones 4. State acquisition and original-source budgets grow with that width. Therefore
an additional Search is also another opportunity to introduce a large new packet. Splitting
the transcript does not prevent that packet from growing the active investigation's context.
Changing that acquisition policy was not part of this experiment.

The third session has no terminal token receipt. Known first-two split usage is 300,401 fresh
input and 25,860 output, compared with 183,893 fresh input and 19,750 output for the entire
continuous run: already 63.4% and 30.9% higher. Known cumulative input is 7.38M versus 7.69M,
but the former excludes the third session. It cannot establish a cheaper complete run. Cached
input, fresh input, output, completion and latency are separate measures; no billing receipt or
dollar estimate is available.

## The divergence started before any split

The first wallet question's complete prepared context is **exactly equal** between the two
variants. No earlier completed investigation exists to remove at that point. Nevertheless:

| Topic | Continuous research operations / Searches / reply bytes | Split research operations / Searches / reply bytes |
| --- | --- | --- |
| Wallet integration | 13 / 1 / 238,343 | 29 / 3 / 683,425 |
| M2 delivery and refactor | 15 / 2 / 303,222 | 42 / 7 / 957,726 |
| Deposit handling and empty batches | 27 / 3 / 618,058 | 42 / 10 / 1,484,469; unfinished publication |

This rules out “rereading earlier conversations explains all the excess” and “the control had
missing first-question context.” It does not rule out effects from active-question framing,
moving preparation into the prompt, visibility of future work or stochastic model behavior.
The supported finding is that substantially more research began before partitioning could
provide its intended history-carriage saving.

The candidate's additional work produced meaningful findings:

- Wallet research connected the July distributor request with the July Morpho discussion,
  later Tenor/Alpen builder choices and the August Turnkey call. It distinguished signing from
  frontend construction, gas, indexing and ownership, while keeping partner acceptance unproved.
- M2 research connected the May staging teardown, local proof success with matching artifacts,
  staging/local incompatibility, later testing progress and persistent lifecycle limitations.
  It still did not establish the original M2 deployment blocker.
- Deposit research added the concrete STR-3157 inbox cursor/body mismatch and the later
  canonical-block retrieval incident, alongside qualified local and public-Signet success.
  It separated those mechanisms from the hypothetical empty-batch attack.

These serve the intended goal of connected company understanding. Calling all extra work waste
would be incorrect. Conversely, finding useful evidence does not prove that every expansion
was necessary or justify an incomplete and more expensive workflow. There is no independent
semantic-value adjudication or matched finding-for-finding cost result in this pair.

## Where the extra time went

| Timing interval | Continuous | Split |
| --- | ---: | ---: |
| Search host intervals | 183.9 seconds | 551.7 seconds |
| History-read host intervals | 22.0 seconds | 208.0 seconds |
| All research host intervals, union | 570.2 seconds | 1,062.5 seconds |
| CLI tool intervals, including inquiry lookup, approximate union | 575.0 seconds | 1,066.7 seconds |
| Remaining time inside physical CLI calls | 269.1 seconds | 574.7 seconds |
| Time outside physical CLI calls | 55.9 seconds | 234.8 seconds |

The 976.3-second whole-pass increase decomposes approximately into 491.7 seconds more inside
CLI tool intervals, 305.7 seconds more elsewhere inside the CLI calls, and 178.9 seconds more
outside those calls. Remaining CLI time includes inference, generation, transport and startup;
it is not a direct measure of model reasoning or attention. Host timings measure argument
receipt to result emission, not CPU time or individual database-query phases. Final diagnostic
tails must be included: otherwise the control's last 125-second publication is incorrectly
classified as non-tool time. The audit explicitly reconciles those tails.

History breadth contributed concrete cost. Starting a history read from the Strata service
organization observation selects **the entire Strata owner's observed history**, across
dimensions. The M2 candidate then read 59 entries over ten pages, including checkpoint,
Bitcoin-wallet and other topics alongside lifecycle evidence. Four of those entries appear in
its final formal assessment. The others cannot automatically be labeled useless: checking
contrary evidence is legitimate. However, a question about a particular constraint can acquire
a much wider mandatory read scope once the model starts this owner-level operation. The
completion rule is mechanical; the scope offered by the tool is broad.

Candidate conversation transitions took 65.6 and 93.1 seconds between processes, together
158.6 seconds. They consumed the shared provider deadline, leaving the third process only
609.8 seconds. The candidate host prepares each question and, to produce the small earlier-title
catalog, loads and authorizes completed sibling contexts. That authorization rereads saved
source pages and validates State support, Goal context and inquiry visibility. Code establishes
this added work; the receipts do not instrument enough phases to assign a precise fraction of
the two gaps to sibling authorization. The gaps are not themselves model thinking time.

## The resource boundary was enforced but poorly communicated

The server correctly shared 128 tools across all three conversations. The candidate performed
118 research/lookup operations and reached the time limit with tool capacity remaining. It
did not fail because it hit the 128-tool limit or because the system imposed three Search rounds.

The actual prompt instead said Search shared “the session's overall 128-tool resource allowance.”
It supplied neither remaining whole-pass tools nor remaining time or investigation count.
Later frames showed the active topic and earlier-account titles, while losing the earlier
conversation's procedural history. A new model session was asked to optimize its current
investigation without accurate visibility of the work still sharing its resources.

This is an evidenced integration defect and a plausible contributor to poor pacing. It is not
proof that a resource display alone would recover efficiency. The separately preserved prompt57
refinement supplies resource orientation but received provider-free tests only; it was not
qualified by another live run and is not current runtime behavior.

## The exact final failure: content delivery and coverage bookkeeping diverged

The last question selected Bridge E2E Validation Setup in Search operation 85. Search delivered
all three records of that source. The later explicit page returned the **same complete evidence
objects**, including identical handles, content and metadata, with `total_records=3` and
`next_offset=null`. The executable audit verifies their equality and hash.

At that earlier Search boundary, the system did not emit an authoritative complete-source
receipt. `incomplete_learning_reads` treats each explicit Search `source_reads` locator as
pending until it appears in `source_read_pages`. Receiving the complete document through Search
therefore did not satisfy the check. The model saved its account, then attempted submission:

| Event, UTC | Result |
| --- | --- |
| 00:16:28–00:17:00, operation 111 | Full explanation saved; publication schema delivered. |
| 00:17:23.53, operation 112 | About 10.4 seconds remain. Submission returns `context_reads_incomplete`, requesting source offset 0. |
| 00:17:26.33–00:17:27.96, operation 113 | Same three records delivered again; source read completes. About 6.0 seconds remain. |
| Approximately 00:17:33.94 | Shared provider deadline expires before a fresh explanation and acknowledged resubmission. |

Saving a newly completed source page invalidates the explanation marker, even though this page's
evidence was already delivered in the same conversation. The final durable context has complete
source pages but no current explanation marker. Accepted wallet/M2 results survive; the third
working account survives without final acknowledgment.

**Correction to the earlier report:** the source scope was pending at submission, but the last
page did finish before timeout. The final unfinished work was explanation refresh and publication.
There were 42 successful source-page reads, not 43, plus two unavailable attempts. Original
receipts remain unchanged; these corrected interpretations are derived from the ordered trace.

The host cannot generally infer complete scope from a bounded Search result: other packets omit
records. Removing completeness checks would permit incomplete claims. The integration issue is
that acquisition and coverage use different receipts, even when a complete authorized source
has actually been delivered. A future remedy should convey authoritative membership/completeness
from acquisition, retaining snapshot/access checks, and reuse identical complete delivery.
It should not ask the model to guess completeness or soften the evidence boundary.

This mismatch is not the sole cause of timeout. Submission began with only ten seconds left,
and actual publication operations elsewhere took tens of seconds. Eliminating the duplicate
page alone would not prove the third result could complete within the deadline.

## Corrections were a smaller contributor

Candidate feedback includes two unavailable reads of the same shortened Notion locator, two
failed combined Searches requesting the available inventory and unavailable STR-2087, one
unavailable exact GitHub PR Search, and one non-exact quote. The quote dropped the backticks
from the issued `` `strata-bridge` `` wording; the system returned the exact statement
and the corrected submission succeeded. This was not a fabricated State reference.

All rejected candidate operations together account for 65.0 host seconds, excluding model
decision/generation between them. The three unavailable-source Searches consumed 63.6 seconds:
State search/loading happens before original-source acquisition fails, so an unavailable exact
source can discard substantial completed acquisition work. Repeating a rejected locator/pair
also wasted work. These are real mechanical/feedback opportunities, but they do not explain
the majority of the extra research volume or latency. The final coverage response consumed no
semantic correction allowance.

## What this changes in the diagnosis

The earlier v42 breadth experiment had the same broader lesson: reducing administrative work
did not reduce overall work; larger/new research packets and additional Searches overwhelmed
the local saving. Its topics were not all matched, making attribution weaker. This later pair
fixes topics, yet still changes research trajectories. The older selective-synthesis incident
also cautions against declaring context overload a causal explanation or context exclusion a
demonstrated remedy without an intervention that actually improves the intended understanding.

The evidence supports four distinct statements:

1. **Measured spending mechanism:** more research, wider acquisition and lost cross-frame reuse
   introduced substantially more material and backend work. This is the largest directly measured change.
2. **Implementation defects:** inaccurate shared-resource orientation and a mismatch between
   complete Search delivery and completion receipts added avoidable friction.
3. **Semantic behavior:** the model pursued useful additional leads, plus some repeated failed
   requests. Why it chose the broader path is not isolated by one pair.
4. **Optimization-method error:** transcript size was treated as the leading solution before
   measuring its effect on acquisition, research value, coordination and full completion cost.

The simplest next direction is to remove demonstrated mechanical repetition before another
architecture change: make complete delivery and coverage share an authoritative receipt,
make resource orientation truthful, and avoid authorizing entire sibling accounts merely to
list their titles if that path is ever reconsidered. Preserve the model's choice of useful
connections and depth. Prove delivery/coverage/correction/publication through the actual native
boundary, then use a separately authorized matched-topic live gate to measure semantic value,
all fresh/cached/output usage and completion. Do not cut depth or add rigid semantic stopping
rules to make the numbers look cheaper.

## Requirement, paths, proof and remaining gaps

| Requirement | Affected paths inspected | Proof in this audit / remaining gap |
| --- | --- | --- |
| Account for whole-workflow spending | Frozen CLI/MCP requests, usage ledger, Search/read receipts, process diagnostics | All counts/reply bytes reconcile; 19 input hashes exact. Third-session usage and billing remain unavailable. |
| Explain increased acquisition | `_execute_search`, `LearningMaterialDelivery`, complete-history selection | Ordinal widening and 1,826 unique frame index definitions; 59-entry Strata scope. Causal behavioral attribution and independent value judgment remain unproved. |
| Explain conversation overhead and resource limits | Frozen native driver, sibling catalog/read authorization, MCP shared allowance | 158.6 seconds between calls; actual inaccurate prompt; budget remains closed. Fine-grained preparation timings and a live remedy remain unproved. |
| Explain final completion failure | Search delivery, `incomplete_learning_reads`, `save_read_context`, native submission and saved journal | Same three full records verified; exact pending/read/stale-marker/deadline sequence. Successful integrated coverage-receipt remedy is not implemented or tested here. |
| Preserve authority and human pauses | Original source freezes/receipts and current v45 position | No runtime, schema, migration, configuration, database or worker change; zero model calls. No original Alpen run resumed. |

Added: this report, a read-only audit script and derived receipt. Modified: current/journey,
one reusable diagnostic lesson and the earlier report's derived interpretation. Removed: nothing.
Preserved: all failed/completed model receipts, source freezes, archives, the failed database and
current v45 runtime. Decisions receive no new entry because no behavior or architecture is
adopted; TODO receives no status change because no deferral/completion agreement is made.
The four-call ledger remains closed with zero additional calls. Broader optimization, semantic
reliability and production operation remain unproved.
