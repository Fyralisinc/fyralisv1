# Founder return and interruption repair — 2026-10-18

## Requirement → paths → executed proof

A founder must be able to recover interrupted writing, understand which work a decision affects,
and reach a blocker explanation without reconstructing the interface. Global updates must retain
their scope when the founder filters the goal catalog. Saved contributions must remain acknowledged
when an unsaved edit is discarded.

| Requirement | Affected production paths | Executed proof |
| --- | --- | --- |
| Recover writing after its request disappears | Existing private `GoalDraftProvider`; `GoalFollowUp`, recommendation drafts in `GoalBrief`, clarification/outcome/correction/goal-editor drafts in `GoalFeedback`; new `DraftRecovery`; header and sign-out warning in `App` | Write a follow-up, apply the fictional later resolution, recover the exact text, cancel discard, copy, and paste into an unsubmitted Ask field. No stale submission control returns. Recovery also covers answers, observations, correction selections, new-goal writing and generic recommendation drafts. |
| Leave safely without losing the current contribution | Recovery copy acknowledgement and explicit discard; existing command and receipt entries preserved; `goalReplies` and native report forms | Native answer discard → replacement answer → save succeeds. Generic follow-up → exit warning → recover → copy → sign out succeeds. An additional saved-answer and saved-observation → edit → simulated503 → discard journey restores the saved text and acknowledgement without contradictory failure messages. |
| Global updates remain global | Independent unfiltered `useCompany` consumer in `App`; `GoalUpdates` goal labels, links, pagination and retry | Empty catalog search and Pinned each retain all three fictional update goals and Open goal links. Opening a goal and returning preserves the catalog search. Production rendering with missing goal metadata retains navigation by authorized goal ID and exposes paging. |
| Distinguish own and supporting decisions | Existing `goalDecisions` graph scope; labels in `GoalBrief` | Growth detail labels the Atlas choice as supporting work; Atlas labels it as this goal's decision. Production rendering excludes unrelated retention decisions. No new relationship inference. |
| Review reaches the explanation | Existing check summary control and native disclosure elements in `GoalBrief` | Keyboard activation opens the blocked check's explanation/source while unrelated checks stay collapsed. Remaining-work, verification and earlier-assessment controls also open their explanations; earlier wording remains. |

## Continued use found and repaired another interruption edge

The first recovery implementation deleted an unsaved text entry correctly but returned its form to
an empty initial value. Home then treated the earlier saved answer as unanswered. A failed edit also
left an error message beside the restored saved status. Native use reproduced both contradictions.

Discard now restores the saved form baseline from its existing private receipt. The Home reader
uses that receipt only when the draft entry is absent; an explicitly empty or different edit remains
distinct. Exact assessment, goal version, question and request matching still apply. Feedback for a
discarded failed edit is hidden when the exact saved report is restored; independent outcome
evaluation errors remain available. No company record is deleted or rewritten by draft discard.

## Evidence

Artifacts: [`artifacts/founder-return-repair-20261018-01`](../../artifacts/founder-return-repair-20261018-01/).

- `build.txt`: normal TypeScript and Vite production build passes.
- `check-repair.tsx` / `check-repair.json`: executed production draft-state, reply-receipt, update
  rendering and decision-relationship regression checks. Copy acknowledgement is exact-content
  specific; changed writing becomes unsaved again. New assessment/version, stale status and another
  request do not inherit an acknowledgement.
- `recovered-draft.txt/png`, `clipboard-paste.txt`: exact recovery after assessment resolution and
  native copy/paste. The pasted Ask field was not submitted.
- `updates-empty-search.txt`, `updates-pinned.txt/png`: global labels and links under constrained
  catalog views.
- `supporting-decision-and-blocker.txt`, `earlier-check-drilldown.txt`,
  `verification-check-drilldown.txt`: relationship wording and direct explanation access.
- `answer-discard-correct-save.txt`, `observation-recovery-save-correction.txt`,
  `saved-answer-discard-restoration.txt`, `saved-observation-discard-restoration.txt`: native save,
  navigation, correction and failed-edit/discard recovery.
- `mobile-draft-recovery.png`, `mobile-header.png`: at390×844 the dialog is366px wide, the recovery
  entry remains visible and the document has no horizontal overflow.

The scoped script can be bundled from `web/` using the installed esbuild (`platform: node`,
`format: esm`, `packages: external`, `jsx: automatic`, `.css: empty`) and executed with Node.
The temporary bundled `.return-proof.mjs` is removed after execution. No Vitest assertions were
claimed; the previously recorded startup stall was not re-investigated for this repair.

## Lifecycle and boundaries

Added one recovery component and style file; extended existing draft metadata and existing readers.
Removed the warning-only dead end, filtered-data dependency of global updates, ambiguous decision
label and extra disclosure click. Modified the existing forms to restore their saved baseline after
discard. No compatibility layer, duplicate persistence, feature flag, schema, migration, API,
backend worker or provider change. All previous receipts and unrelated dirty checkout work preserved.

Only fictional5187 was rebuilt and exercised. Its mutations were reset and viewport override removed.
Real5176/5188, Alpen records, allowances and paused runs were unchanged. Zero model calls.

## Remaining gaps

These checks prove the named frontend interactions against the authored fictional API. They do not
prove semantic model quality, new backend capability, real Alpen qualification or founder usability.
Writing and contribution receipts remain private to the authenticated app lifetime, not durable
across reloads/devices. Working source availability and inactive assessment maintenance remain real
capability limits. Shared blockers and durable handoff tracking retain their existing deferral.

Records updated: plan, this report, current position, dated journey, recovery decision and reusable
interruption lesson. TODO unchanged: no new work was explicitly deferred or resumed.
