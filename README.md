# Fyralis v1

This repository implements Fyralis as a modular monolith. Phases 0–7 provide executable contracts,
immutable Evidence, exact Object identity, a PostgreSQL Semantic Memory core with trusted
cited-language admission, deterministic authorized Retrieval and a journaled scripted Semantic
Loop plus restart-safe assimilation and reconciliation workers. The provider-free I8 proof routes
source and Object-identity corrections into explicit pending scopes, requires newest-head admission
even when no direct target exists, settles exact mandatory targets through the canonical Semantic
Loop and preserves Evidence, identity and Proposition history.

The dependency direction is:

```text
foundation -> evidence -> objects -> memory -> retrieval -> semantic_loop
  -> workflows -> answering -> app
```

`ingestion` owns the versioned normalized-source wire contract, trusted append-command derivation,
and pure source adapters, and depends only on public Foundation and Evidence contracts. The
temporary Jira Cloud trial lane now composes protected credential and Project selection, sealed
issue/comment capture, deterministic normalization, canonical Evidence plus exact Project/issue/
actor grounding, and provider-free Think rehearsal. Its local scale assay is synthetic; no live
Jira site, production intake path or external model is qualified. Future production connectors
must plug into the ingestion boundary; the existing synthetic and document proof paths remain
directly Evidence-facing.
`providers` plug into Semantic Loop contracts. `evaluation` depends only on public contracts and
test doubles.

## Commands

For the controlled Slack/Notion company-data handoff, start with
[`docs/runbooks/company-slack-notion-handoff-v1.md`](docs/runbooks/company-slack-notion-handoff-v1.md).
It covers direct hidden token entry into the encrypted local vault, read-only resource discovery,
reviewed scope activation, disposable database setup, sealed capture/import, exact preflight and the
explicitly acknowledged full Think drain. The older source-trial runbook is lower-level rehearsal
documentation, not the tester entry point.

For the Jira Cloud workstream, start with
[`docs/runbooks/jira-cloud-trial-handoff-v1.md`](docs/runbooks/jira-cloud-trial-handoff-v1.md).
It covers encrypted token entry, identity/Project discovery, reviewed activation, restart-safe
issue/comment capture, deterministic sealed normalization, canonical import, exact Think preflight
and provider-free scripted Think. The companion scale rehearsal proves only controlled local
behavior; JIRA-T6 facts and acknowledgments remain mandatory before any live Jira read or model
egress.
For the disposable owner sandbox at `sarthaaksharma.atlassian.net`, generate and import the staged
sanitized corpus using
[`docs/runbooks/jira-owner-sandbox-population-v1.md`](docs/runbooks/jira-owner-sandbox-population-v1.md)
before entering a Jira credential.

```bash
make setup         # create the uv environment
make architecture  # reject forbidden imports
make contracts     # reject public API drift
make release-contracts # test the PR 1A/1B release and deployment contracts
make release-check # validate pinned release inputs and donor-artifact guards
make release-candidate # build and locally qualify a candidate; never pushes it
make deployment-check HELM=/path/to/helm DEPLOY_VALUES=/path/to/values.json \
  RELEASE_DIR=/path/to/release WHEEL=/path/to/fyralis.whl
                   # bind the PR 1B chart to an exact local release manifest
make i0            # Phase 0 integration gate
make i1            # Phase 1 Evidence Ledger integration gate (requires local PostgreSQL)
make i2            # Phase 2 exact Object identity/binding gate (requires local PostgreSQL)
make i3            # Phase 3 trusted admission and Semantic Memory gate (requires local PostgreSQL)
make i4            # Provider-free signal-to-cited-readback walking skeleton (requires PostgreSQL)
make i5            # Phase 4 deterministic canonical Retrieval gate (requires PostgreSQL)
make i6            # Phase 5 scripted Semantic Loop gate (requires PostgreSQL)
make i7            # Phase 6 assimilation workflow/biography gate (requires PostgreSQL)
make i8            # Phase 7 reconciliation/identity-correction gate (requires PostgreSQL)
make test          # isolated tests, including a disposable PostgreSQL database when available
make check         # all static and executable checks
```

The installed release command surface contains `fyralis version`, `fyralis release inspect`,
`fyralis migrations inspect`, `fyralis migrations apply`, `fyralis roles inspect`, and exact
`run`/`live`/`ready` commands for the seven PR 1B roles. Migration execution requires
`FYRALIS_DATABASE_URL`, the installed bundle's exact
`FYRALIS_EXPECTED_MIGRATION_SET_DIGEST`, and a fresh 32-lowercase-hex
`FYRALIS_MIGRATION_ATTEMPT_ID`; inspection commands are read-only. Release inspection v2 validates
and reports the exact packaged migration and database-access policies. The release manifest remains
v1 for N-1 compatibility and binds those packaged bytes transitively through its exact wheel and
source-tree digests. Every PR 1B role command is intentionally fail-closed: liveness proves only
that configuration parsed, readiness reports disabled or runtime-unavailable, and `run` never
starts provider, transport, storage, Object, access, or Think work. The release
candidate target requires Docker with Buildx and public network access for immutable image pulls and
a fresh vulnerability database. It rejects a dirty Git tree, builds only for `linux/amd64`, uses
disposable PostgreSQL for migration proof, and writes local artifacts under `dist/release`; it does
not authenticate, push, publish, deploy, or sign. After an initial empty-output Grype invocation,
the builder makes at most two additional attempts (three total) before failing closed; once Grype
emits output, that report is validated without retry, so stale or invalid data and policy findings
cannot be retried away. A locally valid manifest still records `pending_external_oidc`; a later
authorized GitHub OIDC run must produce and verify the keyless signature before anyone can claim a
signed release.

The PR 1A-R image built from immutable Python 3.12.14 Azure Linux `linux/amd64` builder and
distroless runtime bases was locally artifact-qualified for that exact source revision: its
CycloneDX 1.6 SBOM passes the approved
fresh-database, fixed-and-unfixed High/Critical Grype gate with no exception. The final runtime has
no shell or package manager and no installed pip, setuptools, or wheel package or executable; build
tools remain in the discarded builder stage. The proof-run manifest records
`pending_external_oidc`; this is not a signed image, deployment, production, Jira, or Think claim.
That historical proof does not qualify changed PR 1B source or policy; an exact clean PR 1B
candidate must issue and validate its own manifest and proof artifacts.

PR 1B adds a strict Helm structure for `webhook-api`, `poll-backfill`, `raw-normalizer`,
`evidence-coordinator`, `identity-repair-redrive`, `assimilation`, and `reconciliation` plus the
existing migration command. Assimilation and reconciliation are the existing Think-bearing roles;
there is no nominal standalone Think Deployment. All replicas, autoscaling, migration, source
intake, route release, and Think switches default off. The chart declares exact per-role commands,
resource ceilings, connection ceilings, external Secret references, service accounts, hardened
Pod contexts, exec probes, and default-deny NetworkPolicies, and binds them to one validated release
manifest/image digest. Chart release names must be one DNS label without dots; long names are
truncated only with a hash of the complete identity. These are deployment contracts, not proof of
cluster admission, CNI policy,
cloud IAM, database grants/pooling, backup/restore, a runnable ingestion role, or Think activation;
those remain later gates.

PR 1C adds a local upgrade/recovery contract without making any role runnable. Migration attempts
use one stable ServiceAccount plus attempt-specific Job/Pod/NetworkPolicy identity, exact installed
migration bytes, a ten-minute deadline, no automatic retry or TTL, and an all-workloads-off render.
The proposed database-access policy inventories every existing application schema/relation/function,
revokes PUBLIC and mapped-role grants, rejects default or unlisted grants, requires pre-created
non-inheriting login roles, keeps
the two future ingestion roles at CONNECT-only, and locally verifies selected ACLs and escalation
denials for backup and the existing Think-bearing roles against disposable PostgreSQL 16 + pgvector.
A schema-scoped custom backup is taken under an
exported repeatable-read/read-only snapshot and restored into a verified-fresh database; tests compare
the exact migration inventory, schema digest, logical state, Evidence, and route state. See
[`docs/runbooks/deployment-backup-restore-rollback-v1.md`](docs/runbooks/deployment-backup-restore-rollback-v1.md).

That is local contract and disposable-database evidence only. The broad assimilation/reconciliation
grants are process-role ACLs, not tenant isolation or RLS proof. There is no production access-policy
operator command, production backup custody/PITR or RPO/RTO claim, actual N/N-1 cluster rollout,
target-cluster admission/CNI/IAM proof, DNS-qualified migration path, external OIDC signature, or
named release/database/security/operations approval. Phase 1 therefore remains non-green, all seven
roles remain zero-replica/unready/unavailable, and PR 2A plus Jira, Kafka, S3, runtime ingestion,
production data, route release, and Think remain prohibited.

Passing I0 proves only that the Phase 0 contracts and executable specification compose.
It does not claim that any runtime component is implemented or model quality is proven.

Passing I1 additionally proves the bounded Evidence Ledger path against disposable real
PostgreSQL: normalization, immutable append, exclusive routing, duplicate suppression and late
non-head preservation. It makes no Object, Memory, retrieval or model-quality claim.

Passing I2 additionally proves exact Object registration, source identity, aliases and append-only
Evidence binding. Ambiguous names remain explicit and create no Object. It makes no semantic Memory,
retrieval, model-quality or production claim.

Passing I3 additionally proves that runtime-buffered cited language becomes one trusted bound batch,
commits atomically to canonical PostgreSQL Memory and matches the independent reference model.

Passing I4 additionally proves the provider-free composition from synthetic Evidence through exact
Object binding, scripted lifecycle call, trusted admission, current-memory readback and one
access-valid citation. It does not prove full Retrieval, live-model quality, an external connector,
deployment or production operation.

Passing I5 additionally proves frozen-cutoff canonical Retrieval over authorized Evidence, Objects
and current/history Memory, with full Proposition provenance, candidate counterevidence, strict
Object scoping, deterministic budgets and explicit coverage. It does not prove live-model quality,
semantic-loop behavior, external connectors, deployment or production operation.

Passing I6 additionally proves bounded stateless model turns, immediate pinned Search, hostile
source-text escaping, one repair, deferred Memory batching, journal recovery/replay and fail-closed
invalid output through the scripted provider.

Passing I7 additionally proves ASSIMILATE-only outbox consumption, exact snapshot rehydration,
retry generations after stale Memory, immediate canonical visibility before acknowledgement and a
multi-signal biography that remains one coherent current Proposition with reconstructable history.
It does not implement reconciliation or grounded QA, prove live-model quality, select the dormant
Codex CLI adapter, authorize model calls, deploy the system or establish production operation.

Passing I8 additionally proves source-revision basis impact, append-only binding correction and
Object merge lineage, coalesced pending scopes, mandatory zero-target source admission, target-exact
fail-closed reconciliation, retry progression, exact execution identity, incomplete-coverage
visibility and crash replay without duplicate semantic effects. It does not implement grounded QA,
prove live-model quality, select the dormant Codex CLI adapter, authorize model calls, deploy the
system or establish production operation.

## Project record

Current progress, accumulated lessons, architectural decisions and explicit deferrals live under
[`docs/learnings/`](docs/learnings/). Repository instructions require meaningful updates after
implementation and testing work so the record remains useful across sessions.
