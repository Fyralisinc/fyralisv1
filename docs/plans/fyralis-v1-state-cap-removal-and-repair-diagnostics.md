# Remove aggregate State capacity and preserve repair reasons

Authorized 2026-09-09 after Harbor's15 entries occupied7614 characters and a16-entry update
repeatedly exceeded8000. The live run stays stopped; implementation and provider-free proof only.

Lifecycle before implementation:
- Remove the aggregate per-Object State character constant, admission/persistence checks and
  summary/read-model maximum lengths. Remove its public export; audit all imports and consumers.
- Preserve per-entry1980-character limits, Evidence support limits, source/access validation,
  atomic finalization, query/context/history selection budgets, and immutable historical receipts.
  History candidates may contain a larger complete State; selected history remains budgeted.
- Modify runtime repair diagnostics to retain actionable ValueError/validation explanations,
  including field locations without dumping invalid input. Preserve reasons in the existing
  journaled error string so restart reconstructs the same feedback. Explain correction versus
  explicit ABSTAIN using existing terminal semantics; no new model, retry stage or tool.
- Modify prompt/protocol versions and public schema snapshot for relaxed State contracts.
- Add capacity/admission/persistence/readback and repair/correct/abstain/replay regressions.
- No new persistence tables, schema fields, SQL migration, config flag or compatibility writer:
  PostgreSQL text columns have no aggregate size constraint. Preserve all historical migrations.
- Update journey/decisions/learnings and record proof. No cleanup deferral or live resumption.

Acceptance: a multi-entry State above8000 survives admission, atomic persistence, readback and
replay; query/history budgets remain explicit. A remaining validation failure identifies what
failed, survives journal reconstruction, and can be corrected or terminated without partial writes.
