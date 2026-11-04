# Remaining browser-product qualification

Date: 2026-09-18
Branch: `codex/frontend-full-ux`
Base qualification: `56903ce3`

## Result

The remaining locally executable browser-product boundaries pass. A real browser loaded the React
application through Vite, exchanged the operator secret for an HttpOnly session through the proxy,
and read a freshly migrated PostgreSQL database through `ProductGoalBrowserHttpApp`. The live flow
opened Goal Focus, acknowledged a notification, observed a second externally declared Goal after
the authenticated SSE reconnect, closed Focus to show both Goals, and signed out. Browser console
capture contained no warnings or errors.

SSE invalidation now has a component regression proving that an `invalidate` event refreshes both
the company and Waiting projections. The live browser check separately proved the server's current
one-shot event response and 15-second reconnect contract: an externally created Goal appeared after
reconnection without a page reload.

Browser-session coverage now proves two sessions remain isolated, a CSRF token from one session
cannot mutate through another, logging out one session does not revoke the other, and a fresh
application process rejects old process-local sessions. The UI's existing 401 recovery returns that
user to login. A focused test also served the actual ASGI session boundary through Uvicorn over a
loopback TCP socket, including cookie exchange and server-owned bearer forwarding.

The development proxy had one real defect: documentation advertised `FYRALIS_API_ORIGIN`, but the
Vite config ignored it. The config now loads that exact environment variable, retains port 8765 as
the default, and a resolved-config check proved an alternate origin is selected.

## Executed gates

- `pytest -q tests/product`: 10 passed.
- `npm test`: 23 passed across three frontend files.
- strict TypeScript, Prettier check, and production Vite build: passed.
- focused Ruff and browser-session tests: passed.
- live browser plus fresh PostgreSQL/migration flow: passed with zero console warnings or errors.
- `git diff --check`: passed.

The prior clean aggregate proof at `56903ce3` remains 2,323 Python/demo tests plus all repository
static, architecture, contract, package and frontend gates. This continuation changes only the Vite
development proxy, its documentation, and focused regression tests, so repeating the full aggregate
suite would add no broader runtime evidence.

## Lifecycle and proof boundary

Added: focused EventSource, session-isolation/restart, and loopback HTTP regressions, plus this
receipt. Modified: the Vite development proxy and its README. Superseded: the hardcoded proxy target
and incorrect port 8000 documentation. Retired or deleted: none. Preserved: all core authority,
schemas, migrations, production contracts, historical receipts, the operator API, and unrelated
working-tree artifacts. No compatibility path, feature flag, background worker, or new abstraction
was added.

This proves the complete local provider-free frontend/backend path. It does not prove live-model
semantic quality, a particular deployment platform, multi-process shared sessions, internet-facing
TLS, production load, or continuous operation. Sessions are intentionally process-local today, so
a restart requires login and multiple backend workers require sticky routing or a future shared
session store. Those deployment choices were not introduced into core while no deployment target
has been selected.
