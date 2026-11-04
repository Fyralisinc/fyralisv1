# Current-system consolidation — September 16, 2026

## Selected system

The consolidation starts from local main `5d47259c`, the selected current identity, State,
assimilation, MCP Search, continuous Learning, background worker and perspective-preserving core.
It adds the working Rook workspace, Learning delivery reuse and qualified source ingestion.
The intended working checkout is `/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main`.
See [current-system guide](../runbooks/current-system.md).

| Origin | Selection |
| --- | --- |
| Local main `5d47259c` | Preserve current semantic/runtime implementation and known limitations |
| `codex/learning-session-material-reuse` dirty work | Include conversation-local material catalog and exact per-question eligibility; include tests and proof |
| Latest `demo/rook` in `fyralis-main-optional-keep` | Include focused company workspace, recorded source-backed story, read-only company projection and explicit live questions |
| `codex/real-source-integration`, `94ef83b7` | Port Slack/Notion/Jira capture, custody, ingestion, frozen source execution, canonical source citations, tooling and tests |
| Remote source branch, `432c2cd5` | Include later Jira preflight bootstrap-budget control and test; no donor semantic-runtime replacement |
| Dirty provider diagnostic fix in `fyralisv1` | Integrate numeric marker boundaries while retaining newer explicit schema-error precedence |
| Cloud provisioning commit `543efa17` | Preserve historical branch/receipts; do not migrate or reconfigure the existing company cloud database |
| Older identity, coverage, cache, and source-trial experiments | Preserve; don't replace the current semantic core with these older snapshots |

The complete pre-integration reference inventory is in
`artifacts/consolidation-20260916/branch-inventory.json`. Many apparent branches already point to
commits included in main. Selectively ported branches can still appear unmerged to Git; that does
not mean their selected source slice is missing. Remote main was an ancestor of local main after
fetch; no remote-only main change was discarded.

## Required integration repairs

1. Preserve both source readiness and identity readiness in ordinary and exact outbox claims.
   Two PostgreSQL regressions test each guard independently and both together.
2. Preserve all 141 SQL references in the two prior manifests byte-for-byte. The union contains
   80 unique migrations. Main and source histories differ in two component orders, so the unified
   loader explicitly accepts those histories while still rejecting arbitrary gaps, unknown applied
   files and changed checksums. Both database upgrade paths and repeat application are tested.
3. Combine Rook and real-source signal definitions as `signal-types-v7`; regenerate the public
   contract snapshot. Shared semantic policy and current prompt/protocol defaults are unchanged.
4. The source test's old 60,000-character budget failed after four successful batches at 61,566
   characters. Its declared integration budget is now 100,000; operator instructions expose that
   explicit choice. Runtime guards remain enforced; growing context can still stop a bounded run.
5. Continue using main's current background worker, including pending-work and company fallback
   fixes. Do not restore the source branch's older worker or alternate digest alias.
6. Move 35 numbered duplicate Python/SQL/test assets outside active discovery directories to
   `artifacts/archived-duplicates-20260916/`, retaining their bytes and history. No active consumer
   references these numbered paths. Broad cleanup remains separate.
7. Update continuation tests that hardcoded an obsolete prompt/protocol pair to use current
   exported constants. The runtime version guard stays unchanged; all four tests pass.
8. Bring the compact original QA answers/cited sources with the demo so its packaged recording
   can be verified in this checkout. Do not copy the database or fabricate new Learning findings.

## Preservation and lifecycle

Recovery bundle:
`/Users/rachinkalakheti/Documents/ChatGPT/fyralis-consolidation-20260916T081233Z`.
It contains a verified complete all-ref Git bundle, ref/worktree/stash inventories, dirty patches
for active donor worktrees, and copies of the recent demo/docs/Learning proof. Originals, other
untracked receipts, databases, ignored credentials and stashes remain in place. Main's previous
commit also has `codex/backup-main-before-consolidation-20260916`.

Added: source/custody packages and tools, Rook workspace, current-system guide, explicit migration
upgrade controls and qualification inventory. Modified: Evidence writer/readiness, source citation
release, native Learning delivery, exact-batch execution, signal catalog, manifest, architecture
adapter declarations and contract snapshot. Historical SQL and selected semantic core remain
unchanged. No dependency/lock change, schema rewrite, feature flag, persisted delivery cache,
second semantic runtime, provider call, real-source capture, database migration or deployment.
The clean checkout has its own environment installed with `uv sync --frozen --all-groups`.

Superseded: choosing different working directories to obtain the recent selected features.
Archived now: numbered duplicates that interfere with code/test/migration discovery. Not deleted:
branches, worktrees, history, original receipts, databases or credentials. Migration compatibility
is owned by the migration loader; remove the alternate-order handling only after all supported
source databases upgrade and preserved historical upgrade support is deliberately retired.

## Limits retained

This is consolidation, not production qualification. Known semantic omissions, incomplete employee
coverage, the Learning provenance-capacity case, unmeasured live token savings, snapshot-only
source semantics and local/demo operational limits remain. The old running preview was not
restarted or silently pointed at the new code. A clean Git checkout still exposes historical
artifact-dependent test debt. The architecture audit has ten findings, all also present in the
previous main under the same checker; `architecture-comparison.json` records zero new findings.
Two existing long-line lint failures in old tests remain. Cleanup is recorded in `todo.md`.


## Executed checks

- Final source/migration/readiness/Jira/demo integration suite: 61 passed in the new checkout's
  own environment. Fresh databases, upgrades from both branch histories, exact replay and arbitrary
  migration-gap rejection are covered. No retained company database was mutated.
- Focused Learning/native MCP/provider diagnostics: 47 passed. Continuation tests after replacing
  obsolete test-only version literals: four passed.
- Strict mypy: 206 source files pass in the new environment. Public contract snapshot, JavaScript
  syntax, operator `--help`, changed-source lint and source/document whitespace checks pass. Raw test
  receipts retain their original whitespace.
- Broader diagnostic sweep intentionally interrupted after 1719 passes and 124 failures; this is
  not a full-suite pass. 85 failures are missing historical artifact files. Others include old
  semantic/transport fixtures, prompt-size expectations and existing architecture violations.
  The source budget failure in that earlier sweep is repaired and covered by the final 61 checks.
- Six representative non-file evaluation failures reproduce against exact pre-consolidation
  source and migrations from `5d47259c` (three other sampled checks pass). This establishes those
  six as prior debt, not all remaining historical failures. No blanket claim is made that every
  uninvestigated legacy failure is harmless.

Raw results and the baseline comparison are retained under `artifacts/consolidation-20260916/`.
No historical receipt was rewritten to change its score. A generated identity-sequence artifact
from the broad audit is preserved in the external recovery directory rather than added as product
code. The retained local tests and operator path support moving on to the requested cleanup phase;
production traffic, full old-assay portability and new live semantic qualification remain separate.


### Core sweep and final accounting

The independent core sweep completed 1,525 tests: 1,521 passed and four failed. Three failures were
the obsolete continuation-test version literals described above; all four continuation tests
subsequently pass with current constants. Thus 1,524 distinct core checks have passing evidence
across the sweep and correction rerun. The remaining check hashes a missing August 13 archived
run bundle (`test_companyyear_v6_fixture_manifest`); its runtime fixture remains present and its
checksum expectation was not relaxed. This is not a claim of a wholly green repository suite.

Records updated: current position and dated entry in journey; consolidation design in decisions;
migration/readiness lesson in learnings; explicit post-consolidation cleanup/compatibility ownership
in todo; plan, operator guide and this report. Historical reports remain historical.

Publication scope: committed to local main only. No GitHub push, hosting, production activation,
new live-model qualification or database upgrade was performed. Use the new `fyralis-main`
checkout for follow-up work; existing donor worktrees still preserve their prior branches/dirty work.

Consolidated runtime commit: `77ab197fd34204f3a00b16318eb6028a8a885381`. Local main was fast-forwarded to this commit in the
new checkout. All four preserved donor tracked patches still match their pre-integration backups.
