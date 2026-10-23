# Founder return journey — 2026-10-17

## Requirement → affected paths → repair

A founder must recognize whether a report is saving, saved or failed after leaving and returning.
Continued use found both factual answers and outcome observations retaining their text while losing
that state. A slow-response journey also exposed a reopened, editable form while its save remained
in flight. These are consequences of keeping mutation status in the mounted form while the text
lives in the authenticated session.

`GoalFeedback` now retains pending/error state and acknowledged inputs in the existing private
`GoalDraftProvider`. Home preparation and Goal detail share the factual answer receipt; the outcome
form preserves its receipt and explicit correction target. Identical acknowledged input does not
offer another Save. Edited input does; exact assessment identity remains part of the comparison.
Successful saves clear exit protection; later edits restore it. Read saved report remains available.
A report never marks a goal or an intervention complete.

Existing producer/consumer path: form → `useGoalFeedback` → production API client → clarification or
observation endpoint → receipt → authenticated draft owner → remounted Home/detail/outcome form.
No backend contract, source-processing, authority or worker change. Existing controls and exceptions
remain authoritative. The synthetic API has one explicit, one-shot save-failure audit control.

## Executed proof

Evidence: `artifacts/founder-return-journey-20261017-01/`.

- Normal TypeScript/Vite production build passes, including the new test source compilation.
- Actual mounted App/client on fictional5187: save an answer → close → reopen; no repeat-save CTA.
  Edit the answer → save → open Goal detail → read the exact newly attributed source. Earlier
  unknown status remains until a real assessment supersedes it.
- Outcome report → leave to Home → return retains acknowledgement. Select the original report,
  replace the mistaken text, save the explicit correction and open the corrected source.
- Three-second response mode: save → leave/reopen keeps both answer and observation inputs disabled
  and labelled Saving. One-shot503 → leave/reopen retains the failed-save notice and draft. Both
  retries complete with a readable saved report. The observation wait briefly timed out at the
  driver boundary; the next observation confirmed the visible successful receipt. No extra Save
  was clicked after that wait.
- Editing an acknowledged answer triggers the unsent-work sign-out dialog; cancelling retains it.
  Restoring the exact acknowledged text withdraws repeat-save and exit protection. At the end,
  signing out with only acknowledged reports proceeds without a false unsent warning.
- Ask attention → Acme → preparation → original source → return to answer works. The actual return
  label correctly names Acme. An initial interpretation of the earlier label was a walkthrough
  mistake, corrected without changing navigation.
- Mobile390px: document width390px, dialog within viewport width, answer font16px. Saved acknowledgement
  and Done remain available; the body scrolls to the answer. Viewport restored afterwards.

`FeedbackContinuity.test.tsx` adds repeatable tests through the production hooks/client and synthetic
API for acknowledged remount/edit, explicit observation correction, and pending/failure remount with
successful retry. These tests compile. Vitest assertions were **not executed** in this pass: repeated
startup stalls are recorded in the preceding repair, and no unrelated infrastructure work was added.
Browser checks above were executed independently; they are not claimed as Vitest passes.

## Lifecycle and limits

Removed mutation-local-only report acknowledgement and the orphaned pending/error presentation.
Modified the existing forms and synthetic controls; added scoped regression source, plan and proof.
No new persisted schema, compatibility layer, model call, backend/database write, worker activation,
budget change, paused-run continuation or real5176/5188 publication. Draft/receipt continuity remains
private to this authenticated app lifetime; reload/crash/cross-device persistence is not established.
Synthetic reports were reset after proof and the demo returned to Home.

This is UI/client workflow qualification against an explicitly fictional service, not a new proof of
real Alpen semantic coverage, production operation or scientifically measured founder relief.
Backend reassessment and durable handoff remain under their existing independent boundaries.

Current/journey and the reusable continuity lesson were updated. No new architectural decision or
explicit deferral arose; decisions/TODO were therefore left unchanged.
