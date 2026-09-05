# State multi-path selection: authorized 500-signal run

The user requested another 500-signal run after the provider-free implementation gate. This
authorizes one fresh assimilation-only run of the current demo-branch code, not another baseline,
automatic reruns, Learning, prompt tuning, a larger corpus or demo activation.

Checkpoint the already-tested changes and use the unchanged
`scripts/run_assimilation_only_pilot_200.py --authorize-live --signals 500` runner. Reuse the
immutable input at
`fyralis-state42-scale-1000-artifacts/727efaf9/runs/live-20260901T232310Z/input`, whose compressed
signal-file SHA-256 is `91bdabb8ca1651e115bc216e3b1b20008b930746caa66f4aaf7d0eec6db37477`.
Store this run separately under `.demo-runs/state-multipath-500/` in the demo worktree.

Scope: fresh uniquely named database, first 500 signals only, 25 true width-20 batches,
gpt-5.6-sol/medium, 480-second per-call timeout, 50 physical calls including repair/Search,
200,000-character whole-prompt ceiling. Learning stays absent. Existing composition restarts
every 100 signals. Preserve the failed receipt if the run fails; do not repair or rerun mid-gate.
The nominal State working set is 24 entries/12,000 question-answer text characters, with exact
correction and synthesized-governing inputs protected. These are unchanged tested settings.

Use existing input validation, receipts, exact request/response logs, events, export and database
dump. Check source invariance and report actual completed batch membership, not just ingestion
cursor. Retain the new database and immutable bundle for review, alongside all earlier runs.
No preflight model calls or heavy source tests; reuse the preceding 86 focused checks.

Review operational completion, calls, latency, prompt size, selected-State exposure and a bounded
semantic sanity check against the saved source. Reduced context does not prove precision or
recall. This known synthetic corpus does not qualify unseen generalization, the frozen material-
claim v2 assay, Search-dependent answers, Learning or production operation.

Lifecycle: add this scope note and one run bundle/report; update meaningful journey/TODO records
at closeout. No runtime, public contract, schema, migration, configuration, prompt, test, provider
or UI changes for the run. Preserve all old receipts, databases, inputs, branches and other
worktrees. Nothing is superseded, retired or deleted; no new compatibility mechanism.

## Closeout

One attempt completed at `97adf9d4`: `live-20260903T030840Z`, all 500 signals / 25 width-20 batches,
30 calls / 1,606.673 seconds, zero Learning/Search. First-call timeout recovered on the existing
second attempt; four semantic repairs succeeded. The strict failed-call receipt is preserved.
No normal-call candidates were omitted (largest pool sixteen), so precision/reading reduction is
not established. Five generic routine-status claims entered State as new dimensions after rejected
revisions. All eight material project trajectories and eight vendor relationships survived.
Source/receipt/export/dump digests verify. The initial review's overstrict within-batch ordering
check is preserved and corrected by a separate membership adjudication. Report:
`docs/reports/state-multipath-500-20260903.md`. No automatic rerun, source change or activation.
