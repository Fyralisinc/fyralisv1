# Rook formation repair — 2026-09-08

Implemented in `fyralis-rook-demo-stage`, branch `codex/rook-demo-known-identities`.
No live model, embedding, QA, Search or Learning run was started. Main and retained databases remain
untouched. Evidence and a fresh first 18-only preflight are under
`artifacts/evaluation/rook-formation-repair-v1/`.

## Outcome

The original first 18 model proposal, supplied as a controlled provider response, now passes real
source ingestion, Evidence retrieval, provider parsing, trusted State admission and persistence.
All 15 proposed State entries are saved without repair, including Harbor retention/deletion uncertainty
and Relay's Tidal pagination defect. The saved entries retain the 250 ms latency target, two-second
freshness target, zero-duplicate requirement, Jonah's sponsorship and Tomas's proposed rollback role.
Replay makes no additional provider calls. This proves the mechanical admission path for the
recorded State proposal; it does not prove a fresh model will select the same knowledge.

## Repairs

The active fixture is `benchmarks/rook_known_identity_v2`: the same 238 source records and 52 identities,
with 988 supplied references. Version 1's 916 references and all old live receipts remain unchanged.
Document-title identity no longer consumes nested project or person/organization mentions. Explicit
project-channel references associate their source record through the existing source-reference API;
the exact whole-record span is retained rather than fabricating a name in the message body. Channel
membership is identity context, not a supplied business ownership or project-status claim.

After the project bindings were corrected, the real admission check exposed another missing
association: Mei's unquoted first-person statement was not bound to her native author identity.
Two reviewed fixture spans, S004/S005, now have explicit author references. No runtime first-person
heuristic or automatic identity service was added. The intermediate authoring snapshot and failed
check are retained in the artifact directory.

Source `surface` and `parent_item_id` now survive typed Evidence projection and the physical semantic
packet. The consumer audit also updated the belief-reconciliation contract, converter, physical
payload and evaluation reader. Missing fields remain absent on older records. Source locators retain
the existing compact-packet policy; no unrelated metadata expansion is included.

Missing-owner ADD diagnostics identify every failing one-based `add_N` in its call. The rule remains
at least one genuinely relevant cited Evidence record bound to the owner, not all cited records.
Located grounding repairs must preserve the other additions, their order and all other operations.
Other diagnostic classes retain their existing repair constraints.

Every proposed ADD in a rejected call must remain under its exact Object/dimension or receive an
explicit `withdraw_add` explanation. Withdrawals are repair-only, noncanonical and journaled in the
existing attempt JSON. Unknown, duplicate, retained-and-withdrawn or unexplained additions are
rejected. Silent omissions and weakened neighbors abort before any frozen sibling is committed.
Stricter reference/synthesis repair rules still take precedence; abstention remains available.
A withdrawal reason is accountable model output, not an independently verified semantic judgment.

## Verification

- 483 shared regression checks passed, excluding one unavailable historical receipt fixture.
- 100 focused checks passed during implementation; 104 final consumer checks passed after the last
  source-context and prompt adjustments. These suites overlap and are not additive counts.
- Recorded 15-entry proposal commits with preserved qualifications and call-free replay.
- Real controlled repair runs cover corrected support, explicit withdrawal, withdrawal-only no-change,
  omission rejection, neighbor-weakening rejection, rejection outside repair and persisted reasons.
- Repair reconstruction from the journal diagnostic preserves ADD obligations. All 238 fixture records
  ingest/replay with automatic text resolution disabled; forged channel associations fail before writes.
- Strict mypy passes for 137 source files; targeted Ruff, public contracts and diff checks pass.
- Both v1 and v2 frozen manifests validate against unchanged source inputs.

The initial broad run found one changed diagnostic precedence in an existing strict reference-repair
negative control. Restored that validator's precedence and reran the shared suite successfully.
The excluded test is `tests/semantic_loop/test_companyyear_v6_fixture_manifest.py`; it requires absent
`artifacts/evaluation/companyyear-executions/open-live-reviewer-v6-cap1000-20260813/analysis.json`.
Historical receipts were not fabricated or rewritten to satisfy it. Initial failed logs are retained.

## Lifecycle and next gate

Added: v2 fixture, repair withdrawal contract, focused tests, recorded proposal fixture and proof files.
Modified: supplied-binding adapter/builder/runner, Evidence and reconciliation context, admission,
repair validation, provider parser/schema, prompts, protocol defaults 29/45, public snapshot and records.
Superseded: v1 as active demo input and old active protocol defaults. Preserved: original source/gold,
v1 fixture, prior dirty work, migrations, live databases/receipts and intermediate authoring evidence.
Deleted: no historical artifacts or components. No database schema/migration, background worker,
extra model stage, compatibility flag, new identity service or persistent coverage ledger was added.
Current source/script/test consumers have no obsolete v1 fixture path or 28/44 protocol defaults.

Journey, decisions, TODO and lessons are updated. A fresh same 18-record live run remains a separate
authorization/quality gate, using the saved v2 preflight and existing bounded caps. Do not resume an
old v1 database against v2 inputs or broaden to later records based on provider-free qualification.
