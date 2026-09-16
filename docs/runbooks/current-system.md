# Current consolidated system

Use `main`; the local working checkout is
`/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1`.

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

From this checkout, install Python 3.12+, Node.js 20+, PostgreSQL with pgvector, and run `uv sync --frozen`.
Source credential onboarding additionally uses GPG. Supply database/provider credentials outside
Git. No database or model is automatically started by setup.

- Core application composition: `src/fyralis/app/compose.py`.
- Real source snapshots: [company sources](company-sources-local-v1.md),
  `scripts/run_company_sources.py`.
- Current selection: `PYTHONPATH=.:src uv run python scripts/run_current.py inspect`.
- Shared identity/assimilation: `scripts/run_current.py assimilate`. Supply one to eight held
  `--source` Evidence IDs, matching tenant/principal, `--authorize-live` and a new `--receipts` directory.
- Independent Learning: `scripts/run_current.py learn` with the same scope and receipt controls.
- Rook workspace: [demo instructions](../../demo/rook/README.md),
  `PYTHONPATH=.:src uv run python -m demo.rook.server --help`.
- Rook ingestion/testing: `scripts/run_rook_demo.py` and its existing checkpoint controls.
- Migrations: `PYTHONPATH=.:src uv run python scripts/migrate.py` against an explicitly selected
  database. The manifest contains 80 unchanged historical migrations plus synthesized-provenance and Learning
  recovery repairs (82 total). Only the declared current component order is supported. No retained
  or cloud database was migrated during cleanup.

The demonstration database is local state, not a portable database bundled with the repository.
The existing preview process remains attached to its prior checkout. Launch a new process from
this checkout when testing the consolidated server; don't infer that the old preview restarted.

## Selected runtime paths

`compose_runtime` is the common composition root. Identity and reconciliation models are
caller-supplied; constructing the application makes no model call. An explicit empty capability
set remains empty. The default capability set is applied only when the argument is omitted.

The background Learning worker currently runs standalone frontier/seed passes. The continuous
native conversation and shared-identity batch runner are available implementations selected by
particular callers and qualification harnesses; they are not silently activated by cleanup.
Source ingestion keeps its reviewed/provider-grounded identity and readiness boundaries.

Runtime call budgets and receipts live in `fyralis.providers.model_budget`, with accounting in
`fyralis.foundation.usage`. All maintained callers import those runtime names directly; old aliases are removed.
Evaluation, Phase 0 and CompanyYear tooling live in `fyralis_evaluation`, outside the wheel.
Ordinary application/source imports must not load evaluation modules.

`make check` enforces lint, formatting, runtime types, architecture, public contracts, an isolated
installed-wheel check and current behavior tests. PostgreSQL with pgvector is required; set
`FYRALIS_TEST_ADMIN_DSN` to the test admin connection. Test databases are disposable.
`make test-unit` excludes DB-fixture checks. `make test-demo` covers portable demo HTTP behavior.
`make test-historical` explicitly selects retained research and requires its original bundles.
Historical phase runners are optional research, not the ordinary developer gate.

Bulk evidence is indexed by `docs/archive/20260916/bulk-evidence.json`. Supply the archive directory
through `FYRALIS_EVIDENCE_ARCHIVE`, then run `python scripts/evidence_archive.py verify` or
`python scripts/evidence_archive.py restore --prefix artifacts/<bundle>/`. Every copy is checked
against SHA-256, and restore refuses to overwrite changed local evidence. The initial local archive
is `/Users/rachinkalakheti/Documents/ChatGPT/fyralis-evidence-archive/632e581c`; no remote upload was made.

## Qualification and cleanup boundary

See [consolidation report](../reports/consolidation-20260916.md) for exact proof and branch selection.
No paid model calls, real-company capture, cloud deployment or production activation is part of
this consolidation. Saved live receipts qualify their original code/data only. Learning transport
savings are measured in serialized characters; token/cost savings remain unmeasured.

The [core cleanup report](../reports/core-cleanup-20260916.md) and
[56-item ledger](../plans/cleanup-checklist-20260916.md) record current changes and their evidence.
Historical branches, original worktrees, receipts, databases and credentials were preserved.
Archived duplicate/evidence manifests provide checksums and recovery locations.


### Current-command selection and receipts

`run_current.py` uses the resolved `RuntimeApplication.config`, the current inline Search
prompt/protocol pair and `SharedIdentityBatchRunner`. It consumes Evidence already staged through
`append_for_identity`; it does not infer identity authority from an ordinary source import.
`inspect` is read-only and needs neither a database nor a provider call. Executions persist resolved
configuration, principal/source controls, actual prompts and response schemas, responses, tool
receipts and provider diagnostics under a new private directory. Resume uses a new receipt
directory with the same tenant, principal and source IDs; application journals own replay.

Independent Learning explicitly selects standalone frontier/seed execution with the five-batch
cadence. Continuous native Learning remains a qualified experimental service, not an implicit
fallback or runtime flag. Its activation and real-account automatic-identity adoption have
separate source-to-answer acceptance gates in the cleanup behavior-change plan.

### Failed Learning recovery

Inspect a job without a model call or receipt-directory mutation:
`PYTHONPATH=src:. uv run python scripts/run_current.py learning-status --tenant TENANT --principal PRINCIPAL --job-id JOB`.
The same principal, access scope and workflow digest must own the job. The response lists recovery
blockers and prior failures. `resume-learning` accepts the same scope/job arguments plus
`--authorize-live --receipts NEW_DIRECTORY`. It takes the normal worker lock and preserves the
failed result in `recovery_history` before reopening eligible work. Unfinished, indeterminate or
native-pass work is refused. Ordinary polling never automatically retries failed jobs.

Provider-aware composition sizes semantic leases above every allowed Search/finalization/repair
call and workflow leases above semantic ownership. Explicit shorter settings are rejected.
The one-minute processing margins are not a guarantee against arbitrary database stalls; existing
owner/generation fences still reject writes after ownership expires. No lease-renewal service is
introduced. The shared identity runner uses the resolved workflow duration instead of a separate
hard-coded duration.

### Conversation accounting and optional discovery capacity

The current command saves `usage.json`: prompt and response-schema bytes, serialized MCP response
bytes (schemas, Search, review and Learning packets), output bytes and provider-reported token
usage. Wire bytes include transport framing; they are not a billed-token estimate. Actual tokens
include repeated context when reported by the provider. Missing token fields remain null.
Each physical attempt retains a separate request/response; call count includes retries. The
`--max-calls`, `--max-input-bytes` and `--max-input-tokens` invocation allowances stop the next call.
An in-flight call may exceed the remainder, and unavailable usage cannot enforce a token allowance;
call/byte limits and provider deadlines still apply. Learning material reuse is unchanged.

Optional vector State discovery preserves exact ranking within 4,096 authorized historical entries.
It streams 64-row pages and refuses a larger corpus before any embedding call. Hidden/future
entries do not consume that bound. This is not an approximate/indexed large-corpus service;
ordinary `run_current.py` composition uses non-vector State Search. Candidate pruning or a new
index requires the separate semantic-quality gate documented in the behavior-change plan.
