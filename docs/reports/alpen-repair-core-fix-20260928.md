# Alpen repair core changes, with the run paused

The user paused frozen v149 during unpublished batch 17. Its 16 accepted
batches/284 routes and every failed receipt remain intact. This report covers
the local repository candidate; it does not claim a new full Alpen result.

## Causes and changes

1. **Goal catalog as a hard gate.** V143/9, v147/15 and v149/16 incurred
   rejections because the model had not read complete owner Goal catalogs.
   Catalog completeness did not check whether a new pursuit duplicated an old
   one. Remove that prerequisite from Goal ADD admission and remove the native
   host's automatic full-owner lookup before repair. The model still sees
   available Goals and can call `lookup_goals`; issued owner, Evidence,
   grounding, access, active version and transactional publication remain
   checked. We intentionally did not replace this with an exact-text Goal
   veto, which could reject distinct supported work.
2. **Amendment tool shape.** V149/16 sent a dotted path and then a top-level
   path/value even though the canonical tool accepts `amendment.replacements`
   with path components in an array. Expose that actual nested structure in
   the MCP input schema, while keeping canonical revalidation. This makes
   those malformed shapes fail at tool input instead of inviting a guess.
3. **Transcript speaker quote.** The v149 batch-15 first response used two
   substantial contiguous Fireflies passages with exact speakers but omitted
   preceding words. The locator now accepts a unique raw speaker turn, maps
   the quote to raw offsets and retains raw support. Wrong speaker, changed
   text, short quote, multiple matches and explicit occurrence behavior keep
   their existing rejection rules. This does not relax Jira or Markdown link
   anchoring.

Prompt v142 replaces v141 in the current native producer, with wire v56
unchanged. No schema, migration, feature flag, budget, model setting, historical
frozen file or database was changed. Current Goal store, lookup, provider,
runtime, application and test consumers were scanned for the retired
`goal_catalog_incomplete` path; no active use remains. Historical tests and
receipts remain evidence. A future continuation requires a new compatible
freeze and the user's explicit instruction to resume.

## Proof and limits

Focused Goal, provider, speaker-anchor and native tool tests pass. The actual
MCP amendment input schema accepts path arrays and rejects dotted/top-level
paths. The saved batch-15 first-response quotes resolve provider-free to
unique raw turns. Ruff and the public contract snapshot pass. These prove
local mechanical behavior; they do not establish fewer paid calls in a live
full batch, no Goal duplication or complete semantic coverage.

An isolated GPT-6 Sol/high compact output screen used v149 batch-16 sources
and saved Goal context, with no database writes. One 106.1-second call used
22,759 input tokens, 3,581 output and 2,546 reasoning output. It proposed
both the Bitcoin fee-control and ASM Goals, but omitted the redirect Goal.
The original full v149 workflow had saved fee control in State without a Goal.
The compact screen did not use the full v149 prompt, identity/Search or native
tool flow, so it identifies a context-sensitive selection problem, not a
proven latency remedy or complete Goal fix. Another warning in the prompt
would not be qualified by this comparison.

## Lifecycle

- Added: an explicit amendment input schema, a narrow speaker-turn locator,
  focused regressions and this report.
- Modified: Goal ADD admission, native repair guidance, active prompt version,
  provider tool registration and focused tests.
- Retired now: hard complete-owner-catalog rejection and native automatic
  pre-repair owner-catalog sweep. An attempted exact-text duplicate veto was
  removed before closeout because it would recreate restrictive validation.
- Preserved: Goal lookups and histories, canonical admission/publication,
  source offsets, frozen v149 and earlier databases, failure bundles, receipts
  and known/unknown token accounting.
- Still open: source-first live proof of Goal coverage and duplicate rate,
  repair-rate/token/latency effects, downstream Search/answer usefulness and
  exact full 26,351-record membership. The v149 worker and heartbeat remain
  paused under the user's instruction.
