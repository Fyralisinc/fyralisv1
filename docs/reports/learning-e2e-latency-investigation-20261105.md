# Learning end-to-end latency investigation — 2026-11-05

## Conclusion

The primary mechanism is **many serial model/tool interactions, each doing small semantic work
against a large accumulated provenance graph**. The provider/CLI interaction leg is the largest
observed interval. On the host, repeated full-input validation—not JSON page projection—is the
largest demonstrated cost. Late contract correction and deadline continuation multiply both.
History growth is real, but it was overstated as the explanation for the entire delay.

This is an investigation, not an implementation or a performance qualification. Learning remains
held, no model ran, no company copy was made, no canonical record/settings/budget changed, and
neither source candidate nor a controller was promoted. Only consolidated branch documentation
and diagnostic artifacts are added. Original/pilot authority, every ledger and 1255+ pause remain.

## Complete observed wall-time partition

Evidence covers **all 33 successful contacts of 032 and 7 successful contacts of 033**, plus 033's separate
capacity rejection. The 40 successful cycles total 147.47 minutes. Seven complete new 64-transition
frontiers each settle four selected questions, using 4–6 serial contacts and 14.83–23.15 minutes
(mean 18.17 minutes). The 2368 recovery is excluded from full-frontier comparisons.

| Measured interval per successful contact | Mean | Share |
| --- | ---: | ---: |
| Worker/controller/preparation/finalization outside CLI |31.38 s|14.2%|
| Union of observed MCP round trips and native callbacks |49.60 s|22.4%|
| Inside CLI, outside those observed tool intervals |140.23 s|63.4%|
| Complete native/controller cycle |221.21 s|100%|

These intervals reconcile exactly in the analysis; no nested callback is added twice. The older
logical callback timer alone averaged 36.63 s. Client-side MCP observations expose another 12.97 s
of tool-associated work. Their timestamps are sampled by `communicate(timeout <= 1.0)`; some fast
calls start and finish within the same polling tick. Thus the tool/remainder split is an
**observation-time estimate**, not exact server CPU or pure-model accounting. The outer wall
and process durations are separately recorded. A full controller cycle can exceed 240 seconds
because it includes work outside the bounded provider contact; that is not a reset of its limit.710 tool starts/completions pair without omissions.

The 140 s bucket includes model reasoning/generation, provider scheduling/transport and local CLI
activity. Saved receipts cannot split those reliably. It is incorrect to call it all model
inference, all token prefill or all network wait. No new live call was made to guess that split.

## 1. Serial interaction is the largest observed leg

Contacts average 17.75 MCP calls. The recorded interval preceding a tool averages 7.78 s, median 5.02 s,
p90 15.04 s. These gaps account for most of the large CLI remainder, rather than a long terminal
shutdown: startup-to-turn averages 3.20 s; last-tool-to-terminal 1.99 s and terminal cleanup 0.31 s.
Neither terminal completion nor polling deliberately waits out the 240 s deadline.

Across this sample there are 206 question-preparation/page calls, 106 Inquiry lookups (68 continuations),
112 material reads, 59 capability reads, 53 State searches, 24 capability publications and 44 submissions.
Many individual data reads are fast, yet still incur a serial model/tool exchange.70 of 112 material
reads already request the maximum six selected entries. Simply telling the model to batch more
would not remove that existing native limit. Inquiry page sizing is also host-owned in this path.

Standalone code deliberately settles only the first unfinished question per contact. Every later
question/continuation starts a new CLI/MCP/material-delivery session. This preserves bounded
settlement but restarts preparation/delivery and loses conversation-local delivery reuse.
Four questions therefore produce several multi-minute contacts. No evidence establishes that
all four questions, all Search steps or all rereads could safely be omitted.

**Owner:** `CodexCliProvider.run_learning_pass_with_tools`, `LearningMaterialDelivery`, native
question/checkpoint orchestration. Changing model effort, limits, question coverage or concurrency
would change a preserved policy and is not authorized by these measurements.

## 2. Full-provenance validation is the principal demonstrated host cost

Two different completed contexts were authorized through the actual frozen 27 implementation on
existing pilot OID 608569204, under its original principal/snapshot. Each connection was READ ONLY;
providers, subprocesses and outbound calls were forbidden. Five native probes and four separate
read-only `EXPLAIN ANALYZE` plans completed with zero write attempts.

| Exact native operation | after 2624 Q 4 | after 2880 Q 2 |
| --- | ---: | ---: |
| Distinct historical question contexts |97|96|
| Context visits / dependency edges |178/374|172/362|
| Maximum nested depth |9|10|
| Cold authorization |12.04 s|12.10 s|
| Warm fresh authorization |6.12 s|5.85 s|
| Warm SQL statements / connections |364/150|362/148|
| Warm SQL execute time |4.49 s|4.63 s|
| Warm connection establishment |0.30 s|0.35 s|

Cold and warm differ in immutable receipt preparation. **Warm still performs fresh authority
checks.** CPU, SQL and inclusive profiler stacks overlap; these are not additive phase totals.
A profiled latest-context repetition took 7.01 s and is labeled separately from unprofiled timings.
These are two retained shapes, not a universal workload benchmark.

The concrete chain is question → capability views → their saved publication input → historical
questions/source/State/identity/Inquiry dependencies → fresh full union. Every material-page
continuation invokes that chain again. Catalog, publication and result settlement have their own
fresh boundaries. Current contracts intentionally include uncited/unread required inputs; narrowing
to citations alone would weaken authority. The expensive reconstruction and repeated work should
be distinguished from the necessity of fresh permission checks.

Resuming an issued question also authorizes its context in `run_pass_with_tools`, then again when
`_prepare_native_question` builds the contact's preview. This is statically confirmed; saved live
receipts do not separately time those two calls. Later page deliveries reauthorize again. The
old committed benchmark's 10–13 s pre-provider interval is consistent with material preparation being
substantial, but is a different workload and is not added to these live timings.

### Exact database work inside that chain

- 47 source locators are resolved per fresh context check. The source-candidate query family costs
 0.93–1.15 s aggregate in the two warm probes. A sampled exact lookup scans 28, 935 Evidence rows to
 return one, filtering 28, 934; it also scans 1, 609 document-revision rows. The plan reports 5, 524 shared
 Evidence buffer hits and no physical shared reads for that scan. This is repeated logical work,
 not evidence that the disk or connection establishment alone dominates. Only sampled parameters
 were explained; total scan-row multiplication across all 47 queries is not claimed as measured.
- A fresh capability-stamp query reserializes and hashes wide publication request/context/record/
 conversation-prefix JSON. It costs 0.68–0.74 s in warm execution; independent plans take 0.695–0.714 s,
 returning 64 publication receipts for 91/94 wanted references. Wide receipt fetches add 0.44–0.51 s.
 The existing 64-entry memo preserves immutable preparation; it still fingerprints actual bodies
 and checks current authority. Increasing cache size alone is not a demonstrated solution.
- Identity-family queries cost~0.45 s, binding-history reconstruction~0.32–0.36 s, and evidence
 visibility/source-scope work adds further fractions. There is no single multi-second point lookup
 explaining everything; many required operations compound and repeat at each boundary.

Pure material projection was~0.007 s in the prior matching-context probe. Optimizing JSON layout
or adding a connection pool would target smaller portions of this measured authorization path.

## 3. Deadline continuation and late correction amplify the expense

Native completion timestamps were joined to the unique saved process intervals.40 successful
contacts durably settle 32 questions:27 investigations, 3 no-candidate outcomes and 2 terminal admission
rejections. **A terminal admission rejection is not an admitted State finding.** Eight contacts
settle no question; they consume 32.54 minutes in total. Some preserve useful Search/explanation
progress, so that total is not labeled entirely wasted or entirely removable.

Five final submission attempts arrive with zero work time remaining and checkpoint instead of
settling. Three of those follow `capability_review` eligibility mistakes reported with only
14.5, 13.6 and 8.4 seconds of work remaining. The saved sample contains five capability-review reference
errors, one nested review/read-coverage error, one owner-reference correction, and two terminal
admission rejections. One owner-reference correction is followed by a frozen-content repair
rejection. These are separate from the external capacity failure.

The elapsed cost is not merely rejecting an invalid field: correction takes another model/tool
exchange, then a missed deadline requires another contact with fresh preparation and authority.
The shared effect of late mistakes and host work is supported by the sequence. Exactly how many
contacts a repaired interface would avoid is an unexecuted counterfactual.

For one terminal State admission rejection, the saved transition pins observed cutoff 10393 while
15 of its 27 involved Objects have 90 later observed rows (10394–10504). The final freshness guard
correctly refuses stale State publication. This is a concrete freshness incompatibility, not a slow query. Exposing known write eligibility
earlier is a repair candidate; exact pre-call timing and avoided work are not qualified. The
frozen job must not be silently rebased and the final gate must remain. No such change is implemented here.

## 4. History overhead is real, but smaller than the whole delay

The original private controller still performs `_scoped_job`, public `inspect_job`, and a full
pretty-JSON inspection write before every contact. The source repair changes native hot worker
reads, while preserving public inspection's history contract; it does not update this controller.

Exact frozen 27 read-only measurements of the current held job:

| Operation | Wall |
| --- | ---: |
| Scoped job fetch including 128 history records |1.72 s|
| Public native inspection including that history |1.73 s|
| Offline projection of the retained 156.7 MB inspection, qualified Python 3.12.13 |0.75 s|
| Pure SELECT construction of history plus one result |0.46 s|

The two reads plus projection are several seconds, not the entire 31.38 s outside CLI. Native
ordinary history appends also amplify future storage. The held history occupies~79.3 MB of stored
value; a constructed next JSONB value is~156.5 MB. **Actual UPDATE/TOAST compression/WAL/durable
write time was not measured.** The SELECT is not a write benchmark. `pg_stat_statements` is absent;
no extension, logging setting or live instrumentation was installed.

An initial offline projection used system Python 3.14; it was preserved and replaced by the
qualified 3.12 measurement. An initial diagnostic worker omitted its exact execution profile;
that extra diagnostic mismatch was preserved and excluded. The final inspector is constructed
with the original stored profile and reports only the original unfinished-provider blocker.
No running driver, profile, status or cursor was changed.

## Why the two patches did not establish a full speedup

1. The worker patch removes accidental history growth and unnecessary worker history reads. Its
 biggest behavior is ordinary multi-contact continuation, while the full committed benchmark
 replays older after 1280 manual failure recovery with~28 MBhistory and deliberate operator reads.
2. The source patch batches transaction/snapshot/current-membership checks **inside** one fresh
 authorization. It does not eliminate per-page full-graph validation, 47 source-resolution queries,
 receipt-body fingerprinting, cold reconstruction or model/tool round trips.
3. The fixed saved benchmark remains 41.426/40.557/39.778 s on old/candidate/old. Its 397 fewerSQL
 statements are mostly removed surrounding work; total SQL execution barely changes. Publication
 and save remain substantial. These results cannot establish a consistent speedup or be
 substituted for an actual current ordinary-continuation comparison.

The previous diagnosis correctly found waste but did not rank its contribution to the complete
critical path. The benchmark mismatch and missing full tool spans made that mistake easier.

## Ownership and the next repair boundary — proposals only

| Priority | Existing owner/path | Target and required proof |
| --- | --- | --- |
|1|Provider/native material interface: `codex_cli.py`, `codex_search_mcp.py`, `learning_material.py`|Reduce redundant serial delivery/restore/lookup turns while retaining exact coverage and explicit handles. Measure actual current question continuation, including provider/CLI gaps; do not simply enlarge limits or skip work.|
|2|Native input authorization: `scientific_learning.py`, `capability_store.py`, `retrieval/postgres.py`|Make repeated validation operate on the exact required dependency union without repeated reconstruction/full scans. Preserve actual-body mutation detection, current withdrawal, principal/snapshot/purpose separation and atomic publication; do not reuse permissions across waits.|
|3|Submission/State admission: `learning_wire.py`, `capabilities.py`, `object_states.py`|Expose exact review/owner/write eligibility early and prove mistaken request → actionable correction → completion before the same deadline. Keep final authority/freshness rejection.|
|4|Private drain controller plus `learning_worker.py`|Use bounded control reads on routine inspection, retain full forensic history on explicit access. Prove real ordinary continuation and settled usage without altering old ledgers.|

Priorities 1 and 2 form the main critical path; priority 3 can remove entire additional contacts.
History cleanup alone is not a credible explanation or solution for multi-minute contacts.
These recommendations authorize no implementation, inference, new copy, policy change or resume.
No repaired latency number is predicted as fact.

## Proof coverage and limits

`artifacts/learning-e 2 e-latency-investigation-20261105/diagnosis.json` pins source, controller,
original events/progress and all derived receipts. `analyze_saved.py` reconciles the wall partition;
`join_outcomes.py` checks actual native settlement; `profile_native_reads.py` measures source-bound
read-only native graphs and preserves private plans; `profile_control.py` measures existing read
paths; `inspect_saved_overhead.py` records projection and correction evidence.

Original grant 033 remains at 8 physical/7 reported/1 unknown/0 inflight at ACK 2880. Its capacity failure is an
external availability/accounting stop, not another measured slow research contact; no retry,
model switch, native checkpoint or grant was applied. The historical full-flow proof remains open.
No latency is claimed for unexecuted fresh 111 Learning or Goal/Ask stages. No frontend/browser,
reviewer, Work, cloud or connector operation occurred.

Remaining measurement gaps: exact inference versus provider/network/CLI split; complete live SQL,
commit, WAL and lock attribution outside CLI; safe semantic necessity of every question/reread;
and a source-bound paired full current ordinary-continuation benchmark. Saved client spans are
poll-quantized, not exact CPU timings. The existing failed performance gate is neither rerun to
obtain green nor weakened. No application tests were run for this read-only analysis; diagnostic
partition, tool matching, original source gate and preservation checks are executable.
