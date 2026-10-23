# Alpen latency correction

## What changed

1. State heads, aliases and entry versions are read in groups. Historical effects
   share hydrated entry versions within the existing read transaction. Membership,
   ordering, extended support, visibility and snapshot rules remain enforced.
2. Retained-entry stabilization now reprojects one freshly authorized State view,
   rather than rebuilding the graph on each iteration. The next tool call reads
   and authorizes again; there is no cross-call authorization cache.
3. Native Goal handle parsing uses the latest issued model view. The host still
   validates the lookup and refreshes context, including newly issued handles.
4. New Search snapshots use compiler v8: unambiguous names in the question provide
   soft Object guidance. The entire visible catalog no longer supplies an
   all-Object intersection or arbitrary first Object. Hard scopes and broad
   lexical recall remain. Frozen v7 work retains its original versioned behavior.
5. Lexical SQL materializes only the needed identifiers, ordering columns and
   text vector, and reuses that vector for ranking. It no longer materializes
   entire Evidence rows or computes the rank vector twice.

## Measured proof

Read-only comparisons against baseline `a7bf72cb`, using preserved V29/V30
databases and the same frozen bootstrap context. Initial bootstrap selection is
outside these State timings; authorization, State reads and rendering are inside.

| State preparation | Before | After | SQL statements before → after |
| --- | ---: | ---: | ---: |
| Batch 109 | 21.49 s | 5.70 s | 8,578 → 386 |
| Batch 116 | 26.62 s | 6.93 s | 10,356 → 472 |

Both complete rendered-view digests match, excluding only the intentional compiler
version field. State preparation is approximately 74% faster and executes about
95% fewer SQL statements in these cases.

The separate lexical SQL comparison also matches complete Search-result digests:

| Same-compiler Search replay | Before SQL change | After |
| --- | ---: | ---: |
| Batch 116, v8 | 9.96 s | 6.53 s |
| Batch 109, frozen v7 | 6.79 s | 4.78 s |

The anchor change reduced batch 109's Object-posting queries from 252 to 6 and
removed its posting-window omission. It intentionally changed delivered candidate
membership. Before the SQL optimization, this sample became slower (7.81 → 10.68 s)
despite fewer queries. Removing an empty path and searching genuinely named
Objects does not itself guarantee lower latency. No relevance or model-answer
quality claim is made from these counts.

Measurements and runnable diagnostic scripts are in
`artifacts/alpen-retrieval-latency-20260929`. SQL read-only mode prevents writes;
no provider call was made. The databases contain later completed work but all
reads use the saved request cutoffs. Timings are local samples, not an SLA.

## Verification and limits

Passing focused runs cover the full Retrieval suite; State loading, history,
support, access and pending Learning projection; native Goal lookup and MCP
delivery; shared-batch identity, State readiness, atomic validation, revocation
and recovery. Added controls check constant grouped-read query counts, exact
membership/order, repeated history versions, unknown/duplicate memberships,
catalog-size invariance, ambiguous names, new and frozen compiler versions,
and one authorized State read per preparation. Ruff, scoped mypy, architecture
and public-contract checks pass.

This does not measure end-to-end live-model latency or certify retrieval recall.
Model effort, prompt budgets, output contracts and semantic admission were not
weakened. The remaining provider time includes model/service work and cannot be
fully attributed from the saved telemetry. Alpen V30 and the heartbeat remain
paused, with batch 118 last complete and batch 119 unpublished.

## Lifecycle closeout

Removed: repeated per-owner/per-history hydration, repeated graph reads for
retention, a Goal-parser-only State rebuild, whole-catalog anchors for new
Searches, and duplicate lexical vector construction/full-row materialization.
No migrations, index, worker, configuration knob or persistent schema was added.
The public snapshot changes only the compiler default to v8. Old receipts,
databases and bundles are preserved. Retrieval owns the sole remaining cleanup:
retire frozen v7 compilation after no runnable v7 snapshot remains, as recorded
in `todo.md`. Current, journey, decision and lesson records document the change.
