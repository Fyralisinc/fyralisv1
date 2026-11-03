# More archive storage reclaimed — 2026-10-30

The human explicitly asks: "delete more, we need more free space." This follows the eight-database
cleanup and expands the next pass to unused historical export bodies and duplicate artifact storage.

Retired **20 obsolete export bodies (18.75 GiB)**. Shared storage for **56 duplicate artifact files (8.07 GiB logical duplicate data)** while preserving their original bytes and paths.
Apply-phase free space: **22.61 -> 49.54 GiB**, observed increase26.93GiB.
The refreshed System Settings panel shows **53.75GB available**, versus21.48GB at the earlier UI
check. Gross file bytes, logical duplicates and net volume space are separate; active other work
can change the counters between observations. Zero errors; no new full backup or database copy.

## Removed and deliberately preserved

Each deleted file is exactly `completed*/supplement.json.gz` beneath an old successful continuation
bundle. Its original database is absent from the catalog, its117-table manifest is verified, and its
completion receipt is mechanically_complete with all expected routes published exactly. Save the
original manifest/completion text and hashes before deletion. Keep all20 canonical `core.json.gz`
snapshots and every original manifest, row-count/hash/completion record, model/tool/semantic/cost/
failure/pause bundle. No failed-run snapshot body is selected for deletion. Each retired body has a
new versioned retirement marker beside its original manifest.

**Historical full routing/execution restore is no longer available from those20 retired supplement
bodies.** The original historical integrity receipt remains evidence of its prior bytes. Retained
canonical cores and receipts are not claimed to reconstruct all117 tables or replay the old run.

The56 storage-sharing replacements keep all original paths and hashes, including failure-artifact
files. Native APFS clonefile creates separate inodes with independent later writes; no hard links
and no full-copy fallback. Fifteen gzip pairs differed only in timestamp headers; comparison ignores
only that header timestamp, restores the target header before publication and checks the original
whole-file SHA256. Permissions, owners, mtimes, flags and extended attributes are checked. No ACL or
open-reader artifact is replaced. Each replacement is atomic after validation.

Current original/working databases, qualified frozen runtimes, live Learning/assimilation targets,
budgets and human pauses remain unchanged by this file operation. No PostgreSQL DROP or company/
model/embedding call is issued. Both existing previews remain available.

## Requirement -> affected paths -> executed proof -> remaining gaps

- **Requirement:** substantially more free space without breaking current work or losing failure evidence.
- **Paths:** historical full routing/export bodies and immutable duplicated archives under the Alpen
  trial root and consolidated-demo receipts. Current `.local/share/fyralis/qualifications` and serving
  runtimes are not mutation targets. Active preservation-map paths are excluded from body deletion.
- **Executed proof:** verified manifest/completion digests, original export SHA/device/inode/size/mtime,
  absent original database and no open reader before each of20 unlinks. Actual native-filesystem
  control proves original/clone equality, separate inodes and unchanged source after a clone write.
  All56 replacements retain original hashes; final verification rehashes80 unique source/target paths,
  all20 canonical cores and40 original manifests/completion receipts. All target export paths are
  absent and markers declare the retirement. Current catalog OIDs match, no other-owner database
  removal occurred during this operation, and5176/5190 return HTTP200 to HEAD. The Storage panel
  visibly reports53.75GB available.
- **Remaining gaps:** untargeted files are not globally rehashed; HTTP HEAD proves liveness, not full
  product behavior. No company understanding, live-model quality, old full restore, production
  reliability or future disk-growth bound is claimed. Runtime clone creators and scheduler policy
  are unchanged. No automatic cleanup service is installed.

## Lifecycle and records

Deleted20 unused successful raw supplement bodies; superseded56 physical duplicate allocations
with independent copy-on-write files preserving each original logical file. Preserve canonical cores,
all original failure/model/tool/semantic/cost/pause records, existing backups and current working data.
No runtime/schema/migration/public contract/frontend/test configuration or consolidation change.

Updated current storage position, journey, reusable lessons, explicit storage decision and trial
handoff. New dated lesson documents the restore boundary and byte-preservation proof. No explicit
implementation deferral or compatibility path, so TODO needs no status edit. Documentation whitespace/
link review and the executed file/database/liveness checks suffice; no application suite.

Preparation corrections were resolved before mutations: two historical database-name prefixes and
macOS xattr access through the native CLI. No data was deleted or replaced during those failed
preparation checks. The final native control and complete applied plan passed.

[Archive-retirement lesson](../learnings/database-export-retirement-20261030.md). Exact plans, small
manifest evidence, per-file deletion/COW receipts, native-control result, final verification and
Storage reading:

`/Users/rachinkalakheti/fyralis-company-trial-alpen/database-cleanup-20261030-02`.
