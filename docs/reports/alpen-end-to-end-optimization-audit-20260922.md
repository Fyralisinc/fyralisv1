# Alpen assimilation optimization audit — 2026-09-22

Status: read-only analysis. The Alpen v108 worker and monitor remain operator-paused. No model
call, route mutation, database write, migration, prompt change, or runtime change was made for this
audit. The current checkout has later v109/v110 prompt and bounded-retrieval changes; historical
v108 receipts are observations of their frozen runtime, not a compatible live control for those
changes.

## Scope and proof boundary

The examined execution database is `fyralis_alpen_full_20260922_v1`. Its frozen v108 preflight is
`~/fyralis-company-trial-alpen/full-run-20260922-v1/preflight-v108-batch30-expanded.json`
(SHA-256 `8bd779d6bdd8ad4e5402be3f56ff86fe0d2211b4e3688d3a22559716859d3c73`). The exact
authorized first-half target is 1,746 batches and 13,158 Evidence records. At inspection, 36
batches were complete, 317 routes published, one batch remained interrupted/running, and the
remaining routes were pending. The analysis uses 36 completed live CLI event/usage traces from
v108-01, the batch-30 recovery canary, and v108-04, plus their review receipts, preflight, read-only
PostgreSQL queries, current code, and prior versioned repair reports. The interrupted calls and
sleep-affected batch attempt are excluded from normal latency medians. This is a measured early
mixed-source sample, not a forecast of the later Slack-only batches or a semantic-quality pass.

CLI `turn.completed` usage is cumulative across internal model/tool rounds. One CLI process is
not one inference. Inter-tool time includes provider inference, generation, scheduling and
transport; the trace cannot divide those further or assign all of it to reasoning.
Across these 36 processes, elapsed time and reported output tokens correlate strongly
(`r=0.993`); longer, harder batches also produce more output and tool rounds, so this is a
prioritization signal rather than proof that generation alone causes the delay.

## End-to-end component inventory

| Component | Measured or inspected result | Optimization implication |
| --- | --- | --- |
| Source fetch and import | All 26,351 records were already imported before Think. No per-record fetch sits in the observed batch attempts. | Not a measured live-Think bottleneck. Sync speed needs a separate source-run trace. |
| Preflight and batch membership | The current target has 13,158 records in 1,746 batches: mean 7.54, median 8, only 16 batches of 30. The remaining 13,193 records occupy 443 batches, 420 of size 30. | The first-half call count is the largest structural opportunity. |
| Batch-budget application | Original preflight packed under a 21,500-character mandatory bootstrap allowance. The `expanded` receipt changed that allowance to 40,000 and the rendered-envelope guard to 300,000, but preserved the original 2,189 batch memberships and digest. | A larger allowance did not reduce this run's batch count. Any new grouping requires a new versioned preflight and qualification. |
| Per-batch preparation before CLI | Excluding the interrupted recovery attempt, 35 complete attempts spent mean 58.6 s and median 57.1 s before the CLI process started. | Historical v108 automatic lexical bootstrap dominated much of this. Do not project this duration onto the repaired query. |
| Automatic retrieval bootstrap | Old batch-36 bootstrap took 53.94 s with 756 OR terms and a corpus-wide match. Current 24-term code took 3.49–4.73 s on five read-only saved-batch probes; two post-identity refreshes took 3.00 and 3.36 s. Optional candidates changed. | Existing repair has a large *local* timing win; live semantic relevance and compatible preflight remain unqualified. Do not skip post-identity refresh because its context changed. |
| Object/identity candidate preparation | Read-only current-code preview across 13 saved sources took 6.35 s. Each returned 64 candidates; median source produced 280 name hints. A profiled source made 407 SQL calls and 71 connections, largely through per-candidate hydration. | A real N+1 scaling point. Batch-load candidates under the same visibility/cutoff checks, but the observed cost is well below model time. |
| Initial model envelope | Across 38 saved requests, median prompt length was 137,137 characters. Median identity candidate-card material alone was 31,828 characters, 23.9% of prompt length, with about 339 distinct cards. The trigger text is referenced by the identity section rather than copied there. | Improve candidate relevance and hydration before trimming authority-bearing context. Prior schema phase delivery already removed an initial redundant staging schema in newer code. |
| Native provider conversation | 36 completed CLI processes totaled 21,515 s, median 551.5 s per process. Local MCP tool intervals were about 3,371 s (15.7%); roughly 18,144 s (84.3%) occurred outside those intervals. | Fewer dependent turns and fewer whole conversations matter more than small SQL savings. Do not label all non-tool time as reasoning. |
| CLI process startup | `thread.started` arrived a median 2.0 s after process start, maximum 3.0 s in the 36 completed calls. | Process launch is not the source of multi-minute calls. |
| Provider token accounting | The 36 completed processes reported 44,906,957 input tokens, 41,505,536 cached input (92.4%), 531,169 output, and 154,913 reasoning-output tokens. | Gross prompt reduction alone is a poor cost proxy. Preserve the native cache advantage; compare cached, uncached and output tokens separately. CLI receipts do not expose all cache-write/billing detail. |
| Identity apply and repair | 147 `apply_identity_decisions` tool calls consumed 2,505 s of local-tool time; median was 4 s, but 34 took over 30 s and together consumed 2,116 s under old retrieval. Review receipts recorded 91 rejected identity submissions: 39 ambiguous locations, 20 omitted pending mentions, 17 unissued targets, 13 absent/mismatched source quotes, and two other novelty cases. | Remove preventable repair *rounds* while retaining explicit identity judgment. Historical long callback times include retrieval refresh; they are not 67 seconds of Object SQL. |
| Explicit Search | 39 `search_memory` calls consumed about 294 s, median 8 s. The read-only 24-term repair changes automatic bootstrap, not explicit Search. | Search is important for quality and currently a modest time share. Tune only on queries with demonstrated slow plans or missing decisive Evidence. |
| Goal and Investigation lookup | 50 Goal lookups consumed about 145 s (median 3 s); 30 Investigation lookups about 39 s (median 1 s). Six Goal lookups were rejected for scope/shape errors. | Better issued-scope guidance may save model turns; query micro-tuning is lower priority. |
| State/Goal draft and validation | 94 State staging calls consumed about 311 s (median 3 s); 54 returned `settled:false`, while 39 settled directly. There were 19 amendment calls and 74 draft reads. Rejection evidence includes 15 `goal_object_not_grounded` errors, 14 unissued-handle errors, 12 incomplete Goal-catalog errors, and source-review coverage errors. | Repair-loop reduction is high value. Keep trusted validation; fix recurring wire/grounding mistakes and test that valid State survives Goal-only correction. |
| Post-provider admission/publication | From process completion to completed batch attempt, median 8.1 s and mean 8.4 s across 36 calls. | Not a leading latency target. Preserve atomic admission, route publication and audit receipts. |
| Lease and interruption recovery | One sleep-affected attempt made its pre-CLI interval about 14,404 s. The lease/worker-context bugs and durable retry were separately repaired; the failed receipts remain preserved. | Reliability issue, not normal steady-state throughput. Do not use it in average batch-speed claims. |
| User-facing State/Goal quality | Earlier run5 had major omissions. Current v108 has later-source Goal-context findings; v109/v110 changed the contract but has no live bulk parity proof. | A faster run is not useful if it accelerates stale or incomplete company understanding. Every promotion gate includes semantic review. |

The local-tool figures overlap the provider interval; they must not be added to the provider total.
The 36 completed attempts comprise the first 317 trigger Evidence records. The first-half source
mix is 3,753 Fireflies chunks (median 3,949 content characters), 2,035 Notion records (median
3,605), 2,855 Jira records (median 781), 4,261 Slack records (median 174), and 254 web records.
The rest of the preflight is entirely Slack, explaining why its batches already reach the size-30
cap. Cross-source round-robin ordering is retained in the estimates below.

## Repacking calculation, without changing the frozen run

I reconstructed the preflight's mandatory character-cost formula from the stored record order,
current Evidence, source-descriptor metadata, binding costs and Object labels. It reproduced the
saved per-batch character cost exactly for 2,153 of 2,189 batches; the 36 differences are at or
around already-processed batches whose identity bindings have since changed. Only one batch after
ordinal 36 differed. Repacking that same ordered corpus under different mandatory budgets gives:

| Mandatory bootstrap allowance | Full-corpus batches | Batches covering at least the first 13,158 records | Median size in that prefix |
| ---: | ---: | ---: | ---: |
| 21,500 (historical grouping) | 2,192 reconstructed; 2,189 frozen | 1,749 reconstructed; 1,746 frozen | 8 |
| 30,000 | 1,624 | 1,185 | 11 |
| 35,000 | 1,449 | 1,010 | 13 |
| 40,000 | 1,314 | 874 | 15 |

The 40,000-character calculation suggests roughly half as many *first-half conversations*, but
does **not** prove half the time or cost. A larger batch can increase identity decisions, output,
repair rounds and full-envelope size. The 874th calculated batch crosses the exact 13,158-record
boundary by 11 records; a new exact-prefix plan would split its last batch. Existing frozen batch
membership cannot be silently rewritten. A clean isolated clone and newly frozen compatible
preflight must test this before any production continuation.

## Priority order and smallest proof for each change

1. **Replan batch packing with full rendered-envelope checks.** On a clone, generate 30,000,
   35,000 and 40,000-character plans for the same exact 13,158-record prefix. Render the *complete*
   initial request, identity cards, later State schema and representative post-Search context; a
   mandatory-context sum alone previously failed to predict the provider envelope. Run a few
   paired live batches under the same model/effort and compare per-record latency/cost, complete
   source review, identity, Search, State, Goal, citations and uncertainty. Promote only a size
   that is both faster and semantically sound. This is the highest potential throughput gain.
2. **Cut repeated model repair turns on current native execution.** Start with the common
   `ambiguous_location`, omitted-pending-mention and unissued-target identity failures, then
   Goal grounding/catalog and source-review shape failures. Give the model exact structured
   locator/scope feedback; test deterministic validation or source-span disambiguation without
   making identity decisions for it. Preserve pending proposals and valid sibling State on
   correction. Paired frozen failures must show fewer rounds with no false merges or missed
   updates. This addresses the measured 91 identity rejections and 54 unsettled staging calls.
3. **Qualify the already-written bounded automatic retrieval repair.** Re-run identical saved
   snapshots with decisive authorized Evidence and access/revocation checks, then a small live
   semantic canary under a new compatible preflight. It has a measured local gain of about 50 s
   on the worst old bootstrap, but optional selection differs and the original p95-under-2-s gate
   has not passed. Keep post-identity refresh.
4. **Batch-load identity candidate details, then improve candidate specificity.** Preserve
   access, snapshot, source-support, ranking and pagination semantics while removing the 65-per-
   source connection/query fan-out. Compare exact candidate IDs, order and completeness on the
   13-source replay, namesake/permission/revocation fixtures and broad-source samples. Separately
   test better name hints or smaller initial pages against explicit lookup behavior; reducing 24%
   of prompt characters is useful only if it does not add enough lookup turns to lose the gain.
5. **Only then test provider/prompt changes.** Native currently gets 92.4% reported cache reuse.
   A prior rebased hard case was slower and more expensive at API-rate equivalents despite fewer
   gross tokens. Test output concision, lower reasoning effort or transport/cache changes one
   variable at a time on hard and sequential cases, including citations, goals and corrections.
   Retain native as default until cost, latency and semantic gates all pass.

Explicit Search, Goal/Investigation SQL, State-write SQL and publication are lower-priority
targets at their observed 1–8-second operation medians. Same-tenant parallel semantic commits
are not a simple throughput fix: later batches must see earlier accepted Object/State/Goal
effects, and introducing concurrent mutation would need an independence and recovery proof.

## Recommended measurement contract

Before the next live scale test, add content-free phase timings to the existing versioned receipt:
batch/member selection, initial bootstrap, identity preparation, prompt render, provider process,
each MCP tool, post-identity refresh, staging/admission and route publication. Record candidate
count, source count, tool outcome class, rendered bytes and reported cached/uncached/output usage
per physical call. Preserve current authority and do not log additional source text. This makes
future optimization claims attributable without relying on a misleading combined callback timer.

This audit changed documentation only. It did not supersede any active contract or migration,
remove a runtime path, or authorize a new preflight or Alpen continuation. Historical failed and
successful receipts remain intact.
