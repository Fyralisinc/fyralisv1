# Native ingestion restoration — Lane A closeout

- **Date:** 2026-11-06
- **Branch:** `codex/native-ingestion-lane-a`
- **Frozen base:** `9dbd7967795ab5fd59be9bb61db3f5bf5c2c3aa6`
- **Scope:** Fireflies, Grafana, Gmail, Google Calendar, Google Drive, Telegram, HiBob and Ashby
- **Claim:** source-local implementation and provider-free proof; not integrated deployment or
  production qualification

## Outcome

Lane A now has one native acquisition owner for every source in scope. Fireflies, Grafana and the
Google Workspace family retain their previously qualified provider-native acquisition and remove
their active source-MCP modules, runners and tests. Telegram remains on the official TDLib path and
has additional regressions for new/edit/delete lifecycle custody and credential-free replay.

HiBob and Ashby now have the smallest official-provider native cores that can be proved without live
tenants:

- HiBob uses service-user Basic authentication, metadata-bound selected employee reads, bounded
  client-side batches, exact V3 custody/replay and signed created/updated webhook wake-ups. It emits
  typed controls only. It does not yet claim complete company inventory, history, deletion,
  revocation or canonical Evidence.
- Ashby uses a fixed-version official `job.list` client, documented cursor/sync-token behavior,
  exact V3 custody/replay, typed non-canonical job controls and signed job reconciliation wake-ups.
  It does not yet cover candidates, applications, interviews, offers, activities or the rest of the
  recruiting surface.

## Lifecycle accounting

| Category | Lane A disposition |
| --- | --- |
| Added | Native HiBob and Ashby authority/client/custody/replay/control/onboarding cores; Telegram native-boundary regressions; this closeout |
| Modified | Source package exports, native boundary tests and source-local plans |
| Superseded | Fireflies, Grafana, Google, HiBob and Ashby source acquisition through MCP |
| Removed now | Active source-MCP modules, runners, exports and source-local active tests for the owned sources |
| Preserved | Native provider fixes, Google DWD and limited user OAuth, Telegram TDLib, historical MCP plans/fixtures/receipts/migrations, canonical Evidence history and model-side private MCP Search |
| No change | Evidence/Think semantics, model batching, actor/entity resolution, database schemas/migrations, unrelated sources and production activation |

There is no native/MCP fallback, dual read, dual write or compatibility flag in a Lane A source.
Historical evidence remains intentionally present and may still contain the term MCP.

## Executed proof

- The combined Fireflies/Grafana/Google/Telegram provider-free suite completed at 100% with exit
  status zero, including custody, normalization, lifecycle, representative-load, live-runner replay
  and TDLib build-contract tests. Optional provider/platform tests remained explicit skips.
- The combined Ashby/HiBob native suite passed **103 tests**.
- Source-scoped Ruff and strict mypy passed for the new Ashby and HiBob implementations.
- `git diff --check` passed.
- Source-local scans find no active `fyralis.connectors.mcp` import in the restored Lane A source
  packages. Known cross-source MCP tests and shared registries remain integration-owned cleanup.

No live provider credential, model call, canonical write or production activation occurred in this
closeout.

## Remaining gates

1. Merge Lane A and Lane B into `codex/native-ingestion-integration-v1`, then remove shared source-MCP
   runtime, registries, entry points and cross-source tests only after the last consumer is gone.
2. Wire HiBob/Ashby credential resolution, scheduling, durable checkpoint/webhook handling and
   reviewed canonical semantic adapters in the shared integration composition. Until then their
   typed controls are intentionally ineligible for Evidence.
3. Run PostgreSQL, broker and object-store crash/restart gates with the required services.
4. Live-qualify Google DWD in an administrator-controlled Workspace tenant and HiBob/Ashby against
   consenting tenants. Provider-free tests do not close these gates.
5. Expand HiBob employee lifecycle/history and Ashby recruiting surfaces only from official
   contracts and concrete product requirements; do not infer completeness from the first cores.

The integration owner owns gates 1–3. Source owners and an authorized tenant operator jointly own
the live gates. No temporary path has an indefinite cleanup date: shared source-MCP code is removed
after both lane merges and the global consumer scan passes.
