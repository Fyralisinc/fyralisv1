# Read-only audit of integration history and lost independent behavior

The user asks for a deep historical audit before the previously proposed identity/live-model work.
Do not start those steps, repair source, merge, checkout/reset refs, update snapshots, run a model,
contact company APIs or databases, change frozen runtimes/budgets/pauses, or resume Alpen. Preserve
all current worktrees and dirty files. Write only new audit artifacts/report and meaningful audit
records. This is diagnosis, not a new consolidation or a claim to recover every abandoned experiment.

## Audit method

1. Census every available valid local/remote/tag commit ref and registered worktree, and record
   exact primary/consolidated HEAD and working snapshots. Use explicit object IDs; retain warnings
   about malformed refs without repairing them. Distinguish reachable history from unavailable or
   uncommitted-only work.
2. Screen every reachable merge and the ancestry of both active targets. For each parent/base,
   account for independent additions/modifications/deletions in runtime, tests, scripts, migrations,
   schemas/configuration and frontend. Detect whole-tree/whole-file parent selection, discarded
   clean incoming changes, later reversions and declared tests which vanished. These are candidate
   signals, not proof that an obsolete implementation should be restored.
3. Review non-merge consolidation/cherry-pick/freeze/port commits and named integration reports.
   Compare selected slices and original assertions against current committed and dirty source.
   Record retained implementation, an evidenced replacement/retirement, a confirmed loss or an
   unresolved preservation question. Trace relevant producers, consumers, active composition,
   recovery/publication boundaries and contract/migration manifests.
4. For high-signal candidates, read original user-visible messages and actual tool calls/results
   from the matching saved chats. Confirm how source selection occurred and what was verified;
   do not read model reasoning or treat commit ancestry as behavior proof.
5. Produce a prioritized evidence ledger with introduced/resolved/current status, exact revisions,
   current paths and reproducible static counterexamples where possible. Do not import application
   modules or execute unrelated tests merely to increase counts. Keep historical absence, current
   wiring defects, unintegrated branch work and intentionally retired systems distinct.

## Closeout

Report the concrete mistakes found, current consequences, evidence and uncertainty; identify the
smallest necessary repairs without implementing them. State complete census coverage and the
limits of semantic/source review. Preserve the prior known October23 optimization incident as a
known control, and do not count its already repaired guarantees as new discoveries. Keep an
explicit current-source/deployment/worktree distinction. Verification is Git/AST/static/transcript
only; no fresh runtime/model/production reliability claim follows.
