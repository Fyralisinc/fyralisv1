# Founder attention and intervention — 2026-10-17

## Requirement and observed gap

A founder should quickly understand what needs their input, which goals have confirmed blockers,
and the next useful interaction. Actual Alpen Home led with a large missing-personalization notice;
goal cards required opening detail to find specific checks; no blocker/verification view existed.
A saved unknown check is missing confirmation, not a confirmed blocker. Decision requests can be
available independently of personal relevance or assessment reads.

This continues the existing product and existing data. It does not create personal priorities,
new goals, status assessments, owners, delivery commitments or urgency.

## Affected paths and changes

| Existing producer → consumer | Change |
| --- | --- |
| Waiting → Home, company overview, decision workspace | Shared bounded request list, visible required input, direct review. Independent requests remain usable while personal context loads. Retry success restores section focus; Show more focuses the first new request. |
| Goal + Gap → cards and fallback Home | Current matching active-goal checks show established count, exact first blocker or verification count. Show assessment date and latest goal-source date separately. |
| Company/personal Goal indexes → browse filters | Blocked and Needs verification select exact goals using current saved conditions. Counts describe loaded assessed records; explicit coverage prevents an all-clear interpretation. Preserve existing catalog/personal ordering and URL restoration. |
| Card → Goal brief → check → source/follow-up | Overview goes directly to checks with keyboard focus. Confirmed blockers appear first. Requests show the input needed. Retain existing source and condition-specific draft behavior. |
| Empty personal Home → available company context | Smaller coverage notice; available assessments show known progress and a concrete review action. Company context remains explicitly distinct from personal relevance. |

Cards retain a compact grid even with one result. Overview request lists start with three entries;
cards show at most two request links and open the goal for the full list. Nothing is silently
removed from access. Broad company information is not promoted to a personal assignment.

## Executed proof

**Passed:**

- Final strict TypeScript compilation, production build, scoped Prettier and whitespace checks.
- Direct executable checks against the actual condition selector: current matching checks are
  returned; stale/unavailable/unassessed, mismatched, missing-assessment and closed cases are not;
  unknown conditions never become confirmed blockers.
- Full App + real read hooks + native API client using labelled existing fictional Rook fixtures
  and controlled status/error variants: blocked filter returns the exact child, not its parents;
  card → brief → Review blocker gives focus to checks → source → return → exact-condition follow-up;
  edited follow-up and return retain the selected filter.
- A held personal read does not prevent request → decision workspace. Waiting failure → visible
  Retry → successful native response restores focus and request → decision workspace succeeds.
- Five controlled requests: three initially, Show more → all five with focus on the fourth action;
  compact card → all five requests in the selected goal detail.
- 390 × 844 view: decision input is readable, filters usable, card → checks works; document width
  390, card/check width 354, no horizontal overflow. Temporary viewport override reset.
- Actual Alpen preview: audit goal opens, shows **Needs verification**, 1/6 established and five
  missing confirmations; direct review focuses its checks; Auditor fix reviews opens the matching
  saved dated follow-up. Home exposes the same real assessment with its September source date.
  These are read-only interactions, not live model or real command execution.

**Not passed / not claimed:**

A bounded 30-second run of `GoalAttention.test.tsx` reached Vitest's RUN line but completed no
assertions. Preserve `vitest.log` and `vitest-result.json`; do not call this a passing test suite.
The later request-expansion regression is typechecked and browser-exercised, not Vitest-qualified.
Initial test typing and ref-initializer mistakes were corrected before the final typecheck.

No broad semantic, production entitlement, comprehensive accessibility or live-model quality
qualification follows from these checks. Real decision commit and message delivery were not run.

## Lifecycle and preserved boundaries

Added: `DecisionRequests`, `GoalCheckSummary`, the current-condition selector and focused regression
cases. Modified: App utility wiring, existing Home/cards/brief, their styles and two affected existing
request-label assertions. Removed: duplicate request renderers in personal fallback and the global
workspace, the large empty-state treatment, pointless no-link boilerplate, unbounded request links
on cards and single-result card stretching.

No backend, API contract, schema, migration, configuration, dependency, model call, company write,
worker, spending guard or paused-run change. Existing goal IDs, authoritative statuses, current
priority ordering, source authorization, failed-read gates, draft scope and admission remain.
No compatibility flag, dual writer or temporary product implementation remains. Original source
backups, failed test log and previous static assets are retained as evidence. Temporary browser
harness tab/server is closed after checks; final static assets are published to the existing preview.

The same backend PID 4611, preview database and frozen runtime remain. Ask ledger remains 3/6 used.

## Remaining product limits

- Simanta's personal connections/priorities are still incomplete. Most company goals lack a usable
  assessment. The available assessment is company context, not proof of his priority list.
- Catalog and focus reads remain slow; this pass changes no backend latency.
- Unknown progress, old source evidence and missing ownership still require verification. The UI
  cannot establish a blocker or recipient from absence of information.
- Follow-up remains an editable unsent draft. The preview's company-changing commands are still
  protected; exposing a control does not mean this preview can execute that command.

These are limits of the current product, not newly agreed deferrals. No TODO status was changed.

Records updated: this report, the existing founder flow plan, current context, journey, the attention
presentation decision and the reusable focus/coverage lesson. Receipts and final source hashes:
`artifacts/founder-attention-20261017-01/`.
