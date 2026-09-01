# Retrieval resilience qualification — 2026-08-11

## Verdict

The current retrieval bytes passed the repository's complete provider-free gate, two additional
full-suite order-variance runs, a fresh sealed 30-signal deterministic assay, the disposable
100k-Evidence/100k-Proposition indexed scale diagnostic and a fresh 30-signal
`gpt-5.6-sol`/`medium` repeat. A separate earlier run over the same runtime digest also passed the
full live assay.

This is strong local-system and bounded live-model evidence. It is not production proof: live
embedding transport, application activation, remote-source freshness/recovery, multi-host chaos,
deployment, statistical model qualification and an operating SLO remain outside the tested
boundary.

## Exact proof boundary

- Git head: `fa0c118f3b223225878eb80a7f0a5f46f71788fc`.
- Retrieval/live runtime digest: `776a8637062861aa234aca5e0500b48a1cba56f55cf0ee96bf90490b9b62f0d2`.
- Cloudflare manifest digest: `04f05eee99ca1169ca425d73c18b3c258c5a828d27d439e68a53a277be3f70c6`.
- Frozen official-source fixture digest:
  `5b5ab0898cbde1093061b06f9aa8ce7df6c8933416ccc1405ab037dbb0ab008e`.
- Canonical store: disposable local PostgreSQL 16 with the repository migrations.
- Live semantic provider: Codex CLI, `gpt-5.6-sol`, medium reasoning, one Search round per case and
  a hard ninety-physical-call ceiling.
- Vector lane in the sealed assay: pinned immutable local deterministic embeddings. This proves
  pgvector mechanics, filtering and canonical rehydration, not live embedding-model quality.

## Executed proof

### Repository and order-variance gates

- `make check`: PASS — Ruff format/lint, strict mypy over 81 source files,
  architecture/contracts, I0-I9 and 282 tests.
- Full pytest with `PYTHONHASHSEED=1`: PASS — 282 tests.
- Full pytest with `PYTHONHASHSEED=31337`: PASS — 282 tests.
- Aggregate in this qualification: 846 passing test executions with no failure. The alternate hash
  layouts add pressure against accidental set/dict ordering in compilation, fusion, deduplication,
  hydration, journaling and replay.

The suite covers access-before-ranking and hidden-record noninterference; strict Object scope and
empty-scope short-circuiting; exact-result survival under full budgets; bounded multi-need Search;
order-independent fusion; pinned snapshot replay; later-state exclusion; stale/unavailable vector
fallback; immutable vector-generation replay; deterministic truncation; hostile source escaping;
unissued/inaccessible citation rejection; complete-draft repair and atomic failure; question-mode
write rejection; coverage-change release failure; crash/replay windows; stale Memory conflicts;
retry limits; duplicate delivery; oversized mandatory-lineage failure; durable generation fencing;
and source/Object reconciliation history.

### Fresh provider-free 30-signal assay

- Result: PASS in 60 semantic calls.
- Workflows: 30/30, consisting of 25 assimilation cases and five read-only questions.
- Retrieval: exactly 30 forced Searches; every evaluation-issued context omitted its gold official
  Evidence while retaining the unchanged raw bootstrap counterfactual.
- Canonical result: 22 exact current Propositions, three superseded predecessors and all 22 final
  semantic slots.
- QA: five cited answers; every citation resolved to the newly retrieved gold Evidence; Memory was
  unchanged for every question.
- Matrix: exact, lexical, vector, Object, Source, actor, Evidence-time, provenance, lifecycle and
  revision pathways; 216 vector candidates; restricted distractor excluded; authorized access
  control retrieved.
- Receipt SHA-256:
  `0b519cb4475804175cd907429f1500f71f47ba8a431dd7f00d85fd40fd5c7b7c`.

### 100k/100k indexed diagnostic

- Result: PASS with 100,000 Evidence rows and 100,000 Proposition rows.
- The hidden exact-token distractor was inaccessible and did not interfere.
- Bootstrap returned a 140-character closed context in 29.727 ms.
- Search returned the visible Evidence and Proposition in 17.021 ms.
- PostgreSQL used `evidence_items_content_fts_idx` and
  `memory_propositions_meaning_fts_idx` through bitmap index scans.

These timings are one local warm-environment observation, not an SLO, throughput result, cold-cache
result or production-capacity claim.

### Fresh live 30-signal repeat

- Result: PASS in 61 physical model calls, below the ninety-call cap.
- All 30 signals completed and used exactly one Search; one invalid final draft was repaired on the
  next permitted attempt.
- Provider transport: zero failures, zero timeouts and zero protocol errors. Recorded model-call
  duration was 393.642 seconds total, 6.453 seconds average and 12.933 seconds maximum.
- Assimilation: every one of the 25 sealed semantic slots was accepted as a grounded write or a
  same-gold already-covered `no_change`; the three February guidance predecessors were superseded.
- QA: five of five questions were answered, each cited the newly retrieved official Evidence and
  each preserved Memory byte-for-byte.
- Final state: all 22 semantic slots were present and no unmapped current Proposition remained.
  The model compressed those slots into 15 current Propositions, so the scripted oracle's 22-row
  topology was intentionally not required in the live lane.
- Matrix: all ten pathways, 188 vector candidates, restricted distractor excluded and authorized
  access control retrieved.
- Receipt SHA-256:
  `6f4a4ff9b186082d75cb88e82757394a012373111ece281f20fbe8510fe7f7bc`.

### Current-byte repeatability evidence

An independently saved live receipt over the same Git head and runtime/manifest/fixture digests
also passed in 61 calls with one successful repair, zero transport errors, all 30 Searches, all 22
semantic slots, three predecessors, five cited read-only answers and all ten pathways. Its live
topology used 13 current Propositions and 180 vector candidates; the fresh repeat used 15 and 188.
The stable semantic/citation/access outcome with variable valid row topology is encouraging bounded
repeatability evidence, not a statistical qualification.

## Remaining gaps

1. TODO-20260810-019 remains deferred: the live embedding provider, generation projection and
   activation schedule, production injection, lag/health reporting and quality/latency/cost proof
   were not exercised. Default application composition still omits the candidate backend.
2. TODO-20260810-021 remains deferred: the corpus was frozen; no connector polling, remote-byte
   provenance, revision detection, checkpoint recovery, outage behavior or freshness/lag SLO ran.
3. TODO-20260810-017 remains deferred: lifecycle/system-time retrieval is tested, but correlated
   semantic/event-time predicates and the typed temporal pair JOIN are not implemented.
4. PostgreSQL was local and disposable. Process kills, network partitions, disk exhaustion,
   replica lag, failover and multi-host worker contention were not injected.
5. Two complete live passes cannot establish a failure rate or broad language/domain
   generalization. Token usage and monetary cost were not captured by the harness.
6. No provider or embedding backend was selected in application composition, and no deployment or
   production traffic was authorized.

## Record disposition

This qualification changes the current proof position but makes no architectural decision and
resumes no deferred scope. `decisions.md`, `todo.md` and `learnings.md` therefore need no new entry;
the topology-versus-semantic lesson was already recorded in LRN-20260810-055 and the live evaluator
boundary in LRN-20260811-060.
