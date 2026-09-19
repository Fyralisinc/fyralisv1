# Full product state qualification — 2026-09-18

## Scope and proof boundary

This qualification covers every state represented by the current browser product contracts and UI
state machines. It exercises the React client, browser session boundary, product HTTP adapters,
PostgreSQL-backed Goal projections, and responsive browser behavior without provider calls. It does
not claim deployed production operation, live-model answer quality, connector availability, or
semantic behavior that is not represented by a current product contract.

## Lifecycle accounting

- Added: exhaustive frontend state tests, API pagination tests, a real browser-host integration
  flow, responsive Waiting access, sign-out, explicit empty/error/recovery copy, and this report.
- Modified: frozen Goal cursor replay, notification-read authorization, browser logout protection,
  company-page loading, mutation feedback, Waiting collapse, and narrow responsive layout.
- Superseded: first-page-only company loading, unprotected logout, arbitrary notification receipts,
  inert Waiting collapse, and the overlapping narrow-screen graph layout.
- Retired or deleted: no runtime contract, migration, receipt, or historical artifact.
- Preserved: the batch size of 20, existing product/core separation, migration 057 and all historical
  migrations, operator API compatibility, immutable receipts, and unrelated working-tree changes.
- Compatibility paths or feature flags: none.

## State matrix exercised

| Surface | States exercised |
| --- | --- |
| Session | opening, service unavailable/retry, unauthenticated, wrong secret, authenticated, malformed/stale cookie, exact-origin denial, missing/wrong CSRF, expiry, sign-out, post-sign-out denial |
| Company home | loading, populated, empty, unavailable, retry recovery, more than 20 Goals, repeated-cursor failure |
| Goal map | healthy, moving, at risk, blocked, inferred, achieved, unknown; full graph and focused ancestor/child view |
| Goal Focus | loading, current Gap, no assessment, unavailable Focus, Evidence citations, history, localized capability, Outcome Contracts |
| Waiting and Decisions | populated, empty, desktop collapse, responsive modal, loading/error, open decision, commit success, stale-version conflict |
| Scenarios | loading, empty, unavailable, draft, accepted, rejected, transition conflict |
| Delegations | loading, empty, unavailable, proposed, accepted, revoked, transition conflict |
| Ask | company and Goal context, pending, grounded answer, grounded refusal, keyboard open, Escape close |
| Notifications | unread, read, empty, write failure, forged/inaccessible ID denial, page-after-20 acknowledgement |
| Updates | authenticated SSE response and client invalidation subscription |
| Responsive/access | 1440px connected map, 1024px compact shell, 390px scrollable Goal list, mobile Goal Focus, mobile Waiting-to-Decision journey, labeled close controls, reduced-motion rule, clean browser console |

## Defects found and repaired

1. `DELETE /session` bypassed the origin and CSRF checks used by other mutations. Logout now requires
   a live session, exact Origin, and its CSRF token.
2. Notification acknowledgement accepted any ID with a `goal:` prefix. It now verifies that the
   exact Goal version is visible to the current principal before persisting a receipt.
3. The client stopped after the first 20-Goal page. It now retains the existing batch size of 20,
   follows every frozen cursor, merges product projections, deduplicates graph/intelligence records,
   and fails closed on a repeated cursor.
4. Frozen cursor replay parsed strict datetime fields in Python mode and generated a new Retrieval
   scope. It now validates the JSON form and reuses the snapshot scope. A PostgreSQL-backed 21-Goal
   regression proves the second page and its notification acknowledgement.
5. Waiting collapse changed state without changing layout. The desktop rail now truly collapses.
6. Focus failure was presented as “No current assessed Gap,” which confused unavailability with
   truth. Focus and Outcome failures now say that the data is temporarily unavailable.
7. Scenario, Delegation, notification, Waiting, company-empty, and mutation failure states lacked
   complete feedback. Each now has explicit loading, empty, conflict, or retry text and duplicate
   mutations are disabled while pending.
8. There was no browser sign-out control. The header now invokes the protected logout route and
   returns to the login state.
9. At 390px, header actions were clipped and absolute Goal nodes overlapped off-screen. Narrow
   layouts now use a complete scrollable Goal list while wider layouts retain the connected graph.
10. Waiting on You was hidden below 1120px without another entry point. A responsive Waiting action
    now opens the same authoritative queue and reaches the Decision workspace.
11. The migration idempotence test hardcoded 98 migrations after migration 057 raised the manifest
    total to 99. It now derives the expected count from the authoritative migration bundle.

## Verification

- Frontend: Prettier, strict TypeScript, 22 component/API state tests, and production Vite build.
- Product/backend focused: all product tests plus migration-idempotence regression pass.
- Browser-host integration: bearer-to-cookie bootstrap, CSRF-protected Goal creation, real company
  projection, SSE, notification acknowledgement, logout, and post-logout denial pass against the
  PostgreSQL-backed runtime with zero provider calls.
- Real browser: desktop, tablet, and mobile journeys were exercised through the Vite application;
  the final console had zero warnings or errors.
- Repository gate: Ruff formatting/lint, mypy over 227 source files, architecture, contract snapshot,
  package install, frontend checks, and the full Python/demo suite were executed. The first aggregate
  run passed 2,322 tests and exposed the stale migration-count assertion described above. The clean
  post-fix aggregate rerun passed all 2,323 tests in one process.

## Remaining boundaries

The SSE endpoint intentionally uses authenticated reconnect invalidation over the current Goal
publication sequence; no database notification fan-out or independent event system was added. The
session store remains process-local, so a server restart expires browser sessions and the tested UI
returns the user to login. These are current operating characteristics, not hidden compatibility
paths. Live provider quality and deployed multi-user operation require separate receipts.
