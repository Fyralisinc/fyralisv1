# Precise context and repair qualification

## Implemented boundaries

- Search questions now discover/rank State in native, ordinary and replay paths.
  Retired the rule making every entry on a Search Object mandatory.
- Related graph IDs remain discoverable; full hydration of large neighborhoods is
  bounded to 20 ranked related owners plus direct, retained, governing and correction
  requirements. Follow-up lookup is available; omitted context is not proof of absence.
- Native Evidence reads hydrate only requested issued handles and freshly authorize
  them. Passage vectors reuse existing tenant/model/text storage and are batched.
- Reuse the initial card preparation for the first native request. Reuse vector norms.
- Goal pages carry memberships/cursors; definitions are unique. State delivery sends
  entry changes, removals and optional order. Canonical receipts are unchanged.
- Expected Search, Goal and opaque-handle failures carry useful paths and instructions.
  Local edit failures stay local across restart; host failures do not become repair.
- Added inclusive host phase intervals and model-visible tool byte/definition metrics.
  Qualification rejects in-session continuation before tool feedback reaches the model.

## Verification and proof boundary

The expanded provider-free composed gate passed **502 tests**, zero failures and
zero skips (211.932 seconds). Focused provider, State, graph, access, Goal and recovery
tests also pass. A final 11-test cache gate verifies one fresh support authorization
query, revocation, inherited support and frozen cutoffs. Architecture, public contract snapshot, Ruff and 235-file mypy pass.
The isolated live batch 123 passed after these gates. Provider-free source-to-publication
tests include actual PostgreSQL and local MCP,
with live model processes forbidden during the provider-free gates.

Artifacts: `/Users/rachinkalakheti/fyralis-company-trial-alpen/precise-context-qualification-20260930-33`.
The paid qualification is limited to one isolated batch and one provider call, with
stop before any in-session rejection/outer repair. V32 remains paused and preserved.

## Cleanup and remaining costs

Removed owner-wide Search priority, repeated native source-read preparation,
whole-owner State retransmission, repeated Goal page definitions, and silent
invalid-local-edit escalation. New input consumers and merge instructions were
updated together. No canonical database migrations or background workers were added.
Public Goal rejection schema gains optional issues, excluded when absent.

Preserved historical receipts/migrations, frozen old runtimes, and authorized full-view
reads for adapters without the narrow-read callback. This is an adapter capability
boundary, not a second native path. The qualification stop flag is an explicit test
policy; ordinary production retains its bounded repair behavior.

Complete cheap owner-ID traversal, candidate scanning and fresh per-operation
visibility checks remain. The change bounds full hydration; it does not remove all
SQL work. Cold passage embeddings can add time. Live phase measurements must show
the resulting tradeoff before claiming a whole-batch latency improvement.

Records changed: current, journey, decisions, learnings and this plan/report.
No new explicitly agreed deferral was created, so todo was not changed. Existing
frozen Search-version retirement requirements remain recorded there.

## Matched component measurements

Saved Goal lookup pages were projected and independently reconstructed exactly.
The overlapping batch 121 page group fell from 49,549 to 30,979 bytes; batch 122
from 49,643 to 28,192 bytes (64 definitions to 32 unique definitions). These component
measurements exclude context deltas; page groups with no overlap have small catalog
reference overhead. Actual session deltas reuse previously delivered definitions.

A 4,000-pair supplied-vector microbenchmark preserved every cosine score exactly;
median arithmetic time fell from 0.152 to 0.061 seconds across three repetitions. This
is CPU-loop evidence, not a whole-batch speedup claim. Saved measurements and test
XML are preserved in the qualification bundle.

## Live qualification closeout — 2026-09-30

Frozen runtime commit `1363e16bcce1d6804ffe3ae04bab4c76a37b34f5` completed
Alpen batch 123 on `fyralis_alpen_precise_context_20260930_33`:

- Exact 19/19 selected route publication; no other routes published or lost.
- One physical model invocation, zero tool rejections, zero repair requests/calls.
- Seven successful tools: two Searches, two Goal lookups, two Object lookups and
  one Evidence read. Worker exited after the batch; no continuation was launched.
- Original V32 selected routes remain pending, canonical table counts unchanged.
  Frozen runtime and worker hashes match their pre-run manifest.
- No model answers were inspected or semantically reviewed.

| Measured interval | Seconds |
| --- | ---: |
| Runner execution | 416.14 |
| Provider wall, including its tools | 262.69 |
| Host outside the provider | 153.45 |
| MCP tool operations, included in provider wall | 75.93 |
| Initial context preparation | 58.25 |
| Publication, inclusive of final preparation/validation | 81.43 |
| Direct Evidence read tool | 0.12 |

Launch to summary was approximately 491.31 seconds (8m 11s), including about
75.17 seconds of setup before the runner timer. This startup interval was not
individually instrumented; do not attribute it to a specific component. Host phases
are inclusive and overlap tools/publication; do not sum all table rows.
CLI-observed tool intervals total 74.25 seconds; MCP server boundaries total 75.93.

Measured structured tool delivery totaled 67,658 bytes. Search delivered three
State definitions across two calls; Goal lookups delivered 34 Goal definitions.
No repeated definitions were observed across those tool results. This metric
excludes the initial prompt, transcript reprocessing and separately serialized text.
The run reported 854,544 cumulative input tokens, including 758,144 cached input
(96,400 uncached), and 8,550 output tokens with 3,127 reported reasoning tokens.
These are invocation totals across the tool conversation, not one prompt's size.
Embedding work used 37 requests, 558 texts, 85,678 locally counted input tokens,
and 18.48 seconds total request time. Billing cost was not reported.

The live result verifies this batch's intake, retrieval/navigation, model/tool wire,
validation and exact publication on the new runtime. It is not a semantic quality
audit, a guarantee against all future repairs, or a controlled whole-batch speedup
comparison. Remaining host preparation/publication time and cumulative model input
are material. The run and recurring monitor remain stopped; historical artifacts
and compatible adapters remain preserved as described above.

Receipts: `acceptance.json`, `latest-metrics.json`, `phase-metrics.json`,
`batch-0123/execution-summary.json`, frozen manifest and test XML in the bundle.
