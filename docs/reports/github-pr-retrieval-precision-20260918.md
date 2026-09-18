# GitHub PR retrieval precision closeout — 2026-09-18

## Outcome

GH-K26 passed its provider-free gate. A code need selected by exact pull-request Evidence now
searches changed head paths first and returns those results without mixing broad unchanged-base
matches. If the changed head has no match, retrieval falls back to the exact current
base-minus-changed view.

This is a retrieval-policy correction, not a model-quality or production-readiness claim. No model
call, provider request, Evidence write, State write, migration or dependency change occurred.

## Why it changed

The retained GH-K25 candidate selected the correct PR #3 overlay and found both changed files, then
also included five unrelated default-generation files. Those files exhausted the 30,000-character
context budget. The candidate learned the exact retry defaults, but the extra context weakened
focus and violated the frozen comparison's all-head eligibility requirement.

## Provider-free proof

- Contract tests prove changed-head priority for lexical and exact-symbol routes.
- Fallback tests prove unchanged base code remains reachable after a complete changed-head miss.
- PostgreSQL tests prove the same policy through the real graph tables, active overlay registry and
  explicit-snapshot reader while retaining deletion, replacement, structural and authority checks.
- A read-only replay against the retained disposable PR #3 database returned one exact-head
  implementation excerpt totaling 1,312 characters for the target retry question. The previous
  run returned seven excerpts totaling 30,000 characters across head and base generations.

The replay made zero provider requests and zero model calls.

## Lifecycle accounting

- Added: staged changed-head-first behavior, head-priority/base-fallback regressions and this report.
- Modified: PR-overlay lexical and exact-symbol result ordering/selection; plan, journey, decision,
  learning and TODO records.
- Superseded: simultaneous head-plus-base merging for one PR-scoped retrieval need.
- Retired/deleted: no contract, schema, migration, runtime route, artifact or historical receipt.
- Preserved: exact effective-view authority, base changed-path exclusion, default retrieval,
  generation-local structural expansion, source-free provenance, frozen GH-K25 evidence and every
  production/model gate.
- Deferred: a newly authorized semantic comparison, the unrelated default parser failure, richer
  graph semantics, production transport and activation.
