# Native validator simplification: offline implementation record

2026-09-28. The active native shared-batch path is implemented; live semantic
quality and latency are **not** qualified. The user-paused Alpen v159 bundle,
database, worker and heartbeat were not resumed or edited.

## Executable core

1. The host issues passage handles only for the source range actually delivered
   in the identity card. A selected surface is matched as a whole mention in
   that passage, case folded and Unicode normalized, then mapped to raw source
   offsets. A unique displayed Markdown link label or duplicated Jira smart
   link maps to one raw occurrence. Changed words, wrong passages, stale source
   hashes and ambiguous mentions reject; ambiguous feedback numbers local
   occurrences and includes short source snippets. The new wire requires a
   passage and disallows model-authored quote coordinates.
2. The native provider returns one direct identity, State and Goal proposal.
   It exposes Search, source read and lookup tools but no identity apply or
   State staging tool. The host keeps exact source bindings distinct from
   `contextual_objects`, which may refer to issued visible Objects absent from
   the cited source. Contextual links neither ground a source occurrence nor
   grant write-owner authority. A Goal revision may remove a contextual link
   while inheriting its Evidence and exact grounding.
3. The proposal and selector digest are saved before publication. Identity
   resolution, newly exposed State/Goal checks, canonical admission, State/Goal
   writers, journal outcome and route acknowledgement use one caller-owned
   PostgreSQL transaction. Rejection rolls the attempt back and permits one
   revised proposal. An interrupted transaction can replay the saved candidate
   without another model call. Existing source, access, version, budget and
   canonical owner checks remain in force.
4. Migration 075 adds separate contextual Object arrays to Goal versions and
   observed State entries. Goal and State Object-scoped retrieval, authorized
   readback, product Goal views, selected-Goal answer orientation and Gap
   watches include contextual links. Readback removes links to inaccessible or
   merged Objects; an inaccessible contextual ID cannot select a visible Goal.
   Learning and owner authority continue to use exact grounded links.

## Lifecycle and consumer inventory

| Category | Change |
| --- | --- |
| Added | `providers/source_passages.py`, migration 075, `shared-identity-batch-v22-atomic-joint`, focused tests and this report. |
| Modified | Native provider/schema/tool configuration, shared identity coordinator, database scope/composition, retrieval and State read transactions, State/Goal admission and stores, State routing, Goal product/answer/Gap readers. |
| Superseded for new native batches | Long model-authored identity quote coordinates, model-facing `apply_identity_decisions`, State stage/finalize and identity-first publication. The new Codex provider selects the atomic contract by capability. |
| Deliberately preserved | Legacy and scripted contract paths, historical migrations, v159 and earlier frozen bundles/databases/receipts, original budgets and model selection. No config flag or background worker was added. |
| Retired now | No old source file was deleted because pinned historical/scripted paths still load it. The new native tool configuration does not expose its write tools. |
| Cleanup gate | After the separately authorized matched live control/candidate check shows no semantic precision/recall or cost regression, isolate old receipt readers and scripted fixtures, search all producers/consumers again, then remove the quote/stage path from current composition. The shared-batch owner owns that cleanup. |

## Provider-free proof

- 158 focused/regression tests pass across passage location, native schema and
  rendered tool configuration, atomic SQL commit/rollback/replay, contextual
  State/Goal admission/readback, Goal correction, access and merge behavior,
  Goal answering/Gap watches, and existing shared identity/retrieval behavior.
- Faults after identity, after semantic publication and after batch receipt
  leave no partial identity, State, Goal or route. A database trigger rejecting
  the Goal writer also rolls back earlier identity and State effects. A saved
  pending candidate succeeds on retry without another model call.
- A native test source that never says `OL` publishes OL as a contextual State
  and Goal participant in one model call, with no OL source binding.
- The actual v159 batch37 VK-rotation source contains an explicit `OL`
  mention at raw span 4351–4353. With the new locator it is `S4/P3`, local
  occurrence 3; the other five same-surface mentions remain distinct. This is
  a source-location probe, **not** a replay of batch37's complete decision or
  proof that its earlier Goal relation would be saved correctly.
- Ruff and `git diff --check` pass. MyPy reports three existing errors in
  `semantic_loop/state_change_review.py`; none are in the changed files.

## Remaining qualification

The batch28 stable-swap/Fluid and batch30 CLO-development omissions remain
failed semantic samples. Fewer mechanical repairs cannot establish complete
or faithful extraction. The new direct proposal has not been compared with the
frozen control under identical model, sources, budgets and deadline, and no
full-corpus prompt-size, paid-token, wall-time, Search/answer or production
claim is made. The original first responses from every quote repair have not
yet been replayed through a full source-to-answer evaluator; focused positive
and negative locator cases and the batch37 source probe are the offline proof.

The v159 full run remains paused at 37 batches/590 published records, with
batch37 repair receipts preserved. The user must explicitly resume live work
before a matched small gate or full-run continuation. A new frozen compatible
bundle and exact membership/prefix parity are required before any continuation.
