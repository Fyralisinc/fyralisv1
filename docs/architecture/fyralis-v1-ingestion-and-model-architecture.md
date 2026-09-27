# Fyralis V1 complete system architecture

- **Audience:** every engineer, technical lead, security reviewer, and operator working on Fyralis
- **Purpose:** explain the finished V1 product as one system, then show the gap between that system
  and the repository today
- **Last checked against the repository:** 2026-09-27
- **Product model:** customer-operated BYOC deployment; company content stays in the customer's
  environment unless the company explicitly authorizes an external model call

This is the architectural view of the product Fyralis V1 is intended to become. It is not organized
by historical implementation phases. Read sections 1 through 14 to understand how finished V1
works. Sections 15 through 18 cover deployment, scale, current status, and the path to completion.

Detailed contracts and gates remain in the
[production-readiness plan](../plans/fyralis-v1-ingestion-production-readiness-plan.md), the
[Phase 0 implementation map](../plans/fyralis-v1-ingestion-phase0-implementation-map.md), and the
[GitHub architecture record](../plans/fyralis-v1-github-ingestion-and-code-graph-plan.md). Current
code, migrations, tests, and accepted decisions override this explanatory document if they disagree.

## 1. What Fyralis V1 is

Fyralis is a continuously updated, evidence-grounded model of a company.

It reads company activity from systems such as Slack, Notion, Jira, and GitHub. It preserves the
original source material, converts it into a shared Evidence model, connects that Evidence to stable
company Objects, and uses a bounded reasoning process called Think to update the company's semantic
State. People and applications can then ask questions against that State while retaining citations
back to the source Evidence.

The core product loop is:

```text
observe company activity
        |
        v
preserve and normalize it
        |
        v
identify what people/projects/systems it belongs to
        |
        v
reason over bounded batches of authorized Evidence
        |
        v
update durable, cited company State
        |
        v
answer questions and reconcile later changes
```

Fyralis is not a search index with an LLM attached. Search is one supporting capability. The
canonical product is the combination of immutable Evidence, stable Objects, versioned State,
formation lineage, current authorization, and deterministic workflow history.

## 2. Finished V1 at a glance

```text
                           CUSTOMER CONTROL PLANE
       installations | source scopes | secrets | activation | retention
                                      |
                                      v
  +---------------------------- INGESTION PLANE -----------------------------+
  |                                                                          |
  | Slack   Notion   Jira   GitHub work                                      |
  |   \       |       |        /                                             |
  |    +--> live events + bounded backfill                                   |
  |                 |                                                        |
  |                 v                                                        |
  |       immutable raw S3 custody                                           |
  |                 |                                                        |
  |                 v                                                        |
  |           raw Kafka topics                                               |
  |                 |                                                        |
  |                 v                                                        |
  |       deterministic normalizers                                          |
  |                 |                                                        |
  |                 v                                                        |
  |       normalized Kafka topics                                            |
  |                 |                                                        |
  |                 v                                                        |
  |   Evidence append + pending-grounding receipt                            |
  |                 |                                                        |
  |                 v                                                        |
  |      Object grounding + current access                                   |
  |                 |                                                        |
  |                 v                                                        |
  |         READY_FOR_THINK routes                                           |
  +-----------------+--------------------------------------------------------+
                    |
                    v
  +--------------------------- SEMANTIC PLANE -------------------------------+
  | persisted batches -> frozen Retrieval -> Semantic Loop -> trusted        |
  | admission -> Object-local State/Memory -> reconciliation and Learning    |
  +-----------------+--------------------------------------------------------+
                    |
                    v
  +---------------------------- SERVING PLANE -------------------------------+
  | authorized search | cited answers | investigations | coverage reporting  |
  +---------------------------------------------------------------------------+

  +------------------------- DERIVED CONTEXT PLANE --------------------------+
  | Evidence embeddings                     GitHub exact code snapshots       |
  | Proposition embeddings                  CocoIndex chunks/minimal graph    |
  | lexical indexes                         optional code embeddings          |
  +------------------------- feeds Retrieval --------------------------------+
```

These planes are intentionally asynchronous. A model outage does not stop source capture. A slow
embedding build does not prevent lexical search. A large Repository does not stop Slack ingestion.
A historical backfill does not get to starve live events. Canonical data becomes durable before any
optional model or embedding work begins.

## 3. The data model

Understanding five records explains most of Fyralis.

### 3.1 Raw record

The exact bytes returned by a provider. Raw records are stored immutably in an S3-compatible object
store with their digest, source installation, resource scope, capture time, and provider request
lineage. They allow replay after parser changes and diagnosis without asking the provider again.

Kafka carries references to these objects, not large customer payloads.

### 3.2 NormalizedEnvelopeV1

A strict, deterministic transport record produced by a source normalizer. It gives downstream code
one versioned shape without erasing source-native IDs, revisions, timestamps, access context, and
raw custody references.

The envelope's tenant and source fields are assertions. The consumer reloads trusted installation
authority before accepting them. Unknown versions and fields are rejected rather than guessed.

### 3.3 Evidence

Evidence is the immutable canonical record of something Fyralis observed. Its identity is derived
from trusted tenant/source authority plus stable source identity and revision semantics. Volatile
transport facts such as Kafka offsets and raw object locations do not change Evidence meaning.

An edit creates a new Evidence revision. It never overwrites history. An initial current revision
normally creates an `ASSIMILATE` route; a later current revision creates a `RECONCILE` route. Exact
duplicates create neither a second Evidence row nor duplicate semantic work. Same identity with
different content is a conflict and is quarantined.

### 3.4 Object

An Object is a stable company entity: a Person, Project, Repository, System, Vendor, Team, or other
governed type. Exact provider references can resolve an Object. Names alone produce candidates and
may remain ambiguous.

Each source adapter provides a typed source-grounded primary Object claim. Examples are a Jira
Project, a Slack conversation, a Notion page/workspace relationship, or a GitHub Repository. Actors
are provenance and identity relationships; they are not automatically the subject of every signal.

### 3.5 State and Proposition

State is Fyralis's current understanding of an Object. Its durable semantic units are cited
Propositions with history, perspective, basis Evidence, corroboration, replacement, retirement, and
formation lineage. The model proposes changes, but trusted code validates and commits them.

Evidence remains what the company systems said. State is what Fyralis currently concludes from that
Evidence. Keeping them separate allows correction without rewriting history.

## 4. Customer onboarding and authority

In finished V1, the company deploys Fyralis in its own cloud or cluster. An operator then connects a
source using OAuth, a GitHub App installation, or another approved provider mechanism. Secret values
go directly into the customer's secret manager; Fyralis stores only secret references.

Fyralis-operated monitoring receives only the explicitly approved content-free health, version,
capacity, and failure statistics needed to support the deployment. It does not receive the
customer's raw records, Evidence text, code, State, prompts, or answers.

For each installation, the operator reviews discovered native resources and enables exact IDs:

```text
tenant
  -> provider installation
      -> installation generation
          -> allowed resource IDs
              -> enabled capability rows
```

A capability row is more precise than “Slack enabled.” Examples are Slack public channels, Slack
private channels, Slack DMs, Notion pages, Jira issue descriptions/comments, or GitHub pull requests.
Each row has its own access and lifecycle semantics.

Four controls remain independent:

1. source intake;
2. route readiness;
3. Think activation;
4. answer serving.

Rotating credentials or changing scope advances an installation generation. Work from an older
generation cannot silently complete under the new authority.

## 5. Source-to-Evidence ingestion

### 5.1 Live capture and backfill

Sources enter through webhooks where they are authoritative and complete enough, bounded polling,
or both. Historical backfill runs alongside live capture with a lower scheduling priority.

```text
live webhook/poll ----------------------+
                                         +--> same raw-custody boundary
historical range/page backfill ---------+
```

Each tenant/installation/resource-generation has one cursor or lease owner. Different tenants,
installations, resources, and provider pages can run concurrently. Provider rate limits slow only
the affected provider scope.

Live and backfill ranges can overlap. This is expected: deterministic source identity and Evidence
idempotency absorb duplicates. The cursor advances only after every record in the acquired page has
crossed durable raw custody.

### 5.2 Raw custody: S3 before cursor movement

For every provider page or webhook body, acquisition performs this order:

```text
provider bytes
  -> write immutable content-addressed S3 object
  -> publish raw Kafka reference and receive broker acknowledgement
  -> persist capture receipt
  -> advance provider cursor/checkpoint
```

If S3 or Kafka fails, the cursor does not advance. Retrying may upload or publish the same digest,
but it cannot create different canonical meaning. Raw bodies, credentials, and customer text stay
out of ordinary logs, metrics, Kafka headers, and metadata-only DLQs.

### 5.3 Deterministic normalization

The raw-normalizer consumes a raw Kafka reference, downloads the exact S3 object, verifies its
digest and authority, and invokes the source-specific normalizer.

Each raw input results in one of:

- one or more strict `NormalizedEnvelopeV1` records;
- an explicit lifecycle/control record;
- a retryable failure with the raw offset left uncommitted; or
- a metadata-only quarantined/DLQ outcome with a recovery pointer.

The raw Kafka offset commits only after every expected normalized/control/DLQ output has been
broker-confirmed. Normalization contains no LLM call.

### 5.4 Evidence coordination

The evidence-coordinator consumes a normalized record and:

1. reloads the installation, tenant, source instance, generation, resource scope, and selected
   descriptor from trusted storage;
2. rejects mismatched or stale envelope assertions;
3. invokes the registered pure source adapter;
4. produces stable `EvidenceCandidate` bytes and a typed primary Object claim;
5. derives or verifies the command ID from trusted authority;
6. appends through the one Evidence Ledger writer;
7. creates the guarded semantic route when revision rules require one;
8. stores one recoverable grounding/readiness work item and delivery receipt in the same durable
   handoff.

The normalized Kafka message may then be acknowledged with
`EVIDENCE_STORED_PENDING_GROUNDING`. This means custody is complete. It does not mean the record is
grounded, authorized, claimable, or processed by Think.

On duplicate delivery, the coordinator recomputes authority, command, and candidate digest and
resumes the same Evidence/work/receipt. It can repair a missing matching receipt after a crash, but
cannot create a second canonical effect. A mismatch is quarantined.

## 6. Grounding, access, and readiness

### 6.1 Object and actor resolution

Grounding resolves the trusted primary claim first, then exact actor references and literal text
mentions.

```text
source-native exact ID -> existing Object mapping -> resolved
known unique alias/name -> candidate set of one   -> resolved with recorded basis
unknown name           -> unresolved              -> do not guess
shared name            -> ambiguous               -> do not guess
```

A required unresolved primary Object parks the route. An incidental unresolved mention may be
retained without blocking, depending on policy. Model output never creates canonical identity merely
because a name sounds plausible.

Actor resolution lets Evidence from Slack, Jira, Notion, and GitHub refer to the same Person after
approved linking. It improves Retrieval and State continuity but is not allowed to collapse two
people from fuzzy similarity alone.

### 6.2 Current access is separate from immutable Evidence

Arrival-time access is preserved for audit, while current installation/resource/item/membership
heads control use now. Revocation does not delete or rewrite Evidence; it immediately denies normal
reads, Retrieval, prompts, route claims, and answer release.

The authorization evaluator is the only writer that can promote a route through:

```text
EVIDENCE_STORED_PENDING_GROUNDING
  -> grounding complete
  -> GROUNDING_COMPLETE_PENDING_AUTHORIZATION
  -> current access and lifecycle checks
  -> READY_FOR_THINK
```

Failure can instead lead to a typed parked or quarantined state. Jira issue moves/deletes, Project
removal, Slack membership changes, message deletion, Notion moves/removal, GitHub Repository access
loss, and installation-generation changes all update current authorization independently of the
immutable Evidence history.

## 7. Source-specific behavior

The middle of the pipeline is shared. A source contributes only installation policy, acquisition,
normalization, a pure Evidence adapter, its primary Object relationship, and its access/lifecycle
rules.

### 7.1 Slack

- Signals: messages, threads, replies, edits, deletions, and qualified file metadata/content.
- Primary Object: normally the conversation/channel; sender is actor provenance.
- Live path: Events API where qualified, with polling/backfill for history and recovery.
- Access: current workspace installation, channel membership/type, DM authority, and file access.
- Lifecycle: edits create revisions; deletion and membership loss change current use and schedule
  reconciliation.

Public channels, private channels, and DMs are separate capability rows. A bot/user token seeing a
channel once does not grant permanent access to its content.

### 7.2 Notion

- Signals: page/database records and their block/section revisions.
- Primary Object: the governed page, database, Project, or workspace relationship selected by the
  adapter contract.
- Capture: page plus complete paginated block topology and parent relationships.
- Access: current integration sharing and inherited page/database entitlements.
- Lifecycle: block deletion, page movement, removal, changed section boundaries, and disconnect.

Large pages are physically split into stable sections for storage and Retrieval. That is not Think
batching, and an ingest-time summary never replaces original custody or canonical Evidence.

### 7.3 Jira

- Signals: issue descriptions, comments, status/field revisions, and qualified lifecycle events.
- Primary Object: the owning Jira Project; issue identity is also preserved exactly.
- Capture: bounded JQL polling/backfill with pagination and overlap.
- Access: selected Project, installation generation, issue visibility, and current Project/item
  lifecycle.
- Lifecycle: issue edits, moves between Projects, deletion confirmation, and Project removal.

A `403`, `404`, or missing search result means access-or-existence unknown until authoritative
provider evidence distinguishes deletion from permission loss.

### 7.4 GitHub work

- Signals: issues, pull requests, comments, reviews, and narrow lifecycle projections.
- Primary Object: Repository.
- Capture: GitHub App installation authority plus bounded, incremental API reads.
- Access: selected Repository IDs and current installation access.
- Lifecycle: authored revisions, open/closed state, PR head changes, and Repository removal.

GitHub work records enter the same Evidence and Think path as Slack, Notion, and Jira. Code itself
uses the separate context path below.

## 8. GitHub code ingestion and the code graph

### 8.1 Why code is separate

Repository code is high-volume reference material. Treating every file or commit as canonical
Evidence would create enormous, low-value Think traffic and let implementation detail masquerade as
company activity. Therefore:

- GitHub issues, PRs, reviews, and comments are Evidence and can trigger Think;
- code snapshots are derived context that Retrieval can consult;
- code alone cannot justify a State write without canonical Evidence.

### 8.2 Initial Repository installation

For every selected Repository, the code-index owner resolves the exact default-branch commit and
materializes an immutable snapshot:

```text
Repository ID + exact commit
  -> file/blob inventory
  -> selected text/code blobs
  -> CocoIndex syntax-aware chunks
  -> minimal Fyralis graph
  -> immediately publish lexical generation
  -> optionally embed chunks
  -> publish hybrid generation only when complete
```

CocoIndex owns generic syntax-aware chunk extraction across its qualified built-in language profile.
Fyralis owns tenant/Repository/commit authority, generation identity, access, storage, graph edges,
ranking, and promotion. Optional Python/Rust/Go enrichment adds stronger symbol boundaries, but V1
does not require language-specific analyzers for every language.

### 8.3 The V1 code graph

The graph is intentionally small:

```text
Repository
  -> exact commit generation
      -> file
          -> chunk 1 <-> chunk 2 <-> chunk 3
          -> known symbols -> defining chunk
```

Its main nodes are Repository, generation, file, chunk, and optionally symbol. Its main edges are
containment, previous/next chunk, and symbol-to-chunk. This graph answers:

- which exact Repository and commit produced an excerpt;
- which file contains it;
- what code immediately surrounds it;
- which qualified symbol owns it;
- whether the result belongs to the default snapshot or a PR overlay.

V1 does not claim a complete cross-file call graph or impact-analysis graph. SCIP and persistent
language servers are not required for V1. They remain possible later enrichments if measured
retrieval failures justify their complexity.

### 8.4 Updates, branches, and pull requests

Fyralis maintains the current authorized default-branch snapshot, not every branch in the company.
A new default commit creates a new immutable generation; unchanged blobs can reuse extraction and
embedding results. The old active generation remains usable until the replacement is complete.

An open pull request receives a small exact head overlay for changed files:

```text
effective PR view
  = default snapshot
  - default versions of changed paths
  + exact PR-head versions of changed paths
```

This lets a PR discussion retrieve the code being reviewed instead of stale default-branch code.
Closing the PR retires overlay access. If merged, a later exact default commit becomes the new base.
Unrelated branches are fetched only if a future explicit product capability requires them.

### 8.5 Code embeddings

Lexical and exact-symbol search become available as soon as the graph publishes. Optional chunk
embeddings build asynchronously under a pinned model digest. Vectors are content-addressed and
checkpointed; failed or partial builds never replace the active generation.

The current qualified local path uses 768-dimensional Jina code embeddings. Finished V1 keeps the
interface but may use a separately qualified accelerator-backed deployment. Embeddings improve
paraphrase search; they do not replace lexical search for identifiers, errors, paths, or symbols.

## 9. Retrieval

Retrieval is trusted application code that selects bounded context. The model may describe what it
needs, but it cannot choose another tenant, Repository, branch, principal, or unrestricted query.

### 9.1 Non-code Retrieval

A Think or answer run begins with mandatory context: trigger Evidence, grounded Objects, relevant
current State, and reconciliation coverage. It can then search through:

1. exact issued handles and source references;
2. Object, actor, source, and temporal postings;
3. lexical matching over Evidence and Propositions;
4. optional Evidence/Proposition vector similarity;
5. currentness, authorization, and frozen-cutoff filters;
6. deterministic rank fusion and bounded hydration.

The existing non-code vector contract uses immutable 512-dimensional generations. A generation
pins the model and canonical cutoff. Incomplete generations are not query-visible.

### 9.2 Code Retrieval

Code Search is available only when issued GitHub Evidence identifies an authorized Repository or
open PR view. If one batch contains signals from several Repositories, each Evidence handle carries
its own source/Repository binding. The model's search need is evaluated separately inside those
trusted scopes and the bounded results are fused.

```text
model need + issued Evidence handles
  -> derive allowed Repository/commit/PR views
  -> lexical candidates
  -> exact-symbol candidates where available
  -> optional semantic-vector candidates
  -> reject conflicting content for one node identity
  -> deterministic rank fusion
  -> add bounded adjacent/containing chunks
  -> return path, exact commit, lines, digest, and provenance
```

Example: a PR says “add retry limits.” Lexical search may find `retry`, exact-symbol search may find
`QualificationRetryPolicy`, and semantic search may find backoff code described with different
words. Structural expansion adds the surrounding guard or configuration declaration. The model
receives the actual bounded excerpt, not merely an embedding result.

### 9.3 Search within a model run

When the model requests more context, the semantic run does not lose its identity. Fyralis validates
the request, executes Retrieval, journals the returned handles, and continues the same logical run.
The transport may require another physical model call, but authority, budgets, frozen snapshot, and
final admission remain those of the original run.

## 10. Batching and Think

Only `READY_FOR_THINK` routes can enter semantic work.

### 10.1 Persistent batch formation

Assimilation routes are grouped using the existing fixed-count V1 batching policy. The exact ordered
member set is persisted before Retrieval or model calls. The final partial batch is processed only
during an explicit drain. Ingestion does not invent another batching system and does not batch raw
provider payloads into model prompts.

Reconciliation work is formed from exact affected Evidence/State scopes rather than pretending a
new revision is an unrelated initial event.

### 10.2 Semantic Loop

For each persisted batch:

```text
claim route/batch under tenant lease
  -> freeze authority and Retrieval cutoff
  -> load every mandatory Evidence member
  -> load Objects and current State
  -> call the selected model with bounded contracts
  -> optionally satisfy bounded Search needs
  -> receive proposed remember/replace/retire/support operations
  -> recheck current Evidence, access, Objects, and State versions
  -> atomically admit valid operations or reject the complete draft
  -> acknowledge workflow work only after durable outcome
```

The LLM interprets meaning. Trusted code controls identity, visibility, citations, currentness,
version preconditions, operation limits, and atomic writes. Source text is escaped as untrusted
content. Invalid handles or stale inputs fail closed; a bounded repair turn may be allowed.

### 10.3 What happens after Think

An admitted initial run updates Object-local State and its Proposition history. A later source
revision, Object merge, binding correction, or lifecycle change schedules reconciliation. The
reconciliation worker reloads affected lineage and corrects or retires semantic consequences
without deleting the original Evidence.

Scientific Learning is a separate, lower-priority process over settled State histories. It seeks
higher-order patterns and hypotheses; it does not run for every signal and cannot bypass trusted
admission.

Investigations preserve bounded open questions and their supporting context. Question answering is
read-only: it freezes authorized State/Evidence, retrieves context, reports coverage, rechecks access
and citations immediately before release, and writes no canonical belief merely because it answered
a question.

### 10.4 One complete multi-source example

Suppose Atlas is delayed because a service becomes unstable:

1. A Slack thread records the team discussing intermittent timeouts.
2. A Jira issue assigns the incident to the Atlas Project.
3. A Notion decision page records that launch depends on a retry-policy change.
4. A GitHub pull request claims to add bounded retries and changes two files.

All four sources capture concurrently. Their work records become separate immutable Evidence and
ground to the same Project/System/Repository relationships. The GitHub default snapshot and PR-head
overlay update through the code-index lane without turning every changed chunk into Evidence.

The ready Evidence routes enter one or more persisted assimilation batches. Retrieval supplies the
mandatory Slack/Jira/Notion/GitHub Evidence and current Atlas State. If the model needs to understand
the claimed retry change, it asks for code context using the issued pull-request Evidence handle.
Trusted code selects that PR's exact Repository and head overlay, then returns the relevant policy
and call-site chunks with commit/line provenance.

The model may propose a cited State update such as “Atlas launch is blocked pending validation of
the bounded retry change.” Trusted admission checks that the source Evidence, Objects, PR view,
access, citations, and prior State versions are still current before committing it.

Later, the PR closes and the Jira issue records a successful validation. Those newer Evidence heads
produce reconciliation work. Fyralis revisits the affected State and may replace the blocker with a
cited conclusion that the retry dependency is resolved. A future answer about the launch reads the
current Proposition, can show its history, and cites the underlying company records. If access to
the Slack thread is revoked, that Evidence immediately disappears from ordinary Retrieval and
answers while reconciliation repairs any semantic consequence that can no longer be supported.

## 11. How the system runs in parallel

Finished V1 is a set of independently progressing durable queues, not one sequential pipeline.

```text
SOURCE WORK
  Slack live ---------+
  Notion live --------+--> raw capture --> normalize --> Evidence --> grounding
  Jira live ----------+                                          |
  GitHub work --------+                                          v
  all backfills ------+-------------------------------> readiness routes

DERIVED WORK
  Evidence cutoff --> signal embeddings --------------------+
  GitHub commit --> chunks/graph --> optional vectors -------+--> Retrieval

SEMANTIC WORK
  ready assimilation batches --> Think --> State ------------+
  reconciliation scopes ------> Think --> corrected State ----+--> answers
  settled histories ----------> Scientific Learning ----------+
```

### 11.1 Safe concurrency and required serialization

| Work | Runs concurrently across | Must serialize or fence by |
| --- | --- | --- |
| Acquisition | tenants, installations, resources | installation/resource/generation cursor |
| Raw upload and publish | pages and objects | one page receipt before cursor advance |
| Normalization | Kafka partitions and raw objects | deterministic output identity and offset |
| Evidence append | different source items | tenant/source/item revision head |
| Grounding | Evidence work items | exact Object/source-reference uniqueness |
| Authorization | different scopes | ordered installation/resource/item head |
| Evidence embeddings | tenants and batches | tenant/model generation promotion |
| Code extraction | Repositories and unchanged blobs | Repository/role/generation head |
| Code embeddings | Repositories and batches | model capacity and complete promotion |
| Assimilation | tenants and persisted batches | tenant formation lease and member set |
| Reconciliation | independent affected scopes | exact target generation and admission fence |
| Answers | requests | frozen snapshot and final authorization recheck |

### 11.2 Priority and backpressure

The scheduler prioritizes:

1. access revocation and lifecycle denies;
2. live capture;
3. durable Evidence custody and recovery;
4. grounding/readiness for live work;
5. reconciliation;
6. bounded Think;
7. historical backfill;
8. rebuildable embeddings and code enrichment;
9. Scientific Learning and offline evaluation.

Every shared queue has per-tenant quotas. A large monorepo or multi-year Slack backfill cannot starve
another tenant or block revocation. Backpressure pauses lower-priority producers; it never silently
drops accepted work.

### 11.3 Failure isolation

- If a connector fails, only that source falls behind.
- If Kafka or S3 fails, acquisition stops before moving its cursor.
- If normalization fails, raw custody remains replayable.
- If grounding fails, Evidence remains durable and pending.
- If embeddings fail, exact and lexical Retrieval remain available.
- If GitHub indexing fails, the previous authorized graph remains active.
- If the model fails, ready work waits while ingestion continues.
- If answering is unavailable, canonical ingestion and State maintenance continue.

## 12. Storage and ownership

| Store | Owns | Does not own |
| --- | --- | --- |
| PostgreSQL | installations, descriptors, Evidence, Objects, bindings, access heads, routes, batches, journals, State/Memory, index metadata | original large provider bodies |
| S3-compatible storage | immutable raw provider objects and exact large source/code custody artifacts | semantic authority or route state |
| Kafka-compatible broker | recoverable stage-to-stage delivery and partitioned backpressure | canonical truth or large retained content |
| pgvector/derived index tables | rebuildable Evidence/Proposition/code vectors and active generation heads | canonical meaning |
| code-index scratch/cache | exact checkout materialization and content-addressed extraction/embedding cache | long-term source authority |

PostgreSQL is the transactional source of truth after normalization. Kafka is transport, S3 is raw
custody, and vector/code indexes are derived products. Deleting and rebuilding a derived index must
not change canonical Evidence or State.

## 13. Reliability, security, and operations

### 13.1 Delivery guarantees

The system is at-least-once at transport boundaries and exactly-once in canonical effect through
deterministic identities, PostgreSQL constraints, transactions, receipts, and compare-and-set heads.
It does not depend on a distributed exactly-once claim from every provider and broker.

Every accepted input is durably completed, visibly retrying with its offset uncommitted, or placed
in a typed recoverable quarantine/DLQ. There are no silent drops.

### 13.2 Tenant and access isolation

Isolation exists at multiple layers:

- installation and resource authority;
- Kafka topics/keys, quotas, and ACLs;
- S3 tenant prefixes and IAM;
- PostgreSQL roles and row-level security;
- tenant-scoped IDs, queries, queues, and generation heads;
- Retrieval principal and current access filters;
- prompt construction and final answer release.

An application filter alone is not sufficient. Cross-tenant denial is tested using production-shaped
database and runtime identities.

### 13.3 Observability

Content-free telemetry connects capture, raw object, Kafka delivery, command, Evidence, route,
batch, semantic run, State commit, and answer. Operators need dashboards for:

- provider cursors, rate limits, capture lag, and oldest unacquired time;
- S3/Kafka/cursor parity and partition lag;
- normalization, DLQ, quarantine, and redrive counts;
- pending-grounding and pending-authorization age;
- ready routes, batches, model calls, tokens, latency, and repair outcomes;
- index generation progress, coverage, cache reuse, resource use, and freshness;
- reconciliation coverage and stale-State cleanup;
- backup, restore, RPO, and RTO evidence.

Telemetry must not contain credentials, raw bodies, messages, document text, issue descriptions, or
code excerpts.

### 13.4 Release and recovery

V1 ships as one versioned image and chart with separate process roles. Migrations expand before new
writers, consumers support compatible versions before producers switch, and old compatibility paths
are removed only after queues drain. Releases bind image, wheel, migrations, chart, SBOM, scan, and
signature.

PostgreSQL has HA/PITR and tested restore. S3 has encryption, versioning/immutability and retention.
Kafka has replicated durable topics and replay windows. Recovery proves canonical parity, not merely
that processes restart.

## 14. Runtime topology

### 14.1 Repository and package boundaries

Fyralis remains a modular monolith: one codebase and release, with enforced internal dependency
direction and separately runnable roles.

```text
foundation -> evidence -> objects -> memory -> retrieval -> semantic_loop
  -> workflows -> answering -> app
```

- `foundation` owns IDs, time, access primitives, and shared contracts.
- `evidence` owns canonical Evidence, revision policy, heads, receipts, and semantic routes.
- `objects` owns company identity, source references, aliases, bindings, and merge/correction
  lineage.
- `memory` owns Propositions and atomic State history.
- `retrieval` owns frozen, authorized context selection and derived signal-vector generations.
- `semantic_loop` owns bounded model interaction and trusted proposal admission.
- `workflows` owns persisted batching, assimilation, reconciliation, investigations, and recovery.
- `answering` owns read-only cited answer construction and coverage checks.
- `ingestion` owns normalized wire contracts, trusted command derivation, and pure source adapters;
  it imports only public Foundation and Evidence contracts.
- `connectors` owns provider clients, capture, source normalization, and transport-facing connector
  behavior. It cannot write canonical Evidence directly.
- `code_index` owns source-independent code chunk/graph generations and Retrieval surfaces; GitHub
  supplies exact Repository/commit custody through the connector/application boundary.
- `providers` implements model transports without owning semantic authority.
- `app` is the only composition root allowed to assemble all packages and infrastructure.

Machine-readable dependency rules and donor-import guards enforce these boundaries. Adding a source
extends `connectors.<source>` and `ingestion.<source>` plus application registration; it should not
introduce imports back from canonical/model packages into provider code.

### 14.2 Process roles

The accepted core roles are:

| Role | Responsibility |
| --- | --- |
| `webhook-api` | verify, authorize, and capture provider callbacks |
| `poll-backfill` | bounded polling, history, leases, and cursors |
| `raw-normalizer` | verify raw custody and emit normalized/control/DLQ records |
| `evidence-coordinator` | trusted adapter dispatch, Evidence append, receipts, authorization coordination |
| `identity-repair-redrive` | grounding, correction, parked work, and redrive |
| `assimilation` | initial-Evidence batching and Think |
| `reconciliation` | revision/identity/access consequence correction and Think |

Finished V1 also requires independently scheduled derived-index work. It can use two logical job
classes—signal Retrieval indexing and GitHub code indexing—even if a small deployment places them on
one physical worker pool. They must have separate queues, limits, receipts, cancellation, and
readiness because their CPU/RAM/accelerator behavior is unlike source polling or Think.

One image does not mean one process. Every role has independent replicas, service account, database
grants, network policy, resource limits, health semantics, and kill switch.

## 15. Hardware and capacity

There is no universal Fyralis machine size. Source history, attachment volume, Repository size,
retention, desired backfill time, embedding choice, and model latency dominate capacity. The figures
below are starting points that must be replaced by a representative load/soak result.

### 15.1 Measurements already observed

- A 926-file retained Repository tree with 885 selected files and 5,555 chunks built its CocoIndex
  lexical graph in about 28 seconds at roughly 764 MB peak RSS.
- Embedding those 5,555 chunks on the recorded four-core CPU took about 56 minutes and roughly
  2.12 GB RSS. A larger Go run exceeded 60 minutes near 3.81 GB without publication.
- The retained private V1 snapshot produced 33,667 chunks, 7,632 symbols, and 121,223 edges from
  2,324 selected files.
- A Jira owner-sandbox imported 11,301 observations, while sequential trial grounding took roughly
  49 minutes. Database grounding writes, not provider acquisition, were the measured bottleneck.

These measurements justify lexical-first code availability, background embeddings, separate index
resources, and batched/concurrent grounding. They are not production throughput guarantees.

### 15.2 Starting deployment envelopes

| Environment | Application workers | PostgreSQL | Indexing | Intended workload |
| --- | --- | --- | --- | --- |
| Qualification/pilot | 12–24 total vCPU, 48–96 GB RAM across at least three nodes | 8 vCPU, 32 GB RAM, 500 GB fast SSD | isolated 16 vCPU/64 GB worker; vectors optional | one company, bounded history and Think concurrency |
| Medium-company starting point | three nodes, each 8–16 vCPU and 32–64 GB RAM | 16–32 vCPU, 64–128 GB RAM, 1–4 TB fast SSD plus PITR | 32 vCPU/128 GB scratch-capable pool; optional qualified 16–48 GB VRAM worker | multi-year Slack/Notion/Jira and tens of Repositories |
| Large/monorepo | benchmark-derived only | workload-specific read/write and partitioning plan | multiple Repository workers and qualified accelerators | requires company-shaped load, recovery, and cost proof |

Kafka and S3 are assumed managed or separately operated. If Think calls an external model API,
Fyralis needs no inference GPU. A self-hosted LLM is a separate cluster and capacity plan. Embedding
GPU capacity is optional: lexical search remains usable while vector generations build.

### 15.3 Capacity drivers

```text
raw storage = captured bytes/day * retention * version/replication overhead

Kafka storage = peak bytes/second * topic retention * replication factor

database = Evidence + Object/binding history + routes/journals + State/Memory
           + active index metadata/vectors + operational headroom

Think throughput = batches/hour * physical model calls/batch * provider latency

backfill duration = max(provider limits,
                        raw/normalization throughput,
                        Evidence+grounding database throughput,
                        optional index throughput)
```

A 512-float signal vector is about 2 KiB and a 768-float code vector about 3 KiB before database and
ANN-index overhead. Millions of chunks are feasible only with measured index/storage growth,
retention, and rebuild strategy. Raw files and Notion attachments may dominate S3 capacity.

“Runs smoothly” means live latency stays inside target during backfill, queues drain after outages,
revocation work wins priority, no tenant starves another, PostgreSQL stays below connection/IOPS/lock
saturation, lexical search survives embedding work, and recovery meets approved RPO/RTO.

## 16. Current repository status

### 16.1 Complete or substantially implemented

- strict `NormalizedEnvelopeV1`, deterministic wire encoding, stable Evidence canonicalization, and
  trusted command derivation;
- immutable PostgreSQL Evidence Ledger, revision/head/conflict behavior, and guarded semantic routes;
- Object Registry, exact source identities, aliases, bindings, correction, and merge lineage;
- State-first Semantic Loop, trusted admission, durable journals, batching, assimilation,
  reconciliation, investigations, Scientific Learning contracts, and cited answering;
- deterministic canonical Retrieval and optional generation-pinned Evidence/Proposition vectors;
- local release image, migration, chart, process-role, backup, and restore contracts;
- source-neutral custody/normalization ports and provider-free S3/Kafka semantics using memory fakes;
- trial/company-test acquisition-to-Think paths for Slack, Notion, and Jira;
- functionally complete GitHub V1 company-test path: GitHub App authority, work Evidence,
  incremental refresh, exact snapshots, CocoIndex chunks, minimal graph, PR overlays, V2 Search,
  optional vectors, and code-only refresh;
- substantial replay, failure, lifecycle, resource, scale, and bounded live-sandbox evidence.

This is enough for controlled company tests. It is not an end-to-end production ingestion system.

### 16.2 Still required for finished V1

- real Kafka and S3 adapters, durable topics/buckets, persistent leases, cursors, and offsets;
- runnable deployment composition behind the existing process-role commands;
- managed OAuth/App onboarding and production secret-manager integration;
- source-neutral registry connecting every normalizer/adapter to durable transport;
- durable grounding claims, repair/redrive, and higher-throughput database execution;
- current installation/resource/item access overlays and full PostgreSQL RLS isolation;
- deployed job ownership for signal embeddings and GitHub code indexing;
- representative qualification of the selected production embedding runtime;
- Slack edits/deletes/files plus separate public/private/DM authorization certification;
- Notion page/block revision, movement, removal, inherited-access, and reconciliation certification;
- Jira moves/deletes/Project removal/history/rate/access qualification on a consenting pilot;
- GitHub production webhook/scheduling/custody/access reconciliation and company-scale index proof;
- content-free production telemetry, SLOs, retention/purge, PITR, disaster recovery, and on-call
  runbooks;
- signed publication and target-cluster IAM, network, DNS, admission, and recovery proof;
- source-by-source shadow runs, bounded canaries, and explicit Think/serving activation.

## 17. How to finish V1

The fastest safe path is to complete one shared production backbone and then move existing sources
onto it. Building a separate production pipeline for each source would duplicate the hardest parts:
custody, idempotency, grounding, revocation, recovery, and operations.

### Step 1: freeze the operating choices

Choose the supported BYOC Kafka-compatible broker, S3-compatible store, local reference stack,
secret-manager contract, production embedding runtime, and physical placement of the two derived-
index job classes. Define the first consenting pilot capability row and its actual SLO/RPO/RTO.

### Step 2: complete the durable backbone

Implement real S3/Kafka custody, persistent installation/resource leases and cursors, raw
normalization topics, normalized consumer receipts, DLQs, redrive, and runnable role composition.
Prove crash recovery and the three acknowledgement boundaries before connecting another live source.

### Step 3: complete grounding and current authorization

Persist typed primary claims and grounding work; improve grounding throughput using bounded
concurrency/bulk reads and writes; implement installation/resource/item lifecycle heads, revocation
propagation, and RLS. This is the gate that turns durable Evidence into safely claimable routes.

### Step 4: operationalize derived context

Give Evidence embeddings and GitHub code indexing durable queues, ownership, cancellation, retry,
resource limits, generation promotion, retention, and telemetry. Keep lexical-first availability and
make vectors optional until the selected runtime passes representative cost/latency/quality gates.

### Step 5: prove one complete reference source

Jira remains a useful structured reference because Projects, issues, revisions, comments, moves,
and access changes exercise the shared contracts. Run provider-free load/failure proof, then a
consenting-company shadow with Think off. A different first source can be selected, but it must pass
the same custody, grounding, authorization, recovery, and operations gates.

### Step 6: promote the existing sources

Move GitHub work/code, Slack public channels, Slack private/DM rows, and Notion documents onto the
same backbone. Promote capability rows separately; do not claim an entire provider supported because
one access class passed.

### Step 7: qualify production operation and activate gradually

Run sustained peak-plus-headroom load, dependency outage, backlog recovery, backup/restore, upgrade,
rollback, retention/purge, and cross-tenant denial exercises. Then shadow real data, run a bounded
canary, and enable source intake, route release, Think, and answers independently for exact scopes.

Work that can happen in parallel without creating competing architectures:

- transport/storage and deployment composition;
- provider fixture parity and source lifecycle tests;
- grounding/access schema and denial tests;
- code/signal index worker qualification;
- observability, load harnesses, and recovery automation.

Integration remains ordered: custody before acknowledgement, grounding before authorization,
authorization before route claim, and explicit approval before Think or answer serving.

## 18. Finished-V1 definition of done

Fyralis V1 is complete when every enabled source capability has, in one released deployment:

- trusted installation authority and managed secrets;
- bounded live and backfill acquisition;
- immutable raw custody and broker-confirmed handoffs;
- deterministic normalized records and recoverable DLQs;
- canonical Evidence with exact revision/idempotency behavior;
- required Object and actor grounding with correction paths;
- current authorization and lifecycle enforcement at every exposure point;
- rebuildable lexical/vector/code indexes with measured resource bounds;
- durable batches, Retrieval, Semantic Loop, admission, State, and reconciliation;
- cited answer release under current access;
- tenant isolation across PostgreSQL, Kafka, S3, workers, Retrieval, prompts, and answers;
- privacy-safe telemetry, backup/PITR, recovery, on-call ownership, and approved SLO/RPO/RTO;
- deterministic replay, sustained load, provider shadow, bounded canary, rollback, and kill switches;
- an exact signed release qualified on the target customer-operated environment;
- separate explicit activation for source intake, route release, Think, and serving.

Once this backbone exists, adding a new source should be a bounded provider project: installation and
scope discovery, a read-only client, deterministic normalizer, pure Evidence adapter, primary Object
relationship, access/lifecycle policy, fixtures, and qualification. It should not require another
Evidence store, another Think architecture, or another company brain.
