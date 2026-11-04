# Real Alpen Goal cards — 2026-10-12

The compact frontend reads `fyralis_alpen_20261001_cont241`, tenant `tenant-alpen`, through the
existing `source-trial-live-think` principal and unchanged compartments. The authenticated loopback
view is `http://127.0.0.1:5174/`. Native Goal/Evidence readers authorize the data. Connections are
PostgreSQL read-only, company mutations are blocked, and no model provider is configured.

## Requirement → paths → executed proof

- Real, manageable Goal cards: `/company/cards`, frozen progressive page aggregation, Home
  search/eight-card window/title clamp and deferred hidden-canvas layout. Real browser cards,
  search and zoom render successfully; native 20-Goal page takes 6.231 seconds in the saved probe.
- Original sources: authorized Goal support IDs on summaries, brief source buttons and the
  existing Evidence route. Native source read takes 0.009 seconds. The real Alpen human-audit
  Goal opens its original engineering Slack message in the browser.
- Reads during ingestion: current/page/exact-version/history Goal readers use committed immutable
  rows without the publication writer lock. Apply and durable receipt recovery retain the lock.
  Native reads complete under a held writer lock with 500 ms SQL limits; existing source/object
  authorization, atomic write, conflict and replay checks pass.
- Prompt brief delivery: page Gaps reuse the issued snapshot; `context=brief` has strict HTTP
  decoding and returns Goal/Gap/history/source metadata before full State context. Native brief
  takes 6.008 seconds in the saved probe. Null trajectory denotes deferred context, rendered as
  loading rather than absent State. Browser cache delivery retains useful metadata during expansion.
- Preserve company data/budgets: the local launcher grants reads, blocks company mutation requests
  and configures no provider. Real GET card/brief/source reads pass; Ask mutation returns 403
  `read_only_preview`. No migration, database copy, ingestion restart or new model call is requested.

Final two product projection cases pass after the query allowlist correction. Twenty-nine
neighboring Goal store/Gap/graph/browser-session cases passed in the preceding scoped run, whose
one new product case failed at that allowlist. These are provider-free mechanics, not estimates of
live semantic quality or broad reliability. Ruff, formatting and static bundling pass. TypeScript
stalls without diagnostics; Vitest cannot start its two workers within 60 seconds and collects no
tests. Updated frontend assertions remain unexecuted.

## Failures, lifecycle and remaining gaps

Preserve the initial Home timeout and later native publication-lock trace: the initial history-only
diagnosis was incomplete. A direct brief service read succeeds while HTTP rejects the new context
parameter; the actual HTTP gate finds and closes the ingress omission. Strict datetime decoding and
scenario-plugin mistakes are test setup failures. Workspace bytecode reads stall; the launcher uses
the existing version-matched offline environment with a fresh external cache and current repository
source, without package installation or upgrade.

Added: read-only launcher, card read facet, Goal support IDs and deferred brief context. Modified:
Goal read locking, Gap snapshot reuse, product/SSE wiring, browser delivery/browsing, source links,
Focus rendering and focused assertions. Retired: eager State history from cards/publication-only
SSE and writer locks from snapshot readers. Preserved: full company and State context, writer and
receipt coordination, principal/source authority, model policy, canonical data, migrations, failed
receipts and independent workers. There is no temporary compatibility flag or cleanup agreement.

Alpen has roughly 1,500 recorded Goals, primarily extracted from sources, and no saved Gap
assessments in this database. Unknown progress remains explicit. This view does not establish
confirmed executive priorities or achievement. Full State expansion can take longer than the
brief; its broader latency and semantic usefulness are not newly qualified. Inference and company
mutations need a separately authorized operating scope. Local reading is not production proof.

Native read metadata and current source/bundle hashes are saved in
[the receipt](artifacts/fyralis-alpen-frontend-20261012/read-proof.json).
