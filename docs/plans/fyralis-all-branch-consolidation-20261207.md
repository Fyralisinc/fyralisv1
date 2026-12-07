# All-branch and PR consolidation — 2026-12-07

Bring latest local/remote work into `codex/fyralisv1-consolidated`, preserving independent
behavior and regression assertions rather than reapplying already-integrated patches. The owner
explicitly selects this destination; keep `main`, source branches and GitHub PR statuses unchanged.
Use the isolated `feat/consolidate-all-branches-20261207` worktree, then advance and publish only
the requested target after review and relevant local checks. No force-push or destructive reset.

## Frozen inputs and lifecycle

- Target: origin `33141422`, including merged PR27.
- Current SAP/combined work: `codex/fyralis-saurya` `2645a479`, already pushed/clean.
- Newer Shaurya work: origin `codex/shaurya-live-pilot-preflight` `15dd9224`, four commits
  after the earlier integrated `7ddbc0b2` (shared inquiries/warehouse discrepancy follow-ups,
  signed Collections sharing, bounded queued evidence release and signed-link browser waiting).
- Inventory every local branch, actual remote head and all26 PR head refs, including closed PRs.
  All26 PR heads are already ancestors of the current Saurya tip. Record their exact GitHub
  metadata/head SHAs and verify against fetched PR refs; do not infer missing work from status.
- Review local SAP donor commits by exact patch equivalence or named current corrected
  implementation/test replacement. Failed/intermediate versions remain evidence, not runtime.

Add a versioned integration inventory, per-file conflict/preservation review, scoped proof/closeout
and meaningful learning records. Modify existing implementation, tests, contracts, packaging and
migration registration only where the incoming source actually overlaps. Preserve all original
SQL bytes from both inputs; use a new forward migration only if a concrete combined constraint
requires it. Preserve both export-based Shaurya and native ERP/SAP paths, original guarantees,
source/runtime pins, historical failure receipts and declared qualification limits.

No new ingestion architecture, schema/store, compatibility flag, provider/model call, production
deployment, company-data copy, source credentials, business write, scheduler or VPN is selected.
CI remains skipped and the ERP3.507275s/2s performance/other pauses remain held. A local functional
test is not live-provider or performance qualification. Existing lint/architecture debt stays visible.

## Execution and acceptance

1. Pin complete ref/PR inventory and audit ancestry, patch equivalence, substantive assertions and
   current replacements. Keep local branches even if their code is already integrated.
2. Merge the reviewed current Saurya input and current remote Shaurya input through ordinary
   reviewed merges. Resolve overlapping producers/consumers and regression fixtures deliberately;
   no blanket side choice or whole-directory restoration. Include main's integration ancestry
   after proving its tree/behavior relationship, without changing main itself.
3. Preserve all named consolidation guarantees and full witness bodies; reconcile only actual
   changed witnesses after input review. Regenerate combined public snapshots from reconciled
   owners, preserving SAP profiles and independently reviewing intentional upstream changes.
4. Run `make consolidation-check` before affected scoped gates. Run relevant restored
   acquisition/paging/routing behavior checks and migration/package/public-boundary tests;
   use the existing native harness when a concrete changed boundary requires it. No CI wait.
5. Recheck actual remote heads/PR inventory for drift, reconcile new work if any, then fast-forward
   the named destination and push normally. Verify remote/local SHA equality and clean state.
6. Retire only newly owned completed worktree/test resources after compact receipts; preserve
   branches and original failures. Update records and give exact Git/check/remaining-gap closeout.
