# State-first context result

140 provider-free regression tests passed. Ruff passed; strict mypy passed for3 changed source modules; architecture and public contracts passed.

Saved-context read-only check:47 State entries,38 related entries,15 bootstrap Evidence bodies,0 required reviews. No model calls, journal writes or live assimilation in this check. New runtime regression proves related State can remain unchanged with a hydrator that fails if called, and replay remains call-free. Existing cross-owner revision, source-correction and Search tests pass.

Removed: exhaustive affected-State recall helper, eager initial assimilation/reconciliation history hydration, scope-only mandatory review and related-scope hard-required detail. Preserved: source-linked reviews, State/provenance, permissions, grounding, explicit Search/history hydration, question hydration, atomicity and replay. Recall count200; character limits unchanged. No migrations or schema changes.

Initial integration test failure was a stale assertion that a successful related-entry revision must also have been mandatory; updated to assert optional review while retaining successful revision and zero-repair checks.

Live run stays stopped at183/238. No claims of live semantic quality or performance. Relationship expansion itself remains; State presentation uses existing routing budgets, and explicit Search can still return historical source context. No new flags or compatibility path.
