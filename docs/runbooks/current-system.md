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
  database. The current manifest contains 133 append-only migrations through Learning 088.
  Only the declared component order is supported. This Learning repair migrated disposable test
  databases; it did not migrate a retained/company database.

The demonstration database is local state, not a portable database bundled with the repository.
The existing preview process remains attached to its prior checkout. Launch a new process from
this checkout when testing the consolidated server; don't infer that the old preview restarted.

## Selected runtime paths

`compose_runtime` is the common composition root. Identity and reconciliation models are
caller-supplied; constructing the application makes no model call. An explicit empty capability
set remains empty. The default capability set is applied only when the argument is omitted.

The background Learning worker uses a continuous native tool session per frozen pass. It retains
accepted question outcomes independently, recovers acknowledged publication failures and replays
completed passes without model calls, and never
falls back to standalone calls after an interrupted session. Apply migrations through 088 before
running the current Learning runtime (contract v47/prompt 59/native effect 7). The v44
per-investigation conversation experiment failed its live completion/efficiency gate and is
retired; historical receipts retain their original multi-session counts. The native pass saves
its complete provisional account before publication rules/acknowledgment. After rules arrive,
prefer combined account/effect submission for a new or refreshed account; an invalid effect
retains that account. New material requires a refreshed account. The existing checkpoint tool
remains an enabled adapter to the same save kernel. Standalone canonical wire 6 APIs remain
explicit component/evaluation entry points; historical standalone journals are preserved and
not adopted into a new native conversation. See the
[provider-free redesign proof](../reports/learning-redesign-20261011.md) for qualified boundaries
and the separate paid/autonomous/production gates. The
shared-identity batch runner is selected by its caller. Native Search has no per-question
three-round ceiling: four selected questions share the existing 128-tool allowance and provider
deadline. Base Search breadth is independent of ordinal; explicit expand=true widens its
bounded envelope when the information need calls for it. Complete selected history/source reads
use `read_learning_history` / `read_learning_source` with exact cursors and full record bodies.
Search acquisition issues authoritative source pages from its loaded material and records them
only when complete evidence objects were delivered identically in the current question; partial coverage retains
its pending cursor. History paging authorizes a visible page plus one continuation record.
Goal orientation captures current retrieval cutoffs without acquiring an unused company Search
packet. Author-support construction is batched within each operation and remains keyed by each
Goal's own Evidence IDs; every Goal version/access and feedback dependency check remains active.
Include both tools in the provider enabled-tools list. New pages require a refreshed explanation;
unfinished selected scopes block submission. Historical v36 paused contexts retain their original
semantics on explicit resumption. Tool exhaustion saves an explicit
`budget_paused` checkpoint with issued context, explanation and the unexecuted next step;
it does not publish a judgment or create an inquiry merely because resources ran out.
If an acknowledged new inquiry cannot fit the tenant's existing 1,000-open cap, its seed stays
unfinished and the pass/job reports `publication_pending`. Its research, sources and explanation
remain in the existing journals; other selected questions can finish. Use the existing job
inspection and explicit recovery command after space becomes available through supported closure
or reuse. Recovery retries the same publication with current authorization and no model call.
This is separate from `budget_paused`; normal polling does not retry the waiting job. Existing
intake capacity enforcement is unchanged. See the
[publication recovery report](../reports/learning-publication-pending-20261009.md).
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

State staging now uses mechanical validation (v94/v95). A valid stage is immediately ready; no
semantic comparison acknowledgments are required or accepted. Restage a corrected complete proposal
or amend candidate fields using its digest. Changes to issued context require a fresh digest.
Prepare a new live preflight before using these prompt bytes; original Alpen remains paused.

`run_current.py` uses the resolved `RuntimeApplication.config`, the current inline Search
prompt/protocol pair and `SharedIdentityBatchRunner`. It consumes Evidence already staged through
`append_for_identity`; it does not infer identity authority from an ordinary source import.
`inspect` is read-only and needs neither a database nor a provider call. Executions persist resolved
configuration, principal/source controls, actual prompts and response schemas, responses, tool
receipts and provider diagnostics under a new private directory. Resume uses a new receipt
directory with the same tenant, principal and source IDs; application journals own replay.

Soundness repair (2026-09-21): apply the registered workflow migration007 before running this
updated application. Native v94/v95 staging requires a fresh company preflight; never reuse an
older preflight as if its prompt contract changed. Interrupted nonterminal shared sessions preserve
their run ID and archive the interruption on continuation; terminal semantic sessions require
explicit reassessment. Inspect `partial_batches` as well as completed counts: a rejected Goal with
valid sibling State is partial and stops the company canary. Company-v1 reserves physical calls
against the frozen preflight across process/receipt-directory changes, including unknown usage.
The original Alpen run remains paused; this repair does not authorize or perform its resume.

Independent Learning uses the continuous native pass with the five-batch cadence. Explicit
standalone frontier/seed APIs remain bounded component/evaluation entry points. They are never
an automatic fallback after a native failure. Provider-free continuation gates do not qualify
live insight quality, real-account source-to-answer behavior or production operation.

### Failed or budget-paused Learning recovery

Inspect a job without a model call or receipt-directory mutation:
`PYTHONPATH=src:. uv run python scripts/run_current.py learning-status --tenant TENANT --principal PRINCIPAL --job-id JOB`.
The same principal, access scope and workflow digest must own the job. The response lists recovery
blockers and preserved prior results. `resume-learning` accepts the same scope/job arguments plus
`--authorize-live --receipts NEW_DIRECTORY`. It takes the normal worker lock and preserves the
previous result in `recovery_history` before reopening eligible work. A budget-paused native
pass resumes only its unfinished selected questions under the same frozen snapshot, after
reauthorizing saved material; discovery and completed siblings are not repeated. An ordinary
timeout, transport interruption or unfinished uncheckpointed native session remains refused.
Acknowledged publication can still recover without a new model call. Ordinary polling never
automatically retries failed or budget-paused jobs. Historical standalone journals are not
adopted into a new native conversation.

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
