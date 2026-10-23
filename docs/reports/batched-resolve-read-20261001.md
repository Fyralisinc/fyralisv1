# Batched provisional resolve and read — 2026-10-01

## Change and lifecycle

The native model can send all tentative identity decisions to `resolve_and_read`,
receive their relevant State/Goals as the existing context delta, then finish its
proposal. Tool execution rolls back canonical identity and semantic writes. Final
publication uses the exact saved plan when identity_batch is null, checks the input
signature and canonical row versions, reapplies identity, and reuses preparation only
when its result and snapshot match. Otherwise it refreshes through the existing path.

Added: native tool/callback, provisional intent and delivered handles in existing
recovery JSON, transient preparation, conservative tenant row-version stamp, focused
integration and MCP tests. Modified: native prompt, allowlist and host wiring, batched
candidate lookup. Independent candidate reads run on up to four snapshot-consistent
read-only connections. Reads requiring uncommitted identity stay on one connection.
Superseded: mandatory repeat preparation after an unchanged successful provisional
resolution. Preserved: final validation, authority/write checks, ordinary/staged paths,
lookup for discovery, crash recovery reconstruction, all historical receipts and DBs.
No migration, public final-response schema, model configuration or background worker
change. No temporary compatibility flag or deferred removal. TODO record unchanged:
no new work was explicitly deferred. Current, journey, decisions and learnings updated.

## Provider-free gates

534 broad tests passed, then all 12 focused tests passed after final formatting and
fingerprint ordering fix: 535 distinct cases total, no failures or skips. Coverage
includes multi-Object preparation, existing State/Goal exposure before drafting,
parallel read snapshots, rollback, changed intent/data, revocation, publication fault
and recovery without a second call. Mypy (configured scope), full Ruff lint, changed-file
format, architecture and public-contract checks pass. An extra mypy scan of evaluation
files (outside the configured gate) reports 58 existing errors in seven unchanged files;
its log is preserved, not silently treated as a passed check.

Read-only V35 checks confirm a stable stamp across three snapshots: 0.831, 0.151 and
0.140 seconds. Parallel Append result ordering was corrected before live qualification.
No source database data edits or model calls were needed for these checks.

## Live gate

Frozen runtime `29f0a86f78151afdef9d24e4963e709768b0603f` ran one isolated batch 126
with unchanged gpt-6-sol/high. The gate **stopped**, and did not qualify the live fast
path: two Searches succeeded, then the existing Evidence reader rejected a range before
`resolve_and_read` was called. No final publication or preparation reuse took place.

| Measurement | Result |
| --- | ---: |
| Runner until stop | 93.285 s |
| Provider wall, including tools | 64.144 s |
| Measured tool wall within provider | 36.613 s |
| Host outside provider | 29.141 s |
| Initial context preparation | 24.074 s |
| Search calls | 2 (17.176 s + 19.368 s) |
| Evidence read | 1 rejected (0.069 s) |
| Physical calls / executed repairs | 1 / 0 |
| Published routes / planned | 0 / 17 |
| Remaining planned routes | 17 pending |

The batch is retryable, worker exited, all 125 earlier completed batches retained.
Original V35 counts and 17 pending selected routes are unchanged; frozen runtime hashes
match. No second call, repair, broad continuation or semantic answer review occurred.

Saved rejection: `evidence_read_rejected`, message `invalid original character range`.
The existing validator raises this for noninteger offsets, a start outside the source,
or end <= start; oversized ends alone are already capped. The rejected request's range
was not preserved before qualification abort, so the exact offending field/value is
unknown. Do not substitute a guessed explanation or relax an authorization boundary.
This failure predates the new tool's execution; it does not establish a defect or live
success in batched preparation. The range feedback/diagnostic gap is a remaining blocker
for investigation before a later live qualification.

Provider usage and billing were unavailable. Embedding metadata records 32 requests,
355 texts and 60,217 locally estimated input tokens (16.513 s overlapping the measured
host/tool work); this is not a cost receipt. The raw tool_call_rejected metric alone is
zero because this rejection has an evidence_read_rejected event; the final summary
correctly counts one rejection from the saved result.

The new flow is implemented and integration-tested, but **live fast-path reuse and a
whole-batch latency improvement remain unverified**.

Receipts: `/Users/rachinkalakheti/fyralis-company-trial-alpen/batched-resolve-read-qualification-20261001-36`.

## Follow-up investigation — 2026-10-01

The earlier missing-range limitation is now resolved from the local provider transcript:
requested start 6,500/end 16,000; canonical source length 3,621, already delivered in full.
The exact request fails without an LLM call. Feedback, abort-receipt and rejection-counter
gaps were reproduced through local MCP/transport; 44 existing related tests still pass.
See [the incident report](evidence-read-range-incident-20261001.md). The original run
bundle remains preserved; no runtime fix or additional live call was made in this audit.
