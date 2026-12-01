# Alpen: four latency improvements

Baseline: local main `87dc0c5a102b865924464a23563fe8696c880b99`.
Implementation developed in parallel and verified in the planned order. Alpen
V30 and its monitor remain paused; no provider calls or model-answer reviews.

## 1. One preparation per tool operation

Goal lookup now returns its page results and freshly authorized, updated turn in
one in-process result. Shared-session receipts and retained handles are durable
before delivery. The provider projects that turn directly; MCP does not rebuild
it. Search uses actual issued Evidence handles for delivery bookkeeping instead
of constructing an extra State view. Automatic passage reads consume the same
prepared payload as their context delta, including groups exceeding eight reads.
Explicit subsequent read_evidence and lookup operations still authorize afresh.

Saved read-only Goal operation comparisons include lookup plus context refresh:

| Saved batch | Before | After | SQL statements |
| --- | ---: | ---: | ---: |
| 109 | 10.36 s | 4.38 s | 762 → 361 |
| 116 | 14.04 s | 5.05 s | 925 → 439 |

Complete Goal-result and refreshed-turn digests match. These local samples show
58–64% less wall time for this operation, not for a complete live batch.

## 2. Discover owners before hydrating State

The retired load_referenced_active contract hydrated partial State during every
graph hop. discover_referenced_active returns authorized owner IDs using the
same frozen head/relationship predicates and full support ancestry/access checks.
Visited owners are excluded on later hops. Each related owner's complete visible
State is loaded once after traversal. No discovery depth or semantic budget was cut.

Saved complete turn digests match for batches 109 and 116. SQL counts fell from
386 to 366 and 472 to 447. Timings were 8.46 → 5.43 seconds and 7.55 → 7.76 seconds;
these samples do not establish a consistent standalone wall-time improvement.
The larger reduction above comes from eliminating repeated preparation in a Goal
operation. Component readings and measurements can vary with concurrent local load.

## 3. Batch independent Goal reads

Shared native and staged identity sessions accept
`query: {"queries": [query, ...]}` for one to eight independent scopes. Every member
binds to already issued handles/cursors before execution. One prepared State view
serves the batch. Results stay ordered, each query retains its own receipt and
budget charge, and all receipts persist together before delivery. If a member
fails, the operation delivers no partial pages and saves no new receipts. Dependent
pagination still waits for its preceding page. Existing single-query calls remain
the valid interface for ordinary semantic sessions and are supported in shared ones.

Three mixed owner/Object/history queries produce exactly the same receipts, results
and final turn as their sequential equivalents, using one preparation instead of
three. This proves the host/tool mechanism; actual live-model tool selection and
its round-trip savings have not been measured.

## 4. Smaller input and mechanical output

The native input declares defaults once for repeated empty aliases, empty State
lists, direct write scope and empty/null metadata. All Objects, source contents,
State answers, Goals, qualifications and nondefault exceptions remain. Deltas
explicitly clear a previous exception when it returns to its declared default.
Local repair fragments keep explicit fields because they do not carry the full
default table. The native output omits operation-fixed `decision: current` and
`finish: true`; deterministic expansion restores them before canonical validation.
Explicit unaffected decisions and every semantic choice remain model-authored.

| Saved packet | Before | After | Reduction |
| --- | ---: | ---: | ---: |
| 109 input JSON | 127,104 characters | 112,857 | 11.2% |
| 116 input JSON | 135,474 characters | 118,838 | 12.3% |

Restoring declared defaults yields exact original packet equality. These are input
JSON sizes, excluding policy and identity-source sections, not token counts or
whole-prompt percentages. A synthetic 20-row support output shrank from 1,715 to
1,281 characters and expands identically; this is not a measured live output saving.

## Verification and lifecycle

338 focused tests passed: 336 in the combined run and two strict-wire fixture
updates in a focused rerun. Ruff, scoped mypy (10 source files), architecture
and public-contract checks pass. The first combined run exposed only two test
responses still supplying the now-omitted fixed output fields; fixtures were
aligned with the live schema and both passed.

Focused PostgreSQL and native-tool regressions cover graph cycles and late entries,
grounded/contextual paths, inherited support, visibility, snapshots, duplicate
hydration, mixed Goal scopes, rejected members, persistence failure, revocation,
recovery, automatic passage delivery and compact wire round-trips. Static checks
cover changed modules, architecture boundaries and public contract snapshots.

Removed: partial State graph hydration and its old API, duplicate preparation for
Goal refresh and Search bookkeeping, automatic-passage re-preparation, repeated
default metadata, and two fixed output fields. The prepared result is an in-process
Python API only; there is no stored shape change, migration, new setting, worker,
index, cross-operation authorization cache or model/effort change.

Preserved: old expanded proposal replay, canonical schemas/receipts, frozen v7
Search compatibility, all historical bundles/databases, full semantic validation,
current access checks, and the paused run. Single-query calls and explicit local
repair fragments remain necessary active interfaces, not deprecated duplicate
implementations. No new cleanup is deferred; the existing v7 retirement TODO is
unchanged. Current, journey, decision and lesson records were updated.

Proof scripts and exact metadata are in
`artifacts/alpen-latency-four-steps-20260930`. New live end-to-end latency, model
behavior with the compact packet, and semantic quality remain unmeasured.
