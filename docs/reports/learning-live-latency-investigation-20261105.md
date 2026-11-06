# Learning live latency investigation — 2026-11-05

## Requirement and scope

Learning should investigate meaningful changes without repeatedly processing its entire accumulated
control history or provenance graph. Fresh authorization, original snapshots, budgets, known
publication effects and native recovery must remain intact.

This is a read-only investigation of running grant032 on frozen consolidated runtime27 and retained
Alpen pilot OID608569204. No production code, running controller, settings, allowances, native
records or pause was changed. Later Alpen1255+ remains paused. No reviewer or new model call was
launched for the investigation. Diagnostic queries and native/SDK replay were provider-forbidden.

## Measured complete path

Existing receipts supplied 21 completed contacts. One contact averaged 209.18 seconds: 25.53
outside the CLI window, 31.50 in explicitly timed callbacks, and 152.15 unassigned inside the CLI
window. The first two intervals identify 57.03 seconds of host-side elapsed work, not CPU time.
The remainder includes **unmeasured host processing**, model work and transport/scheduling. It
cannot honestly be labeled model time.

| Complete new frontier | Serial contacts | Full wall time | Identified host interval |
| --- | ---: | ---: | ---: |
| 2432 → 2496 | 5 | 18.07 min | 295.28 s |
| 2496 → 2560 | 5 | 16.22 min | 264.25 s |
| 2560 → 2624 | 6 | 22.28 min | 373.59 s |

The earlier 2368 → 2432 interval was a partial recovery and is excluded from this comparison.
These frontiers selected four questions; continuation added contacts. Four is a maximum, not a
mandatory quota. Five contacts lacked an accepted submission within that contact; this does not
prove they did no useful research. No claim that these questions were semantically redundant was
tested.

## Confirmed bottlenecks and their owners

### 1. Normal continuation repeatedly copies and loads an expanding recovery history

`src/fyralis/app/learning_worker.py:123` routes ordinary `question_yield` and `time_budget`
checkpoints into `_resume_failed_locked`. That method appends the **entire current result** to
`recovery_history`, even for healthy continuation. `_scoped_job` at line167 and `_claim` at line298
use `SELECT *`; inspection and resumption call these repeatedly. The private controller adds its
own inspections, so not all outer overhead belongs to the production worker.

The retained job's decoded recovery history was **124,982,693 bytes across 115 entries**. A
controlled same-repeatable-read ABA comparison preserved identical principal predicates and the
same row version:

| Authorized diagnostic read | Fetch and decode |
| --- | ---: |
| All fields, first read | 1.271 s |
| Identical fields except recovery history | 0.032 s |
| All fields, control read | 1.128 s |

This isolates a real recurring read cost. It does not measure history-update cost or establish a
whole-operation speedup. Appending increasingly complete prefixes also amplifies storage growth;
the full asymptotic cost has not been benchmarked.

### 2. Each material page reauthorizes the complete dependency graph

`codex_search_mcp.py:1378` resolves a page choice and invokes `_material_authorize` before returning
the page. `codex_cli.py:4668` binds that request to the issued context, then calls the native full
view authorizer. `scientific_learning.py:3430` and `:3487` traverse source, State and capability
dependencies; `retrieval/postgres.py:1701` rechecks retained source-page membership/access.

For one exact retained completed question, a warm fresh authorization traversed **97 distinct
contexts, 178 visits, 364 SQL statements and 150 connections** in 6.59 seconds. SQL consumed
4.94 seconds; connection establishment consumed 0.30 seconds. Connection pooling alone would
therefore address a small part of this sample.

Actual SDK pagination of its 232,860-character projected view took **19.10 seconds** for three
pages. Their authorizations took 6.01 + 5.35 + 6.52 = **17.88 seconds**. Pure view projection took
0.006 seconds. Authorization was fresh on every page, as required today; the expensive part was
reconstructing and checking the entire dependency closure each time. This work is not fully
covered by the logical callback timers above. Do not add this replay timing to those live totals
as though it were a matched live measurement.

### 3. Serial research contacts multiply both costs

`codex_cli.py:5530` explicitly limits standalone contacts to the first unfinished question.
`codex_transport.py:144` starts ephemeral CLI execution. `LearningMaterialDelivery` and its
indexes are created per contact; restore clears indexes (`learning_material.py:660`). Thus
conversation-scoped reuse does not span these separate question contacts.

Four selected questions plus unfinished-question continuation produced five or six serial
contacts averaging roughly 3.5 minutes. Every contact pays preparation, delivery and control
handoff again. The repaired terminal handoff helps settlement; it does not make the scientific
work or these repeated host operations cheap.

The live sample averaged 1.26 million accumulated input tokens/contact, but **94.45% were reported
cached**. That count alone cannot establish input prefill as the dominant latency cause. The
sample also averaged 0.71 MB of MCP response bodies/contact. Repeated restores and missing
callback timing are evidenced; the necessity of every restore is unproved.

## Smallest proposed repair order — not implemented

1. Use the existing native checkpoint for healthy continuation without appending another complete
   result to failure history. Fetch only control fields on the hot path; load failure history on
   explicit inspection. Preserve all existing history, genuine failures, admission and worker
   locks. This targets the first confirmed expanding cost without a new framework.
2. Reuse immutable dependency structure, and batch fresh scoped authorization of the material
   actually delivered. Preserve principal/snapshot binding and withdrawal checks at every required
   delivery/publication/replay boundary. A previous permission decision is not reusable authority.
   Prove any narrower validation remains sufficient for all citations and transitive dependencies.
3. Reduce repeated context delivery across ordinary question continuation using the existing
   journals/material contracts. Then measure whether shared investigation can avoid duplicated
   research. Do not reduce effort, skip history/questions, raise limits or assume parallel
   research is safe merely to improve throughput.

The architectural mismatch is that small semantic progress steps repeatedly transport and
validate large accumulated control/provenance state. Necessary research and avoidable bookkeeping
are interleaved, and current timers do not cover every host boundary.

## Executed proof and remaining gaps

Evidence lives in `artifacts/learning-live-latency-investigation-20261105/`:
`observations.json` and `analyze_receipts.py` reconstruct passive live contact/frontier timings;
`job-history-aba.json` isolates the history fetch/decode cost;
`profile_retained_context.py`, `retained-profile.json`, `authorization.prof` and
`authorization.txt` preserve provider-forbidden native authorization and actual SDK pagination.
Retained profiling reports zero SQL write attempts. No application suite was run for this
documentation-only investigation.

Unproved: exact model/transport/scheduling split; complete live MCP POST host time; necessity of
each selected question/restore; a repaired end-to-end speedup; general workload/production
reliability. Some static producer paths and one retained dependency shape were examined, not
every possible company graph. The running controller remained alone and alive; the final status
check showed native ACK2688, 25 reported calls and zero unknown usage. That is progress, not
completion of the backlog or the Assimilation → Learning → Goal/Ask proof.
