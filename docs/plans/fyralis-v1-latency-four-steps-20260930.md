# Alpen latency: four ordered changes

## Authorization and sequence

Implement the four remaining optimizations in order, with independent development
in parallel. Keep Alpen V30 and its automation paused. Do not invoke providers or
inspect model answers; use saved input metadata, read-only replay and synthetic
behavioral controls. Integrate and verify each step before closing the next.

1. Reuse one freshly authorized preparation within a tool operation; eliminate
   State reconstruction used solely for Search delivery bookkeeping.
2. Discover reachable State owners without hydrating their full content at each
   hop, then hydrate once, preserving visibility and complete discovery.
3. Batch independent scoped Goal lookups in one tool interaction, retaining each
   query's scope, receipt, page and coverage. Keep dependent pagination sequential.
4. Reduce redundant model input and mechanical output without dropping source
   meaning, cross-source context, citations or semantic decisions.

## Lifecycle inventory before implementation

| Category | Added / modified / retired / preserved |
| --- | --- |
| Runtime | Modify shared identity preparation, State discovery and Goal tool dispatch. Remove duplicate reads and projections. Preserve per-operation authorization, recovery and admission. |
| Contracts | Add a bounded batch Goal tool envelope where needed; keep single-query callers working. Simplify only mechanically recoverable wire fields and duplicate input metadata. Canonical semantic contracts remain authoritative. |
| Persistence / migrations | No new database schema, migration, cache, background worker or persistent projection. Preserve all historical receipts and bundles. |
| Configuration | No new settings, budget cuts, model/effort changes or weakened validation. |
| Tests / proof | Add equivalence, access, mixed-scope batch, failure/recovery and wire round-trip controls. Record provider-free timings and input/output sizes separately from unmeasured live latency and quality. |
| Documentation | Update plan, report, current position, journey and material decisions/lessons; TODO only for meaningful cleanup or previously tracked work completion. |

Reuse is limited to an operation, never an authorization cache between calls.
Any compatibility shape must have a named consumer and removal condition; do not
leave a second active architecture. Inspect all affected producers and consumers
before closing. Preserve the existing explicit frozen v7 Search compatibility.

## Gates

Steps 1 and 2 require identical saved rendered context plus focused authorization,
graph-cycle, support-visibility and recovery controls. Step 3 requires equivalent
ordered individual results and durable receipts, one refresh per batch, bounded
input, and defined partial-failure behavior. Step 4 requires lossless recovery of
removed mechanical fields and preservation of all semantic/source text; a live
quality or end-to-end speedup claim is outside this provider-free work.
