# Optional KEEP integration into main

User authorized adopting the latest narrow-review branch and preserving the current version.
Source branch: `codex/narrow-review-pilot`, commit `c7244096`.

Preserved versions:
- `codex/backup-main-before-optional-keep-20260909`: original main, `4eded825`.
- `codex/backup-demo-before-optional-keep-20260909`: current demo implementation, `0732754c`,
  including the previously uncommitted State-cap removal and repair diagnostics.

Integration preserves the Learning snapshot repair and current demo fixes. Detailed unrelated
entries no longer require KEEP merely because their Object is relevant. Source-linked direct
entries and affected/referenced existing entries still require a permitted disposition. Optional
entries remain readable and writable; a voluntary KEEP is permitted for issued, detailed observed
State under its correct owner. There is no alternative policy flag left active on main.

Two small integration repairs were necessary: finalization had incorrectly treated optional KEEP
as forbidden, and ordinary turns omitted the visible corroborating handles used by the source-link
selector. These are aligned without widening Evidence access or changing atomic writes. Tests
retain mandatory-review coverage by explicitly revisiting support and cover optional omission,
voluntary KEEP/SUPPORT, detailed validation repair, interruption/replay and no-write ABSTAIN.

Shared prompt/protocol conflicts use combined versions: generic prompt v69-optional-keep/protocol35,
State-only prompt v71-optional-keep/protocol52. Configuration defaults and the public snapshot match.
Historical reports and quality omissions remain unchanged; adoption does not establish semantic
non-inferiority. The Rook run is still stopped at167. No live model calls or remote push are included.

Lifecycle: add backup refs, merge ancestry, regression controls and proof records; update required
review wiring/validation, version defaults and documentation. Preserve all historical migrations,
receipts, databases and original dirty worktrees. No new schema, compatibility writer, retry loop,
policy flag or deletion. No new cleanup deferral. Journey/decisions/learnings/TODO and both plans
record adoption and the integration findings.

Validation results are recorded after the final regression run in the closeout below and in
`artifacts/evaluation/optional-keep-main-merge-v1/`.

## Validation closeout

238 provider-free tests pass in104.17 seconds. Ruff, strict mypy for the combined runtime/State and
Learning modules, architecture, public-contract snapshot and whitespace checks pass. Tests include
actual background Learning cadence/migrations and both optional review behaviors, not just selector
unit checks. The first integration pass found the voluntary-KEEP defect, stale blanket-review test
assumptions and an absent external frozen fixture; their original failure log is retained. A focused
source-overlap control also exposed the missing corroborating-handle projection. The final run passes
with the corrected projection and unchanged test fixture bytes.

No live semantic quality rerun was performed. Main is advanced only after these checks; exact commit
IDs and preserved refs are recorded in the final merge receipt.
