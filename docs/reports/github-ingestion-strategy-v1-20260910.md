# GitHub as a Fyralis ingestion source

- **Date:** 2026-09-10
- **Audience:** product, engineering, model-layer, security, and operations leads
- **Reading time:** about 20 minutes
- **Status:** research and proposed direction; not an accepted architecture decision or implementation
- **Scope:** GitHub Cloud first; preserve a separate GitHub Enterprise Server qualification boundary
- **Repository baseline:** current V1 Evidence, Object, Retrieval, Think, ingestion, and architecture

## 1. Recommendation in two minutes

Fyralis should not treat GitHub as merely a directory of files to embed. Its highest-value role is
as the structured history of how engineering work was proposed, debated, reviewed, merged,
released, and operated.

The recommended design has two lanes:

1. **Canonical organizational-Evidence lane.** Ingest repositories, issues, pull requests, human
   comments, reviews, releases, deployments, terminal CI outcomes, and selected governance files.
   Preserve their revisions and relationships, ground them to Repository, Person, Project, and
   System Objects, and admit only meaningful semantic checkpoints to Think.
2. **Derived code-retrieval lane.** Optionally index selected default-branch code using
   syntax-aware, incremental chunks anchored to repository ID, commit SHA, path, symbol, and line
   range. This index is rebuildable retrieval infrastructure. It is not the Evidence Ledger, an
   Object source of truth, or a reason to run Think for every pushed file.

Use an organization-installed, read-only GitHub App. Webhooks should wake the acquisition system;
the connector should then hydrate authoritative resource state through the version-pinned API.
Combine this with an initial bounded backfill and periodic reconciliation because GitHub does not
automatically retry failed webhook deliveries.[^1] Installation generation, repository selection,
and current access must be checked again before custody, Evidence append, retrieval, and Think.

The first useful production slice should cover:

- repository identity and lifecycle;
- issues, pull requests, comments, reviews, and their meaningful state transitions;
- release/deployment outcomes and terminal workflow/check summaries where the company uses them;
- exact actor references without guessing cross-system identity;
- selected `README`, `CODEOWNERS`, architecture/ADR, service-catalog, and ownership files;
- current repository authorization and removal behavior; and
- deterministic replay from immutable raw custody through the existing V1 Evidence path.

Do **not** begin with every branch, every commit as a Think trigger, complete patches, build logs,
artifacts, vendored/generated code, security-alert secret values, or a full-repository embedding
project. Those are expensive and noisy, and most do not improve Fyralis's organizational model.

## 2. What the model layer needs from GitHub

Fyralis Think maintains cited, Object-local organizational State. GitHub is valuable when it helps
answer six kinds of question:

| Model need | Best GitHub evidence | What it can establish |
| --- | --- | --- |
| What is being attempted? | Issue and pull-request title/body, labels, milestone, linked work | Intent, scope, requirements, commitments |
| What decision was made? | Review state/body, resolved conversation, merge/close event | Approval, rejection, trade-off, chosen implementation |
| Who owns or knows it? | Author/reviewer/assignee, requested team, `CODEOWNERS`, repeated contribution | Source-grounded participation and ownership evidence |
| What changed? | PR base/head/merge SHAs, changed-file manifest, selected diff context | The bounded technical surface of a change |
| Did it ship and work? | Release, deployment status, terminal workflow/check outcome | Delivery status and operational outcome |
| How did state evolve? | Immutable revisions and timeline transitions | Supersession, reversal, delay, recurrence, and current status |

This favors work artifacts over code volume. A merged pull request with its review and deployment
relationship is usually more useful to the company model than thousands of isolated source-code
chunks. Code remains important for answering “where and how?”, but the work graph explains “why,
who, and what happened next.” Engineering-intelligence products make the same distinction: DX, for
example, correlates source-control data to deployments and incidents and warns that inaccurate
service/deployment attribution corrupts downstream metrics.[^2]

### A current V1 constraint that shapes normalization

The current `EvidenceCandidate` supports stable attributes, but Think's `ContextEvidence` exposes
content, source/revision metadata, actor, signal type, document structure, and Object bindings—not
the arbitrary attribute map. Therefore, facts essential to reasoning must be rendered into a
compact deterministic `content` representation, not hidden only in attributes.

For example, a pull-request snapshot presented to Think should include its title, body, state,
base/head/merge SHAs, review decision, labels, linked issue references, and a bounded changed-file
summary. Provider-only IDs and filtering fields can also live in attributes, but attributes alone
are not presently model context.

## 3. What to ingest, in priority order

### 3.1 Tier 0: authority and identity

These records make every later claim safe:

| Resource | Stable identity | Fyralis use |
| --- | --- | --- |
| GitHub installation | installation ID + local generation | Trusted source instance and credential authority |
| Organization/account | GitHub numeric/database ID | Source organization reference; never trust mutable login alone |
| Repository | GitHub repository ID/node ID | Primary Object claim and authorization boundary |
| User or bot | GitHub user ID/node ID + type | Exact actor provenance; input to Person resolution |
| Team | organization ID + team ID | Requested-review/ownership provenance, if Members read is approved |

Repository names and owner/name strings remain useful locators and aliases, but not canonical keys.
Repository transfer and rename must not create a second Repository Object; GitHub preserves the
repository and associated issues/PRs through transfers and redirects old repository links.[^3]

### 3.2 Tier 1: the engineering decision trail

This is the recommended first model-bearing corpus:

| Signal | Evidence shape | Meaningful revisions or events | Think value |
| --- | --- | --- | --- |
| Repository | compact snapshot/event | created, renamed/transferred, visibility/default-branch/archive change | System boundary and lifecycle |
| Issue | `ticket` snapshot | title/body/state/labels/assignee/milestone/transfer change | Problem, request, risk, commitment |
| Issue comment | `message` snapshot | create/edit/delete overlay | Discussion, clarification, outcome |
| Pull request | `ticket` snapshot | title/body/base/head/state/draft/merge/review-decision change | Proposed and delivered change |
| PR conversation comment | `message` snapshot | create/edit/delete overlay | General discussion and decision rationale |
| Submitted review | `message` snapshot | submit/edit/dismiss overlay | Explicit approval, requested change, concern |
| Inline review comment | `message` snapshot | create/edit/delete overlay | Precise technical rationale tied to a path/line/commit |
| Issue/PR timeline event | `event` | transfer, close/reopen, review request/dismissal, reference | Longitudinal transitions and relations |

GitHub exposes issue/PR timeline events and identifies transfer, rename, review dismissal, requested
review, and other transitions; it also explicitly models every pull request as an issue while not
every issue is a pull request.[^4] General PR comments, inline review comments, submitted reviews,
and commit comments are different resources and should not be collapsed into one ambiguous
“comment” type.[^5]

Do not create an Object for every issue or pull request initially. They are source items and
Evidence. Ground each to its repository as the trusted primary Object, then resolve explicit
project/system/person references. This avoids an enormous low-value Object registry while keeping
exact source identity.

### 3.3 Tier 2: delivery and operational outcome

Add after Tier 1 is stable:

| Signal | Evidence shape | Inclusion rule |
| --- | --- | --- |
| Release | `event` or `document` snapshot | published/edited/unpublished release; tag and target SHA |
| Deployment and status | immutable `event` plus status revision | approved environments; especially production |
| Workflow/check run | terminal `event` | conclusion only, selected workflows; no raw logs by default |
| Commit | immutable `event` | default-branch or PR-associated commits; bounded metadata |
| Revert | relation/event | exact reverted SHA or PR when source evidence supports it |

Deployment records should retain environment, target ref/SHA, creator, status, timestamps, and
source URL. GitHub exposes deployment-status state and environment information directly.[^6]
Correlating PR merge SHAs to deployments creates far more useful State than counting commits. It
lets Think learn that a change was proposed, approved, merged, shipped, and perhaps reverted.

Store terminal CI outcomes that change a decision or delivery interpretation. Do not route every
queued/in-progress job, matrix child, retry, or log line into Think. Preserve exact raw webhook/API
custody for diagnosis, but semantically normalize only selected workflow names and terminal
conclusions.

### 3.4 Tier 3: selected repository knowledge

Fetch selected text files from the default branch at an exact commit SHA:

- `README*`, `CONTRIBUTING*`, `CODEOWNERS`;
- architecture records and ADRs;
- service/catalog ownership manifests;
- package/build manifests and deployment descriptors when approved;
- documentation paths chosen by repository policy; and
- small source files requested by an on-demand retrieval plan.

`CODEOWNERS` is valuable because GitHub uses it to identify individuals or teams responsible for
paths and can require their approval.[^7] It is still evidence of configured ownership, not proof
of a canonical Person identity or actual operational ownership. Repository rules and branch
protections similarly describe governance intent; if later ingested, keep their configured state
separate from evidence that the process was followed.[^8]

### 3.5 Explicitly exclude at first

- complete clones of every repository and every branch;
- binary, media, LFS, archive, vendored, generated, minified, lock, and build-output files;
- full patch bodies in canonical Evidence or model prompts;
- Actions logs, artifacts, caches, packages, and container layers;
- stars, watchers, forks, reactions, and other public-popularity signals;
- notification/read state and personal activity feeds;
- commit author email as an automatic cross-system identity key;
- secret-scanning secret material or private vulnerability details;
- deleted/revoked content continuing to appear in retrieval because it was historically stored;
- provider payload fields that are merely volatile presentation data.

Security alert ingestion should be a separately approved capability. GitHub's secret-scanning API
can return sensitive alert metadata and is guarded by a distinct permission; that permission
should not be requested by the general connector.[^9]

## 4. Canonical contract and entity approach

### 4.1 Source authority

Recommended trusted authority tuple:

```text
tenant_id
source_type = "github"
source_instance_id = local stable ID for one GitHub App installation
provider_installation_id
installation_generation
provider_account_id
allowed_repository_ids
approved permission/capability set
credential references (never token/private-key values)
GitHub API base URL and pinned API version
active/suspended state
```

GitHub Apps are preferable to personal access tokens because they support fine-grained permissions,
repository selection, centralized webhooks, and short-lived installation tokens.[^10] Installation
tokens expire after one hour and can be narrowed to repositories and permissions.[^11] The App
private key and webhook secret belong in an external secret manager; only references belong in
installation configuration.

Provider assertions inside raw or normalized records are untrusted. The coordinator must derive or
verify tenant, source instance, installation generation, repository allowlist, access label, and
command ID against the current trusted installation row.

### 4.2 Stable source item keys

Use immutable provider IDs, not mutable URLs or numbers:

```text
repository/{repository_id}
issue/{issue_database_id}
issue-comment/{comment_database_id}
pull-request/{pull_request_database_id}
pull-review/{review_database_id}
pull-review-comment/{comment_database_id}
commit-comment/{comment_database_id}
timeline-event/{event_database_id}
workflow-run/{run_database_id}
deployment/{deployment_database_id}
release/{release_database_id}
file/{repository_id}/{path}          # current logical file identity
code-chunk/{repository_id}/{blob_sha}/{chunk_key}  # derived index identity
```

Keep `owner/repository#number`, HTML URL, branch, tag, and path as locators/aliases. A transfer can
change the repository relationship and issue number while the provider database ID remains the
source identity.

### 4.3 Revision semantics

GitHub does not provide a universal monotonic revision number for every resource. Use three
patterns deliberately:

1. **Mutable snapshots** (issue, PR, editable comment/review, repository, release): use the
   provider `updated_at`/`updatedAt` as the revision key and ordered time where supported. If the
   same source revision arrives with different canonical content, quarantine it as a conflict; do
   not invent an order from consumer arrival time.
2. **Immutable events** (many timeline events, commits, webhook-independent provider events): use
   their stable provider ID/SHA as source item and revision identity.
3. **Files/code**: use blob SHA for exact content and commit SHA for repository context. A path is
   the logical item; renames/deletions require an explicit lifecycle relation rather than silently
   leaving the old path current.

Webhook delivery GUID is transport idempotency, not canonical resource identity. A repeated
delivery keeps the same `X-GitHub-Delivery` value.[^1] Store it in raw custody/receipts and dedupe
acquisition, then hydrate the affected provider resource and derive Evidence from that resource.

### 4.4 Primary Object and actor grounding

Every GitHub EvidenceCandidate should carry a trusted source-grounded primary claim:

```text
object_kind: repository
reference_namespace: github.repository.id
reference_value: <numeric repository ID>
relationship: <issue_belongs_to_repository | pr_targets_repository | ...>
```

This reveals a contract discrepancy that must be resolved before implementation: the architecture
documentation names Repository as an Object, but the current executable `ObjectKind` contains
Person, Organization, Project, System, Document, and Other—not Repository. The recommendation is
to add a first-class `repository` kind. Mapping repositories to `system` or `other` would blur an
important company entity and make future Git-provider integrations less coherent. Because this is
a model contract change, it needs explicit owner approval and regression proof.

Actors should use exact provider references such as `github.user.id` and preserve actor type
(human, bot, organization, or unresolved commit identity). Exact source reference may create or
match a source-local Person candidate, but cross-source merging must remain explicit or evidence
based. Never merge GitHub users to Slack/Notion/Jira people from display name alone, and do not use
private/noreply commit email as automatic identity authority.

Repository-to-Project/System relationships may come from explicit onboarding mapping, approved
catalog files, or owner action. A label, topic, naming convention, or `CODEOWNERS` entry may propose
a relationship but must not silently become canonical authority.

## 5. Acquisition and processing architecture

```text
GitHub App installation
  |-- webhook (signed exact bytes; wake-up hint)
  |-- initial bounded API backfill
  `-- periodic reconciliation sweep
          |
          v
read-only acquisition + current installation/repository fence
          |
          v
immutable raw custody (exact response/delivery bytes + digest)
          |
          v
raw Kafka reference (no raw body)
          |
          v
GitHub normalizer
  |-- canonical organizational Evidence envelope
  `-- optional derived code-index work item
          |
          v
existing normalized Kafka -> trusted Evidence coordinator
          |
          v
EVIDENCE_STORED_PENDING_GROUNDING
          |
          v
Repository/Person/Project/System grounding + current access/lifecycle gate
          |
          v
meaningful semantic checkpoints -> existing Think batching
```

### 5.1 Webhook handling

The public webhook receiver should:

1. enforce TLS, payload size, content type, and request timeout;
2. verify `X-Hub-Signature-256` over the exact raw bytes using a constant-time comparison;[^12]
3. capture the raw request durably before acknowledging;
4. record delivery GUID, event, action, installation, repository ID, receipt time, and digest;
5. acknowledge promptly and do all provider reads asynchronously;
6. reject absent/malformed signatures and unknown installation generations;
7. treat supported events as wake-up hints to hydrate current authoritative state; and
8. send unsupported, malformed, or oversized cases to a bounded control/quarantine path.

GitHub caps webhook payloads at 25 MB, so a webhook cannot be assumed to contain a complete
resource representation.[^13] Failed deliveries are not automatically retried. Operate an explicit
redelivery sweep within GitHub's documented three-day window and a periodic API reconciliation
that can repair longer gaps.[^1]

### 5.2 Backfill and reconciliation

For each allowed repository:

1. snapshot repository metadata and default-branch identity;
2. page issues and PRs using a bounded historical horizon selected at onboarding;
3. hydrate comments, reviews, review comments, and timelines for selected items;
4. page releases, deployments, and selected workflow runs if their capabilities are enabled;
5. capture selected governance files at exact SHAs;
6. checkpoint only after durable custody and downstream handoff; and
7. repeat a time-overlap window on resume, relying on canonical IDs/digests for dedupe.

Page numbers/cursors alone are unsafe checkpoints while a live dataset changes. Store a
watermark plus overlap, stable item ID, provider page/cursor metadata, and installation generation.
Bound concurrency per installation and globally. Honor primary and secondary rate-limit headers,
retry-after/backoff, and conditional requests; GitHub warns that continued requests while rate
limited can cause the integration to be banned.[^14]

### 5.3 Semantic change filter

Not every provider update deserves a new canonical revision or Think run. Define a versioned,
source-owned semantic projection before canonicalization:

- PR snapshot changes when title/body/state/draft/base/head/merge/review decision, labels,
  assignees, milestone, or linked references change;
- issue snapshot changes on the equivalent issue fields;
- comments/reviews change when their text/state/path/line/commit association changes;
- workflows emit only selected terminal conclusions;
- repository snapshots change on identity, visibility, archive, default branch, or approved
  governance fields; and
- reactions, counters, avatars, transient URLs, delivery time, and ordering noise are excluded.

Raw custody retains the provider record even when its semantic projection is unchanged. This
protects replay and audit while avoiding unnecessary Evidence conflicts, reconciliation runs, and
model cost. Existing downstream Think batching remains unchanged; GitHub simply feeds it fewer,
higher-quality semantic heads.

## 6. Authorization and lifecycle matrix

Historical Evidence remains immutable. Current authorization/lifecycle overlays decide whether it
may be retrieved or routed. Revocation must immediately fail closed even if projection cleanup is
asynchronous.

| Provider operation | Acquisition behavior | Stored Evidence | Retrieval/Think behavior | Repair/cleanup |
| --- | --- | --- | --- | --- |
| App installed | create new generation; inventory selected repos | none changed | closed until scope accepted | bounded backfill |
| App suspended | fence generation and stop reads | preserve custody/Evidence | deny new retrieval/routes | resume only after trusted unsuspend |
| App uninstalled | retire installation generation | preserve per retention policy | deny immediately | revoke secrets; purge derived index on policy |
| Permission narrowed | reject now-unavailable capabilities | preserve history | deny affected content/capability | rescope; no `403/404 = deleted` guess |
| Repository added | accept only after trusted inventory update | none changed | closed until repository scope accepted | backfill repository |
| Repository removed | stop and fence repository | preserve history | deny immediately | tombstone current access; purge derived code index |
| Repository made private/internal | refresh current access | preserve history | enforce new visibility/tenant policy | reconcile collaborators if used |
| Repository transferred/renamed | match stable repository ID; update aliases/account relation | append lifecycle revision | keep same Repository Object if still authorized; otherwise deny | re-evaluate installation and tenant ownership |
| Repository archived | append lifecycle state; stop mutable expectations | preserve history | route archive transition once | reduce polling |
| Repository deleted or inaccessible | never infer deletion from one `404` | preserve history | quarantine/deny after authoritative confirmation | confirm via webhook/inventory/audit; tombstone |
| Issue transferred | keep issue provider ID; append new repository claim | preserve old revisions | reconcile old/new repository bindings and access | rehydrate destination only if authorized |
| Issue/comment/review comment deleted; PR closed | append authenticated lifecycle overlay/tombstone | preserve historical Evidence | remove deleted content from current retrieval; reconcile State if required | do not invent a PR-deletion event; do not erase audit unless retention policy requires |
| PR force-pushed | hydrate new head SHA; preserve old revision | append meaningful PR revision | reconcile; dismissals remain separate evidence | invalidate derived chunks for unreachable head |
| Review dismissed | append review lifecycle revision/event | preserve submitted review | Think may reconcile prior approval claim | retain actor/reason provenance |
| Default branch changed | append repository revision | preserve prior file/code Evidence | switch current derived index atomically | build new generation, then retire old projection |
| Actor removed/renamed | keep stable actor source reference | preserve authorship | do not erase authored Evidence | update alias/current membership only |
| Webhook lost/duplicated/out of order | dedupe GUID; hydrate current state | canonical dedupe/conflict rules apply | no arrival-order authority | redelivery + reconciliation sweep |

GitHub App permissions begin at no access and should remain minimum-read; changes to requested
permissions require installation-owner approval, with the previous grant remaining until the change
is accepted.[^15] The installation's accessible-repository inventory is therefore a current
authority input, not onboarding metadata cached forever.[^16]

An App installation token represents installation access, not each Fyralis viewer's personal
repository access. If answers must preserve user-by-user GitHub visibility, add an approved user
authorization/identity overlay or restrict the product to a clearly defined company-model service
principal. Glean's design illustrates this separation: its GitHub connector combines an installed
App with per-user OAuth/identity and layered webhook, incremental, and full crawls to enforce
permissions.[^17] Fyralis must not claim per-user GitHub authorization merely because the App can
read a repository.

## 7. Code indexing: what to borrow from Cerebras and others

### 7.1 What Cerebras reports doing

Cerebras describes an internal knowledge base that ingests Slack, documentation, code repositories,
Jira-like metadata, and custom databases into a common Postgres-backed retrieval interface. Its
reported retrieval stack combines lexical and vector search, IDF/recency signals, reciprocal-rank
fusion, reranking, deduplication/per-file caps, and neighbor expansion. For code, it reports using
CocoIndex to split code along language-aware boundaries and incrementally re-embed changed chunks
rather than rebuilding entire repositories.[^18]

Useful lessons for Fyralis:

- source-specific normalization is better than pretending every source is identical;
- code indices must update incrementally;
- syntax boundaries and neighboring context beat blind fixed-size chunks;
- lexical and exact-symbol search remain important alongside embeddings;
- result caps prevent one file/repository from flooding context;
- explicit project/source scope improves relevance and authorization; and
- simple retrieval tools can serve agents while a richer planner serves interactive analysis.

Important limitations: the public material is a builder-authored case study, not an independent
evaluation. It describes a query-ready knowledge base, not Fyralis's immutable Evidence,
reconciliation, Object State, access-revocation, or Think-admission semantics. Its common
embeddings table should not become Fyralis's canonical ledger. Also, the official article page was
not reliably retrievable during this review; the detailed account was cross-checked through a
captured transcript and CocoIndex's public implementation material, while the official Cerebras
blog index confirms the article title and date.[^18]

### 7.2 CocoIndex and Sourcegraph

CocoIndex's reference implementation uses Tree-sitter-aware chunks, records path and line-range
provenance, falls back to plain text when parsing is unavailable, and reprocesses only changed
chunks.[^19] That is a sound starting pattern for a rebuildable code projection, but it still needs
capacity qualification: a public issue records an indexing/storage failure around a roughly
55,000-file corpus, a useful reminder that “incremental” is not the same as “unbounded.”[^20]

Sourcegraph shows the complementary value of code intelligence: SCIP indices represent symbols,
occurrences, definitions, and references across files and repositories, while search indexing
applies explicit binary, size, UTF-8, branch, and content exclusions.[^21] Fyralis should not build
SCIP in the first GitHub PR. It should preserve commit/path/symbol provenance so a later derived
code-intelligence projection can be added without changing Evidence identity.

### 7.3 GitHub Copilot, Glean, DX, and Port

These products solve different parts of the problem:

| Pattern | Example | Lesson for Fyralis |
| --- | --- | --- |
| Semantic code/context index | GitHub Copilot repository indexing | Keep code synchronized and enforce content exclusions |
| Curated multi-source scope | Copilot Spaces, Cerebras Projects | Let an approved Project select repositories and related sources |
| Permission-aware enterprise search | Glean | Separate ingestion authority from viewer authorization |
| Work-to-outcome analytics | DX | Preserve PR-to-deployment-to-incident attribution and identity |
| Software catalog | Port | Repositories are not always services; monorepos may contain several systems |
| Code navigation | Sourcegraph | Symbols/references are a derived graph, not raw organizational State |

Copilot's documented repository memory validates citations against the current branch before reuse,
and Copilot Spaces keep GitHub sources synchronized while showing viewers only sources they can
access.[^22] The analogous Fyralis rule is: every derived code claim must cite repository ID, commit
SHA, path, and span; current access and current revision must be checked before retrieval or model
admission.

Port's monorepo model allows folders to become catalog entities instead of assuming one repository
equals one service.[^23] Fyralis should therefore make Repository a first-class Object while
allowing explicit Repository-to-System and subdirectory-to-System mappings. It should not infer
those boundaries solely from folder names.

## 8. Proposed GitHub App capability profile

Recommended first installation requests, all read-only:

| Permission | Purpose | Initial status |
| --- | --- | --- |
| Metadata | installation/repository identity | required |
| Issues | issues and shared issue/PR comments/timelines | required |
| Pull requests | PRs, reviews, review comments, changed-file metadata | required |
| Contents | commits, releases, selected files, push events | required if code/governance lane is enabled |
| Actions | selected workflow runs | optional capability |
| Checks / commit statuses | terminal CI conclusion | optional capability |
| Deployments | deployment/status outcomes | optional capability |
| Members (organization) | team/member provenance | optional, separately approved |

Do not request Administration, Webhooks write, security-alert, secret-scanning, package, Actions
write, Contents write, Issues write, or Pull requests write in the initial connector. If active
ruleset/branch-protection ingestion proves valuable, request Administration **read** in a later
capability gate. GitHub recommends minimum permissions, and its permission model determines both
available APIs and webhook subscriptions.[^15]

The webhook event allowlist should be generated from enabled capabilities, not “all events.” A
reasonable initial set is installation, installation repositories, repository, issues,
issue-comment, pull-request, pull-request-review, pull-request-review-comment, release, deployment,
deployment-status, and selected workflow/check events. Push is needed only for selected default
branch/code synchronization; it should enqueue commit/file reconciliation, not emit one Think
event per changed file.

## 9. Suggested V1 package and dependency map

This is a future implementation map, not authorization to create the files now.

```text
src/fyralis/connectors/github/
  types.py             # provider configuration and sanitized API response contracts
  client.py            # read-only, version-pinned GitHub Cloud HTTP client
  webhooks.py          # signature/header validation and supported-event classification
  acquisition.py       # inventory, bounded backfill, polling/reconciliation, checkpoints
  normalizer.py        # exact raw provider record -> NormalizedEnvelopeV1/control outcome
  semantics.py         # versioned high-signal projection and deterministic content rendering

src/fyralis/ingestion/github.py
                       # pure normalized envelope -> EvidenceCandidate adapter;
                       # trusted repository/access/command verification

src/fyralis/app/
                       # static composition, installation repository, secret refs,
                       # runtime roles and operational diagnostics

tests/connectors/github/
tests/ingestion/
tests/fixtures/github/v1/
```

Dependency rule:

```text
connectors.github -> foundation, ingestion
ingestion.github  -> foundation, evidence, ingestion contracts
app               -> composition of connectors, custody, transport, Evidence, grounding, Think
```

`connectors.github` must not import Evidence persistence, Objects, Workflows, Semantic Loop, App,
or donor code. It cannot write PostgreSQL Evidence, create Objects, release routes, or call a
model. The derived code-index package, when authorized, should depend on approved retrieval
interfaces and raw/file contracts—not on Think internals.

Use the existing V1 wire codec, raw S3 custody, Kafka references, coordinator outcome, grounding,
authorization, route, and downstream Think batching. Do not copy a parallel GitHub ingestion
architecture or introduce a generic runtime plugin system.

## 10. Tests and qualification gates

### Contract and fixture tests

- deterministic Unicode/timezone/order serialization;
- immutable sanitized fixtures for every selected resource and event action;
- unknown version/field/action rejection;
- provider volatile fields do not change Evidence canonical bytes;
- same revision/different semantic content becomes a conflict;
- stable repository/user/source item IDs survive rename and transfer;
- `source_primary_*` collision rejection and trusted repository claim construction;
- command derivation uses trusted tenant/source/installation generation;
- secret, authorization header, private key, token, and webhook secret never enter logs/fixtures.

### Provider-free connector tests

- exact webhook HMAC over raw bytes, malformed/missing/replayed signatures;
- delivery GUID dedupe and out-of-order delivery;
- webhook acknowledged only after durable raw custody;
- pagination mutation, overlap resume, bounded concurrency, and crash recovery;
- rate-limit, secondary-limit, timeout, abuse response, conditional request, and retry behavior;
- malformed/oversized/truncated JSON and API shape drift;
- hydration after webhook and periodic reconciliation after missed delivery;
- installation generation changes during fetch/pagination;
- repository allowlist enforcement at inventory, request, normalization, and coordination.

### Lifecycle and security tests

- app suspension/uninstall and permission narrowing;
- repository added/removed, renamed/transferred, archived/deleted, and visibility change;
- issue transfer and issue/comment deletion;
- PR force push, review dismissal, base/default branch change;
- already-stored Evidence after access loss cannot be retrieved or routed;
- derived code chunks are hidden immediately on current access loss and purged asynchronously
  under policy;
- cross-tenant repository/user IDs cannot collide or resolve across tenants;
- a lone `403` or `404` never becomes a deletion claim.

### Scale and model-value tests

- backfill repositories with large issue/PR/comment histories without unbounded memory;
- monorepo with large file counts and generated/vendor exclusions;
- webhook burst plus simultaneous backfill has deterministic dedupe;
- exact counts and digests survive replay;
- measure Evidence/Think fan-out per source event and model token cost;
- compare model output on a fixed corpus: issue-only, issue+PR/review, plus deployment, plus selected
  governance/code context;
- require cited improvements in decisions, ownership, current status, and shipped outcome before
  enabling the code-index lane broadly.

The last gate is important. A connector can be operationally correct yet make Think worse by
flooding it with low-signal revisions. GitHub quality should be evaluated by marginal model value
per Evidence item and per model token, not ingestion volume.

## 11. Recommended delivery sequence

| Boundary | Deliverable | Exit gate |
| --- | --- | --- |
| GH-0 | approve source semantics, Repository Object, permissions, scope, retention, and live pilot | named decisions recorded; no code |
| GH-1 | contract/adapter fixtures first; trusted authority, canonical content, source IDs/revisions | deterministic snapshots and architecture guards |
| GH-2-local | mock GitHub server, read-only client, signed webhook intake, backfill/reconcile/checkpoints | provider-free fault/lifecycle/scale suite |
| GH-3-local | raw custody + Kafka + normalizer + coordinator composition using existing runtime | replay/dedupe/crash/revocation proof; Think still disabled |
| GH-4-local | Repository/Person grounding and current access/lifecycle overlays | fail-closed retrieval/route tests |
| GH-5-live | consenting GitHub Cloud org, selected repositories, sanitized canary then bounded history | live permissions, rate limits, revisions, lifecycle and counts qualified |
| GH-6 | model-value evaluation on approved data | measured improvement and acceptable cost/noise |
| GH-7-optional | incremental selected-file/code retrieval projection | cited revision/access correctness and incremental scale proof |
| GHES | separate Enterprise Server network/version/auth qualification | supported version matrix and operated deployment proven |

Do not combine GH-1 through GH-4 into one connector dump. Each boundary should follow the existing
tests-first, diff review, strongest-validation, records, and separate-commit discipline. GitHub
Cloud success does not prove GitHub Enterprise Server compatibility; base URL, API version,
networking, TLS, SSO, and feature/event availability need separate qualification.

## 12. Decisions required before implementation

1. **Repository Object:** approve adding `ObjectKind.REPOSITORY` (recommended), rather than mapping
   repositories to `SYSTEM` or `OTHER`.
2. **Initial corpus:** approve Tier 0 + Tier 1, with Tier 2 capabilities selectable and Tier 3
   limited to approved governance/docs paths (recommended).
3. **Authorization audience:** decide whether GitHub-derived State is available only to a trusted
   company-model service principal initially (recommended for the first slice), or must preserve
   each end user's GitHub access from day one.
4. **App permissions:** approve the read-only permission profile and whether Contents/Members are
   part of the first installation.
5. **Repository scope:** selected repositories by default (recommended) versus all present/future
   organization repositories.
6. **History horizon:** choose the initial backfill window and treatment of closed/archived work.
   Recommended starting point: all open items plus 12 months of closed/merged items, configurable
   per approved installation after scale measurement.
7. **Deletion/retention:** confirm that provider deletion/revocation hides current retrieval and
   Think immediately while immutable Evidence remains under an approved retention policy.
8. **Think checkpoints:** approve the semantic change filter and terminal-only CI/deployment routing
   rather than routing every provider mutation.
9. **Code lane:** keep full code indexing optional and derived until the operational Evidence lane
   passes model-value evaluation (recommended).
10. **Live target:** identify a consenting GitHub Cloud organization, repositories, data classes,
    and security authority only when the provider-free boundaries are ready.

## 13. Bottom line

The best GitHub integration for Fyralis is a trustworthy work graph with optional code context—not
a firehose of commits and embeddings. Pull requests, reviews, issues, deployment outcomes, exact
repository identity, and actor provenance give Think the information needed to maintain evolving
company State. Selected revision-cited code makes that State technically inspectable. Separating
those lanes preserves auditability, access revocation, model quality, and cost control while making
future GitLab/Bitbucket connectors variations on a proven source contract rather than new
architectures.

## Sources

[^1]: GitHub Docs, [Best practices for using webhooks](https://docs.github.com/en/enterprise-server@3.19/webhooks/using-webhooks/best-practices-for-using-webhooks) and [Redelivering webhooks](https://docs.github.com/en/webhooks/testing-and-troubleshooting-webhooks/redelivering-webhooks). GitHub documents delivery-GUID deduplication, asynchronous processing, and the absence of automatic retries.
[^2]: DX Docs, [Setting up DORA metrics](https://docs.getdx.com/reports/dora-metrics/). This is vendor documentation, used here for its explicit PR/deployment/service-attribution model and failure modes.
[^3]: GitHub Docs, [Transferring a repository](https://docs.github.com/en/enterprise-cloud@latest/repositories/creating-and-managing-repositories/transferring-a-repository).
[^4]: GitHub Docs, [Issue event types](https://docs.github.com/en/rest/using-the-rest-api/issue-event-types) and [Issue timeline endpoints](https://docs.github.com/en/rest/issues/timeline).
[^5]: GitHub Docs, [Working with comments](https://docs.github.com/en/rest/guides/working-with-comments) and [Pull-request review endpoints](https://docs.github.com/en/rest/pulls/reviews).
[^6]: GitHub Docs, [Deployment-status endpoints](https://docs.github.com/en/rest/deployments/statuses).
[^7]: GitHub Docs, [About code owners](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-code-owners).
[^8]: GitHub Docs, [About rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets) and [Protected branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches).
[^9]: GitHub Docs, [Secret-scanning REST endpoints](https://docs.github.com/en/rest/secret-scanning/secret-scanning).
[^10]: GitHub Docs, [Deciding when to build a GitHub App](https://docs.github.com/en/apps/creating-github-apps/about-creating-github-apps/deciding-when-to-build-a-github-app).
[^11]: GitHub Docs, [Generating an installation access token](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-an-installation-access-token-for-a-github-app).
[^12]: GitHub Docs, [Validating webhook deliveries](https://docs.github.com/en/webhooks/using-webhooks/validating-webhook-deliveries).
[^13]: GitHub Docs, [Webhook events and payloads](https://docs.github.com/en/webhooks/webhook-events-and-payloads).
[^14]: GitHub Docs, [REST API rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) and [REST API best practices](https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api).
[^15]: GitHub Docs, [Choosing permissions for a GitHub App](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/choosing-permissions-for-a-github-app).
[^16]: GitHub Docs, [REST endpoints for GitHub App installations](https://docs.github.com/en/rest/apps/installations).
[^17]: Glean Docs, [GitHub Cloud connector](https://docs.glean.com/connectors/native/github/home). This is vendor documentation, used for its public description of permission and crawl architecture.
[^18]: Cerebras, [official blog index](https://www.cerebras.ai/blog) (listing “How We Built Our Knowledge Base,” July 15, 2026); [captured technical synopsis/transcript](https://zby.github.io/commonplace/sources/how-we-built-our-knowledge-base-2077822555159945507.ingest/); and CocoIndex, [codebase indexing example](https://cocoindex.io/docs-v0/examples/code_index). Cerebras's operational and adoption statements are self-reported.
[^19]: CocoIndex, [real-time codebase indexing reference implementation](https://github.com/cocoindex-io/realtime-codebase-indexing/blob/main/README.md).
[^20]: CocoIndex Code issue, [LMDB map-size failure around a 55k-file repo](https://github.com/cocoindex-io/cocoindex-code/issues/185).
[^21]: Sourcegraph Docs, [Writing a SCIP indexer](https://sourcegraph.com/docs/code-navigation/writing-an-indexer), [Precise code navigation](https://sourcegraph.com/docs/code-navigation/precise-code-navigation), and [Search indexing configuration](https://sourcegraph.com/docs/admin/search).
[^22]: GitHub Docs, [Copilot repository indexing](https://docs.github.com/en/copilot/concepts/context/repository-indexing), [Copilot Spaces](https://docs.github.com/en/copilot/concepts/context/spaces), and [Copilot Memory](https://docs.github.com/en/copilot/concepts/agents/copilot-memory).
[^23]: Port Docs, [Working with monorepos](https://docs.port.io/build-your-software-catalog/sync-data-to-catalog/git/working-with-monorepos).
