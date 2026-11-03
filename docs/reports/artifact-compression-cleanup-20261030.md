# Additional lossless archive compaction — 2026-10-30

Human instruction: "more", continuing aggressive project-storage cleanup while preserving current
work and useful failure evidence. System Settings now shows **70.48GB available**, versus53.75GB
at the prior check.
Apply-phase filesystem free space: **46.63 -> 64.99 GiB**.
Other tasks were active; gross logical sizes and observed free-space growth are separate measures.

Losslessly compacted **3,469 old artifact files (22.18 GiB logical bytes)** in2,596 content/permission/attribute groups. Removed **three obsolete full dump bodies (2.47 GiB)** after direct failure-field capture. Zero errors.

## Requirement -> paths -> proof -> gaps

- **Requirement:** substantially more usable space without losing retained failure evidence or breaking
  current work. Keep normal readers working at the same paths with exactly the original logical bytes.
- **Affected paths:** old JSON/JSONL/text/log artifacts under the Alpen trial and consolidated-demo
  receipts. Source, scripts/tests/migrations, frozen runtimes, current operator-server folders, active
  qualification roots, PostgreSQL cluster files, environments and node dependencies are excluded.
- **Executed proof:** native ditto/APFS compression control produces an ordinarily readable exact SHA
  match with less allocation. A native compressed clone has a separate inode; a later clone write
  leaves its source unchanged. Before each atomic replacement, verify source identity/hash/permissions/
  owner/mtime/user attributes and the compressed copy. Final ordinary reads rehash all3,469 files:
  every original full-file SHA and logical path matches. Mode, owner, mtime and user attributes match;
  compressed clones have independent inodes. All3,469 selected files compact successfully; no changed/
  open/nonbeneficial/error cases and no temporary files remain. Existing database OIDs match and both
 5176/5190 previews answer HTTP200. The Storage panel visibly reports70.48GB available.
- **Limits:** native UF_COMPRESSED/decmpfs storage metadata intentionally changes; logical bytes and
  ordinary readers do not. This is filesystem-specific storage, not a new archive format or decoder.
  No old full-dump restore, application/model/semantic/performance or production reliability claim.
  Other work created `fyralis_test_c4456e5b10b2` during cleanup; it was preserved. No database mutation,
  provider/embedding call, runtime/budget change, stop/resume, new full backup or scheduler by this
  operation. Future artifact writers are not automatically changed by this cleanup.

## Obsolete dump retirement

Removed the old October13 `goal-brief-live-20261013-01/company.snapshot.dump`, October19 refined-demo
`alpen-refined-demo-final.dump`, and historical goal reconciliation `source-snapshot.pgdump`. They
have no current restore consumer: running5176 and5190 use existing database identities; serving code
has no reference to those dump names. The old refined/remaining targets were already retired. The
old import snapshot predates the current preview schema/data.

Hash and decode selected attempt fields directly with pg_restore without a restore database. Save
115 selected attempt/error/repair records; selection counts across copied histories are not failure
incidence. Preserve current source databases, original model/tool/semantic/quality/cost/pause receipts
and readable canonical exports. Each removed dump has a versioned adjacent retirement marker.

These three historical full dump restore guarantees are retired. The refined-demo guide now begins
with a dated retirement notice; the original guide is preserved exactly in this operation directory.
Original historical reports remain as evidence of what was qualified then, not current restart or
restore promises. Do not regenerate old database copies merely to follow the old guide.

## Lifecycle and records

Added native-control, exact plans, direct failure capture, per-file compression/deletion receipts and
settled verification. Removed three old full dump bodies. Modified only the physical representation
of3,469 retained artifacts; all their original paths and logical hashes remain exact. Shared compressed
groups retain private later writes. Updated the old operational guide with a versioned before-image.

Preserved current database consumers, retained failure bytes, frozen resources, worktrees, .venv and
node dependencies. Derived test/type/lint caches total0.46GiB and remain; no unrelated cache or
infrastructure repair is introduced. No application source, schema, migration, public contract,
configuration or test change; no consolidation occurred.

Updated current position, dated journey, reusable lessons, storage decision and trial handoff. No
explicit implementation deferral or compatibility path, so TODO needs no status edit. Review docs
with scoped whitespace/link checks; no application suite is warranted for this file lifecycle change.

[Native-compression lesson and old-dump boundary](../learnings/artifact-compression-20261030.md).
Exact native control, plans, original hashes/metadata, selected failure fields, per-file receipts,
final verification and UI reading:

`/Users/rachinkalakheti/fyralis-company-trial-alpen/database-cleanup-20261030-03`.
