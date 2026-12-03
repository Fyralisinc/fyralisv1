# RLS backup boundary — December 3

## Requirement and inventory before the fix

The dedicated non-owner backup principal must capture all intended tenant rows through the native
PostgreSQL boundary, without weakening ordinary tenant isolation or obtaining write, ownership,
membership or BYPASSRLS privileges. Missing/filtered authorization must fail before an archive is
created; explicit correction must lead to exact native restore and a durable receipt. Preserve the
December 3 failed partial archive and all existing company data, captures and receipts.

The preceding native rehearsal failed at COPY of `current_gmail_mailbox_state` despite SELECT
ACL inspection passing. The active catalog inventory has 222 RLS-enabled tables, zero FORCE-RLS
tables. Security migrations produce the tenant policies; the current access-policy inventory names
all supported application tables/functions and the eleven deployment principals. The current
producer/consumer inventory is:

| Boundary | Owner and change |
| --- | --- |
| Principal issuance | Existing administrator-created role mapping; no new role issuer/credential mechanism |
| Grants and RLS bindings | `apply_database_access_policy` binds the designated backup role; existing ACL/attribute/membership/owner checks remain |
| Admission/inspection | `inspect_database_access_policy` and backup preflight share exact named-policy checks across every table in the selected schemas |
| Authorized reads | Backup-only SELECT policies, ordinary tenant policies preserved; dump runs with RLS enabled |
| Staging/custody | Exclusive mode-0600 archive and exported read-only repeatable-read snapshot; locks retain policy/table definitions through dump |
| Publication | Local canonical recovery receipt only; no source/Think/release publication or activation |
| Durable recovery | Fresh-target restore, exact source/target logical/schema/capability comparison, dump/tool/TOC bindings and access-policy inspection |
| Wiring | Repository search finds these APIs in their defining modules and deployment tests, no active service composition; historical GitHub backup/transport helpers are separate and are not promoted/run |

## Minimal implementation and lifecycle

Add one `fyralis_backup_read_all` permissive SELECT policy, scoped only to the explicitly mapped
backup role, to each existing RLS table during administrator access-policy application. Reapplication
replaces only this owned binding. Do not enable/disable RLS, alter tenant policies, add DML grants,
change ownership or grant memberships/BYPASSRLS. Application rejects restrictive policies that
would filter backup reads and rolls back; it does not delete them to manufacture access.

Require the exact role/command/predicate/permissiveness shape and no applicable restrictive SELECT
policy. The preflight rejects unsafe role attributes/memberships too. Acquire ACCESS SHARE locks
on the exact inventory of tables before this check and retain them through exported-snapshot dump.
Read/write traffic remains possible; concurrent policy/table DDL waits. No latency/RTO claim follows.

Use `--enable-row-security` only behind this complete-visibility admission. Merely adding the flag
would permit silently filtered dumps; merely adding a permissive policy leaves pg_dump's default
row-security-off rejection. The behavior is documented in [PostgreSQL 16 pg_dump](https://www.postgresql.org/docs/16/app-pgdump.html).
Keep existing COPY format: native restore uses a fresh database with newly created owner-held
tables, rather than loading into an already protected runtime target.

Admit native POLICY/ROW SECURITY/SEQUENCE OWNED BY/DEFAULT TOC descriptors with the existing exact schema fence. Bind complete
policy definitions/roles into schema hashing using the new `v2-rls` hash domain. Historical receipt
wire shape, image pins and opaque recorded v1 hashes remain readable; no old receipt or hash is
rewritten. New source/restored snapshots use the same expanded hash. No mixed old/new comparison
is claimed.

The first complete native run uncovered a second affected boundary: the fixed ten-schema dump
omitted `product_private` and `tool_execution`. Post-restore access inventory rejected the missing
objects. Current schema selection now comes from the existing verified access-policy inventory
(twelve schemas), shared by dump, admission, TOC and schema digest. Historical ten-schema receipts
remain parseable through an exact legacy tuple; that tuple cannot issue a current backup or pass
current complete-archive validation. The legacy tuple is evidence-reading compatibility, not an
alternate active backup. Its owner is recovery tooling; retention/removal requires an explicit
historical-evidence retention decision and proof that no retained receipt needs the parser.

Modified: access tooling, backup admission/arguments/schema digest/TOC and scoped tests. Added:
backup-role RLS bindings and shared inspection. Superseded: ACL-only backup readiness and a schema
hash that omitted policy bodies. Removed: that incomplete current qualification assumption; no
historical code/data/migration/artifact deletion. Table/column schemas, migration files, policy JSON,
configuration, deployment images/resources, credentials and source states are deliberately unchanged.
Only disposable synthetic databases receive new policy DDL. No new service, feature flag, schema
migration, dual path or automatic scheduling. Historical receipt compatibility is deliberate; no duplicate active backup architecture is introduced.

## Executed proof

The original December 3 failure remains in `recovery-core-20261203`. The new serial native
attempts and all their archives/logs remain in private versioned directories:

- Attempt 1: correction/backup succeeds, restore fails exact inventory inspection because the old
  dump omitted two current schemas. Three other scoped native cases pass, including the existing
  non-owner role gate. That access implementation is unchanged afterward, so its proof is reused.
- Attempt 2: complete dump reaches TOC validation and rejects SEQUENCE OWNED BY. Cleanup safely
  refuses a still-closing client. Both synthetic databases/eleven roles are preserved until exact
  OID/zero-client checks retire them; compact before/after custody and full archive are retained.
  Final target/role absence passes; no force/disconnection. Cleanup now uses the existing bounded
  closing-client wait pattern, rechecks OID/clients and still refuses active clients.
- Attempt 3: complete dump rejects DEFAULT. Inspect every entry of the complete retained native
  archive before rerunning: all 2,642 entries then pass the corrected exact-schema validator.
  This replaces the earlier incomplete, descriptor-by-descriptor repair approach. Both other native
  cases pass; all owned databases/roles retire and final catalogs equal their baseline.
- Attempt 4 at 14:37:10 UTC: **three scoped native cases pass, zero skips**, against original-ID/
  mount-bound PostgreSQL 16.15 / pgvector 0.8.7 and its exact image. The complete-operation node
  `test_snapshot_backup_fresh_restore_and_exact_state_receipt` proves ordinary unbound/tenant reads,
  denied SET ROLE, backup read of both tenants and denied DELETE; missing, filtered, PUBLIC,
  restrictive and originally failing Gmail-table policy rejections before archive creation;
  actionable inspect/reapply feedback and explicit successful correction; restrictive-policy
  application rollback; schema hash invalidation/restoration; blocked concurrent policy alteration;
  native dump; wrong-version target rejection then corrected restore; nonempty-target rejection;
  exact two-tenant canonical items/outbox; complete source/restored snapshots; exclusive canonical
  receipt and tamper/digest denials. The other two cases preserve unreviewed-object rejection and
  sequence-definition hashing. The final archive contains 248 backup policies for the fresh current
  migration set; the earlier active-host RLS inventory (222 tables) is a different deployed scope,
  not silently upgraded by this proof.

Final provider-free contract evidence: 17 recovery cases plus eight matching access-policy cases
pass, zero skips. The final focused TOC node separately exercises all four added descriptors and
outside-schema denials. No unrelated suites or unavailable historical artifact test is run. Scoped
Ruff lint/format and whitespace checks pass. Existing test bodies retain all prior native restore,
archive, compatibility, canonical/handoff and authority assertions; no new proof framework.

Fresh-process read of the saved attempt-4 receipt verifies strict canonical parsing, matching
archive digest, exact twelve schemas, current version and equal source/restored snapshots. All
2,642 native TOC entries admit. The canonical receipt SHA is
`d3f467e5212439364d6a829f1ab5dda9bca328377e69e5ca59c638ed01d2cabd`.
Artifact marker hashes in this test are synthetic; this is not signed-release/artifact promotion.
Historical ten-schema receipt reading and current incomplete-archive rejection have component
proof; no historical archive is replayed or rewritten.

Private custody parent:
`/home/sarthak/fyralis-live-qualification/production-foundation-20261201`, children
`rls-backup-core-20261203-attempt1` through `attempt4`. Preserve full logs, dumps, native results,
TOC correction scan, attempt-2 exact retirement receipts and attempt-4 cold receipt/source pins.
All synthetic DBs/roles retire; final database/role catalogs equal baseline. No company database
copy, original data mutation, forced disconnect or retained owned database. Free space after final
native run: 8,100,343,808 bytes. No new observer/service remains.

## Operational observation and remaining scope

At 14:36:44 UTC GitHub has **46,406/85,181** target inputs cached, 38,775 missing, zero published
vectors; global cache 93,170 is not target coverage. At 14:36:34 the exact managed worker is Ready,
zero OOM/restarts observed, unchanged 2 CPU/2 GiB, unchanged source flags and all 56 explicit
Think/release flags false. Full indexing, exact vector/current-authorized-read/cold restart and
sustained memory remain open. No worker or provider runtime is changed by this patch.

Requirement → affected access/dump/hash/restore paths → successful correction/full native proof
is closed for this **disposable local PostgreSQL core**. No new permissions, migrations or images
are applied to live databases/deployments. Production backup rollout must reconcile its exact
runtime/migration inventory and explicitly bind the approved backup principal. Coordinated Kafka/
object/key/credential recovery, stale restored grant safety, representative workload/history/
retention, measured RPO/RTO, exact release and external qualification remain open. The synthetic
run's elapsed time is not a representative RTO measurement. No model/provider calls, paid use,
allowance increase, paused-run continuation, source reconnection or publication is performed.
