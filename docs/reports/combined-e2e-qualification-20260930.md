# Combined runtime end-to-end qualification

Date: 2026-09-30. Product runtime: `7ae28898a94802c9a546d2f47b8e8b7f90d628f3`.
Test/gate correction merged to local main: `9c48a99e`; no product source changed.

## Outcome and current stop

Batches 119–122 completed mechanically with exact **61/61 route publication**, four
provider invocations and zero requested/executed repair invocations. The user then
requested a pause after 122. An external boundary watcher stopped the owned worker
immediately after verified publication. Batch 123 never created its preparation
directory, made zero model calls, and all 19 routes remain pending. The recurring
monitor remains PAUSED. No worker or automatic continuation remains active.

There was **one in-session tool rejection** on batch 119: the model requested a third
Search after the two permitted searches had completed. The saved second receipt
reports zero remaining rounds; the host's first guard then raises
`ValueError("shared Search budget exhausted")`. The MCP wrapper discarded the
specific message and returned generic `search_memory_rejected` (6ms). The batch
subsequently succeeded within the same provider invocation. Thus zero repair calls
is not a claim of zero tool errors. The second-invocation guard does not halt on
this recoverable tool rejection. This was identified in the final metadata audit;
no product change or resumed run was made after the user's pause request.

## Provider-free coverage

The first integration suite passed 356 tests and failed two variants of the shared
Goal lookup recovery test. Its scripted adapter still indexed the callback as a
dictionary after the callback began returning `PreparedGoalLookupResult`. Both live
Codex adapters already consume the typed result. The test was corrected to inspect
`.result` and verify its prepared turn equals the refreshed turn; persistence,
crash recovery and no-extra-model-call assertions were preserved.

The follow-up passed 65 tests, including both corrected cases and adjacent native
recovery/provider paths. The union is **421 distinct passing tests**, zero skips.
The standard assimilation preflight now includes these Goal boundaries, source-key
identity, embedding routing, fusion and real intake/Search/replay controls.
Architecture, current contracts and strict mypy (235 source files) passed.
The original failed log/XML and all successful follow-up receipts remain preserved.

The scripted source-flow test exercised source import, identity/State, Search,
answering, Learning-worker consumption and replay against real disposable PostgreSQL
databases. The live Alpen leg begins from already captured Evidence; it does not
prove live external connector acquisition or semantic answer quality. Model answers
were not reviewed, as requested.

## Measured live execution

| Batch | Routes | Provider invocations | Repair requests | Total | Provider including tools | Outside provider |
| --- | --- | --- | --- | --- | --- | --- |
| 119 | 14/14 | 1 | 0 | 6m 43s | 4m 55s | 1m 49s |
| 120 | 12/12 | 1 | 0 | 8m 04s | 6m 22s | 1m 42s |
| 121 | 16/16 | 1 | 0 | 7m 01s | 4m 55s | 2m 06s |
| 122 | 19/19 | 1 | 0 | 6m 14s | 4m 24s | 1m 50s |

Total batch wall time: **28m 03s**; average:
**7m 01s**. Thirty observed tool calls totaled
340.13 seconds and are included within provider session time, not an additional
component. Outside-provider time includes preparation, validation and publication;
provider remainder is not a direct measurement of model reasoning alone.

Recorded physical calls mean Codex provider invocations/sessions. A session can
contain tool-driven model turns; reported usage aggregates over them.

- Input tokens: 2,981,816, including 2,593,536 cached input tokens.
- Output tokens: 35,682, with 14,443 reported reasoning output tokens (not added again).
- Embeddings: 63 requests, 841 texts, 152,864 locally counted input tokens, 30.915 seconds
  summed transport wall time. This time overlaps host or tool work.
- Billed cost: unavailable from the adapter, not zero.

## Preservation and lifecycle

Bundle: `/Users/rachinkalakheti/fyralis-company-trial-alpen/combined-qualification-20260930-32`.
Database: `fyralis_alpen_combined_qualification_20260930_32`.
The ready03 canonical data still matches its pre-run hashes. All earlier publications
are preserved, and the published-set difference equals exactly the frozen 61 routes.
All 362 frozen runtime files still match current main product files. No failed
bundle, database, receipt, historical migration or model output was removed.

Added: isolated qualification clone, worker/stop watcher, metadata-only report and
receipts. Modified: one scripted test consumer and the standard gate target.
Retired/deleted: no runtime path. Schema/configuration/feature flags: unchanged.
The stop watcher is an artifact for this finished run, not a new product subsystem.
Current and journey updated; no new architecture, reusable product discovery or
agreed implementation deferral required decisions/learnings/TODO changes. The Search
budget feedback issue is recorded for the user's requested analysis, not silently fixed.

[Machine-readable receipt](../../artifacts/combined-e2e-qualification-20260930/qualification-summary.json).
