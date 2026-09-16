# Learning session material reuse — September 16, 2026

## Delivered

Native continuous Learning now shares an ephemeral index catalog across questions. Each preparation
and Search response sends only new or changed index rows, plus the complete eligible reference set
for that question. The existing question-specific request remains the authority for reads and
publication. Seeing material in an earlier question does not grant a later question permission to
use it. Search can expand eligibility without retransmitting unchanged rows already delivered.

Implemented on `codex/learning-session-material-reuse`, based on local main `5d47259c`. Existing
uncommitted demo/doc work and historical receipts remain preserved. This is an authorized change
to the native delivery wrapper/tool descriptions; shared semantic selection/admission policy stays
at the latest local-main baseline. No commit, merge or push performed.

## Verification

- 61 tests passed, including actual native MCP execution, publication/rejection and replay, material
reads, short handles, maintenance and worker integration. `tests-final.txt` is the final receipt.
- Cross-question regression: a known handle is refused when outside the second question's scope;
a subsequent Search can make it eligible while returning zero redundant index rows.
- Metadata changes are redelivered; repeat preparation sends an empty delta with full membership.
The catalog resets for each conversation. Exact statements and source lineage are unchanged.
- All 23 saved preparation/Search context packets across the eight-case campaign reconstruct their
original per-question indexes exactly using the new projection. Header/owner/target/inquiry
metadata remain equal. Full reads and submission outcomes are not altered by this replay.
- Recorded tool-result payload falls from1,156,662 to750,213 serialized characters:35.14% reduction,
including the new eligible-reference lists. Single-question cases grow slightly because membership
is explicit; the net benefit comes from multi-question reuse.
- Targeted Ruff checks, mypy on all three changed source files, public contract snapshot and
`git diff --check` pass.

This is provider-free transport/integration qualification. No new live-model run was made.35.14%
is serialized tool-response reduction, not a measured token, dollar or latency saving. Initial
frontier size, full-read payloads and accumulated conversation input remain cost contributors.

## Lifecycle and consumer audit

Added `LearningMaterialDelivery` as a small per-conversation cache. Modified MaterialContext's
additive eligible-reference field, native preparation/Search wiring and MCP/native instructions.
Updated material/selection tests and actual-MCP expectations to reconstruct the full per-question
view from deltas. Added an artifact-only replay proof against unchanged historical packets.

Retired unconditional full-index transmission at every native preparation; Search now uses the
same conversation-wide cache. There is no old/new runtime flag or persisted cache. The pure
`material_context` function remains the canonical full projection and legacy standalone delta
utility, not a competing native architecture. All active MaterialContext producers and consumers
in provider wiring and MCP serialization were searched and updated. Short handles already map
fields ending in entry_version_ids, so the added membership list uses existing exact decoding.

Schemas: additive ephemeral tool payload only. No database schemas, migrations, public domain
contracts, model defaults, dependencies, canonical readers/writers, or ingestion/Learning admission
rules changed. Historical receipts/readers and prior failed test output preserved. No deferred
cleanup introduced. Remaining initial-context and full-read optimization is outside this fix.

Journey and decisions record this implementation and measured reason to revisit earlier index-reuse
deferral. Learnings records the delivery-versus-authority distinction. TODO unchanged: no explicit
new deferral was agreed. Main/demo deployment unchanged; candidate is available on its branch.

Artifacts: `artifacts/learning-session-material-reuse-20260916/`, especially `packet-replay.json`,
`replay_packets.py`, `tests.txt` (old full-packet assertions failed), and `tests-final.txt`.
