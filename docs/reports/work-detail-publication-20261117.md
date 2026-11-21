# Work-detail publication boundary — 2026-11-17

Fixed the cause of the captured Work-detail404s without backend permission changes or model calls.

## Requirement → paths → proof

A reserved handoff identifier is not an issued Work record. Native Next adoption deliberately
persists `work_id` before `prepare_command` creates Work, so crash recovery and input correction
retain one exact launch intent. The later `launched` transition changes phase to `execute` only
after Work is committed. The browser ignored this distinction and fetched any non-null ID.

The sole frontend pursuit-to-Work reader now reads only in `execute`, `observe`, `reassess` or
`close`. The frontend type documents the reservation. Handoff remains visible as preparation,
including paused/stopped handoffs. No new status, schema, migration, executor, retry loop or
compatibility path was added; native reservation/replay,404/403 handling and budgets are preserved.

- The original component regression failed by fetching the reserved ID; active, stopped and paused
  handoff regressions now pass alongside existing read-denial/retry and completion tests.
- A real PostgreSQL/HTTP test holds native preparation after adoption: pursuit reads expose the
  reserved ID, Work is genuinely absent, then the same ID becomes readable after ordinary launch.
  Foreign/missing Work stays404; revoked input access stays403 and restores to200 without spending.
- Existing native lost-launch-response recovery, fresh-capacity recovery before issuance and
  internal-read-fault classification checks pass. No recovery contract was changed.
- The actual React/browser/native-backend flow holds that window across repeated polls and reload:
  **zero premature Work reads**, then40 successful issued-detail reads, exact synthetic Bob approval,
  independent18/100→0/100 checks, canonical Goal achievement, reload and native cold read.
  **Zero failed API requests; zero browser JavaScript exceptions; zero physical model requests.**
- TypeScript and production build pass. Owned test server/Vite stopped; the fresh owned browser
  database is absent after OID/client checks. Earlier charged trial bundles remain unchanged.

Earlier native checks generally read after `advance_pursuit` returned, when launch was already
complete. The prior browser run verified eventual completion, and its404 fallback tested recovery
instead of preventing premature consumption. The held publication-window regression now makes that
missing interaction executable. This fixes the phase/identifier mismatch, rather than masking404s.

[Source-bound focused proof](../../artifacts/work-detail-publication-20261117/proof.json),
[browser results](../../artifacts/work-detail-publication-20261117/native/browser.json),
[held handoff](../../artifacts/work-detail-publication-20261117/native/handoff.png),
[completed/reloaded result](../../artifacts/work-detail-publication-20261117/native/completed.png).

Current/journey/lesson/frontend-plan records updated. No new architectural decision or explicit
implementation deferral was needed; decisions.md/todo.md remain unchanged. This is provider-free
functional proof. The earlier real-model run remains historical; no new autonomous-model,
all-branch UX or production qualification is claimed. Company accounts stayed disconnected;
nothing deployed. All native admission and authorization failures still fail closed.
