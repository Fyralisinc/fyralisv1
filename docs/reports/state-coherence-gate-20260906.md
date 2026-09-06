# Precommit State coherence repair — 2026-09-06

The failed B6 proposal updated Customer Orbit to February14 while explicitly retaining Project A's
January31 deployment dependency. Existing admission proved that KEEP named an issued entry; it did
not independently assess the combined proposed State. The source being authentic was insufficient
to justify retaining its superseded current meaning.

The runtime now pauses before finalization writes when a proposal changes one Object while retaining
an observed entry grounded in that Object on another Object. A separate read-only model turn receives
the frozen State/Evidence and complete proposed calls. Every selected entry needs exactly one verdict
and issued Evidence references. Only a complete compatible audit permits that exact proposal through
normal admission and persistence. Stale or uncertain findings enter the existing bounded full-proposal
repair, carrying the actual findings. The repaired result is audited again, including originally
flagged entries that repair revises or closes. Dropping the proposal cannot bypass the gate.

Malformed, incomplete, foreign or duplicate findings, timeout, exhausted repair, and absent detailed
context stop without finalization writes. Partially rejected noncanonical finalizations cannot be
substituted for a complete auditable proposal. The audit does not Search, mutate State, or become
Evidence. Historical outcomes and enduring dependencies can remain when explicitly compatible; no
code automatically deletes a dependency because a date changed.

Existing journal attempts reconstruct pending proposals and rejected findings on resume. Audit
protocol correction retains its issue codes and read-only tool restriction. The maximum provider
allowance adds at most one audit per initial/repaired proposal (two with the current one-repair cap);
physical experiment ceilings remain unchanged. Production State-only prompt/protocol versions are
now `semantic-object-state-only-v52` / `capability-calls-v34` through existing composition constants.
No live calls were made in this repair.

## Verification

- 180 tests passed across runtime, admission, provider, topology and public-contract snapshots.
- The final State-only regression fixture adds a protocol-correction case: all12 cases pass with
  Search disabled, exercising repair/re-review, historical and enduring KEEP, missing/duplicate/
  foreign review, uncertain/exhausted repair, timeout, abandoned repair, terminal replay and
  interruption after the rejected audit was journaled. Each provider turn asserts neither Object
  has been written. These are scripted control tests, not live judgment qualification.
- 14 composition, normal State-only assimilation and saved-prefix consumer tests passed.
- Strict mypy and Ruff checks passed for the changed runtime/provider modules; public snapshot
  regenerated for the new typed request/review contracts. Provider transport schema and actual
  parser round-trip the read-only call with a one-call response limit.
- Read-only inspection of saved logical call29, run
  `assimilation-batch:50fdca0f7c0412b8f1242b53d9dfe2ff:1`, selects three retained entries, including
  exact failed dependency `olste_dfdea0b335fc951dca9344d54e6ac5c7`. All three were already detailed in
  the saved model context. Saved model-calls SHA256:
  `0e5e470cc014e250c923863ac04a8332d7b890c42342fcc7ad5f41c0a37716d1`.
  Selection proof: `artifacts/evaluation/state-coherence-gate-20260906/saved-b6-selection.json`.
- Original `live-20260906T145108Z` manifest verified: all45 files unchanged. Its retained database
  was accessed with PostgreSQL transaction read-only enforced. Original main was not modified.

## Lifecycle and limits

Added: bounded candidate selection/instructions, typed audit proposal/finding/call, runtime audit
transition and regression fixture. Modified: provider schema/compact payload/parser, repair guidance,
State-only version constants, current public contract snapshot and topology assertion. Composition
and CompanyYear consume those constants; saved-prefix reconstruction retains exact-request checks.
Retired: direct commit of structurally admitted risky retained-State proposals without an independent
coherence assessment. No flag, alternate writer, migration, new database schema or compatibility
worker was added. Removed now: no historical artifacts or unrelated runtime paths.

Preserved: Object registry, Evidence authority, current State writer, original failure databases,
dumps, receipts and historical prompt identities. Scripted corpus/control providers are not promoted
to semantic auditors; absent valid review output fails closed. No synthetic universal-compatible
fallback was added. Older saved-prefix outputs are not silently adapted across the new protocol.
Journey, decisions, TODO and learnings record this implementation and its qualification boundary.

This gate covers retained observed cross-Object facts in activated State. It does not prove that all
company Objects were retrieved, inspect every possible same-Object contradiction, or independently
revalidate synthesized Learning beliefs. The same configured model performs the separate audit;
it can still make an incorrect compatible judgment. A bounded live checkpoint continuation must
establish actual audit/repair quality before claiming the B6 story is fixed end to end. The earlier
Learning timeout and B7–B8 remain unqualified; no replay or live rerun was authorized by this repair.
