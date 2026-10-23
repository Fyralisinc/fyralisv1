# Context computation latency qualification — 2026-09-30

## Outcome

Runtime commit `b163c4b6252d9fba31432aaa6526fc1ee69934c9`, branch
`codex/context-compute-latency-20260930`, passed isolated live Alpen batch 124.
Exact 12/12 planned routes published, no unexpected routes, one physical model
invocation, zero tool rejections and zero repair requests. Model remained
`gpt-6-sol` with high reasoning. Worker exited after the single batch. Model
answers were not reviewed; this proves mechanical execution, not semantic quality.

## Changes and lifecycle

- Native context preparation shares one candidate/vector corpus across its questions.
  Per-question ranking and fresh selected Object/alias/Evidence checks remain.
  Each new operation or identity snapshot loads afresh; no cross-call authority cache.
- Batched selected revision/support and identity checks replace per-row SQL.
- Object lookup skips full reconstruction only for unchanged issued coverage after
  fresh authorization. New roots/snapshot/Search coverage still prepare context.
  Native and staged consumers honor explicit empty deltas.
- Initial prompt compaction removes repeated metadata and encodes empty owner sections
  as handles. Independent reconstruction preserves definitions, ordering and scope.
  Tool deltas, repair packets, durable schemas and receipts are unchanged.
- No migration, configuration, feature flag, persistent cache or background worker added.
  All old failed bundles/receipts are preserved. No temporary compatibility path added.
  Ordinary non-joint preparation keeps its existing operation boundaries, while the
  shared discovery SQL improvements apply to its consumers too.

## Cheap proof before live spending

The same saved Alpen final context was profiled read-only, forcing discovery-result
cache misses while reusing stored vectors and forbidding providers/cache writes.

| Measurement | Before | After |
|---|---:|---:|
| Cold preparation | 65.149 s | 15.366 s |
| Recorded SQL statements | 7,058 | 1,669 |
| Questions | 26 | 26 |
| Candidate corpus loads | One per question | 1 |

Cold preparation decreased **76.4%** (4.24x faster). The complete prepared turn
SHA256 is identical to the frozen previous runtime:
`9a845582e0dc724df4b3e33701a902abab060fc6051a331743a074a5860dfeae`.
This is a component comparison on saved context with warm vectors, not a controlled
live whole-batch speedup. Initial packet compaction independently saved 1,092 local
o200k tokens (1.91%) on the saved previous request; this is a modest optimization.

The fail-fast integration gate caught a partial Goal session test fixture lacking a
snapshot. It now constructs a real session; success/failure coverage markers are
asserted. The failed gate is preserved. Final gates: **449 integration tests + 72
provider-boundary tests = 521 passed**, no skips/errors/failures. Focused discovery
controls cover parity, history, reader/database/snapshot/model isolation, exception
cleanup, revoked aliases and revoked Evidence. Ruff, mypy (235 source files),
architecture, public contract snapshot and diff checks passed.

## Live timing — batch 124

| Non-overlapping phase | Seconds |
|---|---:|
| Startup before runner | 1.365 |
| Host before provider | 23.731 |
| Provider outside measured tool intervals | 163.750 |
| Tool intervals inside provider | 60.206 |
| Host after provider | 42.869 |
| Runner total (excluding startup) | **290.556** |

Provider inclusive time was 223.956 s; host outside provider was 66.600 s.
Startup plus runner was 291.921 s. Provider outside tools includes model computation,
generation, provider queues, network and CLI overhead; telemetry cannot separate them.
Do not call it measured reasoning time. Startup instrumentation found imports 1.224 s,
embedding construction 0.076 s, runtime composition <0.001 s. The prior unexplained
75-second setup delay did not recur; its historical cause remains unproven.

Nested details (do not add these to the table again):

- Six context preparations: 70.887 s total. First 18.710 s; post-identity 11.462 s.
- Two Search tools: 33.551 s, of which actual Search phases took 10.731 s; most of
  the remainder was context preparation. They delivered one State entry and ten
  Evidence definitions in total, with no repeated definitions recorded.
- Two Goal tools: 15.282 s; one Object tool: 10.994 s (identity lookup itself 0.268 s,
  followed by 10.708 s context preparation).
- Two narrow Evidence reads: 0.257 s. Publication: 34.648 s inclusive of nested work.
- 28 embedding requests: 13.130 s summed, 49,265 locally estimated input tokens.
- Reported cumulative model usage: 508,699 input, including 428,800 cached;
  7,927 output, including 3,093 reasoning output. These are cumulative across the
  tool conversation, not the initial prompt size. Initial prompt: 45,045 local
  cl100k tokens. Dollar cost was not reported by the runtime.

Previous live batch 123 took 416.137 s (19 sources), versus 290.556 s here
(12 sources). This is descriptive only; different source content, model trajectory,
Search questions and cache state prevent a controlled whole-batch speedup claim.

## Remaining bottlenecks, in order

1. **Provider time outside tools: 163.75 s (56% of runner).** The largest bucket is
   now the model/provider conversation. A further database change cannot remove it.
   To attribute reasoning versus output versus provider waiting requires finer provider
   telemetry; changing reasoning level or dropping context would require a quality gate.
2. **Repeated context refreshes.** Their 70.89 s plus Goal preparation remain the
   clearest host-side target. Two Search operations spent about 22.82 s refreshing
   context beyond the Search itself; the Object lookup spent 10.71 s refreshing.
   A next optimization should prove incremental context computation against full-turn
   parity, including new roots, retained State, Goals and authorization changes.
   This qualification does not justify skipping changed-context review.
3. **Publication/validation remainder.** Post-provider work is 42.87 s. This needs
   scoped profiling after subtracting its nested context work, not another blanket
   cache. Narrow Evidence reads are now too small to be a useful latency target.

No additional changes or live calls were made after this successful bounded gate.

## Receipts and preservation

Bundle: `/Users/rachinkalakheti/fyralis-company-trial-alpen/context-compute-qualification-20260930-34`

Database: `fyralis_alpen_context_compute_20260930_34`, cloned unchanged from preserved V33.

Key files: `performance-gate.json`, `gate-acceptance.json`, `integration.xml`,
`integration-first-failure.xml`, `manifest.json`, `startup-phases.jsonl`,
`timing-breakdown.json`, `phase-metrics.json`, `latest-metrics.json`,
`final-verification.json`, and `batch-0124/execution-summary.json`.

Final verification: runtime/worker hashes unchanged, source database counts unchanged,
its 12 selected routes remain pending, prior publications preserved, worker stopped.
The broad Alpen continuation and existing paused monitor were not resumed.
