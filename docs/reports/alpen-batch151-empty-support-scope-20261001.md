# Alpen batch 151: empty support-only State target

V58 retried batch 151 after V57 timed out without a proposal. Its first call
finished in 303.8 seconds. Final admission rejected one proposed Object State
section with `object_state_visible_target_support_only`; the worker stopped
before a second call. All 16 routes remained pending. V57 and V58 bundles and
databases are preserved. This report concerns mechanical correctness; model
answer quality was not reviewed.

The first model packet listed the affected Object as a bare handle. The packet's
declared default made that a `direct` writable target with no current beliefs.
Final trusted admission classified the same Object as `visible_support_only`.
The model had therefore been given the wrong write scope. This explains the
localized repair request without blaming the model for ignoring an instruction
it never received.

The adapter builds Object rows from `object_state_target_handles`. It found no
`ObjectLocalStateContext` for this target because State entry selection can
omit every entry. It then defaulted the missing context to `direct`. The
trusted snapshot retained the target's `visible_support_only` authority. State
discovery deliberately produces support-only targets, so the missing-context
case is a normal pathway, not an exceptional corrupt record.

The correction carries a scope-only Object context when a non-direct target has
no selected entries. The reconciliation adapter and compact first packet then
retain `visible_support_only`; they no longer grant the default direct scope.
Direct targets with no State remain represented by the existing default. The
change does not alter State selection, admission authority, identity, schemas,
migrations, persistence, configuration, or model settings. No compatibility
path or flag was added. Historical bundles and receipts remain immutable.

Focused tests cover both a target with no current State and a target whose
existing State entry was omitted by routing. They verify the scope in the
runtime context, reconciliation projection, and compact initial packet. The
assimilation gate passed 511 provider-free tests, typing, architecture, and
contracts. Scoped lint and format pass. The global format target is currently
blocked by preexisting formatting in unrelated files.

V58's saved proposal was created with the incorrect scope. V59 used one
localized model review of the affected Object section, preserving the rest of
the proposal. The reviewer removed its one invalid State row, but the local
patcher rejected any change in row count and stopped before another call.
Again, all 16 routes remained pending. This was a second host defect: the
reviewer had made the correction that the trusted scope required, but the
local edit contract could not express deletion.

The local patcher now accepts removal of one selected State row when every
remaining row is byte-for-byte unchanged. It omits the Object section if its
last row is removed. For a specifically reported support-only target, the
reviewer can remove all rows in that selected section. No sibling Object,
Goal, Investigation, or identity row can be edited by this path. The complete
validator still checks the amended proposal. The review prompt states this
local deletion option. No schema, migration, persistence, configuration,
model setting, or second architecture was added.

Focused tests exercise single-row deletion, sibling preservation, and
support-only whole-section deletion. A provider-free replay of V59's exact
saved review response now removes only its rejected Object section while
preserving the other four Object sections and all Goals and Investigations.
The wider assimilation gate passed 513 provider-free tests, typing,
architecture, and contracts; scoped lint and format pass. Live publication
was a separate gate. V60 cloned V59 without canonical edits, verified all
24,149 frozen routes pending, and replayed the exact saved V59 review response
with a hard zero-provider-call guard for batch 151. The batch completed in
22.7 seconds, with zero new model calls, zero repairs, and exact 16/16 route
publication. V60 then advanced to batch 152 under the one-call stop rule.
This is mechanical completion, not a semantic answer-quality assessment.

The first V60 database clone attempt failed because the local disk filled and
PostgreSQL entered crash recovery. No worker was launched from that attempt.
We cleared only a stale VS Code updater cache and the rebuildable `uv` cache;
PostgreSQL recovered, V59's 24,149 pending routes were reverified, and the
second clone succeeded. No Alpen bundle, database, or receipt was removed.
Future clones must check free space first.
