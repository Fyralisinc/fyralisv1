# Local database retirement — 2026-10-12

The user requested deletion of every unneeded repository database and explicitly asked for an
aggressive cleanup. Retire **122 local databases** containing **61.88 GiB**,
with **zero deletion errors**. Final observed Data-volume free space is **28.77 GiB**, versus
1.4 GiB at the initial investigation and about 3.5 GiB before cleanup. These are observations,
not an exact attribution of net free-space movement: other active chats created new experiment
copies and wrote artifacts during the operation. New compressed archives occupy 19.77 GiB.

## Requirement and affected paths

Remove abandoned test fixtures, superseded independent canaries/diagnostics and completed
Learning evaluation copies while preserving active company work, human pauses, required recovery
checkpoints and immutable proof. Scope is the local cluster at
`/opt/homebrew/var/postgresql@16`; the maintenance driver verifies that exact data directory.
Remote databases are outside this operation.

Read the current trial-root `AGENTS.md`, native retention implementation and live catalog rather
than applying the older main-checkout helper to shared-database aliases. Ordinary Alpen windows
already reuse `fyralis_alpen_20261001_cont241`. The qualified native dry run and apply select
zero remaining ancestors under the v290 head. Independent evaluation copies need a separate
retirement inventory; native continuation retention does not select them.

Inventory saved manifest/preparation/progress/budget/result/archive references, known standalone
archives and live client connections. Literal search across current `src`, `scripts`, `tests`
and `Makefile` finds no selected database names. Historical bundle/report references remain as
evidence; the retirement receipts identify their archived replacement. Current campaign harnesses
and their frozen source/template copies remain available. The unused v127 preparation branch
is retired after confirming v128 continued directly from v126 and no later consumer selected v127.
A failed restore target is retired after its v2 replacement; the v2 verifier is then retired after
its already executed exact reconstruction and native replay proofs complete.

## Executed proof

- Drop 63 abandoned pytest databases, excluding young fixtures and rechecking
  database identity and connections immediately before PostgreSQL performs each deletion.
- Retire 58 larger historical/evaluation databases after
  full archive decoding through `pg_restore --file=/dev/null`, SHA-256 capture and identity/client
  rechecks. Reuse the existing failed-v44 archive after its saved SHA-256 matches; do not duplicate it.
- The eight closed H/handoff evaluations already have passing actual native, zero-provider replay
  receipts covering all 118 table roots. Verify those receipts and closed ledgers before retirement.
- Retire one completed composite restore verifier only after its saved schema/sequence/row-root
  reconstruction proof, native replay proof and both archive hashes pass.
- Final catalog assertion confirms every selected database is absent and every required original
  database OID is preserved. Read-only queries succeed on the current Alpen tenant lease, frozen
  source (26,351 Evidence rows) and latest Learning checkpoint (nine passes).
- All drops use PostgreSQL; no database files are deleted directly, no client is forcibly terminated,
  no cleanup database is created and no provider/model call is made by this operation.

The final catalog contains 29 databases, including three PostgreSQL system
databases, with 43.65 GiB of database content. Every remaining database has an explicit
retention reason in [the final catalog and proof](/Users/rachinkalakheti/fyralis-company-trial-alpen/database-cleanup-20261012-01/final-verification.json).

## Lifecycle and records

Added: one-off maintenance helper, selection inventories, versioned receipts, full compressed
archives and this report. Modified: current-position, journey and reusable-learning records.
Superseded/retired/deleted: the 122 listed physical local database copies.
Preserved: all historical bundles, manifests, failure logs, raw model receipts, old migrations,
current source/working databases, paused checkpoints, the named independent pre-repair240 and
203/194/187/181/180 checkpoints, and active campaign work. No runtime path, product contract,
schema, migration, configuration, worker policy, model allowance, compatibility path or scheduler
is added or changed. The helper is an operation artifact, not installed automation.

`decisions.md` stays unchanged because this is explicitly authorized one-time maintenance,
not a new runtime or continuing retention policy. `todo.md` stays unchanged because no new work
is explicitly postponed or resumed. Initial main-checkout maintenance imports stalled; stop only
those maintenance processes and use the existing offline qualification environment. Source/runtime
files and active workers are not altered to work around those imports.

## Remaining boundaries

Full standalone archives are decoded completely without importing new databases. This proves
archive readability; it does not establish a later restore or semantic replay for every historical
archive. The completed composite verifier has separate actual reconstruction/replay receipts.
This is storage and retention proof, not a new live-model quality or production claim.

Active campaigns continue creating/writing their authorized copies independently. Their unfinished
execution/proof work and the explicitly required checkpoints remain; this cleanup does not cancel
those jobs or add unattended pruning. Historical bundles and compressed recovery archives are
preserved, so this operation does not reclaim their file storage.

## Receipts

- [Final catalog, counts and verification](/Users/rachinkalakheti/fyralis-company-trial-alpen/database-cleanup-20261012-01/final-verification.json)
- [Read-only protected-boundary proof](/Users/rachinkalakheti/fyralis-company-trial-alpen/database-cleanup-20261012-01/protected-boundary-read-proof.json)
- [Scratch deletion receipt](/Users/rachinkalakheti/fyralis-company-trial-alpen/database-cleanup-20261012-01/scratch-deletions.jsonl)
- [Historical retirement receipt](/Users/rachinkalakheti/fyralis-company-trial-alpen/database-cleanup-20261012-01/database-retirements.jsonl)
- [Completed comparison retirement receipt](/Users/rachinkalakheti/fyralis-company-trial-alpen/database-cleanup-20261012-01/worker-two/database-retirements.jsonl)
- [Abandoned preparation and failed restore retirement](/Users/rachinkalakheti/fyralis-company-trial-alpen/database-cleanup-20261012-01/obsolete-unstarted-and-restore/database-retirements.jsonl)
- [Finished restore-verifier retirement](/Users/rachinkalakheti/fyralis-company-trial-alpen/database-cleanup-20261012-01/finished-restore-verifier-retirement.json)
- [Qualified native continuation prune receipt](/Users/rachinkalakheti/fyralis-company-trial-alpen/continuation-retention-20261012T232750Z.jsonl)
