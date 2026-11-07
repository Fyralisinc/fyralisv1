# Coverage, provenance and limits

## 1. What was reviewed

The audit combines current source, exact AST/source custody, the existing authored backend semantic reconstruction, registered current tool contracts, actual caller candidates, the recent end-to-end latency investigation and prior failure/qualification evidence. Current code and receipts take precedence over older plans. This is a Learning audit from product purpose through its immediate boundaries, not a fresh full-system implementation review.

| Scope measure | Exact count / meaning |
| --- | --- |
| Files | 42 Learning/direct-collaborator and explicitly selected shared-boundary files. |
| Selected functions | 727, including nested callback functions; every entry has a declared contract, process explanation, calls, persistent relation candidates, local raise sites, fingerprint and component finding account. |
| Selected classes | 157. |
| Class-body declared fields | 778 annotations/defaults; not all persisted, model-authored or simultaneously applicable. |
| Instance-state assignment sites | 296 writes to `self.member` inside selected spans; not complete alias/mutation analysis. |
| Explicit mutable closure declarations | 13 `nonlocal` sites; captured mutable dictionaries can change without `nonlocal`. |
| Declared typed connections | 707 input/return/field references within the selected types, indexed separately from actual runtime wiring and allowed authority. |
| Selected function-span lines | 26,934 union lines, without double-counting nested function spans. This includes syntax, not a claim of fresh line-by-line semantic adjudication. |
| Whole shared files | 63,184 lines in the containing files; **not all are Learning and not all were reread for this audit**. |
| Prior reconstruction custody | 38 whole files still match exact prior source hashes. Four drifted files have18changed/new function bodies, including enclosing/nested overlaps. |
| Current semantic explanation coverage | Prior index matches723selected functions. Current delta review supplies18overrides;33additional entries whose prior anchor did not yield standalone prose were inspected directly and explained. No selected function is intentionally left with a placeholder description. |
| Registered native tools | 11; generic schemas have328leaf alternatives across branches. Dynamic current-question contracts remain separate. |

### Included modules

The [module index](modules/README.md) is the exact file list. It includes the scientific loop and its types/validators, work/pending/assessment/repair modules, capabilities and inquiries, worker/automation/Goal/targeted/teaching adapters, wire/handles/material delivery, physical CLI/transport/accounting and current composition roots. Retrieval, State, answering, product Ask/Goals, shared semantic API/config and large provider modules are explicitly scoped by selectors in the inventory builder.

Frontend source and browser behavior are excluded. Product Ask/Goals are consumer boundaries in this audit, not a renewed semantic review of all their functions. Upstream Assimilation is traced through completed units/observed-State handoff, not every connector or assimilation implementation. Optional Work remains off and is reviewed only at its Learning adapter.

### Exact current delta

| File | Difference from prior reconstruction | Current audit treatment |
| --- | --- | --- |
| `app/learning_worker.py` | Compact control projection and ordinary-versus-failure resume/history behavior | Current methods explicitly described; full history remains operator-visible. |
| `providers/codex_transport.py` | Verified process-group cleanup handling after denied signal | Current helper/nested signal behavior described; live/unverified/nonzero faults still refuse. |
| `providers/codex_cli.py` | Standalone work/terminal handoff and related local callbacks | Original hard limit and physical usage settlement distinguished from native result. |
| `retrieval/postgres.py` | Fresh source-batch transaction/snapshot/membership reuse | No cross-boundary permission cache or relaxed full-input authority inferred. |

The first two historical runtime repairs and the later source-only worker/retrieval optimization do not all share deployment status. Frozen27 remains the active qualified runtime. Current source includes unpromoted candidate changes. The [delta receipt](evidence/reconstruction-delta.json) names exact old frozen sources and function fingerprints. “Current source” is never used as a synonym for “currently promoted.”

## 2. Strong evidence behind the ranking

The completed [end-to-end latency report](../../reports/learning-e2e-latency-investigation-20261105.md) supplies saved-event/native read-only evidence, not new paid trials for this audit.

| Observation | Supported conclusion | Limit |
| --- | --- | --- |
| Forty successful contacts average221.21s:31.38outside CLI,49.60observed tool/callback union,140.23CLI remainder | Tool/protocol work and native preparation are material; host-history work is not the whole delay | Client spans are poll-quantized. The remainder is not a direct measurement of pure model reasoning, network or prefill. |
| Seven complete four-question frontiers take14.83–23.15min | Serial multi-question/conversation work dominates elapsed frontier time | Four is a cap, not a requirement. Semantic overlap or unnecessary research was not proved for all questions. |
| Eight contacts end without a terminal question, all normally accounted/checkpointed | Partial work/late finalization can consume another contact | Not eight transport crashes or eight wholly wasted contacts. Saved research can carry forward. |
| Five submissions checkpoint at zero work time; some earlier reference errors | Eligibility/correction/terminal timing interacts with latency | Does not establish every late submission was avoidable or merely formatting. |
| Two context shapes traverse96–97prior contexts and47sources per fresh authorization, about6swarm/12scold | Repeated graph work is measurable and grows with accumulated dependencies | Two retained shapes, not every question; nested inclusive profiler time is not additive. |
| One sampled exact-source plan scans28,935rows to return one, repeated query family costs about1s per graph | Improve exact lookup and repeated work where equivalence is proved | Not proof all locators have this plan or that indexing solves the complete contact. |
| Large history loaded/projected repeatedly | Compact control projection is justified | UPDATE/TOAST/WAL write amplification was not directly measured. |
| Matched committed27→candidate→27 times41.426/40.557/39.778s | Candidate preserved the tested operation but did not qualify overall speedup | The workload does not measure the normal checkpoint path's main history benefit. Do not rerun until timing turns green. |

No new runtime latency or failure-incidence claim is made here.

## 3. Prior behavior already implemented

These are current facts to preserve, not new audit proposals: host discovery numbering; stable issued handles; selected-support identity binding; omission of host-owned request target; host-bound post-publication review; optional exact full eligible quote; counterexample-to-falsification derivation when applicable; flat native local-inquiry observations; normal checkpoint continuation in the existing worker; terminal reserve within the original240s; and verified absent-group handling of a denied cleanup signal.

The worker-history and fresh-source-batch source changes are implemented but unpromoted. Calling those findings “new fixes to implement” would repeat earlier work. Their fixed full-operation performance gate remains failed; the audit neither changes that gate nor promotes the candidate.

## 4. What static evidence cannot prove

- Direct call expressions and repository basename matches do not resolve callbacks, inheritance, runtime monkeypatching or external consumers. No-caller counts are not deletion permission.
- Field annotations/defaults and SQL string names do not establish actual use, transaction atomicity, semantic necessity or authority by themselves.
- Reusing a source-matched authored semantic reconstruction is evidence reuse, not a claim of freshly reading every shared line again. Changed bodies are explicitly separated.
- Every function has an explanatory account, but not an independent runtime trace or an individual semantic-value verdict. Removal judgments are at named responsibility/contract boundaries; helper membership alone does not make a helper redundant.
- No static map can establish that fewer questions, shorter context or a weaker assessment policy yields equally good company understanding. Those are named semantic evaluation gaps.
- A smaller architecture cannot guarantee zero bugs or cover every possible future case. The acceptance gates cover evidenced failure families and plausible boundary cases; untested paths remain explicit.

## 5. Audit-only acceptance and preservation

The executable gate for this documentation task is source/hash/coverage/link and scoped text review. No application tests, model calls, server launch, native recovery or database writes are needed. Audit-generation scripts parse current source/metadata and inspect local registered schema metadata with inert callbacks; they do not run research.

`artifacts/learning-simplicity-audit-20261105/verify_audit.py` verifies selected source hashes, current delta coverage, catalogue counts/descriptions, local links, declared test anchors and compact preservation of the current held run/ledger pins. Its receipt is [audit-check.json](evidence/audit-check.json). A passing audit check is not a passing implementation, latency or live semantic gate.

The initial link-parser check mistook Python snippets for Markdown links; its failed receipt is retained under the audit artifact root. Ignoring inline-code spans corrected that documentation checker. It did not reveal an application failure or trigger any runtime action.

Current preservation check uses compact status/usage/file hashes and process identity, not another full recovery-history load or whole dependency reauthorization. A reused numeric PID must be distinguished from the original controller by its actual command; no unrelated process is stopped.

### Unfinished work, stated plainly

This audit has not implemented the proposed smaller protocol, established safe capacity-failure recovery, promoted source candidate28, completed the original frozen10393 backlog, proved fresh111version consumption through10504 or executed the remaining relevant Goal/Next/product Ask semantic proof. It has not shown sustained production reliability or an end-to-end latency reduction. Later Alpen remains paused and original033remains held.
