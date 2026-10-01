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

Pending: one isolated batch 126, unchanged gpt-6-sol/high, one physical call maximum,
stop before repair and after the batch. Require actual tool-use and reuse timing before
claiming the live path was exercised. No broad continuation or model answer review.

Receipts: `/Users/rachinkalakheti/fyralis-company-trial-alpen/batched-resolve-read-qualification-20261001-36`.
