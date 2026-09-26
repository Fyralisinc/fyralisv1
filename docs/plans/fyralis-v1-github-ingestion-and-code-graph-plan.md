# Fyralis V1 GitHub ingestion and versioned code-graph plan

- **Date:** 2026-09-16
- **Status:** architecture accepted by the project/change owner on 2026-09-16 under DEC-277
- **Implementation authorization:** local/provider-free GH-A through GH-F3; GH-F3 permits the
  disabled code-embedding persistence/query core and optional pinned local runtime only. No live
  provider access, credential use, code-to-State/model use, production transport, deployment, or
  activation is authorized
- **Initial target:** GitHub Cloud, local/provider-free qualification first
- **Later target:** the governed S3/Kafka production path and separate GitHub live qualification
- **Research basis:**
  [`../reports/github-ingestion-strategy-v1-20260910.md`](../reports/github-ingestion-strategy-v1-20260910.md)
- **Governing ingestion plan:**
  [`fyralis-v1-ingestion-production-readiness-plan.md`](fyralis-v1-ingestion-production-readiness-plan.md)
- **Product work-package authority:**
  [`fyralis-v1-full-implementation-plan.md`](fyralis-v1-full-implementation-plan.md) and
  [`fyralis-v1-controlled-work-package-catalog.md`](fyralis-v1-controlled-work-package-catalog.md)

## 1. Decision summary

GitHub will enter Fyralis through two related but separately governed lanes:

1. **Work-Evidence lane.** Repository metadata, issues, pull requests, comments, reviews, releases,
   deployments, and selected terminal CI outcomes become immutable V1 Evidence. They are grounded
   to Repository, Person, Project, and System Objects and may drive existing Think and State after
   current authorization passes.
2. **Code-intelligence lane.** Approved default-branch code is parsed, chunked, embedded, and
   represented in a versioned derived graph tied to an exact repository commit. It supports code
   search and relationship expansion. It is not canonical Evidence, does not create Objects or
   State, and does not trigger Think merely because code changed.

The first implementation will run through a direct local composition in this repository, similar
to the existing sealed trial paths. It will preserve the exact provider-neutral normalized and
adapter boundary that the later S3/Kafka runtime will use:

```text
Initial local path

GitHub/mock -> local sealed capture -> GitHub normalizer -> NormalizedEnvelopeV1
            -> trusted adapter/coordinator -> Evidence -> grounding -> guarded Think

Later production path

GitHub -> raw S3 -> raw Kafka -> the same GitHub normalizer -> NormalizedEnvelopeV1
       -> normalized Kafka -> the same trusted adapter/coordinator
       -> Evidence -> grounding/access -> guarded Think
```

Only custody and delivery change later. Source identities, normalized semantics, canonical content,
command derivation, Object claims, graph provenance, and access decisions must not fork.

The target code graph is incremental and multi-level:

```text
Level 0  repository/file/blob inventory
Level 1  Tree-sitter syntax structure and code chunks
Level 2  SCIP definitions, references, and implementation relationships where qualified
Level 3  manifest/workflow dependencies and explicitly approved cross-repository mappings
Level 4  precise call/impact graph only for qualified language/tool combinations
```

Levels 0-1 are the first graph implementation. Higher levels are separate gates, not promises
inferred from installing Tree-sitter or a SCIP indexer.

## 2. Why GitHub needs two lanes

The two lanes answer different questions:

| Question | Authoritative source |
| --- | --- |
| What problem was reported? | issue Evidence |
| What was proposed and reviewed? | PR/comment/review Evidence |
| Was it approved, merged, released, or deployed? | lifecycle/deployment Evidence |
| Who participated or was configured as owner? | exact actor references and `CODEOWNERS` Evidence |
| Where is behavior implemented? | code index at an exact commit |
| Which symbols refer to one another? | derived code graph with analyzer provenance |
| What does the company currently believe? | authorized, cited Object-local State |

Embeddings can find code with similar meaning, but they do not prove definitions, references,
calls, deployment, authorship, or organizational authority. Conversely, a code graph can show that
one symbol references another but cannot establish why the change was made or whether it reached
production. Fyralis needs both lanes and must not collapse them into one embeddings table.

## 3. Scope

### 3.1 First local implementation

The first approved implementation should include:

- disabled-by-default GitHub Cloud installation configuration;
- a read-only GitHub App authority contract and secret references;
- installation/repository discovery and an exact repository-ID allowlist;
- sanitized immutable fixtures and a deterministic mock GitHub HTTP/webhook server;
- bounded repository, issue, PR, comment, review, selected commit, release, deployment, and
  selected workflow reads;
- deterministic semantic projections and `NormalizedEnvelopeV1` output;
- direct sealed local capture and replay, with no provider payload in logs;
- trusted normalized-envelope-to-Evidence adaptation;
- a first-class Repository Object proposal and exact actor source references;
- a local work-Evidence import and guarded provider-free Think proof;
- default-branch file inventory at an exact commit;
- Tree-sitter structural chunks and a versioned PostgreSQL code projection;
- lexical, exact-symbol, and optional embedding search over approved chunks;
- graph expansion through parent, child, neighbor, and exact structural edges;
- access removal that immediately hides work and code projections; and
- content-free receipts, coverage, diagnostics, and scale tests.

### 3.2 Explicitly outside the first implementation

- production S3/Kafka composition or claims;
- a production webhook endpoint exposed to the internet;
- GitHub Enterprise Server qualification;
- all branches, forks, submodules, LFS, binaries, generated or vendored code;
- build logs, Actions artifacts, packages, caches, or container contents;
- secret-scanning, Dependabot, code-scanning, or private advisory ingestion;
- executing arbitrary customer builds to create semantic indices;
- universal or complete call-graph claims;
- automatic Person merging by display name or email;
- automatic Repository-to-System/Project inference from naming conventions;
- graph-generated Objects, Evidence, Propositions, or State;
- changing Semantic Loop contracts to admit code-chunk handles;
- claiming code-only findings as durable State support;
- user-by-user GitHub authorization unless separately approved;
- real credentials/data, live GitHub reads, or model calls without their later explicit gates; and
- production activation or WP15 `connector_qualified` status.

## 4. Complete target flow

```text
GitHub App installation
  tenant + installation ID + generation + selected repository IDs + secret references
        |
        +---------------- Work-Evidence lane ----------------+
        |                                                    |
        | webhook wake-up / bounded backfill / reconciliation|
        v                                                    |
  read-only authoritative API hydration                      |
        v                                                    |
  exact raw capture + digest                                 |
        v                                                    |
  deterministic GitHub semantic projection                  |
        v                                                    |
  strict NormalizedEnvelopeV1                                |
        v                                                    |
  trusted authority/access/command verification              |
        v                                                    |
  immutable Evidence + pending grounding                     |
        v                                                    |
  Repository/actor/Project/System grounding                  |
        v                                                    |
  current authorization and lifecycle gate                   |
        v                                                    |
  existing assimilation/reconciliation batching              |
        v                                                    |
  Think -> Object-local State with Evidence citations        |
                                                             |
        +---------------- Code-intelligence lane ------------+
        |                                                    |
        | default-branch push / scheduled reconciliation     |
        v                                                    |
  exact repository commit acquisition                        |
        v                                                    |
  file/blob inventory and exclusions                         |
        v                                                    |
  Tree-sitter parse/chunk                                    |
        v                                                    |
  optional SCIP/manifest analysis                            |
        v                                                    |
  staged graph/index generation in PostgreSQL                |
        v                                                    |
  integrity + coverage validation                            |
        v                                                    |
  atomic current-generation promotion                        |
        v                                                    |
  access-checked hybrid search and graph expansion ----------+
```

The work lane may cause State changes. The code lane initially improves engineering search and
answers only. A later code-to-State contract must be designed and approved before code excerpts can
serve as durable State basis.

### 4.1 Worked lifecycle example

Assume a team reports that a payment service loses its GitHub rate-limit checkpoint after a
restart:

```text
Issue #81 created
  "Resume GitHub rate limits from the stored checkpoint"
        |
        +-- human comment clarifies the restart failure
        |
        v
PR #94 opened and linked to #81
  changes RateLimiter + CheckpointStore + tests
        |
        +-- inline review asks for generation fencing
        +-- submitted review approves the corrected revision
        |
        v
PR #94 merged as commit ghi789
        |
        +-------------------------------+
        |                               |
        v                               v
work Evidence revisions          graph generation at ghi789
issue/comment/PR/review/merge     parse only changed blobs
        |                         reuse unchanged analyses
        v                         atomically promote if valid
deployment succeeds                     |
        |                                v
        v                         searchable exact symbols,
Think on grounded Repository      references, tests and spans
and mapped System
        |
        v
cited State may say the retry/checkpoint change was approved,
merged and deployed
```

The issue, comments, PR, review, merge transition, and deployment are canonical Evidence with
stable source identities and append-only revisions. The Repository is their trusted primary
Object; actor references remain exact GitHub identities until governed Person resolution succeeds.
Think can use those records to maintain the organizational facts that the defect existed, a change
was approved, and it shipped.

The files, functions, chunks, definitions, references, and test relationships at `ghi789` belong to
the derived code generation. They answer where the behavior is implemented and let retrieval
assemble the relevant implementation across several files. They do not independently assert that
the defect existed, that reviewers approved the fix, that it deployed, or that company State should
change. A later question can combine both lanes: Evidence supplies the decision and delivery
history, while the exact-commit code graph supplies the implementation context.

## 5. GitHub installation and source authority

### 5.1 Trusted installation contract

The trusted configuration must contain:

```text
tenant_id
source_instance_id                   # stable Fyralis ID
source_type = github
github_cloud_api_base_url
github_app_id
provider_installation_id
provider_account_id
installation_generation
allowed_repository_ids
approved_history_window
enabled_resource_capabilities
credential_private_key_reference
webhook_secret_reference
active/suspended state
API version
normalizer/adapter/graph policy versions
```

No provider event, API body, repository file, or user-supplied parameter may select the tenant,
source instance, installation generation, or repository allowlist.

### 5.2 Recommended read-only permissions

| Permission | Initial use |
| --- | --- |
| Metadata | installation and repository identity |
| Issues | issues, issue/PR conversation comments, timelines |
| Pull requests | PRs, reviews, inline comments, changed-file metadata |
| Contents | exact commits, selected files, releases, code indexing |
| Actions/checks/statuses | optional selected terminal CI results |
| Deployments | optional deployment/status outcomes |
| Members | optional exact team/member provenance; separate approval |

No write permission is part of this plan. Administration and security-alert permissions are
excluded. The connector remains disabled until configuration, secret references, and repository
IDs have been reviewed.

### 5.3 Source identity

Stable provider IDs are canonical source references:

```text
github.installation.id
github.organization.id
github.repository.id
github.user.id
github.team.id
github.issue.id
github.pull_request.id
github.comment.id
github.review.id
github.workflow_run.id
github.deployment.id
github.release.id
```

Logins, names, URLs, repository `owner/name`, issue/PR numbers, paths, and branch names are mutable
locators or aliases. They never define tenant or canonical identity.

## 6. Work-Evidence lane

### 6.1 Resource model

| GitHub resource | V1 Evidence kind | Source item key | Primary Repository relationship |
| --- | --- | --- | --- |
| repository snapshot/lifecycle | `document` | `repository/{repository_id}` | `repository_is_primary_subject` |
| issue snapshot | `ticket` | `issue/{issue_id}` | `issue_belongs_to_repository` |
| issue/PR conversation comment | `message` | `issue-comment/{comment_id}` | `comment_belongs_to_repository` |
| pull-request snapshot | `ticket` | `pull-request/{pull_request_id}` | `pr_targets_repository` |
| submitted review | `message` | `pull-review/{review_id}` | `review_belongs_to_repository` |
| inline review comment | `message` | `pull-review-comment/{comment_id}` | `review_comment_belongs_to_repository` |
| timeline transition | `event` | `timeline-event/{event_id}` | resource-specific relationship |
| selected commit metadata | `event` | `commit/{commit_sha}` | `commit_belongs_to_repository` |
| workflow/check terminal outcome | `event` | stable run/check ID | `run_executes_for_repository` |
| deployment/status | `event` | stable deployment/status ID | `deployment_targets_repository` |
| release snapshot | `document` | `release/{release_id}` | `release_belongs_to_repository` |

Every normalized resource carries one typed trusted primary Repository claim. Provider attributes
cannot populate the reserved `source_primary_*` namespace.

### 6.2 Deterministic model-facing content

Think does not currently receive arbitrary Evidence attributes. Essential semantics must therefore
appear in compact deterministic content.

Example PR content:

```text
Pull request #94: Bound payment-provider retry behavior
Repository: acme/payment-api (provider repository ID 501)
State: merged
Author: github:user:78241
Base: main @ abc123
Head: retry-policy @ def456
Merge commit: ghi789
Review decision: approved
Labels: reliability, payments
Linked issues: #81
Changed files: src/payments/retry.py; tests/payments/test_retry.py

Description:
Bound retries and add jitter to prevent retry storms during provider outages.
```

The canonical renderer normalizes Unicode and timezones, sorts unordered sets, excludes volatile
counters/presentation fields, and has an immutable version/digest.

### 6.3 Revision rules

- Mutable snapshots use provider `updated_at` plus the stable payload digest and existing conflict
  behavior. Same revision/different semantic content is quarantined, never arrival-ordered.
- Immutable provider events use a stable event ID or commit SHA.
- Comment/review edits append revisions; authenticated deletions create lifecycle overlays or
  tombstones without erasing historical Evidence.
- Webhook delivery GUID is transport idempotency only. It is not Evidence identity.
- A webhook wakes authoritative API hydration; it is not accepted as the complete resource truth.
- Only semantic fields create a new normalized resource revision. Reactions, counters, avatars,
  transient URLs, delivery timestamps, and provider response ordering do not.

### 6.4 Object grounding

The architecture requires a first-class `ObjectKind.REPOSITORY`; the current enum does not have
one. This is a proposed model-contract change and cannot be implemented until approved.

```text
github.repository.id:501 -> Repository: payment-api
github.user.id:78241     -> exact GitHub actor source reference
Repository payment-api  -> explicitly mapped System: Payment Platform
Repository payment-api  -> explicitly mapped Project: Atlas
```

Exact GitHub user references may match an already approved Person mapping. They do not merge with
Slack, Jira, or Notion actors by name or email. Bots remain automation actors.

Issues and PRs remain Evidence/source items, not Objects by default. This avoids an unnecessary
Object explosion. A later use case may introduce WorkItem Objects through a separate decision.

### 6.5 Think policy

State-driving signals initially include:

- issue intent/status changes;
- PR intent, draft/readiness, merge/close, and meaningful head/review changes;
- substantive human comments and reviews;
- selected terminal CI results;
- release and deployment outcomes; and
- repository lifecycle changes.

Intermediate CI states, reactions, counters, routine bot noise, every pushed commit, and every
changed code chunk do not trigger Think. Existing V1 downstream batching remains unchanged.

## 7. The three graphs

“The GitHub graph” is not one database with equal authority for every relationship. It comprises
three separately governed graphs.

### 7.1 Canonical company Object graph

Owned by the existing Object Registry:

```text
Company -> Project -> System -> Repository
Person  -> approved identity/source references
```

Only explicit source references, approved mappings, and governed resolution change this graph.
Code analyzers cannot mutate it.

### 7.2 Derived GitHub work graph

Rebuildable from canonical Evidence/source references:

```text
Issue      REFERENCES       Pull request
Pull req   AUTHORED_BY      GitHub actor
Review     REVIEWS          Pull request
Pull req   MERGED_AS        Commit SHA
Deployment DEPLOYS          Commit SHA
Release    TARGETS          Commit/tag SHA
```

Every node/edge points back to canonical Evidence IDs or stable source item references. This graph
accelerates retrieval but never replaces Evidence history.

### 7.3 Derived code graph

Built from an exact repository revision:

```text
Repository
  CONTAINS -> File
File
  DECLARES -> Class / function / constant
Class
  CONTAINS -> Method
Symbol
  REFERENCES / IMPLEMENTS / POSSIBLE_CALL -> Symbol
File or repository
  DECLARES_DEPENDENCY -> package/workflow/repository reference
Code chunk
  PARENT / CHILD / PREVIOUS / NEXT -> code chunk
```

Each edge has extraction provenance and an authority class. Exact SCIP relationships, declared
manifest dependencies, and syntax candidates must not be presented as equally certain.

## 8. Code-graph contract

### 8.1 Generation identity

One graph generation is bound to:

```text
tenant_id
source_instance_id
installation_generation
provider_repository_id
repository_commit_sha
branch role (initially default branch only)
file-selection policy ID/digest
Tree-sitter grammar bundle ID/digest
chunking policy ID/digest
SCIP indexer matrix ID/digest, if enabled
dependency resolver policy ID/digest
embedding model ID/digest/dimensions, if enabled
graph schema version
```

Changing any semantic component requires a new generation. A current graph is never silently
reinterpreted with a newer parser, grammar, chunker, indexer, or embedder.

### 8.2 Logical storage model

The first implementation uses PostgreSQL rather than a separate graph database.

```text
retrieval.code_repository_heads
  tenant + source + repository -> current generation and exact commit

retrieval.code_index_generations
  identity/config digests + target commit + BUILDING/READY/CURRENT/FAILED/RETIRED

retrieval.code_generation_files
  generation + normalized path -> blob digest, language, size, exclusion outcome

retrieval.code_blob_analyses
  blob digest + analyzer policy -> reusable parse/chunk output digest

retrieval.code_chunks
  generation + path + chunk key -> symbol, span, text digest, optional embedding

retrieval.code_symbols
  generation + symbol occurrence ID -> qualified name, kind, path, span

retrieval.code_edges
  generation + source occurrence -> relationship -> target/unresolved locator
  + authority class + producer/version + exact provenance

retrieval.code_generation_receipts
  counts, exclusions, failures, unresolved references, coverage, digests
```

Tables above are logical architecture names; exact migration names are specified in their owning
PR.
PostgreSQL adjacency rows and indexed recursive queries are sufficient initially. A dedicated graph
database requires measured query/scale evidence and a separate operational decision.

### 8.3 Stable identifiers

```text
generation_id = digest(repository + commit + all policy/config digests)
file_key       = normalized repository-relative path within one generation
blob_key       = Git blob/content digest + analyzer policy digest
chunk_key      = deterministic structural location + content digest
symbol_id      = generation + language + qualified symbol + path + exact source span
edge_id        = generation + source symbol + relationship + target locator + producer
```

`symbol_id` is an immutable occurrence in one generation, not a promise that renames retain
identity. A separate logical lookup key may connect an unchanged qualified symbol across
generations, but it is a retrieval hint—not canonical identity.

### 8.4 Edge authority

| Authority | Meaning | May support factual navigation? |
| --- | --- | --- |
| `structural_exact` | Tree-sitter containment/span | yes, within successful parse |
| `scip_exact` | indexer-resolved definition/reference/implementation | yes, within coverage receipt |
| `manifest_declared` | exact dependency declared by manifest/lock/workflow | yes, as a declared dependency |
| `catalog_approved` | owner-approved repo/package/System mapping | yes |
| `syntactic_candidate` | name-shaped import/call from parsing only | search expansion only |
| `semantic_candidate` | embedding/LLM similarity | search expansion only; never a graph fact |

Absence of an edge never proves absence of a relationship unless the language/tool coverage
contract explicitly supports that negative claim.

## 9. Graph extraction tools

### 9.1 Tree-sitter

Tree-sitter provides syntax trees and exact source ranges. Fyralis uses it for:

- language-aware chunk boundaries;
- file/class/function/method/constant structure;
- containment, parent/child, and neighbor edges;
- syntactic import/call candidates; and
- parse-error/coverage reporting.

It does not generally resolve which runtime definition a dynamic reference invokes.

### 9.2 SCIP

SCIP is a language-neutral index format; language-specific SCIP indexers are tools that emit it.
Where a qualified indexer and safe environment exist, Fyralis imports:

- symbol definitions and occurrences;
- cross-file references;
- implementation/override relationships when supplied; and
- external package symbol locators.

SCIP is not automatically a complete call graph. Coverage differs by language and build system.
Indexers requiring dependency installation or compilation run only in a later isolated analyzer
sandbox with no provider/production credentials, read-only source, bounded CPU/memory/time, and
default-denied network access.

### 9.3 Manifest and workflow analyzers

Deterministic parsers cover approved files such as:

```text
pyproject.toml / requirements and lock files
package.json and lock files
go.mod / go.sum
Cargo.toml / Cargo.lock
pom.xml / Gradle metadata
Dockerfiles
GitHub Actions workflow references
Helm/service-catalog manifests
CODEOWNERS
```

Package-to-repository and folder-to-System mapping requires exact package coordinates or explicit
catalog authority. Similar names never create cross-repository edges.

### 9.4 CocoIndex

CocoIndex is a possible extraction/index-maintenance dependency, not a source of Fyralis authority.
The first dependency decision must compare a small V1-owned Tree-sitter pipeline with CocoIndex on
the same fixtures for determinism, incremental behavior, packaging, resource use, failure recovery,
and license/security posture. Even if selected, Fyralis still owns GitHub authority, generation
identity, access, graph schema, receipts, Object mapping, and retrieval policy.

## 10. Maintaining and updating the graph

### 10.1 Initial build

```text
1. Verify active installation generation and repository allowlist.
2. Resolve the exact default-branch head commit through GitHub.
3. Create one BUILDING generation bound to that commit and policy digests.
4. Acquire an exact source snapshot into a disposable, repository-scoped workspace.
5. Inventory paths/blobs and apply deterministic exclusions.
6. Reuse matching content-addressed blob analyses.
7. Parse remaining files with Tree-sitter; emit chunks/symbols/structural edges.
8. Run approved SCIP/manifest analyzers, if enabled for the capability row.
9. Resolve only exact supported edges; retain unresolved locators and coverage counts.
10. Produce embeddings using the generation's exact model, if enabled.
11. Validate counts, digests, referential integrity, access generation, and target head.
12. Mark READY, then atomically promote the repository current-generation pointer.
13. Mark the prior generation RETIRED; preserve or purge it under policy.
```

No query observes a BUILDING generation.

### 10.2 Incremental update

```text
push/default-branch wake-up or reconciliation detects new head B
        |
        v
current graph at commit A; stage generation B
        |
        +-- unchanged blob -> reuse parse/chunks/embeddings
        +-- changed blob   -> reparse/rechunk/re-embed
        +-- new path       -> add
        +-- deleted path   -> omit from B
        +-- rename         -> exact Git rename/digest relation when available
        |
        v
re-resolve affected references/dependencies
        |
        v
validate B; compare GitHub current head and installation generation
        |
        +-- still valid -> atomic A-to-B promotion
        `-- superseded/revoked -> do not promote; coalesce toward newest allowed head
```

Changed files may affect references in unchanged files. Each analyzer declares its invalidation
scope:

- Tree-sitter local structure: changed blob only;
- exact project symbol resolution: changed files plus analyzer-required workspace index;
- manifests/locks: dependent resolution scope;
- grammar/indexer/policy change: full new generation;
- unknown impact: conservative full resolution rather than a partial claim.

Rapid pushes are coalesced. Intermediate commits remain addressable from GitHub history but do not
all require current-branch graph generations. PR Evidence retains their meaningful head SHAs.

### 10.3 Failure behavior

| Failure | Required behavior |
| --- | --- |
| parse error in some files | record exclusions/errors; qualify partial coverage; promote only if policy threshold passes |
| analyzer crash/timeout | fail generation or explicitly omit optional tier; never publish partial tier as complete |
| embedding outage | structural graph may qualify separately; vector capability remains unavailable |
| head changes during build | discard/retain non-current receipt and build newest head |
| installation generation changes | fence build; never promote |
| repository removed/revoked | hide current graph immediately; stop builds; purge derived data asynchronously |
| process crash | resume idempotently from generation work receipts or rebuild same generation |
| same generation ID/different output | integrity conflict and quarantine |
| unsupported language | file inventory/lexical fallback with explicit no-structure coverage |

### 10.4 Reconciliation

Webhooks provide low latency, not completeness. A periodic reconciliation compares:

- current installation repository inventory;
- stored repository/head/visibility/archive state;
- default-branch commit versus current graph generation;
- work-resource update watermarks and overlap windows;
- failed/missing graph generations; and
- permission/capability changes.

It repairs missed webhooks and never interprets one `403` or `404` as deletion.

## 11. Graph-aware retrieval

### 11.1 Query flow

```text
Question
  "How does GitHub rate limiting resume after restart?"
        |
        v
trusted scope planner
  tenant + principal + Repository/Project/System Objects + current access
        |
        +-- lexical search: rate limit, Retry-After, checkpoint
        +-- exact symbol search: RateLimiter, CheckpointStore
        +-- vector search: retry/resume behavior
        v
ranked seed chunks/symbols
        |
        v
bounded graph expansion
  parents + neighbors + definitions + references + tests + declared dependencies
        |
        v
diversify by file/repository/relation; rerank
        |
        v
exact hydration at the cited generation/commit
        |
        v
bounded result with coverage and provenance receipt
```

### 11.2 Multiple files and repositories

Multi-repository expansion occurs only through:

- approved Repository-to-System/Project Object relationships;
- exact SCIP external symbol/package coordinates;
- declared manifest/lock/workflow dependencies; or
- an explicit search scope chosen by trusted application code.

Results have per-file and per-repository caps so a monorepo cannot consume the complete context.
The retrieval receipt records seed lanes, traversed edge types, omitted results, graph generation,
commit SHA, access policy version, and coverage limitations.

### 11.3 Exact facts

Embeddings locate candidates; they never supply exact values. A rate-limit number, timeout,
feature flag, or retry count is read from the exact hydrated code/config chunk and reported with
commit/path/span. Environment overrides and unresolved dynamic configuration must be stated.

### 11.4 Initial model boundary

The current semantic contracts issue Evidence, Object, Proposition, and Source handles. They do
not issue code-chunk handles, and Memory writes require Evidence support. Therefore:

- code-graph search initially serves engineering search/answering and evaluation;
- work Evidence remains the only GitHub path that can drive durable State;
- no code-only State claim is admitted;
- code results may help humans inspect a State claim but cannot silently become its basis; and
- a later design must choose between route-suppressed code-snapshot Evidence and a new derived-code
  citation/provenance contract before Think consumes code directly.

That later choice is a model-layer semantic change and requires explicit owner authorization.

## 12. Authorization and lifecycle

| Operation | Work Evidence | Code/work projections | Current retrieval/Think |
| --- | --- | --- | --- |
| app suspended/uninstalled | preserve under retention | immediately hide; stop builds | deny |
| repository added | none until accepted/backfilled | build after scope acceptance | deny until ready |
| repository removed | preserve history | immediately hide, later purge | deny |
| permission narrowed | preserve history | disable affected capabilities | deny affected content |
| repo renamed/transferred | preserve stable ID and aliases | new generation/account relation | allow only if still authorized |
| repo archived | append lifecycle Evidence | retain final graph, reduce polling | current policy decides |
| repo deleted/inaccessible | confirm authoritatively | hide, tombstone, purge by policy | deny |
| issue transferred | append revision with new repo claim | update work relation | re-evaluate both scopes |
| comment/review deleted | lifecycle overlay/tombstone | remove current work relation | historical Evidence not currently retrievable if policy denies |
| force push | append meaningful PR revision | build selected current/default revision | reconcile; never erase old Evidence |
| review dismissed | append review lifecycle revision | update work relation | reconcile prior approval State |
| default branch changed | repository revision | build new branch generation then swap | old graph no longer current |
| actor renamed/removed | keep stable provider ID | update alias/membership | authorship preserved |

The first local implementation may use one explicitly trusted company-model service principal.
That does not prove per-user GitHub authorization. User-by-user serving requires a later approved
identity and access overlay.

## 13. Direct local path and later production transport

### 13.1 Temporary direct path

Owner: the GitHub connector workstream.

Purpose: prove source semantics, revisions, graph maintenance, Evidence/grounding behavior, replay,
and model value without waiting for production transport.

```text
mock/live-authorized GitHub read
  -> encrypted credential references
  -> sealed local raw capture
  -> deterministic local spool
  -> NormalizedEnvelopeV1
  -> existing trusted adapter/coordinator and PostgreSQL Evidence
```

Restrictions:

- disabled by default;
- local/disposable infrastructure only until live approval;
- no claim of durable production custody;
- exact raw/spool digests and restart receipts;
- no direct connector import of Evidence/Objects/Workflows/App;
- application composition owns the temporary handoff; and
- no alternative Evidence or Think writer.

### 13.2 Retirement gate

The direct transport is superseded when the GitHub source passes the existing raw-S3/raw-Kafka and
normalized-Kafka composition using the same fixtures and normalized digests. It may be deleted when:

1. mock plus authorized sandbox replay produces identical normalized and Evidence digests through
   direct and S3/Kafka paths;
2. Kafka/S3 crash, duplicate, redrive, retention, and access gates pass;
3. operator/runbook replacement is complete; and
4. no active script, deployment, test, documentation, or composition root depends on direct
   custody.

Provider-free fixture replay helpers may remain as test utilities, but production/runtime direct
composition must be removed. This deferral must be recorded in `docs/learnings/todo.md` when the
temporary implementation is accepted.

## 14. Package and dependency architecture

```text
src/fyralis/connectors/github/
  api.py                 public connector contracts
  types.py               strict provider DTO/config types
  client.py              read-only GitHub Cloud HTTP client
  discovery.py           installation/repository inventory
  webhooks.py            exact-byte signature/event validation
  acquisition.py         bounded backfill/reconciliation/checkpoints
  semantics.py           versioned high-signal projections/rendering
  normalizer.py          raw provider record -> NormalizedEnvelopeV1/control outcome

src/fyralis/ingestion/github.py
                         pure trusted normalized envelope -> EvidenceCandidate adapter

src/fyralis/code_index/
  api.py                 source-neutral graph/index/retrieval contracts
  types.py               generations, files, chunks, symbols, edges, coverage
  selection.py           deterministic path/language exclusion policy
  tree_sitter.py         structural analyzer adapter
  scip.py                later SCIP import adapter; no build execution
  manifests.py           deterministic declared-dependency extraction
  service.py             build/resume/validate/promote generation
  postgres.py            derived projection storage
  retrieval.py           hybrid seeds + bounded graph expansion

src/fyralis/app/
                         static composition, secrets, direct-local command, later runtime roles

tests/connectors/github/
tests/ingestion/
tests/code_index/
tests/fixtures/github/v1/
```

Proposed dependency rules:

```text
connectors.github -> foundation, ingestion public contracts
ingestion.github  -> foundation, evidence, ingestion public contracts
code_index        -> foundation plus approved retrieval-facing public value types
app               -> composes all public components
```

Forbidden:

- `connectors.github` importing Evidence persistence, Objects, Workflows, Semantic Loop, App, or
  code-index persistence;
- `code_index` importing connectors internals, Evidence writers, Objects writers, Workflows,
  Semantic Loop, or App;
- core packages importing `connectors.github`;
- provider payloads selecting classes or runtime plugins; and
- imports from `fyraliscore`, donor service roots, or sibling repositories.

Architecture checks must add scoped GitHub and code-index rules before implementation wiring.

## 15. Persistence and dependency changes

Expected future migrations:

- trusted GitHub installation/repository/capability/checkpoint rows;
- GitHub work-resource custody/checkpoint receipts for the direct local path;
- Repository Object-kind migration and source references, if approved;
- current authorization/lifecycle overlay rows required by the active ingestion plan;
- derived code-index generation, file, chunk, symbol, edge, embedding, and receipt tables; and
- current-generation pointer plus access-safe indexes.

Expected new dependencies require their own accepted lock update and supply-chain review:

- a pinned Tree-sitter Python binding;
- an explicitly pinned grammar bundle or individually pinned grammars;
- optional pgvector support already expected by the existing vector projection;
- later external SCIP indexer images/binaries, each pinned by digest and separately qualified; and
- an HTTP client decision consistent with the repository's minimal-dependency policy.

No dependency is authorized by appearing in this plan. CocoIndex, Tree-sitter grammar packs, and
SCIP indexers must not be added together speculatively in the first PR.

## 16. Testing and proof matrix

### 16.1 Contracts

- strict schema/version/unknown-field rejection;
- Unicode/timezone/deterministic ordering;
- raw bytes differ while stable normalized/Evidence bytes remain equal;
- stable provider IDs survive rename/transfer;
- same revision/different semantic content conflict;
- authority/installation-generation/command collision tests;
- `source_primary_*` reservation;
- immutable snapshots for every resource and graph contract; and
- dependency/architecture/donor-import guards.

### 16.2 Acquisition

- repository allowlist at discovery/request/normalization/import;
- pagination mutation, overlap, resume, and gap detection;
- primary/secondary rate limits, timeout, retry, conditional request;
- malformed/oversized/truncated/provider-shape drift;
- webhook signature, GUID dedupe, order inversion, and missed-delivery repair;
- installation generation change mid-page/mid-build; and
- credential/log/artifact redaction.

### 16.3 Work Evidence

- issue/PR/comment/review create/edit/delete/lifecycle cases;
- force push, review dismissal, merge, release, deployment, terminal CI;
- issue transfer and repository move/rename/archive/removal;
- actor bot/null/deleted/same-name cases;
- replay and reverse staging produce identical results;
- exact Repository/actor bindings and no name-based cross-source merges;
- access loss blocks stored Evidence before Think; and
- semantic filter prevents volatile updates from creating model work.

### 16.4 Graph build and maintenance

- supported/unsupported language fixtures;
- parse errors and malformed source;
- deterministic chunks/symbols/edges across process order;
- exact spans and UTF-8/Unicode paths;
- file add/edit/delete/rename and default-branch change;
- one-function edit reuses unchanged blobs/chunks/embeddings;
- grammar/chunker/indexer/embedder change creates a new generation;
- no BUILDING generation is queryable;
- atomic promotion and crash at every build/promote boundary;
- head supersession and push burst coalescing;
- exact vs candidate edge authority never conflated;
- unresolved references and coverage receipts;
- repository removal immediately hides the active graph;
- tenant/repository/generation collision and cross-tenant isolation;
- monorepo, large-file, generated/vendor/binary exclusions; and
- rebuild from GitHub snapshot produces the same generation digest.

### 16.5 Retrieval and value

- lexical, exact-symbol, vector, and graph lanes independently measured;
- parent/neighbor/definition/reference/test expansion;
- multi-file and approved multi-repository questions;
- per-file/repository caps and character/result budgets;
- exact number/config questions hydrate source instead of trusting embeddings;
- access and commit revalidation before returning excerpts;
- no-result versus incomplete-coverage language;
- ablation: text only vs text+vector vs structural graph vs SCIP graph;
- model/answer quality on decisions, ownership, current implementation, blast radius, and root
  cause; and
- marginal quality per stored chunk, query latency, and model token.

### 16.6 Scale

- many repositories and a large monorepo;
- at least 50,000 files in synthetic/provider-free qualification;
- rapid push burst during initial backfill;
- bounded CPU, memory, disk, database size, and embedding calls;
- restart and rebuild without full unnecessary re-embedding; and
- retention/purge behavior for retired generations.

## 17. Implementation boundaries

No boundary begins until this plan's required decisions are explicitly approved.

| Boundary | Scope | Exit gate |
| --- | --- | --- |
| GH-A | contracts/fixtures only: authority, resource semantics, IDs/revisions, Repository claim, graph schemas | snapshots, architecture guards, zero runtime/provider/dependency/migration change |
| GH-B | provider-free read-only client, mock server, discovery, bounded poll/backfill, webhook verification | faults/pagination/rate-limit/generation tests; disabled by default |
| GH-C | deterministic work normalizer, adapter, sealed direct capture/replay | normalized/Evidence parity, replay/conflict proof; no graph/Think |
| GH-D | local PostgreSQL Evidence import, exact Repository/actor grounding, access fence, provider-free Think preflight | fail-closed routes and one scripted Think proof; no live provider/model |
| GH-E | code-index Level 0-1: file inventory, Tree-sitter chunks, structural graph, lexical/exact retrieval | generation/rebuild/access/scale proof; no SCIP/model integration |
| GH-F0 | provider-free structural-chunk embedding-value preflight only | frozen ablation and supply-chain receipt; no runtime authorization |
| GH-F1 | pinned local learned-model candidate preflight only | unchanged frozen ablation, exact model/config/runtime identity and local resource observation; no persistence/runtime authorization |
| GH-F2 | sanitized representative learned-model benchmark only | 32-case frozen Recall@3 gate beats both references by approved margin with no control regression; no persistence/runtime authorization |
| GH-F3 | disabled local learned-vector persistence and semantic query core | exact model/generation binding, reuse, access-first/final fencing, bounded batches and crash/retry proof; no application activation |
| GH-F-live | artifact distribution, large-repository operations and production activation | approved delivery mechanism, resource/rebuild/access proof and explicit rollout authority |
| GH-G | disabled SCIP definition/reference import for one selected language/toolchain | pinned isolated indexer, clean-lint artifact, coverage and exact-navigation proof; representative-repository qualification remains separate |
| GH-H | manifest/workflow dependencies and approved cross-repository mapping | no guessed repo/System edges; multi-repo retrieval proof |
| GH-I-local | provider-free GitHub App authentication and exact Cloud-origin client qualification | signed-JWT/token-scope/generation/retry tests against injected transport; disabled and no provider contact |
| GH-I-live | live GitHub Cloud qualification against an explicitly consenting sandbox | permissions/rate/revision/lifecycle/counts; still not production |
| GH-J | code-context model contract, only if separately approved | cited-access-safe value proof and no unsupported State writes |
| GH-K | S3/Kafka custody and production hardening under the governing ingestion plan | parity, recovery, security, operations, shadow/canary gates |

Each boundary uses tests first, complete diff review, strongest relevant validation, required
repository-record updates, and a separate local commit. No later boundary starts automatically when
an owner/external/model decision is required.

## 18. Lifecycle accounting

### Added by the eventual work

- GitHub source contracts/client/normalizer/adapter;
- temporary sealed direct capture and replay;
- Repository Object kind/source claim, if approved;
- derived work graph and code-index component;
- graph migrations, fixtures, receipts, diagnostics, and tests; and
- local operator documentation.

### Modified

- static application composition;
- architecture dependency rules;
- installation/access lifecycle policies;
- Object and retrieval contracts where separately approved;
- release/dependency lock only in the boundary that owns new dependencies; and
- repository records after implementation evidence exists.

### Deliberately preserved

- existing `NormalizedEnvelopeV1`, wire/Evidence/command separation;
- sole Evidence writer and immutable revision semantics;
- `EVIDENCE_STORED_PENDING_GROUNDING` custody/readiness separation;
- fail-closed route readiness;
- existing downstream Think batching;
- current Memory admission requiring Evidence support;
- Slack/Notion/Jira behavior and histories; and
- production-readiness and WP15 gates.

### Superseded and retired later

- the temporary direct GitHub runtime handoff, after S3/Kafka parity and recovery proof;
- retired graph generations according to approved cache/retention policy; and
- any extraction dependency that fails deterministic/security/value qualification.

### Not superseded

The code graph does not supersede Evidence, the Object Registry, Memory, Retrieval authority, or
GitHub itself. It is a deletable and rebuildable projection.

## 19. Accepted GH-A defaults and later required facts

The project/change owner accepted these architectural defaults in DEC-277. Items that depend on an
actual live sandbox remain intentionally unselected until their later gate.

1. **Repository Object:** add `ObjectKind.REPOSITORY` rather than using `SYSTEM` or `OTHER`.
2. **Initial work corpus:** repository + issues + PRs + conversation comments + submitted/inline
   reviews; add releases/deployments/terminal CI when enabled.
3. **Repository scope:** explicit selected repository IDs; never all-future repositories by default.
4. **History:** all open work plus the previous 12 months of closed/merged work for the first live
   sandbox, adjustable only after scale evidence.
5. **Permissions:** one read-only GitHub App with Metadata, Issues, Pull requests, and Contents;
   Actions/Checks/Deployments/Members are separately enabled capabilities.
6. **Authorization audience:** one trusted company-model service principal for the first local/live
   sandbox; do not claim per-user GitHub visibility.
7. **Graph storage:** PostgreSQL versioned projection; no graph database initially.
8. **Graph level:** implement Levels 0-1 first; qualify SCIP one language at a time; do not promise
   a universal call graph.
9. **Branches:** current default branch only; PR head/base SHAs stay in Evidence, with on-demand
   historical code retrieval deferred.
10. **Languages:** choose the first Tree-sitter grammar set from the consenting sandbox's actual
    repositories at the GH-E dependency gate; no language or speculative universal grammar bundle
    is selected by GH-A.
11. **Extraction dependency:** run a focused Tree-sitter/CocoIndex comparison before selecting the
    incremental engine; do not add both architectures.
12. **Code-to-State:** keep code graph answer/retrieval-only until a later model-contract decision.
13. **Deletion/retention:** access loss hides immediately; historical Evidence follows retention;
    derived graphs are asynchronously purged and always rebuildable.
14. **Direct-path ownership:** accept the temporary local composition and its mandatory S3/Kafka
    retirement gate without treating it as connector qualification.
15. **Live target:** provide a consenting GitHub Cloud organization and repositories only after
    provider-free GH-A through the applicable local gates pass; no live target is selected now.

## 20. Confirmation and next action

DEC-277 authorizes implementation to begin with **GH-A only**: contract tests, immutable sanitized
fixtures, public schemas, architecture rules, and the minimum types needed to satisfy those tests.
GH-A must not access GitHub, add Tree-sitter/CocoIndex/SCIP dependencies, create migrations, write
Evidence, run Think, or begin GH-B automatically.

This sequencing prevents provider code, graph tooling, or code embeddings from silently deciding
the canonical Evidence, Object, access, or model architecture.

## 21. GH-A implementation record

GH-A is locally complete on 2026-09-16. It adds:

- strict disabled GitHub Cloud installation authority and external-secret-reference contracts;
- deterministic GitHub work-resource identities, revision modes, actor references and typed primary
  Repository claims;
- reserved `source_primary_*` protection for source-provided attributes;
- source-neutral generation, file, chunk, symbol, node, edge and coverage contracts;
- domain-separated generation IDs derived from exact canonical authority/commit/policy bytes;
- immutable sanitized contract fixtures and public-schema snapshots; and
- scoped architecture rules that isolate GitHub and code-index code from canonical/runtime layers
  and retain the global donor-import prohibition.

It adds no HTTP client, webhook receiver, acquisition loop, normalizer, ingestion adapter,
repository Object kind, migration, persistence, parser, embedding, SCIP indexer, runtime wiring,
Evidence write, Object mutation, Think behavior, dependency or deployment setting. GH-B remains a
separate provider-free boundary and does not inherit a live-provider or production claim from GH-A.

## 22. GH-B implementation record

GH-B is locally complete on 2026-09-16. It adds a provider-free, read-only acquisition core that is
usable only with a literal loopback mock origin and an explicitly enabled trusted authority. The
connector remains disabled by default because the governing authority contract still defaults to
`enabled=false`; no application or deployment composition enables it.

The boundary proves:

- paginated installation-repository discovery, exact trusted-account checks, allowlist
  intersection and failure when an allowlisted repository is absent;
- fixed read-only endpoints for issue/PR snapshots, conversation comments, inline review comments
  and submitted reviews, with bounded pages, resources, requests, response bytes, timeouts and
  retries;
- explicit page-number resume, deterministic UTC `since` queries, overlap deduplication and
  same-ID/different-content conflict rejection;
- current-authority checks before every work-page request, so an installation-generation or
  authority change fences the running cycle before another provider call;
- primary/secondary rate-limit fail-closed behavior, ambiguous `403`/`404` handling, malformed
  response rejection and safe credential/body-free errors; and
- exact-body HMAC-SHA-256 webhook authentication, canonical delivery-GUID validation, trusted
  installation/repository checks and a bounded process-local duplicate guard. A verified webhook
  is only a hydration wake-up and never canonical resource truth.

Immutable sanitized fixtures and a deterministic loopback HTTP server exercise provider response
shapes without contacting GitHub. GH-B adds no GitHub App JWT or installation-token minting, secret
resolver, live GitHub request, durable checkpoint/custody store, normalizer, normalized envelope,
Evidence adapter/write, Object behavior, graph build, parser/indexer, database migration, worker,
Kafka/S3 path, Think behavior, dependency or deployment enablement. Durable capture/replay and
semantic normalization remain GH-C; live GitHub Cloud compatibility remains GH-I.

## 23. GH-C implementation record

GH-C is locally complete on 2026-09-16. The existing typed primary-Object claim now represents
either its preserved Jira Project shape or a correlated GitHub Repository relationship; invalid
cross-source combinations remain rejected. Trusted GitHub adaptation reloads installation
generation, Repository allowlist and accepted access rather than trusting envelope assertions.

Already-acquired provider-free pages are sealed with the existing content-addressed trial custody
and deterministically replayed into issue, pull-request, conversation-comment, submitted-review and
inline-review records. Rendering normalizes Unicode/timezones, sorts labels and excludes counters,
presentation URLs and response order. Exact GitHub user IDs remain source-scoped actor locators.
Same-content overlap deduplicates; same source revision with different semantics fails closed.

Every record uses the existing `NormalizedEnvelopeV1`, Evidence canonicalization and trusted append
command derivation. Tests prove replay stability, wire/Evidence separation, volatile-raw-field
immunity, reserved namespace protection, same-revision conflicts, generation fencing and Jira
compatibility.

GH-C adds no provider request, token minting, canonical Evidence write, database, migration,
Repository Object, actor merge, route/readiness behavior, graph build, parser/indexer, Kafka/S3,
worker, deployment setting, Think behavior or model call. TODO-20260916-081 still requires the
direct-local runtime handoff to be retired after GH-K transport parity.

## 24. GH-D implementation record

GH-D is locally complete on 2026-09-16. The temporary direct-local application composition now
hands GitHub normalized envelopes to the existing PostgreSQL ingestion coordinator and sole
Evidence writer. Every routed append is durably recorded as
`EVIDENCE_STORED_PENDING_GROUNDING` behind the existing `source_ingestion_v1` route-readiness
policy; it is not claimable merely because Evidence storage succeeded.

One forward Object migration adds the accepted first-class `repository` kind, and one forward
ingestion migration generalizes the historical Project-named captured-reference column without
rewriting historical migration evidence. Exact `github.repository.id` and `github.user.id` source
references create one Repository Object and source-scoped Person Objects. Bindings use only exact
provider IDs rendered in Evidence; names and logins never merge actors.

The local grounder compares the captured Repository claim and arrival access with freshly supplied
trusted installation generation, allowlist and accepted Repository access. It promotes a route to
`READY_FOR_THINK` only after exact Repository grounding. Access narrowing, inactivity or generation
change clears readiness and parks the work before Think. The versioned GitHub preflight binds the
same current access digest and required compartments, and the provider-free controller rechecks
that authority immediately before claiming the frozen batch.

Disposable PostgreSQL proof imports the five-record sanitized corpus, creates four exact Objects
and ten bindings, demonstrates replay, access and generation parking, freezes one existing
fixed-count Think batch, and completes it through the existing assimilation runtime with zero
external model calls and zero State effects. Jira import/preflight, migration replay, wheel
packaging and release-contract regressions remain green.

This local access fence is deliberately not a production authorization overlay or durable
provider-authority store. It cannot authorize a live worker, user-specific visibility, a deployed
role or model egress. Live GitHub, graph extraction, Kafka/S3, production access lifecycle and
production Think activation remain in GH-I, GH-E–H, GH-K and the governing production gates.

## 25. GH-E implementation record

GH-E is locally complete on 2026-09-16 for Python only. The required extraction comparison selected
a small V1-owned Tree-sitter pipeline over CocoIndex for this boundary. Official Tree-sitter Python
bindings and the Python grammar provide the exact concrete syntax tree and byte/point ranges needed
by the accepted graph contract with two pinned packages. CocoIndex provides a broader incremental
dataflow, lineage, scheduling and target-maintenance control plane; adopting it here would duplicate
Fyralis-owned generation identity, PostgreSQL projection, access checks, receipts, recovery and
atomic promotion before measured evidence justified that second architecture. This is a scoped
selection, not a permanent rejection of CocoIndex. Sources:
[Tree-sitter Python](https://github.com/tree-sitter/py-tree-sitter/blob/master/README.md) and
[CocoIndex](https://github.com/cocoindex-io/cocoindex).
The lock contains exact versions and hashes; both installed distributions include MIT license
files, support Python 3.12, and introduce no runtime service, credential, network or build execution.

The derived PostgreSQL projection now stores exact-commit generations, a single access-hideable
current Repository head, Level-0 file inventory, tenant/path/content-addressed analysis reuse,
Python module/class/function/method chunks and symbols, structural edges, coverage and a
content-free build receipt. Builds are serialized per tenant/source/Repository, staged and promoted
atomically. A crash before promotion rolls back all staged rows. Rebuilding the same generation is
idempotent only when its graph digest is identical; different output is an integrity conflict.

Every build and query revalidates active tenant, source, connector installation, installation
generation and Repository allowlist authority. `.git`, virtual environments, dependency/vendor and
build directories are pruned; symlinks, binary/invalid UTF-8, oversized and unsupported-language
files are excluded explicitly. Only current visible generations participate in bounded lexical,
exact-symbol or structural-neighbor retrieval. Python parse errors produce partial coverage and
never a false completeness claim.

Provider-free qualification covers 50,000 synthetic inventory paths, Unicode, overloads, malformed
syntax, repeated-name lexical parentage, add/edit/delete behavior, unchanged-blob reuse, duplicate
concurrent builds through one service, crash/retry, same-generation conflicts,
cross-tenant/access/install-generation denial, bounded returned source text and structural
expansion.
An exact archive of V1 commit `ed64514ab57b0a5f625eaf8e3632a741be638478` produced 988 files,
573 parsed Python files, 8,619 chunks, 8,046 symbols and 39,082 structural edges with zero parse
failures; exact-symbol lookup found `IngestionCoordinator`, and replay returned the identical
receipt. That proof used a disposable database and no provider, credential, model or networked
analyzer.

GH-E adds no SCIP, embeddings, manifest/workflow edges, code-to-State contract, model call, live
GitHub access, Kafka/S3, worker, deployment or production activation. The code graph remains a
rebuildable answer/search projection and cannot support canonical Evidence or State. GH-F remains a
separate value/embedding gate; GH-G remains the first possible SCIP gate.

## 26. GH-F0 provider-free embedding-value preflight

GH-F0 is locally complete on 2026-09-16. It deliberately stops before code-index persistence or
runtime search changes. A frozen synthetic Python corpus is parsed through the GH-E Tree-sitter
analyzer into structural symbol chunks. Six fixed questions compare equal top-one budgets for the
existing text/structural reference lane, a local 512-dimensional alias/feature-hashing candidate,
and weighted rank fusion. The candidate is deterministic, digest-pinned and uses no new package,
provider, credential, network access or model call.

The text/structural lane retained 3/3 controls and found 0/3 synonym-heavy semantic targets. The
local vector candidate retained 3/3 controls and found 2/3 semantic targets. Fusion retained 3/3
controls and found 1/3 semantic targets, improving overall top-one recall from 3/6 to 4/6. The
remaining class-versus-method misses are preserved rather than tuned away. Reversed input replay
is byte-identical. The versioned receipt is
`artifacts/evaluation/github-code-embedding-ablation-v1/provider-free.json`.

This proves only that an optional candidate lane can add retrieval value on the frozen mechanical
corpus. The alias table deliberately supplies controlled semantic equivalence; it is not a learned
model-quality result and is not a suitable production embedder. GH-F remains open until an owner
approves a concrete local model or external provider/data-egress choice and that exact candidate
passes a representative frozen ablation, generation persistence/reuse, access-first search,
failure recovery, resource and supply-chain gates. No model is selected and no runtime,
persistence, migration, dependency, code-to-State or Think behavior is added by GH-F0.

## 27. GH-F1 pinned local learned-model candidate preflight

GH-F1 is locally complete on 2026-09-16 as an evaluation boundary only. The project/change owner
authorized the recommended local, no-data-egress model check but did not authorize persistence or
runtime activation. The candidate is `jinaai/jina-embeddings-v2-base-code` at exact repository
revision `516f4baf13dec4ddddda8631e019b5737c8bc250`, using its official 162 MB quantized ONNX
artifact, tokenizer, configuration and mean-pooling configuration. Every input artifact is
SHA-256 verified before inference. The evaluator executes no remote model code and uses an
isolated temporary `onnxruntime==1.22.1`, `tokenizers==0.22.0`, `numpy==2.5.3` CPU environment;
none of those packages became application dependencies.

The GH-F0 fixture remained byte-identical. At equal top-one budgets, the text/structural baseline
retained 3/3 controls and found 0/3 semantic cases. Learned-vector and learned-fused lanes retained
3/3 controls and found 1/3 semantic cases. Reversed replay was identical. Two local inference
passes took about 1.47 seconds and reached about 445 MiB peak RSS in this one observed environment.
The immutable receipt is
`artifacts/evaluation/github-learned-code-embedding-ablation-v1/local-onnx-candidate.json`.

This is a modest candidate result, not full GH-F: it improves on the text baseline but does not
outperform GH-F0's handcrafted vector lane, and six synthetic cases are not a representative
quality corpus. It authorizes neither embedding persistence nor runtime search. Full GH-F still
requires an owner-approved representative corpus and pass threshold, application dependency and
artifact distribution decision, immutable generation reuse, access-first query, crash/rebuild,
scale/resource and disabled-by-default activation proof. No migration, index write, query-path
change, model input, code-to-State behavior, provider access or deployment setting is added here.

## 28. GH-F2 sanitized representative learned-model benchmark

GH-F2 is locally complete on 2026-09-16 as an evaluation-only boundary. The project/change owner
approved a frozen representative Python corpus and the recommended gate: under one equal Recall@3
budget, learned fusion must retain the stronger of the text/structural and handcrafted control
recalls and improve semantic recall by at least 0.15 absolute over the stronger reference.

Before the pinned model ran, the benchmark froze 32 independent sanitized functions and 32 queries:
eight lexical/exact controls and 24 paraphrased implementation questions spanning acquisition,
pagination, retries, custody integrity, transactions, idempotency, leases, tenant isolation,
permission revocation, installation fencing, malformed responses, identity, grounding, batching,
index generation, incremental reuse and purge. Fixture SHA-256 is
`486b96bb8d243addee4a3beed17e66b0bfba3f20faeec39a081c297a32d4c7dd`.
The initial harness attempt made no inference because its generation-ID prefix failed the existing
GH-E contract; the corrected runner uses the required `gix_v1_<sha256>` identity and has a
regression test for all 32 parsed documents.

All lanes retained 8/8 controls. Semantic Recall@3 was 19/24 (0.7917) for text/structural, 17/24
(0.7083) for the handcrafted candidate and 24/24 (1.0) for both learned vector and learned fusion.
The learned fused gain over the stronger reference was therefore 0.2083 and passed the approved
0.15 threshold. Reversed replay was exact. Two passes took about 8.11 seconds and reached about
681 MiB peak RSS in this environment. The immutable receipt is
`artifacts/evaluation/github-code-embedding-representative-v1/local-onnx.json`.

This qualifies the pinned Jina V2 ONNX candidate for the next engineering decision, not runtime.
The benchmark is synthetic and Python-only, and each file intentionally isolates one implementation
concept; it does not prove large-monorepo precision, multi-language quality, artifact distribution,
dependency security, persistence/reuse, access-first query, crash/rebuild or production resource
behavior. No package dependency, model artifact, migration, embedding write, query-path change,
model input, code-to-State behavior, provider access or deployment setting is added by GH-F2.

## 29. GH-F3 disabled local embedding persistence and retrieval

GH-F3 is locally complete on 2026-09-16. It adds an optional `code-embeddings` dependency group
for exact `numpy==2.5.3`, `onnxruntime==1.22.1` and `tokenizers==0.22.0`; the default application
installation and deployed composition do not install or construct it. The model binary is not in
Git. A caller must inject the exact pinned local artifact directory, and construction verifies the
seven model/tokenizer/configuration files by SHA-256 before importing the optional runtime. There
is no download or network path in the loader.

An embedding-enabled code-index identity binds the exact model identity and 768 dimensions into
the existing immutable generation ID. Canonical embedding input is the NFC-normalized path,
structural path and chunk text; it deliberately excludes generation/chunk IDs so unchanged exact
content can reuse a tenant-scoped model/input cache. A forward retrieval migration stores that
cache separately from exact-generation chunk/vector membership. Both tables are rebuildable
derived retrieval data, never canonical Evidence, Object or State.

Builds embed only cache misses in fixed batches of at most eight, validate count, dimensions,
finite values and nonzero vectors, then stage graph and vectors in the existing atomic generation
transaction. An interruption before promotion leaves neither a queryable generation nor partial
cache/vector rows. Retry rebuilds safely; a later exact-commit generation reuses only matching
tenant/model/input vectors.

Semantic search first proves that the exact tenant/source/installation generation has a visible
current allowlisted Repository generation with the pinned model. Only then may it embed the query.
The final vector query repeats those current-access predicates to close the check/use window and
returns the existing bounded code-search hit contract. Inactive, revoked, wrong-installation and
wrong-Repository authorities return no result and make no embedding call.

The provider-free PostgreSQL proof covers structural-only compatibility, immutable generation
membership, incremental reuse, access-before-embedding, final access fencing, model mismatch,
bounded batching, interruption rollback and retry. The real pinned ONNX loader was also exercised
locally through PostgreSQL build and semantic search; it stored seven exact-generation chunks and
returned `src/retry.py` first for a paraphrased checkpoint-recovery query.

GH-F3 does not wire the embedder into the application, CLI, background work, GitHub handoff,
Evidence, grounding, Think or State. It does not install or distribute the model, contact GitHub,
use company data, alter general Evidence/State embeddings, or qualify production resources. A
later boundary must separately decide artifact publication/injection, deployment ownership,
large-monorepo resource behavior, multi-language quality and production activation.

## 30. GH-G disabled Python SCIP import and exact navigation

GH-G's clean-index core is locally complete on 2026-09-16. The selected matrix is
`scip-python==0.6.6` (npm tarball SHA-256
`be8e0a1ec180423c60e9f2c2672c208f49a35ab690ac0f8f1259e4223dbd6e42`) plus the
Sourcegraph SCIP CLI `v0.5.1` Linux-amd64 binary (SHA-256
`234383e78a6582af5f05323924ee9946862cb4efc5da640d06b03389411e55b4`). These are isolated
build tools, not application dependencies. Their domain-separated matrix digest is
`c9f1c9b57162069902771ec76b5f0c4d534346401dee549115dfd5a5b505a87b` and is part of code-index
generation identity whenever SCIP is enabled.

The strict importer accepts the pinned producer only, rejects duplicate and unknown JSON fields,
requires exact selected-document coverage, validates every source span in the indexer's observed
UTF-16 code-unit coordinates, and maps definitions to the existing exact Tree-sitter symbols.
Every non-local global reference becomes an immutable exact-span reference. A reference either
targets one mapped current-generation node or preserves its SCIP locator as unresolved; the
importer never guesses. Resolved references additionally create `SCIP_EXACT` `REFERENCES` edges.
The graph digest and build receipt bind the SCIP artifact digest and definition/reference coverage.

One forward migration stores these references as rebuildable derived data. Graph and references
stage and promote in the existing generation transaction; interruption exposes no partial current
generation and retry is deterministic. Definition lookup and incoming-reference lookup require
the exact tenant, source instance, installation generation and Repository authority at query time.
The frozen four-document fixture proves 14 definitions, four mapped structural definitions and 19
global references (eight resolved, eleven explicitly unresolved), including a non-BMP Unicode
offset canary, deterministic reorder, access loss, identity mismatch and crash/retry.

Import also requires an explicit clean result from the pinned SCIP CLI lint step. This is a real
gate, not a diagnostic: the CLI can report semantic errors while returning exit status zero.
The pinned indexer was measured against the repository's current 203-document `src` tree, but its
artifact is not qualified: the two observed runs used about 1.06--1.22 GiB peak RSS and 46--55
seconds, and lint reported duplicate local-symbol identities and missing relationship targets.
That artifact was not retained or persisted. TODO-20260916-083 requires a valid representative
configuration or replacement indexer and repeatable resource qualification before this capability
may be wired into any application or GitHub runtime.

GH-G adds no Node package to the application, indexer execution path, CLI/background worker,
GitHub request, company data, model input, Evidence/Object/State/Think change, production
transport, deployment setting or activation. SCIP-disabled structural and embedding generations
remain compatible. GH-H and every live/production boundary remain separate.

## 31. GH-H declared dependencies and approved cross-repository navigation

GH-H is locally complete on 2026-09-16 for three initial deterministic surfaces:
`pyproject.toml` PEP 508 project/optional dependencies, `package.json` dependency groups, and
GitHub Actions job/step `uses` references. Python requirements are parsed with `packaging`; JSON
rejects duplicate keys; workflows are structurally parsed with PyYAML's safe loader plus duplicate-
key rejection. Local actions, container actions and dynamic expressions are counted as ignored,
not converted into external graph facts. Shell text that happens to contain `uses:` is not parsed
as workflow structure.

Every exact declaration produces a file-to-external-package `DECLARES_DEPENDENCY` edge with
`manifest_declared` authority. An external package/action locator reaches a Repository only through
a caller-supplied `CodeRepositoryMappingV1` containing the exact canonical locator, immutable
provider Repository ID and approval reference. The sorted complete mapping set and approvals are
bound into the generation's dependency-resolver digest. Similar names, repository URLs, package
metadata and manifest text never create a mapping.

Mapped navigation returns a target only while both source and target Repository generations are
current and visible under the same tenant, source instance, connector installation, installation
generation and allowlist authority. Access narrowing hides the relationship immediately. Manifest
documents and dependency edges participate in the existing graph digest, atomic generation
promotion, idempotent replay and same-generation/different-content conflict behavior. No new table
is needed because the existing exact-generation edge schema already represents both declaration
and approved-catalog provenance.

The immutable fixture proves eight declarations from three documents, three explicitly ignored
workflow references, two approved mappings, deterministic input reorder, Unicode, malformed and
duplicate-key rejection, post-inventory mutation detection, policy substitution rejection,
cross-tenant/access denial and target revocation. `packaging==26.3` (Apache-2.0 or BSD-2-Clause)
and `pyyaml==6.0.3` (MIT) become direct runtime dependencies because production code imports them;
both were already present with hashes in the resolved repository lock, and their exact versions
are part of the dependency policy identity.

GH-H remains disabled unless a caller selects the dependency policy and supplies the exact trusted
mapping set. It adds no GitHub request, catalog mutation API, application composition, background
worker, model input, Evidence/Object/State/Think change, S3/Kafka path, deployed setting or
production activation. Additional manifest ecosystems and an operational catalog owner remain
TODO-20260916-084. Live GitHub qualification remains GH-I-live.

## 32. GH-I-local GitHub App authentication boundary

GH-I-local is locally complete on 2026-09-16. It splits the external gate without weakening it:
the application can now sign the GitHub App JWT and exchange it for a one-hour installation token,
but the tests inject every HTTP response and make no provider request. The implementation follows
GitHub's documented RS256, 60-second clock-skew and sub-ten-minute JWT requirements. `PyJWT[crypto]`
is an exact direct dependency because production connector code imports it; the already-resolved
PyJWT and cryptography artifacts remain hash-locked.

The exchange sends the exact sorted Repository-ID allowlist, capped at GitHub's documented 500-ID
request limit, and an exact read-only permission subset derived from installation authority. It
accepts a token only when the response reports `selected` Repository scope, the identical
Repository set, the identical permission set, a bounded expiration and unchanged installation
authority before and after the request. Malformed/duplicate JSON, redirects, overbroad or narrowed
scope, generation drift, authentication ambiguity, oversized responses and exhausted retries fail
closed without including a private key, JWT, installation token or provider body in diagnostics.

The existing acquisition client now also admits a distinct Cloud configuration whose origin is
fixed to the authority's literal `https://api.github.com`; the pre-existing provider-free
configuration remains loopback-only. Injected-transport tests prove that the returned credential
drives the unchanged discovery path. No CLI, secret value, target organization, Repository,
provider call, webhook exposure, live data, deployed setting, Evidence/model behavior or
production activation is added. The required human inputs and the still-open gate are recorded in
`docs/runbooks/github-app-live-qualification-v1.md`. GH-I-live remains blocked on an explicitly
consenting target and externally held App credentials.

## 33. First bounded GH-I-live qualification

The project/change owner authorized a single read-only live boundary on 2026-09-16 for private
Repository `Fyralisinc/fyralisv1` (`1353755231`) through installation `162190117`. The runner fixes
the Cloud origin, asks for only Contents/Issues/Metadata/Pull-requests read permissions and that one
Repository ID, verifies the returned scope, and rechecks immutable installation authority around
provider operations. The external PEM and output directory must be absolute, outside the checkout
and protected; no credential value enters configuration, logs, receipts or Git.

The boundary ends at sealed local raw custody and deterministic normalized envelopes. It does not
write canonical Evidence or a database, build a code graph, expose a webhook, invoke a model, enable
Think or alter deployed configuration. The content-free receipt binds authority IDs, discovered
Repository, exact default-branch commit/tree counts, history window, custody digest, normalized
digests/counts and before/after rate snapshots.

The first run passed exact token scope, singular discovery and complete tree inspection: 2,622
blobs, 305 trees, zero gitlinks and no truncation at default-branch commit
`a20340c4d6bced681b869a20950f3a5fc494cd6f`. Four acquired streams contained one pull request and no
comments or reviews, producing one normalized envelope. This establishes only basic real-provider
compatibility. The accepted all-open plus 12-month-closed policy is not yet exactly implemented by
the current single `since` query: stale open items remain an explicit gap. The corpus also did not
exercise multiple pages, revisions, deletion ambiguity, permission narrowing/revocation or
installation-generation rollover. Consequently GH-I-live and production remain open under
TODO-20260916-085; the result is not a route, deployment, model or Think authorization.

## 34. Provider-free exact initial-history correction

The first bounded live receipt demonstrated a policy mismatch: a global one-year `since` query is
bounded, but it does not guarantee an old still-open issue/PR or its older conversation. The local
acquisition path now implements the accepted initial default exactly enough for a later live gate:

1. page all open issues and PRs without a time cutoff;
2. page closed/merged work from the approved updated-time window;
3. freeze the union by provider work number and immutable database ID;
4. reject the run before thread acquisition when the configured parent bound is exceeded;
5. fetch each selected work item's complete issue-comment thread; and
6. fetch complete inline review-comment and submitted-review threads for selected PRs.

Open/closed work streams and every parent thread receive distinct custody resource identities, while
normalization retains the existing resource IDs, revisions and Evidence semantics. A caller-supplied
trusted aware `as_of` binds the cutoff for deterministic tests and receipts. Conflicting reuse of a
work number, returned state/cutoff mismatch or thread URL/custody-parent mismatch fails closed.
One shared request budget covers both work queries and every selected thread so fan-out cannot reset
the limit per parent. Pagination, response and per-stream resource bounds remain unchanged.

Provider-free mock tests prove exact paths, state/cutoff parameters, no cutoff on selected threads,
stable parent ordering, invalid-time rejection and normalization compatibility. The live runner now
uses this path for future fresh outputs, but no provider request was made in this boundary and the
first live receipt was not rewritten. Therefore the corrected behavior still requires explicit
fresh live-read authority, and the lifecycle/production gates in TODO-20260916-085 remain open.

## 35. GH-J1 provider-free Rust and Go Level-1 capability

GH-J1 is locally complete on 2026-09-16. It extends the exact-commit structural lane to the two
languages evidenced by the selected Alpen Labs public-repository qualification target: Rust and
Go. The owned extractor pins `tree-sitter-rust==0.24.2` and `tree-sitter-go==0.25.0`, emits module/
package, type, trait, implementation, function and receiver-method chunks and symbols, and retains
only syntax-proven declaration, containment and lexical-neighbor edges with
`structural_exact` authority. Invalid syntax fails closed for the complete file.

The historical Python-only selection, grammar, chunking and analyzer identities remain executable
and unchanged. A separate Python/Rust/Go profile binds the exact sorted grammar set and distinct
selection, grammar-bundle, chunking and analyzer-policy digests. Therefore a multi-language build
cannot reinterpret or reuse a Python-only generation silently. The same tenant, source,
installation-generation and Repository allowlist checks continue to guard build and retrieval; the
new profile does not add a schema, model input, State authority, background worker or activation.

Sanitized immutable Rust and Go fixtures prove deterministic Unicode-safe extraction, Rust impl and
trait methods, Go receiver methods, parse-error closure, language selection and mixed-generation
storage/search coverage. Existing Python, SCIP and manifest regressions remain unchanged. The two
new grammar packages are direct hash-locked runtime dependencies because production extraction code
imports them; both are MIT licensed. This is Level 1 only: Tree-sitter does not establish cross-file
definitions, references, calls, trait/interface implementation resolution or impact paths.

The next boundary is a separate exact-commit public-Repository qualification lane. It may acquire a
named public Alpen Repository without App credentials, build the disabled local graph and produce a
content-free quality receipt. It must not treat public visibility as model-egress, Think,
production-deployment or cross-Repository authority, and any authenticated high-volume path remains
separately governed.

## 36. GH-J2 exact public-Repository qualification

GH-J2 is complete on 2026-09-16 for two exact public commits. The disabled runner accepts only a
canonical lowercase owner/name, expected positive Repository ID and full commit SHA. It verifies
the unauthenticated GitHub metadata and commit responses, downloads only that commit from the fixed
GitHub codeload origin, rejects redirects, credentials, unsafe archive paths, links, duplicate/
case-colliding paths and configured byte/file expansion overflow, then deletes raw source with its
temporary directory. Its external mode-0600 receipt contains identities, digests, counts and graph
integrity measurements but no source body.

`alpenlabs/alpen` at `3ff81c5b69ee3d791e11c62dc272ed5989b81e6c` parsed 727/727
selected files into 11,428 symbols and 59,470 structural edges. `alpenlabs/gnark` at
`56ce84b08e0e53c3e6324fc51bf5220c7c1f224e` parsed 753/753 selected Go files into 8,927
symbols and 43,217 structural edges. Both had zero duplicate node IDs, dangling edges or
symbol/span-name mismatches. An exact Alpen rerun produced a byte-identical receipt.

The result passes Level 1 only. The Go Repository is an Alpen public fork and proves Go parser/scale
compatibility, not first-party organizational truth. The graph has no cross-file semantic edge and
cannot answer exact calls, references, implementations or impact. The detailed assessment and next
Level-2 gate are in `docs/reports/github-alpen-level1-graph-quality-20260916.md`.

## 37. GH-J3A frozen Rust/Go semantic-indexer evaluation gate

GH-J3A is locally complete on 2026-09-16 as an evaluation-only boundary. It adds an immutable
sanitized Rust/Go corpus and freezes exact definition, call-site-navigation and implementation
questions before choosing any production graph importer. The content-free evaluator resolves each
question by exact SCIP symbol identity and expected source location, fails missing or ambiguous
answers, and makes graph admissibility depend on both complete question success and an independent
clean SCIP lint result. It emits no graph edge.

rust-analyzer `0.3.3049-standalone` produced a lint-clean Rust artifact that answered exact
cross-file trait reference and method-call navigation, but emitted no trait implementation
relationship. `scip-go==0.2.7` answered all three Go questions with implementation indexing
enabled, but both SCIP CLI `v0.5.1` and current pinned `v0.10.0` rejected its relationship targets.
With `--skip-implementations`, Go lint passed and exact interface reference/call navigation passed,
but the implementation question necessarily failed. Neither matrix is therefore admitted as a
complete Level-2 graph source.

The detailed evidence is in
`docs/reports/github-rust-go-scip-candidate-evaluation-20260916.md`. A later GH-J3B may evaluate the
lint-clean partial navigation modes against frozen questions on exact public Alpen commits. It must
not label reference navigation as a precise runtime call graph, import candidate relationships,
activate retrieval/models/Think, or weaken the implementation and impact gates.

## 38. GH-J3B exact public Alpen semantic-index qualification

GH-J3B is locally complete on 2026-09-16 as an evaluation-only boundary. Five Rust and five Go
navigation questions were frozen against the exact public commits qualified in GH-J2 before either
index was scored. The evaluator now accepts the current SCIP CLI's snake-case JSON spelling as
well as the already-tested camel-case spelling, while rejecting ambiguous dual spellings. This is
diagnostic compatibility only; it adds no importer or graph authority.

The accepted Rust measurement ran rust-analyzer `0.3.3049-standalone` inside a networkless
Bubblewrap sandbox because source inspection established that its SCIP command invokes
compile-time dependency checking even when build-script and proc-macro analysis are disabled. It
answered 4/5 questions, but SCIP CLI `v0.10.0` lint reported 93,453 errors and 6 warnings. The Go
measurement used `scip-go==0.2.7` with implementation relationships and tests skipped in a
networkless sandbox of the same class; it answered 4/5 questions, but lint reported 43,709 errors
and 37 warnings.
Neither whole-repository artifact is admissible.

Fyralis therefore retains the qualified Tree-sitter Level-1 graph and imports no Rust/Go semantic
relationship from these artifacts. A later experiment may compare language-server point queries
against a frozen question set, with a new partial authority if they prove deterministic and
resource-bounded. Implementation, precise call, dynamic-dispatch and impact claims remain closed.
The full evidence and exact artifact digests are in
`docs/reports/github-alpen-level2-candidate-quality-20260916.md`.

## 39. GH-J3C exact language-server point-query qualification

GH-J3C is locally complete on 2026-09-16 as an evaluation-only boundary. It adds a strict
content-free transcript scorer whose output always denies graph-import authority. Every transcript
binds tool name/version, exact Repository identity and commit, and one normalized answer per frozen
question; missing, extra, duplicate, ambiguous and wrong answers fail closed.

Against the exact GH-J2 public commits, `gopls v0.16.2` answered all five Go questions and produced
byte-identical normalized transcripts across two isolated replays. rust-analyzer
`0.3.3049-standalone` answered four of five across two byte-identical isolated sessions. Its
`TaskStore::get` result points to the blanket `Arc<T>` implementation rather than the pre-frozen
trait declaration, so the result remains failed instead of changing the expected answer after
observation.

Point queries avoid trusting an invalid whole-repository SCIP artifact, but they introduce a
stateful resource boundary. Observed fresh-process Go queries took 6.44–7.68 seconds and roughly
1.24–1.60 GiB peak RSS. No graph edge is imported. Before a Go-only partial navigation authority is
proposed, a persistent-session gate must prove cold/warm behavior, bounded concurrency, restart,
exact-commit cache invalidation and isolation. Rust requires a separately frozen alternate-target
or multi-hop rule. The detailed evidence is in
`docs/reports/github-alpen-language-server-point-quality-20260916.md`.

## 40. GH-J3D persistent Go language-server session gate

GH-J3D is locally complete on 2026-09-16 as a disabled evaluation-only boundary. Its immutable
policy freezes two runs, five questions, 30-second readiness, two-second warm-query, 2-GiB
process-tree RSS and exactly two-in-flight request limits before execution. A strict content-free
receipt scorer binds the tool binary, exact Repository/commit, policy, transcript and cache
identity; it always denies graph import.

Two isolated `gopls v0.16.2` sessions passed. The empty-server-cache run reached readiness in 4.876
seconds, peaked at 1,705,696 KiB RSS and answered subsequent queries in at most 1 ms. The restarted
cached run reached readiness in 900 ms, peaked at 359,960 KiB and answered in at most 12 ms.
Sequential and two-request concurrent answers in both runs matched the exact GH-J3C five-question
transcript byte-for-byte. Cache keys change with commit, tool or policy identity.

This qualifies a Go exact-definition navigation candidate, not a graph source. A later GH-J4 may
implement a disabled access-checked service with a distinct partial authority and bounded
persistent-session lifecycle. References, implementations, precise calls, dynamic dispatch,
impact, private/production execution, models and Think remain closed. Evidence is in
`docs/reports/github-gnark-persistent-gopls-qualification-20260916.md`.

## 41. GH-J4 disabled Go exact-definition service core

GH-J4 is locally complete on 2026-09-16 as a provider-free, uncomposed service core. It introduces
strict one-based-line/zero-based-UTF-16-code-unit query and location contracts plus the distinct
`language_server_exact_definition` result authority. The result contains only an exact generation,
Repository/commit and point location; it cannot contain source text and does not create or persist
a graph edge.

The service accepts only the exact public `alpenlabs/gnark` commit and `gopls v0.16.2` matrix proven
by GH-J3D. Its session identity binds the analyzer key to the full code-index generation, including
tenant, source instance and installation generation. It verifies the Repository allowlist and
installation authority before admission, again after waiting for one of two request slots, after a
timeout restart, and immediately before returning a result. One timeout permits one supervised
restart and one retry; changed cache identity, revoked/narrowed access, ambiguous output and
unqualified generations fail closed.

No language-server process adapter, binary, workspace manager, database, schema, migration,
application composition, configuration flag or background role is added. Therefore the core is
unreachable from deployed behavior. GH-J4 proves only deterministic service semantics around an
injected fake session. A later operational boundary must implement an OS-sandboxed exact-session
adapter and repeat process, cleanup, access-change and resource tests before any private or deployed
use. Go references, implementations, calls and impact remain unavailable; Rust remains outside this
service; models and Think remain closed.

## 42. GH-J5 sandboxed Go language-server adapter

GH-J5 is locally complete on 2026-09-16 as a disabled exact-public-commit adapter. It verifies the
complete gnark workspace tree, `gopls` binary and Go 1.23.8 toolchain tree before launch; copies the
workspace into a caller-owned mode-0700 disposable session; and exposes only that copy, the pinned
toolchain, the pinned analyzer and `/usr` read-only inside Bubblewrap. The sandbox unshares all
namespaces, has no network or host-root mount, drops capabilities, clears the environment and gives
the analyzer only disposable cache paths. The complete session directory is deleted on close and
after failed initialization.

The adapter implements bounded stdio JSON-RPC, LSP initialization, document opening, concurrent
response dispatch, exact workspace-only location normalization, graceful shutdown and supervised
restart. Messages are capped at 8 MiB, results at 32 locations, requests at 30 seconds and the
process tree at 2 GiB observed RSS. The service remains the authority boundary and admits at most
two definition requests. Restart revalidates the private snapshot, analyzer and toolchain before a
new process can answer.

The first real adapter attempt failed closed because `gopls v0.16.2` omits `positionEncoding`,
which means the LSP default UTF-16 code-unit coordinate system—not UTF-8. The uncomposed GH-J4
contract and tests were corrected, line bounds now count UTF-16 code units, and a new immutable
process-policy digest invalidates the earlier service cache identity. The historical GH-J3D receipt
is unchanged because its frozen questions used ASCII positions and it authorized no runtime.

The accepted exact public run answered all five frozen gnark questions in sequential, concurrent
and restarted modes with the same content-free transcript digest. It started in 3.641 seconds,
completed the slowest first-pass query in 1.182 seconds, completed the five-request concurrent batch
in 16 ms, restarted and revalidated in 3.640 seconds, and peaked at 228,404 KiB process-tree RSS.
This is local exact-matrix proof only. There is no deployed caller, GitHub access, durable cache,
graph import, model retrieval or Think use. Production still requires an immutable artifact mount or
equivalent TOCTOU-safe custody, hard cgroup CPU/memory/PID enforcement, lifecycle telemetry and a
per-Repository admission contract rather than the current single exact public tree.

## 43. GH-J6 local per-Repository snapshot admission

GH-J6-local is complete on 2026-09-16 as a disabled, provider-free contract and adapter boundary.
The Go service is no longer hardcoded to one Repository or commit. Instead, a trusted caller must
inject a strict `GoDefinitionSnapshotAdmissionV1` whose immutable snapshot identity binds the full
code-index generation, numeric Repository ID, canonical owner/name, exact commit, workspace-tree
policy and digest, custody-receipt digest, analyzer policy and UTF-16 coordinate semantics. The
domain-separated snapshot ID and session cache key change when any content or authority-generation
input changes.

Snapshot content identity and live permission are deliberately separate. `active` admission can be
revoked without rewriting the content identity, while the existing `CodeIndexAuthorityV1` still
controls tenant, source instance, installation generation and Repository allowlisting. The service
re-reads both boundaries before work, after concurrency admission, after restart and before
disclosure; revocation, replacement, Repository/commit mismatch and cache mismatch fail closed.
The process adapter accepts only the exact admitted snapshot, verifies its workspace digest before
copying, re-verifies the private copy and binds restart to the same snapshot/cache identity.

The analyzer remains limited to the existing pinned Go matrix: `gopls v0.16.2`, Go 1.23.8,
Bubblewrap isolation, two in-flight requests, the existing complete Python/Rust/Go Level-1
generation profile and point-only `language_server_exact_definition` authority. The old
gnark-specific process-policy fixture remains historical GH-J5 evidence; obsolete hardcoded
Repository/workspace constants are removed, and the active generic analyzer and workspace-tree
policies are new immutable fixtures. A networkless replay against the same exact public gnark
snapshot again answered 5/5 frozen questions and left no session files.

This boundary adds no admission persistence or writer, artifact acquisition, GitHub request,
database/schema/migration, deployed composition, durable semantic edge, model retrieval or Think
use. A later production boundary must establish a governed writer from verified custody, immutable
artifact delivery, hard cgroup CPU/memory/PID controls, telemetry and bounded multi-workspace
lifecycle before private or deployed use. A snapshot contract supplied by ordinary application
input is not trusted admission.

## 44. GH-J7 local custody-to-admission materialization

GH-J7-local is complete on 2026-09-16 as a disabled provider-free issuer. A strict content-free
`GoRepositoryCustodyReceiptV1` binds the qualified generation, Repository ID/name/commit,
workspace-tree policy and digest, and SHA-256 of the upstream custody receipt. The issuer requires
the exact upstream receipt bytes, re-derives every bound digest, and rejects identity substitution,
unqualified generations, links, unsafe paths and non-private artifact stores. Current tenant,
source-instance, installation-generation and Repository authority is required before work and
rechecked during copying, immediately before publication and before admission is returned.

For an accepted receipt, the issuer copies the workspace into a caller-owned mode-0700 store under
the derived snapshot ID. It verifies the source before and after copying, verifies the copy, writes
canonical custody/snapshot metadata with exclusive creation, flushes bytes and permissions, changes
files to mode 0400 and directories to 0500, then publishes by atomic rename. Exact replay verifies
and reuses the artifact; any changed bytes, inventory, link or mode fails closed. A mid-copy source
change leaves neither a published artifact nor a temporary tree.

The immutable artifact contains only source bytes plus content-free canonical metadata. The active
admission is returned in memory and is deliberately not stored inside the immutable artifact:
revocation is mutable authorization state, not snapshot content. This local issuer proves integrity
and crash-visible publication shape, not production immutability. The same operating-system user
can change permissions, so production still requires an immutable mount/object version or
equivalent storage control plus a durable governed admission writer.

A networkless end-to-end replay materialized the already-qualified public gnark workspace, admitted
the resulting snapshot, launched the pinned sandboxed analyzer, answered all 5/5 frozen questions,
restarted successfully and left no session state. No GitHub request, private data, database,
migration, deployed role, graph edge, model or Think path was added.

## 45. GH-J8 local analyzer-session lifecycle

GH-J8-local is complete on 2026-09-16 as an uncomposed provider-free supervisor. It owns at most
one admitted Go workspace session. Requests for the same exact snapshot reuse one service and its
existing global two-query semaphore. A request for another snapshot evicts an idle session, while
an occupied session returns a typed fail-fast capacity error instead of starting an unbounded cold
analyzer or queue. An idle session is reaped after a fixed five-minute monotonic deadline.

Every lease requires current tenant/source/installation/Repository authority and exact active
snapshot admission before creation or reuse. The underlying service repeats those checks around
capacity, retry and disclosure. Revocation or admission replacement hides an in-flight answer and
marks the session for closure as soon as its active leases drain; explicit supervisor close does
the same and rejects new work. Cache-identity substitution closes the returned session and is never
retained.

The one-workspace policy is intentional for this local boundary: the qualified cold session had
previously approached 1.7 GiB RSS. This proves deterministic reuse, eviction, idle cleanup and
access-loss behavior without pretending that local process observation is a production resource
limit. A real replay reused one sandboxed session for all 5/5 frozen gnark questions and left zero
state entries after supervisor close.

This boundary adds no deployed worker or composition, admission persistence, scheduler/queue,
configuration, database/schema/migration, GitHub request, graph edge, model retrieval or Think
use. Production still requires hard cgroup CPU/memory/PID enforcement, lifecycle telemetry,
durable governed admission/revocation, immutable/versioned artifact delivery and a measured
multi-worker capacity policy.

## 46. GH-J9 local work-and-code Repository composition

GH-J9-local is complete on 2026-09-16 as a disabled application boundary over the existing GitHub
work importer and Level-1 code-index builder. One invocation accepts only normalized GitHub
Evidence snapshots for one Repository and one code-generation identity. Before either subsystem is
called, it requires the same tenant, source instance, connector installation, installation
generation and Repository ID across the GitHub authority, code authority, descriptor, normalized
claims and generation identity.

After the existing work importer has produced canonical Evidence, exact Repository/actor grounding
and ready routes, the existing code service builds the structural graph. A content-free mode-0600
composition receipt binds both original receipt digests, the Evidence corpus and readiness counts,
the code generation/commit and graph digest, and structural coverage. It explicitly labels the
only combined authority as `repository_scope_only`.

Repository co-membership is not evidence that a pull request changed a file, that an issue caused a
commit, or that a review refers to the current default-branch version of a symbol. GH-J9 therefore
creates no work-to-code edge and exposes no code to Think. The current composition also trusts the
existing code-generation input and content-bound graph receipt; it does not independently prove
that a caller-supplied workspace came from the named Git commit. Exact generic workspace custody
and provider-supplied PR file/commit associations remain later gates.

The work import and code build are independently idempotent rather than one database transaction.
If either fails, no combined receipt is published; a retry safely replays the completed side. This
boundary adds no GitHub request, provider credential, migration, deployment/configuration change,
model call, Think route, inferred graph relationship or production claim.

## 47. GH-J10 local pull-request code-context inspection

GH-J10-local is complete on 2026-09-16 as a provider-free acquisition and contract boundary. One
bounded read-only inspection obtains the provider pull-request ID and revision time, exact base and
head Repository IDs/refs/40-character commit SHAs, optional merged commit SHA, authoritative changed-
file count and the paginated file manifest. Each file retains only its NFC-normalized repository-
relative current path, optional previous path for a rename, provider status, blob SHA and balanced
addition/deletion/change counts. The normalized contract is sorted and canonically serialized, while
the inspection result separately retains the exact raw response bytes and SHA-256 digests for a later
custody writer.

The target Repository must be allowlisted and the base Repository must equal that target. A fork head
may be recorded as provider fact, but `head_is_target_repository=false` makes clear that it grants no
authority to acquire or index the fork. Installation authority is re-read before the pull request,
before every file page and before disclosure. Identity drift, duplicate/unsafe paths, malformed SHAs,
unbalanced counts, early pagination, configured bounds and the provider's documented 3,000-file limit
all fail closed. URLs, patches and other volatile response fields do not enter canonical context
bytes, so their changes do not rewrite a stable work-to-code fact.

This boundary deliberately does not seal raw responses into durable custody, add a graph or Evidence
edge, query code, compose a deployed runtime, contact GitHub, add dependencies, change schemas, call a
model or expose anything to Think. A later boundary must persist and replay the raw inspection under
the exact installation generation, then admit only proven PR-to-commit/file relationships into an
access-checked retrieval view. A changed path is not yet a symbol relationship, and a fork head must
receive its own explicit source authority before any of its code can be indexed.

## 48. GH-J11 local PR custody and exact file-link query

GH-J11-local is complete on 2026-09-16 as a provider-free custody/replay and query boundary. The
GH-J10 pull detail and changed-file pages now use the existing single-host custody primitive:
authority is bound before bytes, and raw objects, receipts and checkpoints become durable in that
order before one sealed manifest is published. Interrupted multi-page capture resumes from the
verified durable prefix. Exact replay reconstructs the normalized context solely from sealed bytes;
raw tamper, authority/generation substitution, wrong PR identity, changed prefixes and a second
relationship under the same provider revision all fail closed. The content-free custody receipt is
deterministically reconstructed from that manifest and relationship rather than maintained as a
second mutable truth.

An uncomposed application query can now join the custody-backed relationship to one exact GH-J9
composition receipt. It requires current aligned acquisition, trusted GitHub and code-index
authorities plus a principal allowed by the Repository access label, and re-reads current GitHub and
code authority before disclosure. A code generation at the PR base commit returns paths that existed
on the base side: added/copied destinations are omitted and renames use `previous_path`. A generation
at an authorized same-Repository head returns current paths and omits removed files. A fork head,
unmatched commit, revoked/narrowed authority or denied principal fails closed.

The result authorizes only `github_pr_changed_file_exact` locators at an exact Repository commit. It
does not assert that a path was selected or parsed into a code node, and creates no durable graph edge,
symbol/review/call relationship, Evidence, model context or Think route. The current custody is a
local mode-hardened trial store, not production immutable storage. A later boundary may join these
locators to exact code-generation file inventory and expose bounded retrieval, but only after proving
the file exists in that generation and preserving the same access checks.

## 49. GH-J12 local exact-generation PR code retrieval

GH-J12-local is complete on 2026-09-17 as a disabled read-only join over GH-J11 and the existing
code-index store. The application query first obtains commit-side-correct custody-backed paths, then
requires the current code head to match the GH-J9 generation ID, Repository ID and commit SHA. Every
requested path must have exactly one inventory row. A missing path is an integrity failure rather
than an empty search result.

Excluded inventory files remain visible as excluded metadata with their reason and no chunks.
Selected files may return deterministic chunks ordered by path and source span. Retrieval is capped
at 100 files, ten chunks per file, 100 chunks total and 20,000 characters per chunk. Per-file total
availability is counted independently from returned rows, so both per-file and global truncation are
explicit even when the global cap prevents a later file from returning any chunk.

Current GitHub installation/Repository authority, code authority and principal compartment access
are checked before the code-store read and again before disclosure. Generation, Repository, commit
or path substitution and authority drift fail closed. No migration is required because the join
reads existing immutable generation inventory and chunks. This boundary adds no provider call,
ingestion write, graph edge, symbol/review/call inference, model input, Think route, runtime
composition, deployment setting or production claim.

## 50. GH-J13 local revocable pull-code admission

GH-J13-local is complete on 2026-09-17 as a disabled provider-free governance boundary over GH-J12.
One deterministic admission identity binds tenant/source/installation generation, Repository and
pull identities, the custody relationship/capture digests, the complete GH-J9 composition receipt
digest, exact code generation and commit, and `github_pr_file_generation_exact` authority. Changing
either source custody or code composition therefore creates a different admission rather than
silently inheriting approval.

The local decision store contains no source text, credentials, access compartments or model data.
It requires caller-owned mode-0700 storage and canonical mode-0600 records, publishes updates with
file locking, atomic replacement and file/directory fsync, and fences updates with an expected
decision generation. Reopening the store preserves active or revoked state. Malformed, noncanonical,
public-mode, substituted or stale-generation records fail closed.

The admitted query requires the same exact active decision before and after GH-J12 performs its own
custody replay, current GitHub/code authority checks, principal access check and exact-generation
file read. Revocation, replacement or identity substitution during work prevents disclosure.

This is a single-host local qualification store, not rollback-resistant audit history or a
multi-host production authorization service. It remains absent from application composition and
adds no migration, provider call, ingestion write, graph edge, code-analysis claim, model input,
Think route, deployment setting or production activation. A production boundary must replace the
mutable file with transactional governed admission/revocation and immutable audit evidence.

## 51. GH-J14 local disabled application composition

GH-J14-local is complete on 2026-09-17 as the first application-facing composition of the admitted
pull-code path. Its strict configuration is disabled by default and contains no credential or
provider endpoint. Enabled local mode requires explicit absolute paths for GH-J11 custody, the
GH-J13 admission store and the canonical GH-J9 composition receipt, along with exact Repository and
pull identities and bounded chunk limits.

Startup verifies that custody and admission directories are caller-owned mode 0700, the composition
receipt is a caller-owned canonical mode-0600 regular file, the sealed custody replay matches the
configured Repository/pull under acquisition authority, and the exact admission decision exists.
Missing, public-mode, malformed, noncanonical or symlink-resolved artifacts fail closed. Startup and
health do not call current GitHub authority, the code index, a provider, or any credential source.

Health returns only enabled state, disabled/admitted/revoked/unavailable status, admission activity,
decision generation and the fixed retrieval-authority label. It exposes no paths, digests, commit,
Repository, pull, access compartments, source text or credentials. Revocation and malformed state
are visible without code disclosure. Query execution still traverses GH-J13 and GH-J12, including
admission checks around custody replay, current GitHub/code authority, principal access and the
exact-generation bounded read.

The service is not added to the deployed composition root, CLI, HTTP, worker or release settings.
It creates no listener, provider call, migration, canonical write, graph edge, model input or Think
route and makes no production readiness claim.

## 52. GH-J15 local artifact-only operator preflight

GH-J15-local is complete on 2026-09-17 as a content-free operator check for the disabled GH-J14
composition. The command accepts only an absolute, caller-owned mode-0600 canonical runtime
configuration and an equally private canonical acquisition-authority snapshot. It then exercises
the complete local startup validation from sealed PR custody through the exact composition and
admission decision while injecting unavailable current-authority and code readers. A successful
preflight therefore cannot contact GitHub, resolve credentials, read code, or query a model.

Output is exactly the bounded GH-J14 health contract. Normal inspection reports disabled,
admitted or revoked state; `--require-admitted` additionally returns a nonzero status unless the
validated decision is active. Invalid configuration, authority, custody, composition or admission
state fails with one constant error and emits no path, identity, digest, commit, Repository, secret
reference or source content. The command creates no artifacts and has no activation option.

This remains a provider-free local diagnostic rather than deployed readiness. It does not verify
current GitHub authorization, code-index availability, authenticated caller identity, production
custody, rollback resistance, multi-host consistency or query execution. Those checks remain in
the runtime query path or in later production boundaries; the preflight is not wired into a
listener, worker, release configuration, model context or Think route.

## 53. GH-J16 transactional append-only admission history

GH-J16-local is complete on 2026-09-17 as the first transactional persistence primitive for the
exact pull-code admission decision. A new `connector_runtime` migration stores canonical decision
bytes and their SHA-256 digest under tenant, admission ID and monotonically increasing decision
generation. Rows are append-only: a database trigger rejects application-level update and delete.
The PostgreSQL repository serializes decisions by exact tenant/admission identity with a
transaction-scoped advisory lock, enforces optimistic expected-generation fencing and treats a
same-state retry at the current generation as idempotent.

Every read validates the complete ordered history rather than trusting only the newest row. It
recomputes each digest, parses the strict closed decision contract, checks canonical bytes and all
redundant tenant/admission/generation/active fields, requires one unchanged exact identity and
rejects sequence gaps. Missing, substituted, malformed, stale or discontinuous state therefore
fails closed. Real disposable PostgreSQL tests cover concurrent revocation, tenant separation,
mutation rejection, substitution and generation gaps.

This boundary deliberately does not replace the GH-J13 local file store or alter GH-J14/GH-J15
composition. The database repository is an uncomposed core until the next gate defines an
authenticated decision writer and explicit database-backed configuration without leaving two
accidental runtime paths. It adds no GitHub call, credential, provider/current-authority read,
code disclosure, model context, Think route, listener, worker or production activation. Database
administrative privilege can still disable triggers or rewrite storage; release-qualified roles,
backup/recovery and an external immutable audit sink remain production gates.

## 54. GH-J17 fail-closed code-index database inventory and recovery

GH-J17-local is complete on 2026-09-17 as the release-policy reconciliation for the ten code-index
tables introduced before GH-J16. Every table is now part of the exact database object inventory,
but no application role receives code-table access while the code-index runtime remains disabled
and uncomposed. The backup role retains read-only coverage through its existing all-inventory rule;
the migrator remains the owner. Evidence coordination, assimilation and reconciliation are proven
unable to read code chunks.

This boundary also removes an accidental schema-wide Retrieval grant from assimilation and
reconciliation. Those roles retain their prior read-only behavior only on the three existing
embedding tables through exact table overrides. This makes future Retrieval migrations fail closed
instead of silently inheriting access. A dedicated code-index writer/reader role is intentionally
deferred until a workload is actually composed and its exact operations can be qualified.

Disposable PostgreSQL role tests now pass the exact inventory, non-owner attributes, allowed and
denied access, unexpected-object/function detection and migration-history checks. Backup/restore
qualification uncovered and repaired two independent coverage holes: reviewed PostgreSQL trigger
TOC entries are now accepted, and the existing `ingestion` schema is included in the exact backup
schema set. Fresh restore, role reapplication and state/schema receipts pass. This changes no
GitHub/provider behavior, source data, code-index runtime, model context, Think route, Helm wiring
or production activation.

## 55. GH-J18 governed admission command and authority provenance

GH-J18-local is complete on 2026-09-17 as an uncomposed trusted-authority writer for the GH-J16
history. A deterministic command binds the exact admission ID, actor principal, full canonical
authority-snapshot digest and generation, expected decision generation, admit/revoke action and one
bounded reason. The authority snapshot binds tenant, source instance, installation and generation,
Repository allowlist and action permissions. Free-form reasons are deliberately excluded.

The governed store checks current active authority before beginning the database operation and then
requires the identical snapshot again after acquiring the exact tenant/admission transaction lock.
It validates every canonical decision and governance record in the contiguous history before
appending. Exact replay of the current command is idempotent; a superseded command, command
substitution, stale generation, a second same-state command, revocation before admission,
authority narrowing/change and any legacy ungoverned row fail closed. The forward migration
preserves old rows as historical evidence by
allowing all governance fields to be null together, while the governed reader refuses to treat
such a history as governed.

This contract identifies a principal asserted by a trusted authority reader; it does not
authenticate a network caller or create that authority service. It remains absent from GH-J14,
GH-J15, Helm and all deployed roles. The existing local file store and ungoverned GH-J16 repository
are unchanged. A later boundary must authenticate the writer, select this as the single composed
backend, define its least-privilege role, qualify external immutable audit and replace trial custody
before private or production use. No GitHub request, code disclosure, model context or Think route
is added here.

## 56. GH-J19 disabled governed-PostgreSQL composition

GH-J19-local is complete on 2026-09-17 as the first application composition that selects GH-J18
governed history. Its strict configuration defaults disabled and names exactly one backend,
`postgres_governed_v1`. Enabled local startup requires the existing private custody and canonical
composition artifacts plus an injected connection factory; no DSN, password or secret reference is
placed in the contract. Disabled composition opens none of those dependencies.

The decision service accepts a trusted `PrincipalContext` assertion from an outer boundary and
requires its tenant and principal to match the current GH-J18 authority before writing. GH-J18 then
retains its own exact command, authority, generation and under-lock revalidation. This match is not
caller authentication and does not claim a network identity boundary. The query composition adapts
the governed record to the existing admission-decision reader; all GH-J13 custody, current GitHub
and code authority, principal-access and before/after decision checks remain load-bearing.

There is no fallback to the local file store. Legacy ungoverned database history blocks startup,
and a governed revocation becomes visible to health and prevents code-reader use immediately.
Disposable roles prove that the query side needs only `SELECT` and the decision side needs only
`SELECT, INSERT` on the admission table plus schema usage; neither can read code tables, the reader
cannot insert, and the writer cannot update. These proof roles are not added to release policy:
doing so without a deployed workload and credential lifecycle would create latent production
authority. GH-J14/GH-J15 remain unchanged local compatibility paths.

This boundary adds no listener, route, Helm workload, release role, credential mechanism, provider
call, custody replacement, code-index role, model context or Think activation. Those remain later
gates with caller authentication, external immutable audit and production custody.

## 57. GH-J20 provider-free OIDC decision identity

GH-J20-local is complete on 2026-09-17 as the smallest authenticated outer boundary for GH-J19
decision writes. A strict disabled-by-default configuration fixes one HTTPS issuer, one audience
and a one-to-one allowlist from the issuer's verified `org_id` to an internal tenant. It contains no
client secret, token, discovery URL or provider-specific SDK setting. A caller's internal principal
ID is a domain-separated digest of the verified issuer and `sub`; email, display name, requested
tenant and other mutable claims never become authority.

The provider-free verifier accepts only bounded RS256 compact JWTs with an exact safe header,
selects one unique injected RSA signing key by `kid`, verifies signature/issuer/audience and
requires bounded `iat`/`exp` plus bounded `nbf` when present against an injected trusted clock.
Duplicate JSON members, algorithm confusion, embedded key URLs, stale/future/overlong tokens,
unknown keys, malformed key sets and unmapped organizations fail closed with one content-free
error. Benign extra provider claims do not affect identity. The authenticated wrapper then
supplies only the resulting `PrincipalContext` to GH-J19, which still requires exact
tenant/principal equality with current GH-J18 authority before the under-lock governed write.

This is provider-free verification, not a live identity-provider or network-edge qualification.
It adds no discovery/JWKS HTTP client, cache, session, listener, route, service-account flow, Auth0
or Clerk selection, release role, Helm workload, secret, GitHub call, code disclosure, model use or
Think activation. Before deployment, the selected identity provider and exact organization/audience
claims, key discovery/rotation/failure behavior, external ingress/session boundary, credential and
role lifecycle, immutable audit, production custody and security review remain required.

## 58. GH-J21 provider-free discovery and signing-key lifecycle

GH-J21-local is complete on 2026-09-17 as the provider-neutral discovery/JWKS core immediately
outside GH-J20 verification. Its strict configuration defaults disabled, contains no secret and
fixes one HTTPS issuer, bounded timeout, cache lifetime and unknown-key refresh interval. An
injected transport receives only the exact discovery or JWKS URL plus response/time bounds; this
boundary deliberately supplies no production network adapter.

Discovery requires HTTP 200, exact final URL, JSON content type, bounded duplicate-free JSON and an
exact issuer match. The discovered JWKS URI must be HTTPS, credential/query/fragment-free and on
the issuer's exact origin. The normalizer accepts only bounded RSA signing keys explicitly marked
`sig`/`RS256`, ignores certificate decoration and unrelated encryption/key types, and rejects an
empty usable set, malformed eligible key or duplicate key ID.

One process-local lock prevents refresh stampedes. A fresh cache serves only the requested current
key. A missing `kid` may force one immediate refresh for legitimate rotation, after which one
global interval suppresses attacker-selected key-fetch amplification. Expired keys are never
served during outage; fetch failures have the same bounded retry delay. Clock rollback discards the
cache before refresh. The untrusted token `kid` routes key selection only: GH-J20 still reparses and
cryptographically verifies the complete token before constructing a principal, and composition
requires the key reader's declared issuer to equal the verifier issuer exactly.

This boundary adds no DNS/TLS client, redirect implementation, proxy behavior, discovery persistence,
cross-origin key allowlist, provider selection, real request, listener/session, workload, secret,
release role, GitHub access, code disclosure, model use or Think activation. A later provider-free
HTTPS-adapter boundary must prove TLS, DNS/proxy/redirect and body-read behavior before live IdP
qualification; live issuer/audience/organization/subject and rotation/outage facts remain external
gates.

## 59. GH-J22 local credential-free OIDC HTTPS transport

GH-J22-local is complete on 2026-09-17 as the concrete provider-free network adapter for GH-J21.
One strict configuration defaults disabled and contains no issuer, credential, proxy, certificate
bypass or redirect option. The adapter performs only bounded GET requests for the exact HTTPS URLs
that GH-J21 supplies. It sends a fixed JSON accept header, identity content encoding and a
content-free user agent; it never sends authorization, cookies or source credentials.

The default TLS context uses the operating-system trust store, certificate and hostname
verification, and a TLS 1.2 minimum. Tests may inject a private trust context, but the adapter
rejects it unless certificate and hostname verification are active and its declared minimum is at
least TLS 1.2. Ambient HTTP proxy variables are ignored, redirects are rejected, timeout and body
bounds are mandatory, declared oversized lengths fail before body reads, and unknown-length bodies
are read only through the configured bound plus one byte. Every request failure crosses the
boundary as one content-free error with no retained cause.

A local disposable TLS server proves trusted-certificate success, untrusted-certificate and
hostname-mismatch rejection, no-proxy behavior, no redirect follow, exact request headers, socket
timeout and both declared and streamed body limits. That server also exercises the real transport
through GH-J21 discovery and JWKS normalization. The test CA and signing keys are generated in a
temporary directory and are not runtime configuration or production trust.

The adapter uses the system resolver only for the exact trusted configured issuer/JWKS origin; it
does not claim address pinning, private-address denial or DNS-rebinding resistance. A live provider
and deployment must qualify the selected issuer plus network egress/DNS policy. This boundary adds
no IdP selection, real request, listener, session, service account, ingress, release role, workload,
credential, GitHub access, code disclosure, model use or Think activation. The transport is not
wired into a deployed composition and remains disabled by default.

## 60. GH-J23 local authenticated decision request boundary

GH-J23-local is complete on 2026-09-17 as a pure, disabled HTTP request handler around the existing
GH-J20 authenticated decision service. It owns no socket, server, route registration, TLS
termination or deployment configuration. Its one exact path accepts only POST with one bounded
Bearer authorization header, exact JSON content type, optional matching decimal content length and
no transfer/content encoding. Header count/bytes and request body are bounded before parsing;
duplicate headers, duplicate JSON members, unknown fields and non-versioned nested identity or
command contracts fail before the decision service is called.

The request carries the existing exact admission identity and deterministic GH-J18 command. It
cannot supply a tenant mapping, principal, authority snapshot or signing key. The bearer assertion
passes unchanged into GH-J20, and only verified issuer/subject/organization identity can reach
GH-J19/GH-J18 authority validation and the append-only PostgreSQL decision. Success returns 204
with no decision, tenant, Repository or token content. Authentication, authorization, conflict and
availability failures map to fixed content-free responses with no exception cause or detail.
Every response is non-cacheable and carries restrictive content/security headers.

Provider-free tests prove parsing and failure behavior without a listener. One disposable
PostgreSQL test sends a synthetic signed bearer request through the handler, GH-J20 verification,
current GH-J18 authority checks and the governed append, then reads the active decision back. The
boundary is absent when disabled and is not added to the application composition root.

This boundary does not choose an identity provider, issue tokens, create browser sessions, define
service-account grants, terminate TLS, rate-limit network clients, open a listener, add ingress,
release roles, secrets or workload credentials, or activate code retrieval. Those properties must
be defined together with the actual provider and deployed edge; local request parsing is not a
production endpoint claim.

## 61. GH-J24 local multi-company issuer federation

GH-J24-local is complete on 2026-09-17 as the disabled provider-neutral routing layer required by
Fyralis's multi-company product shape. One strict federation configuration contains up to 1,000
exact enabled GH-J20 issuer configurations. Each retains its own HTTPS issuer, audience and
organization-to-internal-tenant allowlist. Issuers must be unique; the bound decision-service set
must match the configured set exactly, with no default or fallback service. One tenant may be
deliberately reachable through more than one distinct issuer, while identity remains derived from
the exact verified issuer plus subject.

The router parses a bounded duplicate-free JWT only far enough to read `iss`. That value is
explicitly untrusted and may select only a preconstructed in-memory service for an exact allowlisted
issuer. It cannot create configuration, initiate discovery, choose a tenant, change an audience or
construct a provider URL. The selected GH-J20 service must still obtain its configured keys and
verify the complete signature, issuer, audience, time, subject and organization before current
GH-J18 authority can be evaluated. A token declaring issuer A but signed by issuer B therefore
reaches A's verifier and fails; it is never retried against B.

The existing GH-J23 handler accepts this federated service without a tenant/provider request
header. Provider-free tests prove independent tenant routing, cross-issuer key-substitution
rejection, duplicate/malformed/unregistered issuer rejection, disabled behavior and exact service
inventory. No network or database change is needed for the router itself.

GH-J20 currently requires the verified claim name `org_id`. Supporting different upstream company
identity systems therefore requires either a later selected federation broker that issues the
Fyralis claim contract or separately qualified provider profiles that establish an immutable
organization identifier. Email domain, display name and arbitrary configurable claim names must
not silently become tenant authority. This boundary does not select such a broker/provider, add
login/PKCE/session behavior, persist tenant configuration, fetch keys, open a listener, add a
workload or activate retrieval.

## 62. BYOC correction and current GitHub completion boundary

On 2026-09-17 the project/change owner clarified that the production product is BYOC: one company
deploys and administers its own Fyralis data plane, customer data remains inside that environment,
and Fyralis may receive only an explicitly content-free monitoring contract. Sections 50 through
61 remain historical implementation records, but GH-J13–J16 and GH-J18–J24 are retired from the
working tree. GH-J17's exact database inventory, narrowed Retrieval grants and recovery corrections
remain because the code-index tables remain. The retired secondary admission and multi-company
OIDC architecture assumed a shared control plane that is not part of the current product and did
not advance GitHub ingestion, graph quality or Think.

The current executable baseline is GH-J12. The next boundary must close one actual-company test
path rather than add production preparation:

```text
approved GitHub App installation and Repository allowlist
  -> bounded live capture and deterministic normalization
  -> canonical Evidence import and exact Repository/actor grounding
  -> exact-commit Level-1 code generation
  -> PR changed-file alignment and bounded graph/code retrieval
  -> explicit Think preflight and a separately authorized bounded Think run
  -> one content-free receipt that reports every completed and skipped stage
```

The boundary must use the existing current-source, Repository-authority and principal-access checks,
must not invent a second authorization subsystem, and must keep raw provider data and code out of
receipts. It must prove restart/idempotency, pagination and exact repository/commit identity with
sanitized/provider-free tests before a company-data run. Graph-assisted Think means retrieved code
context is explicitly cited and bounded; it does not make code chunks canonical Evidence or allow
the code graph to mutate State directly.

Production S3/Kafka delivery, webhook exposure, generalized IdP integration, customer-IAM binding,
fleet telemetry, production admission/audit persistence and deployment hardening remain later BYOC
work. None may pre-empt completion and measurement of this GitHub company-test path.

## 63. GH-K1 company-test composition implementation record

GH-K1 adds the missing operator boundary between the bounded live qualification and the previously
proved repository composition/Think components. A protected qualification bundle reconstructs one
exact trusted Repository authority, validates every normalized payload and command assertion, and
rejects missing, changed or extra artifacts. The code side accepts only an external clean Git
checkout whose root and HEAD equal the complete default-branch commit reported by GitHub; modified
and untracked files fail before database work.

The `compose` command runs the existing guarded GitHub importer and multi-language Level-1 graph
builder under that one authority and emits the existing content-free work and composition receipts.
Separate `think-preflight`, zero-egress `think-scripted` and explicitly acknowledged
`think-live-codex` commands reuse the existing State-only Think path. No command automatically calls
a model, and the live command retains both data-egress and exact physical-call-ceiling gates. Both
execution commands reload the protected qualification, verify the access-bound V3 preflight against
current GitHub authority and run with the frozen Repository compartments. A disposable
pgvector/PostgreSQL 16 proof passes the complete compose/preflight/scripted path and a zero-external-
call live-controller V3 proof.

The external clean checkout is temporary company-test custody, owned by the test operator. It is
removed from the supported architecture when production immutable/versioned code snapshot custody
can prove exact commit parity and repeat the graph deterministically. GH-K1 adds no GitHub write,
webhook, S3/Kafka, identity platform, deployment activation, new dependency, code-to-Evidence
conversion or automatic graph-to-Think context. The remaining GH-K2 boundary is measured,
provenance-preserving graph context for Think and improved Rust/Go cross-file quality where the
company test demonstrates value.

## 64. GH-K2 contextual code retrieval implementation record

GH-K2 completes the controlled one-Repository GitHub model path without making code canonical
Evidence. GitHub preflight now selects the existing State-only v51/v34 in-session-search protocol.
The same private loopback MCP session exposes `search_code` only when a trusted code executor has
been injected; all other callers retain only their existing Memory Search behavior. The model may
make at most two code searches per provider session, provide one to four bounded questions per
search, and supply no authority or query controls.

The app coordinator intersects current GitHub installation authority, current code-index authority,
registered Repository composition receipts and the Think principal's compartments. It narrows the
reader before searching and rechecks both authorities after retrieval. Lexical candidates and exact
symbols are hydrated into actual source chunks; one hop of exact structural graph neighbors may add
related chunks. Every returned excerpt is bound to one registered Repository ID, exact commit,
graph generation, path, line range and content digest. A stale or unregistered generation, an
inaccessible Repository or a mid-query authority change fails closed. Several registered
compositions are supported by the coordinator, while the current operator command deliberately
registers the one Repository proven by GH-K1.

Code comments and source are explicitly untrusted model input. The provider prompt states that
code can guide interpretation but cannot independently justify State mutation; existing operation
admission still requires issued Evidence handles. The source-text-free journal separates excerpt
provenance from semantic-run/tool-call linkage and joins them by the exact result digest. It records
neither source text nor model search questions.

Provider-free tests exercise the actual MCP request, strict argument rejection, current access,
multi-Repository narrowing, exact snapshot mismatch, authority recheck, symbol and graph hydration,
Rust/Go cited-path cases, prompt guardrails and the complete PostgreSQL compose/preflight/scripted
path. No external model call was made, so measured live Evidence-only versus Evidence-plus-code
quality remains an explicit company-data/model-egress gate. Precise Rust/Go calls, complete
cross-file semantics, fork heads, multi-Repository operator composition and production transport
remain unclaimed.

## 65. GH-K3 first live code-context comparison result

The first sanitized A/B ran on 2026-09-17 with identical five-record GitHub batches, exact synthetic
code commit, Level-1 graph and `gpt-5.6-sol` medium settings in separate databases. The control
omitted `search_code`; the candidate registered the GH-K2 coordinator. Six externally billed calls
were the hard and actual total across diagnostics and replay.

The candidate made zero code-tool calls and received zero excerpts. Both lanes proposed materially
similar State and both persisted zero entries because all proposals lacked a governed GitHub signal
type. The run therefore provides no code-quality uplift result. It also found and corrected loss of
the excluded protocol/provider-attempt fields during compact State repair. The exact observations
and limitations are recorded in
`docs/reports/github-think-code-context-ablation-20260917.md`.

GH-K3 does not authorize inferred GitHub signal semantics. A later model-layer decision must define
epistemic ceilings for GitHub record classes before another A/B. That rerun must freeze genuinely
code-dependent cases and require actual code-tool receipts; ordinary wording variance without tool
use is not graph value.

## 66. GH-K4 GitHub signal-semantics implementation record

The project/change owner approved the missing semantic policy after GH-K3. Human-authored issue and
pull-request content, issue comments, submitted-review text and inline review comments are governed
at the `attributed_report` ceiling. GitHub's own issue/PR open-or-closed lifecycle and a submitted
review's disposition at its named commit may be `governing_fact`, but only for that exact
source-local fact. Neither class establishes code correctness, merge, deployment or broader Project
status. Code remains noncanonical context and cannot independently justify State.

The implementation does not give a mixed issue or review one broad authority label. It preserves
the existing authored record and emits a second authorless provider-fact projection for issue/PR
lifecycle or submitted-review disposition. The trusted adapter derives one of eight exact catalog
types from the validated relationship and source-item shape after rejecting source-supplied
`native_signal_type`. Five sanitized provider objects therefore yield eight deterministic Evidence
candidates. No schema, migration, dependency, production transport or Think activation is added.

The contract intentionally changes canonical bytes for newly adapted authored Evidence because the
trusted signal type is part of its attributes. This contract is explicitly `github-work-v2`; there
is no dual-read compatibility path: pre-GH-K4
local trial databases are disposable and must be rebuilt, while historical receipts remain
unchanged evidence. A subsequent GH-K5 comparison must use fresh isolated databases, equal inputs
and budgets, a genuinely code-dependent case, and actual code-tool receipts before claiming graph
value.

## 67. GH-K5 measured code-context execution

GH-K5 bumps the GitHub company lane to State-only prompt v52 and keeps protocol v34. Optional mode
now tells the model to use code Search when material GitHub Evidence leaves an implementation claim
unresolved. A separate mutually exclusive evaluation switch, `--require-code-context`, makes an
A/B candidate fail closed if it finalizes without calling `search_code`; default operation remains
optional.

Two optional sanitized pairs completed but still made zero code calls. The retained required-context
candidate made one search, received seven exact-commit excerpts spanning `src/retry.py` and
`src/checkpoint.py`, completed in one provider call and persisted six Evidence-grounded entries.
The equal Evidence-only control completed in one call and persisted two attributed entries. The
candidate preserved the code-as-context boundary: it recorded provider facts and reports but left
the implementation assessment unresolved rather than using code as canonical operation basis.

This is a positive end-to-end operational proof and preliminary quality signal, not a general graph
uplift result. Natural optional tool uptake remains unproved, as do repetition, company data,
multi-Repository selection, precise call/impact semantics and production operation. Exact results
and receipt digests are in
`docs/reports/github-think-code-context-ablation-20260917-v2.md`.

## 68. GH-K6 provider-free multi-Repository company composition

GH-K6 removes the remaining one-Repository operator restriction without changing source authority
or retrieval semantics. The company command accepts paired qualification and clean-checkout inputs
from one exact installation generation. It verifies each pair before sorting by Repository ID,
merges only identical installation/source authority, imports all work once, builds one exact Level-1
generation per Repository and emits one content-free aggregate composition receipt.

Think preflight and scripted/live execution reconstruct the same merged current authority. The
existing code-context coordinator accepts the aggregate receipt, intersects current GitHub access,
code authority and principal compartments, and searches only readable exact snapshots. It does not
infer cross-Repository edges, choose unqualified branches or make code canonical Evidence.

Provider-free tests prove out-of-order paired inputs, deterministic canonical ordering, duplicate
and authority rejection, two exact graph generations, aggregate retrieval and the complete two-
Repository PostgreSQL import/grounding/preflight/scripted-Think path. No GitHub request, model call,
schema/migration, production transport or activation is added. Live company data, natural tool
selection and precise Rust/Go cross-file/call semantics remain separate gates.

## 69. GH-K7 real V1 rehearsal and bounded retrieval correction

The owner-authorized private V1 Repository completed fresh corrected-history qualification,
canonical import, exact grounding, default-commit graph composition, Think preflight and one
provider-free scripted batch. The exact result and receipt identities are recorded in
`docs/reports/github-v1-live-rehearsal-20260917.md`; no model call or GitHub write occurred.

The live graph exposed an observed retrieval defect: candidate ordering could spend the entire
30,000-character budget on large weak matches for an earlier question. GH-K7 keeps the same total
authority and budget while limiting each excerpt to 6,000 characters, allocating candidates across
questions in round-robin order, issuing only three bounded lexical queries per question, including
normalized path terms in ranking, and preferring source/scripts over tests/benchmarks. Exact access,
Repository, commit and generation validation is unchanged.

The correction is justified by the retained before/after proof, not hypothetical scale. It adds no
schema, migration, dependency, embedding activation, code-as-Evidence route or model authorization.
The qualified snapshot has one Tree-sitter-incomplete Python file and remains honestly partial.

## 70. GH-K8 bounded private V1 live Think result

The owner authorized one required-code-context live batch over the four qualified private V1
Evidence items and exact commit, with a ceiling of five physical calls. A fresh isolated database
recomposed the identical corpus because the provider-free rehearsal had correctly published every
route in its own database. The live batch completed with one external model call, one code-search
call, one State effect and no retry or failure. All four State entries remained supported by the
authorized Evidence; code remained noncanonical context.

The code tool returned five exact-commit excerpts under the 30,000-character ceiling, but three
overlapped in one semantic-loop file and the returned paths did not directly cover both pull
requests' reported implementation areas. GH-K8 therefore closes the one-batch operational gate,
not the quality-uplift gate. The exact receipts, State audit and limitations are recorded in
`docs/reports/github-v1-live-think-20260917.md`.

Provider-free and live Think must use separate freshly composed disposable databases: scripted
Think is real zero-egress assimilation and publishes its routes. Further model spend is not
justified until provider-free retrieval improves Evidence-specific path relevance and overlapping
chunk diversity. PR-head context, natural optional tool selection, repeated quality measurement,
precise Rust/Go cross-file/call semantics and every production gate remain open.

## 71. GH-K9 provider-free Evidence-specific relevance correction

The first private live batch exposed three overlapping excerpts from one file. Tests now reject an
excerpt when its line range intersects an already-selected excerpt from the same Repository,
generation and path; disjoint spans remain eligible. Query planning preserves the first meaningful
implementation subject, one longest companion and their first pair while ignoring GitHub/Fyralis
scope words already fixed by trusted authority. The three-query ceiling is unchanged.

An exact-commit provider-free replay now selects `src/fyralis/objects/resolution.py` first for the
entity-resolution report. The MCP-search report still cannot reach its implementation: the open
PR's `codex_search_mcp.py` is absent from the default commit, and the present `codex_cli.py` is the
known zero-chunk Tree-sitter miss. The full result is recorded in
`docs/reports/github-v1-provider-free-relevance-20260917.md`.

GH-K9 improves bounded diversity and one measured path case but does not close the quality gate.
The next boundary is exact PR-head graph context, using trusted PR Evidence to select a separately
identified head snapshot without representing unmerged code as default-branch truth. Parser
coverage remains separate. No model rerun is justified yet.

## 72. GH-K10 provider-free PR-overlay selection core

The owner approved full default-branch graphs plus incremental overlays for open PR changed files,
not continuous indexing of every branch. GH-K10 freezes the identity seam before persistence: a
new inactive V2 request pairs each code question with issued Evidence handles, and a pure trusted
selector resolves those handles to one exact default snapshot or one exact unmerged PR-head
overlay.

The selector binds overlay tenant/source/installation, Repository, PR, custody digests, exact base
commit/generation, exact head commit/generation and sorted changed paths. It rechecks current
Repository/code authority and principal access. Unknown handles, cross-Repository questions,
several PRs in one question, stale bases, authority substitution and unsafe paths fail closed.

V1 `search_code` remains active and unchanged; V2 is not exposed to a model. No schema, graph build,
provider call, model call or State behavior changes. Exact contracts and limits are recorded in
`docs/reports/github-pr-overlay-selection-20260917.md`. The next gate is multi-snapshot overlay
persistence and effective graph retrieval, followed by separate V2 MCP activation only after the
provider-free data path passes.

## 73. GH-K11 provider-free effective PR-overlay search core

Before introducing a second persistence role, GH-K11 proves the exact logical view required by the
approved overlay design. Default selections query one exact default snapshot. PR selections query
the exact base with every changed path excluded and the exact head with results restricted to the
changed-path manifest. Head results precede unchanged base results under one bounded question
limit. A deleted path is absent from both sides of the effective result; an updated path can appear
only from the head.

The request's issued Evidence handles must match the trusted GH-K10 selection. Every reader result
is strictly revalidated against Repository, commit, generation and path-side constraints. This
core is inactive and provider-free. It does not alter the existing sole-current-head schema,
because using its normal promotion path for an unmerged PR would incorrectly retire default truth.

The next boundary may add a distinct durable overlay role, changed-file graph construction and
explicit-snapshot PostgreSQL reads now that their query semantics are executable. Exact-symbol and
structural effective merging, V2 MCP activation, live qualification and model use remain later
gates.

## 74. GH-K12A durable ready-generation role

The existing generation table already contains a non-queryable `ready` state. GH-K12A gives it one
strict use: an exact `pull_request_head_overlay` identity persists a changed-file graph as `ready`
without promotion, while a `default` identity retains the existing `current` promotion behavior.
Generation IDs remain domain-separated because branch role is part of canonical identity.

Default GitHub composition rejects overlay identities and ready receipts. Ordinary retrieval still
joins the sole visible Repository head and therefore cannot see an overlay. The next boundary must
durably bind a ready generation to its PR/base/Evidence/changed-path authority and add explicit-
snapshot reads before GH-K11 can use PostgreSQL. No V2 MCP or model path is activated here.

## 75. GH-K12B1 append-only overlay registration schema

The retrieval schema now retains exact PR authority bindings separately from Repository heads. One
row binds installation, Repository/PR, base/head generations and commits, Evidence handles,
changed paths and custody digests. Both graph generations are protected by foreign keys; only one
registration per PR may be active, while retired rows remain durable evidence. Writer and reader
logic remain the next provider-free boundary.

## 76. GH-K12B2/B3 registration lifecycle and explicit lexical reads

The inactive registry now serializes exact registration/replay and retires active authority on PR
closure, access narrowing, source disable or installation change. The explicit PostgreSQL reader
serves only the visible current default or an active ready head whose exact retained base remains
current. It enforces GH-K11 path-side semantics, holds shared authority-row locks during reads and
rechecks injected authority afterward.

Provider-free PostgreSQL proof now completes lexical `base - changed + head` retrieval without
making unmerged code default truth. Exact-symbol/structural merging and V2 MCP activation remain
separate gates; no model or provider path is activated by this section.

## 77. GH-K13A effective exact-symbol hydration

Exact symbol matching now executes separately against the authorized base and registered head, with
the same changed-path exclusions/inclusions as lexical search. Matching symbols are hydrated to
overlapping chunks inside their own exact generation before results are merged head-first. This
prevents a replaced file's old symbol from leaking while retaining unchanged base symbols.

Structural-neighbor traversal remains the next provider-free gate. No V2 MCP, model or provider
composition is activated.

## 78. GH-K13B effective structural-neighbor hydration

The inactive effective-view reader now expands one hop of exact chunk-to-chunk structural edges
from a previously selected source chunk. The seed determines its trusted side: a changed path uses
only the registered head generation, while an unchanged path uses only the still-current base and
excludes every changed path. The PostgreSQL read holds the same governing authority lock used by
lexical and symbol reads, proves the seed exists on that side, filters related chunks by the same
path constraints and hydrates only same-generation node IDs.

The effective coordinator independently rejects forged seeds, foreign-generation edges, edges that
do not touch the seed, unrelated hydration results and path-side substitutions. Provider-free and
disposable PostgreSQL proofs cover head neighbors, unchanged-base neighbors, stale-base denial and
forged node denial. This completes the inactive lexical, exact-symbol and one-hop structural
effective-view core. V2 MCP composition, model visibility, live PR qualification and production
activation remain separate gates.

## 79. GH-K14 provider-free V2 MCP composition

The private loopback MCP now supports a mutually exclusive `search_code_v2` mode. Its model-visible
input contains one to four questions, each scoped by opaque Evidence handle tokens already issued
in the frozen Think turn. A turn-local trusted resolver maps those handles to canonical Evidence
IDs; unknown or invented handles fail before Repository or snapshot selection. Canonical IDs are
not returned to the model or written into content-free use receipts.

The V2 context assembler reuses the trusted selector and effective reader to combine bounded
lexical, exact-symbol and one-hop structural candidates. It interleaves needs under the existing
excerpt/character ceilings, removes overlapping spans, labels every need as default or explicitly
unmerged PR context and reselects after retrieval so authority or overlay changes fail closed. V1
`search_code` remains available only when a legacy V1 executor is injected; V1 and V2 cannot be
presented in the same model session or multiply the code-call budget.

This is provider-free transport and context-composition proof. No model call, Think execution,
GitHub request, production activation, schema, migration or dependency change occurred. Live
provider-schema acceptance, natural tool use and measured quality remain separate explicit gates.

## 80. GH-K15 provider-free company-trial V2 composition

The GitHub company-trial code-enabled arm now injects a per-turn `search_code_v2` executor instead
of the default-only V1 coordinator. Trusted local composition reads the imported Evidence-to-
Repository commitments, active durable PR-overlay registrations and exact default composition
receipts. For each frozen semantic turn it deterministically recomputes opaque handles from the
turn's tenant and Retrieval snapshot, intersects them with handles actually visible in that turn,
and exposes only that turn-local GitHub subset to the V2 resolver. Other-source Evidence may remain
visible without gaining GitHub code authority; an unknown or invented handle still fails closed.

The effective search now converts a natural-language question into at most three lexical queries
and six exact-symbol candidates before applying the existing per-need result, excerpt and character
budgets. This corrects a disposable-PostgreSQL failure where passing the whole question literally
returned no real graph hit. Default and unmerged PR reads retain exact generation/path authority,
active overlays are replayed only from the durable registry, and provider V1/V2 modes remain
mutually exclusive.

This boundary changes no schema, migration, dependency, source acquisition, canonical Evidence,
Think semantics or deployment state. It makes the existing explicit company-trial command use the
provider-free-qualified V2 composition; it does not run a model, activate Think, contact GitHub or
claim live provider-schema/quality compatibility. The V1 implementation remains only as historical
compatibility code pending the separately authorized live V2 gate and cleanup under
TODO-20260917-088.

## 81. GH-K16 bounded live V2 provider gate

The project/change owner authorized one required-code-context live batch over the same four private
Repository Evidence items and exact commit used by the V1 comparison, with a ceiling of five
physical model calls. The V2 provider contract was accepted by the live model: one batch completed
after one semantic repair, using two physical model calls and one `search_code_v2` call per attempt.
All routes published and one admitted State effect retained only Evidence-supported lifecycle facts
and attributed author reports. No code excerpt became Evidence or an independent verification claim.

This proves bounded live provider-schema and required-tool behavior, not quality uplift or
production operation. Review found that the retained V2 use journal has run/call identity, counts
and request/result digests but lacks V1's source-free per-excerpt Repository/commit/generation/path/
line/digest provenance. V1 retirement remains blocked until that audit parity is restored and
proved. The exact receipt inventory and claim boundary are recorded in
`docs/reports/github-v2-live-think-20260918.md`.

## 82. GH-K17 source-free V2 provenance parity

The private MCP now emits one atomic `github-code-context-use-v3` record for each successful
`search_code_v2` call. It binds semantic run, provider attempt and tool-call ordinal to the existing
request/result digests and to every returned excerpt's Repository, exact commit, graph generation,
path, line range and content digest. It deliberately excludes questions, Evidence handles, source
text, relationships and credentials.

The MCP validates the typed V2 result again at the journal boundary, including canonical Repository
identity, digests, excerpt content-to-digest agreement and aggregate character accounting. Invalid
provenance fails the tool call before a success receipt is appended. V1 behavior and historical V2
receipts remain unchanged. Provider-free component and disposable-PostgreSQL tests pass; no model or
GitHub call occurred. Final V1 code removal remains the next isolated cleanup boundary.

## 83. GH-K18 retire inactive V1 code search

After GH-K15 removed the last active V1 caller, GH-K16 passed bounded live V2 provider behavior and
GH-K17 restored source-free provenance parity, the inactive V1 alternate path is deleted. The MCP
no longer registers `search_code`; provider and semantic APIs no longer accept or export V1
executors; and the default-only V1 coordinator and receipt producer are gone.

The V2 path still uses the existing versioned excerpt and relationship data contracts, so those
shared contracts remain. Historical V1 receipts, reports, fixtures and decisions also remain as
evidence and are not rewritten. A source-level architecture regression prevents reintroduction of
the removed constructor parameters, semantic export, coordinator, tool registration or receipt
producer. No active behavior, persistence schema, dependency or external gate changes.

## 84. GH-K19 exact-overlay use-receipt provenance

Before an exact-PR A/B, the protected tool-use journal must prove which selected snapshot served
each need. V3 already retained exact source-free excerpt provenance but omitted default-versus-
unmerged-overlay selection. New successful `search_code_v2` calls therefore write
`github-code-context-use-v4` records containing each need's ordinal, snapshot kind, pull number,
unmerged state and bounded availability accounting.

The MCP boundary validates contiguous need ordinals, coherent default/overlay fields, unavailable
states and exact excerpt counts by matched need before recording success. Questions, Evidence
handles and source text remain excluded. Historical V3 receipts remain evidence and are not
rewritten. The model-facing V2 result, retrieval, prompt, persistence schema, dependencies and
external gates do not change. This makes a future exact-PR comparison auditable; it does not itself
measure model quality or authorize a model call.

## 85. GH-K20 provider-free paired exact-PR comparison gate

The evaluation-only gate now prepares a strict plan from one frozen GitHub Think preflight and one
exact PR overlay artifact. It binds tenant/corpus/preflight, Repository/pull/head commit/head graph,
model/reasoning and equal one-batch physical-call budgets before either live arm is considered.

Post-run verification requires the control and candidate to complete the same frozen batch cleanly.
The control journal must be empty. Every candidate V4 use must belong to its semantic run, select
the planned unmerged pull request, return at least one excerpt and contain only the planned exact
Repository/head commit/generation. Duplicate tool-call identities and budget excess fail closed.

The immutable eligibility receipt records operational counts and explicitly sets both
`quality_uplift_claimed=false` and `authorizes_model_calls=false`. No provider, Think, State or
GitHub operation occurs in this boundary. Actual execution remains blocked on a provider-free
operator route that builds/registers the exact overlay, then exact external read authority and a
separate model-egress/call-ceiling approval.

## 86. GH-K21 provider-free exact PR-overlay composition

The provider-free operator boundary now consumes an already sealed PR custody receipt, its exact
acquisition authority, the current single-Repository default composition and separate clean base
and head checkouts. It replays custody, requires a same-Repository head, proves the PR base is the
still-current default generation, and derives the head generation by changing only commit and
branch role in the qualified base policy.

Only nonremoved head paths are staged into the ready generation. The overlay changed-path manifest
is the union of provider current paths and renamed previous paths, so deleted files and old rename
locations are excluded from the base side without being invented in the head graph. The PR's
Evidence ID is resolved from the canonical current `READY_FOR_THINK` authored PR item and checked
against its source-primary Repository commitment; the matching current provider-lifecycle Evidence
must still say `open`. Neither identity nor lifecycle is accepted from an operator flag.

Authority, Evidence identity and both checkouts are rechecked after graph construction. Registration
occurs only for an exact ready generation under the still-current authority, and the immutable
content-free receipt records zero model calls and zero Think runs. Exact retries are idempotent.
Build interruption may leave an unregistered ready generation as historical data; it cannot become
default truth or readable overlay authority.

This closes provider-free composition from pre-existing sealed custody. It does not acquire PR data
from GitHub, create checkouts, authorize provider reads, run the paired model comparison or activate
production. A live capture/operator wrapper remains the next external-read gate.

## 87. GH-K22 bounded live PR-custody qualification

The owner-authorized one-Repository read boundary now has a dedicated live wrapper for one exact
pull request. It mints a selected-Repository installation token through the existing GitHub App,
records rate-limit snapshots, acquires the pull relationship and complete changed-file list, and
seals the raw provider responses under the exact installation authority. The wrapper accepts no
provider token, Repository name, branch or commit from an operator.

Success requires an acknowledged live read, a private App key, an open pull request, a same-
Repository head, distinct base/head commits and at least one changed file. The immutable
content-free qualification receipt binds the authority, provider update time, exact commits,
changed-file count, relationship/capture digests and artifact hashes. Raw provider bytes remain
only in the private custody directory. Replaying custody and its receipt must reproduce the same
typed relationship before the artifact is used by GH-K21.

The authorized private `Fyralisinc/fyralisv1` qualification sealed PR #2 with 50 changed files,
base `74d2d40db00f629326640aaadce367b2cf0038fa` and head
`b0e6dda1b0af554fa57dbae76af2f21406047c77`. This proves bounded acquisition and deterministic
custody for that exact observation only. It does not create checkouts, write Evidence or a
database, compose/register an overlay, contact a model, run Think, write to GitHub or establish
production compatibility. Exact checkouts and current-base canonical composition remain separate
inputs to GH-K21; the paired comparison still requires explicit model-egress and call-ceiling
approval.

## 88. GH-K23 exact live PR-overlay composition

A disposable PR based directly on the current default commit now proves the full pre-model overlay
path. Generation-2 authority corrects the installation's trusted organization ID from an earlier
misconfiguration using GitHub's selected-Repository owner metadata; all generation-1 artifacts are
retained but cannot mix with the new capture. The refreshed default qualification normalized the
open PR's authored and provider-lifecycle records, imported both as ready canonical Evidence and
built the exact default-commit graph before overlay composition.

Live composition exposed that GitHub's Issues and Pull Requests APIs assign different provider IDs
to the same pull request. Canonical authored/lifecycle Evidence originates from the Issues API,
whereas exact base/head custody originates from the Pull Requests API. The resolver therefore no
longer invents an Evidence source-item key from the pull-endpoint ID. It selects current ready
Evidence under exact tenant and source authority by the trusted Repository-and-PR source locator,
then still requires exactly one authored record and one current open lifecycle record with the
expected number and source-primary Repository commitment. Duplicate or missing typed records fail
closed. The pull-endpoint ID remains preserved in custody and the overlay receipt as provider
provenance.

PR #3 composed from default commit `a20340c4d6bced681b869a20950f3a5fc494cd6f` to head
`d434db476b335140dd72b40d32423acdb2cb3067`. Both changed Python paths were parsed into a ready
registered head generation with zero failed files, seven symbols, 32 structural edges and nine
chunks. The receipt records zero model calls and zero Think runs. This completes exact live capture,
canonical-Evidence binding, changed-file graph construction and overlay registration; it does not
authorize the paired model comparison, semantic quality judgment, production transport or
activation. The default graph parsed 615 of 616 selected files; the existing
`src/fyralis/providers/codex_cli.py` parse failure remains an explicit completeness limitation and
prevents a whole-default-graph completeness claim, but it does not intersect either PR #3 path.

## 89. GH-K24 digest-pinnable overlay export and frozen preflight

The operator composition boundary now exports the exact registered `GitHubPullCodeOverlayV1` to a
separate private immutable file in addition to its content-free composition receipt. Export reads
back the active overlay under the same current code authority and requires exactly one matching
Repository, pull number and head generation. A missing or ambiguous registration fails rather than
creating a comparison artifact. Exact replay is byte-idempotent and the file is mode `0600`.

This closes the artifact mismatch between GH-K21 composition and the GH-K20 comparison planner,
which requires the overlay's issued Evidence identity to prove that the frozen batch can authorize
that PR. The private overlay is not a public receipt and must remain protected because it contains
canonical Evidence IDs.

For PR #3, the exported overlay digest is
`e2189f262e2cf86c082362045bb3ecc300224ee5c7e83eca5f6ad7aeda6b2bad`. A V3 Think preflight was
frozen over all six ready Evidence items as one batch with 7,440 mandatory-context characters and a
five-physical-call per-arm ceiling. Preflight and export made zero model calls and consumed no
route. Preparing or executing the paired comparison remains blocked on explicit approval of model,
reasoning effort, external content egress and the aggregate physical-call ceiling.

## 90. GH-K25 authorized exact-PR pair — executed, not eligible

The owner authorized one control and one required-code candidate over the frozen PR #3 batch using
`gpt-5.6-sol` at medium reasoning, with five physical calls per arm and ten total. Both arms
completed cleanly in one call, consuming two calls total. The control used no code tool. The
candidate made one in-session `search_code_v2` call whose trusted selector chose the unmerged PR #3
overlay and returned both changed head files.

The strict eligibility verifier rejected the pair because that same effective-view result also
included five unchanged files from the default generation. Runtime overlay semantics intentionally
search default-minus-changed plus head-changed code, whereas the GH-K20 comparison contract required
every candidate excerpt to use the planned head commit/generation. The failed verification produced
no success receipt. Do not weaken or reinterpret that frozen gate after seeing the result.

Read-only semantic adjudication is informative but not a passed comparison. The candidate correctly
derived the fixture's three-attempt default, two-second exponential base, ten-second cap and
exhaustion after the third failure; the control conservatively said those details required source
inspection. The candidate nevertheless retrieved 30,000 characters including unrelated default
files and omitted some open-lifecycle/operator details retained by the control. Therefore the run
shows useful target-code grounding alongside a material retrieval-precision and State-focus cost,
not overall quality uplift.

Before another run, choose and prove one coherent contract: constrain PR-specific retrieval to
changed-head paths for this assay, or version the comparison gate to authorize and verify the full
effective view by binding both exact base and head generations plus changed-path partition. That
decision and implementation are provider-free; any new model pair requires fresh explicit
authorization.

## 91. GH-K26 staged PR effective-view retrieval

The provider-free correction keeps the approved default-plus-overlay architecture but changes how
one PR-scoped need spends its retrieval budget. The complete bounded lexical or exact-symbol query
plan runs against exact changed-head paths first. Any head match completes that retrieval route;
unchanged base files are not merged into the result. Only a complete head miss triggers the exact
base-minus-changed fallback. Default-branch retrieval and snapshot authority are unchanged.

This policy addresses the observed GH-K25 defect without pretending the base is absent. It gives
the changed implementation priority for PR questions while retaining access to an unchanged helper
or dependency when no changed file matches. Structural expansion remains generation-local and
inherits its seed's head or base side, so the correction creates no unproved cross-generation edge.

Unit and disposable PostgreSQL tests cover head priority, base fallback, deletion, replacement,
exact symbols, structural confinement and authority substitution. A read-only replay against the
retained PR #3 database reduced the same implementation question from seven excerpts and the full
30,000-character budget across two generations to one 1,312-character excerpt from the exact head
implementation file. It contacted neither GitHub nor a model and wrote no Evidence or State.

GH-K26 does not retroactively make GH-K25 eligible and does not claim semantic uplift. A new paired
run would require a newly frozen plan plus explicit model-egress and physical-call authorization.
The default graph's unrelated parser failure and all production transport/activation gates remain
open.

## 92. GH-K27 post-correction exact-PR pair — executed, not eligible

The owner authorized a fresh pair using `gpt-5.6-sol` at medium reasoning with five physical calls
per arm and ten aggregate. Fresh control and candidate databases were cloned from the same
untouched six-Evidence composition. Each arm completed one clean batch in one physical call, so the
authorization consumed two calls total and is closed.

The strict verifier again failed safely and emitted no eligibility receipt. The candidate journal
contained four excerpts totaling 14,675 characters: both exact changed-head files plus two
default-generation files. GH-K26 staged lexical and exact-symbol routes separately. Lexical search
found changed code, while exact-symbol search independently missed the head and fell back to base;
the context assembler merged both route results. This is a composition defect, not authority or
snapshot substitution.

Read-only State review provides no quality-uplift evidence. The control produced three effects and
nine entries covering reported PR #1, PR #2 and PR #3 scope plus all three open lifecycles. The
candidate produced one effect and two entries covering only PR #1 and PR #2; it omitted PR #3 and
all lifecycle entries despite receiving PR #3 code. The failed pair is retained as evidence and
must not be rerun under the consumed authorization.

## 93. GH-K28 cross-route need-level head arbitration

The provider-free correction applies DEC-333 after lexical and exact-symbol outcomes converge. For
an unmerged PR need, any exact head-generation hit in either route removes base-generation fallback
from both routes before excerpts or structural seeds are assembled. Base context survives only
when neither route reaches the changed head.

A focused fake-reader regression reproduces lexical-head plus exact-base behavior. A disposable
PostgreSQL regression uses a real head lexical match and a real unchanged-base exact symbol and
proves the assembled context contains only the head snapshot. Existing base-only fallback,
deletion, replacement, structural, provenance and authority tests remain green.

GH-K28 makes no retroactive eligibility or quality claim for GH-K27. It changes no wire contract,
schema, migration, dependency, Evidence or State behavior and makes no model call. Another paired
run, if valuable, requires a new immutable plan and fresh explicit model-egress/call authority.

## 94. GH-K29 eligible exact-PR comparison

The owner authorized one post-GH-K28 pair using `gpt-5.6-sol` at medium reasoning with five
physical calls per arm and ten aggregate. Fresh identical disposable databases each began with the
same six pending Evidence routes, zero State effects and one active exact PR #3 overlay. Control and
candidate each completed one clean batch in one physical call, consuming two authorized calls total
with no retry or repair. The authorization is closed.

The frozen verifier passed for the first time. The control used no code call. The candidate made one
required `search_code_v2` call and received exactly two excerpts totaling 2,675 characters, both
from the planned PR #3 head commit and generation. No default-generation excerpt survived. The
immutable eligibility receipt has SHA-256
`24e9d3c7b058c52dfb9c5810d07ef117ff51f61c084d2f3f3ebe153620fcf566` and explicitly claims no
quality uplift and authorizes no model call.

Read-only adjudication shows a real targeted benefit and a material coverage tradeoff. The control
recorded PR #1 and PR #2 scope, every PR lifecycle and PR #3's reported qualification purpose, but
correctly did not invent exact retry behavior. The candidate recorded that PR #3 defaults to three
total attempts, waits 2 and 4 seconds before attempts two and three, and stops after the third
failure. Those facts match the exact changed implementation. It omitted PR #1, PR #2, PR #3
lifecycle and the do-not-merge/close-after-qualification context.

Therefore GH-K29 proves that exact code context can improve a selected implementation claim. It
does not prove overall Think-quality uplift for a mixed six-Evidence batch. Any change intended to
preserve broad batch coverage while investigating code is a model-layer semantic or scheduling
decision and remains owner-gated. Production activation and further model runs remain unauthorized.

## 95. GH-K30 provider-free trigger-Evidence coverage contract

The owner selected a wire-level coverage acknowledgement instead of splitting batches or changing
State semantics. The current inline State-only prompt/protocol advances from v52/v34 to v53/v35.
Every complete investigation, finalization and protocol-correction response receives the canonical
sorted frozen trigger handles in `required_evidence_coverage_handles` and must return that exact
list in `considered_evidence_handles` after reviewing the batch. Missing, duplicate, reordered or
invented entries fail closed through the existing bounded protocol-correction path.

This field proves only that the response claims to have considered every issued trigger. It neither
requires one State write per Evidence record nor changes materiality, admission, batching,
retrieval, routing or persistence. Semantic repair remains exempt because it is a partial response
whose accepted siblings are already frozen. The response schema restricts members and cardinality;
the trusted parser additionally enforces uniqueness and canonical order.

GH-K30 is provider-free. It adds no model call, source read, database change, migration, dependency,
production route or activation. Historical v52/v34 artifacts remain evidence. A later live
comparison may measure whether the contract improves whole-batch output, but only under fresh
explicit model-egress and call-budget authority.

## 96. CX-0 generic code-chunk contract and CocoIndex qualification

The project/change owner corrected the product boundary on 2026-09-18: Fyralis must support
companies with heterogeneous and presently unknown language portfolios, so the three-language
owned extractor cannot remain the generic product strategy. The replacement keeps Fyralis's exact
GitHub snapshot, immutable generation, atomic promotion, PR overlay, graph, access, retrieval and
Think boundaries. It evaluates Apache-2.0 CocoIndex Core only as the maintained language detection
and generic splitting primitive; it does not adopt the open-source developer CLI or commercially
licensed Code Plus service, and it does not delegate Fyralis generation publication to CocoIndex's
incremental engine.

CX-0 freezes `CodeBlobAnalysisV1` and `ExtractedCodeChunkV1` as source-independent, blob-scoped
outputs. The contract binds UTF-8 byte and Python-character spans, one-based line/column positions,
content and policy digests, deterministic source ordering, exact extractor identity and an explicit
`syntax_aware` or `separator_fallback` capability. It deliberately contains no tenant, Repository,
commit, access, Evidence, graph-generation or model authority; later composition supplies those
trusted facts. Source validation proves every stored span reconstructs exact Unicode text and the
analysis matches the complete source digest and byte size.

The immutable qualification corpus covers Python, Rust, Go, TypeScript, Java, Solidity, HCL and an
unknown-language fallback. CocoIndex `1.0.23` is exact-pinned in the development group only, with
anonymous usage tracking disabled before import. Deterministic replay, language detection, exact
positions, source reconstruction and required implementation fragments pass. This is dependency
and extraction-contract evidence, not a runtime adapter, storage migration, generic-path cutover,
large-repository result or production claim.

CX-1 may move the exact dependency from development qualification to a code-index optional runtime
extra only after adding the networkless production adapter and the same gates. The current owned
extractor remains the sole runtime path until CX-2 composition and parity pass. It is a temporary
comparison path owned by the GitHub extraction migration: after CX-3 scale/retrieval qualification,
the losing generic path must be deleted. Language-specific symbol enrichment may survive only when
its measured retrieval value and capability label are explicit; otherwise its code and direct
grammar dependency are removed. Historical receipts and reports remain evidence.

## 97. CX-1 networkless CocoIndex blob-analysis adapter

CX-1 adds one pure `fyralis.code_index` adapter over exact-pinned CocoIndex Core `1.0.23`. The
adapter accepts only a filename, Unicode source text and strict `CocoIndexChunkingPolicyV1`; it
returns the CX-0 `CodeBlobAnalysisV1`. It lazily imports CocoIndex, verifies the installed version,
forces anonymous usage tracking off before package initialization and performs no file, provider,
database or model I/O. The dependency is exposed through the `code-index` optional package extra
and remains repeated in the development group so the normal provider-free test environment
qualifies it.

The policy binds byte-based target size, minimum size and overlap into a domain-separated digest.
The adapter records exact Unicode character and UTF-8 byte spans and independently validates each
returned source position and the completed analysis. The syntax-aware capability label is tied to
the exact built-in Tree-sitter matrix of version `1.0.23`; detected languages without that
capability, such as Zig in this version, are explicitly labeled `separator_fallback`. Exact version
drift or a missing optional dependency fails closed.

The architecture checker now permits direct or constant dynamic `cocoindex` imports only from
`code_index/cocoindex_adapter.py`. The public package remains importable without initializing
CocoIndex because loading is lazy. Network-denial, telemetry, version-drift, missing-dependency,
policy, deterministic replay, Unicode, fallback and empty-source tests pass. CX-1 does not wire the
adapter into `CodeIndexServiceV1`, alter a generation identity, write storage, build a GitHub graph,
change retrieval/Think or activate a deployment. CX-2 must prove exact conversion and parity inside
the existing generation lifecycle before any active-path switch.

## 98. CX-2 exact-generation composition and retrieval parity

CX-2 adds an opt-in CocoIndex generation profile without changing the default application profile.
The generation identity must bind the exact CocoIndex `1.0.23` grammar-capability digest, generic
syntax-language selection policy, default chunking-policy digest and one profile marker. Any mixed
or partial identity fails the existing profile gate. The existing cache, staging transaction,
same-generation conflict detection, atomic promotion, installation authority, access reconciliation,
embedding, PR overlay and retrieval code remain shared and unchanged.

Only CocoIndex's 38 exact built-in Tree-sitter languages are selected by this profile. A filename
that CocoIndex detects but cannot parse with a built-in grammar is excluded as
`unsupported_syntax_language`; unknown extensions remain `unsupported_language`. This is deliberate:
`RecursiveSplitter` exposes deterministic chunks but not syntax-error diagnostics, so fallback
content cannot honestly satisfy the existing Tree-sitter-completeness gate. The lower-level CX-1
adapter still supports explicit separator fallback outside generation publication.

`CocoIndexStructuralAnalyzerV1` converts exact blob chunks into the existing generation-scoped
`CodeChunkV1` graph. Each file contains its chunks, and ordered chunks receive exact previous/next
edges. Python, Rust and Go retain the owned analyzers only as symbol/relationship enrichment; their
chunks are replaced by CocoIndex chunks and their exact relationships are deterministically remapped
to overlapping generic chunks where possible. This preserves exact-symbol search and useful Level-1
structure without inserting duplicate old/new chunks into lexical or vector retrieval. Other
languages receive chunks and file/sequential graph structure but do not claim symbols.

The additive build receipt fields `extraction_profile` and `syntax_diagnostics_available` prevent
the legacy `tree_sitter_complete` field from implying diagnostics CocoIndex does not expose.
Historical receipts default to `owned_tree_sitter_v1` with diagnostics available; the new profile
records `cocoindex_core_v1` and diagnostics unavailable. No database schema or migration is needed
because the receipt is already stored as versioned JSON.

Provider-free and disposable-PostgreSQL gates prove deterministic conversion, TypeScript and
Solidity coverage, Python symbol preservation, authority-bound generation publication, exact replay,
cross-commit blob-analysis reuse, lexical retrieval and exact-symbol retrieval. The broader relevant
GitHub generation/overlay/composition suite passes unchanged. CX-2 does not alter the app's selected
profile, deployed configuration, GitHub acquisition, PR policy, retrieval ranking, model input or
Think. CX-3 must qualify representative repository scale and retrieval quality before the active
profile changes or the owned generic chunk path is deleted.

## 99. CX-3 representative CocoIndex scale and retrieval qualification

CX-3 uses the retained `alpenlabs/alpen` source tree from the earlier exact public qualification;
it performs no new provider read. Before building the candidate profile, the qualification runner
recomputes the complete owned graph and requires byte-for-byte equality with the frozen baseline
receipt. It then builds the exact opt-in CocoIndex generation in freshly migrated disposable
PostgreSQL, repeats the identical build, checks stored graph references and executes six frozen
content-free lexical probes. Elapsed time and process peak RSS are bounded observations rather than
production SLOs.

The gate passed at exact commit `3ff81c5b69ee3d791e11c62dc272ed5989b81e6c`: 885/926 files were
selected across Rust, Python, TOML, YAML, Bash, Markdown and JSON, all 11,428 existing Rust/Python
symbols were retained, 5,555 chunks and 47,237 edges were published with zero dangling references,
and all six probes found their expected path. Build plus exact replay took 28.135896 seconds with a
763,883,520-byte process peak-RSS observation under the frozen 300-second/2-GB local bounds.

The first test also exposed and closed a cache-identity defect: CocoIndex chunks and topology edges
had used profile-specific ID domains that the shared generation rebinder could not reproduce.
Candidate nodes now use the existing canonical graph ID domains and exact inputs; same-generation
replay and the representative run are deterministic. The profile was never active, so no migration
or stored-production compatibility path is required.

CX-3 is representative local engineering evidence, not production qualification. The application
still selects the owned profile. A separate CX-4 boundary may switch the selected application
identity and rerun application/PR-overlay regressions. Only after that boundary passes may the losing
generic chunk path and unused direct grammar dependencies be deleted. Python/Rust/Go symbol
enrichment remains until a separate measured decision says otherwise. Provider access, customer
data, embeddings policy, model/Think behavior and production activation are unchanged.

## 100. CX-4 company-trial profile selection

CX-4 changes the existing explicit, disabled GitHub company-trial composition root to derive exact
default-branch generations with the qualified CocoIndex file-selection, grammar-capability and
chunk-policy digests. That identity already flows into single-Repository, multi-Repository and PR
overlay composition, so no second graph architecture or runtime branch is added. Deployed roles and
production configuration remain unchanged.

The composition receipt retains schema version V1 for historical compatibility and adds defaulted
`code_extraction_profile` and `code_syntax_diagnostics_available` fields to both single- and
multi-Repository code products. Historical receipts resolve to the owned profile with diagnostics
available. New receipts report `cocoindex_core_v1` and diagnostics unavailable. Composition checks
that the build receipt's profile agrees with the exact generation identity before publication, so a
stale or substituted owned-profile result cannot masquerade as the selected candidate.

Provider-free tests cover the selected identity, exact profile/receipt correlation, real disposable-
PostgreSQL composition, multi-Repository operation, PR overlays, access-filtered retrieval, Think
preflight and scripted zero-egress Think. The profile switch deliberately changes generation IDs.
Old company-trial receipts and overlays remain historical evidence; operators must build into a fresh
disposable database/output directory and reconstruct authorized overlays against the new base.

CX-4 does not delete the old extractor or direct grammar dependencies. CX-5 owns producer/consumer
search and cleanup of only the losing generic chunk path after this switched suite passes. It must
retain Python/Rust/Go symbol enrichment, historical receipt compatibility and all exact snapshot,
authority, overlay and retrieval behavior. Provider access, model calls, Think semantics, production
packaging and activation remain outside this boundary.

## 101. CX-5 post-selection cleanup audit and regression

The complete producer/consumer search rejects the earlier assumption that all owned code can be
deleted immediately after selection. Python/Rust/Go analyzers and grammar packages are active
dependencies of CocoIndex symbol/relationship enrichment. The Python service profile also hosts the
strict SCIP import lane; multi-language generation identities remain in Go semantic qualification;
and the old public qualifier reproduces the exact frozen baseline used by CX-3 source verification.

CX-5 therefore retires owned profiles only as generic application selection. An architecture
regression scans every `fyralis.app` module and the GitHub company-trial composition script and
rejects legacy selection/grammar/chunk-policy constant imports. Specialized code-index owners and
historical qualification remain explicit. No runtime source, dependency, schema, migration or
evidence artifact is deleted merely to satisfy a planned cleanup label.

Removal resumes only after the SCIP and Go semantic candidates are either migrated to the selected
CocoIndex generation or explicitly retired, and after source-provenance verification no longer
requires old-profile recomputation. Direct Tree-sitter grammar packages remain while selected
symbol enrichment imports them. This is the smallest one-active-generic-profile architecture and
does not authorize deployed activation, provider access or model use.

## 102. CX-6 retained-private-snapshot rehearsal and enrichment correction

CX-6 rehearses the selected profile against the previously authorized, retained exact checkout of
the private `Fyralisinc/fyralisv1` Repository. It performs no new provider read and no external
model call. A fresh migrated disposable PostgreSQL database must compose the six retained GitHub
Evidence items, build the exact default-commit graph, freeze the resulting Think batch and complete
one scripted no-change batch. The checkout must be clean at the authorized commit, receipts must
remain content-free and all production/deployed paths remain disabled.

The first completed build exposed a contract defect: generic CocoIndex chunks were published for a
CPython-valid file, but the optional owned Python symbol analyzer reported parse errors and caused
the aggregate receipt to label that searchable file failed. Under this profile, `parsed_files`
means that generic chunks were successfully extracted and published; the receipt separately states
that syntax diagnostics are unavailable. Python/Rust/Go symbol and relationship enrichment is
therefore non-gating. An enrichment parse failure may omit that file's exact symbols and enriched
relationships, but it must not discard or mislabel the generic chunks. The blob-analysis cache
policy changes so stale gating results cannot be reused.

Tests must prove the behavior at the adapter and real PostgreSQL service boundaries. The exact
private rehearsal must then report zero failed selected files, exercise access-checked lexical and
exact-symbol retrieval, and complete the scripted downstream handoff with zero external calls.
This gate proves local composition and retrieval on one retained private snapshot. It does not
qualify current provider acquisition, production scale/SLOs, optional enrichment completeness,
live-model quality, deployment or production activation.

## 103. CX-7 optional symbol-enrichment coverage

CX-7 makes the non-gating boundary from CX-6 observable. New CocoIndex build receipts report the
number of selected Python/Rust/Go files eligible for retained symbol enrichment, how many completed
that enrichment and how many failed it. Enrichment-error digests remain content-free and distinct
from generic extraction errors. Single- and multi-Repository composition receipts, PR-overlay
receipts and the local qualification receipt project the three counts so operators do not need
direct database access to assess graph depth.

The fields are additive and nullable: historical V1 receipts decode them as unknown rather than
claiming zero eligible files. New count sets must be wholly present, must partition eligible files
and cannot exceed selected files. Only the CocoIndex profile may emit them. The analysis-cache
policy changes because cached CX-6 analyses did not retain labeled enrichment diagnostics; existing
generation receipts remain historical evidence and a fresh database/generation build is required
for the new measurement.

This boundary does not make enrichment mandatory, change generic chunk selection, alter retrieval
ranking, add a migration or contact a provider/model. A failed enrichment file remains generically
searchable but lacks that analyzer's exact symbols and structural relationships. Production SLOs,
customer-scale coverage and decisions about broader symbol extraction remain separate gates.

## 104. CX-8 post-CocoIndex live Think qualification

The project/change owner authorized one paired post-CocoIndex PR #3 comparison using
`gpt-5.6-sol` at medium reasoning, external egress of the frozen six private V1 Evidence items and
bounded PR #3 code excerpts, with five physical calls per arm and ten aggregate. Both arms completed
the identical batch in one clean physical call, consuming two calls total. The control made no code
call. The candidate made one `search_code_v2` call with three needs and received 12 unique excerpts
totaling 17,058 characters.

The exact PR #3 need correctly selected both changed files from the unmerged head commit and
generation with no base fallback. Two other needs selected exact default-branch code and reached
their explicit ten-excerpt truncation bounds. This is operational evidence that the selected
CocoIndex graph and existing PR-overlay graph can serve one live multi-need Think turn.

The frozen exact-PR V1 verifier rejected the pair because its plan authorizes only the PR head while
the observed tool call also used default-branch snapshots. The verifier remains unchanged: its plan
does not bind a trusted default commit/generation, so accepting mixed excerpts after execution would
weaken the experiment. No eligibility receipt or CocoIndex-caused quality-uplift claim exists.

Read-only adjudication finds that the candidate's retry statement exactly matches the PR-head source
and tests. It also records detailed attributed PR #1 and PR #2 statements and produces six State
entries, improving broad topical output over the earlier one-entry candidate. It nevertheless omits
the three explicit open-PR lifecycle facts retained by the control. Trigger-handle acknowledgement
therefore worked as specified—review coverage, not one-State-entry-per-Evidence preservation.

No source, runtime, schema, migration, dependency, configuration or production route changes in
CX-8. The paired-run authority is closed; its eight unused ceiling calls do not carry forward. Any
future controlled mixed-snapshot comparison requires a new plan version that freezes every allowed
snapshot and preserves per-need excerpt provenance before execution, plus fresh explicit
model-egress authority.

## 105. CX-9 disabled exact-snapshot hybrid code retrieval

CX-9 is the provider-free prerequisite to company-data vector qualification. It extends the
existing embedding persistence core with semantic reads over one exact Evidence-selected default
generation or active PR head overlay. Default reads cannot claim overlay include paths; head reads
are restricted to registered changed paths; unchanged-base fallback excludes those paths. Current
tenant, source, installation generation, Repository, commit and generation authority is checked
before query embedding and rechecked under the selected-view lock before any source text returns.

When a caller explicitly injects the pinned embedding model and enables the route, the complete
natural-language question is searched semantically beside bounded lexical and exact-symbol lanes.
Exact-arithmetic reciprocal-rank fusion combines the three rankings deterministically, records every
route that found an excerpt and selects bounded structural seeds. Existing need-level PR arbitration
still removes all base fallback when any route finds the changed head. The disabled default preserves
the current lexical/exact-symbol/graph behavior byte-for-byte at the public contract boundary.

CX-9 adds no dependency, migration, model artifact, download, GitHub request, customer-data read,
model call, Evidence/State authority change, deployed wiring or production activation. The next
qualification must inject the already pinned local artifact, build embedding-enabled exact default
and PR generations, freeze representative customer questions and compare lexical versus hybrid
relevance, latency, memory and storage before any enablement claim.

## 106. CX-10 controlled company-trial hybrid composition

CX-10 completes the local operator path between the disabled CX-9 core and the existing GitHub
company-trial command. `compose`, `compose-pr-overlay` and code-enabled `think-live-codex` accept an
explicit absolute model-artifact root outside the Repository. Omitting it preserves the existing
lexical/exact-symbol behavior. Supplying it verifies the exact Jina V2 code ONNX artifact and pinned
runtime, binds its digest and 768 dimensions into every immutable generation identity, writes a
complete vector projection during graph publication and enables semantic rank fusion only when
serving that matching composition. The evidence-only control rejects the option.

Single-Repository, multi-Repository and PR-overlay receipts expose enabled, complete, newly embedded
and reused chunk counts. A vector-enabled composition is invalid unless every chunk is covered, and
live hybrid composition rejects any supplied default-branch product without complete vector
coverage. Active PR overlays must be rebuilt with the same pinned model and generation identity;
semantic reads fail closed on a missing or mismatched overlay generation rather than searching a
different snapshot.

Provider-free PostgreSQL tests prove exact-snapshot semantic fallback for a conceptual question with
no lexical overlap, unchanged lexical control behavior, multi-Repository incomplete-vector
rejection and receipt coverage. A separate disposable synthetic-Repository run loaded the real
digest-verified 162 MB ONNX artifact, embedded the exact generation locally and returned a semantic
route bound to its exact commit. That proof used zero external model calls and no company data.

The operator runbook now gives an explicit pinned download/verification procedure and requires the
same external model root at default composition, overlay composition and live query time. The
runtime itself still performs no download. CX-10 does not add a migration, dependency, provider
read, canonical Evidence/State change, Think call or deployed activation. Representative company-
corpus relevance, latency, memory, storage, rebuild/purge and governed artifact distribution remain
the next separate gate under TODO-20260916-082.

## 107. CX-11 frozen public hybrid qualification and resource-gate failure

CX-11 adds the reproducible provider-free qualification boundary required before any company-data
claim. A strict V1 fixture binds the retained public Alpen Rust and Go-fork Repository IDs and exact
commits, with four control and four semantic questions per Repository. The harness builds a fresh
vector-complete generation, proves embedding-free replay, exercises the actual trusted default-
snapshot selector and application fusion in lexical and hybrid modes, and rejects source returned
outside the exact Repository, commit or generation. Results are content-free and must be written
outside the Repository.

The first exact Alpen run crossed its frozen 1,800-second ceiling during local ONNX embedding and
was stopped before atomic publication. It had not contacted GitHub or an external model and used no
company data. No quality receipt exists and the Go lane was not started, so CX-11 is explicitly
non-green. The frozen questions, recall requirements and resource bounds remain unchanged.

A same-snapshot lexical rebuild reproduced 885 selected files and 5,555 chunks. Read-only analysis
showed the existing digest-ordered eight-item batches processed a 1.266 character-padding ratio,
where deterministic length-then-digest ordering would have produced 1.001 on the same inputs. That
measured bottleneck is the only authorized next optimization candidate; it must be implemented and
tested in a separate boundary before both public lanes are rerun. See
`docs/reports/github-hybrid-public-qualification-20260923.md`.

## 108. CX-12 rejected length-grouping and batch-size optimization

CX-12 implemented the sole optimization candidate isolated by CX-11, proved its ordering and cache
behavior in focused tests, and reran the exact Alpen lane under a real OS-enforced 1,800-second
timeout. Deterministic UTF-8-length grouping reduced padding and observed memory, but local ONNX
embedding still had not atomically published the generation when the timeout fired. No receipt was
created and the Go lane remained correctly blocked.

The candidate runtime change was removed after it failed the gate. A bounded same-snapshot assay
then compared batch sizes 1, 2, 4, 8, 16 and 32. On the present four-core Intel i5-10300H host,
batch one was fastest at 2.494 chunks/second; the existing batch eight reached 2.023 on the larger
sample, and larger batches were slower while using more memory. Even the best sampled rate projects
more than 1,800 seconds for Alpen's 5,555 chunks before replay and retrieval probes.

No further batching change is justified. Before another representative run, select one explicit
path: a faster qualified local model/execution provider, a revised initial-indexing SLO tied to
named reference hardware, or required accelerated BYOC capacity. This is a resource/deployment
decision, not permission to change frozen relevance questions or silently relax the existing gate.

## 109. CX-13 local 60-minute hybrid qualification

The project/change owner approved the recommended 60-minute ceiling solely for local quality
qualification on the named four-core host. The production SLO, model, runtime, batch behavior,
4 GB memory bound, exact snapshots and frozen relevance gates remained unchanged.

Alpen passed in 56.3 minutes with complete coverage, deterministic embedding-free replay and exact
snapshot provenance. Hybrid preserved 4/4 control recall and improved conceptual recall from 0/4
to 2/4, exactly meeting the minimum; control MRR fell from 0.875 to 0.667. Peak RSS was 2.12 GB and
database growth was 175.3 MB. This proves bounded semantic value but not universal rank uplift.

Gnark did not pass: after one infrastructure interruption with no published state, its clean restart
hit 60 minutes inside embedding at approximately 3.81 GB RSS. It published no generation or receipt,
so Go quality remains unmeasured. The combined two-Repository gate is non-green. Do not extend the
ceiling again on this host; select faster qualified execution/model capacity before another run.

## 110. CX-14 local background composition lifecycle

CX-14 adds an optional local operator lifecycle around the unchanged company-trial `compose`
command. A private external job directory holds one strict redacted request and atomic state. The
request names the database environment variable but never stores its value. Submission returns
after starting a detached worker; the worker lowers its CPU scheduling priority, starts the exact
compose process inside the detached job process group and enforces an operator-supplied wall-clock
deadline.
Status, cancellation and terminal retry use Linux PID plus process-start identity so a recycled PID
is never assumed to be the recorded worker or child.

This boundary does not add another indexer, queue, database schema, cloud worker or deployment. The
existing graph service still owns complete staging and atomic publication, so readers retain the
last current generation until a new graph and all requested vectors succeed. Failed, timed-out and
cancelled attempts produce no success state. Retry reuses the immutable request, increments the
attempt and reruns the idempotent existing composition.

Detachment and a positive nice increment improve operator responsiveness; they do not isolate RAM,
CPU or database capacity. CX-14 is therefore a local lifecycle aid, not a production scheduler or a
resource/SLO qualification. A deployed durable owner, explicit CPU/memory isolation, restart
reconciliation, metrics and the still-non-green Go/resource gate remain required before production
activation.

## 111. CX-15 resumable embedding checkpoints and progress

CX-15 changes only the derived embedding-cache write boundary. After each model batch passes the
existing vector count, dimension, finite-value and nonzero checks, the service commits those values
under the existing `(tenant, model digest, canonical input digest)` cache key. Generation rows,
graph-linked chunk vectors, receipts and default-head promotion remain absent until the unchanged
final graph transaction has complete vector coverage. Therefore an interrupted build leaves
reusable computation but no readable or current graph.

Retry reads the checkpoint rows through the existing tenant/model/input query and embeds only the
remaining inputs. Receipt semantics remain exact: `reused_chunk_embeddings` counts checkpointed
chunks present before that attempt, while `embedded_chunks` counts chunks completed by the attempt.
An optional callback reports total, initially reused and durably completed chunk counts only after
the relevant cache transaction commits.

The CX-14 local wrapper writes that callback to one private attempt-specific progress contract and
projects it through status. It contains only Repository/generation IDs, counts and update time—no
path, source text, query, credential or model input. Old attempts remain historical local telemetry
and cannot appear as current retry progress.

This improves restart cost, not model throughput, memory isolation or the non-green Go gate. The
cache remains derived, noncanonical and nonsearchable without a published authorized generation.
Production still requires retention/purge policy, deployed job ownership, isolated resources,
metrics and access-lifecycle qualification.

## 112. CX-16 local real-process cancellation and resume qualification

CX-16 executes the CX-14/CX-15 behavior through the actual detached company-trial command rather
than another in-process test double. The bounded canary uses a sanitized 96-file synthetic Git
Repository, the exact pinned networkless Jina model and a disposable PostgreSQL 16/pgvector 0.8.6
database. It contacts no provider, sends no model data externally and does not run Think.

The first attempt was cancelled after 88 of 96 chunks had been durably checkpointed. Direct
database inspection proved that all 88 cache rows survived while generation, chunk, graph-linked
embedding and Repository-head counts remained zero. Retrying the immutable job reused those 88
rows, embedded the remaining eight chunks and atomically published one complete generation with 96
linked embeddings. Private permission and secret scans also passed. The exact observations and
receipt digest are recorded in
`docs/reports/github-background-resume-canary-20260924.md`.

This closes only the provider-free, same-host process-cancellation/retry canary. It does not change
the CX-13 representative result, improve model throughput, isolate resources, prove host-crash
recovery or authorize deployment. The production gate still requires a durable deployed job owner,
hard CPU/RAM policy, restart reconciliation, cache retention/purge, access-revocation behavior,
operated metrics and complete representative qualification on selected hardware or a faster
qualified model.

## 113. CX-17 lexical-first and hybrid-later local readiness

CX-17 uses the existing immutable generation identities instead of adding readiness columns or
mutating one generation in place. The new provider-free progressive command first runs the exact
composition without an embedding model and writes its receipts to a dedicated lexical output. That
generation becomes current only after its complete files, chunks, symbols and edges commit. The
command then launches the unchanged CX-14/CX-15 detached job with the pinned model and a separate
hybrid output.

The lexical receipt explicitly reports embeddings disabled. It authorizes the existing lexical,
exact-symbol and structural-neighbor routes when retrieval is composed without a model. The hybrid
receipt exists only after every chunk has a vector and explicitly reports complete coverage. Think
does not infer capability state: the operator supplies the exact current receipt and supplies the
model only for a complete hybrid product.

Hybrid failure, timeout or cancellation leaves the lexical generation current. Durable vector cache
checkpoints remain resumable but unsearchable. Successful hybrid completion atomically promotes its
distinct generation and retires the lexical generation, after which the old lexical receipt is
deliberately stale and fails current-generation checks.

For a multi-Repository composition, each graph build ends in `ready`; the composition service locks
the sorted Repository set and promotes every head in one transaction only after all builds pass and
the replacement receipt is sealed. Failure cannot leave a partially upgraded aggregate whose
lexical receipt is stale but whose hybrid receipt does not yet exist. If final promotion fails, the
sealed hybrid receipt remains fail-closed because its generations are not current.

This boundary adds orchestration and proof only. It changes no schema, migration, Evidence, Object,
State, Think, ranking, embedding, model or provider contract. It does not make embedding faster,
parallelize Repository work, add SCIP or activate a deployed runtime.

The real provider-free command passed a 96-chunk synthetic canary: the lexical receipt and current
zero-vector head existed before the hybrid worker queued; the worker then completed 96 vectors and
atomically replaced that head. Exact observations are in
`docs/reports/github-progressive-readiness-canary-20260925.md`.

## 114. CX-18 optional language-neutral SCIP enrichment contract

CX-18 migrates the strict SCIP import seam onto the selected CocoIndex generation without running
an indexer. `ScipEnrichmentPolicyV1` is disabled by default. Its qualified form requires a nonempty
deterministically ordered matrix with exactly one pinned indexer per language. Each entry binds the
tool/version, runner artifact, independent SCIP CLI artifact, build-environment requirement and
the tool's actual UTF-8 or UTF-16 column convention. The generation identity continues to bind the
resulting matrix digest.

The language-neutral importer accepts both legacy camel-case and current SCIP CLI snake-case JSON,
rejects ambiguous dual spellings and unknown fields, validates repository-relative exact document
coverage and source ranges, and admits only an explicit clean lint result from the pinned CLI. It
maps definitions to existing generation symbols using exact path, line, language and source token;
unmapped targets remain explicit locators. References and supplied implementation relationships use
`scip_exact` authority. A deterministic bundle requires exactly one clean artifact for every matrix
language and rejects overlapping paths or duplicate graph identities.

The historical Python function remains a wrapper over the generic importer and retains its exact
digest semantics. `CodeIndexServiceV1` now accepts a matrix-matching artifact or bundle for either
the historical Python profile or the selected CocoIndex profile. Current-generation navigation no
longer hardcodes the historical Python matrix. Existing tables already carry reference position
encoding and semantic edges, so no migration is needed.

This is an import/authority core, not an execution claim. No CLI or application switch invokes an
indexer, no binary or container is added, and no company source, network, cloud worker, model or
Think path changes. CX-19 must add the first isolated runner and operational `qualified` switch only
after its exact language/toolchain matrix passes lint, frozen navigation, resource and failure
gates. Disabled SCIP leaves CX-17 lexical/hybrid behavior unchanged.

## 115. CX-19 isolated SCIP candidate runner

CX-19 adds the first executable SCIP boundary without qualifying a production language matrix. The
operator command consumes strict versioned policy and invocation files. `disabled` mode performs no
path validation and starts no process. `qualified` mode requires one exact matrix owner for the
requested language, verifies the executable indexer and independent SCIP CLI by SHA-256, hashes an
absolute non-symlink source tree before and after execution and writes only into a private
disposable state directory.

Each index, lint and JSON-conversion process runs in a fresh capability-free Bubblewrap namespace
with all namespaces unshared, an empty environment, no host-root bind, read-only `/usr`, tools and
source, and only `/state` writable. CPU time, address space, wall time, process output, index, JSON
and workspace traversal are bounded. A nonzero indexer or lint result, missing/oversized output,
workspace mutation, invalid or duplicate-key JSON and any tool mismatch fail closed without
including subprocess diagnostics in the public error or receipt. The emitted content-free receipt
binds the matrix, invocation, exact workspace and private tool snapshots/output digests and is
written only after its artifacts. Lint and JSON conversion remount the completed state read-only.
The binary index and
canonical JSON remain candidate artifacts outside the graph.

The runner deliberately rejects an indexer marked `requires_build_environment`; no build toolchain
or dependency-cache mount has yet been specified and digest-bound. This means the previously
rejected Rust and Go candidates do not become runnable or qualified merely because the generic
sandbox exists. A later language boundary must pin the complete build environment, pass independent
lint plus frozen navigation and representative resource gates, and only then compose the validated
JSON through the CX-18 importer. The existing lexical/hybrid graph remains current through every
runner failure. No schema, migration, provider, model, Think or deployed worker changes in CX-19.

## 116. CX-20 digest-bound runner bundles and first real Go candidate

CX-20 interprets `runner_artifact_sha256` for a build-environment-dependent matrix entry as the
domain-separated digest of a strict runner-bundle manifest. Each manifest has one executable
`/runner/indexer` file and zero or more uniquely named read-only `/runner/<name>` file/tree inputs.
Runtime bindings must exactly cover the manifest, every file/tree is independently hashed before
execution and the complete bundle is rehashed afterward. Environment variables come from a narrow
allowlist and may reference only `/runner`, disposable `/state`, `/usr` or `/bin`; credentials and
ambient host paths have no contract representation.

Candidate evaluation is distinct from approved enrichment. The same executor accepts either a
disabled/qualified policy or a candidate matrix, never both. Successful candidate execution emits
`candidate_complete`; only an already-approved policy can emit `complete`. Neither status itself
publishes a graph. The local command accepts the candidate matrix, runner bundle and explicit host
bindings and writes its receipt last.

SCIP protobuf repeated fields can be emitted in different order without semantic differences.
Raw binary digests remain in custody receipts. The semantic JSON used for replay sorts only the
order-free document, occurrence, symbol, relationship and external-symbol collections; it neither
filters nor deduplicates them, and duplicate JSON keys still fail before canonicalization.

The retained `scip-go 0.2.7` plus Go `1.23.8` sanitized candidate passed networkless execution,
current independent lint and canonical replay. It passed exact reference/call navigation but failed
the frozen implementation question, 2/3. It remains rejected and was not imported. Exact evidence
is in `docs/reports/github-scip-go-bundle-candidate-20260925.md`. CX-21 must evaluate a candidate
that satisfies the complete frozen capability or explicitly propose a narrower authority; it must
not relabel this partial candidate as Level 2.

## 117. CX-21 full Go semantics and independent-lint rejection

CX-21 enabled the official `scip-go 0.2.7` implementation analysis that CX-20 had deliberately
skipped. Two networkless sanitized replays answered all three frozen questions and produced the
same canonical semantic artifact. The independently pinned SCIP CLI nevertheless rejected the
cross-file implementation targets. Exact inspection proved both targets exist and traced the
failure to the linter's per-document symbol-registration/relationship-check loop; current upstream
SCIP retains the same ordering defect. The exact current upstream `scip-go` commit also failed the
same runner lint stage.

The gate remains fail-closed. A semantically complete but lint-rejected artifact is not imported,
and CX-21 adds no validator workaround, graph composition or runtime activation. The next boundary
requires one explicit direction: wait for and qualify a fixed upstream linter; own and qualify a
minimal pinned linter correction; or approve a narrower authority that excludes implementation
edges. None may be inferred from the 3/3 diagnostic result. Exact evidence is retained in
`docs/reports/github-scip-go-full-semantics-rejection-20260925.md`.

## 118. CX-22 pinned linter correction and representative rejection

The project/change owner selected the minimal pinned-correction direction. CX-22 retains the exact
patch against SCIP `v0.10.0`, its source/toolchain/binary manifest and an upstream-level regression
that fails before the correction. The correction implements the linter's documented global
two-pass relationship validation without changing accepted symbol or relationship rules. Full
upstream command tests, reproducible binary output and two networkless sanitized replays pass; the
sanitized `scip-go 0.2.7` artifact is lint-clean and answers 3/3 frozen questions.

That validator result does not qualify the Go producer. Revalidation of the exact representative
public `alpenlabs/gnark` artifact still reports 43,709 missing-symbol errors, 37 duplicate-symbol
warnings and one ambiguous frozen answer. The artifact remains rejected. CX-22 therefore qualifies
only the pinned linter correction; it adds no matrix policy, import, graph composition or runtime
activation. The next language boundary must produce a lint-clean representative candidate and pass
the existing deterministic semantic/resource gates without suppressing these diagnostics. Exact
evidence is retained in `docs/reports/github-scip-linter-correction-20260925.md`.

## 119. GH-V1-1 final V1 retrieval boundary

The project/change owner selected the smallest useful GitHub code product for V1: exact-snapshot
CocoIndex chunks, lexical search, an asynchronous complete-only vector upgrade, and the existing
minimal structural graph. The graph required by V1 is Repository -> snapshot -> file -> chunk,
plus bounded containment/adjacency and any already-qualified local symbol or declared-manifest
relationships. It is retrieval structure, not a complete call or impact graph.

SCIP indexes and language-server point queries are not part of the V1 completion gate. The active
company-trial command continues to derive every default and PR-overlay generation with
`scip_indexer_matrix_digest=None`; it exposes no SCIP, `gopls`, or language-server option. An
architecture regression checks those invariants for the application modules and the operator
command. A model may receive only bounded, cited source from the exact Repository/commit selected
through trusted issued Evidence; code remains noncanonical context and cannot independently
authorize State.

This decision supersedes CX-22's suggestion that another language-specific semantic-index
qualification is the next GitHub V1 boundary. CX-18 through CX-22 remain historical experimental
evidence and their generic service contracts remain dormant compatibility surfaces for now. No
artifact was admitted and no active composition selects them. Their eventual deletion or renewed
qualification requires a separate consumer audit and an evidenced product need for exhaustive
definitions, references, implementations, or impact analysis; they must not delay lexical/hybrid
V1 readiness.

Lifecycle accounting for GH-V1-1:

- Added: one architecture regression and this explicit V1 completion boundary.
- Modified: the GitHub operator wording and current implementation/decision/TODO records.
- Superseded: SCIP or a live language server as the next or mandatory GitHub V1 layer.
- Retired from active V1 selection: every SCIP/language-server admission and execution path; these
  paths were already uncomposed, so no runtime caller or schema is removed in this boundary. The
  generic service still contains dormant SCIP contracts pending the recorded cleanup audit.
- Preserved: historical migrations, receipts, rejected artifacts, reports, generic code-index
  contracts, CocoIndex chunks, minimal graph edges, PR overlays, lexical search and optional
  complete-only vectors.
- Deferred: evidence-driven precise semantic navigation, dormant experimental-code cleanup,
  production transport/deployment, and vector-model resource qualification.

GH-V1-1 changes no provider request, acquisition contract, normalized/Evidence bytes, database
schema, migration, ranking, model prompt, Think behavior, secret, deployment setting or production
activation.

## 120. GH-V1-2 authoritative retrieval-route closeout

The active GitHub V1 code route was already singular: model-visible Evidence handles resolve to
trusted Evidence IDs, the overlay selector chooses one exact default or PR effective snapshot, and
lexical, optional semantic and existing exact-symbol candidates are fused before bounded structural
neighbors become cited excerpts. Selection and source authority are rechecked during the read; the
model cannot choose a Repository, branch, commit or graph generation.

GH-V1-2 closes one remaining merge ambiguity. Candidate identity is `(generation_id, node_key)`.
When two retrieval routes report that identity, their complete `CodeSearchHitV1` values must be
identical before route provenance is combined. A conflicting path, commit, Repository, span, kind,
qualified name or source body now fails closed instead of silently retaining the first value and
claiming that both routes found it. Identical lexical/exact/semantic hits still deduplicate and keep
all route labels; vectors remain optional and structural expansion remains bounded to the selected
snapshot.

Lifecycle accounting for GH-V1-2:

- Added: a regression for contradictory same-node candidates.
- Modified: only the V2 in-memory candidate merge and implementation records.
- Superseded: silent first-result-wins handling for one node identity across retrieval routes.
- Retired or deleted: no public contract, route, schema, migration, fixture or historical evidence.
- Preserved: request/result bytes, reciprocal-rank fusion, exact snapshot selection, PR overlay
  arbitration, access rechecks, excerpt budgets, citations and Evidence-only State authority.
- Deferred: synchronization, operator workflow and representative final qualification to later V1
  boundaries.

This boundary performs no provider request, database write, model call, Think mutation, SCIP/LSP
work, dependency change or runtime activation.

## 121. GH-V1-3 incremental synchronization and overlay retirement

GH-V1-3 adds the smallest restartable polling boundary to the existing explicit live-qualification
command. An initial capture remains unchanged: read every open issue and pull request, read closed
work in the approved history window, and read complete threads for the selected parents. A refresh
must provide the exact protected prior qualification receipt and its SHA-256. The receipt must bind
the same tenant, source instance, installation, installation generation and Repository. Its capture
start time becomes the next closed-work cursor, while every open item is read again. Using capture
start rather than completion prevents an update that arrives during the previous poll from falling
between cursors. Legacy receipts remain safe because their historical `completed_at` field was
written from the capture-start clock; new receipts name `capture_started_at` explicitly.

The cursor may not exceed the current approved closed-history window or current time. A refresh
outside that bound fails closed and requires a new initial capture. Existing normalization,
revision, command-ID and Evidence idempotency remain authoritative; this boundary adds no alternate
canonical store or update rule. It also does not infer issue/PR deletion from absence and does not
claim webhook latency. A complete all-open inventory may, however, revoke an old PR code overlay's
retrieval authority when the PR is no longer returned as open. That safety action does not create a
canonical deletion claim or explain whether the cause was closure, deletion or access loss.

After a successful company composition, the command derives the current open-PR inventory only from
the trusted normalized snapshots, reconciles the durable overlay registry under the exact current
installation authority, and writes a private content-free reconciliation receipt. Open overlays
remain registered; closed/stale-generation/out-of-authority overlays become inactive. Reconciliation
runs only after work import and all default graph builds succeed, so a failed refresh does not
partially change overlay visibility.

Lifecycle accounting for GH-V1-3:

- Added: optional digest-bound prior-receipt refresh inputs, an explicit capture-start cursor,
  current-open PR inventory derivation, overlay reconciliation and a private receipt.
- Modified: only the local live-qualification polling command, its approved closed-work lower bound,
  and the local company composition closeout.
- Superseded: rereading the complete approved closed-history window on every successful refresh.
- Retired: only active PR overlay registrations absent from a successfully captured complete open
  inventory or inconsistent with current installation authority; no Evidence or graph artifact is
  deleted.
- Preserved: initial capture behavior, immutable raw/normalized artifacts, Evidence semantics,
  default graph generation, code Search, Think behavior, historical receipts and migrations.
- Deferred: provider-qualified pagination/revision/deletion/access lifecycle, webhook or scheduled
  operation, governed transport, production deployment and canonical deletion semantics.

This boundary adds no dependency, schema, migration, provider write, model call, Think activation,
SCIP/LSP work or production runtime.

## 122. GH-V1-4 exact local readiness doctor

GH-V1-4 adds one read-only pre-composition doctor to the existing company command. It reuses the
authoritative qualification loader, multi-Repository authority combiner, exact clean-checkout
verifier, installed migration bundle and pinned local embedding loader. It does not introduce a
parallel configuration or readiness authority.

The doctor fails before database access when a qualification receipt, normalized digest, authority,
Repository pairing, commit or checkout is wrong. It then requires the database's complete applied
migration/checksum set to equal the installed Repository bundle and requires qualified pgvector
`0.8.6`. When hybrid composition is requested, it verifies the exact local Jina artifact and runtime;
otherwise it reports lexical mode. Its canonical JSON result contains only authority IDs, exact
Repository/commit pairs, local capability versions and zero external-call counters. It performs no
GitHub request, database write, graph build, Evidence import, external model call or Think run.

This check prevents an expensive compose or live-preflight attempt from becoming the first place an
operator discovers mismatched inputs. A `ready` result proves only local prerequisites at that
instant. It is not reusable authority, is not consumed by compose, and makes no provider,
representative-scale, deployment or production claim.

Lifecycle accounting for GH-V1-4:

- Added: one read-only `doctor` subcommand and focused success/fail-before-database regressions.
- Modified: the company-trial runbook and current implementation records.
- Superseded: manual inspection as the only way to check exact receipt/checkout/database/model
  alignment before composition.
- Retired or deleted: no command, contract, schema, migration, fixture or historical artifact.
- Preserved: compose as the sole writer, exact service validations, all provider and Think gates,
  and optional lexical-first/hybrid-later behavior.
- Deferred: representative closeout, live provider lifecycle, deployed health/readiness, production
  scheduling and operational monitoring.

## 123. GH-V1-5 local V1 closeout

GH-V1-5 reruns the selected product path from an already authorized sealed private qualification and
exact clean checkout on a fresh disposable database. The point-in-time doctor, canonical import,
grounding/readiness, complete lexical graph publication, open-PR inventory reconciliation,
access-checked V2 retrieval, Think preflight and one scripted batch all pass. Exact observations and
receipt digests are retained in `docs/reports/github-v1-local-closeout-20260926.md`.

This closes the provider-free/local GitHub V1 implementation loop. It does not relabel the optional
vector resource gate green: the baseline product remains lexical/exact-symbol/structural retrieval,
and vectors may be selected only from a complete separately qualified generation. It also does not
close TODO-085's live pagination/revision/deletion/access lifecycle, create PR head overlays, run an
external model, replace direct-local custody with governed transport, activate deployment or claim
production readiness.

Lifecycle accounting for GH-V1-5:

- Added: one retained closeout report and protected external receipts.
- Modified: qualification status and current implementation records only.
- Superseded: “representative local V1 closeout pending.”
- Retired: one migrations-only disposable database that correctly failed the pgvector-version
  doctor; the final disposable database is removed after receipt inspection.
- Preserved: retained source qualification/checkout, all graph/Evidence/Think contracts, mixed
  vector-resource evidence, historical failures and every external/production gate.
- Deferred: fresh live refresh/lifecycle proof, PR-overlay closeout for current open PRs, external
  model quality, governed S3/Kafka/deployment and production operations.

## 124. GH-V1-6 provider-free refresh lifecycle qualification

GH-V1-6 closes the local lifecycle-proof gap without adding another runtime path. One integrated
PostgreSQL regression imports a synthetic open pull request and issue, then imports a later closed
pull-request snapshot while the issue is absent from the refresh. Both pull-request source heads
advance to the later provider revision and produce `reconcile`; the absent issue keeps its original
head and no deletion Evidence is invented. Replaying the refresh is idempotent. Existing executable
gates independently prove bounded multi-page polling/checkpoint resume, same-position conflicts,
permission narrowing, installation-generation fencing and post-success open-PR overlay retirement.

The combined result is provider-free component and integration evidence. It does not show how a
live provider represents a deletion, permission loss or installation replacement, and therefore
does not close TODO-20260916-085. Absence may retire optional overlay retrieval authority only after
a complete successful open inventory; it remains insufficient to assert a canonical deletion or
its cause.

Lifecycle accounting for GH-V1-6:

- Added: one integrated refresh/replay/absence regression and one retained qualification report.
- Modified: tests and implementation-state records only.
- Superseded: the statement that provider-free revision advancement lacked an integrated canonical
  Evidence proof.
- Retired or deleted: no source contract, runtime path, schema, migration, fixture or historical
  artifact.
- Preserved: acquisition, normalization, command derivation, Evidence revision semantics,
  grounding/readiness, overlay reconciliation, access fencing and all live/production gates.
- Deferred: fresh live multi-page refresh, provider deletion semantics, real permission revocation,
  installation replacement, scheduled/webhook operation and production transport/deployment.

No GitHub request, credential, external model call, Think activation, production write or new
runtime dependency is part of this boundary.

## 125. GH-V1-7 disposable live refresh lifecycle

The project/change owner authorized one private synthetic Repository under `Fyralisinc`, App
selection changes for only that Repository, bounded provider reads and later Repository deletion by
the owner. The initial read used the existing read-only GitHub App and crossed the provider's real
100-item boundary: 101 issue comments, one issue, one pull request and one review became 107
normalized envelopes. A later provider mutation deleted one comment, added two, revised and closed
both work items, and advanced the default branch. Incremental refresh from the digest-bound initial
receipt returned 108 envelopes and the exact new commit.

The first canonical refresh exposed a real duplicate-recapture defect. The same immutable Evidence
arrived through a different raw-custody object, so its route/work identity was unchanged while its
recovery pointer differed. Exact work comparison quarantined that valid replay. The correction
keeps the first recovery pointer on the one grounding work item, records each delivery's distinct
raw lineage in its own normalized-delivery receipt, and continues comparing every semantic,
authority, access and identity field. Provider-free regressions and the rerun prove 113 Evidence,
109 source items, 109 `assimilate` routes, four `reconcile` routes and 113 ready routes. The deleted
comment remains immutable Evidence; absence creates no tombstone.

Removing the Repository from App installation `162190117` made token mint fail safely before
acquisition. Restoring selection permitted another bounded read. That read validly contained zero
work envelopes because no item was open or changed after the refresh cursor. The provider capture
supports this no-op, but company composition still requires positive work Evidence; code-only/no-
work graph refresh is resumed separately as TODO-20260926-092 rather than hidden by this gate.

Lifecycle accounting for GH-V1-7:

- Added: one raw-lineage recapture regression, one GitHub incremental importer regression, DEC-348,
  one retained live report and protected external receipts.
- Modified: grounding-work replay comparison now treats `recovery_pointer` as first-write lineage
  metadata while preserving every current delivery lineage separately.
- Superseded: the assumption that a repeated canonical Evidence command always reuses the same raw
  custody pointer.
- Retired or deleted: one failed disposable database after preserving the failure cause; the final
  disposable database is removed after validation. No Evidence or receipt is deleted.
- Preserved: command/candidate identity, immutable Evidence, authority/access fields, readiness,
  route IDs, schemas, migrations and all production gates.
- Deferred: zero-work/code-only composition, live installation replacement, webhook/scheduled
  operation, governed transport/deployment and production qualification.

The synthetic Repository remains private until the final GitHub V1 live closeout, then App access
is removed and the owner deletes the exact Repository because the supplied token deliberately lacks
`delete_repo`.

## 126. GH-V1-8 code-only/no-work graph refresh

GitHub work acquisition and exact code snapshot acquisition are aligned under one installation but
do not have identical change cadence. A default branch can advance without any issue, pull request,
review or comment entering the incremental window. The valid result is an empty normalized work set,
not a synthetic observation.

The V4 GitHub import receipt therefore permits zero work counts when all Evidence, Object, binding,
route and batch counts are coherently zero. It still carries a nonempty sorted Repository inventory,
the exact installation generation, current access compartments and authority digest. The importer
registers the source descriptor but creates no Evidence or grounding work. Single- and
multi-Repository composition may build and atomically promote exact default graphs from this
receipt. A multi-Repository work set may cover a subset because unchanged Repositories remain valid
code-composition inputs. Every nonempty output must still match one selected Repository and the
trusted installation authority.

The separation is fail closed downstream: `TrialThinkPlannerV1` rejects a zero-work V4 receipt
before database selection or plan publication. Code remains optional noncanonical context and never
becomes State authority merely because its graph is fresh.

The live gate used one private synthetic code-only commit. It sealed zero normalized observations,
passed the exact-checkout/database doctor, promoted one exact chunk with zero Evidence and replayed
the work/import composition deterministically. App access was then removed and a provider retry
failed before acquisition. This proves the local/live lifecycle boundary only; it does not qualify
webhook/scheduled operation, production transport, installation replacement, model quality or
production deployment.

Lifecycle accounting for GH-V1-8:

- Added: zero-work and partial-work tests, DEC-349, LRN-79 and one retained live report.
- Modified: V4 receipt count bounds, bundle loading, GitHub trial import and graph composition.
- Superseded: the positive-work prerequisite for exact default-graph promotion.
- Retired: final App access and temporary admin credential material after the live proof.
- Preserved: schemas/migrations, positive-work ingestion, exact generation/access identity, overlay
  reconciliation, Evidence/Think authority and all production gates.
- Deferred: owner deletion of the private disposable Repository, installation replacement,
  deployment, scheduling and production qualification.
