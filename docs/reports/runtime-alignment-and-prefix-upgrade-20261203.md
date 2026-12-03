# Recovery runtime alignment and prefix upgrades — December 3

## Requirement and actual deployed inventory

Do not pair a fresh candidate's successful recovery proof with an older deployed schema or
silently migrate a running source to make a backup gate pass. Establish actual artifact/schema
alignment, preserve prior data through any reviewed forward migration, and qualify exact backup/
restore only after that migration. The current worker/data remain undisturbed.

Read-only catalog queries are bound to original PostgreSQL container IDs/mounts and database URLs
resolved from the actual deployment environment. PostgreSQL 16.15 / pgvector 0.8.7 is common.
No company payload rows are read by this audit.

| Running database profile | Applied / candidate | Missing migrations | Missing candidate objects | Candidate function violations | Backup-only policies |
| --- | --- | --- | --- | --- | --- |
| GitHub | 228 / 279 | 51 | 29 | 1 | 0 |
| Fresh | 245 / 279 | 34 | 25 | 1 | 0 |
| Slack | 245 / 279 | 34 | 25 | 1 | 0 |

All registered migration checksums match source, with zero unknown migrations or extra candidate
objects. This is a version-alignment gap, not evidence of corruption. Each component is a valid
source-file prefix. Fresh and Slack share an inventory; GitHub is not simply a smaller version of
it: GitHub has retrieval prefix14 versus collaboration13, but connector prefix32 versus49.
Full technical deltas stay in private custody. No migrations, policies or grants are applied live.

Affected producers/consumers: packaged migration manifest/files and access-policy inventory;
`apply_migrations`; source database migration ledger; reviewed administrator policy binding;
`run_snapshot_backup`/fresh-target restore and snapshot comparison. Runtime roots still use old
pinned images/overlays. Existing bootstrap container env is not the database identity: active URLs
and actual namespace names are used after initial failed lookup assumptions. The stopped original
local-qualification database stays stopped.

## Candidate wheel preparation, not release qualification

Using the existing build helper, stage a wheel plus locked requirements from clean source
**fe34da3e26aad3aa8ea1d13a505a16f4778c7e7d**. Source tree digest:
`53c4cbd9fea6e59ce41dd80cdfa9eea1b8cc3facc2574be1e4827a5d54b3f0d9`.
The workspace uv0.9.26 mismatches policy0.12.9. Download the exact isolated tool, verify its
[PyPI distribution SHA](https://pypi.org/pypi/uv/0.12.9/json), and use that binary with installed
Hatchling1.32.0; do not relax tool pins or replace the workspace uv. Build-group frozen/inexact
sync, lock check, wheel build and locked requirements export complete without model execution.

Source dependency, migration-hash-lock, Docker/release-configuration and deployment-source checks
pass. Archive member checks pass. The wrapper initially passed a Path to the member validator;
correct its documented iterable-of-names input and validate the already built wheel without
rebuilding or weakening the gate. Wheel migration/access-policy bytes match source. All **864**
packaged Python modules also match the checkout, including the stream fix and backup policy code.

- Wheel SHA: `d6ff2efaf86e6965f2478de57e9b4b7b6f646035852f786a5b41a8695a8ea9a1`.
- Locked requirements SHA: `7ef77a083d5253e221cbdc4667140cf435bab93d53d9a5c3b11c789dc0a7eefa`.
- Packaged migration count279; digest `525cdf54c0776ac787ab3c72a1ca835540bf3ecc7ec27a695f00f34b474f59d5`.
- Access-policy SHA: `34adee96b78d0f8d548de93a1e4f795a2778b232b7c16a1e4543f1821d9f5706`.

This is wheel staging only. No image, SBOM/scan pass, image/dependency runtime proof, signature,
registry publication, version bump, Git tag or deployment. The full builder would also run a
separate model smoke test and disposable database containers; it is not invoked during the ongoing
index build. Later documentation/test commits do not relabel the wheel's original source pin.
Byte linkage is not a replacement for exact frozen-image qualification.

## Minimal upgrade/recovery core and lifecycle

Add technical-only prefix fixture `ingestion-deployed-prefixes-20261203.json`: per-component counts
and inventory hashes captured from actual catalogs. No credentials or company data. The test
reconstructs selected SQL bytes in an isolated temporary migration root and verifies their captured
inventory hash before applying. It does not claim possession of an old image or signed manifest.

Extend the existing native recovery test module with two parameterized cases, one per distinct
profile. Use the existing administrator-owned disposable DB/role helper. Each case has an empty
owned baseline database and separate fresh restore target; no live database copy is made. The
baseline holds one fictional Evidence item and outbox row. Candidate access-policy application
must reject its incomplete inventory. Apply the full current bundle twice, then verify preservation
and exact new-schema recovery with the inspected non-owner backup role on both sides.

Added: qualification fixture/test and proof artifacts. Modified: tests/documentation only. No
application, schema/migration file, configuration, source state, credential, permission, worker or
resource setting changes. No implementation is superseded. Historical failures/receipts and all
migration bytes remain. Retain old-prefix regressions as upgrade witnesses; they are not a runtime
compatibility branch. Deployment qualification owns them; retirement requires explicit supported-
profile review and a mapped replacement, not refreshing a digest to silence a failure.

Private wheel/tool staging is retained for its current image-qualification consumer. Release
qualification owns retirement after a qualified replacement or explicit supersession, preserving
compact hashes/provenance. No permanent service/flag or automatic scheduling is introduced.

## Executed native proof and assertion correction

Initial two native cases fail the whole-row JSON equality assumption: migration
`semantic_runs/101_prepared_read_versions.sql` intentionally adds a stored generated
`content_search_document` column. No historical migration is edited. Review that declared delta:
keep exact equality of every pre-existing field and row count, require exactly this one added
Evidence field (none on outbox), and assert it equals `to_tsvector('simple',content)`. Do not drop
old-field preservation assertions or treat arbitrary new columns/changed values as acceptable.
The failed attempt's logs remain; all owned DBs/roles retire.

Final command executes
`tests/deployment/test_upgrade_recovery_postgres.py::test_deployed_migration_prefix_upgrades_and_restores_synthetic_evidence`
for both profiles: **two native cases pass, zero skips**, at16:11:09 UTC. Exact original native
PostgreSQL/vector image and clients are verified. Each case proves:

1. Captured prefix inventory (228/245), unmodified SQL bytes, synthetic pre-upgrade Evidence/outbox.
2. Candidate policy refusal before upgrade; native forward migration to279 and idempotent retry.
3. Every prior Evidence/outbox field unchanged, exact reviewed generated field/derivation.
4. Current exact access/backup-role policy inspection; native exported-snapshot backup.
5. Fresh-target restore, non-owner readback with the matched observer/search_path, exact source/
   restored schema/data/capability/migration snapshots and original Evidence identity/content.

Upgrade is **228/245→279**, followed by exact-schema backup/restore **279→279**. It is not falsely
recorded as a no-schema-delta upgrade. Same-observer schema rendering avoids comparing an admin's
search_path-dependent type spelling with the backup principal's rendering.

Database/role catalogs exactly equal baseline after each run. Exact-OID/zero-client checks,
ordinary drops, final absence and compact custody retire all owned DBs/roles. No forced disconnect,
company copy or live upgrade. Final native free space7,385,153,536 bytes. Whole run54.022s is
synthetic harness timing, not a production migration/restore RTO. Real backfills, generated-index
cost, large canonical/history graphs, source credentials, Kafka offsets and S3 coupling are not
qualified by one Evidence row. Learning performance/runtime promotion is not claimed or exercised.

Scoped Ruff format/lint and whitespace checks pass. No unrelated application/provider/frontend
suite is rerun; runtime code and old regression bodies are unchanged. No paid/provider/model calls,
allowance/resource increase, human-paused continuation, source reconnection or publication.

## Custody and remaining gates

Private parent `/home/sarthak/fyralis-live-qualification/production-foundation-20261201`:
`recovery-runtime-alignment-20261203/catalog-alignment.json`, `wheel-stage-20261203` (wheel,
requirements, isolated tool, receipt and Python linkage), `prefix-upgrade-20261203` (failure) and
`prefix-upgrade-20261203-attempt2` (passing logs/dumps/results/source pins). Preserve artifacts.
A post-run aggregation initially followed pytest's current-directory symlink and counted a result
twice; excluding symlinked case directories confirms exactly two real profiles, without rerunning
or rewriting proof. No native database remains; only artifact staging has a current consumer.

At16:15:15 UTC GitHub target cache is **51,670/85,181**, missing33,511, zero published vectors;
global cache98,434 is not target coverage. At16:15:07 exact managed worker is Ready, zero OOM/
restarts observed, unchanged2CPU/2GiB, unchanged source flags and all56 explicit Think/release flags
false. No migration, image promotion or indexing interruption.

Requirement → actual catalogs / candidate bytes / forward migration / exact restore → synthetic
native proof is complete for these SQL prefixes. Real deployed-data migration, old/new runtime
compatibility, frozen-image build/scan/signature/composition, concurrent traffic/volume/rollback,
coordinated PostgreSQL/S3/Kafka/key/credential restore, stale authority, history/retention/RPO/RTO,
full indexing/input-vector/current-read/managed restart and external qualification remain open.
No new architectural decision is made; decisions.md stays unchanged.
