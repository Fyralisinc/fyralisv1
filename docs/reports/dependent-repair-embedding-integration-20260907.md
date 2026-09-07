# Dependent-change repair and State embedding integration — 2026-09-07

Branch: `codex/assimilation-world-model-prompt`.

A repair could reject an otherwise correct dependent revision, then leave the old answer behind
with an unsubstantiated KEEP. Related-State discovery and repair accountability are separate:
embeddings can expose a candidate, but similarity neither proves a dependency nor authorizes a write.

## Implemented behavior

An invalid proposal's REVISE/CLOSE remains a question that repair must resolve for the same owner
and entry. Repair may revise/close it, KEEP with issued Evidence including a current trigger and an
explanation, or SUPPORT with current Evidence corroborating the whole unchanged answer. A standalone
ADD or omitted decision cannot silently discharge the question. KEEP's assessment is a journaled
receipt; it does not become State support. Existing admission still controls source authority,
identity, temporal precedence, predecessor support and write scope. The semantic truth of the
explanation remains model judgment; an Evidence handle is not a semantic correctness proof.

Whole-proposal ABSTAIN remains possible with valid siblings. The required-entry coverage check now
recognizes this explicit unresolved outcome; it commits no sibling and records abstained trigger
accounting. The original proposal and repair scope are recovered from existing journal records after
interruption. There is no new pending-work queue and no claim of automatic retry after abstention.

General prompt/protocol: 55/22. State-only: 56/38. The supported old/revised comparison loaders both
use this current repair contract. Historical prompt files and receipts remain untouched.

## Actual embedding implementation used

Imported the uncommitted main-checkout State embedding implementation based on `0cf25683`, without
modifying main. Source hashes are recorded in
`artifacts/evaluation/dependent-repair-v1/embedding-source.json`. This includes OpenAI's existing
512-dimensional adapter, access-first State discovery, immutable-text vector reuse, frozen result
replay, historical Evidence hydration, and composition/CompanyYear/QA/Assimilation/Learning wiring.
The existing opt-in transport is preserved; no application database was activated. The imported
retrieval/003 migration creates only its two derived caches. No raw Evidence vector index is enabled.

Integration preserves this branch's broader QA context, soft Object anchors, correction follow-through,
reviewer retirement and dimension-veto retirement. Empty discovery fields are omitted on serialization
to preserve historical non-embedding snapshot wire shape. Current callers use `search`; there is no
`search_current` alias. No similarity cutoff is introduced as a write/admission gate.

## Verification and findings

- Real PostgreSQL tests form a launch schedule, a two-days-before-launch Review rule/current date,
  and independent Archive retention from the same source. A later launch-only signal proposes both
  changes. A source-authority repair must preserve the Review decision. Correct revision, justified
  KEEP, unassessed KEEP, historical-only assessment, unissued Evidence and whole-batch abstention are
  tested both normally and after interruption before repair. Archive remains unchanged; failed or
  abstained work saves neither changed date. Completed/failed replay uses no further embedding calls.
  These use a deterministic embedding transport and scripted semantic proposals: runtime proof,
  not a test of an LLM independently discovering the rule.
- Exact retained OpenAI vectors were replayed through the imported production discovery/store path:
  **11/11** required-source cases complete, versus **9/11** matched lexical and **6/11** native-off.
  Receipt: `artifacts/evaluation/dependent-repair-v1/embedding-replay/20260907T044959883587Z/receipt.json`.
  Zero physical provider calls, exact text lookup only, zero Evidence vectors, exact result replay,
  disposable database removed. This reproduces a previously measured synthetic retrieval result;
  it is not fresh live inference or full company-story qualification.
- An imported QA fixture assumed historical Evidence was absent initially. This branch's existing QA
  context already exposed it. The test now checks independent follow-up query embeddings, historical
  sources and replay, without claiming those sources were first discovered by that Search.
- Regression exposed a legitimate unchanged-answer corroboration repair. SUPPORT already carries
  current Evidence and a reason; forbidding it would unnecessarily block that case. The contract
  therefore accepts admitted SUPPORT, while plain KEEP needs explicit assessed Evidence.
- Regression also exposed ABSTAIN being rejected by required-entry coverage and empty new snapshot
  fields changing old serialized bytes. Both are corrected; old failed receipts are preserved.

**Closing verification:** 389 tests passed across admission/runtime/repair, State discovery/store/
routing, comparison coverage, Learning, providers, composition, migrations and public contracts.
Eleven changed source files pass strict mypy; targeted Ruff and contract snapshot checks pass.
Receipt: `artifacts/evaluation/dependent-repair-v1/regression.xml`. Main source file hashes remain
unchanged. No new provider call was made.

## Lifecycle and boundary

Added: typed KEEP assessment field, repair accountability checks/tests, the existing embedding adapter,
discovery implementation/cache migration/tests, and an offline retained-vector replay script.
Modified: admission/runtime/shared repair guidance, both prompt versions, composition, CompanyYear,
Learning Search, active store consumers, migration manifest and public contract snapshot.
Retired: active `search_current` calls and silently dropping a proposed State change through plain KEEP.
Preserved: original evidence, databases, failed/model receipts, migrations, lexical fallback when the
transport is absent, and the main checkout. No reviewer, causal-edge schema, new registry behavior,
background queue, second embedding algorithm or new configuration flag was introduced.

This is an accountable repair core using better candidate discovery. It does **not** guarantee finding
every dependent fact, derive a persistent causal graph, or prove that all model explanations are
correct. A dependency never selected or proposed can still be missed. General semantic quality and
full-story coherence require a separately authorized bounded live test.
