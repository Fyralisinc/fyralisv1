# Repository cleanup and GitHub preparation — 2026-11-19

Removed **2,605,954,628 logical bytes** from 7,845 untracked cache/archive files.
The filesystem reported 2,072,113,152 more free bytes across the cleanup interval;
APFS sharing and concurrent work mean this is not an exact physical attribution.
No source, original proof, Git objects, database, environment or active runtime was
deleted. No branch switch, staging, commit, push or history rewrite was performed.

The post-cleanup snapshot is about **11.35 GB logical / 8.46 GB allocated**:
artifacts 5.42 GB, Git metadata/history 4.55 GB, documents 0.91 GB, and the
remaining environments/source/assets. These are folder sizes, not a GitHub push
payload. Important proof and incomplete historical objects account for much of
what remains.

## Removed and retained

| Removed | Logical bytes | Retained basis for regeneration |
| --- | ---: | --- |
| `artifacts/alpen-alerting-native-20261116/go-cache/` | 2,362,703,132 | Go toolchain, source, manifests, expanded dependencies and original executables |
| 111 downloaded module ZIPs | 209,612,306 | Corresponding expanded modules plus download/checksum metadata |
| `.mypy_cache/` | 33,530,080 | Python source and environment |
| `.ruff_cache/` | 109,110 | Python source and environment |

Kept Grafana, Loki, Go and eRPC runtimes needed by the retained native replay;
original failures, inputs, prompts, model/tool/usage receipts and frozen source
remain. Eight similarly sized eRPC replay builds have different SHA-256 hashes:
they were **not** treated as interchangeable duplicates. Running previews,
qualification jobs and their dependencies were preserved. No company/model calls,
allowance changes or paused-run continuation occurred.

## Executed acceptance gate

- Checked the Git index inventory, exact file identities and residency, current
  processes and open files before deleting only the named reproducible targets.
- All selected paths were absent immediately after cleanup. Concurrent use later
  regenerated 998 bytes of Ruff cache, which were left alone. All 151,686 other
  inventoried paths remained present; the original Git index is byte-for-byte
  unchanged.
- Of 1,704 protected hashes, 1,703 stayed identical. An active concurrent task
  changed `tests/product/test_goal_work_recovery_journey.py`; its new contents were
  retained, not reverted. All protected native proof and pinned source hashes
  stayed identical. No source deletion was performed by this cleanup.
- All 26,308 files in retained expanded modules match their pre-cleanup inode,
  size and modification time. An optional offline whole-project `go mod verify`
  could not resolve `dario.cat/mergo@v1.0.2`. That module was absent from both the
  pre-cleanup inventory and deletion set. No dependency download or rebuild was
  attempted; offline rebuild readiness remains unqualified.
- Added narrow `.gitignore` entries for installed Node dependencies and the
  evidenced native caches, downloaded runtimes and generated executable paths.
  Native harness source and proof receipts remain eligible for explicit selection.
  Ignore checks and the scoped ignore whitespace check passed.

This is storage/preservation proof. Application tests, live models, browser flows
and production operation were not rerun for this cache/ignore/documentation change.

## Large Git object audit

Audited a temporary read-only view containing only resident objects, avoiding
FileProvider reads of cloud placeholders. All **nine resident packs passed
`git verify-pack`**. Five cloud-only packs and 30,041 cloud-only loose objects
could not be included. The available graph covered 186 refs, 1,560 commits and
14,984 trees, with 277 missing commit/tree boundaries. This is a partial history
audit, not a complete integrity or unreachability result.

| Blob | Bytes | Established origin/reachability |
| --- | ---: | --- |
| `d334f5bb…` | 477,579,666 | Byte identity matches the retained Grafana binary; no mapping in available branch history |
| `01f68d9a…` | 255,154,032 | Historical `state-learning-companyyear-18k-v1/…/events.jsonl`; reachable from archived branches |
| `0bc2f865…` | 249,227,189 | Historical `open-demo-reliability-v3/events.jsonl`; reachable from archived branches |
| `7c353d93…` | 154,105,170 | Byte identity matches the retained Loki binary; no mapping in available branch history |
| `11103c15…` | 127,472,210 | Historical `open-live-full-v4-20260812/events.jsonl`; reachable from archived branches |

Found 96 resident blobs of at least 10 MiB, including the five above 100 MiB.
Missing history and unexamined reflogs mean an unmapped object cannot be declared
unreachable or deleted safely. No objects or historical refs were pruned. Ignore
rules prevent future selection of these generated paths; they do not remove old
objects from history. Publish the deliberately selected branch, not `--all` or
`--mirror`. Any historical removal or LFS migration requires a separate reviewed
history-change operation.

## Publication position and remaining gates

The main checkout is **`codex/company-harness-20261023`**, at
`48b73198f638170cd516170805cf8aa2ed9c3643`. A fresh `git ls-remote`
confirmed that exact commit on GitHub. This cleanup did not switch to the isolated
multimodal branch. The local `codex/multimodal-ingestion-20261111` ref exists, but
its tip object is not resident and no matching remote head was advertised.

A publication inventory captured 219 modified resident tracked files and 227
untracked authored candidates outside proof archives; these are review candidates,
not an approved or staged release. A focused credential-pattern scan of 436
resident executable candidates found no matches. It does not cover cloud-only
content, all documentation/proof or history. Twenty-seven already-missing tracked
snapshot files were left untouched; their deletions need deliberate review.

**The folder is smaller and publication candidates are inventoried; a complete
push-readiness gate has not passed.** There are still 1,369 cloud-only tracked
files (1,218 artifact snapshots, 149 documents and two demo files), plus missing
local history. Current executable source candidates are resident. Before committing,
materialize/recover the selected branch's required Git objects and selected files,
refresh the concurrent working-tree inventory, review intentional deletions,
select deliverables explicitly, then inspect the exact staged diff and scan it.
Never use blanket staging to include the local proof/data archive.

## Evidence and lifecycle

Detailed deletion receipts, index preservation, protected hashes, object IDs and
paths, remote readback and the publication manifest are in
`/Users/rachinkalakheti/.local/share/fyralis/maintenance/repo-cleanup-20261119/`.
Temporary object-view links were removed after the audit; original objects remain.

Added: ignore entries, this report and compact local audit records. Removed:
only the named caches and duplicate archives. Preserved: source, existing work,
all original proof, active runtimes, Git history/index and databases. No application
contract, prompt, schema, migration, workflow wiring, frontend or test changed.
Updated current position and journey. No new architectural decision or explicitly
agreed deferral required a decisions/TODO entry; existing retention instructions
already cover the lesson, so no duplicate learning entry was added.

## Second pass — duplicate source files and generated files

The later codebase cleanup removed **7,746 files / 178,224,725 logical bytes**
and 653 empty cache directories. Most removed bytecode was cloud-only; measured
allocated bytes removed were 30,965,760. This primarily reduces file clutter and
unnecessary cloud downloads, rather than reclaiming another 178 MB of local disk.

- Removed `tests/tools/test_actions 2.py`, `test_artifacts 2.py` and
  `test_workbench 2.py`. Native pytest discovery confirmed 16 duplicate cases
  before removal, alongside 17 cases in the canonical files. Every old named
  test/helper remains in its canonical module. Canonical action tests use the
  current reconciliation wrapper and migrations; workbench tests assert the
  current typed unknown-readback result. The additional artifact-access test stays.
- Removed the four numbered `current`, `journey`, `learnings` and `decisions`
  documents. A line-sequence comparison proved every original line survives in
  the corresponding expanded canonical document. Byte-for-byte originals of all
  seven authored files are additionally retained in a verified compressed archive
  outside this repository.
- Removed untracked regenerable Python bytecode with corresponding source files,
  Finder metadata, static-analysis/pytest caches, stale root wheel/source packages,
  generated UX preview bundles and TypeScript build records. Kept authored preview
  check scripts, current web assets, environments and active preview dependencies.
- Preserved the distinct numbered investigative-lenses plan and historical
  source-conflict versions. The retired `providers/native_output.py` also stays:
  [its recorded removal gate](../plans/fyralis-v1-compact-native-output-contract-20260927.md)
  requires migrating archived diagnostic scripts to a frozen runtime. That gate
  has not passed. Other apparently orphaned modules have real relative-import
  consumers and were preserved.

**Executed gate:** all 17 canonical tools tests passed through actual native
interfaces, including permitted correction, lost-response reconciliation, restart,
replay, revocation and native completion. The existing synthetic database fixtures
retired their owned databases using their OID/client/absence checks. The numbered
test copies are absent; preserved test names and document lines were rechecked
against the archived originals. All protected runtime/canonical source and native
proof hashes stayed identical, other inventoried paths remain present, and the
Git index is byte-for-byte unchanged. No model calls or deployment occurred.

There was no production source, prompt, contract, schema, migration or configuration
change. This is cleanup and focused provider-free tool proof, not a fresh semantic
or production qualification. The iCloud/Git recovery blocker remains separate.
Receipts, preservation mappings, original-file archive and native test output are
in `/Users/rachinkalakheti/.local/share/fyralis/maintenance/codebase-cleanup-20261119/`.
Updated this report, current position and journey. No new architecture decision or
explicitly agreed deferral requires a decisions/TODO edit; the existing archival
gate is preserved, and no duplicate learning entry is needed.
