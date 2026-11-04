# Real-source integration — 2026-09-09

Branch: `codex/real-source-integration`, created in the requested checkout from local main
`4eded8255397e51eeb45d9a50bb3e15d84c701cf`. Main's branch reference and pre-existing untracked
evaluation artifacts remain unchanged. Donor code came from
`origin/integration/slack-notion-mcp-search` at `ef7691c9d79c57055a5c66a657c51e946330ff46`.
The separate five-batch Learning commit `1eaf0d1b` was incorporated as `be45c6d9`.

## Result

One local operator path now imports sealed Slack, Notion and Jira inputs into the current runtime,
freezes a combined Evidence/route plan, runs or resumes exactly those Assimilation batches, reports
workflow coverage, and answers through current Retrieval and trusted citation release. The existing
independent Learning process consumes the same principal's completed batch receipts.

Entry point: `scripts/run_company_sources.py`; operator instructions:
`docs/runbooks/company-sources-local-v1.md`. Source discovery, scoped capture, normalization,
encrypted credentials, onboarding and provider-free rehearsals were ported with their tests.
No source account, company data, live model, external embedding, hosted deployment or source write
was used during this integration.

## Necessary adaptations to current main

1. Added a combined receipt committing to source/capture/spool identity, adapter version, grounding
   catalog, canonical Evidence IDs, source receipt digests and batch size. Combined bounds and
   incompatible input reuse are checked before writes. Import is allowed before Think; subsequent
   execution resumes the frozen plan.
2. Scoped Slack/Notion import audits to their actual Evidence so Jira can coexist in the same tenant.
   The planner recognizes both source-container and Jira Project/issue grounding requirements.
3. Added `AssimilationWorker.run_frozen_batch` using the existing tenant lease, exact outbox claim,
   batch store, semantic journal and admission path. Historical and common trial controllers now
   use it. Wrong/unavailable membership cannot run a model; execution stops at the first failure.
   A terminal failed batch cannot silently disappear from a later resume because its route published.
4. Added signal catalog v6 definitions for the four real source projections, without changing old
   definitions or weakening epistemic ceilings. Adapters add trusted signal metadata; document
   section creation preserves the native signal type. Current main had correctly rejected the
   donor's untyped Evidence when the composed test attempted real State writes.
5. Jira snapshot Evidence exposes captured issue type, status/category, priority and labels as well
   as description and actors. A trusted Jira snapshot signal type is available to the existing
   normalized-envelope adapter, preserving parity for the same full-snapshot projection.
6. Final citation release now hydrates source locators from access-checked canonical Evidence,
   including Slack/Jira Evidence discovered through Search. Models do not supply these URLs.
7. Receipt cohort times normalize to UTC. The original donor replay produced equal Python objects
   but different JSON timestamp offsets under this host's PostgreSQL timezone.
8. Source HTTP handling includes connection-reset retries. The mock HTTP server consumes POST
   bodies before closing its response, avoiding a macOS reset that masked repeated-cursor rejection.
9. The existing migration script delegates to the same validated migration bundle used by the
   source doctor. There is one active migration application implementation. The doctor accepts
   pgvector 0.8+, tested here on 0.8.0, rather than assuming the donor host's exact 0.8.6 image.

## Lifecycle accounting

- Added: connector/custody/normalization and ingestion packages, protected onboarding/credential
  tools, source import/controller adapters, combined operator command and receipt, tests, runbook,
  and this evidence report.
- Modified: Evidence append/outbox readiness, section metadata, answering citation hydration,
  the workflow's exact-batch entry point, application worker public imports, migration entry point,
  architecture rules and generated public contract snapshot.
- Migrations: donor `evidence/008_ingestion_route_readiness.sql` and
  `ingestion/001_custody_readiness.sql`, plus Learning `semantic_runs/034_background_learning.sql`.
  The set advances from 60 to 63. Every historical SQL file is byte-identical to local main.
- Removed now: duplicate migration execution in the script; unsafe tenant-wide batch selection
  in both trial controllers; implicit omission of source type/structured Jira fields in current
  semantic input; omission of non-document source locators at answer release. The imported worker
  also removes its former inline per-drain Learning callbacks as documented in its own report.
- Preserved: current main's semantic prompts/runtime/provider selection, learned-belief repairs,
  State embeddings implementation, source-scoped identity rules, old signal definitions, original
  migrations, source receipt contracts and historical failed receipts. Existing worker helpers are
  accessed through public exports, leaving no new architecture boundary violation.
- Not imported: donor MCP-native provider Search and its migration, deployment/release roles,
  Helm/Docker infrastructure, or broad donor semantic-runtime history. The donor review checkout
  remains available; its historical reports were not copied into local learning records as new proof.
- Dependencies/configuration: no Python dependency/lock change was needed. GPG 2.5.21 and its
  dependencies were installed on this host and the missing GPG home initialized. Homebrew reported
  ca-certificates/gnutls post-install warnings; GPG encryption/decryption and onboarding tests pass.
  The runbook exposes explicit source selection, model egress and call ceilings. State embeddings
  are not automatically activated by the new CLI; the existing composition option is preserved.
- Compatibility: source-specific commands remain bounded capture/diagnostic/replay entry points;
  they share the repaired planner/workflow implementation. New combined runs use the common
  command. There is no second semantic implementation or automatic selection of the donor runtime.

## Proof boundaries and retained limitations

The composed test uses sanitized normalized spools, real PostgreSQL, deterministic fake semantic
models and the actual workflow/Search/State/Learning/answering code. It proves three-source import
replay, supported State persistence, real five-batch scheduling, discovery of previously unissued
Evidence, three-source citations, answer replay without calls, tenant/bound enforcement, exact
batch selection and recovery after State commit before workflow settlement. Separate connector and
operator tests cover real HTTP protocol handling against local mock servers and encrypted vaults.
The tests do not establish live semantic quality or a live three-provider source-to-answer run.

Partial acknowledgment within one batch still fails closed in the trial preflight reader; the
proven crash point is after State commit and before workflow settlement, not every possible crash.
Terminal failures need explicit receipt inspection/repair. First-plan context estimates cannot
guarantee later growing State/Search context fits; actual calls retain their context guard.

The runtime remains a single-operator sealed snapshot with tenant-wide access. Continuous source
freshness, deletion/revocation, per-user permissions, hosted OAuth and unattended production service
are outside this milestone. Historical donor databases are not silently upgraded to new Evidence
projections; use a fresh company snapshot database. Automatic cross-provider identity merging is
not added. Learning and Q&A have separate call accounting from the Assimilation plan; the retained
Learning CLI has no shared cross-process spend cap. A successful worker pass need not learn a belief
when its eligible frontier is empty.

## Validation record

The settled-code suite passes **543 tests, zero failures and zero skips**, in 213.07 seconds.
The recorded result and implementation-file hashes are in
`artifacts/integration/real-sources-20260909/validation.json`.
The initial 542-test run passed 539 and exposed three catalog/contract expectations during the
last changes. Their focused rerun passed after explicit v6/snapshot updates and snapshot regeneration.
The main-to-integration 60-to-63 migration upgrade/replay test passes without changing old checksums.

Strict mypy passes 185 source files. Changed implementation/test files pass Ruff; the contract
snapshot and diff checks pass. The repository-wide architecture check retains exactly seven
pre-existing violations in provider, State-routing and evaluation imports, with no new violation.
This is not a claim that repository-wide `make check` is green.
Nine architecture fixture tests also pass. Ruff formatting passes 119 changed Python files;
the existing runtime-loop test's unrelated formatting debt is preserved around its one-line
catalog expectation update. No broad formatting rewrite was included.
