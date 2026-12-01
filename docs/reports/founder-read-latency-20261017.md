# Saved Goal reading latency — 2026-10-17

## Result

Published a bounded backend improvement to the existing Alpen preview on port5176. The same saved
company data arrives faster; no frontend content, personal relevance or company facts were authored.
Actual authenticated HTTP samples measured the first20 Goal cards at **5.90 -> 3.31 seconds**, the
next frozen page at **5.57 -> 3.19 seconds**, and audit Focus at **11.58 -> 9.14 seconds**. These are
local single before/after samples, not a production percentile or a controlled user study. The
remaining delays are still too long for a frequently used founder command center.

## Requirement -> affected paths -> executed proof -> gaps

| Requirement | Existing affected paths and change | Executed proof | Remaining limit |
| --- | --- | --- | --- |
| Read saved cards without unused detail work | Company projection/review -> GoalGapService.get: omit connection expansion only for assessment-only consumers; default/detail reads retain it | Native product HTTP checks confirm cards omit the connection callback while Focus still invokes it; cursor, authorization, no-acquisition and no-State-history controls pass. Actual first and second page payloads match before/after. | Whole-catalog paging and repeated per-Goal checks remain. |
| Avoid redundant reads for an empty graph | GoalGraphService -> PostgresGoalGraphStore.load: authorize requested Goal and readable consolidation family, then finish when there are no edges | Empty/missing/hidden endpoints, nonempty graph and consolidated graph checks pass, including rejected self-dependency -> explicit correction -> successful consolidation/read. | Nonempty graph canonicalization remains unchanged; no graph cache or batch API added. |
| Read current recommendations without two complete authorization passes | GoalNextService.read -> current authorization first; historical fallback only after freshness failure; all saved closure checks remain | Current read succeeds with one current pass; changed assessment still reads as historical. Native HTTP, acceptance/replay, stale and private-input controls pass. Revoked permissions deny; restoring permissions plus explicit new assessment/Next yields a readable new receipt. | Current receipt reauthorization still loads a large Evidence closure multiple times across Gap/Next. |
| Preserve actual product behavior and resources | Frozen preview overlay -> same database/principal/actor/static assets/Ask allowance -> native browser | Exact payload parity after normalizing only fresh snapshot IDs/times (including decoded cursor); real audit detail, next-step disclosure, original Slack source and return verified. Goal/State hashes, database OID and Ask/static hashes unchanged. | Actual Simanta Home still lacks saved personal intervention metadata. |

## Investigation and failures retained

Read-only cProfile against the actual Alpen database (same source as the serving runtime) found
162 Goal page loads,1808 SQL cursor executes and308 connections for one20-Goal cards page. The
changed path has82 Goal page loads,928 cursor executes and168 connections. Its profiled timing
was6.42 ->3.15s. Audit Focus performed six saved-answer reauthorizations, now four; profiled time
was13.38 ->10.01s. This identifies removed work separately from the HTTP timings above.

The initial29-check run had28 passes and one failure in the newly added recovery assertion. It
incorrectly assumed restoring an entitlement makes an older frozen receipt readable again. The
existing snapshot contract deliberately rejects changed entitlement versions. Preserve that guard;
correct the test to require explicit fresh assessment/Next through the native boundary with the
controlled provider. That targeted test passes, as does the additional consolidated-graph case:
30 distinct scoped checks pass across the recorded runs. No paid/live model was involved.

The first restart attempt reconstructed argv from `ps` display text, splitting the company name
`Alpen Labs` into two arguments. The new process refused to start before acquiring the allowance.
The preserved failure log records this; a corrected explicit argument array starts successfully.
No ledger reset, policy relaxation or altered company name was used. The original browser session
was restored after restart; its Home remains open. The temporary verification tab was closed.

## Publication and preservation

Receipts: `artifacts/founder-read-latency-20261017-01/`.

- `before/`, `implementation.diff`, profiles, JSON payloads and HTTP timing receipts retain the
  baseline and actual changed paths. Cursor comparison checks continuation content too.
- `scoped-tests.xml`, `access-correction.xml`, `consolidated-graph.xml` preserve the initial
  failed assumption and corrected positive proof. Scoped Ruff/format/whitespace checks pass.
- `preview-runtime/` copies the previous serving closure and replaces exactly four backend files:
  Goal Gap reads, Next reads, graph store, product Goal service. `runtime-freeze.json` records hashes.
- `publication.json`: old PID77155 -> new PID54830; database OID517453042 unchanged; exact Goal/State
  record hashes unchanged. Existing Ask allowance remains3/6 spent, with zero additional calls.
- `http-read-parity.json`, `browser-receipt.json` and `alpen-goal.jpg` record the published reading path.
- No frontend test/build was needed: static HTML/JS/CSS are byte-for-byte unchanged. No schema,
  migration, endpoint, public response shape, worker, configuration policy or company data change.

## Lifecycle and remaining work

Added: scoped regressions, plan/report and proof bundle. Modified: the four existing read paths.
Removed now: unused connection expansion for assessment-only reads, absent graph endpoint work,
and the redundant historical pass before a successful current Next read. Preserved: full source
and actor authorization, snapshot/entitlement fences, default full Gap detail, historical Next
reads, canonical consolidation, all prior runtime/failed-run receipts, budgets and human pauses.
No obsolete parallel architecture or temporary compatibility layer remains.

Still unresolved: several-second reads, automatic traversal of the whole company catalog once
requested, incomplete real personal assessment coverage, and delivery/acknowledgment/checkpoint
tracking after message preparation. None is simulated by this change. Historical Person–Goal
repair and live semantic qualification retain the user's earlier deferrals. No new postponement
agreement is inferred; TODO needs no status change. Current, journey, decisions and learnings are
updated for this bounded read improvement. Broader product quality remains unqualified.
