# V1 deployment, backup, restore, and rollback runbook

- **Version:** PR 1C local contract, 2026-09-03
- **Status:** proposed procedure plus disposable PostgreSQL evidence; not production authorization
- **Scope:** the one V1 artifact and its existing 46-migration schema, with all seven runtime roles
  disabled and unavailable

This runbook records the PR 1C lifecycle contract. It does not authorize a cluster, credential,
company database, registry write, provider, connector, route release, or Think. No Jira, Kafka, S3,
raw custody, Object/readiness persistence, access overlay, or ingestion worker is implemented here.

## Required authority and inputs

Before an environment rehearsal, the release/platform, database/security, runtime/operations, and
platform/security owners must name the disposable environment and approve their portions of the
procedure. Production use additionally requires an externally signed artifact, approved backup
custody/PITR and RPO/RTO, production credentials, and a separate change authorization.

Use only:

- one clean committed V1 revision, its exact manifest-v1 release candidate, wheel, image digest,
  CycloneDX SBOM, Grype report, and externally verified signature when that gate exists;
- the 64-lowercase-hex migration-set digest reported by `fyralis migrations inspect` and
  `fyralis release inspect`;
- the exact `fyralis-database-access-policy-v1` bytes/digest reported by release inspection v2;
- PostgreSQL major 16 with pgvector 0.8.6, the application schema absent or at exact supported
  per-component migration prefixes, and six distinct pre-created `LOGIN NOINHERIT` roles for
  `migrator`, `backup`, `evidence-coordinator`, `identity-repair-redrive`, `assimilation`, and
  `reconciliation`;
- separately managed credentials. The repository policy never creates a role or credential;
- a new random 32-lowercase-hex migration attempt ID and an approved database Pod namespace/label;
  the PR 1C NetworkPolicy has no DNS egress, so the migration Secret's database URL must use a
  directly routable literal address for this contract. Service-name/DNS operation needs a later
  environment-qualified policy and CNI proof.

Do not put a password, connection URL, token, dump content, or Secret value in command arguments,
logs, receipts, Git, or generated values files. The distroless image has no shell or package manager;
use approved external or ephemeral diagnostics.

## Immutable preflight

1. Verify the exact manifest, wheel, SBOM, scan report, image digest, clean source identity, lock,
   release policy, migration digest, and database-access policy through the release and deployment
   checks. Manifest v1 is intentionally retained for N-1 compatibility; runtime inspection v2
   directly validates the packaged policies.
2. Render the normal release with `migration.enabled=false`. The validator must find seven
   zero-replica Deployments and no migration ServiceAccount, NetworkPolicy, or Job. Source intake,
   route release, Think, autoscaling, and every per-role enabled switch must be false.
3. Inventory the database version, pgvector version, application schemas, migration ledger, owners,
   roles, memberships, ACLs, and active sessions. Record PUBLIC and mapped-role ACLs for the
   transactional applier to revoke. Stop on an unknown schema/object/function, unknown, changed, or
   duplicate migration identity, per-component non-prefix history, unexpected owner, unlisted
   grantee (including a column ACL), custom default ACL, role membership, unsafe role attribute, or
   nonempty unreviewed target.
4. Capture environment-specific admission, NetworkPolicy/CNI, IAM, database-topology, storage,
   Secret-delivery, and image-pull evidence. PR 1C's local render does not prove any of these.

## One migration attempt

Create a copy of the strict migration values with only the exact image, all false gates, and:

```json
{
  "migration": {
    "enabled": true,
    "attemptId": "<32-lowercase-hex>",
    "migrationSetDigest": "<64-lowercase-hex>",
    "databaseNetwork": {
      "namespace": "<approved-database-namespace>",
      "podLabel": "<approved-database-pod-label>"
    }
  }
}
```

Run `scripts/check_deployment.py` with the same exact release inputs as `make deployment-check` and
add `--migration-output-dir <new-empty-private-directory>`. The checker writes, exclusively and
mode 0600, exactly:

1. `00-service-account.yaml` — stable migration identity;
2. `10-network-policy.yaml` — attempt-specific in-cluster namespace/pod-label TCP/5432 egress;
3. `20-job.yaml` — attempt-specific no-retry Job with a 600-second deadline.

The destination must not already exist. Apply the stable ServiceAccount first, then the
attempt-specific NetworkPolicy, then the Job. Do not install these as Helm hooks or as part of the
ordinary release history. Before Job creation, verify all seven Deployments remain at zero replicas
and every gate remains false.

The container must receive `FYRALIS_DATABASE_URL` only from the deterministic external Secret,
plus the rendered expected migration digest and attempt ID. It validates both before database I/O,
takes the transaction-scoped migration advisory lock before ledger DDL, verifies the existing
ledger, and applies the unchanged forward migrations. `backoffLimit: 0` means a failure is not an
implicit retry.

Capture the Job and Pod UID, attempt ID, exact image ID/digest, migration digest, timestamps, final
condition, container exit code, restart count, event summary, and a digest of redacted logs. Inspect
the database migration ledger independently. A zero exit alone is insufficient.

On verified success, delete the completed attempt-specific Job and NetworkPolicy, then delete the
stable migration ServiceAccount only after no migration Pod uses it. On failure, retain the failed
objects long enough to capture evidence; never mutate or recreate the same Job identity. Resolve the
cause, explicitly remove the failed Job/NetworkPolicy, and render a new attempt with a new attempt
ID. Never delete migration-ledger rows, edit migration checksums, or run a down migration.

## Proposed database-access application

`deploy/release/database-access-v1.json` is a closed exact inventory for the current schema. A
separate database administrator—not any mapped application role—applies it under the migration
advisory lock and immediately runs the inspector in the same controlled change. Application is
idempotent and transactional. It revokes PUBLIC and mapped-role database/schema/relation/function/
column privileges before granting the exact matrix and setting database-scoped search paths.

The repository currently provides the tested `fyralis.app.database_access` API but intentionally no
production administrator CLI or credential-loading path. The disposable tests call that API
directly. A named database/security owner must approve the role names, invocation/receipt mechanism,
and production matrix before this step can be operationally claimed.

The two future ingestion roles receive CONNECT only. Backup receives SELECT on the exact tables and
sequences, with no TEMP or writes. Assimilation and reconciliation receive the existing broad
Think-bearing process privileges needed by current workflows. Those grants are database-wide across
tenants and therefore prove process ACLs only: they do not prove RLS, tenant isolation, access
revocation, or authorization correctness. Do not start those roles from this runbook.

## Backup and fresh restore

The local proof uses the pinned host PostgreSQL 16 `pg_dump`/`pg_restore` binaries and a pinned
PostgreSQL 16 + pgvector 0.8.6 database image. It:

1. logs in as the exact read-only backup role;
2. begins `REPEATABLE READ READ ONLY`, verifies both settings, exports one snapshot, and captures
   version, vector, migration-inventory, schema, and logical-state digests in that snapshot;
3. creates one new mode-0600 custom archive exclusively, dumps only the nine exact application
   schemas with `--no-owner --no-privileges --strict-names`, and validates the archive TOC against
   an allowlist. A failed partial archive is retained privately for explicit review/removal;
4. checks the archive digest again, rejects an archive with an unapproved schema, object class, ACL,
   or global entry, and refuses a target already containing any application schema;
5. restores through standard input as the real migrator login with `--exit-on-error`,
   `--single-transaction`, `--no-owner`, and `--no-privileges`;
6. reapplies and inspects the database-access policy separately as administrator; and
7. logs in as backup on the target and requires exact source/target migration inventory, PostgreSQL/
   vector capability, schema digest, logical-state digest, Evidence ID/content, and route state.

The canonical local receipt binds the previous/current artifact evidence, migration inventory,
database image, access-policy digest, tool versions and binary digests, snapshot mode, archive
digest/size/TOC/schemas, and source/restored database digests. It is exclusively created, canonical
JSON and self-verified. The tested PostgreSQL path derives database and archive observations from
actual operations; its receipt uses synthetic artifact identities because no exact post-commit PR 1C
candidate exists yet. A separate local loader proves the available PR 1B artifact's exact migration
bytes. The module has no arbitrary-target entry point, the receipt records observations without
claiming that policy application or restore ran, and it is not a production custody receipt or
attestation.

The exact unpublished PR 1B manifest/wheel, when locally present, is accepted as manifest v1 and is
proved to carry byte-identical migration inventory and migration-set digest to current PR 1C. Since
there is no reviewed schema delta, any N/N-1 inventory difference fails closed; the only supported
result is `exact_no_schema_delta`. This does not yet prove a whole-release mixed-version cluster
rollout or old/new running worker compatibility.

## Rollback

Rollback is artifact/chart rollback, never schema history reversal:

1. stop and preserve evidence from a failed migration or rollout;
2. keep every workload disabled and route/Think gates false;
3. verify the target database ledger has exact supported per-component prefixes for the selected
   artifact. Under the current PR 1B/PR 1C relation it must be exactly identical;
4. redeploy the previously verified image/chart/values and independently verify its digest and
   zero-replica state; and
5. repeat role-policy and database state inspection. If a future release adds an expansion, its PR
   must supply an explicit N-1 compatibility record before this procedure can accept the delta.

Do not restore an older backup over a newer database as application rollback. A disaster restore is
a separately authorized recovery event with data-loss bounds, custody, retention, PITR, and RPO/RTO
decisions.

## Current proof and open gate

PR 1C locally proves strict render/mutation contracts, migration-ledger integrity, closed-world role
ACLs on disposable PostgreSQL, a real snapshot backup/fresh restore, exact state equivalence, and
archive tamper/TOC rejection. When the locally available unpublished PR 1B manifest/wheel is present,
the conditional artifact loader also proves its migration bytes equal current PR 1C; that is neither
durable candidate evidence nor whole-release rollout proof. No SQL migration byte or runtime
dependency changed.

Phase 1 remains **NON-GREEN/PENDING** until named owners approve and execute the missing external
evidence: a clean exact PR 1C release candidate and OIDC signature, target-cluster admission and CNI/
IAM/DNS/topology checks, controlled access-policy invocation, whole-release N/N-1 disabled-workload
upgrade/rollback, production-grade backup custody/PITR/RPO/RTO, and operational sign-off. Until then
all seven roles remain zero-replica, unready, and unavailable; PR 2A and every Jira/provider,
Kafka/S3/custody/coordinator, production-data, route-release, or Think action remain prohibited.
