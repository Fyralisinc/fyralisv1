# Repeated database storage cleanup — 2026-11-16

System Settings now shows **33.51 GB available**. The initial live filesystem had about14 GB
free. Five obsolete October30–31 Learning copies were retired through PostgreSQL, with zero
deletion errors. All39 retained catalog identities and107 original metadata hashes match;
protected Evidence/State identifier roots match and all ten existing preview HEADs return200.

## Requirement and cause

The human renewed aggressive, lesson-first cleanup of unused physical copies. Five sequential
Learning heads still occupied about17.61 GB despite `retirement_required: true`; failed/paused
historical heads remained for diagnosis after successor448 had run and itself retired. No active
clone/restore process or target client was observed. Historical paused labels and copied original
catalogs do not establish current retention needs. This does not attribute every byte of disk
growth since October to these five copies.

## Affected paths and preserved evidence

Retired exact owner identities:

| Database suffix after `fyralis_learning_gate_` | OID | Original qualification |
| --- | ---: | --- |
| `6a35f2866e414146` |604097669|`alpen-learning-next-live-20261030-05`|
| `9ea2c4d4ad294c27` |605600408|`alpen-learning-next-live-20261030-08`|
| `19ea39a88af646e8` |606104884|`alpen-learning-next-live-20261030-10`|
| `c55ce0aa1bf94710` |606361857|`alpen-learning-next-live-20261030-12`|
| `6465d733e1364c9e` |606772605|`alpen-learning-next-live-20261031-14`|

All original qualification bundles, frozen runtimes, model/tool/quality/cold-replay records,
unknown usage holds and closed allowances remain. Six selected attempt/error/repair rows were
saved before deletion; these are not a failure-rate denominator. The saved lessons distinguish
600s CLI timeout/budget checkpointing, unknown usage holds and known allowance exhaustion.
No new full backup, model request, paused-run resumption, forced client termination or direct
cluster-file deletion occurred. Full restoration of the retired physical copies is no longer
guaranteed.

## Executed gate and remaining scope

The explicit operator's `prepare` checked owner OIDs, failed/settled host receipts, zero clients,
no matching process and successor retirement. `apply` rechecked identity, clients, processes,
original evidence hashes and every retained OID before each `DROP DATABASE`. `verify` proved
all five targets absent, all other OIDs unchanged,107 metadata hashes exact, four protected
read-only Evidence/State identifier roots unchanged, and ten running previews available.

Verification free space increased14,208,262,144→32,568,819,712 bytes; subsequent refreshed Storage
showed33.51 GB. Concurrent work can change these readings. Retained databases cover the running
interactive pilot/previews, current company source/demo data, current Goal/Work trials and other
unclassified current datasets. This operation does not assert every remaining database is needed
forever. Archived export bodies and frozen code/environments remain.

The recurring lesson is executable in the prepare/apply/verify operator, which is manually
invoked. Automatic growth prevention is **not** established; no scheduler or runtime policy was
added. No application behavior/schema/configuration changed, so no application suite was run.
No semantic, live-model or production qualification is claimed.

[Operator and deletion receipts](/Users/rachinkalakheti/fyralis-company-trial-alpen/database-cleanup-20261116-01/)
contain `plan.json`, `failure-lessons.md`, selected rows, per-drop JSONL and final verification.
The older retention plan/report were iCloud dataless; bounded reads were stopped rather than
hydrating the archive. The current instructions, original local run receipts and established
cleanup operator supplied the applied checks.

Records changed: this report, current position, dated journey and reusable lesson. Decisions and
TODO records need no change: the existing human retention rule was applied, with no new policy,
compatibility path or explicit deferral.

## Additional cleanup after “more” — 2026-11-16

System Settings now shows **50.25 GB available**, up from33.51 GB in the first pass.
This pass retired four more historical databases (about13.91 GB) and five completed successful
worker routing-export bodies (3,527,224,928 bytes). The live filesystem rose32.30→49.10 GB
during this pass; concurrent activity/APFS sharing means logical retired bytes need not equal
the volume delta. Zero deletion errors.

The underlying requirement remains current-use, lesson-first physical retention. Removed old
workspace_alpen_cb4a81135152/OID603662453, contract_live_20261025_01/OID569990264,
nine_live_20261026_01/OID572062845 and alpen_integrated_20261024_02/OID564737031. Their
October preservation-reader lists are historical: no running app or client uses these copies.
The newer subject source, interactive pilot, November10 datasets, running demos and current
Work/synthetic cases remain. The previous Learning owner accepted its milestone/paused; the
current assimilation/Learning owner is paused in its separate newer dataset. No run resumed.

Saved one selected attempt/error/repair row plus historical budgets, leases and job identities
before DROP. Original paused-run/failure/model/tool/quality/cost bundles and frozen code remain;
unknown holds remain held. Full restoration of retired historical copies is no longer guaranteed.

The five retired supplement bodies belong to passed scripted native proofs: repair-contract
worker326-v7, atomic-context-refresh worker326, bounded-repair-calls worker326, batch-flow final
worker310 and saved-local-review final worker310-v2. Their databases were already retired. All
five canonical cores, original root/proof/retirement manifests and all failed/stopped bodies stay.
Per-root retirement markers explicitly retire full117-table restoration; cores alone do not
replace routing supplements. No new backup was made.

Prepare/apply/verify in the second receipt directory rechecks exact OIDs, clients, processes,
evidence hashes and passed/retired proof status; final checks prove all four DBs/five bodies
absent, all35 keeper identities unchanged, original retained metadata/core hashes exact, six
protected Evidence/State identifier roots unchanged and all ten preview HEADs200. This proves
physical cleanup/read availability; no runtime/schema/configuration change, application suite,
paid/model call, client forcing or unattended scheduler. Future automatic retirement remains
unimplemented. One verification was started before the last archive operations completed; its
receipt-count assertion failed without mutation. After apply exited0, the full verification passed.

[Second operator, failure lessons and final proof](/Users/rachinkalakheti/fyralis-company-trial-alpen/database-cleanup-20261116-02/)
include plan.json, database/export deletion JSONL, protected roots, historical budgets/leases/jobs,
original failed verification evidence and final-verification.json. Current position, journey,
reusable lesson and the trial directory retention notice are updated. No new architectural
decision, compatibility path or explicit deferral required a decisions/TODO change.
