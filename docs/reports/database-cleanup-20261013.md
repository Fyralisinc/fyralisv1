# Lesson-first database cleanup — 2026-10-13

The user explicitly requests saving failure lessons and deleting every database except actual
working use in the past two days, aggressively prioritizing the ability to run things. This
supersedes the old practice of retaining named historical checkpoints and full backups of each
retired copy. The new cleanup removes **55 databases (68.41 GiB)** and
**57 redundant dump copies (19.77 GiB)** with zero errors.
Observed free space rises from 10.05 to **96.65 GiB**.

## Lessons and evidence saved before deletion

Read the [consolidated failure lessons](../learnings/database-failure-lessons-20261013.md): clone
and backup accumulation, real activity versus vacuum/inspection, crash reservations and budget
continuity, exact runtime/resource compatibility, correction versus containment, missing DA
mechanisms and unsupported identity mapping, source starvation, mistaken timestamp review,
truncated summaries, uncited Next bases, efficiency attribution and scoped verification.

Inventory 1,831 failure/incident/semantic-review records, 489 referenced database names and 215
existing report paths. These are coverage/index counts, not operational failure incidence or
proof that every referenced name was created. Preserve all original run/model/tool/quality
receipts. Extract three failed-attempt records directly from yesterday's dump copies without
creating a restore database. Read current failure/correction metadata before deletion; its
selected terminal-error and repair-journal predicates return no matching current rows. This
does not erase failed tool feedback or semantic floor failures preserved in original receipts.
One old connection-disabled template cannot be queried; its source metadata/receipts are indexed.
A historical cloud-file report read stalls and only that maintenance process is stopped; index
existing report paths instead of forcing broad hydration. Older October1/6 temporary deletion
logs are unavailable. This is consolidation of available lessons/evidence, not a fresh semantic
audit of every historical transcript.

The compact capture and original evidence pointers are saved in
`/Users/rachinkalakheti/fyralis-company-trial-alpen/database-cleanup-20261013-01`. Redundant snapshots are no longer promised recoverable; the existing original run bundles,
company-source records and current qualified import snapshot remain.

## Active use and retained datasets

Recency uses real current processes/operators and actual run receipts, not creation/semantic
clock, automatic vacuum, metadata inspection or a completed experiment's existence. Keep:

| Database | Current reason |
| --- | --- |
| `fyralis_alpen_customer_main_20261013_01` | Current human-authorized MAIN import/resumption; active operator on 2026-10-13 |
| `fyralis_alpen_20261001_cont241` | Latest original used by current unfinished-session conversion and source-preservation gates |
| `fyralis_bounded_storage_20261013_01` | Qualified optimized dataset used by the current MAIN import; exact 129-table restore proved today |
| `fyralis_goal_brief_live_20261013_02` | Live read-only port5176 preview process and user review on 2026-10-13 |
| `fyralis_learning_v39_alpen335_20261011_01` | Recent actual working Learning checkpoint: nine completed passes and ready-for-continuation record on 2026-10-12 |
| `fyralis_learning_briefing_candidate_20261012_01` | Live learning-six-continuous-20261013-01 preparation actively reads checkpoint960 from this database today |

Also preserve PostgreSQL's three system databases. The live Learning preparation was found
reading checkpoint960 after the initial inventory and was removed from the deletion set.
All other completed experiment, test, restore and superseded checkpoint copies are retired,
including old paused/named copies under the new direct user authority. Operational human pauses,
model allowances and launch authority are unchanged; this operation does not resume any run.

## Requirement → paths → executed proof → remaining boundaries

| Requirement | Affected path | Executed proof | Boundary |
| --- | --- | --- | --- |
| Preserve lessons before deletion | Metadata/receipt/report inventory and selected stored/archived attempts | Saved lesson text and capture files are hashed before dropping any database. Existing model/tool/quality receipts stay intact. | Not every old source is available; full database restoration is intentionally sacrificed for inactive copies. |
| Delete inactive copies safely | Local `/opt/homebrew/var/postgresql@16` and named database OIDs | Exact local directory asserted; each OID/client set rechecked; every drop uses PostgreSQL without forced client termination. All55 selected databases are absent. | New or busy/current working copies require a fresh activity classification. |
| Keep the ability to run current work | MAIN/source/qualified dataset, preview and two recent working Learning datasets | All six original OIDs remain and read-only Evidence reads return26,351 rows in each. Final catalog contains only these six and three system databases. | Read availability is component proof, not a new live-model or production qualification. |
| Recover disk without making more copies | Yesterday's task-owned `archives/*.dump` | Selected attempts decode before removal; all57 listed blobs are absent; original bundles/receipts remain. No cleanup clone or full backup is created. | Active work can still legitimately grow; no scheduler or unattended pruning is installed. |

## Lifecycle and records

Added: compact failure index/captures, lesson record, one-off operator, deletion receipts and this
report. Modified: current-position, dated journey, reusable learning, material retention decision,
completed cleanup TODO status and trial-root retention instructions. Superseded: indefinite
physical retention based on old checkpoint-name lists and backup-every-retired-clone maintenance.
Deleted: 55 databases and57 task-owned full dump copies. Preserved: the six listed working datasets,
all system databases, all existing original run/failure/semantic/model receipts, source packages,
historical migrations and the active qualified import snapshot. No product runtime, contract,
schema, migration, configuration, worker, compatibility path or model budget is changed. No
application/frontend tests or unrelated infrastructure repairs are run; edited documentation and
scoped diff checks are the documentation validation.

## Exact receipts

- [Authorized selection and active-use reasons](/Users/rachinkalakheti/fyralis-company-trial-alpen/database-cleanup-20261013-01/retirement-plan.json)
- [Failure and report index](/Users/rachinkalakheti/fyralis-company-trial-alpen/database-cleanup-20261013-01/failure-evidence-index.json)
- [Lessons/captures hashed before deletion](/Users/rachinkalakheti/fyralis-company-trial-alpen/database-cleanup-20261013-01/saved-lessons-before-deletion.json)
- [Database deletions](/Users/rachinkalakheti/fyralis-company-trial-alpen/database-cleanup-20261013-01/database-deletions.jsonl)
- [Redundant snapshot deletions](/Users/rachinkalakheti/fyralis-company-trial-alpen/database-cleanup-20261013-01/redundant-dump-deletions.jsonl)
- [Final absence, retained reads and disk proof](/Users/rachinkalakheti/fyralis-company-trial-alpen/database-cleanup-20261013-01/final-verification.json)
