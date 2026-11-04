# Assimilation world-model prompt revision — 2026-09-06

User authorized the reviewed replacement in a new branch and tests. Implementation is isolated at
codex/assimilation-world-model-prompt from e8cce5cf; original main, changing-company-story worktree,
its untracked reports, databases and failed receipts remain untouched.

Lifecycle before implementation: replace the shared Object-State semantic prose with the approved
result-first policy; consolidate the duplicate projection section; update capability-selected Search,
historical-context and Investigation guidance, provider wrapper, current prompt identities and active
default/test consumers. Preserve Question answering, legacy Proposition operations, review schema and
gate, source authority, admission, State schemas/migrations, registry, retrieval wiring, all historic
receipts and protocol identities. Add focused actual-rendering tests and a versioned evaluation-only
comparison runner/artifacts. No new product subsystem, flags, compatibility layer, database schema,
or automatic retries. Retire only duplicated/contradictory prompt prose and obsolete byte assertions.

Run focused prompt/provider/runtime/coherence checks before live calls. Freeze implementation before
live comparisons. One bounded experiment: at most 16 no-retry provider calls, gpt-5.6-sol medium,
180 seconds per call, comparing old and new instructions on the saved B6 input plus varied existing
semantic cases. Use the actual provider serializer/schema/parser; preserve full prompts/raw responses
and classify meaning separately from structure. No full-story restart, Learning run, production
selector promotion or automatic prompt retuning after results. Existing cases are regression controls,
not a blind holdout. Record exact arm differences including wrapper changes; do not claim one-clause
causality or full source-to-commit E2E proof from this component experiment.

Closeout: update journey, accepted behavioral decision and reusable lesson; record unfinished semantic
qualification in TODO only if evidenced. Preserve each failed result and distinguish local controls,
live semantics and production. No cleanup of unrelated files or databases.
