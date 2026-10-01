# Current implementation context

## 2026-10-01 — Alpen batch 160 stopped on Goal Object scope cap

V63 completed batch153 and V64 completed154–158 with exact publication, one
model call per batch and zero repairs. V65 completed batch159 exactly (13/13),
then stopped during the first batch160 call: 11 already issued Object handles
exceeded an obsolete eight-Object Goal lookup cap. All 16 batch160 routes
remain pending. The cap was removed from contract and model-facing schema;
focused tests cover the full wire/MCP/host path. The full provider-free
gate passed 592 tests plus static checks. The run remains stopped pending
an isolated unchanged-data retry. See the [investigation](../reports/alpen-batch160-goal-object-cap-20261001.md).

## 2026-10-01 — V62 frozen-resource failure; live qualification stopped

The batch-153 canary stopped after 25.3 seconds before a semantic call: the new
freezer omitted package data. All 12 routes remain pending. The inventory now
includes resource files and the copied runtime must load its signal catalog and
migration manifest in a fresh process before cloning or paid inference. The
worker and monitor remain stopped; the conditional five-batch run was not reached.
The provider-free gate passed 590 tests plus static checks.
Incidents 11–15 were reviewed together: repeated cross-boundary test gaps, not
one shared semantic defect. See the [grouped review](../reports/alpen-repair-incidents-11-15-20261001.md).

## 2026-10-01 — Paused Alpen: cheaper detection and recovery tooling

A repository-owned worker now covers physical embedding retry accounting, exact-input
response replay, immediate exit diagnostics and local notifications. A separate
recovery CLI checks the frozen plan, proof hashes, active processes and clone
space before preparing an isolated continuation; launch remains explicit. The final gate passed 587 tests plus static checks. Tests
use disposable databases and mocked inference. V61 and the monitor remain paused;
no live recovery speedup is claimed. See the [runbook](../runbooks/alpen-recovery.md)
and [audit](../reports/alpen-recovery-cycle-20261001.md).

## 2026-10-01 — V61 batch 153 stopped before model call on State embedding

V61 completed batch 152 in one model call and exact 12/12 routes, then stopped
during batch-153 initial context preparation after four successful embedding
requests and one failed request. No model or repair call ran and 0/12 routes
published. The failed 3,081-token Evidence query succeeded on a direct retry;
the original provider status is unknowable because State preparation masked it.
The transport now supports explicit bounded retries with per-attempt events;
existing callers keep one attempt. Safe provider errors survive State
preparation. The user paused the run and monitor; V61 remains frozen. The
recovery audit also fixed missing configured-company State in the direct-root
selector and moved boundary tests before the required integration gate. No
continuation is launched. See the [recovery audit](../reports/alpen-recovery-cycle-20261001.md) and
[embedding investigation](../reports/alpen-batch153-embedding-transport-20261001.md).

## 2026-10-01 — V60 batch 152 stopped on Goal support JSON decoding

After batch 151's exact 16/16 completion, V60 stopped inside its first
batch-152 model call on `evidence_read_unavailable`, before a proposal, repair,
or route publication. A serialized Goal lookup support handle passed through
`RunHandle.model_validate`, which rejected the JSON string `"evidence"` for a
strict Python enum. The shared reader now decodes that nested handle as JSON.
A new cross-tool test covers lookup then both ordinary and Goal-supported
Evidence reads. The 514-test assimilation gate passed with typing,
architecture, contracts, and scoped lint/format. V60 and earlier artifacts
remain preserved. V61 completed the retry in one call with exact 12/12 route
publication. See the
[investigation](../reports/alpen-batch152-goal-support-json-20261001.md).

## 2026-10-01 — V58 batch 151 stopped on an omitted support-only scope

V58's first call completed in 303.8 seconds after V57's timeout. Final State
admission rejected one Object section as `visible_support_only`; the worker
stopped before a second call and all 16 routes remain pending. Its initial
packet had instead shown that Object as `direct`, because entry routing omitted
all of its State and the reconciliation adapter defaulted an absent context to
direct. A scope-only context now preserves the trusted non-direct write scope
in the first packet. Focused tests and the 511-test assimilation gate pass.
V58 and earlier bundles/databases are preserved. An isolated continuation must
reuse the saved proposal and review only the affected section. See the
[investigation](../reports/alpen-batch151-empty-support-scope-20261001.md).

V59 performed that localized review in one call, but stopped before a second
because the reviewer removed the invalid State row and the patcher forbade
row-count changes. The patcher now allows deletion of selected invalid rows
while keeping siblings fixed, and omits an emptied Object section. V59's saved
review response replays provider-free with exactly that change. The 513-test
assimilation gate, typing, architecture, contracts, and scoped lint/format pass.
V60 replayed the saved review with zero new model calls, completed batch 151 in
22.7 seconds, and published exact 16/16 routes. It advanced to batch 152.
V59 remains preserved with 0/16 routes published.

## 2026-10-01 — V57 batch 151 timeout and five-incident review

V57 completed batch 150 in one call, zero repairs and exact 14/14 publication.
Batch 151 then stopped before a proposal after one call reached the 1800-second
deadline; 0/16 routes published and no repair ran. Thirteen tools finished by
about 290 seconds, followed by roughly 1510 seconds without CLI progress.
Grouped review of incidents 6–10 found two distinct fixed host defects and
three timeouts. Incidents 7 and 10 share a silent provider/CLI interval after
successful tools; incident 8 spent much longer in sequential lookups. No
general host code defect is evidenced by those timeouts, and a further
deadline increase does not address incident 10's silence. V57 and all prior
bundles/databases remain preserved. An unchanged-code, unchanged-data isolated
retry of batch 151 is next, retaining one-call stop-before-repair. See the
[grouped review](../reports/alpen-repair-incidents-6-10-20261001.md).

## 2026-10-01 — V56 batch 150 Goal support read stop

V56 completed batches 146–149 with exact route publication, then stopped inside
its first batch-150 model call on `evidence_read_unavailable`, before repair or
publication. Two requested Evidence handles came from Search cards; a third
had just appeared as a Goal's `basis_evidence`. The native reader and shared
session accepted only Evidence cards despite exposing that Goal support. Both
now allow the original Evidence behind visible Goal definitions, with precise
fresh hydration and access checks; arbitrary handles remain rejected. Focused
provider and PostgreSQL tests pass. The broader assimilation gate passed 511
tests plus typing, architecture and contract checks. V57 cloned the
completed-through-149 database without canonical edits and completed batch
150 in one physical model call, zero repairs and exact 14/14 route publication.
Batch 151 is active. V56 and all earlier bundles/databases remain preserved;
no batch-150 proposal existed to replay. See the [plan](../plans/fyralis-v1-goal-support-evidence-read-20261001.md)
and [investigation](../reports/alpen-batch150-goal-support-read-20261001.md).

## 2026-10-01 — V53 batch 141 Goal text limit stop

V53 completed batches 139 and 140 in one model call each with exact 19/19 and
16/16 route publication. It stopped before repair at batch 141 after one call,
zero repairs and 0/21 routes published. The model followed a Goal catalog through
six successful lookups; the next authorized page crossed the fixed 64,000-
character session cap on distinct Goal text. The earlier batch-132 duplicate
charging fix was working, but this genuine lifetime cap interrupted normal
pagination. The cumulative cap is retired; page, access, snapshot, cursor and
shared tool-call limits remain. The native prompt also no longer states the
retired eight-query limit. The isolated V54 clone completed batch 141 in one
call, zero repairs and exact 21/21 route publication, then advanced to batch
142. Its model made two Goal lookups, so the live call did not cross the old
cap; the over-cap path has provider-free proof. See the
[plan](../plans/fyralis-v1-goal-text-cap-20261001.md) and
[investigation](../reports/alpen-batch141-goal-text-limit-20261001.md).


## 2026-10-01 — V52 batch 138 Goal cardinality stop and five-stop review

V52 completed batch 137 in one call, zero repairs and exact 18/18 publication.
It then stopped at batch 138 after one call, zero repairs and 0/19 publication:
the model requested nine independent, already-issued Goal histories in one
lookup, while the native parser and host limited a batch to eight. Review of
all five continuation repair stops found two Goal cardinality/budget boundaries,
one Search allowance boundary and one speculative-receipt lifecycle issue that
needed a follow-on ordinal correction. The eight-query cap added no authority,
text or page protection. Native Goal batches now accept a nonempty list and
bind every member before one atomic preparation; the existing 64,000-character
Goal text, page, access and 32 shared tool-call limits remain. The staged
protocol retains its separate eight model-round allowance. The 166 focused
provider-free tests and typing, lint, architecture and contract gates pass.
V53 cloned V52 unchanged and completed batch 138 in one call, zero repairs and
exact 19/19 route publication; batch 139 is active. The model used four Goal
queries in this live retry, so nine-query delivery is provider-free proof, not
a live observation. V52 remains preserved. See
[plan](../plans/fyralis-v1-goal-batch-cardinality-20261001.md) and
[investigation](../reports/alpen-five-repair-review-20261001.md).

## 2026-10-01 — V50/V51 batch 137 tentative Goal scope stops

V50 stopped during its first batch-137 model call, before repair and with 0/18
routes published. A Goal lookup had read a tentative Object created inside an
identity preview. A later `resolve_and_read` replaced that plan, but recovery
retained the preview-scoped Goal receipt. Reauthorization found no committed
Object for that scope and rejected `goal_lookup_page_access_changed`. V51 removed
that receipt, but kept later receipts with noncontiguous ordinals; its one call
stopped on `shared Goal lookup receipt order changed`, also with 0/18 routes.
Replacing the plan now keeps the valid prefix and discards the suffix from the
first preview-only receipt. Committed receipts in the prefix still receive normal
reauthorization. Focused provider-free batch, Goal, validator and static gates
pass. V49–V51 receipts remain preserved; V52 completed batch 137 with exact
18/18 publication. See
[investigation](../reports/alpen-batch137-preview-goal-scope-20261001.md).

## 2026-10-01 — V49 batch 137 Search allowance stop

V49 completed batches 132–136 with exact publication, then stopped at batch 137
after one call and 0/18 routes on `search_budget_exhausted`. Two permitted
four-question Searches returned truncated results; the second reported zero
remaining rounds, and the model requested another Search. The native tool now
states the final-round instruction prominently and returns terminal guidance
without another Search or a provider abort. Other rejections still stop. Focused
MCP/process and batch gates passed; isolated live resumption is next. See
[investigation](../reports/alpen-batch137-search-budget-20261001.md).

## 2026-10-01 — V48 batch 132 Goal lookup stop and focused correction

V48 completed batches 127–131 with exact publication, then stopped before repair
at batch 132 on a Goal character-budget rejection. Four mixed owner/Object scopes
returned 128 appearances of only 35 distinct Goals. Four continuations would
cross the 64,000-character cap through duplicate charging, while distinct text
remained below 20,000 characters. Goal lookup now charges each immutable version
once. The native schema and guidance choose owner or objects, avoiding the broad
OR combination; historical mixed-scope receipts still replay. Exact rejection
codes are preserved. Focused provider-free tests passed. V49 then completed
batch 132 in one call, zero repairs and exact 12/12 publication; batch 133 is
active. See [investigation](../reports/alpen-batch132-goal-lookup-20261001.md).

## 2026-10-01 — Incremental tool context passes bounded live Alpen batch

Frozen runtime `a452a2f` completed isolated V47 batch 126 in one `gpt-6-sol`/high
call, zero repairs/rejections and exact 17/17 route publication. Observed tool
windows were 41.577 seconds versus 83.136 seconds in the earlier V46 sample;
runner time was 278.371 versus 369.555 seconds. Document and Goal calls were
individually faster, while Search remained 11.856–16.294 seconds per call.
The model made seven tools rather than V46's twelve, so the total differences
are observations, not a controlled causal speedup. Source/runtime were preserved;
answer contents were not reviewed. Broad Alpen and heartbeat stay paused.
See [live report](../reports/incremental-tool-context-live-20261001.md).

## 2026-10-01 — Incremental native tool context qualified offline

Prepared context now survives Goal reads before or after identity resolution. Checked
append-only Search/document updates retain prior State, support, coverage and catalog
scope; Goal-only updates do not copy vectors or rerank State. Canonical row/access
changes still refresh, and cache delivery waits for transaction/receipt completion.
Saved Alpen progression: identical requests/turns/receipts at all eight steps,
54.497→4.070s preparation and 6,885→584 SQL statements. Separate session Goal calls with
freshness checks measured 0.368–0.640s. These exclude provider and complete tool-sequence
cost; no claim that total tool time is below 20s. Offline gates also found and fixed
native schema patterns requiring long IDs despite issuing short references. Added
regression coverage before live spending. Broad run/heartbeat stay paused; zero live
model calls in this latency work. See [report](../reports/incremental-tool-context-20261001.md) for final
test receipts, limits and cleanup accounting.

## 2026-10-01 — Goal continuation and short-reference fix pass one live Alpen batch

Frozen runtime `65f51372` passed the 471-test assimilation gate, typing,
architecture and contracts. Isolated V46 then completed batch 126 in one
`gpt-6-sol`/high model call, with zero repairs/rejections and exact 17/17 route
publication. Runner time was 369.555 seconds, including 334.933 seconds in the
provider call and 83.136 seconds in observed tool windows. The source checkpoint
and runtime remained unchanged; no answer contents were reviewed. This is one
mechanical live qualification, not evidence of semantic quality or a controlled
latency improvement. Broad Alpen continuation and heartbeat remain paused. See the
[live report](../reports/goal-continuation-live-20261001.md).

## 2026-10-01 — Native short-reference output schema corrected

The main assimilation gate found that a late Object lookup could issue a short State
reference such as `R5` while the model's final JSON schema still required an internal
`h_...` reference. The shared short-reference boundary now translates issued-handle
schema patterns as well as enum values. Unknown references still fail during decode;
canonical State and Evidence IDs, persistence and admission are unchanged. The failing
end-to-end lookup test and a direct schema regression pass. The short-reference unit
suite is now part of the assimilation gate. The isolated Alpen batch 126 remains pending
until the complete gate passes. No migration, configuration or model change.

## 2026-10-01 — Host-owned Goal continuation verified offline

Goal pagination now takes only a returned cursor. The host restores the saved scope and page size;
redundant known filters cannot change it. Native/staged schemas separate fresh catalog, history and
continuation operations. Bound canonical queries remain in receipts; access, snapshot, page/text
limits and shared tool budgets remain enforced. Unknown cursors fail before expensive preparation.
V45's saved tool-call pattern succeeds through real MCP/PostgreSQL after reference remapping into
isolated fixture data, including15receipt journal recovery after an injected interruption. This is
not a replay of Alpen semantic answers.247distinct tests and all relevant static checks passed;
zero live model calls. Interleaved/repeated pagination, later publication, revocation, invalid batches,
staged replay and budgets are covered. New sequence tests are in the assimilation gate.
Alpen and its heartbeat remain paused. See [report](../reports/goal-continuation-offline-20261001.md).

## 2026-10-01 — V45 confirms Goal batching; cursor scope stops publication

Runtime81fde240;934distinct provider-free tests pass plus typing, architecture, contracts,
lint and changed-file formatting. V45 live batch126 made12successful Goal queries in2calls
(five then seven), with accurate shared remaining-call metadata. The third Goal call reused
an Object-filter cursor under a different owner filter and was rejected, with24calls remaining.
One model invocation, zero repairs,0/17publication;183.145s runner,156.453s provider including
tools,79.971s tool-window union,26.692s host outside provider. Finalization was not reached;
no complete-batch speedup claim. All prior/source artifacts preserved, worker stopped, broad
run/heartbeat paused. No semantic answer review. See [report](../reports/goal-query-budget-20261001.md).

## 2026-10-01 — Goal queries are bounded per native call

Native shared Goal lookup accepts up to eight independent queries per call and permits later
queries under the existing 32-call MCP allowance. Tool results expose calls used/remaining;
prompt guidance batches independent scopes and waits for issued handles/cursors before dependent
reads. Removed the eight-total-query checks from preparation, request validation and journal
persistence, plus obsolete remaining_lookups output. Preserve staged eight-model-round allowance,
64000 cumulative Goal-text limit, page caps, authorization, sequence checks and prepared reuse.
Real MCP/database regression now uses ten queries and injected publication recovery. No migration,
configuration or model change. Broad run stays paused; one isolated batch126 follows gates.
See [plan](../plans/fyralis-v1-goal-query-budget-20261001.md).

## 2026-10-01 — Short-reference live path verified; Goal budget stopped V44

Runtime ca70848b,712passing distinct tests and static gates. V44 batch126 used short references
through12successful tools, including document navigation, resolution and seven Goal calls/eight
queries. Its ninth Goal query exceeded the existing eight-query cap and stopped the run. One model
invocation, zero repairs, no reference rejection,0/17routes published.178.072s runner,
151.612s provider including tools. Goal calls reused preparation and averaged1.388s; final
publication/refresh was not reached. Source checkpoint and all prior artifacts preserved.
Budget feedback still incorrectly suggests checking handles/cursors; remaining-query delivery
needs attention separately. Broad run/heartbeat remain paused. See [report](../reports/assimilation-short-references-20261001.md).


## 2026-10-01 — Consistent short references at the assimilation boundary

Native atomic assimilation now uses one append-only R1/R2 map for structured Object, Evidence,
State, Goal, Investigation and cursor references across the initial prompt, source cards, Search,
all native tools, final submission and local repair. S#/C#/N# source selectors remain stable.
Decode before existing host authorization/admission; canonical persistence and frozen recovery
proposals retain internal IDs. Unknown references report exact field/value; no guessed recovery.
Source prose and semantic answers are never string-replaced. Learning and older staged adapters
keep their explicitly separate contracts. No schema/migration/model/config changes.
Real MCP/database tests cover resolve/read/Goal lookup/publication and interrupted recovery with
one model invocation. V42's14saved payloads roundtrip exactly with zero scanned long-reference
leaks; JSON size272305→233476characters, a serialization observation, not measured latency savings.
V43 remains preserved; one isolated live batch126 from V35 follows focused/static gates. Broad
run and heartbeat remain paused. See [plan](../plans/fyralis-v1-assimilation-short-references-20261001.md).


## 2026-10-01 — Goal preparation continuity verified; live probe stopped early

Runtime c703d50d preserves prepared identity/State across Goal reads;136 focused tests and static
checks pass. V43 batch126 made one physical call, zero repairs, and stopped on an unissued Evidence
handle in a document-navigation request before identity resolution/Goal reads/final publication.
115.047s total,87.289s provider including tools;0/17 routes published. No live latency improvement
claim is supported. Source V35 and all prior receipts preserved; broad run/heartbeat stay paused.
See [report](../reports/goal-preparation-continuity-20261001.md).


## 2026-10-01 — Preserve prepared context across Goal reads

Goal reads now carry the resolved identity/State preparation forward after merging fresh pages
into a copied execution state. Each short repeatable-read preview rechecks canonical row versions,
reapplies the same identity plan and rolls back all tentative writes. Receipt persistence precedes
cache advancement. Final publication retains the same input, identity, snapshot and authority guards;
a real change rebuilds context under the tentative identities. No model/schema/config change.
The new crash-recovery test caught receipt verification before provisional Objects were reconstructed;
recovery now reconstructs the identity plan before reading its Goal scopes. Invalid query, failed save,
canonical change, access revocation, batched pages and crash recovery are regression gates.
One isolated live batch126 will compare final-refresh timings with immutable V42; broad run paused.
See [plan](../plans/fyralis-v1-goal-preparation-continuity-20261001.md).


## Batch126 fresh live qualification complete — 2026-10-01

V42, frozen runtime fe0757df, completed batch126 with exact17/17 publication, one live
model invocation, zero repairs and zero tool rejections. Model gpt-6-sol/high unchanged.
Runner 371.126s; provider including tools 331.832s;
observed tool-window union 111.853s; host outside provider
39.294s. Final admission validation 0.244s;
final publication15.629s, including12.093s of refreshed context. The preparation cache was
not reused: three later Goal lookups changed the receipt inputs after resolve_and_read.
The earlierV37 fast path reused preparation in0.005s. Tool count 12.
V40 separately proved saved-proposal publication with zero calls in25.270s. V37–V41
failures/recovery attempts remain preserved. V38 acknowledged terminal failure and does not
count as semantic success. The original source database remains unchanged. Broad Alpen and
heartbeat remain paused; no batch127 started. No semantic quality review was performed.
No controlled whole-batch speedup claim: earlier126 live attempts failed,125 is a different batch.
591 initial tests, subsequent76 expiry tests,62 writer/diagnostic tests and78 EOF/provider/
database tests passed (overlapping suites, not additive); static gates pass.
See [report](../reports/document-continuation-20261001.md).


## 2026-10-01 — Treat Evidence EOF as a read result

V40 revalidated the saved batch126 proposal with zero calls, exact17/17 publication and
0.235s final validation (25.27s recovery overall). Fresh V41 used document navigation but
then requested4200:12000 against a3621-character section. Precise new diagnostics captured
that request before qualification stopped:95.91s overall,68.20s provider, zero repairs.
Section metadata alone did not prevent numerical range mistakes. Native reads now return
an empty `end_of_record` result for valid nonnegative ranges past EOF, with exact bounds and
continuation guidance. Valid siblings continue; empty reads never earn citation credit.
Negative, reversed, invalid-type, unissued/revoked and revision-changed reads still reject.
No schema/model/config changes. Historical failure receipts and stricter-boundary evidence
remain preserved. Broad run paused; one fresh isolated batch126 latency attempt follows.


## 2026-10-01 — Complete projected expiration at the write boundary

V39 replay passed admission in 0.229s but failed at the writer, which returned projected
expiry in its receipt without applying it before novelty/backlog checks. The writer now
persists prepared expirations first in the same publication transaction. The real catalog
composition regression extends through writes, injected rollback and idempotent replay
for 0–51 active candidates plus one logically expired row. 55 writer/atomic/database tests
and seven lookup/diagnostic tests pass; typing and lint pass. Novelty feedback now states
missing review IDs and whether the novelty explanation is absent. No semantic outcomes or
source databases changed in V37–V39. V38 merely acknowledged a terminal failure and is
explicitly not success; V39 reconstructed the outcome-free checkpoint and preserved its
original attempt in the interruption archive. The next private replay uses the same guard.
No public retry policy, schema or config change; broad continuation stays paused.


## Batch126 live follow-up and expiration consistency — 2026-10-01

V37 used one live model call and nine successful tools with zero repair/rejection. Section
continuation and prepared-context reuse worked (reuse 0.005 seconds), but publication
stopped on an Investigation catalog mismatch: initial context excluded a logically expired
row while final lookup included its still-open database row. Zero of 17 routes published.
Live runner time was 336.86s, provider including tools 306.49s, observed tool-window union
78.77s, and host outside provider 30.37s. No whole-batch speedup is established.
Retired the lifecycle-dependent `before_run` lookup switch; all lookups now project expiry,
and final publication reuses the checked preparation's expiration list. True unissued
catalog results remain errors with explicit IDs/counts. 76 focused unit/database tests
and static gates pass. V38 will replay the saved V37 proposal with provider calls forbidden.
No migration/configuration change; all failed receipts preserved; broad run stays paused.


## Document continuation and request diagnostics — 2026-10-01

Implemented native section ordinal/count metadata and bounded authorized adjacent-section
reads, independent of Search rounds and trigger publication. Recovery retains read IDs and
rehydrates them; explicit model-visible handles keep continuation usable for final support.
Private request/terminal diagnostics survive stop-before-return with precise authorized bounds
and exactly one rejection event. 591 distinct provider-free tests and static gates pass, including real local MCP/process
mechanics and database publication/recovery. One user-authorized isolated batch126 latency
rerun follows. Broad continuation remains paused. See [report](../reports/document-continuation-20261001.md)
and [plan](../plans/fyralis-v1-document-continuation-20261001.md).


## Batch 126 document-boundary correction — 2026-10-01

Deeper investigation corrects the earlier “redundant full-document read” explanation:
the model had only section 1 of a three-section Notion page. It ends inside a code fence;
sections 2–3 (with the Test material) are in frozen batch 127. Native reconciliation
omits explicit document/section metadata, while read_evidence accepts section-local
offsets only. A document-continuation attempt is the best-supported explanation; the
exact reason for choosing 6,500 remains unestablished. A fix must distinguish full
record delivery from parent-document coverage and support bounded authorized section
continuation. No code change or live call; V36 paused. See
[corrected investigation](../reports/evidence-read-document-boundary-20261001.md).

## Batch 126 range incident recovered — 2026-10-01

The local provider transcript recovered the missing read request: start 6,500/end 16,000
against an authorized 3,621-character source already fully present in the initial prompt.
Exact source/database matching and zero-provider replay confirm the out-of-bounds start.
A real local MCP/process probe confirms generic feedback, missing rejected-call arguments
under qualification abort, and a generic rejection counter that misses this event.
All 44 existing relevant tests still pass; they lack these boundary/receipt assertions.
Product code unchanged, V36 remains stopped with 17 pending routes. See
[incident investigation](../reports/evidence-read-range-incident-20261001.md).

## Batched provisional identity context — 2026-10-01

Implementation on `codex/batched-resolve-read-20261001` adds native `resolve_and_read`:
check all tentative choices, return State/Goal deltas before final drafting, and roll
back tentative writes. Final publication reuses the preparation only after matching
inputs, tenant canonical row versions, identity results and snapshot; changed data or
recovery reconstructs normally. Independent candidate reads run concurrently on one
exported snapshot. Dependent reads remain together with tentative writes.
535 distinct tests and standard static gates pass. Three read-only Alpen stamp checks
were stable (0.83/0.15/0.14 s). Isolated live batch 126 at `29f0a86f` stopped after one call on an
existing Evidence-read range rejection, before calling the new tool. All 17 routes
remain pending; no repair executed. Live reuse and whole-batch speedup remain unproved.
Worker exited; broad continuation remains paused. See [plan](../plans/fyralis-v1-batched-resolve-read-20261001.md) and
[report](../reports/batched-resolve-read-20261001.md).

## Prepared native publication — 2026-10-01

Implementation on `codex/prepared-publication-20261001` carries one transaction-scoped
prepared context and one admitted plan through native publication. Provider-free saved
batch 124 publishes exact 12/12 routes with identical canonical effects except timestamps.
Admission is 0.197 s and finalization 0.840 s; the full instrumented tail remains 18.105 s
because identity-triggered context refresh is preserved. Live batch 125 passed at
`c26c51e6`: exact 13/13 routes, one call, no repairs/rejections, 276.60 s runner,
13.55 s post-provider tail and 0.23 s validation (10.82 s remaining context refresh).
523 tests and static gates passed. Worker exited after 125; broad continuation paused.
See [report](../reports/prepared-publication-20261001.md) and
[plan](../plans/fyralis-v1-prepared-publication-20261001.md).

## Context computation latency — 2026-09-30

Implementation is on `codex/context-compute-latency-20260930`. Native joint context
preparation shares one candidate/vector corpus across its source and Search questions,
with fresh selected-result authorization per question. Neighbor revisions and identity
checks use batched SQL. Identical Object lookup coverage returns an empty delta after
fresh authorization; changed roots/snapshot/Search coverage still refreshes context.
Initial prompt metadata is compacted losslessly; tool deltas and durable contracts stay
unchanged. No migration or configuration change.

A read-only frozen Alpen replay reduced cold preparation from 65.15 to 15.37 seconds
and SQL statements from 7,058 to 1,669, with 26 questions sharing one corpus and an
identical full context hash. Vectors were warm and no providers were called; this is
component performance evidence, not a live batch speedup claim. All 521 final integration/provider tests and static gates passed. Isolated live
batch 124 passed at frozen `b163c4b6`: exact 12/12 routes, one model call, zero
rejections/repairs, 290.56 seconds runner time (223.96 provider including tools;
66.60 host outside it). Startup was 1.36 seconds. The worker stopped after 124;
all older runs remain preserved. See [report](../reports/context-compute-latency-20260930.md).
See [plan](../plans/fyralis-v1-context-compute-latency-20260930.md).

## Precise context and repairs — 2026-09-30

Implementation is on `codex/precise-context-and-repair-20260930`. Search now
retrieves and ranks State for its actual questions under ordinary selection budgets;
large related-owner neighborhoods are ranked before full hydration. Direct roots,
retained State, governing entries and exact correction ancestry remain protected.
Native Evidence reads reauthorize only selected sources, and passage ranking uses
the existing embedding cache. Goal definitions and State entry updates are deduplicated.
Expected rejections include paths/reasons/actions; invalid localized edits preserve
the saved proposal and scope. Qualification can stop before a rejected tool response
returns to the model, including staged `settled:false` responses.

The expanded provider-free gate passed 502 tests with no failures/skips, followed
by 11 final cache/access tests; static checks pass. Frozen commit `1363e16b` then
passed isolated live batch 123: exact 19/19 routes, one model invocation, zero tool
rejections and zero repairs. Runner time was 416.14 seconds (262.69 provider,
153.45 outside-provider); setup adds approximately 75.17 seconds. No semantic
answer review or controlled speedup claim. The worker stopped after 123. V32 and
the monitor remain paused, original selected routes pending and receipts preserved.
See the [report](../reports/precise-context-and-repair-20260930.md) and
[plan](../plans/fyralis-v1-precise-context-and-repair-20260930.md).

## Combined live qualification paused after batch 122 — 2026-09-30

The requested qualification passed four live batches (119–122), exact 61/61 routes,
four provider invocations and zero repair calls. The user paused after 122; batch 123
never started and its 19 routes remain pending. The worker and recurring monitor
are stopped/paused. Provider-free checks: 421 passing, with a stale scripted Goal
callback consumer corrected and merged. One in-session Search request on 119 was
rejected after its two-round budget was exhausted; generic feedback hides that
specific reason. This is recorded for analysis, not fixed or rerun. Ready03 and
all historical receipts remain preserved. [Report](../reports/combined-e2e-qualification-20260930.md).

## Combined runtime qualification preflight — 2026-09-30

The expanded provider-free gate found two stale shared Goal recovery-test adapter
failures: the callback now returns `PreparedGoalLookupResult`, while the test still
indexed it as a dictionary. The live provider already consumes the typed result.
The test now asserts that result and refreshed turn agree. Goal recovery, source-key
identity, embedding ranking and intake/Search/replay controls are included in the
standard assimilation gate. Product runtime bytes are unchanged. Live qualification
is limited to a new isolated clone of batches 119–123, stopping before repair.

## Combined identity + embedding runtime prepared, idle — 2026-09-30

Version03 now freezes merged product commit `7ae28898` and applies the existing
source-key identity migration to new ready/probe clones. The actual native request
uses the new schema with zero assimilation or embedding calls; historical row values
are preserved, all 80 selected routes remain pending, and no worker was launched.
The existing interactive explainer now covers the full pipeline, retrieval/ranking,
identity, repair and proof boundaries. [Report](../reports/merged-runtime-preparation-20260930.md).

## Source-scoped identity simplification — 2026-09-30

The current Codex identity wire now uses one stable key and subject label per
material source decision, with issued Evidence IDs for support. New native and
standalone decisions require no source mention, exact quote, passage or offset.
Binding, correction and retrieval carry the source key without a fabricated
span. The native passage locator and passage-specific repair route are retired.
Historical mention-bound rows remain readable. The focused and wider mechanical
gate passed. This change is merged to local main; it has not resumed Alpen or
made a live model-quality claim. See the
[plan](../plans/fyralis-v1-source-scoped-identity-20260930.md).

## Alpen embedding activation prepared, idle — 2026-09-30

Ranking is merged to local main at `99ccc5af`. A separate frozen runtime and ready
clone now inject the existing embedding adapter and hold 2,269 verified vectors.
Initial context measured 58.89 seconds cold / 6.89 seconds warm with identical
context and zero warm embedding calls; the native request rendered successfully.
All 24,633 pending sources passed the token-size gate, and all 80 selected routes
remain pending. No assimilation call or worker launch. The original batch-119
configuration and receipts remain preserved; the ready clone starts a fresh
unpublished attempt. The side task owns the citation repair and must be integrated
before a later qualification. [Report](../reports/embedding-activation-preparation-20260930.md).

## Embedding relevance and pathway agreement — 2026-09-30

State entry relevance now uses per-source embedding cosine similarity through the
existing State transport/cache. Distinct pathways outrank a single pathway; repeated
variants count once. Explicit Object lookups retain structural recall even when a
source contains only a pronoun. Identity-only text cannot create a semantic vote.
New Evidence fusion is v6; frozen v5 dispatch remains explicit. The shared runner
preserves the composed retrieval/model fingerprint. Unconfigured composition is
explicitly structural-only. The existing adapter passed a bounded six-text live
embedding check; Alpen remains paused and has not qualified this ranking change.
See the [plan](../plans/fyralis-v1-embedding-context-ranking-20260930.md) and
[report](../reports/embedding-context-ranking-20260930.md).

## Alpen four-step latency follow-up — 2026-09-30

Shared Goal operations now prepare State once and deliver their updated context
from that same authorized view; Search and automatic passage delivery also avoid
bookkeeping-only preparations. Graph discovery returns authorized owner IDs before
one full hydration. Shared Goal tools batch up to eight independent scoped reads.
Native packets factor repeated defaults without removing semantic data; fixed
output values are expanded by the host. Saved Goal operations measured 10.4→4.4
and 14.0→5.1 seconds with identical results/turns. Input JSON shrank 11–12%; isolated
graph timing did not improve consistently. Focused provider-free tests and static
gates establish mechanics, not live quality or complete-batch speed. Alpen and its
monitor remain paused. See [report](../reports/alpen-latency-four-steps-20260930.md)
and [plan](../plans/fyralis-v1-latency-four-steps-20260930.md).

## Alpen State and Search latency correction — 2026-09-29

Alpen V30 and its monitor remain paused at completed batch 118; interrupted
batch 119 remains unpublished. State reads now hydrate shared versions in groups,
retention stabilizes from one freshly authorized view, and native Goal handle
parsing uses the last issued view. New Search snapshots use question-specific
Object anchors (v8); existing v7 work retains exact versioned behavior. Lexical
ranking reuses its text vector and materializes a narrow projection.
Saved State views match and preparation fell from 21.5/26.6 seconds to 5.7/6.9
seconds, with about 95% fewer SQL statements. Focused SQL comparisons also return
identical results faster. These are provider-free host measurements, not live
model-quality or whole-batch latency claims. See the [report](../reports/alpen-retrieval-latency-20260929.md)
and [plan](../plans/fyralis-v1-retrieval-latency-20260929.md).

## Alpen batch 107 unique source occurrence — 2026-09-29

V24 stopped after one call at batch 107 because an identity decision selected
the wrong issued passage. A first investigation incorrectly matched source S3
to the third manifest Evidence row and concluded the surface was absent. The
source card actually identifies another Evidence row: the exact surface occurs
once in its delivered S3/P2 and nowhere in selected S3/P1. V25–V27's local
reviews were therefore unnecessary and remain preserved as failed evidence.
The locator now accepts a unique exact mention anywhere in the same delivered
source when the chosen passage or occurrence is wrong. Repeated, absent,
unissued and hidden-range mentions still reject. The exploratory prompt and
repair-contract additions based on the incorrect diagnosis were retired.
Batch 107's 14 routes remain pending until saved-proposal replay confirms it.

## Alpen batch 105 localized context review — 2026-09-29

V22 stopped at batch 105 after one model call and before a second call. Identity
resolution exposed one existing State entry that was absent from the initial
request. It intersects four saved State rows and three Goal rows, so a semantic
comparison is required. The review schema already limited output to those rows,
but its request included the complete prior batch proposal. The review packet
now includes only selected State and Goal rows, the new context, and their
issued cited Evidence. Full host validation and frozen sibling decisions remain.
V22 and all earlier bundles, databases and receipts remain preserved.

## Paused Alpen: systematic state verification — 2026-09-29

Alpen V21 and its heartbeat remain paused. The selected native assimilation
flow now has a repeatable provider-free composition, repair and recovery gate.
Confirmed corrections include the complete Investigation catalog / host-page
mismatch, Object lookup omitting loaded State from the MCP response, selected
local repairs exceeding eight rows, same-owner Goal review choices, and current
CLI/SQL/package integration gaps. Unsupported Learning adapter callbacks and
Search arguments have been removed to match the existing typed core; its
scientific admission remains unchanged. An unused incomplete alternate batch
mode was retired. Four preserved failed proposals replayed mechanically in
isolated clones without inference; a new-context control correctly refused
mechanical acceptance. Final proof and limits are recorded in the
[verification report](../reports/assimilation-state-verification-20260929.md).
No original run database, bundle, receipt or model answer was modified/reviewed.

Updated 2026-09-29 (Alpen batch-100 identity target): V19's batch-100 retry
completed one model call in 348 seconds but stopped before repair. A match
target used a global Object handle that denotes candidate `S7/C5` already
issued for the same source. The wire converter rejected this structurally
equivalent reference and gave generic feedback with no selected row. The
converter now resolves an Object handle only if it is in the current visible
catalog and maps to a candidate issued for that source. Other handles reject
with an exact proposal path. The focused suites passed; commit `9d7b1217` was
merged to local main. V20 replayed V19's saved first proposal with zero model
calls, completed batch 100 in 90.400 seconds, published exact 12/12 routes,
and advanced to batch 101. V04–V19 bundles, databases and receipts remain
preserved. No answers were reviewed. See the
[plan](../plans/fyralis-v1-batch100-issued-object-identity-target-20260929.md)
and [report](../reports/alpen-batch100-timeout-and-identity-20260929.md).

Updated 2026-09-29 (Alpen batch-100 active timeout): V18 completed batches
89–99 in one call each with exact route publication, then its first batch-100
call hit the fixed 600-second CLI deadline. The call completed a Goal lookup at
second 593, seven seconds before termination; no final proposal or usage was
saved. All 12 routes are retryable and unpublished. An isolated V19 continuation
will retain the same model, prompt, runtime and one-call stop rule while using
a bounded 1,200-second worker deadline. V04–V18 evidence remains preserved.
This is a run-scoped timeout correction, not a semantic quality finding. See
the [plan](../plans/fyralis-v1-batch100-active-timeout-20260929.md).

Updated 2026-09-29 (Alpen batch-88 Investigation choice): V17 replayed batch
87 with zero new model calls and exact 16/16 publication, then stopped before
repair at batch 88. Its complete 22-item Investigation catalog was visible,
but two proposed openings supplied neither a novelty explanation nor a reuse
choice. Canonical admission correctly rejected both. The native opening
schema now requires exactly one model-authored choice, and the prompt states
the complete-catalog path explicitly. Focused tests passed; commit `b6401e8e`
was merged to local main and frozen into V18. One localized model call amended
the two opening rows, and batch 88 completed with exact 12/12 publication
before advancing to batch 89. All V04–V17 evidence remains preserved; no
model answers were reviewed. See the
[plan](../plans/fyralis-v1-batch88-investigation-choice-20260929.md) and
[report](../reports/alpen-batch88-investigation-choice-20260929.md).

Updated 2026-09-29 (Alpen batch-87 Investigation catalog): V16 completed
batches 81–86 in one model call each with exact route publication, then stopped
before repair at batch 87. The first-call Investigation catalog withheld its
21 open entries because its limit was 20; the model did not call the scoped
lookup for a proposed opening, and canonical admission correctly rejected
missing review coverage for 18 matching candidates. The catalog now uses the
existing 50-item lookup page size. At this backlog, all 21 entries are visible
and the host can attach deterministic scoped review IDs already shown to the
model. V04–V16 bundles, databases and receipts remain preserved. Focused
suites and lint passed; local main commit `0991076a` was frozen into V17. Its
saved-proposal replay completed batch 87 with zero new model calls and exact
16/16 route publication, then advanced to batch 88. No answers were reviewed. See the
[plan](../plans/fyralis-v1-batch87-investigation-catalog-20260929.md) and
[report](../reports/alpen-batch87-investigation-catalog-20260929.md).

Updated 2026-09-29 (Alpen batch-80 unique identity occurrence): V15 completed
batch 79 in one call and exact 14/14 route publication, then stopped before
repair at batch 80. One identity mention selected occurrence 2, but its issued
passage and whole delivered source each contain exactly one whole-token match.
The locator now uses that unique source match despite the mistaken ordinal;
repeated, absent and wrong-passage mentions still reject. Focused atomic and
passage tests, saved-locator replay and lint pass. Local main commit `45f9f75f`
is frozen into V16. The isolated saved-proposal replay completed batch 80 with
zero provider calls and exact 12/12 route publication, then advanced to batch
81. V04–V15 artifacts remain preserved.
No model answers were reviewed. See the
[plan](../plans/fyralis-v1-batch80-unique-identity-occurrence-20260929.md) and
[report](../reports/alpen-batch80-unique-identity-occurrence-20260929.md).

Updated 2026-09-29 (Alpen batch-78 Search support handle): V14 completed
batches 72–77 in one call each with exact route publication, then stopped
before repair at batch 78. Its first proposal used an Evidence handle issued
by Search as an identity support `evidence_id`. The model had received the
handle-to-ID map, but identity admission compared the raw handle to canonical
Evidence IDs and selected a whole-proposal repair with no affected row. The
shared identity boundary now resolves only Evidence handles actually issued
to this frozen batch; unknown handles remain rejected. The saved proposal's
single affected support reference normalizes to its issued ID. Focused current
tests and Ruff pass; local main commit `f9aa547d` ran in V15 from an isolated
V14 database clone. The saved proposal completed with zero new model calls and
exact 20/20 route publication; V15 advanced to batch 79. V04–V14 evidence
remains preserved. No answer quality was reviewed. See the
[plan](../plans/fyralis-v1-batch78-search-identity-support-20260929.md) and
[report](../reports/alpen-batch78-search-identity-support-20260929.md).

Updated 2026-09-29 (Alpen batch-71 indirect late State): V13 completed
batches 69 and 70 in one call each with exact route publication, then stopped
before repair at batch 71. The first call omitted one existing State entry
under the 8,000-character detail budget; identity routing subsequently exposed
it. Although its owner has no proposed State row, its contextual Objects
overlap a proposed State row and a Goal row. Local review previously offered
zero editable rows. It now selects State and Goal rows on all Objects named by
new context, and permits a related Goal ADD to keep its target while its
supporting details are corrected. Focused tests and lint pass. Local main
contains commit `18486af2`; V14 used one localized call on the saved proposal,
completed batch 71 and published exactly 12/12 routes, then advanced to batch
72. All V04–V13 evidence is preserved. No answer quality was reviewed. See
the [plan](../plans/fyralis-v1-batch71-indirect-state-review-20260929.md) and
[report](../reports/alpen-batch71-indirect-state-review-20260929.md).

Updated 2026-09-29 (Alpen batch-68 Investigation focus): V11 completed batch
67 in one call and published 16/16 routes. It stopped before a second call on
batch 68 after a proposed Investigation focus handle omitted its final
character. An isolated V12 replay corrected that occurrence with zero model
calls, then exposed the same shortened handle in a State contextual link; no
route published. The initial-State binder now completes a unique one-character
short issued Object handle across these and Goal Object references, and gives
the affected row for unresolved references. V11, V12 and earlier receipts
remain preserved. V13 revalidated the saved proposal with zero calls,
published exactly 15/15 batch-68 routes and advanced to batch 69 under the
one-call stop rule. This is mechanical proof; answer quality was not reviewed. See
the [plan](../plans/fyralis-v1-batch68-investigation-focus-20260929.md).

Updated 2026-09-29 (Alpen batch-67 Goal lookup delivery): V10 stopped after
one model call reached its 600-second deadline; batch 67's 16 routes remain
pending in the preserved database. One Search and five Goal lookups completed
by second 157, with no recorded progress for the remaining 443 seconds. The
Goal tool response redundantly included cumulative prior lookup pages, adding
about 337 KB to the five results. It now returns the requested page and other
context updates while keeping complete host receipts. Focused tests and lint
pass. This removes observed duplication; the timeout's final cause remains
unproven. See the [batch-67 plan](../plans/fyralis-v1-batch67-goal-lookup-duplication-20260929.md).

Updated 2026-09-29 (Alpen batch-66 unissued inquiry): V09 stopped after one
call before a repair because the proposal tried to keep open an inquiry that
was never activated. Generic handle feedback lost its row. The native parser
now omits this inert `keep_open` action only when no inquiry is active; other
unissued decisions receive exact row feedback and a local replace/delete
option. Focused tests and scoped lint pass. A saved-response replay on an
isolated clone published batch 66's exact 17/17 routes with zero model calls.
V09 and prior receipts remain preserved. Answer quality was not reviewed. See
the [batch-66 report](../reports/alpen-batch66-unissued-inquiry-20260929.md).

Updated 2026-09-29 (Alpen batch-59 late State): V08 stopped before a repair
call after accepted identity made one additional existing State entry visible
on a proposed owner. The first-call detailed State view was near its 8,000
character budget. The review guard was warranted, but exact-question-only
selection offered zero editable rows despite three saved decisions on the
same owner. The local reviewer now receives those owner decisions and may
reuse the newly revealed issued handle without exact wording equality; all
siblings and full admission remain protected. Focused tests pass. An isolated
V09 clone completed batch 59 with one localized review call and exact 12/12
route publication, then advanced to batch 60. V08 and its pending routes
remain preserved. Answer quality was not reviewed. See the
[batch-59 report](../reports/alpen-batch59-late-state-review-20260929.md).

Updated 2026-09-29 (Alpen batch-52 issued belief owner): V07 stopped before a
second call after one issued belief decision was placed under another Object
row. The issued handle already fixed its owner, but the parser raised an
unlocalized error and selected full proposal regeneration. The parser now
routes issued belief decisions and removals to their recorded owner, then
runs all existing duplicate, write-scope and canonical checks. A saved first
response replay on isolated V08 completed batch 52 with zero new model calls
and exact 18/18 route publication. V07 and its receipts remain preserved; this
is mechanical proof, not an answer-quality review. See the
[batch-52 report](../reports/alpen-batch52-issued-belief-owner-20260929.md).

Updated 2026-09-29 (local-first repair integration): exact existing paths from
identity wire errors, source passage requirements, State owner and basis
errors, and structured response validation can now be reviewed as small
replacements to the saved atomic proposal. The host protects sibling decisions
and reruns full admission. Main's canonical row review and relaxed State/Goal
Evidence citation rule remain in force. Unmapped errors or repairs requiring
added/deleted rows use the counted full proposal path. Focused provider-free
tests pass; no new Alpen worker has started, and live repair quality remains
untested. A V06 saved-response replay exposed an unnecessary durable policy-ID
bump; the v26 ID is restored for retryable batches. See the
[integration report](../reports/local-joint-repair-20260929.md).

Updated 2026-09-29 (Evidence citation scope): an issued, accessible Evidence
item can support a State entry or Goal without an exact owner identity binding
on that item. State entry admission already accepted this; Goal admission and
readback now match it. The obsolete `goal_object_not_grounded` rejection and
its specialized repair packet are retired. Identity links remain useful
context, while owner choice and claim meaning remain model judgments. Issued
Object/Evidence handles, access, snapshot/write scope and atomic publication
checks remain active. The failed Alpen V05 batch-48 bundle is preserved. Its
first saved proposal published all 17 routes on a cloned session with zero
live model calls; this proves the mechanical correction, not answer quality
or live continuation.

Updated 2026-09-29 (localized atomic repair): a canonical rejection that names
call ordinals now maps to the affected Object State section, Goal row,
Investigation opening or Investigation decision. The native review receives
only those rows, relevant current context and cited Evidence; it returns
bounded edits while the host preserves siblings and reruns the complete
validator. Missing identity passages also use the existing mention-only
review. Unmapped or insufficiently supported scopes retain the counted full
repair. Focused provider-free suites pass; the live Alpen continuation remains
paused. See the [localized repair report](../reports/alpen-localized-semantic-repair-20260929.md).

Updated 2026-09-29 (Alpen batch-43 repair boundary): the first live proposal's
Investigation review failed because three inquiries shown as open before the
model call were scheduled to expire when the journaled runtime began. The
native catalog, lookup and preview validator now use the same read-only
expiration projection as actual activation; runtime repair scope reaches the
next model request instead of a generic code. A saved first-response/Search
replay from the 42-batch prefix published all 12 batch-43 routes on one
provider response with zero new model calls. Thirty-three focused tests and
scoped Ruff pass. This is mechanical proof only; the live continuation and
original v159 worker remain paused, and answer quality was not reviewed. See
the [repair audit](../reports/alpen-batch43-repair-boundary-20260929.md).

Updated 2026-09-28 (Alpen catalog preflight): v03 batch 43 stopped before a
model call because the clean checkout's signal-type catalog omitted the
Fireflies transcript type present in the frozen Evidence. Restored the current
v11 catalog and its test, then checked all six native signal types present in
the 26,351-item frozen source database against it; none are unknown. The v03
failure and database remain preserved. V04 starts from the same 42-batch
prefix. This is a catalog/wiring correction, not semantic answer review.

Updated 2026-09-28 (Alpen batch-43 pre-model repair): the first v02 live
continuation stopped before transport because read-only identity preview
called Investigation activation, which tried to expire an open inquiry using
the new run ID before the run journal existed. The database foreign key
correctly rejected it. Preview now computes pending expirations without a
write and excludes them from its visible activation; the journaled run still
performs the expiration. A PostgreSQL regression proves the preview works
with no run row and leaves the inquiry open until the actual run. The v02
failure bundle and database are preserved, and v03 restarts from the unchanged
42-batch prefix. No answer quality was reviewed.

Updated 2026-09-28 (Alpen repair prevention integration): the native joint
path now routes exact candidate names to their prior State before the first
model call, requires a concrete source occurrence, supplies a complete small
open-Investigation catalog, and normalizes only unambiguous optional handle
suffix mistakes and catalog review coverage. Duplicate active State topics
still require semantic reconciliation; the first-call binding now says to reuse
the existing belief and preserve its meaning. Focused provider-free and
PostgreSQL suites pass. The user authorized merging and continuing the isolated
Alpen batches without answer review. This integration therefore proves the
mechanical contract, not live semantic quality or zero future repair calls.
The earlier v26 source-first quality concern remains recorded in the
[qualification report](../reports/assimilation-identity-prompt-revamp-20260928.md).

Updated 2026-09-28 (continuation setup correction): the first post-merge
isolated database clone stopped at migration verification before any model
call. Its source lineage already had historical Evidence 009 and semantic-run
058–074 migrations, which the clean integration manifest omitted. Their
unchanged files and manifest entries are included in main. The failed v01
setup clone and bundle are preserved; the continuation uses a new v02 clone.

Updated 2026-09-19 (expanded frontend live-model matrix): a later Atlas update revised three
existing State entries without creating an Object or Goal version. Three real React questions now
pass for current status, dated change and launch authority with complete factual citations and a
clean browser console. Receipt review found internal Goal-history guidance forcing irrelevant
Search; the classifier now evaluates only the user question. The final matrix used four calls
instead of six, kept explicit source-audit Search meaningful, replayed the update with zero calls
and restored its database dump exactly. See the
[matrix report](../reports/frontend-live-model-matrix-qualification-20260919.md).

Updated 2026-09-18 (frontend live-model qualification): a fresh isolated source-to-React flow passed
with automatic identity, State, Goal, real Search, cited answer release, crash recovery and visible
browser output. Five calls used 118,775 input and 4,766 output tokens. The first browser Ask exposed
JSON mutations dropping CSRF; the shared client header merge is repaired and covered. See the
[live-model report](../reports/frontend-live-model-qualification-20260918.md).

Updated 2026-09-18 (remaining browser boundaries): the real browser now passes through Vite's proxy,
the cookie/CSRF product host and a freshly migrated PostgreSQL database. Live interaction proved
login, Goal Focus, notification acknowledgement, SSE-driven external Goal refresh and sign-out with
no browser warnings or errors. Session isolation, process-restart expiry and actual loopback HTTP
also have focused regressions. The Vite proxy now honors `FYRALIS_API_ORIGIN`. See the
[continuation report](../reports/full-product-remaining-qualification-20260918.md).

Updated 2026-09-18 (full browser-product state qualification): the current React/product boundary
has provider-free coverage for every represented UI state, real PostgreSQL-backed browser-host
integration, and desktop/tablet/mobile browser journeys. Repairs protect logout with Origin/CSRF,
authorize notification receipts, load every frozen 20-item page, replay strict Retrieval cursors,
surface empty/error/conflict/session-expiry states, and make Waiting and Goal navigation usable on
narrow screens. The final frontend gate passed 22 tests and a production build; the clean aggregate
Python/demo rerun passed 2,323 tests. No live-model, deployment, or production-operation claim is
made. See the [qualification report](../reports/full-product-state-qualification-20260918.md).

Updated 2026-09-17 (Route Scenarios and bounded Delegation): product API now supports isolated,
versioned Route alternatives with deterministic comparison and atomic acceptance, plus explicit
authority delegation with delegate acceptance, revocation, dynamic Waiting-on-You and attributed
Decision commit. Migrations 055/056 are additive. Provider-free integration, policy denial,
migration replay, static checks and the public contract gate pass. Draft Scenarios do not mutate
the graph, Delegations cannot broaden or outlive parent authority, and neither path calls a model or
mutates company State. The complete repository gate passed 2,318 tests in 1,331.50 seconds. See the
[product foundation plan](../plans/fyralis-v1-product-foundation.md). A final audit then made
multi-child selection Goal-aware; strict typing and ten focused product/authority tests passed.

Updated 2026-09-17 (Outcome story passed): synthetic live source/Goal/Gap/Next, outcome assessment,
feedback, correction, reopening, immutable history and no-call replay pass semantic review.
Audit ingestion used explicit operator-assisted recovery; correction ingestion completed normally.
Three completed assessments plus the budget-blocked failure are preserved. Final campaign: 32 calls,
891,133 reported input / 30,974 output, seven unknown prior usage reports. Twelve focused tests,
scripted complete flow and static checks pass. Local-main semantic merge gate met; company migration
remains prepared only. No production/automatic-recovery claim. See [final report](../reports/goal-outcome-story-20260917.md).

Updated 2026-09-17 (Outcome continuation, final assessment pending): corrected audit ingestion,
three-layer assessment and feedback Gap/Next pass live with explicit operator-assisted recovery.
Correction ingestion then completed normally and restored unknown execution/effects in State.
Fixed compact inquiry repair schema generation and historical inquiry authorization after resolution;
12 focused tests, static checks and scripted flow pass. Call 30 crossed the between-call token
threshold: 857,654 reported input / 29,203 output, seven missing usage reports. Final reassessment
is budget-blocked; no merge/company migration. See [canary report](../reports/goal-outcome-story-20260917.md).

Updated 2026-09-17 (Next passes; report timestamp repair): live v7 returned the correct scheduled
Action and prospective expectation; acceptance passed. Later source ingestion failed because
human reports lacked source publication timestamps. Fixed new reports and stable/legacy replay;
strengthened the canary to reject acknowledged failed batches. Focused checks and the stronger
scripted complete flow pass. Original-Evidence outcome assessment passed with incomplete-State
warning, but live feedback/correction remains incomplete. 21 attempts, 303,706 reported input /
11,882 output; seven attempts have unknown usage. No merge/company migration. See
[updated canary report](../reports/goal-outcome-story-20260917.md).

Updated 2026-09-17 (Outcome continuation): live Next again mislabeled inquiry reuse as Action
and was rejected before acceptance. Saved-request inspection found missing Next assessment time;
v7 now freezes the application clock in its question, with 11 focused checks passing. Its live
retry hit selected-model capacity. Totals: 11 attempted calls, eight usage reports, 208,237 input /
8,171 output. Final Next-to-correction remains unqualified; no merge/company migration. See
[continuation evidence](../reports/goal-outcome-story-20260917.md).

Updated 2026-09-17 (final Outcome canary): scripted source-to-correction/replay mechanics pass.
Live source/State/Goal and Gap/Search pass, but Next mislabeled a factual inquiry as a Goal.
The narrow v6 guidance repair is unqualified live: two continuations failed at provider transport
(503, then disconnected stream). Eight attempted calls, six usage reports: 175,886 input /
6,950 output, with failed-call usage unknown. The user approved 500,000 input; hard cap remains 16.
No merge or company migration; disposable DBs and failures preserved. See
[canary report](../reports/goal-outcome-story-20260917.md) and migration preparation runbook.

Updated 2026-09-17 (Outcome Feedback): `codex/outcome-feedback` implements prospective expectations
on accepted Action/Goal Next, on-demand three-layer assessment, immutable revisions, attributed
observation/correction APIs and bounded feedback in Gap/Next. Focused provider-free source/State,
Search, HTTP, history, privacy, concurrency and recovery checks pass. The selected live core gate
passed after removing duplicate narrative from outcome release: 12 calls, 167,797 input / 8,489
output tokens; final structured results replayed with zero extra calls. This is not a live final
source-to-feedback or production qualification. Batch 20 and five-batch Learning are preserved.
No merge/deployment/company-DB migration. See [delivery and proof](../reports/goal-outcome-feedback-20260917.md).

Updated 2026-09-16 (Goal → Gap → Next backend): `codex/goal-gap-next` adds authenticated,
on-demand typed recommendations, durable replay, factual inquiry handoff and authorized child
Goal acceptance with atomic origin metadata. Focused provider-free mechanics pass. Live semantic
qualification remains incomplete: the Question type passed after two classification failures,
but review caught recorded absence overstated as nonoccurrence. Final `goal-next-v4` guidance
has not had a live rerun. Six calls used 89,324 input / 3,394 output tokens; no additional paid
calls, full suite, merge, deployment or company-database migration. Grants deny by default.
See the [implementation report](../reports/goal-gap-next-20260916.md) for proof, failures and limits.

Updated 2026-09-16 (phase-separated live result): source ingestion, Learning capability publication,
explicit Goal creation, cited advisory with actual Evidence Search, reauthorization and no-call replay
passed live. Capability is strong/high within nine releases; advice separates ability from current
unavailability. Corrections were absent until after that replay. One correction batch completed;
the next call was blocked after usage reached 222,266 input / 11,577 output tokens in twelve calls.
Reassessment and updated advisory remain unproven. No runtime changes, merge or deployment.
See [report](../reports/capability-full-flow-20260916.md).

Updated 2026-09-16 (capability phase isolation): the identity-corrected live run produced observed
State, but its first frontier already included corrections because all records shared a frozen
import time and planner ordering used event IDs. Stopped during invocation seven; six completed
calls reported 110,512 input / 4,246 output tokens, with interrupted-call usage unknown. The harness
and advisory regression now import corrections only after initial advisory/replay; both pass
provider-free. This supersedes the old fixture's before/after proof claim. Live rerun remains open.
See [report](../reports/capability-full-flow-20260916.md).

Updated 2026-09-16 (capability full-flow attempt): classified missing-Evidence-metadata failures
now terminate native provider processes before returning repair feedback. All 59 focused tests
pass, plus two scripted full-flow controls. The live run stopped at initial Learning: ambiguous
C1/launches ownership yielded no observed State and no capability. Eight calls reported 178,902
input and 3,831 output tokens. The fixture now explicitly identifies its subject; that correction
is provider-free only. No merge/deployment. See [report](../reports/capability-full-flow-20260916.md).

Updated 2026-09-16 (capability live probes): all four frozen stateless Learning cases passed on
`gpt-5.6-sol` / medium after per-process transport overrides disabled WebSockets and HTTP/stream
retries. Manual review confirmed attribution, event grouping, weak/high confidence and ability
versus temporary availability/scope. Four calls reported 52,278 input and 5,695 output tokens;
prior failed-attempt usage remains unknown. This is supplied-State reasoning proof, not live
source-to-answer or deployment proof. See the [report](../reports/capability-adversarial-20260916.md).

Updated 2026-09-16 (capability adversarial follow-up): five additional admission checks passed.
A capped stateless live Learning attempt stopped on its first invocation after a WebSocket
connection reset and the 90-second deadline. No model answer or token usage was returned; the
four-case semantic qualification remains inconclusive. No database/runtime changes or retry
campaign. See the [follow-up report](../reports/capability-adversarial-20260916.md).

Updated 2026-09-16 (localized capability branch): `codex/localized-capability-state` adds optional
Learning-owned strength/confidence to existing State, with versioned history and normal discovery/
QA. A focused 33-test provider-free selection passed, including source ingestion, five-batch
Learning, an explicit Goal-linked advisory, confidence-only revision, replay and access rechecks.
No new worker/service or action authority. One forward migration is applied only to test databases.
No full suite, live-model capability proof or deployment is claimed. See the
[capability implementation report](../reports/localized-capability-state-20260916.md).


Updated 2026-09-16: Goal backend and authenticated local host are integrated into main. User-delegated
selection produced an internal Fyralis project pilot using eight original development records.
Automatic source ingestion, authenticated Goal creation, actual Search, a reviewed first gap and
three supporting inquiries worked. The follow-up stopped on an API-source native-type defect;
the native-source projection defect is repaired with 17 focused checks, while automatic reassessment
and final replay remain live-unqualified. The campaign stopped after six calls
and 710,024 input tokens, including an in-flight ceiling overshoot. A scoped loopback API is running
with model transport disabled by its one-byte allowance; its cached gap is correctly withheld after
processing coverage changed. Existing company/legacy databases remain untouched. See the
[internal pilot report](../reports/goal-internal-pilot-20260916.md) for failures, repairs, receipts and
[operator runbook](../runbooks/goal-api-local-v1.md) for the host boundary. No external customer,
source-account capture, recurring worker or production readiness is established.


Updated 2026-09-16 for the declared Goal implementation on isolated branch `codex/goal-layer`,
based on verified local main `17783168`. The underlying 56-item cleanup remains the baseline;
its historical 1,890-test result is preserved below in the journey, not attributed to this branch.
The Goal change is additive and explicitly selected. Existing company databases and main are
unchanged. Qualification and exact candidate-byte limits are recorded in
[Goal implementation report](../reports/goal-layer-20260916.md). The frozen full suite passed 2,004
tests; a final narrow recovery repair passed 182 affected-path checks. The report preserves the
exact before/after proof boundary and code manifests.

Explicit authenticated user declarations are also available through `app.goal_declarations.create`
and a mountable `POST /goals` ASGI adapter. They preserve user wording as original Evidence and
create canonical Goals without model inference. The host must supply authentication and an
owner-specific declaration authorizer; the default denies writes. See the separate
[external declaration report](../reports/goal-declarations-20260916.md) for its newer proof boundary.

The Goal-gap backend is implemented under the approved
[plan](../plans/fyralis-v1-goal-gap.md): scoped released assessments, history/freshness, independent
refresh, supporting inquiries and authenticated factual replies. Bounded qualification completed: the final live source-to-recovery scenario passed, including
actual Search, two inquiry resolutions, automatic reassessment and zero-call replay. Earlier semantic
and native-protocol failures are preserved; broad regression and post-fix proof remain separately
identified in the report.
Existing Goal proof above predates the extension. See the
[gap implementation report](../reports/goal-gap-implementation-20260916.md) for current evidence.

## Architecture and selected flow

Source adapters normalize immutable Evidence. Identity establishes governed Objects. Assimilation
uses authorized Retrieval/Search to revise independent Object State questions. Scientific Learning
uses observed State history and original Evidence; answered questions pass final citation/access
checks. State is derived orientation, never independent source authority.

An explicitly selected declared Goal capability records continuing desired outcomes separately
from State's forecasts, commitments, progress and outcomes. Immutable Goal versions carry complete
Evidence support and stable Object ownership. One existing conversation proposes both; a rejected
Goal does not discard valid State. Goal questions use normal Search/citation release and warn about
authorized rejected processing. `scripts/run_current.py ... --goals` selects this capability;
normal State-only defaults remain unchanged. Bounded catalog/history lookup uses the same gateway;
selected QA compares target history with State source discovery. An explicit reviewed adoption API
closes only selected duplicate target entries. Goal does not grant authority to act for its owner.

`app/compose.py` owns runtime wiring. `providers` owns transport and budgeting; `semantic_loop` owns
review/admission/writing. Evaluation and CompanyYear tooling are outside the installed package.
The legacy incremental Learning engine and its provider call are retired. No historical adapter
imports, alternate migration-order support, or private legacy transition forwarding is maintained.

Current source snapshots use reviewed/provider grounding and readiness gates. Shared automatic
identity/State conversation is implemented but real-account adoption still requires its own proof.
The background worker remains independent at five completed batches. The supported command explicitly selects standalone frontier/seed Learning; continuous native
Learning remains experimental pending its separate activation proof. `scripts/run_current.py`
inspects the resolved selection and executes shared assimilation or independent Learning.

## Current boundaries

- The earlier mechanical cleanup is complete; Goal is a separately authorized feature addition.
- Historical receipt/SQL bytes remain evidence. Existing databases are untouched by this cleanup.
- Current invocation accounting measures transport bytes and reported tokens; allowances apply
  before each physical call. An in-flight call may exceed the remainder.
- Optional vector discovery is an exact streamed scan capped at 4,096 authorized historical
  candidates; oversized requests fail before embeddings. No approximate index is claimed.
- Composition validates provider-aware semantic/workflow leases; expired-owner fences remain.
- Scoped failed Learning inspection/resume preserves prior failures and refuses indeterminate work.
- The baseline cleanup gate passed from an isolated checkout without ignored artifacts or old Git
  history. Current Goal candidate verification is recorded in its separate closeout receipt.
- State review regrouping remains explicitly deferred. Prompt/semantic-policy experiments must be
  separated from mechanical cleanup and qualified against preserved controls.
- Current tests require PostgreSQL; retained evaluation fixtures are a separate optional gate.

- Goal qualification is bounded to declared pursuits. Inferred intent, automatic broad activation,
  full-company target-State migration, privileged correction of hidden predecessors and action
  execution are outside this release. Existing target-bearing State/history remains preserved.
- New migrations `043_goals.sql`, `044_goal_rejection_scope.sql` and `045_goal_lookup_receipts.sql` append to the unchanged historical
  bundle. Only dedicated test/pilot databases were migrated here. Prior failed receipts remain evidence.
- Read-only Goal warnings require current visibility of their complete recorded input scope, not
  merely a public trigger. No warning is inferred from private processing metadata.

## Navigation

Read the relevant plan before edits, then consult only the dated records needed for that change:
[decisions](decisions.md), [deferrals](todo.md), [engineering lessons](learnings.md), and
[implementation history](journey.md). Completed work: [cleanup lifecycle](../plans/fyralis-v1-core-cleanup-20260916.md).
The full history remains searchable and unchanged outside appended/current-position updates.
