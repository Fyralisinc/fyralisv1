# Local database growth cleanup — 2026-10-30

Human request: "same issue fix it", continuing the explicit aggressive lesson-first current-use rule.
Retired **eight obsolete databases (18.95 GiB)** with zero deletion errors.
Filesystem free space: **1.71 -> 20.50 GiB** at the recorded snapshots.
PostgreSQL falls from about45GiB to28GiB. The refreshed System Settings Storage panel independently
shows **21.48GB available**. Active other workflows can change free space between measurements;
retired catalog sizes are gross bytes, separate from exact available-space growth.

## Current datasets and actual consumers

| Retained database | Current dependency |
|---|---|
| `fyralis_alpen_integrated_20261024_02` / OID564737031 | Actual active assimilation preservation reader:22 original table scopes. |
| `fyralis_consolidated_demo_20261019_01` / OID526991603 | Running5190 demo PID57568 explicitly configured to this database. |
| `fyralis_contract_live_20261025_01` / OID569990264 | Actual active assimilation preservation reader:25 original table scopes. |
| `fyralis_goal_brief_live_20261013_02` / OID517453042 | Running5176 preview PID34072, two live DB clients. |
| `fyralis_learning_gate_08c4944b99284d39` / OID603636111 | Active human-authorized full-live03 Learning and Goal callbacks. |
| `fyralis_nine_live_20261026_01` / OID572062845 | Actual active assimilation preservation reader:25 original table scopes. |
| `fyralis_subject_alpen_a3d31c9501424720` / OID590918131 | Current original source for both active qualifications; protected source scopes. |
| `fyralis_teaching_app_46c7b81dacf8` / OID593821609 | Current independent teaching application dataset, preserved user testing state. |
| `fyralis_workspace_alpen_cb4a81135152` / OID603662453 | Active human-authorized consolidated assimilation continuation1241-1243. |

All three system databases remain. The four original preservation readers are actual dependencies
of the active assimilation run,97 table scopes; they are kept even though their names look old.
Two other chats are conducting independently authorized Learning/assimilation qualification. This
cleanup does not stop, restart, replay or dispatch those workflows, change budgets, alter frozen
runtimes or override original human pauses. Current run authority/status must be read from their own
current receipts, not inferred from this cleanup report.

## Removed now

- Four exited/superseded Learning copies: bounded-live02, handoff-live01, full-live01 and full-live02.
  Each original `database.json` declared `retirement_required:true`, with terminal live-exit and
  failure receipts, but no executed physical retirement. They held13.30GiB together.
- Four reassessed old copies: remaining/main1239, single-response Learning, refined130-goal demo and
  an abandoned small autonomy fixture,5.64GiB together. The current continuation has recovered1240
  in its subject-derived workspace. None is named by current original-preservation readers. The
  running5190 demo uses a separate retained database. Historical keep lists do not require recreation.

Preserved: all original run/semantic/failure/model/tool/cost/replay/pause artifacts and existing dump
archives, including the old refined-demo final backup. No new full backup or restore database; no
file archives, migrations or frozen resources are deleted.

## Requirement -> paths -> executed proof -> remaining gaps

- **Requirement:** regain usable disk space while preserving current work and compact failure lessons.
- **Paths inspected:** PG16 catalog/clients; current process commands; current Learning/assimilation
  operators and database manifests; active immutable97-scope preservation list; original run terminal
  receipts; running5176/5190 configurations; teaching dataset; superseded checkpoint consumers.
- **Executed proof:** exact catalog/OIDs/sizes,80 hashed original run metadata files and97 selected
  attempt/error/repair rows saved read-only. Final OID/client/process/evidence guards before each
  PostgreSQL DROP; no FORCE or cluster-file removal. Each drop is fsynced to JSONL and catalog
  absence is verified. All nine keeper OIDs and selected read-only Evidence/State identifier roots
  match; all80 captured original metadata hashes still match. Both running previews return HTTP200
  to HEAD. Storage is visibly refreshed and shows21.48GB available.
- **Limits:** identifier-root equality is not whole-row canonical equality or semantic qualification.
  HTTP HEAD is liveness, not complete application workflow reliability. The running live tests and
  their paid calls belong to separate human authorities; this cleanup makes none. No live-model,
  production or future-storage-bound claim follows. A declaration of retirement remains insufficient
  until the owning operator executes it and records catalog absence. No unattended scheduler is added.

## Lifecycle and records

Removed only the eight named physical database copies. Deliberately retained nine current/required
datasets, system databases, original evidence, existing backups and active source/runtime boundaries.
No runtime, schema, migration, contract, configuration, test, frontend, paid-call or authority change.
No merge/cherry-pick/consolidation, so the consolidation gate is outside scope. No new compatibility
path or agreed implementation deferral; decisions/TODO need no architectural or status edit.

Updated dated failure/checkpoint lessons, current position, journey, reusable lessons pointer and
trial retention handoff. Document review and scoped whitespace/link checks are appropriate; no
application suite is needed for explicit data retirement and documentation.

[Learning-copy lessons](../learnings/database-failure-lessons-20261030.md) and
[checkpoint reassessment](../learnings/database-checkpoint-reassessment-20261030.md). Exact plans,
failure selections, deletion receipts, keeper reads, metadata hashes, final proof and UI reading:

`/Users/rachinkalakheti/fyralis-company-trial-alpen/database-cleanup-20261030-01`.
