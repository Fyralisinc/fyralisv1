# GitHub code database policy and recovery report — 2026-09-17

## Outcome

GH-J17-local closes the release-policy gap for all ten existing code-index tables. They are exact
inventory members but receive no application-role access while code indexing remains disabled and
uncomposed. The existing backup role can read them and the migrator owns them. Assimilation and
reconciliation retain exact access only to their three pre-existing embedding tables.

## Role proof

- Evidence coordination, assimilation and reconciliation cannot read code chunks.
- Backup can read code tables but cannot write application data or create temporary tables.
- No application principal owns schema objects, bypasses row security, inherits roles or can assume
  the migrator.
- Unexpected objects, functions, grantees, memberships, default privileges and schemas fail closed.
- Future Retrieval tables no longer inherit assimilation/reconciliation access automatically.
- No code-index runtime principal was invented; that role remains gated on actual composition.

## Recovery corrections

The real disposable PostgreSQL run exposed two existing recovery gaps after the GH-J16 trigger
became part of the schema. The archive TOC validator now accepts reviewed `TRIGGER` entries while
retaining exact schema rejection. The `ingestion` schema now belongs to the exact backup/restore
schema set, so its command receipts, delivery receipts and grounding work survive fresh restore.
Role reapplication, logical/schema receipts and archive integrity pass after restoration.

## Scope

No migration, GitHub request, credential, source/code read, code-index composition, admission-store
composition, model call, Think route, Helm workload or production activation was added. The policy
digest changes because the reviewed object inventory and exact grants changed. The disposable
PostgreSQL container contains only synthetic data.

## Validation

The complete relevant GitHub connector/application, code-index, evaluation, script and deployment
run has 392 passes and 25 explicit skips: 24 require a pinned Helm binary and one requires the
preserved unpublished historical PR 1B candidate. The database role/recovery subset has 24 passes
and that same one historical skip. Architecture, public-contract, release-input, changed-file
Ruff lint/format, strict mypy over 218 source files and diff checks pass. Repository-wide formatting
remains explicitly non-green at 77 pre-existing files; no changed file is among them.
