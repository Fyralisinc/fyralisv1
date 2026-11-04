# Integrate real Slack, Jira and Notion into the current runtime

Prepared 2026-09-09. Status: implemented on `codex/real-source-integration` through the
provider-free integration gate. Live source/model qualification and continuous sync remain open.
The proposal and initial inspection record below are preserved; see the implementation closeout.

## Baseline and recommendation

- Destination: local `main` at `4eded8255397e51eeb45d9a50bb3e15d84c701cf`.
- Donor: `origin/integration/slack-notion-mcp-search` at
  `ef7691c9d79c57055a5c66a657c51e946330ff46`, fetched from
  `https://github.com/Fyralisinc/fyralisv1.git`.
- Common ancestor: `80d980597569ecfc321fd303ab7d787f401539c9`.
- Divergence: 63 destination-only commits and 46 donor-only commits; 23 files changed on both
  sides, including composition, provider execution, semantic runtime/prompts, migration manifest,
  public contracts and learning records. This is a changed-file overlap, not a measured merge-conflict count.
- Donor inspection checkout:
  `/Users/rachinkalakheti/Documents/ChatGPT/fyralis-source-integration-review`, detached at the donor SHA.
  Main's existing untracked evaluation artifacts were preserved.

Port the necessary source pipeline onto current main in a new `codex/real-source-integration`
worktree. Keep current semantic behavior and Search as the integration baseline. The donor also
contains release/Helm infrastructure, ingestion production foundations and optional MCP-native
model Search; those are separate from the minimum real-data requirement. Select patches by their
dependency closure, not whole branch tips or broad directory replacement.

The first deliverable is one protected, operator-run company snapshot across all three sources,
processed by current Assimilation, Retrieval, State, Learning and cited answering. Continuous sync
is a separate acceptance milestone below; snapshot success must not be presented as current live sync.

## What exists, and what must be adapted

| Area | Inspected donor behavior | Integration work |
| --- | --- | --- |
| Slack | Read-only discovery, selected conversation history/replies, private conversation support, export fallback, restartable custody and normalization | Reuse adapters and conformance tests; qualify the selected workspace and history coverage |
| Notion | Shared-page discovery, recursive block capture, deterministic document normalization and section Evidence | Reuse; report unsupported/skipped content and verify source revision consistency |
| Jira Cloud | Account/Project discovery, issue/comment capture, V2 observations, exact Project/issue/account grounding | Reuse; add supported live model execution to the common operator path |
| Import | Slack/Notion importer produces V2 receipt; separate Jira importer produces V3 receipt | Compose one exact three-source manifest; scope audits and route planning to its Evidence |
| Think | Frozen plans, call/context bounds, restartable fixed-count Assimilation; live controller uses current State-only contract selection | Adapt to destination composition and exact shared batch membership |
| Identity | Provider-scoped containers/actors; optional exact curated business-entity catalog | Preserve source identity; make shared business-entity links explicit and evidenced |
| Learning/Q&A | Trial live controller calls Assimilation only and supplies no Scientific Learning model or State embedding transport | Wire current answering and explicit model/embedding selection; integrate independent Learning worker |
| Access | Trial adapters reject compartment labels and admit tenant-wide data; Notion uses coarse organization entitlement | Limit initial use to one operator/access scope in an isolated database; per-user serving requires access work |
| Operations | Local encrypted vault, sealed raw/spool files and handoff scripts | Provide one macOS-compatible operator runbook and durable protected local storage |

Donor implementation evidence:

- `src/fyralis/app/source_trial.py`: `TrialSourceImporterV1`, `TrialThinkPlannerV1`,
  `TrialThinkControlsV1`, `TrialLiveThinkControllerV1`.
- `src/fyralis/app/source_trial_jira.py`: `JiraTrialSourceImporterV3`.
- `src/fyralis/ingestion/trial_adapter.py`: tenant-wide access guard and source adapters.
- `scripts/run_jira_trial_handoff.py`: exposes scripted Think, no Jira live-model command.
- `docs/runbooks/company-slack-notion-handoff-v1.md` and
  `docs/runbooks/jira-cloud-trial-handoff-v1.md`: existing operator sequences and limits.

The separate import paths cannot simply be run together and assumed correct. Slack/Notion audits
include tenant-wide route counts; Jira preflight selects its source instance, while the live
controller invokes tenant-level Assimilation and checks frozen membership after execution. The
new composition must guarantee correct membership before any semantic write, not detect accidental
consumption after the fact. Freeze all imports before starting the sole Assimilation consumer.

Donor reports record bounded Slack and Notion live-model batches, each with a Search followed by
finalization. The Jira sandbox report records 20 issues plus 61 comments, 81 Evidence, and one
scripted batch with zero model calls and zero State effects. These are historical reports inspected
here; their external private receipts were not available for independent replay. They do not prove
the combined destination runtime or a complete company run.

## Implementation sequence and gates

### 1. Freeze the smallest dependency set

Inventory donor imports/exports before copying: connector HTTP/clients/normalizers, runtime
custody/spools, normalized observation types, trusted append-command derivation, trial adapters,
credential storage, operator scripts and their tests. Inspect package `__init__` imports so retaining
an export does not silently pull in unused deployment or production-ingestion components.

Preserve main's prompts, identity payloads, State embeddings, dependency propagation, Learning
repairs and citation-selector repair. Reconcile needed Evidence/outbox changes explicitly.
Do not replace main's migration manifest or contract snapshot with the donor copies. Donor
`semantic_runs/026_inline_search_replay.sql` and local `026_scientific_learning_v12.sql` are distinct
histories; omit the optional inline-Search migration for this scope. Evaluate
`evidence/008_ingestion_route_readiness.sql` and `ingestion/001_custody_readiness.sql` against the
selected import path: include only if the retained code requires them, with upgrade and fresh-DB proof.
Preserve historical migration bytes; use a new migration for any actual corrective schema change.

Gate G1: imports load; connector/normalizer tests pass without external providers; retained semantic
paths select destination versions. Record pre-existing test failures separately from new failures.

### 2. Prove one three-source Evidence import

Start with a small sanitized fixture: a Slack discussion and reply, a Jira issue/comment, and a
Notion policy page relating to the same project. Keep existing source observation formats and add
one versioned combined import/run manifest containing exact source identities, capture/spool digests,
Evidence IDs, route IDs, coverage and intended ordering. Old receipt readers remain explicit replay
readers; new combined runs use one contract.

Scope per-source audits to the manifest's Evidence and reconcile document routes explicitly.
Freeze all three imports before preflight. Verify every admitted observation has durable Evidence
and required bindings; every skip/truncation is counted; replay changes neither receipt bytes nor
canonical counts. Test imports in either source order and failures between append, binding, document
route release and receipt publication. Preserve both source time and capture/availability time;
do not imply the APIs reconstructed historical knowledge that they only returned as current snapshots.

Gate G2: all three sources coexist in one isolated tenant/database; interruption and duplicate
delivery recover without lost or duplicate semantic work. No model execution is needed for this gate.

### 3. Connect current understanding and discovery

Use `compose_runtime` and existing workflows, not `CompanyYearCorpusExecutor` as a substitute
ingestion runtime. Add one common local command path for preflight, bounded live Assimilation,
resume, status and questions using `src/fyralis/answering/service.py`. Reuse existing controllers
where possible; keep provider call accounting explicit and include embeddings, repairs, Learning
and Q&A separately instead of applying an Assimilation-only ceiling to the full system.

The independent five-batch Learning worker is currently on local
`codex/background-learning-five-batches` at `1eaf0d1b`, not on main. Incorporate that completed
workstream explicitly if it has not already landed before implementation, including migration 034
and its tests. Compose a Scientific Learning model and run the worker as a separate process. Five
completed batches trigger its pass; a failed worker does not block ingestion; there is no implicit
short-tail flush or Learning inside Q&A. Its existing proof is provider-free, not live qualification.

Keep exact provider account IDs separate across Slack, Jira and Notion. Do not merge people or
projects by display name. For the first connected example, use verified issue links/provider
references or a reviewed exact business-entity catalog. Unresolved business identity stays visible
as a limitation; broad automatic identity discovery is not solved by this connector port.

Verify actual rendered prompts retain useful source fields, especially Jira status/priority and
assignee semantics: normalized fields or stored attributes alone do not prove model visibility.

Gate G3: a provider-free composed test consumes all three sources, writes supported State, executes
actual Retrieval/Search over previously unissued Evidence and releases exact source citations.
Include a later correction and inspect resulting stored State, not only a correct answer. Test
restart after State commit but before acknowledgment, unrelated pending-route exclusion, access
isolation and the five-batch Learning cadence with enough small completed batches to exercise it.
Do not use the donor no-change scripted model on the real company's working database: it publishes
routes while deliberately producing no semantic State.

### 4. Run one bounded real-company slice

Prepare one Slack workspace, one Jira Cloud site and one Notion workspace. Collect credentials
through the protected local vault, then discover/select exact conversation IDs, Project IDs and
page roots. Record history scope, provider visibility and unsupported source types. Use a fresh
protected database and capture directory outside Git; persistent storage should survive restarts.
The donor's tmpfs example is suitable for disposable tests, not the retained company run.

First seal and replay a small related slice; review its coverage and preflight. Then execute the
agreed model/embedding budget with stage receipts and stop on failed or unaccounted work. Ask
questions that require connecting sources, recovering a historical fact through Search, and
explaining a changed decision with exact source support. Source data is ordinary untrusted Evidence;
connector content must not become runtime instructions.

Gate G4: live source capture -> custody -> normalization -> Evidence -> bindings -> Assimilation ->
persisted State -> real Retrieval/Search -> cited answer -> restart/replay succeeds. Separately
exercise and report Learning. Required history must be discovered, not injected into the question
or preselected as expected support. Report incomplete batches, skips and semantic failures plainly.
Scale only after this slice passes. No source writes are required.

### 5. Expand snapshot coverage, then qualify ongoing sync

Expand approved channels, history, Projects and pages with measured rate, storage and model cost.
For repeated unattended operation, first implement/qualify source revision ordering, incremental
watermarks and overlap, edit/delete handling, permission refresh/revocation, and stale-State
reconciliation. Notion's trial adapter currently emits `revision_order=1`; repeated capture cannot
be advertised as an incremental document sync implementation. Keep absence-of-visibility distinct
from a deletion event and preserve immutable Evidence through access changes.

Gate G5: repeated fetches are idempotent; edits advance the correct revision; deletes/revocations
stop unauthorized retrieval and citation release; missed pages/outages recover; lag and remaining
work are measurable. Multi-user access and unattended serving require this access/freshness proof.
Hosting, hosted OAuth and transport infrastructure are separate choices after local operation works.

## Lifecycle and consumer inventory

| Category | Planned disposition |
| --- | --- |
| Added | Selected source adapters/custody/normalization, exact combined manifest, common operator command/runbook, bounded three-source tests and new proof receipts |
| Modified | Application composition, scoped import/audit/preflight/controller code, required Evidence boundaries, package exports, dependency/lock files, architecture checks and regenerated public snapshot |
| Schemas/migrations | Reuse current schema where sufficient; dependency-audit donor readiness tables; explicitly include Learning 034 if porting its branch; no automatic donor manifest replacement |
| Configuration | Exact source allowlists, protected credential references, source/history bounds, explicit provider/embedding selection and run budgets; no deployed-role activation |
| Superseded | Separate operator procedures for new single-company runs, once the combined path passes G3/G4 |
| Retired/deleted | Remove duplicate new-run orchestration only after equivalent combined-path tests pass; delete no existing migration, failed run, receipt, database or evaluation artifact |
| Preserved | Current semantic core, source-specific normalizers, historical receipt contracts/replay, donor review checkout, retained experiments and immutable evidence |
| Outside first milestone | MCP-native provider Search, Kubernetes/release machinery, production transports, hosted OAuth, continuous sync and multi-user serving |
| Documentation | This plan now; implementation closeout updates journey, material decisions, agreed TODO changes and earned lessons without replacing historical entries |

Temporary compatibility owner: implementer of `codex/real-source-integration`. Cleanup gate:
all three source new-run/resume tests and G4 pass through the common operator command; then remove
duplicate active orchestration and retain only named historical readers where replay requires them.
At that point inventory producers/consumers across exports, scripts, tests, docs, migration manifests,
composition and proof adapters. Record any agreed remaining cleanup in `docs/learnings/todo.md`.
This proposal itself does not declare a new accepted deferral or change existing TODO status.

## Provider setup references checked during planning

- Slack rates depend on app distribution/method/workspace; handle 429 `Retry-After` and preserve
  the authorized export fallback: https://docs.slack.dev/apis/web-api/rate-limits/
- Notion documents an average three requests/second per connection and 429 retry behavior:
  https://developers.notion.com/reference/request-limits
- Jira Cloud supports email/API-token basic authentication for personal/ad-hoc integrations;
  distributable integrations require a separate OAuth design:
  https://developer.atlassian.com/cloud/jira/platform/basic-auth-for-rest-apis/

Exact installed permissions, resource coverage, API compatibility and actual throughput still need
the selected account's live capture gate; neither fetched code nor a setup document proves them.

## Inspection and completion record

This planning pass fetched remote branches, created a detached donor worktree, inspected current and
donor code/history/migrations/tests/runbooks, and checked official provider setup/rate references.
An optional modern `git merge-tree --write-tree` check was unavailable in the installed Git; no
merge was attempted and no conflict-free claim is made. Runtime tests and historical private-receipt
replay were not executed. Planning validation is `git diff --check` plus exact SHA/status checks.

Only this plan was added to main. No runtime, schema, dependency, migration or learning-record
implementation status changed, so journey/decisions/learnings/todo need no implementation closeout
entry for this planning pass. The implementation is complete only at its explicitly reported gates;
fetching the donor does not make main ready to ingest real accounts.

## Implementation closeout — 2026-09-09

The user subsequently authorized branching from latest local main and integrating here. Created
`codex/real-source-integration` in this checkout from `4eded825`; selectively ported the donor and
incorporated the independent five-batch Learning worker. Main and pre-existing artifacts remain
unchanged. The final suite passes 543 tests with no skips, including combined three-source import,
actual State writes, Search-based discovery and citation release, Learning cadence, exact batch
recovery, and migration upgrade/replay. This closes the bounded provider-free implementation gate;
it does not substitute for G4 live capture/model quality or G5 ongoing access/freshness proof.

No Python dependency changes or automatic State embedding activation were necessary. The new
operator command uses current lexical Retrieval and a separate Learning process. Existing
source-specific capture and receipt tooling remains, sharing the repaired planner/workflow;
its cleanup gate and owner are recorded in todo.md. Signal catalog v6 adds typed projections for
actual provider Evidence without changing old epistemic definitions. The migration set advances
from 60 to 63 with all historical SQL/checksums preserved.

See `docs/reports/real-source-integration-20260909.md` for actual lifecycle accounting, failure
corrections and proof limits, and `docs/runbooks/company-sources-local-v1.md` to run a company snapshot.
