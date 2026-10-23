# Assimilation context reuse qualification — 2026-09-21

## No-model comparison

Replayed the saved seven-record Alpen bootstrap snapshot against the preserved interrupted clone02.
Two full bootstrap selections returned exactly equal ContextBundles. Initial selection took52.220s;
repeated selection took53.479s. Three reuse/reauthorization reads took0.098s,0.053s and0.058s.
The optimized path retains the exact bundle and reauthorizes its members; it does not rerank.
This measures host context reuse, not whole-model latency. No model calls were used for comparison.
Receipt: `artifacts/assimilation-context-canary-20260921/benchmark.json`.

## Bounded live scope

Two real records from original ordinal21: STR-3847 deployment closure and Slack operator-count
proposal. Fresh clone `fyralis_alpen_context_20260921_01` of paused run5; source bodies untouched,
fresh linked reassessment routes. gpt-5.6-sol medium, one physical call,300-second timeout, no
automatic retry. Search available but not forced. Goal/State semantics judged against a frozen
source-specific expectation file, not merely completion. Original run remains paused.

Private artifacts: `~/fyralis-company-trial-alpen/context-reuse-canary-20260921-01`.
All current source/migrations frozen with SHA-256 manifest; native prompt v97. Preflight digest:
`06e1dd23b5581a6324553d6f3f312107d992fda7fb92f97ddec3d1e3023a3eeb`.
The subset inherits the original seven-record mandatory-context upper bound conservatively;
trigger character/byte counts and exact membership are recomputed for the two-record subset.
The benchmark harness initially decoded a strict datetime via Python-mode validation; fixed to
JSON validation before any retrieval/model call and preserved that preparation error log.

Status: the one-call live canary completed and zero-call replay passed. No bulk resume, new runtime edit, schema or migration introduced
by this qualification. A Search-free result cannot qualify the live Search branch.

## Live result

One model session completed in208.502 seconds. Tool spans were15.021s for identity/context update,
8.013s for Search and3.005s for mechanical staging. No rejected staging or repair calls occurred.
Both exact routes published. Saved two State versions (one revision and one addition) and one
inferred Goal. Replay made zero calls and changed no State, Goal, investigation or call-budget rows.
All frozen runtime hashes verify; original run5 remains566 State versions/zero Goals, paused.
No qualification model process remains running.

Semantic inspection passed the bounded criteria. Deployment closure supersedes the earlier testing
blocker while preserving ongoing tests and optional ArgoCD auto-sync. The first-name Bibek remains
unresolved. Search checked whether the four-operator proposal had been accepted and recovered
meeting/Jira material. State retains that acceptance is unproven. The Goal belongs to the actual
Slack actor, has inferred standing, and explicitly describes a proposed target awaiting alignment.
Current Goal status is active; inferred standing/text carry the unconfirmed authority distinction.
The two State effects preserve original Evidence, retrieved support, and predecessor history.

Reported input269,170 tokens:213,760 cached (~79.4%),55,410 uncached. Output4,724 including2,835
reasoning tokens. The preflight75K input estimate is not a cumulative conversation cap; tool turns
reuse context and reported total exceeded that estimate. The one physical-call cap was respected.
This is still expensive for two trigger records. Host ranking reuse is proven faster; whole model
latency and token efficiency are not declared optimal or causally improved against a matched live
baseline. The saved-context comparison and this smaller live batch answer different questions.

`codex_cli.py` and `fake.py` changed concurrently after freezing (Learning work); this run did not
adopt those changes. The observed CLI difference is in the unified Learning prompt, not this
assimilation path. No blanket qualification of all concurrent checkout changes is claimed.

Artifacts include benchmark, live-summary, exact replay and closeout receipts. Private full traces,
source-specific review, outputs and original failed preparation log remain in the frozen directory.
No runtime/schema/configuration changes were made in this qualification. Added proof artifacts and
report; updated current/journey records. No new architectural decision, reusable implementation
lesson or agreed deferral required decisions/learnings/TODO changes. Frontend, broad-corpus and
operational throughput remain separate qualifications. No bulk resume.
