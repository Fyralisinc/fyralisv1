# Fyralis V1 ingestion production-readiness implementation plan

- **Date:** 2026-09-02
- **Updated:** 2026-09-05
- **Status:** V1-local governing plan; Sarthak Sharma, requesting project/change owner, approved all
  nine section 12.1 recommendations and closed the Phase 0 engineering-design gate on 2026-09-03.
  Earlier PR 0B/0C approvals and local commits `4db5b5c`/`529c223` remain separately recorded.
- **Authorization boundary:** the PR 1A-specific and subsequent security-remediation authorizations
  cover the local release-artifact foundation, validation, documentation, review, and separate local
  commits; neither grants production deployment, company data, credentials, Jira activation, Think
  activation, or remote mutation. A separate standing authorization permits later local PR
  boundaries only after their documented prerequisites pass. PR 1A's local artifact-security gate
  passes and PR 1B's fail-closed structural role/chart contract is implemented. PR 1C's local
  migration/access/recovery contract and disposable PostgreSQL proof are implemented, but the
  Phase 1 external gate and every production runtime gate remain separate and unapproved.
- **V1 baseline reviewed:** `85b2c13b10c6a8e4a63c489f0f679232e8d24c80`
- **Donor current-core baseline reviewed:** `04e1d466f9e378bf7c882840fcdc8d8b53651384`
- **Provenance:** copied from the local donor-side planning report written against the two documented
  baselines above. That report was a local planning artifact and was not present in donor baseline
  commit `04e1d466f9e378bf7c882840fcdc8d8b53651384`. This V1 file is now the governing copy.

The post-GitHub day-to-day execution order is rebaselined in the
[V1 product-completion execution plan](fyralis-v1-product-completion-execution-plan.md). That plan
does not supersede this document's accepted contracts, security gates, or definitions of done; it
maps them onto the current repository state and the four-source V1 bundle.

On 2026-09-05 the requesting project/change owner directed a temporary, approximately 20-hour
Slack/Notion trial workstream ahead of the next production boundary. The large-corpus,
spend-protected and disposable trial lane is specified in
[the expedited Slack/Notion plan](fyralis-v1-slack-notion-expedited-live-trial-plan.md). It may
exercise the established direct V1 Evidence-to-Think path only under that plan's explicit trial
guards. It does not complete or weaken this plan's transport, custody, grounding, access, RLS,
readiness, activation, or live-provider production gates; normal production work resumes from the
current PR 2D-local position after the trial.

On 2026-09-07 the requesting project/change owner directed the next workstream toward an expedited
Jira tester integration instead of immediate production-ingestion hardening. The proposed scope and
gates are specified in
[the expedited Jira trial plan](fyralis-v1-jira-expedited-trial-integration-plan.md). This priority
change does not qualify Jira for production, activate a guarded `source_ingestion_v1` route, or
weaken the Phase 1 external and Phase 2-5 transport/security/readiness gates. Production hardening
remains paused at the recorded PR 2D-local boundary until this temporary Jira handoff is completed
or explicitly stopped.

This is the self-contained ordered implementation plan for taking company data from a real source
through V1's pre-Think boundary safely. Its concrete Phase 0 contracts, package graph, operation
matrix, PR boundaries, and owner gates are specified in the companion
[Phase 0 implementation map](fyralis-v1-ingestion-phase0-implementation-map.md). Earlier donor
reports were audit inputs only; following this plan never requires a sibling repository checkout or
path.

The plan deliberately separates two milestones:

1. **Controlled-company-pilot ready:** one tenant, one structured source, a
   small allowlisted scope, pre-registered Objects, exact-only resolution, and
   tenant-visible records. Here, tenant-visible means records whose source
   policy intentionally permits every principal in the isolated pilot tenant;
   it is a scope restriction, not a claim that V1's current database policy is
   already sufficient. This milestone is achievable before sophisticated
   identity automation.
2. **Broad ingestion ready:** every enabled source/access/resource combination
   has passed its own revision, identity, security, recovery, and rollout
   gates. Advanced identity and additional sources come after the first pilot.

This plan targets new company deployments built entirely from the consolidated
V1 release. Migrating a company that already runs the current-core deployment
would need a separate two-stage transfer of canonical processing and source
acquisition; it is not part of the first-company path below.

“Production ready” is never a property of the repository by itself. It applies
to an explicit matrix such as:

```text
connector + resource type + revision mode + access class + document/non-document
```

An untested combination remains disabled even if another combination is live.

Short terms used below:

- **Binding/grounding pass:** the new coordinator step that records which
  canonical Objects an Evidence item is about and durably records even a valid
  no-match result.
- **Primary Object:** a new integration policy, not an existing V1 field. The
  source contract names the required subject from trusted installation-scoped
  metadata; the coordinator resolves it before Think eligibility.
- **Route eligibility:** whether an already-created semantic work ticket may be
  claimed by a Think worker.
- **Watermark:** a durable source-scope boundary containing its activation epoch,
  every relevant Kafka partition offset, and provider cursor/checkpoint. One
  offset is insufficient for shared or multi-partition traffic.
- **Semantic authority:** the one path allowed to produce live Think/State
  effects for a source scope.
- **PITR / RPO / RTO:** point-in-time database recovery, acceptable data-loss
  window, and acceptable recovery-time target.

## Final target

```text
ONE Fyralis V1 repository, release, image, and deployment chart
  |
  |-- webhook-api / poll-backfill roles
  |     -> raw S3 + raw Kafka
  |
  |-- raw-normalizer role
  |     -> versioned NormalizedEnvelope on normalized Kafka
  |
  |-- evidence-coordinator role
  |     -> adapter -> EvidenceCandidate
  |     -> V1 Evidence ledger transaction
  |          Evidence + revision outcome
  |          + pending semantic route when applicable
  |          + EVIDENCE_STORED_PENDING_GROUNDING delivery receipt
  |
  |-- identity-repair-redrive role
  |     -> Object relationship/binding decisions
  |     -> GROUNDING_COMPLETE_PENDING_AUTHORIZATION
  |
  |-- evidence-coordinator + identity-repair-redrive trusted checks (Phase 5)
  |     -> current-authority gate may promote to READY_FOR_THINK
  |     -> only then is the existing route claimable
  |
  `-- assimilation + reconciliation roles (the existing Think-bearing roles)
        -> existing trusted proposal admission -> Object State
```

There is no nominal standalone Think Deployment or dispatch layer. DEC-20260903-253 records the
requesting owner's decision that the existing assimilation and reconciliation processes are the
Think-bearing roles. PR 1B keeps both disabled by default and always unrunnable and does not select
a provider, authorize model calls, or enable Think.
The diagram names processing stages, not extra Deployments: `evidence-coordinator` owns append,
custody/readiness receipts, route-policy orchestration, and later authorization coordination;
`identity-repair-redrive` owns grounding, repair, and redrive work. Route release is a trusted claim
predicate enforced when assimilation/reconciliation consume work, not a standalone route worker.

`Fyralisinc/fyralisv1` is the single destination repository. Build any later selected connector,
raw-custody, normalization, delivery, and operator capability in clear V1 packages, starting with
only the approved pilot source. Phase 1 ports no donor file or dependency. The current-core repo is
a read-only reference, never a runtime dependency, package, submodule, or separately deployed
component. Any future copy requires an explicit per-file provenance and port decision first; once a
capability is accepted in V1, maintain it only here.

Do not port the donor Observation/source-evidence writer, Think trigger,
ingestion episode/batching flow, reasoning/model code, ingest-time embeddings,
or large-document LLM summary path. This exclusion applies only to donor
ingestion batching. Existing V1 downstream assimilation/Think batching,
recovery, and semantics remain unchanged; the common claim gate filters
unready or revoked `source_ingestion_v1` routes before singular or batch formation.

Implementation ownership should stay clear:

- **V1 intake packages:** V1-owned installations, source connections, OAuth,
  webhooks, polling/backfill, raw custody, and provider-specific normalization.
- **V1 ingestion packages:** the internal `NormalizedEnvelope` wire contract,
  normalized-topic consumer, adapter, descriptor provisioning, Evidence append,
  coordinator receipts, grounding/readiness, access enforcement, and route
  release.
- **Shared workflow/security runtime:** reconstruct the recorded worker
  principal, enforce the source-grounded relationship in retrieval/admission,
  prove route settlement, clean up affected State after identity correction,
  and honor activation fencing. These are production infrastructure,
  not model-quality work.
- **Model-behavior team:** define how authorized grounded context is presented,
  govern native-signal semantic ceilings, and qualify proposal quality after
  the trusted runtime accepts the handoff.
- **One release, separate processes:** build one dependency lock, release version, container image,
  SBOM, and deployment chart. Use the closed role mapping above: acquisition runs as `webhook-api`
  or `poll-backfill`; normalization as `raw-normalizer`; append/readiness coordination as
  `evidence-coordinator`; grounding/repair/redrive as `identity-repair-redrive`; and the existing
  Think-bearing work as `assimilation` and `reconciliation`. Route release remains a trusted claim
  predicate, not an eighth worker. Give each role independent replica counts, service accounts,
  credential-reference classes, network rules, resources, and kill switches. Actual transport
  permissions arrive only with their owning runtime. Do not create standalone route, grounding, or
  Think workloads outside this catalog without a later explicit role-model decision.
- **Internal boundaries:** keep raw Kafka, normalized Kafka, and durable V1
  receipts even though everything lives in one repo. Enforce module boundaries
  and one producer/consumer fixture corpus in CI; forbid imports or runtime calls
  back to the donor repo.

The disposable shadow environment is non-serving. In the canonical environment,
V1 Evidence is the only canonical post-normalization record; no legacy
Observation writer is packaged. A normalized Kafka message is acknowledged only
after one immutable delivery receipt durably records one of:

- `EVIDENCE_STORED_PENDING_GROUNDING`, when canonical Evidence, its append receipt, any expected
  unclaimable route, and one uniquely keyed recoverable grounding/readiness work item are durable;
- `NO_ROUTE_COMPLETE` or a completed access/lifecycle control outcome; or
- `QUARANTINED`, with the exact recoverable input reference, lineage, reason, and redrive state.

`EVIDENCE_STORED_PENDING_GROUNDING` completes the Kafka-to-V1 custody handoff, not semantic
readiness. Its work item retains the Evidence and route IDs, candidate digest, typed primary claim,
trusted authority/policy versions, and exact recovery pointer. Object resolution, current-access
readiness, route claimability, and Think are explicitly not normalized-acknowledgement dependencies.
A retryable failure before that complete handoff leaves the offset uncommitted.

A duplicate revalidates trusted authority, recomputes the command and candidate digest, and reloads
the original Evidence, route, work item, and command receipt. It may fill a missing matching work or
delivery receipt after a crash, then acknowledge while grounding is still pending; it never creates
another Evidence, route, or grounding work item. A mismatch is quarantined as a conflict. A separate
delivery-lineage receipt is appended for a new Kafka delivery while every matching delivery points
to the same readiness work. The original pending-grounding receipt remains audit history as current
readiness later advances. Acknowledgement is not tied to an LLM run, so model outages cannot block
or roll back canonical ingestion.

## Non-negotiable invariants

Every phase must preserve these rules:

1. The trusted connector installation, not event-supplied fields, determines
   tenant and source identity.
2. The same normalized input always produces the same command and Evidence
   identity. A same-identity/different-payload replay is a conflict, never a
   silent duplicate.
3. Custody advances at three distinct boundaries: a provider cursor advances
   only after raw S3 plus raw-Kafka broker acknowledgement; the raw-Kafka
   offset advances only after normalized output/DLQ is broker-confirmed; and
   the normalized-Kafka offset advances only after a durable V1 delivery
   receipt, including `EVIDENCE_STORED_PENDING_GROUNDING`.
4. No Think worker can claim a route until the binding/grounding pass is
   durably complete, required primary Objects are resolved, and the Phase 5
   authorization/security evaluator has promoted the current work to
   `READY_FOR_THINK`.
5. Unknown identity and unknown access are explicit outcomes. Neither is
   silently guessed or widened.
6. Every accepted normalized input reaches a durable completed delivery outcome—including a
   custody-complete but readiness-pending outcome—remains visibly retrying with its Kafka offset
   uncommitted, or enters a repairable quarantine/DLQ. There are no silent drops.
7. Model availability and model quality are outside the ingestion transaction.
8. The shipped V1 artifact contains one canonical Evidence writer and one
   semantic handoff family. Per-scope activation controls when Think may run;
   no legacy Observation/Think writer is packaged or enabled.
9. Delivery custody and semantic readiness are separate durable axes. Kafka acknowledgement reads
   the former; route claim, pre-model, and final admission read current readiness plus authorization.

## Phase map

| Phase | Primary output | What it unlocks |
| --- | --- | --- |
| 0. Contract/port map | Approved engineering contracts, proposed source matrix, and empty Phase 1 donor port set | Phase 1 foundation work; no pilot selected |
| 1. Single release | One V1 image/chart with isolated worker roles | Integration testing |
| 2. Source and Evidence path | V1 source-to-NormalizedEnvelope plus V1 adapter | Canonical writes and durable pending-grounding custody with workers off |
| 3. Readiness | Grounding transitions and proof over the Phase 2 fail-closed route gate | No premature Think; zero claimable Jira routes |
| 4. Minimum identity | Curated Object catalog and exact-only grounding | Useful narrow pilot data |
| 5. Security | Fail-closed tenant/access enforcement and sole READY promotion gate | Claimable authorized routes and real-data shadowing |
| 6. Reliability | Recovery, backfill, DLQ, and operator controls | Failure-safe delivery |
| 7. Operations | Traceability, capacity, restore, and runbooks | Operable staging candidate |
| 8. Shadow | Real-data parity and deterministic replay evidence | Canary decision |
| 9. Canary/activation | One live allowlisted scope with proven rollback | Controlled-pilot readiness |
| 10. Expansion | Mature identity and per-source certification | Broad ingestion readiness |

## Phase 0 — Specify the proposed pilot contract and port boundary

**Objective:** remove ambiguity before writing integration code.

**Build/output**

- Treat Jira issue descriptions as the proposed first connector/resource row, not an approved
  pilot. Selection requires a consenting tenant, confirmed Jira site and authentication mode, one
  or two immutable project IDs, a bounded history window, and explicit access/provider assumptions.
  Keep that matrix row disabled until those owners sign it.
- Exclude private messages, mutable documents, writeback/action execution, and donor ingestion
  episode/batching code from the first pilot. Existing V1 downstream Think batching is preserved.
- Make `NormalizedEnvelope` a versioned internal V1 Kafka contract. For every
  pilot resource, specify
  `source_instance`, item key, revision key, ordering/predecessor, V1 revision
  capability, source timestamps, normalized content, author/source locator,
  raw-object lineage, access policy, normalizer version, and non-authoritative command-ID
  assertion. The approved initial policy explicitly omits `native_signal_type`. A future key may be
  added only through a governed catalog/code change after Jira/source and model-behavior review
  establishes the exact catalog key and semantic/epistemic ceiling; V1 exposes no runtime
  signal-type registration API. The keyed PR 0C fixture proves representational capability only.
- Specify three separate canonical domains: deterministic envelope wire bytes/digest for custody,
  existing stable `EvidenceCandidate` canonical bytes/digest for Evidence, and a command basis
  derived only after trusted tenant/source authority is reloaded. Wire or event authority can assert
  a command for differential checking but cannot select it.
- Keep the Phase 1 donor port manifest empty: no donor file, dependency, copied provider logic, or
  runtime artifact is allowed. A later need must first identify each file, prove provenance and
  license compatibility, name its V1 owner, and receive a specific port decision.
- The permanent denylist excludes the legacy `source_evidence`/Observation schema and writer, old
  actor/entity domain coupling as V1 truth, old Think triggers, episodes/batching, current
  reasoning/domain imports, ingest-time embeddings, document-summary LLM gating, and compatibility
  code that would call back into the donor application.
- Record target V1 package boundaries, dependency/license decisions, migration
  and configuration needs, worker entry points, and a maintenance rule: once a donor
  capability is accepted in V1, feature development moves to V1 and any
  transition-only fix requires an immediate forward-port test.
- Require N/N-1 `NormalizedEnvelope` compatibility. One repository and image per
  release do not prevent queued Kafka records or rolling pods from spanning two
  release versions.
- Specify the three independent acknowledgement contracts for provider cursor,
  raw topic, and normalized topic. Do not couple the provider cursor to V1 once
  raw S3/Kafka have durably taken custody.
- Decide the exact V1 outcome for create, edit, delete/retract, duplicate,
  historical, out-of-order, gap, conflict, full resync, and permission change. Routed Phase 2
  appends use `EVIDENCE_STORED_PENDING_GROUNDING` as the custody-complete, normalized-ACK-eligible
  handoff; that outcome alone never authorizes a route claim.
- Decide which source relationships are primary Think subjects. Authorship,
  assignment, repository/project ownership, and literal text mentions are not
  automatically the same relationship.
- For the recommended structured-source pilot, designate the owning
  project/repository native ID as the primary-subject input and agree with the
  shared runtime and model-behavior owners on the new authorized source-grounded
  relationship across readiness, context exposure, target selection, admission,
  reconciliation, and correction. This is separate from V1's literal-span
  binding.
- Before PR 2A-live, after an actual company/source is selected, approve that company's latency,
  capacity, backlog, revocation, RPO/RTO, retention, purge, and on-call targets. Phase 1 supplies
  configurable mechanisms and conservative test defaults without claiming company-specific SLOs.
- Record the boundary and invariants in an ADR plus a source-compatibility
  matrix.

**How to test it**

- Build sanitized golden fixtures for every operation above, including Unicode,
  time zones, malformed/oversized content, private records, and reordered
  attribute maps.
- Verify that one native record always produces byte-equivalent immutable
  canonical fields and the same command ID. Declared processing telemetry such
  as a fresh normalization timestamp must not alter V1 identity/digest behavior.
- Verify installation-generation changes, forced command-ID collisions, raw-payload and Kafka
  lineage volatility, same-revision/different-content conflicts, duplicate resume at each durable
  boundary, issue moves, and permission revocation before and after storage.
- Verify that no missing or unknown source field broadens access.
- Audit donor fixtures and any planned import dataset for cases where the
  current identity is the same but the payload differs; V1 will treat these
  differently from ordinary duplicates.
- Add architecture/import tests proving V1 intake packages do not
  import legacy `services.*`, Observation, current reasoning/domain code, or a
  `fyraliscore` package/submodule.
- Run producer/consumer contract tests across N/N, N producer/N-1 consumer, and
  N-1 producer/N consumer envelope fixtures.

**Exit gate — engineering design complete on 2026-09-03**

Sarthak Sharma, requesting project/change owner, approved all nine section 12.1 recommendations.
Every proposed operation has one deterministic mapping; stable item/revision identity,
delete/retract behavior, raw lineage, the pending-grounding handoff, fail-closed access mapping,
package boundaries, compatibility policy, explicit native-signal omission, and the empty Phase 1
donor port set are recorded. This closes engineering design only. It does not select a pilot,
permit real source records, approve Jira/provider assumptions, authorize credentials or production,
or enable Think. Company-specific targets now belong to the pre-PR-2A-live gate.

## Phase 1 — Build one deployable V1 release foundation with separate worker boundaries

**Objective:** prove the single-repository artifact, installation, isolation, migration, and
recovery foundation before adding source/runtime behavior, without creating one process,
credential set, scaling unit, or failure domain. Phase 1 does not make the reserved role commands
runnable.

**Build/output**

- One supported Python/runtime target, dependency lock, V1 release version, scanned container
  image, SBOM, release manifest, migration chain, and deployment chart with a validated values
  schema. PR 1A may record `pending_external_oidc`; only later cryptographic verification of a real
  keyless signature satisfies the signed-release gate.
- Separate commands and chart workloads for `webhook-api`, `poll-backfill`, `raw-normalizer`,
  `evidence-coordinator`, `identity-repair-redrive`, `assimilation`, and `reconciliation`, plus the
  migration Job. Assimilation and reconciliation are the existing Think-bearing roles; there is no
  standalone Think workload.
- Independent replica counts, autoscaling, disruption budgets, health checks, resource and declared
  database-connection ceilings, service accounts, network rules, deterministic external Secret
  references, and kill switches for each role. Connector credential references never reach Think;
  model credential references never reach intake; the migration-owner reference exists only in the
  migration Job. Actual Kafka/S3 grants, consumer groups, database pools, and production Secret
  contents are deferred to the runtime/product owners that can prove them.
- Exec-form Fyralis/Python health probes and external or ephemeral operator diagnostics. The
  distroless runtime intentionally provides no in-container shell or OS package manager.
- PR 1C defines and proves least-privilege Postgres roles/grants for the existing
  Evidence/Object/workflow schema in a disposable environment, with encrypted external Secret
  references. It adds no ingestion schema and grants no production credential or infrastructure
  authority.
- Independent switches for source intake, route release, and Think workers.
- Backup, restore, schema-upgrade, and rollback procedures.
- A scripted/fake semantic provider for interface tests; no live model is
  required for this phase.
- A rolling-release order contract: expand-compatible migrations precede future backward-compatible
  consumers and producers, with contract cleanup only after old pods and queued envelopes are gone.
  Phase 1 can prove the artifact/schema portions; each later runtime proves its applicable
  consumer/producer steps.

**How to test it**

- From an empty database, apply migrations, register a test source, append a
  fixture, inspect its durable route, and repeat the deployment.
- Render the chart and prove every workload defaults to the same V1 image digest
  and release label, while retaining unique commands, identities, credential-reference classes,
  declared connection/resource ceilings, and kill switches. No donor
  image/service may appear. Actual transport consumer groups and pools are tested only once their
  owning runtime exists.
- Prove health checks invoke exec-form Fyralis/Python commands and no runbook or chart hook assumes
  an in-container shell or package manager.
- Prove every disabled role has an independent identity, replica/autoscaling control, credential
  reference set, and fail-closed run/readiness behavior. Rehearse chart changes with workload
  replicas held at zero; starting real role loops is outside Phase 1.
- Rehearse N/N-1 artifact and schema compatibility, expand-compatible migration, disabled-workload
  rolling chart upgrade, and whole-release rollback. Queued normalized envelopes do not exist yet
  and are tested by their later transport/runtime owner.
- Restore the database from backup and demonstrate identical Evidence/head
  state.
- Run V1's Evidence, Object, route, and workflow integration suites using the
  same database role intended for deployment.

**Exit gate**

A clean environment can install, upgrade, roll back, back up, and restore the one V1 artifact and
existing schema without manual table repair. Every declared role has an independently scoped
command, identity, configuration, and fail-closed disabled state. Phase 1 makes no claim that source
intake or canonical ingestion is runnable or continues through semantic-worker failure. Each later
runtime PR must prove its own start/restart/scale, least-privilege, crash recovery, and continuity
behavior; full intake-to-Think continuity remains gated by the authorization and end-to-end phases.

PR 1A implements only the local artifact foundation. Its initial Trixie-pinned candidate passed the
wheel, non-root image, packaged migration, dedicated PostgreSQL 16 + vector replay, and CycloneDX
stages, then correctly failed the approved fixed-and-unfixed High/Critical Grype policy. The
separately authorized remediation keeps exact Python 3.12.14 but uses digest-pinned Azure Linux
builder and distroless runtime images and validates the actual runtime inspection. The final stage
has no shell, package manager, or build command. Release policy v2 pins both bases; manifest v1
records the final runtime base and binds the clean source tree containing the policy and Dockerfile.
The complete final image produces a CycloneDX 1.6 SBOM. A clean pre-final-revision proof produced an
exact zero-match Grype report under a valid database built on 2026-09-03; two later attempts for
amended revision `0e9a4af77e70b254270cbb5659888cfd2a05cf2c` failed closed before Grype emitted JSON
and therefore produced no report or manifest. Those attempts are not qualification evidence for a
later source revision. The final retry-bearing revision must issue and validate its own strict local
manifest with `pending_external_oidc`. The local builder may retry twice only when Grype emits no
report; the first emitted output is validated once, and exhausted no-report attempts, invalid/stale
output, tool failure, or a policy finding still stop the build without a manifest. This clears
only PR 1A's local artifact-security gate.

PR 1B adds the closed seven-role catalog, strict settings/factories, fail-closed run and exec-probe
commands, release-policy v3 inventory, and one strict Helm chart/schema. The rendered validator
binds the chart to the clean source, release manifest, wheel, SBOM, scan report, and one image
digest; proves exact role/release identities and collision-resistant long names; rejects donor
artifacts, CRDs, override paths, cross-role/cross-release credentials, selector drift, unsafe Pod or
scaling controls, and non-default-deny policy shapes; and keeps all roles, autoscaling, migration,
source intake, route release, and Think off by default. It declares resource and database-connection
ceilings but does not create real pools or grants. Every role remains deliberately unavailable, so
this is not cluster admission/CNI/IAM proof, a deployable runtime, backup/restore/rollout proof, a
Phase 1 exit, production, Jira, or Think activation. The chart specifies only the migration Job
shape. PR 1B left its invocation, naming, and cleanup lifecycle to PR 1C because a completed
stable-name Job is not an upgrade or rerun mechanism. PR 1C remains before runtime intake.

PR 1C now locally implements the attempt-fenced migration and recovery contract. The normal release
render rejects migration resources; a separate all-workloads-off render binds a new 32-hex attempt
and exact installed migration-set digest to one no-retry/deadline Job and its in-cluster
namespace/pod-label TCP/5432 NetworkPolicy. Migration application locks before ledger DDL and
rejects unknown identities, changed checksums, duplicates, or per-component non-prefix history. All
46 SQL migration bytes remain unchanged. Release manifest v1 is retained for exact PR 1B
readability, while runtime inspection v2 validates and reports the packaged migration, release, and
proposed database-access policies.

The locally accepted access-policy default transactionally revokes PUBLIC and mapped-role
database/schema/relation/function/column ACLs before granting its exact matrix. It rejects unsafe or
missing roles, memberships, custom default ACLs, unlisted grantees (including remaining column
ACLs), wrong ownership, unapproved schemas, and unexpected relation/function inventory for six
pre-created non-inheriting login roles across the existing schema. Disposable PostgreSQL tests prove
the two future ingestion roles have no object access, backup is read-only, and the existing
Think-bearing roles deny the tested escalation attempts. Their broad
cross-tenant existing-schema grants are process-role ACLs only, not RLS or tenant-isolation proof.
The local tests inspect exact grants, run representative SELECT/function calls, and deny writes/DDL/
role escalation; they do not execute the Evidence/Object/workflow application suites through real
deployment pools.
An exported repeatable-read/read-only custom backup is TOC-validated, restored as the real migrator
into a fresh PostgreSQL 16 + pgvector 0.8.6 database, then compared for exact migrations, schema,
logical state, Evidence, and routes. The recovery library has no arbitrary production target mode,
and its canonical local receipt is not production custody evidence.

The requesting project/change owner accepted commit
`fc2e675fcaa79aa3b3b303d3c64700126dfc899e` as passing the local/provider-free Phase 1
engineering gate on 2026-09-03. That acceptance covers the recorded release/platform, database,
runtime/operations, and platform-security defaults only for disposable local development. It
authorizes public image pulls and a disposable local cluster using synthetic credentials and
synthetic/sanitized data. It does not name or substitute for external owners.

Consequently the external production Phase 1 exit remains non-green. No exact PR 1C candidate/signature, cluster apply,
whole-release N/N-1 upgrade/rollback, target admission/CNI/IAM/DNS/topology proof, production
access-policy operator path, tenant/RLS proof, production backup/PITR/RPO/RTO, or named external
owner approval exists. All seven deployed roles remain zero-replica, unready, and unavailable.
PR 2A-local may qualify a loopback-only Jira acquisition library without deployment wiring; PR
2A-live and all real Jira/provider access, Kafka, S3, custody, coordinator, production-data,
route-release, and Think work remain prohibited until their original gates close.

## Phase 2 — Build the pilot intake path and write V1 Evidence

Phase 2 starts with a deliberately split Jira acquisition boundary:

- **PR 2A-local/provider-free** may implement a disabled-by-default, read-only acquisition library
  against sanitized fixtures and a controlled loopback mock Jira server. It may specify external
  secret references, enforce an immutable synthetic project allowlist, bound polling/backfill and
  pagination, classify retry/timeout/rate-limit/malformed responses, fence installation generations,
  and prove process-local lease/checkpoint semantics. Any process-local synthetic capture
  acknowledgement is test evidence only: it is not durable custody and cannot be used for a live
  provider cursor.
- **PR 2A-live** later qualifies the same shape against one consenting company's real Jira site,
  approved projects, authentication and permissions, revision/move/delete behavior, rate limits,
  history scope, inventory completeness, and freshness. It requires the unchanged external Phase 1
  and company/source gates. A `403` or `404` is access-or-existence-unknown, never deletion proof.

The connector stays absent from deployed role composition and disabled by default through PR
2A-local. No local result claims live-provider compatibility or production readiness.

PR 2B is likewise split without weakening custody. **PR 2B-local** may prove the provider-neutral
ordering with deterministic memory implementations: immutable conditional raw-object capture,
confirmed raw-message publication, then a generation/lease-fenced local cursor commit. Its receipts
and message bytes are versioned, tenant/source/installation-bound, and raw content stays out of the
broker message. **PR 2B-runtime** must later select and qualify actual S3/Kafka-compatible products,
libraries, topology, persistent cursor/lease storage, credentials, and crash recovery. Memory
receipts are not durable custody and cannot advance a real provider cursor.

PR 2C follows the same standing split. **PR 2C-local** may strictly decode the versioned raw message,
verify its referenced memory object, normalize sanitized Jira fixtures into deterministic
normalized/control bytes, and prove confirmed memory publication before a memory raw-offset commit.
Malformed or corrupt input may advance that local offset only after a metadata-only DLQ confirmation;
replay must be idempotent. **PR 2C-runtime** later owns actual Kafka-compatible normalized/control/DLQ
topics, persistent consumer offsets, topic policy, bounded audited redrive, credentials, and crash
recovery. The local proof supplies no durable transport, deployed worker, or provider-compatibility
claim and does not weaken the external deployment gate.

PR 2D is also split at the transport boundary. **PR 2D-local** may use disposable PostgreSQL to
prove the trusted normalized-envelope-to-Evidence coordinator, immutable command/delivery receipts,
recoverable pending-grounding work, and the Evidence-owned fail-closed route decision projection.
It returns an acknowledgement-eligible durable outcome but does not commit an actual broker offset.
**PR 2D-runtime** later owns normalized Kafka consumption, persistent offset commit, deployed worker
composition, production connection pools/RLS, and end-to-end crash recovery against the selected
transport. Neither subphase may resolve Objects, release routes, or invoke Think.

**Objective:** make explicit V1 boundaries own the complete pilot path from source acquisition
through the Evidence ledger while preserving each custody gate.

**Build/output**

- Implement the subsequently approved pilot connector, installation/OAuth/webhook/poll/backfill,
  raw S3/Kafka, normalizer, checkpoint, retry/DLQ, and operator modules behind V1-local contracts.
  Phase 1 contributes no donor code; any later copied file still requires its own provenance and
  port approval and may not introduce old upward `services.domain` dependencies.
- A versioned, source-specific, model-free adapter from `NormalizedEnvelope` to
  `EvidenceCandidate`.
- Out-of-band provisioning/versioning for the correct V1 `SourceDescriptor`.
  `EvidenceCandidate` carries `source_instance_id`; the ledger loads the active
  descriptor and stamps its version. Revision capability cannot change for an
  existing source instance. Provision a new source instance when the capability
  changes; any in-place history rewrite is an unsupported architecture change
  requiring explicit design and complete requalification.
- An internal V1 normalized-topic Evidence writer/coordinator that reloads trusted
  tenant/source/installation authority, derives the append command locally, and records the trace
  from raw receipt and Kafka location to Evidence ID and append disposition. Missing or mismatched
  storage authority is quarantined; deferring Phase 5 readiness never permits an append under
  event-supplied authority.
- A durable `EVIDENCE_STORED_PENDING_GROUNDING` outcome for every accepted first head or head advance
  with semantic work. Before the normalized offset may advance, canonical Evidence and its append
  receipt, the expected but unclaimable route, an exact normalized-delivery/raw-lineage receipt, and
  one uniquely keyed recoverable grounding/readiness work item must all exist and agree. The work
  item stores or digest-binds the typed primary claim, candidate digest, captured project and access
  assertion, trusted authority/generation and policy versions, route ID, and recovery pointer.
- A permanent trusted route policy, conceptually
  `route_readiness_requirement = source_ingestion_v1`, attached by the coordinator rather than an
  envelope. The minimum shared claim fence is installed before the first such route is created:
  every singular, exact-recovery, and batch claim path requires a current `READY_FOR_THINK` decision
  for that policy, and a missing or other readiness state denies. Phase 2 has no writer for READY,
  so its routes are structurally unclaimable even if a worker is mis-scaled or a route-release
  switch is misconfigured. Existing non-production synthetic/document route policies retain their
  current behavior and cannot be selected by a Jira envelope or adapter.
- Typed durable outcomes for duplicate, historical, gap, conflict, malformed input, unsupported
  operation, access/lifecycle control, and quarantine. Historical/gap/conflict records receive
  `NO_ROUTE_COMPLETE` for the current delivery; gap/conflict still remain open in an operator repair
  queue.
- Normalizer-version pinning so a replay cannot silently change an immutable
  V1 payload.
- Explicit omission of `native_signal_type` in the initial adapter policy. Emitting a catalog-valid,
  pinned key requires the later Jira/source and model-behavior decision recorded in the Phase 0
  gate.
- A broker-confirmed normalized/DLQ publish path before the raw-normalizer offset
  commits, correcting the reference implementation's local-queue acknowledgement behavior without
  copying it.
- Think kept off through chart scaling and per-scope route-release configuration
  while this phase is qualified.
- Duplicate handling that revalidates trusted authority; rebuilds the candidate, primary claim,
  candidate digest, and locally derived command; then reloads the canonical Evidence/append receipt,
  original route, and uniquely keyed readiness work. A matching duplicate may idempotently create a
  missing work or delivery receipt after a crash and then be acknowledged while readiness remains
  pending. A new Kafka delivery appends only its own lineage receipt. A `DUPLICATE` append response
  alone never permits acknowledgement, and any command basis, candidate digest, Evidence, route, or
  primary-claim mismatch becomes a durable conflict quarantine.
- Explicit separation of custody and readiness. `EVIDENCE_STORED_PENDING_GROUNDING` is a completed
  normalized-delivery outcome and permits acknowledgement without Object resolution, current-access
  readiness, route release, or Think. Its linked readiness work remains open and unclaimable for
  later phases.

**How to test it**

- Golden and property tests for every adapter field, access/revision rule,
  descriptor version, and native-signal catalog/ceiling mapping.
- Differential tests run sanitized reference fixtures and the V1 source/normalizer
  behavior and require explained, approved differences. An end-to-end test from
  the same V1 commit/image runs source fixture -> raw S3/Kafka -> normalized
  Kafka -> Evidence plus `EVIDENCE_STORED_PENDING_GROUNDING` receipt and recoverable readiness work.
- Architecture tests reject donor imports, old Observation/source-evidence
  writes, and bypasses around the raw or normalized Kafka boundaries.
- Real-Postgres tests for first insert, valid head advance, duplicate,
  historical version, gap, branch/conflict, and concurrent appends.
- Prove the route truth table: first accepted head creates one unclaimable `ASSIMILATE` route and a
  pending-grounding handoff; a valid replacement does the same for `RECONCILE`; duplicate,
  historical, gap, and conflict create no additional ordinary Think work.
- Invoke every singular, exact-recovery, and batch claim API against a `source_ingestion_v1` route
  with missing and pending readiness and prove it returns zero routes; disabled workers or
  configuration alone do not satisfy this gate. Prove existing synthetic/document routes retain
  their current behavior and cannot masquerade as production ingestion routes.
- Test same command/same body, same command/changed body, different command/same
  identity, and same identity/changed body.
- Attempt to change revision capability on the same source instance and prove
  it is rejected; then test the supported new-source-instance procedure.
- Inject failure at each point inside and immediately around ledger commit, after Evidence/route but
  before readiness work, after readiness work but before the delivery receipt, after the receipt but
  before Kafka commit, and during two concurrent coordinator attempts. A redelivery either completes
  the one matching handoff or leaves the offset uncommitted; it never duplicates canonical state.
- Redeliver while the linked readiness work is pending, in progress, grounding-complete pending
  authorization, parked, quarantined, and ready. Every matching delivery points to the same work;
  current readiness is read separately from the immutable delivery receipt.
- Replay the complete fixture corpus twice and compare Evidence IDs, digests,
  heads, anomalies, receipts, and route counts.

**Exit gate**

Each unique candidate creates or reuses exactly one canonical Evidence and can
create at most one exclusive logical route and one readiness work item; replay
adds no Evidence, route, or work. A routed delivery becomes normalized-ACK-
eligible at `EVIDENCE_STORED_PENDING_GROUNDING`, after the complete durable
handoff above, even though its route remains unclaimable. Head state always
follows the declared revision rules. Failure before that handoff leaves the
Kafka offset uncommitted; a crash after it replays and acknowledges. The
selected provider fixture reaches V1 Evidence using only the consolidated V1
artifact. Object resolution, Phase 5 access readiness, and an LLM call are not
required to pass this phase.

## Phase 3 — Complete the durable pre-Think readiness coordinator

**Objective:** remove V1's append-to-binding race before Object logic grows more
complex.

Phases 3–5 form one integration unit: Phase 3 builds a fail-closed mechanism,
Phase 4 supplies the real grounding policy/catalog, and Phase 5 supplies
production authority and the only `READY_FOR_THINK` promotion. None is
production-complete until the combined tests are rerun under the Phase 5 runtime
roles. In particular, no Jira route is claimable during Phase 3 or Phase 4.

**Build/output**

- Two linked durable axes. The immutable delivery receipt records why Kafka custody transferred;
  append-only readiness transitions record what may happen next:

  ```text
  normalized delivery
    |-> no semantic route -> NO_ROUTE_COMPLETE
    |-> route exists -> EVIDENCE_STORED_PENDING_GROUNDING -> normalized ACK eligible
                          |
                          `-> PENDING_GROUNDING
                                -> GROUNDING_IN_PROGRESS
                                -> GROUNDING_PASS_COMPLETE
                                -> GROUNDING_COMPLETE_PENDING_AUTHORIZATION
                                      |-> Phase 5 only: READY_FOR_THINK
                                      |-> ACCESS_PARKED
                                      `-> QUARANTINED

  PENDING/IN_PROGRESS -> RETRYABLE_FAILURE -> PENDING_GROUNDING
                      -> IDENTITY_PARKED / QUARANTINED
  ```

  `EVIDENCE_STORED_PENDING_GROUNDING` is custody-complete but semantic-incomplete. Its delivery
  receipt is retained after the linked current readiness state advances to ready, parked, or
  quarantined.

- A binding-pass receipt containing Evidence/digest, extractor, resolver, and
  source-grounding-policy versions; relation and resolved/ambiguous/unresolved
  counts; completion time; and decision. Zero detected mentions is an explicit
  completed pass.
- A separate durable `NO_ROUTE_COMPLETE` receipt for Evidence whose append
  disposition creates no route. It does not pretend binding ran; gap/conflict
  anomalies remain visible and repairable after the normalized offset advances.
- Completion and concurrency proof for the shared claim gate installed with Phase 2. For every
  `source_ingestion_v1` first-head `ASSIMILATE`, head-advance `RECONCILE`, exact-recovery, and batch
  claim, it continues to require a current `READY_FOR_THINK` decision; a pending or absent readiness
  row denies. A later production-ingestion resource must opt into the same trusted policy before it
  is enabled. Phase 3 may write at most
  `GROUNDING_COMPLETE_PENDING_AUTHORIZATION` for a production-source route. It cannot write a
  claimable decision or use a test authority that is activatable in a production artifact/configuration.
- A bounded identity-block policy. After bounded retry, a required unresolved or ambiguous subject
  becomes terminal `IDENTITY_PARKED` for the current work generation: the exact input/raw reference,
  binding outcomes, reason, and redrive/correction state are durable and its route remains
  unclaimable. The original normalized offset already advanced at the durable Phase 2 handoff;
  repair does not depend on retaining Kafka custody.
- Idempotent resume logic. A background worker leases the one readiness work item and continues from
  its last durable transition. A matching Kafka duplicate only proves or completes the durable
  Phase 2 handoff and points to the same work; it need not wait for this resume to finish.
- A repair worker/command for stranded intermediate states.

**How to test it**

- Crash after Evidence commit, between individual bindings, after the final binding but before the
  completion receipt, during promotion to pending authorization, and during the Phase 5 promotion
  fence. Phase 2 separately proves crash recovery around Kafka acknowledgement.
- Run a Think worker concurrently during every intermediate state and prove it
  claims zero premature `ASSIMILATE` routes. Run the reconciliation ingress
  router concurrently as well and prove it claims zero premature `RECONCILE`
  routes.
- Prove missing readiness, pending grounding, in-progress, retryable, parked, quarantined, and
  grounding-complete-pending-authorization all yield zero Jira route claims.
- Test concurrent redelivery and two coordinator processes for the same input.
- Test zero-mention, all-unresolved, ambiguous, and successful passes.

**Exit gate**

There are zero assimilation or reconciliation route claims in Phase 3. Every routed Evidence has
one recoverable work item and is pending, retryable, terminally parked/quarantined for its current
generation, or `GROUNDING_COMPLETE_PENDING_AUTHORIZATION`; every unrouted item has
`NO_ROUTE_COMPLETE`. Matching duplicate delivery resumes the same work without creating another
Evidence or route, and grounding/model outages never hold the normalized Kafka partition after the
Phase 2 custody receipt. The Phase 3 mechanism is fail-closed and provisional: no Jira route is
claimable and no `READY_FOR_THINK` promotion is valid until the joint Phase 5 exit passes.

## Phase 4 — Implement minimum safe Object grounding

**Objective:** support a useful pilot without attempting general-purpose entity
resolution.

**Build/output**

- An idempotent catalog import that pre-registers the pilot's essential
  Organization, Project, System, Repository, and selected Person Objects from
  authoritative provider/directory IDs.
- A tenant- and source-instance-scoped mapping between provider ID, any current
  actor/entity ID, and V1 Object ID.
- Versioned deterministic extraction and resolution. Use authoritative exact
  source references to identify catalog entries, then exact unique canonical
  names/aliases for literal Evidence spans where appropriate. Do not use fuzzy
  or LLM resolution.
- Durable outcomes for resolved, ambiguous, unresolved, and no-candidate spans.
  Ambiguous candidates are never choices delegated to the LLM.
- A review/repair queue and an explicit reprocessing command after correction.
  Do not rely solely on V1's current binding-correction reconciliation for a
  State-only tenant.
- A policy for primary versus incidental identity:
  - at least one required primary Object resolved: the record may advance to
    `GROUNDING_COMPLETE_PENDING_AUTHORIZATION`, never READY in Phase 4;
  - required primary Object unresolved/ambiguous: keep the route blocked;
  - incidental unresolved mentions: retain and report them without necessarily
    blocking a correctly grounded record.
- For the proposed Jira contract row, a new first-class source-grounded
  Evidence-to-Object relationship for the owning project. The
  coordinator derives it only from installation-authorized native IDs, resolves
  it through the preloaded catalog, and records its provenance. The shared
  runtime must treat the relationship consistently in readiness, canonical
  context exposure, a separate typed field on issued Evidence, State target
  selection, admission authorization, source-revision reconciliation, and
  correction cleanup. Existing `bound_object_ids` and V1 mention bindings remain
  literal-span based; do not hide the metadata claim in them or manufacture a
  span from metadata.
- Keep metadata authorship as provenance unless a separate, explicit
  `authored-by` relationship is designed. Do not fabricate a text span when the
  author's name is absent from the content.
- Extraction coverage evidence: every content scan stores its candidates or an
  explicit no-candidate result, and sampled no-candidate records are reviewed.

**How to test it**

- Repeat catalog imports, provider renames, deactivation, duplicate human
  names, source-ID reuse attempts, and identical IDs in different tenants.
- Test exact-reference hit/miss, duplicate aliases, invalid/Unicode spans,
  overlapping names, same name across Object kinds, ambiguity, and unknowns.
- Use a labeled sanitized corpus to measure extractor recall as well as resolver
  precision; an unknown name the extractor never notices must not disappear
  from evaluation.
- Prove an inaccessible Evidence item cannot be bound by another tenant or
  unauthorized principal.
- Correct a binding after a test State has been written and demonstrate that
  the old Object's affected State is reviewed and closed/moved/quarantined, the
  corrected Evidence is reprocessed, and the stale State is no longer silently
  current.

**Exit gate**

Every grounding pass and candidate has an auditable outcome; labeled and sampled
coverage is measured; required unknowns block rather than guess; pre-registered
stable IDs ground the record through a real relationship or literal span; and
operators can correct both the binding and any affected State. Automatic Object
creation and general/fuzzy entity discovery are still intentionally absent;
versioned literal mention extraction is present. Successful grounding reaches
only `GROUNDING_COMPLETE_PENDING_AUTHORIZATION`; Phase 4 creates zero claimable
Jira routes.

## Phase 5 — Prove tenant isolation and access safety

**Objective:** make the path safe for real company data.

This phase can be implemented in parallel with Phases 3–4, but its joint gate
must pass before any Jira route can be claimed or real-data shadowing begins.

**Build/output**

- Trusted installation-to-tenant/source authority; envelope fields alone can
  never select another tenant or source.
- A lossless mapping from the V1 provider/`NormalizedEnvelope` access policy
  to V1 compartments and principals/groups. No runtime lookup crosses to the
  donor application. Unknown or unsupported policies are denied/quarantined.
- A schema inventory followed by fail-closed PostgreSQL RLS and write-side
  authorization on every tenant-bearing store reachable in the enabled flow:
  Evidence/descriptors/Objects/bindings/readiness/routes, assimilation jobs and
  batches, reconciliation ingress/scopes, run journal, retrieval/derived
  indexes, Object State, Investigations/Memory, and any enabled checkpoint or
  document tables. Runtime roles must be non-owner and lack `BYPASSRLS`; use
  forced RLS where appropriate. A missing tenant session must return nothing or
  fail, never grant broad access.
- Tenant-scoped S3/Kafka authorization and negative tests for unauthorized
  bucket prefixes, topics, consumer groups, and producer identities.
- A trusted semantic-worker `PrincipalContext` rule. Installation/tenant policy
  chooses the worker identity, compartments, group snapshot, and policy version;
  envelope fields cannot grant the worker scope. Retrieval and final admission
  recheck that authority.
- A durable route-to-principal/access-scope version and digest (or recoverable
  immutable snapshot) so retries of the same active workflow reconstruct the
  same originally issued principal. Before retrieval release and final
  admission, a live authorization/revocation store is consulted and can narrow
  or deny that recorded scope. A later revocation therefore overrides the
  recorded replay identity and any new attempt starts only through a defined
  policy.
- The sole production authorization transition from
  `GROUNDING_COMPLETE_PENDING_AUTHORIZATION` to `READY_FOR_THINK`. It is a compare-and-set over
  trusted tenant/source, current installation generation, active project/item lifecycle, current
  authorization policy/version and reconstructed principal digest, current Evidence head, and the
  exact resolved required primary claim. Missing, stale, unknown, conflicting, or narrowed input
  instead yields a durable `ACCESS_PARKED` or `QUARANTINED` decision and leaves the route
  unclaimable.
- A revocation race fence. Readiness selection, route claim, immediately pre-model execution, and
  final admission all recheck the relevant current authority pins. If revocation wins first, READY
  compare-and-set fails; if READY wins first, its version is stale at the next fence. An in-flight
  result is discarded and cannot create a State effect.
- Least-privilege service roles, credential rotation, webhook replay
  protection, audit records, and content/secret-safe logs, metrics, errors,
  quarantine, and DLQ records.
- A defined access-revocation behavior and target SLO.

**How to test it**

- Use the production DB role for negative tests: forged tenant/source,
  cross-tenant IDs, missing/wrong tenant session, direct table access, replay
  under another tenant, and cross-tenant Object references.
- Verify non-owner/non-`BYPASSRLS` behavior on every tenant-bearing table and
  deny unauthorized S3/Kafka producer, consumer, group, and object-prefix use.
- Exercise tenant-visible, restricted, unknown, group add/remove, stale group
  membership, worker-principal construction, and access revoked during ingest,
  retrieval, and admission.
- Exercise revocation/narrowing after the original pending-grounding delivery was acknowledged,
  after grounding, after READY/before claim, after claim/before model, during the model call, before
  final admission, and after derived State exists. The original content ACK remains valid; the
  control input gets its own receipt after overlay/invalidation and recoverable cleanup work are
  durable, without waiting for cleanup or Think.
- Retry an active route after group/policy membership changes and prove the
  attempt either reconstructs its recorded principal scope or terminates through
  the declared revocation path rather than widening or becoming unreplayable.
- Scan logs, metrics, errors, and DLQ/quarantine payloads for tokens, signatures,
  raw URLs, customer text, and other prohibited fields.

**Exit gate**

There are zero unauthorized rows, prompts, State effects, citations, or
telemetry disclosures in the test matrix. Rerun every Phase 3–4 grounding,
readiness, duplicate-resume, acknowledgement, concurrency, revocation, and
correction test under these production roles and principal rules; only that
joint run closes the integration gate. The gate must prove that pending-
grounding custody can be acknowledged without granting visibility or
claimability, and that only the current Phase 5 authorization evaluator can
produce `READY_FOR_THINK`. Before this exit passes, no Jira route is claimable.
Until a mutable access model for restricted ordinary records is proven, the
pilot remains tenant-visible only.

## Phase 6 — Complete delivery, recovery, backfill, and operator controls

**Objective:** qualify every V1 custody handoff, prove the Phase 2
broker-acknowledgement correction, and make every V1 failure recoverable.

**Build/output**

- V1-implemented and qualified installation/OAuth/webhook/poll/backfill/raw-S3/Kafka/retry/DLQ
  capabilities; donor behavior is evidence, not a production claim.
- The Phase 2 broker-confirmed raw-to-normalized handoff. The V1 producer's
  ordinary local-queue behavior must be replaced by an awaited per-message/batch
  delivery result (or a Kafka transaction/durable normalization outbox), with
  the same rule for DLQ publication.
- Three separate custody rules:
  - provider cursor/resume state advances after raw S3 and raw Kafka are
    broker-acknowledged;
  - raw Kafka offset advances after normalized output or its DLQ outcome is
    broker-confirmed/durably handed off;
  - normalized Kafka offset advances after the V1 coordinator reaches a completed delivery-custody
    outcome: `EVIDENCE_STORED_PENDING_GROUNDING`, `NO_ROUTE_COMPLETE`, completed access/lifecycle
    control, or recoverable `QUARANTINED`.
- Acknowledgement after `EVIDENCE_STORED_PENDING_GROUNDING` requires Evidence/append receipt, exact
  delivery/raw-lineage receipt, and its recoverable readiness work to be durable and mutually
  consistent. It does not wait for grounding, access readiness, route claimability, or Think.
  `NO_ROUTE_COMPLETE` does not close the operator repair obligation for a gap/conflict. A matching
  duplicate reloads or completes the same durable handoff and can acknowledge while pending; a
  transient/retryable failure before the handoff leaves the offset uncommitted.
- Bounded retry, leases/heartbeats, poison-event quarantine, DLQ redrive,
  backpressure, rate limits, and independent connector/route-worker kill
  switches.
- A source-specific backfill/live-watermark protocol. For the pilot, prefer a
  current snapshot of mutable items plus explicitly bounded history, rather
  than generating Think work for every obsolete revision.
- Operator commands and runbooks for stuck readiness, gap/conflict, descriptor
  mismatch, identity correction, DLQ redrive, source pause/resume, cursor reset,
  and delete/retract repair.

**How to test it**

- Inject process death and DB/Kafka/S3 outages before and after raw storage,
  raw broker acknowledgement, raw-offset commit, normalized broker
  acknowledgement, normalized consume, ledger commit, readiness-work creation,
  pending-grounding receipt, normalized-offset commit, binding completion,
  pending-authorization, Phase 5 readiness, and route claim.
- Prove that a crash after Evidence but before recoverable work does not acknowledge; a crash after
  the complete pending-grounding handoff but before offset commit redelivers, verifies the same
  Evidence/route/work, appends only missing lineage, and acknowledges without waiting for grounding.
- Test webhook redelivery/reordering, polling overlap and partial pages,
  invalid cursors/full resync, backfill/live races, provider 429/5xx/timeouts,
  token expiry, malformed poison records, and DLQ redrive.
- Exercise coupled-failure isolation from the single artifact: Think/provider
  stopped, Evidence worker stopped, normalizer stopped, Kafka unavailable, and
  one role saturating CPU/memory/DB connections. Healthy upstream roles must
  continue until their declared durable buffer/backpressure limit.
- Scale and restart every role independently and prove there is never a second
  poller, OAuth refresher, cursor owner, or revision-ordering authority for one
  installation.
- Run chronological and reverse-order histories, repeat a full resync, and
  compare provider active/in-scope records to V1 active/in-scope heads, and provider authoritative
  lifecycle controls to retained V1 inactive/denied heads, at the final watermark.
- At the model handoff boundary, prove that an `ASSIMILATE` route is
  acknowledged only after terminal workflow state; a `RECONCILE` route is
  acknowledged only after its durable scope is scheduled; crash before/after
  reconciliation acknowledgement reuses or resumes that scope; and crash after
  a semantic effect but before its terminal record cannot duplicate the effect.

**Exit gate**

Every record at all three custody boundaries is accounted; every accepted normalized record has a
durable pending-grounding/no-route/control/quarantine delivery receipt, is visibly retrying with its
offset uncommitted, or is durably parked for repair; no cursor/offset advancement skips its own handoff;
redrive is idempotent; and outage recovery drains the backlog without loss or
duplicate logical effects. The shared workflow-runtime owner signs the
route-settlement tests even though model quality remains out of scope.

## Phase 7 — Add observability, capacity proof, and disaster recovery

**Objective:** make the integration operable without inspecting source code or
customer content.

**Build/output**

- A privacy-safe trace chain:

  ```text
  provider cursor -> raw S3 receipt -> raw Kafka broker receipt/offset
    -> normalized Kafka broker receipt/offset -> envelope/command
    -> Evidence/disposition -> binding/readiness -> route/workflow
  ```

- Dashboards and alerts for connector/auth health, raw and normalized delivery
  receipts, consumer/checkpoint lag, append dispositions, command/payload
  conflicts, gap/conflict, identity outcomes, oldest unready work, route
  state/lease failure, quarantine/DLQ age, provider-to-V1 head drift, latency,
  throughput, DB contention, and cost.
- One V1 telemetry contract used by every role, with bounded tenant/source,
  worker-role, release-version, and image-digest labels. This makes the single
  release observable end to end without hiding which process is unhealthy.
- Immediate invariant alerts for worker-before-ready, unknown-to-broad access,
  acknowledgement without a durable receipt, missing eligible route, source
  head regression, and any tenant-isolation violation.
- On-call ownership and tested runbooks; retention, source disconnect, legal
  purge, tenant offboarding, backup/PITR, and disaster-recovery procedures.

**How to test it**

- Trace 100% of a production-shaped fixture/replay set without inspecting
  sensitive message content.
- Load and soak at the forecast peak plus agreed headroom, then stop and restart dependencies and
  measure backlog recovery against the company-specific targets approved before PR 2A-live.
- Restore a backup/PITR copy, rotate credentials, rehearse a schema migration,
  disconnect a source, and perform a scoped purge/offboarding exercise.
- Have an operator who did not write the integration diagnose and redrive each
  staged failure using only dashboards and runbooks.

**Exit gate**

Capacity, recovery, RPO/RTO, retention, and operational SLOs are approved. Every
fixture/live-shadow input has a terminal trace and every alert has an owner and
tested action.

## Phase 8 — Run shadow ingestion

**Objective:** compare V1 against real source truth without making V1 semantic
State authoritative.

**Build/output**

- A disposable/isolated environment deployed from the same V1 image and chart,
  using non-serving values and a separate consumer group/database namespace.
  Think stays fully paused. Scripted-provider tests run only against separate
  fixture routes that will never be promoted; a scripted `NO_CHANGE` would
  otherwise terminally consume a real route.
- Qualification of the V1 acquisition perimeter, not only the downstream
  adapter: offline raw replay plus provider sandbox/read-only tests with an
  isolated cursor. Compare raw hashes, normalized envelopes, cursor/head
  outcomes, access policy, and failure classification against the provider and
  donor fixture expectations. Never allow two pollers/token refreshers to own
  one cursor/credential lease.
- Automated reconciliation at a pinned tenant/source watermark covering raw
  receipts, normalized records, ledger dispositions, Evidence digests, current
  heads, binding/readiness outcomes, access decisions, routes, in-flight work,
  and quarantine/DLQ.
- Two full deterministic replays, a normal load period, a peak/burst, a
  backfill/full resync, token/connector restart, and the failure drills from
  Phase 6.
- A clean canonical bootstrap using the already-qualified same V1 artifact and
  configuration lineage for Phase 9. Pending routes in the disposable shadow
  store are not blindly released into the canary.

**How to test it**

Use these conservation checks at each watermark:

```text
raw records accepted for normalization
  = normalized broker-confirmed + normalization quarantine + retry in-flight
normalized received
  = EVIDENCE_STORED_PENDING_GROUNDING delivery receipts
  + NO_ROUTE_COMPLETE/control/quarantine delivery receipts
  + known retry in-flight with offsets uncommitted
route rows created = accepted first heads + accepted head advances
each pending-grounding delivery receipt -> exactly one matching readiness work item
each readiness work item <- one or more pending-grounding delivery receipts
distinct (tenant_id, route_event_id, grounding_work_id) across those receipts
  = readiness work keys
claimable route rows
  = created route rows whose current readiness is READY_FOR_THINK
  and whose Phase 5 authorization pins remain current
route claims where readiness is not READY_FOR_THINK = 0
Jira route claims before the Phase 5 joint gate = 0
provider active/in-scope {stable item ID -> revision, digest}
  = V1 heads whose current item/project lifecycle and authorization are active/in-scope
provider authoritative delete/move-out/project-removal controls
  or a certified complete-inventory reconciliation manifest
  = V1 retained heads whose current lifecycle/authorization is inactive or denied
```

Retained inactive/denied V1 heads are immutable audit history, not orphan active records. If the
chosen Jira API/authentication mode cannot prove a complete inventory or authoritative lifecycle
controls, the second equality remains explicitly unproven; absence never silently becomes deletion.

Sample access decisions and Object bindings with the company, but never dismiss
legitimate unresolved/gap/conflict results merely to improve a percentage. Each
must be classified, visible, and repairable.

**Exit gate**

There is 100% record accounting, zero unexplained content/head/access
differences, zero premature route claims, deterministic replay, acceptable
latency/throughput, and security and operations sign-off.

## Phase 9 — Run the company canary and activate Think for one scope

**Objective:** make the controlled pilot real by activating V1 semantics for one
small scope, without transferring ownership to or from another repository.

**Build/output**

- One consented tenant, one installation/resource allowlist, read-only access,
  quotas/backpressure, and independent intake and Think kill switches.
- A staged clean bootstrap with canonical V1 routes held: a small provider-
  current snapshot, live-only capture, then a bounded backfill. Any earlier
  real-model exercise remains in a disposable non-serving environment.
- A durable V1 scope-activation state keyed by tenant, installation, and
  resource allowlist, carrying an activation epoch and all provider/Kafka
  watermarks, for example:

  ```text
  CAPTURE_HELD -> READY_VERIFIED -> THINK_ENABLED
  ```

- An activation fence checked at route claim and final State write. It rejects
  stale pods from overlapping V1 chart revisions, delayed work from an old
  epoch, and duplicate connector/scheduler ownership. Chart/static/runtime
  checks prove that no legacy Observation/Think/fallback writer is packaged and
  exactly one acquisition owner exists per installation.
- After `READY_VERIFIED`, the shared runtime and model-behavior owners accept
  the Evidence/grounding/route contract, the activation epoch advances, and real
  Think is released for the canonical scope. Preserve raw data and normalized
  replay ability.
- Daily head/access/anomaly/readiness review during the agreed canary window,
  followed by a written promote/hold/rollback decision.

**How to test it**

- Exercise every in-scope native operation, a provider/model outage, source and
  route pause/resume, a process crash at activation, stale pods/leases after an
  epoch change, duplicate acquisition schedulers, delayed Kafka records, and
  replay filtering on a shared Kafka partition.
- Rehearse two rollback classes. Before any State effect, pause route release
  and roll back the one V1 image/chart/config through its compatibility window.
  After State effects, preserve immutable Evidence and State history, pause the
  affected route/serving scope, and use a model-approved V1 fix-forward,
  reconciliation, or restore procedure. Never switch back to the old semantic
  architecture or delete history to simulate rollback.
- Verify provider-current heads, normalized-to-ready latency, route handoff,
  access behavior, anomaly ownership, database contention, and cost.

**Exit gate — controlled-company-pilot ready**

The agreed observation window and operation coverage complete with no silent
loss, unauthorized access, duplicate semantic authority, unexplained head
drift, or unresolved high-severity operational issue. An operator can execute
every recovery runbook; the activation fence rejects stale work; one acquisition
owner is proven; and both applicable rollback procedures are exercised.

## Phase 10 — Mature identity and certify broader source scopes

**Objective:** move from a curated pilot to unattended ingestion across the
approved company scope.

**Build/output**

- Continuous HRIS/SSO/provider-directory synchronization and controlled Object
  creation from authoritative stable IDs.
- Cross-source identity linking, temporal aliases, deactivation, reversible
  merge/split/correction lineage, drift detection, and historical rebinding.
- First-class metadata relationships such as `authored-by`, `assigned-to`, or
  `belongs-to`, instead of pretending they are literal text mentions.
- Optional fuzzy/semantic candidate generation with confidence calibration and
  human approval. Trusted code or a human accepts identity; an LLM never mints
  canonical Object IDs directly.
- State-native scheduling/reprocessing after binding corrections and Object
  merges.
- A repeated certification package for each new connector/resource/revision/
  access combination using Phases 0, 2, 4–9.
- Restricted sources enabled only after their mutable access/revocation gate
  passes.
- Documents promoted separately. V1's current changed-section and
  removed-section semantic behavior must be corrected and tested before
  mutable documents are relied on for semantic truth.

**How to test it**

- Use a labeled identity corpus covering collisions, renamed/deactivated
  people, shared names, cross-source accounts, stale aliases, Object merges and
  splits, correction replay, and tenant/source-ID isolation.
- Measure precision and review burden by Object kind. A lower unresolved rate
  is never allowed to come from arbitrary matching.
- Re-run the complete contract, revision, access, crash, replay, shadow,
  canary, rollback, load, and recovery suite for every newly enabled matrix row.
- For documents, additionally test stable sections, moves/edits/removals,
  tombstones, entitlements, citations, and cleanup of State supported only by
  removed/revoked text.

**Exit gate — broad ingestion ready**

Only certified matrix rows are enabled. Identity corrections reprocess all
affected semantic work, restricted access fails closed and revokes on time,
documents remain off until their separate gate passes, and every enabled scope
meets the final definition below.

## What intentionally waits until after the first pilot

| Can wait | Cannot wait |
| --- | --- |
| Fuzzy or embedding-based matching | Stable tenant/source identity |
| LLM-assisted identity candidates | Pre-registered essential pilot Objects |
| Automatic Object creation from untrusted text | Provider-ID catalog mapping plus a real grounded relation/span |
| Cross-source identity federation | Explicit ambiguous/unresolved outcomes |
| Automatic merge/split decisions | Durable binding-pass receipt and route gate |
| Full organization/reporting graph | Correction plus affected-State cleanup/reprocessing |
| Identity self-service UI | Reviewable operator tooling |
| Chat, email, private records, mutable documents | Proven access for every enabled scope |

The controlled pilot is therefore not blocked by a perfect entity-resolution
system. It is blocked by unsafe guessing, silent unresolved identities, or
Think running before identity work finishes.

## Final ingestion definition of done

For each enabled matrix row, all of the following must be true:

- **Completeness:** at a pinned watermark, every accepted normalized input has a completed delivery
  outcome (`EVIDENCE_STORED_PENDING_GROUNDING`, explicit no-route/control, or recoverable
  quarantine), remains visibly retrying with an uncommitted offset, or is explicitly quarantined.
  Every pending-grounding receipt has exactly one recoverable readiness work item. Every accepted
  raw record is likewise normalized, visibly retrying, or durably quarantined. There are zero silent
  drops.
- **Canonical parity:** the stable-ID-keyed provider active/in-scope map is bidirectionally equal to
  V1 heads whose current lifecycle and project authorization are active/in-scope. Separately,
  provider authoritative delete/move-out/project-removal controls—or a certified complete-inventory
  reconciliation manifest—equal V1 retained inactive/denied heads. Those retained heads are audit
  history, not orphans. If the provider/auth mode cannot prove the second comparison, parity remains
  unproven rather than inferring deletion from absence. Both comparisons have zero unexplained
  content, revision, provenance, lifecycle, or access differences.
- **Replay:** redelivery and every tested crash boundary create no duplicate canonical Evidence,
  routes, readiness work, or effects; matching duplicates recover the pending-grounding handoff and
  acknowledge independently of semantic progress; later workers resume unfinished readiness; and
  the recorded principal/access scope is preserved for an active attempt.
- **Ordering:** no Jira route is claimable before the Phase 5 gate or without current
  `READY_FOR_THINK`; every accepted first head/head advance has exactly the expected handoff;
  ASSIMILATE and RECONCILE settlement obey their distinct durable boundaries; and suppressed
  anomalies are visible.
- **Isolation:** unauthorized negative tests expose zero rows, prompts, State,
  citations, object-store data, Kafka records, logs, metrics, or DLQ content
  across every tenant-bearing store; unknown access always denies or
  quarantines; runtime database roles cannot bypass isolation.
- **Reliability:** provider cursor, raw offset, and normalized offset each wait
  for their own broker/durable custody receipt; dependency and process failures
  recover without loss.
- **Operations:** gap, conflict, unready, and DLQ repair; source pause/resume;
  kill switches; and rollback have all been exercised from runbooks.
- **Capacity and recovery:** approved peak/headroom, latency, backlog, cost,
  RPO/RTO, restore, retention, purge, and offboarding gates pass.
- **Rollout:** disposable shadow comparison, clean bootstrap, scoped canary,
  one-artifact packaging proof, activation-epoch fencing, independent role
  rollout, and pre/post-Think V1 recovery rehearsals pass.
- **Sign-off:** ingestion, security/privacy, operations, shared workflow runtime,
  and model-behavior owners approve their boundaries.

## Absolute no-go conditions

Do not put real company traffic into an enabled scope if any of these remain:

- a raw-Kafka input offset can be committed before normalized/DLQ broker
  delivery;
- append can create claimable Think work before grounding readiness;
- a Jira route can become claimable before the Phase 5 authorization/security gate, or a missing
  readiness/authorization row defaults open;
- tenant/source or worker-principal authority can come from untrusted event
  fields, or any tenant-bearing store can bypass isolation;
- revision, delete/retract, native-signal, or access semantics are undefined;
- a required source subject has no real relationship/span and unresolved work
  can disappear or block a Kafka partition indefinitely;
- gaps, conflicts, quarantine, DLQ, and identity corrections lack a traceable
  owner and tested repair path;
- shadow work can accidentally consume routes intended for the canary;
- scope activation has no in-flight write fence, single-writer proof, or
  applicable post-Think V1 recovery procedure;
- ported code imports or writes legacy Observation/reasoning/domain schemas, or
  the release references a donor runtime artifact;
- the chart collapses roles into one process, credential set, service account,
  DB pool, or inseparable scaling unit;
- rolling N/N-1 compatibility is unproven, or an internal raw/normalized Kafka
  boundary can be bypassed by an in-process shortcut;
- two connector owners can poll, refresh credentials, receive webhooks, or
  advance the same installation cursor concurrently;
- backup/restore, load/recovery, kill switches, and on-call runbooks are unproven;
- restricted records or mutable documents are enabled before their separate
  access/reconciliation gates pass.

## Ordered execution checklist

- [x] Phase 0 engineering design: approve the package/contract/failure/access matrix, explicitly
  omit `native_signal_type`, and set the Phase 1 donor port set to empty. Closed by Sarthak Sharma,
  requesting project/change owner, on 2026-09-03; this selects no pilot and grants no production,
  data, credential, Jira, or Think authority.
- [x] Phase 1 local/provider-free engineering gate: accepted by Sarthak Sharma, requesting
  project/change owner, for commit `fc2e675fcaa79aa3b3b303d3c64700126dfc899e` and its recorded
  limits on 2026-09-03. External production qualification remains open.
- [ ] Phase 1 external gate: publish/sign the exact candidate and prove the target cluster,
  production access operation, rollout/rollback, isolation, and recovery.
- [x] PR 2A-local: qualify disabled loopback-only Jira acquisition with sanitized fixtures,
  synthetic credentials, bounded requests, generation/lease/checkpoint behavior, and no custody.
- [x] PR 2B-local: prove provider-neutral conditional raw-object capture, confirmed broker publish,
  and cursor-last ordering with deterministic memory fakes; durable runtime custody remains open.
- [ ] Pre-PR-2A-live owner gate: select the consenting company/source and approve its immutable scope,
  provider/auth/access assumptions, latency, capacity, backlog, revocation, RPO/RTO, retention,
  purge, and on-call targets.
- [ ] Phase 2: implement the selected intake path and ship the adapter, descriptor provisioning,
  Evidence writer, minimum shared `source_ingestion_v1` missing/non-READY claim fence, lineage,
  uniquely linked recoverable readiness work, and `EVIDENCE_STORED_PENDING_GROUNDING`
  acknowledgement tests in one release.
- [ ] Phase 3: ship the fail-closed binding-pass transitions, complete claim-gate concurrency proof,
  resume logic, and
  ASSIMILATE/RECONCILE concurrency and crash tests; stop at
  `GROUNDING_COMPLETE_PENDING_AUTHORIZATION` with zero claimable Jira routes.
- [ ] Phase 4: preload the minimal Object catalog, enable exact-only resolution,
  and operate unresolved review/reprocessing.
- [ ] Phase 5: pass production-role tenant, RLS, access, revocation, privacy, and sole-READY-
  promotion tests, then rerun the combined Phase 3–5 suite before any Jira route is claimable or
  real company data is admitted.
- [ ] Phase 6: prove broker-confirmed raw-to-normalized delivery and pass the
  three-boundary checkpoint, backfill, failure-injection, DLQ, route-settlement,
  and operator-repair tests.
- [ ] Phase 7: pass traceability, load/soak, backup/restore, disaster-recovery,
  retention, and on-call drills.
- [ ] Phase 8: reconcile real traffic and two deterministic replays in a
  disposable shadow environment deployed from the same artifact, with Think
  paused.
- [ ] Phase 9: run the allowlisted canary, advance the V1 activation epoch,
  reject stale/duplicate workers, and rehearse pre/post-Think V1 recovery.
- [ ] Declare only that matrix row controlled-pilot ready.
- [ ] Phase 10: mature identity and repeat certification source by source.
- [ ] Declare broad ingestion readiness only for the complete enabled matrix.
