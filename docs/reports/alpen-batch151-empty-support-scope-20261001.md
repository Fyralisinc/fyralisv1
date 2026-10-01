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

V58's saved proposal was created with the incorrect scope. Its one affected
Object section therefore needs the existing localized model review; the other
saved sections can be reused. Live completion and exact route publication
remain a separate gate.
