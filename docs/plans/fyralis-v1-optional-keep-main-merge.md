# Adopt optional KEEP on main while preserving current versions

User authorized merging the latest narrow-review branch into main on 2026-09-09 and explicitly
requested preservation of the current version. Source: codex/narrow-review-pilot at c7244096.
Main before integration: 4eded825. The uncommitted current demo repair is preserved at 0732754c.

Lifecycle before merge:
- Add two backup refs: codex/backup-main-before-optional-keep-20260909 and
  codex/backup-demo-before-optional-keep-20260909. Preserve original worktrees, dirty files,
  databases and all run receipts. The demo snapshot includes cap removal and diagnostic repair.
- Merge the latest narrow-review branch and current demo snapshot in an isolated integration
  worktree, preserving both runtime changes and all ancestor Learning/Rook changes.
- Modify conflicting shared prompt/protocol/default versions to identify the combined policy;
  regenerate the public contract snapshot and update policy-specific test expectations.
- Supersede blanket KEEP for detailed direct entries with source-linked mandatory review.
  Keep affected/referenced reviews mandatory, optional context writable, and all source/access,
  State capacity-removal, repair, replay and atomicity contracts intact.
- No new model, flag, compatibility runtime, schema field or migration beyond those already in
  the merged branch. Preserve historical migrations and receipts unchanged. No deletions.
- Document user-authorized adoption separately from historical pilot findings: measured source
  omissions remain known evidence; this merge does not establish quality non-inferiority.
- Validate the combined runtime before moving main to it. No remote push or live demo restart.

Integration findings: the source branch narrowed the required set but still rejected voluntary
KEEP outside it. Relax only that mismatch: KEEP remains limited to issued, detailed observed entries
under the correct writable owner. The selector also considered corroborating handles that ordinary
turns always omitted; project only already-visible corroborating Evidence handles so the promised
source-link rule works without adding reads. Existing tests now distinguish optional no-change,
voluntary KEEP/SUPPORT and reprocessed source-linked review. No new policy or compatibility flag.
The frozen phase9 fixture was copied byte-identically into the new worktree for existing worker
integration tests; hashes and original path are recorded in the merge proof directory.
