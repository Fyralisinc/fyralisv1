# Fyralis V1 native ingestion restoration and parallel delivery plan

- **Status:** source lanes merged; shared source-MCP cleanup complete; integrated external gates open
- **Date:** 2026-11-06
- **Frozen implementation base:** `codex/native-ingestion-restoration-base-v1`
- **Runtime baseline before this plan:** `cc3508c0ea1eb271d9248585a090ef1e9107219f`
- **Shared integration target:** `codex/native-ingestion-integration-v1`
- **Preserved MCP reference branch:** `codex/telegram-mcp-qualification-v1`

## 1. One decision for both implementers

Fyralis source acquisition is native-provider-first. Each source uses the provider's official API,
webhooks, event stream, export or supported client library to acquire data. The one current exception
is Signal's explicitly bounded, unofficial local `signal-cli` profile because Signal exposes no
official enterprise ingestion API. Source MCP acquisition is removed from the active runtime.

This change does **not** remove MCP from the entire product. The private, loopback MCP server used by
the model to request trusted Fyralis Search/code context remains. It is a model-tool transport, not a
source connector.

There will be no long-lived native/MCP feature flag, fallback, dual write or dual canonical writer.
For a source with an existing native path, restore one native acquisition architecture and delete
the source-MCP runtime after its native proof gate passes. For an MCP-only source, implement the
smallest correct native acquisition core from official provider contracts before deleting its MCP
runtime. Do not translate an MCP result schema and call it a native connector.

## 2. Why selective restoration is faster than rollback

The current integration branch contains substantial model, retrieval, Google DWD, code-search,
connector and live-provider fixes added after the pre-MCP history. Rolling the repository back would
discard those unrelated improvements and then require a large, risky replay of later work.

The code audit found:

- no mature native connector package was wholesale deleted;
- no source capability is marked `NativePathStatusV1.RETIRED`;
- Slack, Notion, Jira, GitHub, Fireflies, Grafana, Gmail, Calendar and Drive retain native code;
- Telegram, Discord and Signal already use native acquisition;
- HiBob, Ashby, AWS, Figma and Miro are MCP-first and need real native implementations;
- Slack normalization and GitHub acquisition/normalization are MCP-coupled shared files and require
  careful restoration rather than simple file deletion; and
- the model's `src/fyralis/providers/codex_search_mcp.py` remains required.

Therefore the fastest safe route is to fork both lanes from the frozen restoration base, restore
source by source, and perform shared cleanup only after both lanes merge. That base contains the
runtime baseline plus this documentation-only restoration contract.

## 3. Fixed architecture every source must follow

```text
provider-native authority and credential
        |
        v
native discovery/backfill + webhook/event/poll recovery
        |
        v
exact raw response/event custody
        |
        v
shared durable handoff (object storage + broker)
        |
        v
source-native deterministic normalizer
        |
        v
NormalizedEnvelopeV1 / control / DLQ
        |
        v
one shared canonical Evidence writer
        |
        v
grounding -> authorization -> batching -> Think
```

Rules:

1. Backfill and live updates meet at raw custody; neither writes canonical Evidence directly.
2. Provider cursors/checkpoints advance only after exact custody and confirmed handoff.
3. Webhooks are wake-ups or exact events according to the provider contract; polling/reconciliation
   repairs missed delivery and lifecycle gaps.
4. Absence proves deletion or revocation only after a provider-authoritative complete inventory.
5. A connector never invokes Think and never becomes a second canonical writer.
6. Secrets are references or deployment-managed values, never committed configuration.
7. Onboarding creates one disabled installation generation, verifies authority, lets the operator
   select scope, performs a bounded canary, then explicitly activates it.
8. Use the provider's supported enterprise authority where appropriate: for Google Workspace that is
   domain-wide delegation with explicit subjects/scopes; user OAuth stays a limited personal/test
   path.

## 4. Source inventory and exact treatment

| Source | Current native state | Required action | Completion claim after this work |
|---|---|---|---|
| Slack | Native Web/API export and Events API remain; shared normalizer accepts MCP pages | Remove MCP conversion/resource kinds from the shared normalizer without changing native normalization; delete Slack MCP runtime/onboarding/scripts | Native backfill + events + reconciliation qualified |
| Notion | Native recursive page/database capture remains; MCP is additive | Remove MCP modules/runners/exports; preserve native page/block/data-source recursion | Native snapshot/reconciliation qualified |
| Jira | Native client, poller, normalizer and reconciliation remain; MCP is additive | Remove MCP modules/onboarding/runners/exports | Native issues/comments/history qualified |
| GitHub | Native GitHub App/API/webhooks and code indexing remain; acquisition and normalization are MCP-coupled | Restore native-only shared contracts carefully; remove source MCP code while preserving code graph, CocoIndex, embeddings, PR overlays and model code retrieval | Native collaboration + code-context flow qualified |
| Fireflies | Native GraphQL/webhook meeting-dossier path is authoritative; MCP was qualification/onboarding-only | Remove source MCP modules/runners; preserve all real-provider parser and lifecycle fixes | Native discovery, transcript/revision and webhook flow qualified |
| Grafana | Native inventory, polling, webhooks, lifecycle and telemetry remain; selected reads were routed to MCP | Route selected dashboard/alert/annotation reads back through native client; delete MCP ownership/runners | Native signal/context/telemetry planes qualified |
| Gmail | Native API, History recovery and DWD authority remain; MCP is shadow/additive | Remove Gmail MCP modules/runners; preserve user OAuth test path and company DWD path | Native mailbox lifecycle qualified; DWD live gate remains explicit |
| Google Calendar | Native CalendarList/Event/ACL sync and DWD remain | Remove Calendar MCP modules/runners; preserve native lifecycle and DWD | Native event/ACL lifecycle qualified; DWD live gate remains explicit |
| Google Drive | Native file inventory/content hydration and DWD remain | Remove Drive/Docs/Sheets MCP modules/runners; preserve native Docs/Sheets/PDF handling | Native file/content/revision flow qualified; DWD live gate remains explicit |
| Telegram | Native TDLib path is current; MCP experiment exists only on the preserved reference branch | No connector rewrite; keep TDLib and remove stale MCP documentation/config references if present | Native history + new/edit/delete lifecycle qualified on supported deployment image |
| Discord | Native official REST/Gateway implementation exists | Verify wiring/onboarding and retain; remove stale MCP shim references | Native guild/channel history + Gateway lifecycle qualified |
| Signal | Native local `signal-cli` linked-device implementation exists | Verify wiring/onboarding and retain; remove stale unsupported/MCP references | Native explicitly bounded unofficial-client profile qualified |
| HiBob | Native bounded selected-profile core; historical MCP evidence only | Integrate the native core, then add broader lifecycle/history only from official contracts and proven need | Provider-free selected-profile core complete; canonical, complete-lifecycle and live gates remain open |
| Ashby | Native bounded jobs core; historical MCP evidence only | Integrate the native core, then add other recruiting surfaces only from official contracts and proven need | Provider-free jobs core complete; broader recruiting, canonical and live gates remain open |
| AWS | MCP-only/provider-free fixed-script acquisition | Replace with AWS SDK/API acquisition under least-privilege cross-account role/STS; use CloudTrail/EventBridge/Config/CloudWatch only for their proven scopes | Native bounded account/region capability set, not “all AWS” |
| Figma | MCP-only, configured known roots | Build native official REST API + webhook connector for configured files/projects supported by the provider | Native configured-root coverage; no false workspace-completeness claim |
| Miro | MCP-only, team/board reads | Build native official REST API + webhook connector for authorized teams/boards | Native configured-team/board coverage; no false deletion claim from search absence |

Finance/payroll/tax providers, LinkedIn and unspecified internal dashboards are not silently added to
this restoration. They require their own provider-scope decisions. Their omission is explicit, not a
claim that V1 has completed them.

## 5. Non-overlapping parallel ownership

The implementation uses two source-family lanes. Assign exactly one owner to each lane at kickoff;
the assignments may name people or agent sessions, but the lane definitions do not change.

### Lane A — workspace, meetings and people systems

- Fireflies
- Grafana
- Google Workspace family: Gmail, Calendar and Drive
- Telegram verification
- HiBob native implementation
- Ashby native implementation

### Lane B — collaboration, engineering and platform systems

- Slack
- Notion
- Jira
- GitHub
- Discord verification
- Signal verification
- AWS native implementation
- Figma native implementation
- Miro native implementation

The workload is intentionally not counted by source number. GitHub and AWS are large; the Google
family and two new HR/recruiting connectors are also large. If one lane finishes early it may review
the other lane, but it must not start editing the other lane's source files.

## 6. Branch and file-ownership contract

Both lanes fork the same frozen remote base. Record its exact commit in both PRs.

```bash
git fetch origin
git switch --detach origin/codex/native-ingestion-restoration-base-v1
git rev-parse HEAD

# Lane A
git switch -c codex/native-ingestion-lane-a

# Lane B, in its independent checkout
git switch -c codex/native-ingestion-lane-b
```

Each lane:

- makes one reviewable commit per source or tightly coupled provider family;
- modifies only its owned connector package, source-local scripts/tests/config/docs;
- does not merge the other lane mid-flight;
- does not edit old migrations or historical receipts;
- does not change the model/provider MCP search runtime; and
- records any unavoidable shared-file change in its PR description instead of making competing edits.

The integration owner alone edits these shared surfaces after both lane PRs are ready:

- `src/fyralis/connectors/mcp/`;
- shared connector exports and composition roots;
- source capability/adoption registries;
- `src/fyralis/app/` shared CLI/runtime wiring;
- `pyproject.toml` and the lockfile;
- release database-access and migration manifests;
- cross-source architecture tests; and
- shared learning/current-position records.

If a source cannot compile without a small shared edit, the lane commits that edit separately and
labels it `SHARED-SEAM`; the integration owner reconciles it once. Do not create two versions of a
shared registry.

## 7. Work sequence

### Phase 0 — freeze and prove the baseline

1. Record the pinned commit, Python/lockfile identity and baseline test outcomes.
2. Inventory every producer and consumer of source MCP contracts.
3. Freeze the allowed post-cleanup MCP set: model-side/private Search MCP and historical evidence.
4. Do not begin with shared deletion; source code still imports the common MCP package.

### Phase 1 — restore sources that already have native implementations

Lane A restores Fireflies, Grafana and Google, then verifies Telegram. Lane B restores Slack,
Notion, Jira and GitHub, then verifies Discord and Signal.

For each source:

1. identify its native authority, discovery, backfill, live/recovery and normalization paths;
2. compare MCP-era shared files against the last native contract and keep later source-correct fixes;
3. remove source-MCP routing/imports/scripts/tests/configuration;
4. run the source proof matrix in section 8; and
5. commit only after no active source runtime imports `fyralis.connectors.mcp`.

Do not restore an old file wholesale when it would erase later native bug fixes. Slack and GitHub
require hunk-level restoration and focused regression tests.

### Phase 2 — implement sources that never had a native path

Implement HiBob/Ashby in Lane A and AWS/Figma/Miro in Lane B. The order within each lane is:

1. one disabled authority/configuration contract;
2. one bounded official-provider client;
3. exact raw custody and replay;
4. deterministic normalization into the existing shared envelope;
5. backfill pagination/checkpoint and rate bounds;
6. webhook/event or periodic reconciliation for lifecycle where the provider actually supports it;
7. minimal source-specific onboarding/canary; and
8. provider-free proof before any live claim.

Do not build persistence, projections or “complete platform” abstractions before the native client,
custody and normalizer core passes. If official provider documentation or tenant-only schemas block a
source, land a fail-closed disabled connector boundary and mark the live/schema gate open; do not
invent response fields.

### Phase 3 — merge lanes, then remove shared source-MCP infrastructure

Merge both lane PRs into `codex/native-ingestion-integration-v1`. After both are present, the
integration owner:

1. scans all source producers/consumers again;
2. removes shared source-MCP runtime, OAuth, policy and pipeline code with no remaining source use;
3. removes source MCP scripts, local examples, entry points and tests;
4. removes the general MCP dependency only if the model-side Search MCP no longer needs it—which it
   currently does, so the dependency is deliberately preserved;
5. updates composition and capability ownership to one native owner per capability; and
6. adds an architecture test preventing source connectors from importing the shared MCP package.

Historical MCP migrations are not edited or deleted. If deployed databases must drop inert tables,
add one forward cleanup migration only after runtime removal and restore/replay compatibility are
proved. Until then the tables may remain unused and explicitly inert. Historical MCP plans, reports,
qualification receipts and the preserved branch remain evidence and are labelled superseded rather
than rewritten.

### Phase 4 — integrated qualification and onboarding handoff

1. Run all provider-free source suites and shared ingestion gates.
2. Run PostgreSQL/Kafka/object-store tests with their required services; do not report setup errors as
   passing tests.
3. Re-run available disposable live credentials for native sources.
4. Run Google Workspace DWD against an administrator-controlled domain when available.
5. Run HiBob/Ashby live tests only when real tenants exist.
6. Verify source onboarding from credential/authority entry through bounded canary and explicit
   activation.
7. Produce one source matrix with `provider-free`, `live-tested`, `deployment-qualified` and
   `production-qualified` as separate states.

## 8. Definition of done for every source

A source is not complete because its unit tests pass. Its source PR must provide evidence for every
applicable row:

| Gate | Required proof |
|---|---|
| Authority | Exact tenant/account/installation identity, least-privilege read scope and no secret leakage |
| Discovery | Stable provider identities, bounded pagination and explicit completeness limits |
| Raw custody | Exact response/event bytes stored before cursor advance, with replay verification |
| Backfill | Pagination, rate bounds, restart and idempotent duplicate handling |
| Near-live | Official webhook/event/poll wake-up plus recovery reconciliation where supported |
| Lifecycle | New/change/edit/delete/revoke behavior; unknown or partial absence fails closed |
| Normalization | Deterministic source-native fixture mapping into the shared envelope/control/DLQ |
| Delivery | Confirmed custody-to-broker-to-offset/checkpoint ordering and crash recovery |
| Canonical seam | One canonical writer; no connector-side Evidence or Think shortcut |
| Access | Source scope/current authority carried forward; revocation narrows visibility |
| Onboarding | Disabled generation -> verify -> select -> canary -> explicit activation |
| MCP removal | No active source import, runner, config or ownership route remains |
| Qualification honesty | Provider-free, live, deployment and production states reported separately |

Required source-local tests include pagination, duplicate delivery, crash after custody, expired
cursor/token, rate limit/retry, malformed/oversized content, edit/delete/revocation, credential-off
replay and deterministic order. A source without a provider capability marks the row not applicable
with evidence; it does not fake the behavior.

## 9. Final repository gates

The integration is accepted only when:

1. active source acquisition has zero imports from `fyralis.connectors.mcp`;
2. there is exactly one acquisition owner and one normalizer contract per source capability;
3. model-side `CodexSearchMcpServer` tests still pass;
4. GitHub code graph/CocoIndex/hybrid retrieval and PR-overlay tests still pass;
5. Google DWD and user-OAuth contracts still pass without sharing authority;
6. Telegram TDLib, Discord official API and Signal `signal-cli` tests remain green;
7. native connector tests have no assertion failures, and environment setup failures are resolved or
   reported as open rather than hidden;
8. release packaging, architecture, Ruff, mypy and migration-manifest checks pass for affected code;
9. every removed source-MCP producer and consumer is accounted for; and
10. the final source-status report names every remaining live/deployment gap.

Suggested enforcement search:

```bash
rg -n "fyralis\.connectors\.mcp|mcp_(adoption|ingestion|types|qualification)" \
  src/fyralis/connectors src/fyralis/app scripts deploy tests
```

Allowed matches after cleanup must be explicitly listed: historical/proof-only files and the
model-side MCP Search implementation. No active source runtime match is allowed.

## 10. Significant-change lifecycle accounting

### Added

- native implementations for HiBob, Ashby, AWS, Figma and Miro;
- missing native source onboarding and qualification tests;
- a cross-source architecture guard forbidding source-MCP imports; and
- final native-source proof/status receipts.

### Modified

- Slack and GitHub shared acquisition/normalization contracts;
- Grafana capability routing;
- source exports, composition, CLI/config examples and capability ownership;
- source-local plans/runbooks and shared current-position records; and
- release access manifests only as required by actual runtime removal.

### Superseded

- source acquisition through MCP;
- MCP/native hybrid capability ownership; and
- MCP-first source onboarding for acquisition.

### Retired and deleted after replacement proof

- source MCP clients, DTOs, adoption/ownership maps, runners, onboarding helpers and active tests;
- shared source-MCP pipeline/runtime code after its last consumer is removed; and
- active local/deployment examples for source MCP acquisition.

### Deliberately preserved

- model-side private MCP Search/code-context transport;
- native parser/lifecycle fixes learned during live MCP comparisons;
- GitHub code graph, CocoIndex and code retrieval;
- Google DWD and limited user-OAuth path;
- historical migrations, reports, failed runs and receipts;
- preserved MCP reference branch; and
- all canonical Evidence and raw custody history.

### No change in this work

- canonical Evidence semantics and writer authority;
- model/Think semantics, batching and model-call policy;
- Object/actor resolution strength;
- finance/payroll/tax and LinkedIn source scope;
- unrelated UI/product behavior; and
- production activation.

## 11. Stop conditions that prevent design drift

Stop and return to this plan before coding if anyone proposes:

- keeping source MCP as a fallback “just in case”;
- changing canonical Evidence or Think to simplify one connector;
- inventing a native schema from MCP output;
- claiming deletion from incomplete search/list absence;
- modifying another lane's source files during parallel work;
- deleting historical migrations or proof artifacts;
- removing model-side MCP Search because source MCP is being retired; or
- calling a provider-free connector live- or production-qualified.

Any necessary deviation must be written as a plan amendment agreed by both implementers before code
lands. This document, current code and executable proof—not chat memory—are the shared contract.

## 12. Implementation ledger

### 2026-11-06 — Lane A source-local implementation complete

Fireflies, Grafana and Google Workspace source-MCP runtime paths were removed while their native
provider fixes and qualification paths were preserved. Telegram remains native TDLib and gained
explicit lifecycle/replay boundary tests. HiBob gained a bounded native selected-profile core and
Ashby gained a bounded native jobs core; both stop at typed controls until shared canonical semantics
are reviewed. The closeout and exact remaining gates are recorded in
`docs/reports/native-ingestion-lane-a-20261106.md`.

Shared registries, application composition, cross-source MCP tests and common MCP runtime are not
edited by Lane A. Their cleanup gate remains the merge of both source lanes followed by a global
producer/consumer scan. Live Google DWD and HiBob/Ashby qualification, plus deployed PostgreSQL,
broker and object-store recovery, remain external/integration gates.

### 2026-11-06 — Lane B merged and shared source-MCP runtime retired

Lane B was independently reviewed, proved and merged as PR #15. The integration owner then repeated
the global producer/consumer scan and removed the common source-MCP client, OAuth, policy, scheduler,
pipeline, near-live, Slack/Jira onboarding and capability-ownership runtime. Source-facing exports,
CLI wiring, active examples, obsolete cross-source tests and the public contract snapshot now agree
with the native-only acquisition architecture. An architecture regression prevents source packages
from importing the retired runtime.

The private model Search MCP and the approved-operation MCP bridge are deliberately preserved and
their focused tests pass. Historical migrations, qualification fixtures, reports and receipts are
also preserved as evidence. AWS, Figma, Miro, HiBob and Ashby remain typed-control native cores;
canonical Evidence/access mapping and shared control-topic activation stay closed until reviewed.
Live/deployed gates remain exactly those listed in the integration closeout.

### 2026-11-06 — Provider-free Phase 4 handoff complete

The full non-PostgreSQL connector suite and the shared provider-free onboarding/authority-store
selection pass on the merged integration bytes. The source qualification matrix now distinguishes
current-build provider-free proof, historical live evidence, current-build live qualification,
deployed qualification and production qualification. No source is described as deployment- or
production-qualified. Further progress requires either an external provider tenant/credential or
the reviewed canonical/access mapping and shared composition for the five bounded new cores.

### 2026-11-08 — Figma production polling composition complete; webhook/live gates remain

The exact protected Figma authority is now consumed by the production poll role and raw-normalizer
role. Provider-native selected roots and discovered files use the shared PostgreSQL acquisition
ledger, prepared captures resume from object custody before network I/O, initial sync is bounded by
durable cycles and discovered-file normalization pins the exact custodied folder inventory. Focused
connector, activation and composition tests pass against the pinned PostgreSQL image, including
publish-failure restart and deterministic duplicate replay.

This removes Figma from the missing poll/raw-normalizer set; AWS, HiBob and Ashby remain. It does not
complete Figma's supported webhook configuration/signature/wakeup lifecycle or qualify a real
Organization/Enterprise plan token, tenant visibility, rotation or target deployment. Those gates
remain explicit and no provider-free result is upgraded to live or production qualification.

### 2026-11-08 — Ashby production jobs polling complete; webhook/live gates remain

The exact protected Ashby authority is now consumed by the production poll and raw-normalizer roles.
One durable jobs resource carries opaque pagination and sync-token state; prepared captures resume
from object custody before provider I/O; initial sync requires a completed cycle; and normalization
reloads the exact cursor-before position from the acquisition attempt. Focused tests against the
pinned PostgreSQL image prove broker-failure restart without duplicate provider I/O and canonical
job snapshot delivery.

This removes Ashby from the missing poll/raw-normalizer set; AWS and HiBob remain. It does not
complete Ashby's supported signed-webhook endpoint/secret/wakeup lifecycle or qualify a real tenant,
permission boundary, revocation, uninstall or target deployment. Those gates remain explicit.

### 2026-11-08 — HiBob selected-profile production polling and signed wakeups complete

The production poll role now binds the exact active HiBob company/service-user authority and
reviewed employee/field scope to one PostgreSQL-owned `selected-people` resource. Every cycle
captures and verifies metadata before bounded profile batches. Restart resumes a prepared object
before provider I/O, initial sync requires a completed cycle, and raw normalization reconstructs
the attempt's cursor-before checkpoint before canonical employee snapshot delivery.

The production webhook role now implements Bob's setup ping and signed v2 created/updated path.
It verifies `Bob-Signature`, custodies exact bytes, reloads exact authority, then wakes the same
bounded API reconciliation owner. Webhook bodies produce audit controls only. The setup page includes
the exact callback, event subscription, generated-secret and official documentation steps, with the
signing secret in a distinct mounted target. Focused tests pass against the pinned PostgreSQL image
and cover custody-before-wake, invalid signatures, duplicate custody, poll restart, authority drift
and all three production composition roots.

This removes HiBob from the missing poll/raw-normalizer/webhook-composition set; AWS remains. It does
not turn manually supplied selected employee IDs into company-wide discovery, implement HiBob's
deletion/join/leave/access-revocation events, or qualify a live administrator tenant, successor
reconnect or deployed S3/Kafka/PostgreSQL recovery. Those are still internal/external gates exactly
as classified in the current TODO.

### 2026-11-08 — AWS selected tagged-resource production polling complete

The exact enabled account/role/region/resource-type authority is now bound to one PostgreSQL-owned
`selected-tagged-resources` resource. Production uses the workload credential chain only to assume
the reviewed customer role with its external ID; temporary session credentials stay memory-only and
the inline session policy permits only Tagging API reads in selected regions.

The botocore pre-parse callback seals exact bytes to immutable object storage. Strict source replay
then derives the page/region successor; PostgreSQL prepares the attempt before broker publication and
advances only after confirmed custody. Restart after publication failure reuses the sealed object
without another provider call. The production normalizer reconstructs the exact `cursor_before` and
emits canonical tagged-resource snapshots plus the source audit control. Thirty-five focused AWS,
activation and composition tests pass with Ruff and strict mypy clean.

This closes the last missing bounded machine-source poll/raw-normalizer owner. It does not complete
the required generated CloudFormation/IAM onboarding experience, provider-derived discovery, live
cross-account least-privilege/expiry/revocation/reconnect proof or deployed S3/Kafka/PostgreSQL
recovery. Those remain explicit internal or external gates and no provider-free result is relabeled
as live qualification.

### 2026-11-14 — AWS disconnect and customer-owned role cleanup complete

The activated AWS generation now has an exact reviewed-authority disconnect. Fyralis permanently
fences polling and retires its external ID, while the onboarding page directs the administrator to
delete the generated CloudFormation stack using AWS's official flow. The read-only cross-account
role deliberately cannot delete itself. Provider-free proof covers disconnect validation, local
retirement and retry; live successor reconnect and deployed cross-account recovery remain open.

### 2026-11-14 — Miro OAuth revoke and local retirement complete

The exact reviewed Miro generation now resolves its latest versioned bundle, calls the documented
v2 revoke endpoint before durable disconnect and retires the mounted access/refresh pair afterward.
Provider failure enters action-required; an already absent token is retry-safe. The product links
the official revoke reference and identifies team-app uninstall as a separate administrator step.
Live expiry/revocation/uninstall, successor OAuth reconnect and deployed recovery remain open.
