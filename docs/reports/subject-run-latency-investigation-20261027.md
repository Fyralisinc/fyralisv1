# Why the latest Alpen batch took 13 minutes

Read-only diagnosis started2026-10-27, closed2026-10-28. Actual runtime: the713-file
`assimilation-subject-discovery-20261027-01` candidate; actual batch
`f6ae3cee7b730d4150fcdc6e7c420435`. No model/company calls, writer replay, database copy,
runtime change, budget change or run resumption was performed for this investigation.

The largest problem is repeated broad context work. A concrete ordering mismatch defeats the
existing incremental path during historical source reads. Reviewer acquisition also changes the
author's context digest and forces another canonical writer preview. Real identity creation and
new lookup roots enter cold preparation too. The restored preparation/lexical optimizations remain
present: this is not evidence of another wholesale loss of those implementations in a merge.

## Exact observed timeline

Saved CLI events and database batch timestamps partition the801.294s without double-counting tools
inside model contacts. Values below are rounded only for display.

| Disjoint boundary | Seconds |
| --- | ---: |
| Before first author process |58.669|
| Author's Search tools |56.414|
| Author's Object lookups |67.289|
| Author's section/Goal/original reads |10.155|
| Native stage |87.679|
| Author contact outside tool windows |221.721|
| Between author and reviewer processes |4.293|
| Reviewer's tools, principally three original-read batches |73.467|
| Reviewer contact outside tool windows |102.017|
| After reviewer process, through acknowledged publication |119.589|

Total tool-window union is295.004s. Host time outside both contacts is182.552s. Thus477.556s
(7m58s) is observed host/tool-boundary time;323.738s remains inside contacts outside tool windows.
That remainder includes inference, transport and scheduling, not pure model thinking. CLI tool
boundaries also include small transport/scheduling overhead. They are not CPU profiles.

There were two physical contacts, one settled State submission, no amendments and zero repair
calls. Repair loops cannot explain this run. Copy preparation, final audit, replay and retirement
are outside the801s batch measurement. See
`artifacts/subject-run-latency-20261027/timeline.json` and its executable derivation.

## 1. Confirmed defect: ordinary historical reads break the append-only contract

The producer and consumer disagree about ordering:

1. `_BatchSession.request` rehydrates the complete acquired-original set and merges those rows
   into the bootstrap context (`app/shared_identity_batch.py`, around3100–3140).
2. `PostgresRetrieval.hydrate_evidence` sorts that set by original Evidence sequence, then ID
   (`retrieval/postgres.py`, around1484–1530). Reading an older original can insert it before a
   previously read original. Hydrated Object/source ordering can similarly change.
3. `SemanticLoop.advance_identity_context` accepts additions only if the old visible Evidence,
   resolved Objects and sources remain exact tuple prefixes (`semantic_loop/runtime.py:819`).
   Otherwise the session calls full `prepare_identity_context`.

This is an ordinary workflow, not changed company knowledge or withdrawn authority. The latest
run started review with newly recovered Notion sections at sequences28711/28713. Reviewer reads
then acquired older sources. Saved source custody establishes that **all three successful reviewer
read batches break the acquired-original prefix**. The minimum pre-review membership is inferred
from final acquisition minus reviewer requests; any additional already-read reviewer source does
not restore the historical prefix. Incoming trigger sources do not duplicate these acquired rows.

A server-read-only discriminator on existing paused Alpen data uses the actual frozen runtime
and two real originals from those reviewer reads:

| Same native read path | Seconds | Full preparation? |
| --- | ---: | --- |
| Cold saved context |20.950|Yes|
| Exact unchanged context |0.448|No|
| Authorize/hydrate the Jira original alone |0.017|No|
| Acquire that first original |2.126|No; incremental succeeds|
| Add the older Slack original |19.161|Yes|
| Repeat unchanged membership |0.560|No|

At the slow addition, the only context field that differs is `visible_evidence`. Every old row is
exactly unchanged; governing request fields match; Object/source prefixes match. Only the Evidence
prefix fails. The trace records the resulting full preparation. That preparation contains16.045s
of initial State work, including10.562s of batched lexical discovery/packing. This proves the
specific unnecessary-reconstruction mechanism rather than blaming source-body fetch speed.

The reproduction is on the existing earlier saved scope, not the retired live target. It does
not assign19.161s precisely to each24s live read, or establish that every added original rebuilds:
the compatible first addition explicitly does not. Receipts:
`actual-read-order.json`, `review-read-cost-census-v4.json`, and private SQL/span custody under
`~/.local/share/fyralis/investigations/subject-run-latency-20261027/review-reads-v4/`.

## 2. Confirmed multiplier: reviewer reading triggers another writer preview

The original-read/canonical-citation repair changed `_BatchSession.read_evidence_contents` from
text hydration to hydration plus `_acquire_read_evidence`. That repair correctly made a read
original usable by canonical Goal citation. It also wired the same acquisition into independent
read-only review. This is the exact functional difference from the earlier28.9s-stage candidate;
the core preparation/lexical/stage algorithms otherwise survive.

In this run the reviewer acquires15 distinct originals. **None occurs in the proposed writes'
Evidence basis.** Its review is complete with no gaps; the proposed writes remain unchanged.
Nevertheless the broader review-input digest changes, and saved recovery records
`core_participation_review.source_context_changed=true`.

The coordinator explicitly responds to that flag by invoking `_preview_atomic_native` again,
then `_admit_atomic_native` for final publication. The preview rehearses the actual writers and
rolls back. Thus a source read used to judge existing Goals can add another complete write rehearsal
to an unchanged proposal. The119.589s after review covers this branch, final admission and receipts.
No native subphase timer exists in that saved run to divide those119.589s exactly.

The fix must preserve read→citation membership and fresh authorization. Reverting to a text-only
reader would restore the earlier citation bug. The unnecessary coupling is between reviewer source
availability, full author State selection and write-preview invalidation—not source permission.
See `review-publication-coupling.json` and the earlier
[citation repair](goal-read-citation-repair-20261027.md).

## 3. Real identity/scope changes still repeat expensive cold work

The actual proposal creates the previously unknown VPN organization Obscura. Native admission
reuses a prior preparation only for empty identity decisions and an exactly equal post-identity
request. A genuine creation takes fresh preparation. Writer preview then rolls back; only the
pre-preview read preparation survives, correctly avoiding reuse of tentative State across rollback.
Another preview/final admission therefore performs identity and context work again.

The Object lookups also add exact-name State selections/roots. The current incremental core treats
those changed governing fields as incompatible and refreshes broadly. Its67.289s live boundary is
measured; exact allocations between identity lookup, added-root preparation and projection are not
logged. The stage's87.679s likewise includes more than source fetching and is not fully profiled.

A separate same-saved-context read census confirms that the earlier optimizations still function:
cold22.576s, unchanged0.694s, standalone fresh native preparation20.437s. Current standalone
preparation makes621 SQL executions; its largest lexical statement takes7.870s, and139 repeated
identity-family reads sum2.919s. The unchanged path makes17 SQL executions. Its canonical stamp
takes about0.5s; stamp scanning is not the dominant measured explanation. History hydration in
this sample is also much smaller than lexical preparation, not the main cause.

AST comparisons against the earlier native-stage repair confirm unchanged implementations of
ordinary preparation, native preparation, preview, incremental advancement, initial State loading,
history selection, batched lexical packing and outer stage settlement. Native admission differs
only in public import paths. Source-read acquisition is the material new change identified above.
See `retained-core.json` and `deadline-read-only-cost-census.json`.

## What the earlier under45-second result actually proved

The original V47 receipt is present and was reread, not inferred from memory. It records41.577s
of tool-window union, one physical model call and zero repairs. Another35.944s occurred outside
the provider, giving77.521s of distinct measured host/tool work. Publication itself was3.999s;
prepared final context adoption was0.0089s.

So the earlier speedup was real. It demonstrated fast incremental operations, not a universal
under45s entire non-model workflow. That distinction does not explain away today's477.556s.
V47 used17 triggers, embeddings with a shared corpus, no current native writer-stage tool and no
separate participation reviewer. Current intake uses30 triggers, lexical fallback, larger learned
State, exact-name reads and transactional preview plus independent review. These are different
operators/trajectories. The earlier October23 loss of optimizations was real but subsequently
repaired; the latest diagnosis must not recycle it as if the current core were still absent.

Original historical receipt:
`/Users/rachinkalakheti/fyralis-company-trial-alpen/incremental-context-live-qualification-20261001-47/timing-breakdown.json`.
Its hash and numbers are pinned in `audit-qualified.json`. Earlier chronology is in the
[recurrence investigation](latency-recurrence-investigation-20261026.md).

## Why the earlier audits and gates missed this combination

- The complete native work-count fixture covers no identity change, matching and widening to an
  existing Object. Its reviewer submits immediately. It does not combine actual Object creation,
  several historical original reads and the resulting post-review preview.
- The later citation flow proves those reads can publish and survive recovery, but has no
  complete-operation preparation bound or accumulated-data latency gate for that new interaction.
- Incremental checks prove monotonic additions and intentionally rebuild when a producer reorders
  existing members. They do not make the ordinary historical-read producer preserve an additive
  recipe. The slow fallback is therefore compatible with those passing assertions.
- Per-admission work bounds allow several separate cold admissions. They do not enforce the cost
  of the entire proposal→review reads→preview→publication trajectory. The28.918s captured-stage
  proof used an already corrected saved proposal and scripted review, not this fresh trajectory.
- Saved logs expose tool boundaries but omit the former preparation/admission subphase timing
  hooks. This obscures repeated work; it does not itself cause the computation.

The engineering mistake was qualifying locally correct repairs without carrying their cumulative
work requirement through new callers. The reader repair reused the correct citation machinery,
but its reviewer and ordering interactions were not performance-qualified.

## Smallest repair direction, not implemented here

1. Make ordinary acquired-source additions remain additive through the existing read ledger,
   request producer, prepared handoff and restart. Preserve deterministic delivery and exact fresh
   result parity. Either preserve acquisition order durably or explicitly handle harmless reorder
   with unchanged-member checks; do not simply delete the current invalidation guard.
2. Keep reviewer-only source reading from unnecessarily rebuilding author State or invalidating an
   unchanged write plan. Retain source authority, exact original custody, canonical citation when
   subsequently needed, correction handoff and genuine new-State review. Bind reuse to the actual
   write dependencies, not only a broad packet digest.
3. Carry existing prepared work across real identity/scope changes at the smallest safe affected
   boundary. Recheck current authority and preserve rollback. Do not reuse tentative post-identity
   State after rollback, skip writers or increase deadlines as a substitute for removing repetition.
4. Protect this exact combined trajectory: new Object, newer section followed by older originals,
   repeated read, review without corrections, final publication and cold replay. Count total cold
   builds across all layers and preserve all knowledge/support. Add complete-operation phase
   timings, then compare the same current-data interaction before/after with providers disabled.

These changes need new implementation and successful publication/replay proof. No new global cache,
service, schema, knowledge deletion, model downgrade or weaker authorization is justified here.
The initial58.669s and exact writer shares remain incompletely attributed; no sub45s full-operation
or production performance claim follows from this investigation.

## Executed proof, failures and preservation

`audit.py` passes source/order/cost-branch custody assertions in `audit-qualified.json`; the earlier diagnostic receipt remains preserved. Every authored response field is unchanged between staging and saved final proposal; only24 explicit null/false defaults are added, as checked in `write-projection-parity.json`. Bounded probes use the frozen actual
runtime, server-enforced read-only connections, provider rejection and disabled recovery writes.
The first attempted reconstruction correctly rejects a snapshot from the retired newer copy; a
second probe stops because its newly imported Notion original is absent in the older scope. Those
diagnostic failures remain saved and are not application defects. Subsequent probes use real
originals available in the existing saved scope; no copied or frozen data was edited to make them fit.

Final comparisons against preceding recorded closeout retain the original22-table scope plus
review holds and both paused25-table scopes. All8,755 protected runtime/oracle/control/receipt files
match. No budget, pause, company data or frozen runtime changed. No database was created or retired
by this investigation. The preceding completed proof copies remain retired.

Only diagnostic artifacts, this report/plan and meaningful Current/Journey/Learning records are
added. Product code, tests, gates, configuration, schemas and migrations are unchanged. Decisions
and TODO remain unchanged because no implementation/policy choice or postponement was agreed.
