# Dominant Learning latency: current native paths and end-to-end multipliers

## Finding

The central host bottleneck is **repeated fresh validation of a large, inherited input graph for small delivery steps**. Source membership resolution, receipt/body verification and historical identity/reference reconstruction make each check expensive. Serial model/tool exchanges and additional contacts multiply that expense.

The repaired build still spends about **5.5s on one warm native authorization**. An actual registered SDK paging replay spends **17.00 of17.79s** authorizing three pages; projecting the material takes **0.008s**. This is a useful target with measured ownership, rather than a claim that JSON formatting or repository size explains the delay.

This investigation changes no application code, policy, settings, budgets or native records. It makes no model call, reviewer invocation, database copy, recovery or promotion. All database connections are explicitly READ ONLY; provider/subprocess dispatch is forbidden inside probes. The original pilot/OID608569204 remains held at ACK2880/033unknown1. Later Alpen stays paused.

## Three evidence scopes, kept separate

| Scope | What it establishes | Limit |
| --- | --- | --- |
| Forty saved successful live contacts on frozen27 |221.21s/contact:31.38outsideCLI,49.60observed tool/callback union,140.23insideCLI outside those observed spans; average17.75tool calls | Historical live evidence. The140.23s includes model, scheduling, transport and CLI activity; not pure inference. Client spans are poll-quantized. |
| Qualified current29r1 committed saved010 operation |35.588s host,13native calls,24committed writes, complete saved outcome/support parity | Scripted provider, older after1280 workload. It does not measure current live model speed or the later96-context shape. The approved proof copy is retired. |
| New native read-only before/current/control probes and SDK paging | Current source-bound96/97-context graphs; exact SQL families, call tree and fresh-page amplification | Real authorization owners and retained data; scripted paging callback. No new work claim, semantic result or full current live contact. Cold means empty application receipt cache, not cleared OS/PostgreSQL buffers. |

Timings from these scopes are not added into a predicted contact time. Source/runtime pins, same saved context digests, original profile/snapshot and graph counts bind the comparisons. Existing complete-operation evidence is reused; its committed effects are not rerun on the pilot.

## 1. Where the current complete host operation spends time

The qualified35.588s operation breaks down as follows:

| Complete stage | Wall |
| --- | ---: |
| Admission/setup, including SDK setup/dispatch residual |0.121s|
| Native preparation and material delivery |20.120s|
| Explicit reads/lookups |3.278s|
| Capability publication |5.020s|
| Research submission/save |5.901s|
| Handoff/finalization/independent readback |1.148s|

Preparation/delivery consumes56.5%; publication plus submission another30.7%. SQL execute counters sum29.206s, but this is nested inside these stages and must not be added to them or to process CPU.

The native tool trace is more revealing than the raw call count:

- Native preflight/worker work before the scripted provider:9.436s.
- First prepared page:0.486s. Four following preparation/continuation/restore calls:2.447,2.638,2.497and2.616s.
- Three selected material reads:0.027,0.024and0.014s.
- Capability read:2.416s; two Inquiry lookups:0.402and0.395s.
- Publication:5.020s; final submission:5.901s.

Small selected-record reads are already cheap. Preparation/page authorization and durable semantic boundaries are the expensive host path. The fixed workload intentionally includes two explicit restores; this does not establish that every live restore is avoidable.

## 2. Core amplification:12 capability views bring96 historical contexts

On the later after2880Q2, the direct context has12capability views, two Search rounds and **zero direct original-source pages**. Fresh authorization nevertheless traverses:

| Current native graph | Count |
| --- | ---: |
| Distinct question IDs reached, including the current question |96|
| Context visits, including repeated reachability |172|
| Recorded parent/child context edges |362|
| Maximum context depth |10|
| Inherited source locators resolved |47|
| Replayed source-page slices in diagnostic profile |74|

Counts are keyed by question/seed ID, not every serialized version of one context. A second retained question, after2624Q4, reaches97question IDs,178visits,374recorded edges and depth9. Its root has16capability views and six direct source pages. The same large inherited graph is therefore not specific to one question.

The causal code path is:

```mermaid
flowchart LR
    P[Next material page] --> M[Registered MCP page authorization]
    M --> N[Native authorize_view]
    N --> C[Current capability views]
    C --> B[Publication request, context and conversation prefix]
    B --> H[Earlier question contexts and capability views]
    H --> U[Existing scoped input union]
    U --> S[Source membership and current visibility]
    U --> R[Receipt body hashes and records]
    U --> I[State, identity, Inquiry and Goal checks]
    S --> D[Deliver page]
    R --> D
    I --> D
    D --> P
```

`scientific_learning.py::_authorize_capability_basis` reconstructs the publication's request, its context, earlier questions in `conversation_prefix` and optional discovery. The prepared callback calls `_authorize_learning_contexts` over that input. Those contexts contain earlier `capability_context` views, so `capability_store.py::_get/authorize_views` recursively validates their inputs too.

This is **input provenance**, not just the observations cited by the final capability. Current policy requires the complete influencing input, including uncited members. We have not proved those ancestors irrelevant or authorized dropping them.

There is already a per-boundary deduplicating collector and a pure verified-receipt cache. They reduce repeated work inside one check. They do not keep permission decisions valid across later pages, model waits or publication. The expensive graph is collected and freshly checked again at the next boundary.

## 3. What the latest optimization actually changed

Serial before/current/control on the exact same after2880Q2 saved digest and graph:

| Per native authorization | Baseline27 | Current29r1 | Control27 |
| --- | ---: | ---: | ---: |
| New application-cache instance |13.191s|10.898s|12.252s|
| Warm cache, fresh permissions |6.805s|5.496s|7.172s|
| Warm SQL statements |362|224|362|
| Warm connections |148|56|148|
| Distinct contexts / edges |96/362|96/362|96/362|

The newer batching helps this larger path:138fewerSQL statements and92fewerconnections. It preserves the same graph. Current warm authorization for the second97-context shape is5.450s.

This is a bounded paired observation, not a statistical production result. The first-use penalty combines receipt reconstruction, parsing, wide reads and cache state; subtracting warm from cold does not isolate pure graph CPU.

## 4. Dominant work inside one current fresh authorization

The diagnostic call-tree replay takes5.428s. The following are **exclusive** selected-owner times: their full table in `diagnosis.json` reconciles to5.42839s. Recursive inclusive values are not summed.

| Exclusive owner/work | Time | Meaning |
| --- | ---: | --- |
| `_exact_source_reads` |1.266s|47locator resolutions,141SQL statements|
| Historical `_expose_many` |1.246s|Rebuild authorized source/State/identity/reference context|
| `_prime_receipt_stamps` |0.756s|Fresh actual-body record/publication fingerprints|
| Native `_authorize_learning_contexts` own work |0.754s|Graph/union bookkeeping and unwrapped checks, including Inquiry/Goal work; not all pure graph CPU|
| `_verified_receipt` own work |0.430s|Remaining wide receipt fetch/validation/preparation|
| `_authorize_learning_state_versions` |0.316s|Current State support visibility|
| Capability `_get` own work |0.313s|Per-reference traversal/scoping outside measured descendants|

Lower-cost selected owners account for the rest. These diagnostic times differ slightly from unprofiled warm timing and are not a second additive cost layer.

### A. Source resolution is still an N-by-three SQL path

`PostgresRetrieval.reauthorize_source_pages` now shares a fresh transaction/snapshot and the final current-membership check. Inside it, `_resolve_source_read` still invokes `_exact_source_reads` once per distinct locator.

For47locators, the warm probe executes:

| Query family | Executions | Execute plus fetch |
| --- | ---: | ---: |
| Broad source candidates |47|0.934s|
| Registered document root/section scope |47|0.228s|
| Source family expansion |47|0.118s|
| Total |141|1.280s|

A representative direct-source candidate plan takes18.863ms and scans28,935Evidence rows to return one, filtering28,934. It also scans1,609document-revision rows. The Evidence scan reports5,524shared-buffer hits and zero shared reads. This sample demonstrates repeated broad logical scanning, not a disk-bound lookup. It does **not** prove every one of47queries scans that many rows.

The query combines exact locator matching, Notion aliases, issue-key normalization and registered document-root/section lookup in one OR/EXISTS shape. Its general lookup shape is used repeatedly even when the retained reader is checking a known exact source. Any replacement must retain the complete candidate union, cross-source ambiguity rejection, exact-section boundaries and current visibility; returning the first exact hit could silently lose those protections.

### B. Cached receipts still require costly fresh wide-body checks

The warm operation performs one stamp query for88requested references/64publication rows. Its observed cost is0.678s; the separate representative plan takes767.078ms. It serializes and hashes publication request, context, records and conversation prefix, and reports6,998shared-buffer reads at the wide receipt CTE in that plan. Buffer misses do not by themselves prove physical disk latency.

The trace contains1,549`_prime_receipt_stamps` invocations but only one stamp SQL batch; existing within-boundary deduplication is working. There are also13wide receipt reads costing0.441s in the unprofiled warm check, and13basis-preparation calls in the diagnostic profile. The second question has15wide reads. Thus “cache warm” does not mean all reconstruction is gone.

The64-entry cache is visible, but **its size alone is not a proved cause** of the remaining misses. No eviction-cause experiment was performed. Blindly increasing it would be another unqualified optimization.

These body fingerprints protect against changed actual input/record bytes, not merely a stored digest or row count. A faster implementation must preserve actual-body mutation detection and fresh authority.

### C. Historical re-exposure also repeats identity and binding work

`_authorize_source_contexts → expose_historical → _expose_many → _load_candidate_state` spends about1.35s inclusive in the diagnostic check. Inside it, the Python profile records2,810`_representative_object_id` calls and0.557s in repeated representative walks, reached from reference-record reconstruction. Four identity-family queries cost about0.46s across the check.

These measurements overlap with the exclusive table above. They identify a secondary computational target at the existing retrieval/identity owner, not an additional amount to add to5.428s. A per-read work-count comparison is needed before claiming a particular memoization or merge-lineage change helps.

## 5. Repetition across three actual SDK pages dominates page delivery

Using the unchanged registered MCP paging engine and the actual current native completed-context authorizer on after2624Q4:

| SDK boundary | Fresh authorization | SQL |
| --- | ---: | ---: |
| Initial restore |5.831s|226|
| Continuation page |5.413s|226|
| Continuation page |5.758s|228|
| Total authorization |**17.001s**|680|

The232,860-character projected view is delivered in three pages. Complete SDK wall is17.789s;95.6%is measured native authorization. Pure projection takes0.0083s. Each check traverses the same97contexts again. The initial cold preparation12.455s is measured separately and excluded from page wall.

This probe uses a scripted preparation callback for an already completed context. It proves the registered page/authorization mechanism, not new Learning issuance, a new semantic result or live model behavior.

Actual current wiring is explicit:

1. `codex_search_mcp.py::_read_material_page` calls `_material_authorize` before emitting an issued continuation.
2. `codex_cli.py::authorize_material_page` resolves the exact saved binding and invokes `question.authorize_view(saved)`.
3. Native `authorize_view` invokes `_authorize_resumed_learning_context`, which rebuilds/checks the full input closure.
4. Page slices themselves can reuse their already-issued bodies; `_read_resolved_source_page` takes only0.0025s across74slices in the diagnostic profile. That reuse is working. Full membership and current rights remain the costly part.

There is also repeated resume admission: `run_pass_with_tools` authorizes saved checkpoint contexts at line1647, and resumed question preparation authorizes its context again at line2114. The code establishes this repeated boundary; the full committed9.436s pre-provider interval does not separately time the two calls. They cannot simply be removed as duplicates without proving their transition/freshness obligations equivalent.

## 6. The larger end-to-end multiplier remains serial interaction

Historical successful contacts average17.75tool calls. The saved observation-time gap before a tool averages7.78s. Four selected questions plus continuation take4–6contacts and14.83–23.15minutes per complete64-transition frontier in that sample. Standalone code settles one pending question per contact, so every next question starts another CLI/MCP/delivery session.

Eight of40successful contacts settle no question, consuming32.54minutes in total. Some save useful investigation progress; that is not all wasted time. Five final submissions arrive with no work time left. Earlier late eligibility/correction errors precede some extra contacts. The repaired interface addresses known error shapes, but there is no new live evidence establishing how many contacts it prevents.

The140.23s/contact residual is the largest observed live bucket. It cannot be split reliably into inference, queueing, local CLI or network from saved receipts. Host-only speedup cannot establish that this bucket is faster.

## Ranked repair targets supported by the evidence

| Priority | Existing owner | Smallest target | Required preservation / measurement |
| --- | --- | --- | --- |
|1|Native input authorization / capability store|Avoid rebuilding and walking broad immutable input structure at every delivery while refreshing authority over its exact complete union. Build on the existing pure receipt plans and collector; do not add a parallel planner.|Actual-body mutation invalidation, tenant/principal/snapshot/purpose, uncited/transitive withdrawal, failed-transaction clearing; measure the current large-graph complete path.|
|2|Retrieval exact-source resolver|Make the47logical lookups set-based and index-friendly, preserving all matching branches, rather than141separate broad queries.|Same root/section/comment/alias memberships, ambiguity and current access; no larger model budget or cited-only shortcut. Query counts alone are insufficient.|
|3|Native preparation and publication interfaces|Determine which repeated preflight/preview checks can share immutable preparation within their actual boundary; preserve final fresh read/write fences.|Instrument each admission/preview/publication/submit separately through the whole native operation, including commits. Do not remove freshness checks by inference.|
|4|Provider/material protocol|Remove demonstrably redundant restores/lookup exchanges; retain coverage and receiver-loss recovery.|Same semantics, material limits, effort and authority; actual model/transport/host spans and successful correction/continuation. No unsupported claim every tool or question is unnecessary.|
|5|Retrieval identity/reference preparation|Bound repeated representative walks and wide reconstruction within the fresh read.|Exact canonical identity, scope and result parity; quantify saved work before introducing another cache.|

Required authorization is not synonymous with the current expensive implementation. Conversely, a graph edge is not safe to delete just because its validation is slow. The dominant avoidable mechanism to target is the repeated **discovery/reconstruction and query shape** around fresh checks; permissions themselves must remain fresh.

## Proof and limits

Public diagnostic receipts are under `artifacts/learning-dominant-latency-investigation-20261106/`: before/current/control profiles, reconciled `diagnosis.json`, Python profile and actual SDK page receipt. Representative bound query plans remain private under the retained qualification root. A first SDK launch used the wrong working directory and failed before any DB/model operation; that failure is retained, then the existing working page harness was adapted.

No application test suite is rerun for this read-only diagnosis. Validation is actual native read execution, SQL-write/provider refusal, source/snapshot/profile/digest custody, paired graph counts, exclusive-time reconciliation, original ledger/settings/process preservation and document/scoped-diff checks.

Still unproved: the live inference/provider/network/CLI split; query-by-query live commit/WAL/lock attribution across all phases; necessity of every model round trip; semantic effects and speed of proposed fixes; and sustained production latency. Full committed publication/save timing is reused from its completed approved proof, not recreated by a read-only or forced-rollback substitute. The original capacity hold and unfinished integrated backlog/fresh111/GoalAsk proof remain unchanged.
