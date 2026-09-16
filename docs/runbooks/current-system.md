# Current consolidated system

Use `main`; the local working checkout is
`/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main`.

## What is included

- Current automatic identity resolution, material ambiguity handling and continuous
  identity/assimilation/Search conversation support.
- State questions, revision history, plural perspectives, cited answering and semantic Search.
- Continuous Learning, pending-work recovery, five-batch background scheduling, company fallback
  and conversation-wide material reuse. Observed semantic limitations remain documented.
- Scoped Slack/Notion/Jira snapshot ingestion, custody/readiness, frozen-batch execution and replay.
  This importer uses reviewed/provider identity grounding; consolidation does not prove automatic
  identity discovery on real source accounts or introduce continuous connector sync.
- Rook company workspace with people, projects, State, history, sources and explicit live questions.

## Setup and entrypoints

From this checkout, install Python 3.12+, PostgreSQL with pgvector, and run `uv sync --frozen`.
Source credential onboarding additionally uses GPG. Supply database/provider credentials outside
Git. No database or model is automatically started by setup.

- Core application composition: `src/fyralis/app/compose.py`.
- Real source snapshots: [company sources](company-sources-local-v1.md),
  `scripts/run_company_sources.py`.
- Independent Learning: `scripts/run_background_learning.py` (see its `--help`).
- Rook workspace: [demo instructions](../../demo/rook/README.md),
  `PYTHONPATH=.:src uv run python -m demo.rook.server --help`.
- Rook ingestion/testing: `scripts/run_rook_demo.py` and its existing checkpoint controls.
- Migrations: `PYTHONPATH=.:src uv run python scripts/migrate.py` against an explicitly selected
  database. The combined manifest contains 80 migrations. Existing main and source-branch
  histories are supported without changing historical SQL. No retained/cloud database was
  migrated during consolidation.

The demonstration database is local state, not a portable database bundled with the repository.
The existing preview process remains attached to its prior checkout. Launch a new process from
this checkout when testing the consolidated server; don't infer that the old preview restarted.

## Qualification and cleanup boundary

See [consolidation report](../reports/consolidation-20260916.md) for exact proof and branch selection.
No paid model calls, real-company capture, cloud deployment or production activation is part of
this consolidation. Saved live receipts qualify their original code/data only. Learning transport
savings are measured in serialized characters; token/cost savings remain unmeasured.

Broad architecture, legacy evaluation fixture portability, packaging/deployment and production
hardening remain the next cleanup phase. Historical branches, original worktrees, receipts,
databases and credentials were preserved. Numbered duplicate Python/SQL files that interfered
with active discovery were moved under `artifacts/archived-duplicates-20260916/`, byte-preserved.
