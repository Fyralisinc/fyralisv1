# Accumulated Product Search fit — 2026-11-01

Requirement: optional Search must fit the complete accumulated next input through actual provider
preflight, without making the model guess packet sizes or weakening complete-original reads,
fresh authorization, hard context limits, journals or correction controls.

The first sizing repair tested one Search. The new live comparison performs two: the first leaves
a 91,961-character prompt,99,176including its schema. The second result is too large after the
arbitrary four local fit attempts. Returning correction feedback grows the already crowded input
and causes terminal preflight failure before another model can correct it. The repeated family is
whole-packet accounting across consecutive operations, missed by a one-operation success gate.

A read-only replay reconstructs the first native Search from its stored request and verifies the
exact saved result digest and byte-identical second model prompt. The original fit sizes are
121,019→111,679→103,850→104,498against100,000. Sizes are not monotonically proportional to the
retrieval budget because complete records and metadata change together. Three further existing
halvings produce102,279→100,543→99,150. The implemented fixed code reproduces the final fit in12.308s,
zero model calls and no database writes. A forbidden runner stops before native journal mutation.

Small implementation: remove the four-attempt cutoff in `SemanticLoop._search`. Each failed
optional fit strictly halves the retrieval character allowance until actual provider preflight
accepts or the existing256-character minimum is reached. The finite initial allowance bounds the
work logarithmically; the40k configured case can make at most nine attempts. Exact original reads
still reject immediately when a complete source cannot fit. Non-Product and inline paths still
perform their original single retrieval; no extra model pass, truncation, setting or abstraction.

Affected paths: Product Search response→native authorized retrieval/exposure→complete prospective
turn/preflight→admitted Search journal→next turn/release→fresh saved replay. Preserve admission,
anchors, source completeness, actual admitted budget/result, privacy and frozen cutoffs. Add a
consecutive-Search regression with a configurable80k result allowance, more than four local fit
attempts, no model correction, cited partial Answer with explicit missing coverage and exact
authorized replay. Retain the earlier one-Search assertions. Anchors remain exact within each
Search's fit attempts; a subsequent independent Search legitimately gains newly issued anchors.

Executed proof: initial hydration and the original one-Search case pass, then the new two-Search
publication/replay case passes after correcting that fixture's cross-Search anchor assumption.
Same-data preparation above passes through the implemented source. Scoped Ruff/whitespace pass.
All71consolidation obligations remain;16whole-file runtime witnesses have an explicit two-line
source preservation review. No schema, migration, provider/configuration, UI, Learning, worker,
budget or human-pause change. Old runtimes and failed requests remain versioned evidence.

The original live failure is41.519s wall/15.482s host, two calls and no released Answer. This
provider-free repair is not a live successful consecutive-Search or latency-preservation claim.
An input that cannot fit even minimum optional metadata still fails closed. Remaining two calls
use fresh request IDs and a new immutable runtime on the same ledger/data, with no automatic
reprocessing of the successful source or Goal. No reviewer, browser, new Alpen export batch or
company database copy. Public app stays running. Broad live recall, quoted-history Goal switching,
ordinary unrestricted comparison, substantial Source/Goal latency and production operation remain
unqualified; bounded supplied-original answers must be reported separately.
