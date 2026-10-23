# Goal Next v9 acceptance and browser lifecycle qualification

Date: 2026-09-20

## Result

The existing exact-pinned Goal Next acceptance path is now available from the React Goal cockpit and
passes an actual browser flow for both remaining commitment kinds.

- Accepting the Quarry Goal proposal created one durable child Goal, one parent-child origin and one
  open expectation. The child appears independently in Goal space and as waiting work against the
  parent conditions. Replaying the same pinned acceptance does not create a duplicate.
- Accepting the Juniper Action returned `recommendation_only`, created one open expectation, created
  no Goal or child origin and left all target conditions without fabricated work coverage. The UI
  says that execution has not been recorded.
- Both commands require a second explicit confirmation in the browser. The request carries the exact
  Goal version, Gap assessment, Next run and proposal digest selected by the user.

The browser receipt is
[`artifacts/goal-next-v9-lifecycle-20260920/browser.json`](../../artifacts/goal-next-v9-lifecycle-20260920/browser.json).
The backend acceptance and replay receipts are
[`child.json`](../../artifacts/goal-next-v9-lifecycle-20260920/child.json) and
[`action.json`](../../artifacts/goal-next-v9-lifecycle-20260920/action.json).

## Browser observations

The child flow was executed on an isolated clone of the unaccepted live-model database. The user saw
`Create and track this child Goal?`, confirmed it, and then saw two selectable Goals, parent work in
motion, blocked-condition coverage, an open outcome contract and `Child Goal accepted and tracked.`
The independent child Focus correctly had no assessed Gap yet. Parent workstream evolution was
expandable. Goal-space zoom changed the rendered scale from `1` to `0.85` and back.

The Action flow was executed on a separate isolated clone. The user saw
`Adopt this recommendation and freeze its expected outcome? This does not record execution.`,
confirmed it, and then saw `Recommendation adopted. Execution has not been recorded.` The database
still contained exactly one Goal, zero child origins and one open expectation. Both browser flows
finished with no captured console warning or error.

## Authorization finding

The first direct child acceptance was correctly denied because Quarry owned the proposed child while
the initial isolated policy allowed declarations only for Rook Systems. The transaction wrote no
child Goal. The qualification host then explicitly authorized both Rook Systems and Quarry for this
isolated operator, matching the proposal's owner. The denial is preserved in
[`child-denial.json`](../../artifacts/goal-next-v9-lifecycle-20260920/child-denial.json).

## Verification

- Focused Goal Next, product projection and browser-host PostgreSQL tests: pass.
- Frontend Vitest: 35 tests pass.
- Strict TypeScript, Prettier and Vite production build: pass.
- Demo-server Ruff, mypy and Python compilation: pass.
- Architecture, public contracts, installed-package validation and `git diff --check`: pass.
- Actual Vite + browser host + PostgreSQL child and Action acceptance flows: pass.

## Proof boundary

This qualifies acceptance, persistence, replay and product presentation over preserved live-model
Next outputs. It does not claim that the recommended Action was executed. An Outcome assessment still
requires a later external observation of the worksheet result; acceptance alone cannot manufacture
that evidence. This is local browser qualification, not deployment or production-operation proof.

## Lifecycle accounting

Added: the React acceptance mutation and confirmation surface, focused frontend regressions, a
read-only local qualification host, isolated database clones, receipts and this report. Modified:
the typed product client/model and Goal cockpit presentation. Superseded in the active product UI:
the previous read-only Next card. Retired or deleted: none. Preserved: the core acceptance service,
routes, schemas, migrations, live-model databases, failed authorization receipt and all unrelated
worktree changes. No feature flag, dual writer, compatibility path, background worker or new core
abstraction was introduced.
