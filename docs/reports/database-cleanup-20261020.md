# Local database regrowth retired — 2026-10-20

The user repeats "same issue, fix it" under the existing aggressive lesson-first cleanup authority.
Removed **41 obsolete databases, 37.84 GiB**, with zero deletion errors.
Free space: initial4.7GiB, 3.95GiB at classified-plan creation, **41.75GiB after deletion**.
PostgreSQL falls from49GiB to11GiB. Forty-seven Fyralis databases become six.

## Current consumers retained

| Database | Actual current need |
|---|---|
| `fyralis_alpen_remaining_20261016_01` | Actual canonical Alpen312 OID524493855; human-paused during1240 Oct18; latest recoverable main working data and original demo source. |
| `fyralis_goal_brief_live_20261013_02` | Active Ask preview PID90569 on5176; current Oct20 cited-answer workflow. |
| `fyralis_consolidated_demo_20261019_01` | Running company-demo PID57568, demo-release23.json on5190; current candidate work baseline. |
| `fyralis_goal_reconcile_20261019_01` | Current refined130-goal demo completed Oct19 with saved assessment/replay proof; prepared launch on5191. |
| `fyralis_current_move_trial_20261020_01` | Active candidate40 Learning test explicitly authorized and being run in Review retrieval improvement chat. |
| `fyralis_alpen_single_a59dab32` | Latest real-data Learning working source actually used Oct18-12 and Oct18-11, within last48h; no newer real-data replacement. |

System postgres/template0/template1 remain. The current product import snapshot, current refined-demo
final backup and recent source snapshot remain; no new backup is made and no file archive is deleted.
Original run/model/tool/quality/failure receipts, frozen resources and historical raw proof exports
remain. Named previous keepers are time-specific: old MAIN1008, old briefing1728, completed program
library and old model/context/comparison/test copies have no current consumer and are retired.

## Requirement -> paths -> proof -> remaining gaps

- **Requirement:** free storage while preserving current use and compact failure lessons.
- **Paths:** local PG16 independent model/context/Learning/company before/after comparisons, program/
  synthetic fixtures and superseded sources; active5176/5190 previews, refined demo, held canonical
  Alpen312 and latest real-data Learning, plus the active candidate40 trial.
- **Executed proof:** inspect actual clients/processes/configs and current handoffs; save exact OIDs/
  sizes, six current-use reasons,2,132 evidence-file hashes/references and24 selected attempt/repair
  records. All41 drops require final cluster/OID/client/process/evidence checks and per-drop fsynced
  receipts. Verify all selected catalog names absent, all six original OIDs and read-only Evidence/
  State ID roots exact, all2,132 original indexed files unchanged. Existing5176 and5190 respond
  HTTP200 to HEAD without workflow dispatch. No forced termination or direct PG-file deletion.
- **Remaining gaps:** these are storage/read-availability and HTTP liveness checks, not application/
  semantic/model/performance or production proof. The candidate40 trial belongs to another active
  human-authorized task. Cleanup neither runs it nor changes any budget, runtime, source, migration,
  schema, public contract or human pause. No new provider/embedding calls or campaign resumption.

## Why growth returned and the closeout correction

Continuation pruning selects lineage ancestors; it does not cover independent before/after and
comparison databases. Those completed copies remained after their proof. Historical `preexisting`
catalog lists and target-denylists also look like broad preservation lists but are not current reads.
Current use requires actual consumers/dependencies. Even small databases belong in the inventory;
candidate40 is a current23MB fixture, while old synthetic fixtures are disposable.

The repository instruction now explicitly covers independently created proof copies: state their
source/target and reason, retire completed owned copies after compact evidence capture, check exact
OIDs/clients, verify selected catalog absence and report still-needed copies. The trial handoff points
to this latest inventory. This clarifies the existing physical-retention policy. It does not install
a scheduler, mutate frozen creators or claim automatic enforcement across every future ad-hoc script.

## Lifecycle and documentation

Removed now:41 named obsolete physical databases. Preserved: six current-use databases, three system
databases, current import/demo backups and all original compact/raw run evidence. No application
runtime/schema/contract/config/frontend/test change or new compatibility path. The old offline Python
environment no longer has psycopg; inventory/deletion use the existing local preview dependency
environment without installs or broad repository startup. No source secrets are read or restored.

Updated root/trial operating instructions, current position, journey and dated lessons/report. The
existing retention decision is unchanged; no new architecture decision or explicit deferral requires
decisions/TODO edits. Review documentation and scoped diff/whitespace only; no application suite.

[Saved failure lessons](../learnings/database-failure-lessons-20261020.md). Exact plan, captures,
deletions, keeper reads and final verification:

`/Users/rachinkalakheti/fyralis-company-trial-alpen/database-cleanup-20261020-01`.
