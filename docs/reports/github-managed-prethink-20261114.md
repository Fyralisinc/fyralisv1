# GitHub managed pre-Think qualification — 2026-11-14

The local GitHub collaboration reference now reaches durable, currently authorized pre-Think
eligibility through Kubernetes-managed work. Think and route release remain disabled. This does
not certify the other sources, GitHub code/embeddings, employee identity integration or the target
cloud release. Domain/Cloudflare provisioning remains human-deferred.

See the [execution receipt](artifacts/github-managed-prethink-20261114.json) and the
[updated 17-capability matrix](artifacts/design-partner-source-readiness-20261114-prethink-v3.json).
The previous matrix, bounded operator-grounding receipt and failed/partial historical proofs remain
unchanged. Phase 4 remains active globally; this closes the local GitHub collaboration reference's
managed grounding/current-source-authorization/queue-eligibility gate in Phase 5.

## Requirement and lifecycle inventory

Requirement: a verified successor must reauthorize an exact canonical revision without changing
the work's original installation generation or creating another Evidence/route. Managed processing
must maintain current source/resource/item authority, recover after restart and leave durable batch
eligibility usable only while that authority is current. Neither a stored READY row nor a lease
grants permission after a source is paused, superseded or denied.

Affected producer: the shared `IngestionCoordinator` successful canonical handoff (Jira, GitHub,
Slack, Grafana, bounded and native-chat callers). New successful delivery receipts carry authority
from the trusted consumer input, never an extra producer wire field. Quarantine has no attestation.
Old receipts remain NULL, including old-offset replay; only a new verified delivery can supply the
missing witness. Immutable receipt comparison tolerates the historical NULL without updating it.

Affected consumers: the sole governed `AuthorizationCoordinator`; the exact grounder's claim,
actor and reader-adapter paths; Evidence single/batch/visible-ID/sequence reads; current and
historical document visibility functions; count-based and exact-event outbox claims; native role
composition/CLI; and database inventory, grants, hash lock and release packaging checks. Shared
visibility-function consumers inherit the current-state check; no Think runtime is invoked.
Document/aggregate writers and other sources retain their own canonical owners.

Added four forward migrations: `ingestion/007_verified_recapture.sql` adds the nullable witness,
its lookup index and optional scope-generation metadata; `connector_runtime/030_native_current_authority.sql`
adds an invoker-rights current-state check and extends existing visibility. Forward
`connector_runtime/031_native_authority_unknown_state.sql` preserves applied 030 bytes and makes a
missing/malformed state fail closed. Forward
`connector_runtime/032_native_unrouted_authority.sql` fences managed unrouted historical custody
that has no grounding work row. Ordinary current reads do not authorize such historical custody;
the private arrival-authorized custody/grounding reader remains available. Scope-generation
metadata prevents the projector from resurrecting an explicit denial from the same grant.
Ambiguous legacy denials without generation metadata stay denied. Known older-generation scope
heads may be replaced only by the newly approved generation's projection.
Installation/scope head writes also reject a lower generation even when its local authority version
is higher; the check runs under the existing head lock. A predecessor projector cannot overwrite a
successor denial. NULL generation metadata does not change the legacy scope payload digest, so
historical same-version scope replay remains idempotent without inventing provenance.

Added a bounded GitHub worker and production composition callable, bound the existing
`identity-repair-redrive` native CLI role, and added one local Kubernetes Deployment. The worker
derives the logical source from the existing onboarding policy and current database authority.
It scopes claims to tenant/source, uses one grounding thread and at most ten work items per tick,
registers exact repository/provider-user identities, projects approved access/current item lifecycle
and invokes the existing authorizer. It cannot acquire source data, claim batches, release routes
or call models. Its pod receives only the database Secret key and read-only config, with no GitHub
key, webhook secret, broker/object credentials, Kubernetes token or model credential.

The native reader check independently consults latest lifecycle state, runtime enabled/paused and
generation/digest, current Evidence head, verified recapture and current authorization head versions.
It prevents a stopped projector or an in-flight stale READY decision from bypassing a later denial.
Read consistency is PostgreSQL statement-snapshot consistency; actual future Think execution still
needs its existing pre-model/final-admission checks. No executing model batch is certified here.

Fixed an observed alternate read path: `get_many` skipped current visibility for non-document
Evidence. It now uses the same function as single reads; `visible_ids` inherits that correction.
Grounding's private arrival-authorized reader remains separate so preauthorization grounding does
not become a circular dependency. Its current reader protocol is complete.

Retired no wire format, receipt, migration, canonical writer or public command. Original work
generations remain immutable. The live Evidence image supersedes v3 and the manual-only grounding
pass is superseded operationally by the managed worker. Legacy trial sources without a managed
lifecycle retain their preexisting authorization contract; a previously managed snapshot cannot
vanish into that fallback. Owner: source-ingestion integration/root. Remove that legacy branch only
after supported trial deployments migrate and the existing direct-READY trial cleanup gate passes.
Historical NULL receipt handling is deliberate retained replay support, not an authority backfill
or a second writer. No source permission, history budget, model policy or callback URL changed.

## Executed proof

**Native/PostgreSQL correction and recovery.** Successor tests reject missing/stale/foreign-source/
wrong-connector/type witnesses and complete after a valid new native delivery. Original generations
and one Evidence identity persist; replay of a legacy NULL receipt does not fabricate attestation.
Managed GitHub tests cover a real native-normalizer fixture, source-scoped claims, exact repository/
actor grounding, current authorization, explicit denial across restart, pause/resume, runtime pause,
newer pending generation, ACTION_REQUIRED, unknown state, unrouted custody, legacy route policy,
expired-lease recovery and both claim APIs. Known prior-generation denial recovers only after a
newly approved successor and verified native recapture; a stale writer with a higher local version
cannot undo it. The exact
non-owner database role completes the entire worker with RLS; another tenant cannot see its work.
No superuser success is used as a substitute for that role check.

**Packaging/security.** Exact grant and function inventory checks pass, as do affected role-entry
binding checks and migration/release inspection. There are 223 migrations, with unchanged historical
SQL hashes and new manifest/new-file hashes. Reproducible wheel and execution outside the checkout
checks pass. New reads are explicit metadata dependencies; catalog writes are limited to the
existing Object writer's necessary tables. The function is not SECURITY DEFINER. Target-cloud
role installation, workload identity and signed release remain separate qualification.

**Local deployment and successor recapture.** A protected dump preceded rollout. All 3,777 existing
normalized receipts, 45 Evidence items and 45 append receipts match their pre-migration hashes
(excluding the newly added nullable column); zero legacy attestations were created. Original work
counts remain 43 from generation 1 and two from generation 2. Actual fresh provider polling then
produced verified generation-2 deliveries for all 43 current heads, allowing the managed authorizer
to reauthorize the exact existing work. Superseded revisions stay parked.

**Fresh real provider edit.** The user appended `FYRALIS-PRETHINK-20261114-B9F2` to issue #21.
Provider bytes containing that marker pass S3 object verification, exact raw Kafka/custody digest
and exact normalized Kafka/durable-receipt digest checks into
`ev_414c6e459c73e8ce36fb6284d37b1ab0`. Managed grounding runs once and current authorization reaches
`READY_FOR_THINK`. This is a new provider revision, not synthetic bytes or archived replay. The
issue and its provider-lifecycle projection add two canonical revisions: items/appends become
47/47, with 43 current heads and four superseded parked records. Forty-one ready records still
retain original generation 1 and are authorized by verified generation-2 recaptures.

**Worker-absent live fence and restart.** Stopped the managed pre-Think pod, then paused generation 2
through the durable lifecycle. Stored READY rows deliberately remained, but effective eligibility
fell 43 → 0. Single/batch/visible-ID/sequence reads and both native batch-claim APIs denied access.
Explicit resume restored 43 eligible heads. Backfill checkpoints, canonical identity, all 47 pending
outbox rows and predecessor capture count 123 stayed unchanged. Kubernetes replaced the pod with
a new UID and retained eligibility without duplicate grounding or canonical effects.

**Durable native batch eligibility.** Restored a protected copy of the actual database into an
isolated disposable database. Minimum 44 rejects with only 43 eligible heads. A four-event native
claim persists; a new ledger instance recovers the exact four IDs after lease expiry. The previous
owner cannot acknowledge or release the new owner's lease. Pause yields zero current eligibility;
resume/release restores all 47 pending rows and 43 eligible heads. The component test separately
proves an already-expired lease cannot recover while paused and can recover after approved resume.
The disposable database is removed; protected dumps and receipts remain. No live route was claimed
or published, and no semantic batch/model run was started. This qualifies the durable ready queue
and native claim contract, not execution of an assimilation batch.

## Findings, limits and remaining work

The managed test initially used an incomplete acquisition factory call/incorrect opaque-reference
scheme; corrected the fixture to the native constructor contract. More materially, the batched-read
bypass and missing non-owner Object trigger/reference-visibility grants were real gaps hidden by
owner-database tests. The worker's tenant scope must be set on a fresh session before REPEATABLE READ
begins; setting it inside an already started transaction failed. Executable current-read, role and
recovery checks now gate those failure families. A missing-state fault injection exposed SQL NULL semantics in the first guard; forward 031
corrects it without editing the already applied 030. A native NO_ROUTE historical producer exposed
a second work-row absence bypass; forward 032 fences that path, preserving its custody. Native
claim guards also apply outside the route-policy conditional, including legacy-policy routes. Default 219-migration assertions were updated to
223 without altering release database/version requirements or historical migration bytes.

The local workloads still use development images and the existing local database Secret. The
separate role proof does not establish that this cluster uses production workload identity or a
least-privilege cloud database login. Local readiness files indicate loop/dependency entry, not a
freshness SLO or stalled-loop monitor. Representative partner-scale grounding/catalog load, target
cloud release/Helm configuration and activation, secret/KMS/RBAC/encrypted recovery, administrator
identity and employee-to-provider ACL integration remain open. The pinned release pgvector 0.8.6
gate is unchanged; this machine's 0.8.7 environment is not relabelled a release qualification.

Other sources, GitHub code snapshot/CocoIndex/minimal graph/embedding operations, retained legacy
DLQ/version findings and all-source certification remain in the matrix. Stable ingress waits for
the user's resumption. No all-source or production design-partner-readiness claim follows from
this local GitHub reference gate, and the completion PR remains unmerged.
