# Complete selected Learning reads — 2026-10-09

The Alpen335 audit exposed an information-delivery defect: bounded Search and
neighborhood histories omitted records without a reliable way to finish the
selected scope. Native Learning v37/prompt48 now reads selected Object histories
and original sources through explicit continuation pages. Every returned record
retains its full statement or source content. No new live Alpen conversation or
company database migration occurred.

## Behavior and proof boundary

`read_learning_history` follows all authorized observed versions of an issued
Object under the frozen cutoff, across dimensions. `read_learning_source` follows
an exact active document revision, source root and comments, or selected comment
and descendants. Pages return the exact next cursor. Skipped cursors fail; retries
reauthorize and verify saved membership/content. Pages target six records and
24,000 JSON characters by reducing whole records. An oversized single record stays
intact rather than having its content sliced.

Existing issued-context JSON saves progress and complete source pages before
delivery. New pages invalidate explanation freshness. Started scopes must finish
before submission; explicitly requested source scopes and cited truncated
histories also require complete reading. Provider feedback supplies pending
cursors without spending proposal-correction attempts. Resource exhaustion uses
the existing 128-tool checkpoint; resumption retains the frozen scope. Original
sources remain Evidence, with no source-as-State admission bypass.

Bounded topical Search still selects candidates. This does not establish complete
corpus recall, preload every Alpen record or prove deeper findings. Production
native callbacks and a real MCP HTTP client received full pages in scripted tests;
live model display/compaction has not been qualified. Preserving an oversized
server record does not certify every client display exposes every character.
The separate 100-open-inquiry publication failure remains. Failed Alpen bundles,
databases and receipts and canonical ingestion were preserved.

## Validation

126 distinct checks pass across a broad gate and targeted follow-ups. The first
17-file gate passed 120 and failed four: three MCP inventory assertions expected
the old tools, and one already-failing source-family test assumed implicit Search
budget expansion. Inventory expectations now include the complete readers. The
source-family case checks bounded Search and completes the source through the
exact reader; original failure output and test bytes are retained. All four
revised cases pass. A ten-check follow-up repeats eight existing checks and adds
historical v36 paused-context resumption without a contract rewrite and provider
cursor feedback without correction-budget consumption. This is a composite gate,
not a claim the initial run was green.

Five new source/history/native core checks reconstruct 25-record histories,
source families and documents exactly; verify frozen cutoffs, stable retries,
private-record exclusion, entitlement revocation, invalid cursors and unissued
references; preserve oversized content; and exercise serialization, freshness,
resource pause/resumption and no-call completed replay. MCP delivery uses a
scripted client, with no live inference. Scoped Ruff, six-file mypy and public
contract snapshot checks pass. No global `make check` or production qualification
is claimed; unrelated checkout architecture defects were previously recorded.
Receipts/hashes are in
[validation.json](../../artifacts/learning-complete-reads-20261009/validation.json).

## Replacement and cleanup

- Added a Retrieval page contract/reader, history receipt/reader, two native
  callbacks/MCP tools, optional persisted read fields, focused regressions and
  forward contract-only migration 077. Apply migrations through 077 for v37.
- Modified material preparation, read/handle tracking, explanation freshness,
  source authorization/inquiry provenance, batch projections, submission guards,
  tool allowlists, migration manifest and public contract snapshot. Existing
  worker/composition paths already use the native provider.
- Removed active guidance to repeat topical Search to finish explicit reads,
  stale tool inventories and the unproved implicit-budget test expectation.
  Preserved bounded exploration and individual full-entry reads.
- Preserved historical migrations and v36 acknowledged pause/replay, standalone
  component APIs, current access checks, failed artifacts and unrelated work.
  Historical v36 journals are read in place; new work writes v37. No temporary
  dual writer or compatibility flag exists.
- No table, column, queue, daemon, dependency, operational budget, configuration,
  company database migration or model call was added. Existing JSON holds the
  receipts. No cleanup deferral was agreed; `todo.md` did not change for this work.

The consumer scan covered Retrieval exports, context/batch serialization, provider
read/submission, MCP strict schemas and enabled-tool lists, worker composition,
source authority, inquiry basis, checkpoint/recovery, migrations, tests, public
snapshot and the current runbook. Current/journey, decisions and the reusable
reading lesson were updated. Historical depth and screen records remain evidence.
See the [lifecycle plan](../plans/fyralis-v1-learning-complete-reads-20261009.md).
