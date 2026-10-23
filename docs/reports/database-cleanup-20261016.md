# Repeated local database cleanup — 2026-10-16

User instruction: "same issue occured. search and delete again." This continues the explicit
lesson-first aggressive cleanup, preserving only actual current working/source dependencies.

Deleted **24 local databases (37.68 GiB)** and **16 historical dump bodies (9.13 GiB)** with zero deletion errors.
Data-volume free space: **12.32 -> 58.24 GiB**. PostgreSQL had regrown to about 52 GiB/32 Fyralis databases; eight Fyralis datasets remain.

## Retained current consumers

| Database | Actual current use |
|---|---|
| `fyralis_alpen_customer_main_20261013_01` | Held canonical MAIN; current semantic/retrieval audit and fresh-test protected source. |
| `fyralis_goal_brief_live_20261013_02` | Running preview PID4611 explicitly connects here. |
| `fyralis_learning_briefing_candidate_20261012_01` | Latest explicitly paused Learning campaign, checkpoint1728; current resumable working data. |
| `fyralis_alpen_single_a59dab32` | Latest Learning working dataset and original source required by current operating-program proof. |
| `fyralis_program_library_live_20261015_01` | Current maintained program library and prepared value-comparison target; active chat uses it. |
| `fyralis_batch_llm_20261014_01` | Immutable template read by current prepared closure test integrity verifier. |
| `fyralis_native_complete_llm_20261015_01` | Latest completed live baseline and cache donor for current prepared closure test. |
| `fyralis_assimilation_closure_llm_20261016_01` | Fresh explicitly authorized test prepared Oct16; held before dispatch on offloaded credential file. |

System databases `postgres`, `template0` and `template1` are preserved. The current product
`goal-brief-live-20261013-01/company.snapshot.dump` import snapshot remains. Historical original
JSON/GZip proof exports, run bundles, frozen runtimes and model/tool/failure/quality receipts remain.
The deleted original cont241/bounded-storage donors and old v39 checkpoint were superseded by
the retained imported/current working datasets; their historical names are no longer keep flags.

## Requirement -> affected paths -> proof -> remaining gaps

- **Requirement:** regain disk space while keeping current workflows runnable and preserving lessons.
- **Paths:** local Homebrew PostgreSQL 16; independent model/repair/latency/comparison clones; old
  experiment dump bodies; live preview; held MAIN/Learning; prepared closure test and program comparison.
- **Executed proof:** saved catalog and keeper dependencies; indexed 727 recent evidence files; saved
  selected attempt metadata from 24 candidates and decoded 16 old dumps without a restore; exact
  local cluster/OID/client/process/evidence checks before each PostgreSQL `DROP DATABASE`; per-drop
  JSONL receipts; file SHA/size/mtime guards before unlink; selected catalog/file absence afterward.
  All eight keeper OIDs and read-only Evidence/State identifier roots match their original snapshots.
- **Evidence concurrency:** 726 indexed files still hash exactly. The active closure chat updated its
  retained `public-review.py` during cleanup; this is recorded without overwriting that work. No
  selected candidate evidence changed before deletion. Two captured inflight attempt rows in abandoned
  fixtures are not live workers; the dump extraction saved one selected failed attempt.
- **Remaining gaps:** identity, identifier-root equality and read availability do not establish full
  application behavior, meaning retention, model quality, latency or production reliability. This
  cleanup makes no provider/embedding calls, resumes no held campaign, changes no allowance, and
  creates no new full backups. Independent experiment creators still require their own retirement;
  a continuation-chain prune alone does not select these copies.

## Lifecycle and records

Removed now: 24 explicitly listed obsolete database copies and 16 listed historical full dump
bodies. Preserved: eight working/source datasets, three system databases, current product import
snapshot, source/migrations/contracts/configuration, original failure/model/tool/quality receipts,
historical JSON/GZip proof exports and frozen run bundles. No runtime, schema, migration, public
contract, frontend, application test or scheduler change. No new compatibility path or deferred
implementation work is introduced.

Updated current position, dated journey, failure lessons and trial physical-retention handoff.
The existing behavioral retention decision is reused; decisions/TODO records need no new entry.
Verification is scoped read-only PostgreSQL availability plus deletion receipts and documentation
checks; application tests are outside this data cleanup.

[Saved lessons](../learnings/database-failure-lessons-20261016.md). Exact plan, evidence hashes,
failure extracts, deletion receipts, keeper reads and final verification:

`/Users/rachinkalakheti/fyralis-company-trial-alpen/database-cleanup-20261016-01`.
