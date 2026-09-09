# Fyralis V1 expedited Jira trial integration plan

- **Date:** 2026-09-07
- **Status:** accepted for local/provider-free implementation one JIRA-T boundary at a time;
  credentials, company data, model egress, live Think, deployment, and production remain gated
- **Priority:** supersedes production-ingestion hardening as the next workstream until the Jira
  tester handoff gate is complete
- **Target:** Jira Cloud REST API v3 only
- **Authentication for this trial:** Atlassian account email plus API token, entered interactively
  and stored in the existing encrypted local trial vault
- **Production relationship:** temporary trial integration; it does not weaken or complete the
  governing production-readiness gates

## 1. Objective

Add Jira to the same practical tester workflow already available for Slack and Notion:

```text
enter credential
-> discover visible resources
-> select and activate exact scope
-> capture all selected data read-only
-> seal raw custody
-> normalize deterministically
-> import canonical Evidence
-> resolve source Projects, issues, and actors exactly
-> run exact Think preflight
-> run provider-free proof
-> optionally run a deliberately acknowledged live Think batch/drain
```

The target quality is comparable to the Slack/Notion trial lane:

- credentials never appear in configuration, commands, logs, or receipts;
- scope is discovered and explicitly selected, not typed blindly;
- acquisition is bounded, resumable, paced, and content-addressed;
- normalization is strict, versioned, replayable, and independently sealed;
- canonical import is deterministic and restart-safe;
- every routed Evidence item has exact source-container grounding before Think;
- actors use exact Jira account IDs, not name or email guesses;
- a content-free preflight freezes exact batches and the maximum model-call/token exposure;
- provider-free and live-provider claims remain clearly separate.

This is an expedited integration, not production Jira readiness. It deliberately reuses the trial
lane for speed while preserving the existing production Jira contracts for later hardening.

## 2. Why this is the fastest reliable path

The repository already has most of the difficult primitives:

- a strict Jira installation and Basic API-token contract;
- a bounded read-only Jira client, pagination, retry, timeout, rate-limit, and safe diagnostics;
- sanitized mock Jira responses and provider-free acquisition tests;
- deterministic Jira ADF-to-normalized-envelope code;
- the approved pure Jira normalized-envelope-to-`EvidenceCandidate` adapter;
- trusted command derivation and the reserved `source_primary_*` namespace;
- content-addressed local trial raw custody, checkpoints, capture sealing, and spool sealing;
- an encrypted local credential vault and handoff doctor;
- deterministic canonical import, exact source-reference Object binding, and actor binding;
- exact Think preflight, fixed-count batching, scripted drain, live drain, replay, and receipts.

Building production Kafka, S3, authorization overlays, RLS, and readiness promotion first would not
materially improve the immediate Jira model-layer test. Building a completely separate Jira script
would be faster for a first API response but would lose the custody, replay, grounding, and Think
quality already proven for Slack/Notion.

The recommended compromise is one explicitly temporary Jira trial adapter that reuses existing
Jira canonical semantics and the sealed trial framework. Later production work replaces only the
trial custody/onboarding/composition, not Jira source identity or Evidence meaning.

## 3. Current Jira baseline

### Implemented and reusable

| Capability | Current location | Present limitation |
| --- | --- | --- |
| Installation/auth contract | `connectors/jira/types.py` | Base URL is deliberately loopback-only |
| Jira client | `connectors/jira/client.py` | Provider-free search shape; issue descriptions only |
| Poller and state | `connectors/jira/poller.py`, `state.py` | Process-memory qualification, not trial file custody |
| Raw-custody ports | `connectors/runtime/custody.py` | Memory-backed local proof, not the sealed trial lane |
| Jira normalizer | `connectors/jira/normalizer.py` | Narrow ADF paragraphs; no comments or richer issue fields |
| Normalized wire | `ingestion/types.py`, `wire.py` | Suitable for Jira issue snapshots |
| Pure adapter | `ingestion/jira.py` | Ticket snapshots only; no I/O or grounding persistence |
| Evidence coordinator | `ingestion/coordinator.py` | Jira-specific local proof; routes intentionally unclaimable |

### Slack/Notion trial components to reuse

| Capability | Current location |
| --- | --- |
| Raw files, receipts, checkpoints and sealing | `connectors/runtime/trial_files.py` |
| Deterministic sealed spool | `connectors/runtime/trial_spool.py` |
| Credential vault | `app/trial_onboarding_oauth.py` |
| Discovery/configuration/handoff doctor | `app/trial_onboarding.py`, `scripts/run_company_trial_handoff.py` |
| Canonical import and grounding | `app/source_trial.py` |
| Think planning and drains | `app/source_trial.py`, `scripts/run_source_trial.py` |

## 4. Current Jira Cloud provider facts

The plan was checked against Atlassian's current Jira Cloud REST API v3 documentation on
2026-09-07:

- [project search](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-projects/)
  returns only Projects visible under the calling user's permissions and is paginated;
- [enhanced JQL issue search](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issue-search/)
  supports token-based pagination and notes that recent updates can be eventually consistent;
- [issue comments](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issue-comments/)
  are separately paginated and respect project, issue-security, and comment-visibility permissions;
- [REST API v3](https://developer.atlassian.com/cloud/jira/platform/rest/v3/intro) represents issue
  descriptions and comment bodies as Atlassian Document Format and enforces pagination whose page
  limits may vary;
- [Basic authentication with API tokens](https://developer.atlassian.com/cloud/jira/service-desk/basic-auth-for-rest-apis/)
  uses an Atlassian account email plus API token and receives the same visibility restrictions as
  that user. Atlassian recommends OAuth 2.0 for a distributable integration.

Consequences for this trial:

- the first integration is Jira Cloud only, not Jira Data Center;
- the tester's account defines the visible snapshot;
- API-token authentication is acceptable only for the controlled manual trial/handoff;
- production/distributable Jira onboarding must later use one Fyralis-owned OAuth 2.0 integration;
- restricted comments are excluded and counted unless their access can be represented safely;
- absence, `403`, or `404` is never interpreted as deletion;
- incremental polling overlaps the prior high-water mark because enhanced search can be eventually
  consistent.

## 5. Trial scope

### Required content

The comparable-quality Jira slice includes:

1. visible Projects selected by immutable Project ID;
2. visible issue snapshots in those Projects;
3. standard issue fields:
   - immutable issue ID and mutable issue key;
   - summary;
   - description;
   - issue type;
   - status and status category;
   - priority when visible;
   - labels;
   - created and updated timestamps;
   - reporter and assignee account IDs/display labels when visible;
4. all visible ordinary comments, paginated separately;
5. comment ID, body, created/updated timestamps, containing issue/Project identity, and author
   account ID/display label when Jira supplies one;
6. source locators back to the Jira issue/comment;
7. explicit skip/truncation accounting.

### Explicitly deferred from the first integration

- attachments and attachment contents;
- worklogs and time-tracking history;
- changelog reconstruction and every historical issue revision;
- boards, sprints, epics, releases, and Jira Product Discovery-specific fields;
- arbitrary custom fields;
- comment or issue visibility that cannot be represented as tenant-wide trial access;
- author email retrieval or email-based identity merging;
- Jira writeback, transitions, comments, webhooks, or administration;
- Jira Data Center;
- OAuth/Marketplace installation;
- continuous synchronization and access revocation after the sealed snapshot;
- production Kafka/S3, current authorization overlays, RLS, or `READY_FOR_THINK` promotion.

Deferred content is recorded in receipts or the handoff report; it is never silently treated as
captured.

## 6. Identity and semantic shape

### 6.1 Project

Every selected Jira Project becomes one `ObjectKind.PROJECT` with exact source reference:

```text
source instance + jira.project.id + immutable Project ID
```

Every Jira Evidence record binds to that Project before Think. Project display name and key are
aliases/presentation, never identity.

### 6.2 Issue

Every issue becomes one source-scoped `ObjectKind.OTHER` with exact source reference:

```text
source instance + jira.issue.id + immutable issue ID
```

Issue key and summary are presentation/aliases. A key rename does not create a new issue Object.
Issue Evidence and its comments bind to both the Project and issue Object so State can accumulate at
the appropriate scopes without relying on repeated free-text matching.

### 6.3 Actors

Every visible Jira user becomes `ObjectKind.PERSON` using:

```text
source instance + jira.user.account_id + Atlassian accountId
```

Comment authors bind to their comment Evidence when Jira supplies an author. An unrestricted
comment whose provider response contains `author: null` remains comment Evidence with exact Project
and issue grounding but no invented Person or actor binding. Reporter and assignee relationships
are recorded separately in trial normalization/import receipts and exposed in Evidence text only
through an explicit structured header. No cross-source Slack/Notion/Jira Person merge occurs during
this workstream.

### 6.4 Primary Object

The existing trusted Jira relationship remains authoritative:

```text
issue/comment belongs to Project identified by jira.project.id
```

The trial path also binds the issue Object as an exact secondary source relationship. Neither
relationship depends on the Project or issue name appearing naturally in user-authored text. For
the temporary trial importer, a deterministic labeled header makes the exact identifiers and
display labels visible and bindable without pretending they were part of the original body.

### 6.5 Evidence records

Use separate Evidence for:

- one current issue snapshot; and
- each current visible comment.

This preserves commenter authorship, comment revision identity, retrieval granularity, and model
context control. Combining every comment into one giant issue record would hide actor provenance,
amplify revisions, and create poor large-issue behavior.

## 7. Versioning approach

Do not widen `NormalizedObservationV1`, whose Slack/Notion wire meaning is already sealed.

Add a trial `NormalizedObservationV2` reader/writer that:

- reads historical V1 Slack/Notion observations unchanged;
- adds strict `jira_issue` and `jira_comment` payload variants;
- adds Jira Project containers and exact secondary source references;
- preserves deterministic NFC/timestamp/map ordering rules;
- rejects unknown versions, fields, payload/source mismatches, and reserved attributes;
- produces immutable Jira V2 fixtures.

Add a V2 spool manifest or an equivalent version-dispatch field without changing historical V1
bytes. Existing Slack/Notion producers may continue writing V1 until a separate cleanup decision.

The Jira trial adapter must have differential tests proving that the issue record's stable source
identity, revision, Project claim, access, and candidate semantics agree with the approved
`NormalizedEnvelopeV1` Jira adapter wherever the contracts overlap. Trial-only labeled context and
comment records must be explicit differences.

## 8. End-to-end design

### 8.1 Credential entry

Extend the existing hidden-input credential command with `jira`:

```text
required interactive values:
  Jira Cloud site URL       example: https://company.atlassian.net
  Atlassian account email
  Jira API token            hidden input
```

The API token is stored in the existing GPG-encrypted vault under a new variable name such as
`FYRALIS_COMPANY_JIRA_API_TOKEN`. The email and normalized site origin may live in the protected
installation configuration; neither is written into normal receipts or logs. The token is resolved
only for the provider request.

### 8.2 Discovery

The handoff command:

1. validates an HTTPS `*.atlassian.net` origin with no path, userinfo, query, or fragment;
2. calls the current-user endpoint to verify the account and site;
3. paginates Project discovery;
4. displays only Project ID, key, name, and safe type metadata;
5. accepts exact selected Project IDs;
6. writes a disabled protected configuration;
7. requires a separate activation command after review.

No free-form Project ID can bypass discovery.

### 8.3 Capture

Use the existing `TrialFileCustody` ordering:

```text
raw object -> content-free receipt -> checkpoint -> final sealed capture manifest
```

Capture resources are explicit:

- one enhanced-JQL issue stream per selected Project;
- one comment stream per discovered issue that has comments.

Issue search uses POST, exact selected Project IDs, deterministic ordering, token pagination, a
bounded overlap window for incremental reruns, and only the approved fields. Comment pagination
uses independent checkpoints. Shared request pacing and global page/issue/comment/byte ceilings
apply across concurrent workers.

The first complete company test is a full sealed snapshot. Incremental resume is only for completing
that same generation; it does not claim continuous sync.

### 8.4 Normalize and seal

Normalization performs no provider access. It reads the sealed raw capture and:

- strictly parses project, issue, optional comment-author user, and comment shapes;
- converts supported ADF nodes to deterministic plain text;
- preserves paragraph, heading, list, quote, code, table, mention, emoji, and link text structure;
- rejects duplicate JSON keys and invalid identifiers/timestamps;
- produces one issue and zero-or-more comment observations;
- records unsupported ADF nodes, restricted comments, empty bodies, and truncation explicitly;
- sorts observations by stable source identity before writing the spool;
- seals record identities, wire digests, raw lineage, accounting, and total spool digest.

An unsupported record cannot crash or discard the entire Project silently. It either becomes an
explicit skip/control outcome or fails sealing before canonical import.

### 8.5 Canonical import and grounding

Extend the existing importer through version dispatch rather than create another Evidence writer.
Before any write it computes exact issue/comment/Evidence counts, bytes, time range, Objects,
bindings, and limits.

For each observation it:

1. registers the Jira trial `SourceDescriptor` once;
2. adapts through public Evidence contracts;
3. appends through the existing `EvidenceLedger` only;
4. registers or reloads exact Project, issue, and Person Objects;
5. binds Project and issue to every record;
6. binds the exact source actor where present;
7. applies only the explicit digest-bound entity catalog for incidental literal entities;
8. audits one pending route per imported Evidence and required binding coverage;
9. writes a content-free versioned import receipt.

The expedited importer uses tenant-wide `AccessLabel` only in an isolated trial tenant/database
whose principal represents the credential holder's selected snapshot. Restricted comments are not
admitted. This is not safe multi-user production authorization.

### 8.6 Think preflight and execution

Reuse the current V2 Think planner and controllers after adding the new import-receipt version.
Preflight freezes:

- exact Jira route/Evidence membership and ordering;
- fixed-count batches;
- Project/issue/actor Object context;
- mandatory Retrieval characters;
- maximum physical model calls;
- maximum rendered prompt characters and estimated input tokens;
- exact source and import receipt digests.

The provider-free controller must drain the frozen Jira corpus with zero external calls and exact
route accounting. A live command requires the existing explicit data-egress acknowledgment and the
exact physical-call ceiling. The initial Jira live proof is one deliberately selected batch, not an
automatic full-company drain.

## 9. PR boundaries

### JIRA-T0 — Contract and fixture freeze

Status: completed locally at `b15ee35635fcd31013acb4d94d7a7ffefb6ed901`; test-only contract
freeze, not runtime or live-provider qualification.

Allowed:

- this plan;
- sanitized project/issue/comment/ADF fixtures;
- V2 observation and receipt snapshots as tests only;
- explicit skip/field/identity matrix.

Gate:

- every required field and unsupported case has one deterministic outcome;
- historical V1 Slack/Notion fixtures remain byte-identical;
- no runtime behavior.

### JIRA-T1 — Credential, discovery, and protected configuration

Status: completed locally at `cc22ec8173da4f27501f49257ffc09d1af0e914b`; live-provider
qualification remains separate.

Tests first for:

- hidden token entry and encrypted-at-rest vault;
- wrong passphrase, replacement-token conflict, and redaction;
- HTTPS Jira Cloud origin validation;
- current-user/site verification;
- paginated Project discovery;
- selection outside discovery rejection;
- disabled configuration followed by explicit activation;
- handoff doctor with no secret/body output.

Code:

- add Jira token/email/site support to existing handoff commands;
- add trial-specific live Jira configuration without weakening the loopback-only PR 2A contract;
- add read-only Project discovery.

Forbidden:

- issue capture, Evidence, database, Think, Jira write APIs, OAuth, or real credentials in tests.

### JIRA-T2 — Sealed issues and comments

Status: completed locally at `f79d5f6ce11d50add04088d8f8537a9b9c2ddb88`. The qualified claim is
a sanitized loopback-mock acquisition and deterministic sealed V2
spool, not live Jira compatibility, canonical import, handoff readiness, or production operation.

Tests first for:

- enhanced-JQL and comment pagination;
- request pacing, bounded concurrency, retry, timeout, `429`, malformed response;
- repeated/empty page tokens and eventual-consistency overlap;
- project allowlist and installation-generation fencing;
- exact raw custody/checkpoint ordering and resume;
- supported ADF and explicit unsupported-node accounting;
- comment visibility exclusion;
- deterministic V2 observation/spool bytes and tamper detection.

Code:

- issue/comment clients and capture orchestration;
- trial-file custody integration;
- V2 Jira normalization and sealed spool.

Forbidden:

- canonical writes, Object creation, Think, attachments, changelog, or continuous sync.

### JIRA-T3 — Canonical import and exact grounding

Status: locally complete at this boundary's provider-free gate; its commit is reported at boundary
closeout. The qualified claim is deterministic canonical import and exact source-reference
grounding from a verified sealed Jira V2 spool, not operator/Think composition, live Jira,
authorization readiness, scale, or production operation.

Tests first for:

- issue/comment duplicate and revision identity;
- issue key rename with stable issue ID;
- exact Project, issue, reporter/assignee/commenter registration;
- same display name/different account ID and same ID in different tenants;
- no cross-source Person merge;
- reserved namespace rejection;
- Jira production-adapter differential equality for overlapping issue fields;
- replay, reversed-input determinism, interruption, and concurrent import;
- exact route and binding audit.

Code:

- V2/V3 trial import receipt and importer dispatch;
- Jira issue/comment Evidence adapters using the existing ledger;
- exact Project/issue/actor binding.

Forbidden:

- production coordinator/readiness changes, database migration, fuzzy identity, access overlay, or
  model call.

### JIRA-T4 — Think integration and full provider-free E2E

Status: locally complete at this boundary's provider-free gate. Jira V3 import receipts now freeze
only pending ASSIMILATE routes from their exact source instance, and only when every Evidence item
has both resolved Jira Project and issue commitments. The existing V2 content-free Think preflight
and scripted receipt remain unchanged. Trial Think now rejects configured batch size one before
any route can be claimed; production Think batching is unchanged. A controlled mock-server command
sequence reaches capture, normalization, canonical import, exact preflight and scripted Think with
zero external model calls. This is not live Jira, scale, production authorization/readiness, or
live-model qualification.

Tests first for:

- import-receipt digest handoff;
- exact Jira mandatory-context preflight;
- Project/issue/actor context exposure;
- fixed-count batch membership and restart;
- size-one rejection or exact support, resolving existing TODO-20260906-078 rather than bypassing
  it;
- provider-free complete drain and zero model calls;
- one scripted issue revision and reconciliation path where supported by the trial snapshot.

Code:

- extend planner/controller receipt dispatch for Jira;
- compose `discover -> activate -> capture -> normalize -> import -> preflight -> scripted Think`;
- update the doctor and operator runbook.

Gate:

- one command sequence completes against the controlled mock Jira server;
- no secret appears in output/artifacts;
- all Slack/Notion trial regressions remain green.

### JIRA-T5 — Scale rehearsal

Status: locally implemented at the provider-free gate. One deterministic generated corpus drives
the controlled mock server, so thousands of immutable source fixtures are not checked into the
repository. Canonical Evidence appends remain serial in stable native-item/revision order; only
independent exact-Object binding work runs concurrently. The content-free receipt fails closed
unless restart, credential-free replay, reverse-order replay, exactly one scripted Think batch and
the revision predecessor fence all execute. Measured results are recorded in the versioned scale
report; this does not qualify a real Jira site or production throughput.

The accepted full profile passed with 2 Projects, 1,000 issues, 10,000 comments, 11,000 Evidence,
1,010 exact Objects and 34,000 bindings. It planned 550 batches with a 2,750-physical-call ceiling;
the largest mandatory batch was 26,464 characters. The provider-free assay therefore uses an
explicit 100,000-character bootstrap ceiling, within the existing typed maximum, while ordinary
trial defaults remain unchanged. Exact timings and resource metrics are in
`docs/reports/jira-trial-scale-rehearsal-v1-20260908.md`.

Use a controlled mock Jira server with at least:

- multiple Projects;
- thousands of issues;
- tens of thousands of comments;
- long/mixed ADF bodies;
- repeated actors and same-name actors;
- pagination, rate limits, transient errors, empty pages, and restart;
- duplicate deliveries and current issue revisions.

Run full capture, replay without credentials, normalize, reverse-order import replay, exact preflight,
and one provider-free Think batch. Record elapsed time, request amplification, bytes, memory,
Evidence/binding counts, largest mandatory batch, and full paid-call ceiling.

This is a local scale claim, not live Jira throughput.

### JIRA-T6 — Owner sandbox and tester handoff

Status: provider-free population preparation is complete for the disposable owner sandbox at
`sarthaaksharma.atlassian.net`, with fixed `ATL` and `OPS` spaces. A deterministic generator emits
separate canary/load CSVs without user fields or credentials; bulk data is generated outside the
repository. That preparation did not itself complete JIRA-T6 or authorize a provider read,
customer data, model egress, or live Think; the small sandbox read was authorized separately.

The first authorized sandbox canary sealed and normalized 20 issues and 61 unrestricted comments,
imported 81 canonical Evidence with 183 exact bindings, froze nine Think batches, and completed one
provider-free batch with zero external calls and zero State effects. Its first normalization attempt
had stopped because all 60 CSV-imported comments had provider `author: null`; the tests-first
correction preserved those comments without actor invention, and the retained capture then resumed
successfully. This is a small live-provider/provider-free pipeline qualification, not bulk, live-
model, customer-data, OAuth, continuous-sync, authorization-overlay, or production qualification.
See `docs/reports/jira-owner-sandbox-canary-v1-20260908.md`.

The subsequent authorized bulk snapshot sealed 1,020 issues and 10,281 comments as 11,301
observations with no skips or truncations, imported every observation as canonical Evidence with
23,623 exact bindings, froze all 1,131 batches, and completed one provider-free batch with no
external call or State effect. The 20,000-character bootstrap default rejected the long-document
batch before claim; a tests-first handoff correction made the existing typed limit explicit and
the passing receipt records 25,000. The full paid ceiling is 5,655 calls / 84,825,000 estimated
input tokens, so model egress and a full paid drain remain prohibited absent separate approval.
See `docs/reports/jira-owner-sandbox-live-scale-v1-20260909.md`.

Requires separately supplied:

- Jira Cloud site URL;
- Atlassian account email;
- API token;
- explicit selected Project IDs;
- confirmation that the selected snapshot may be processed in the isolated trial tenant and, if a
  live model is used, sent to that model provider.

The site/account/Project/read requirements were satisfied for this disposable sandbox canary only.
Model egress was explicitly withheld. A customer trial must supply and authorize every fact again;
none carries over from this sandbox.

Sequence:

1. doctor and identity check;
2. Project discovery only;
3. operator reviews and activates selected Projects;
4. small bounded capture canary;
5. full selected capture and sealing;
6. credential-free replay and import;
7. exact Think preflight review;
8. provider-free one-batch execution;
9. optional explicitly authorized live-model batch;
10. stop and hand off receipts; no automatic full paid drain.

## 10. Acceptance gates

The integration is handoff-ready only when all of these are true:

- a fresh tester can enter Jira site/email/token without editing source files;
- the token is encrypted and absent from process arguments, configs, logs, errors, and receipts;
- discovery returns only visible Projects and selection is exact-ID allowlisted;
- issue and comment pagination resume from durable trial checkpoints;
- raw and normalized artifacts seal and verify without credentials;
- every admitted issue/comment has stable identity, nonblank content, source locator, Project
  binding, issue binding, and actor binding where available;
- unsupported/restricted/empty content is counted, not silently dropped;
- repeated normalization/import is byte/effect stable;
- same identity/different content conflicts visibly;
- exact preflight accounts for every pending route and rejects oversized mandatory context before a
  model call;
- scripted Think completes with no external calls;
- one provider-specific live canary may run only after explicit egress/cost approval;
- existing Jira PR 0B-2D and Slack/Notion tests, architecture, contracts, lint, and relevant
  PostgreSQL workflows remain non-regressed.

## 11. Estimated critical path

Because Jira acquisition, adapters, custody, vault, grounding, and Think controllers already exist
in partial form:

| Work | Estimate |
| --- | ---: |
| JIRA-T0 contracts/fixtures | 1–2 hours |
| JIRA-T1 credential/discovery | 2–4 hours |
| JIRA-T2 issue/comment capture and normalization | 5–8 hours |
| JIRA-T3 import and grounding | 4–6 hours |
| JIRA-T4 E2E/Think/handoff | 3–5 hours |
| JIRA-T5 local scale rehearsal | 2–4 elapsed hours after implementation |

A first issue-only provider-free vertical slice should be reachable in roughly **6–10 engineering
hours**. The comparable-quality handoff including comments, exact grounding, replay, preflight,
regression review, and documentation is realistically **16–25 engineering hours**, plus live Jira
capture time and any provider-specific correction found in the owner sandbox.

Skipping comments could shorten the path, but it would materially reduce Jira's value for model
evaluation and would not be comparable to Slack conversation ingestion. The recommended plan keeps
comments in the required gate.

## 12. Lifecycle accounting

### Add

- Jira trial credential/configuration/discovery contracts;
- strict Jira issue/comment observation and receipt versions;
- Jira sealed-capture/normalization/import composition;
- exact Project/issue/actor trial grounding;
- sanitized fixtures, mock server behavior, scale corpus, tests, and tester runbook.

### Modify

- encrypted vault variable catalog and hidden-input command;
- handoff doctor/discovery/configuration commands;
- trial spool/import/Think version dispatch;
- architecture/public snapshots where public contracts intentionally expand;
- documentation index, journey, decisions if a material choice is approved, and TODO ledger for
  explicit deferrals/completions.

### Supersede

- Jira issue-description-only trial usefulness claim;
- two-source-only handoff documentation for new tester sessions.

Historical Slack/Notion V1/V2 receipts and fixtures remain readable and unchanged.

### Preserve

- all production Jira PR 0B-2D contracts, route fences, migrations, and proof;
- all Slack/Notion capture/import/Think behavior;
- downstream fixed-count batching and Semantic Loop semantics;
- every historical migration, failed run, receipt, and report;
- donor-import prohibition and app-only composition.

### Retire later

After Jira passes through the governed production S3/Kafka/grounding/authorization path:

- direct API-token handoff for distributable use;
- Jira trial file custody/spool;
- direct unguarded trial route import;
- Jira-specific trial controller wiring.

Retirement requires a production-path parity canary and repository-wide producer/consumer scan. It
must not delete historical evidence.

## 13. Accepted local implementation defaults

On 2026-09-07 Sarthak Sharma, requesting project/change owner, directed implementation to start
from this plan. The resulting local/provider-free defaults are:

1. Jira Cloud only.
2. Email plus API token for the controlled trial; production OAuth remains separate.
3. Explicit Project discovery and allowlisting.
4. Issues and comments are required; attachments, worklogs, changelog, and custom fields wait.
5. Restricted comments are excluded and counted.
6. Separate Evidence per issue and per comment.
7. Exact Project, issue, and account-ID actor Objects; no cross-source Person merging.
8. New versioned trial observation/receipt contracts; do not mutate Slack/Notion V1 bytes.
9. Existing trial file custody and Think path for speed; no Kafka/S3 or production readiness claim.
10. One provider-free full drain plus one optional explicitly authorized live-model batch before
    tester handoff.

This local implementation authorization supplies none of the external facts automatically. Real credentials,
company data, model egress, and live Think remain separately gated at JIRA-T6.
