# Goal header simplification — 2026-11-11

Requirement: make the outcome, situation and next action easier to read, without metadata clutter or
a choice between two overlapping supporting-detail entrances. Preserve all private writing and data.

Changed frontend paths: App's goal toolbar carries the existing scoped Conversations action as an
18px SVG within a44px named control beside Goal options. GoalBrief removes Proposed goal and the
blanket May be out of date line; the actual saved date is a hover/focus/tap tooltip on Where things
stand, dismissible with Escape. Specific pending/unavailable/post-decision state remains. The
existing assessment disclosure is now How we know, including the unchanged original Goal sources,
record/history/context. All source IDs and reader return paths remain. The original record also
remains reachable when an assessment read fails. Disclosure/private writing keys are unchanged.

No native/API/schema/prompt/provider/authority change. No database copy, model request, company
command, new allowance, commit, push or deployment is part of this change. Native qualification is
reused only after exact comparison against r15; current frontend evidence is separate.

Executed proof and final activation: see the task artifact directory. The baseline reproduces the
unwanted Proposed goal badge. Focused tests cover tooltip dismissal, icon-scoped history with no
inference, full assessment/original/history access and failed-read access. Consumer tests follow the
new single entrance rather than toggling two former disclosures. Existing history/recovery tests
retain their native-ID and custody assertions. Source IDs and exact original content checks remain.

An initial whole-file test command also ran unrelated legacy scenarios; it was stopped and replaced
by the exact affected bodies. Its partial failures/log remain, rather than claiming that an
incomplete broad run passed. This refinement makes no new broad suite, live-model, physical-phone,
WCAG or production reliability claim. Heavy company assessment latency remains the prior measured
limit, unchanged by this frontend edit. Work, Learning and source sync stay deferred.

Records: current position, dated journey and product/design guidance receive the final result.
No new backend architecture or postponement is introduced; existing decisions/TODO remain.

Final: frozen **r16** serves `http://127.0.0.1:5294/`. [activation](artifacts/goal-header-simplification-20261111/activation.json) records exact row counts,
SHA values and same DB/OID. Authorization, holds, allowance and usage are unchanged; no audit model
call or new company input. Original user tab81 is untouched; verified output tab89 remains.

- [Affected source/reading cases](artifacts/goal-header-simplification-20261111/affected-closure.log):
  36successful cases; two stale glyph-name expectations corrected without removing identity/claim
  assertions and [rerun successfully](artifacts/goal-header-simplification-20261111/source-final.log).
- [Header/failure controls and legacy history recovery](artifacts/goal-header-simplification-20261111/final-controls.log),
  [typecheck](artifacts/goal-header-simplification-20261111/typecheck-closure.log),
  [build](artifacts/goal-header-simplification-20261111/release.log),
  [consolidation](artifacts/goal-header-simplification-20261111/consolidation-final.log).
- [Exact native/schema equivalence](artifacts/founder-refinement-20261111/native-equivalence-r16.json),
  [source-bound qualification](artifacts/founder-refinement-20261111/qualification-goal-simplification.json),
  [packaged preflight](artifacts/founder-refinement-20261111/handoff-r16/native-preflight.json).
- [Actual desktop/phone interaction](artifacts/goal-header-simplification-20261111/browser.json):
  375px/320px document widths match their viewports,44px history target, working original-source
  Escape/focus return and saved/older conversation history, zero sampled warnings/errors.

Requirement → affected paths → proof → gaps: uncluttered Goal orientation and one proof entrance →
App toolbar, GoalBrief and GoalConversation presentation → named component/consumer, exact native,
packaged and rendered evidence → no new model/production/physical-device qualification; prior heavy
assessment latency remains. Current position, journey, decision, PRODUCT/DESIGN updated. No new
lesson or agreed postponement warrants a learnings/TODO edit.
