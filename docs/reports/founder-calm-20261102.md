# Home, Ask and Goal: focused simplification — 2026-11-02

The requested follow-up is implemented. Keep the founder's recorded request and its reason prominent,
make supporting context available on demand, and preserve their writing, focus and deliberate navigation.
Respect comes from accurate context and control; no claim of personal understanding or urgency was invented.

This is an affected-slice follow-up to the [earlier verification](premium-founder-ui-verification-20261102.md).
Formal UX Audit verdict for a **new exhaustive audit: Incomplete**: the full route/control/scenario battery
was deliberately not repeated. The five concrete findings below are closed with scoped checks and native
interaction proof. This does not invalidate or enlarge the earlier bounded qualification.

## Requirement → affected paths → executed proof

| Requirement | Owning paths and active consumers | Executed proof |
| --- | --- | --- |
| Home should make the personal request and why it needs this person easy to find. | `PersonalGoalHome` → `HomeGoalCard`; existing agenda, reply and relationship selectors preserved. One native disclosure holds progress and related goals; title remains the Goal navigation button. | `HomeRelationships`, Home queue/attention/refinement tests. Native open disclosure → related Goal; title → Atlas; request → decision review. Progress is visible when opened at 375px. |
| Goal should explain the person's part without repeating its scope and totals. | `GoalBrief` direct/supporting decision rendering, position and completion sections; `goal-brief.css`. | Direct decision and supporting-work callback tests; one check total in the completion section, with unconfirmed count retained. Native blocker shortcut, Goal review and source/answer return. |
| Ask should be a quiet writing surface with clear scope and stable controls. | `App.renderAskComposer` modal and inline forms; shared Ask styles. Existing context construction, limits, IME/keyboard guards, cancellation, errors and disabled-operation controls preserved. | App, Digestible, Ask reading/context/clarity/recovery and founder-empathy tests. Native Goal/company scope, multiline input, Escape/reopen, source return, pending disabled Send and intact next thought. |
| Completing an inline reply must preserve visible writing and focus. | `App` Ask success callback; changed-text deferral now applies to the modal. Explicit navigation, scope/context changes and opening a modal still defer the reply. | A new regression first fails because Ask's main becomes `workspace-hidden`, then passes with visible input, exact text, focus and exactly two submissions. Native 3-second reply proves the same successful interaction on a phone. Existing modal-writing and navigate-away deferral tests still pass. |
| Inline Ask must fit its answer column at tablet widths. | `.ask-inline` gets `max-width: 100%`; no layout system replacement. | Before: at 768px the form is 718px inside a 645.125px column and extends to x779.4375. After: width645.125, right706.5625, exactly within its parent. Phone and wide geometry checks pass. |

## Findings and reproduction

Persona: an overloaded founder reading saved requests, not an operator monitoring internal machinery.
Surfaces: Home, Atlas Goal and Ask at 1280px; narrow375px, tablet768px and wide1440px verification.
Evidence paths below are relative to [the preserved artifact directory](artifacts/founder-calm-20261102/).

1. **M1 · Interaction · Home supporting context competes with the personal request.** Open Home and read
   several cards. Previously each repeated progress, a support count and a separate “View goal” line.
   Move progress/relations into one labelled disclosure and retain request/reason/action. Before:
   `03-home-before.jpg`; after: `04-home-after.jpg`, `50-wide-home-loaded.jpg`. The old phone-only
   progress-hiding rule initially also hid the newly disclosed progress. Remove that superseded rule;
   `59-phone-progress-open-final.txt` and `67-final-phone-open-progress.json` prove actual visibility.
   Location: `HomeGoalCard.tsx`, `PersonalGoalHome.tsx`, `personal-goals.css`, `digestible.css`.
2. **L1 · Visual · Goal repeats already established context.** Open Atlas; compare the position and
   completion sections. Remove the duplicate check total and direct “Decision for this goal” label;
   retain the distinct “Decision on supporting work” label and all required input. Before:
   `02-goal-before.jpg`; after: `06-goal-after.jpg`, `44-wide-goal.txt`.
   Location: `GoalBrief.tsx` and its stylesheet. `GoalBrief.test.tsx` proves retained callbacks and totals.
3. **L2 · Visual/Feedback · Ask repeats scope and instructions around writing.** Open Ask from Atlas.
   Previously the Goal name appeared in both scope and placeholder, intent appeared again in helper
   copy, a standalone sparkle displaced alignment, and Send changed its label while pending. Keep
   explicit scope once, a short intent placeholder and only the keyboard hint; retain separate progress
   feedback and keep Send disabled while pending. Before: `01-ask-before.jpg`; after:
   `08-ask-after.jpg`, `29-phone-ask-final.jpg`. Location: `App.tsx`, `app.css`, `digestible.css`.
4. **M2 · Interaction · A completed inline reply hides the next thought.** Ask once, enable synthetic
   “Slow reads”, submit a follow-up, and type a next thought before it finishes. The success callback
   treated that writing as a reason to hide the entire Ask result and reveal the Goal. Stored text survived,
   but the writing surface vanished. Before: `19-pending-next-draft.txt` → `20-next-draft-preserved.txt`,
   `inline-interruption-before.log`. After: `33-phone-pending-next-thought.txt` →
   `34-phone-next-thought-after-reply.txt`; native DOM projection confirms the input remains focused.
   Location: `App.tsx` success callback. Smallest patch: apply changed-text deferral only to the modal.
5. **M3 · Visual · Tablet inline composer is clipped.** Open an Ask answer at768px. The generic modal
   width overrides the inline width, even though document-level overflow remains zero. Bound the inline
   form to its containing column. Before: `36-tablet-answer.jpg`, `37-tablet-answer-layout.json`;
   after: `38-tablet-answer-fixed.jpg`, `65-final-tablet-geometry.json`, phone
   `41-phone-geometry-fixed.json`, wide `43-wide-geometry.json`. Location: `digestible.css`.

Fresh independent findings critique: **Drafted5 · Kept5 · Generic0 · Duplicate0**. No unresolved finding
from this focused pass. Reduced cognitive load is a design rationale, not a measured human outcome.

## Executed checks and limits

- Failing baseline: five assertions fail across the four directly affected test files. After the first
  patch, those51 checks pass. Another67 checks across13 dependent Home/Goal/Ask files pass.
- The subsequently observed inline interruption gets its own failing regression. Its successful flow
  and the related draft/deferral/source/recovery paths pass25 checks across four files. These overlap the
  earlier runs; they are not an extra25 independent guarantees. No test was skipped to obtain a pass.
- Final `npm run build` passes TypeScript and Vite; scoped Prettier check passes. The existing advisory
  about the589kB JavaScript chunk remains; no dependency or bundling policy changed.
- Native captures, console reads, JSON measurements and retained layout-gate source are in
  `artifacts/founder-calm-20261102/`; `verification-summary.json` indexes measurements. Final selected
  axe4.14.0 samples have zero violations; console warnings/errors and API4xx/5xx are zero. The final
  representative host records LCP548ms, CLS0.000925 and interaction percentile56ms. These are local,
  authored-data observations, not real answering latency or field performance.
- The geometry gate checks the inline form against its parent, not only document overflow. An early
  extension falsely included hidden background Home content; preserve `64-final-tablet-geometry.json`,
  correct the gate to inspect visible open disclosures, and retain passing final65/67 receipts.
- Provider-free fixtures and authored answers prove bounded mechanics. No live model quality,
  company authorization, real founder comprehension, screen-reader use or production operation is
  certified. The earlier broader proof remains linked above; unrelated suites were not repeated.

## Lifecycle and preservation

Modified12 existing source/test/style files against the111-file preserved pre-pass baseline. Retire the
old progress-summary CSS, old support-disclosure selectors, old title-small styles, sparkle-only selector
and obsolete mobile progress suppression. No temporary runtime compatibility path remains.

Preserve all personal requests, reasons, independent requests/checks, supported Goal links, inferred-goal
caveats, saved priority, freshness/version qualifications, sources, drafts, explicit commitment controls
and prior dirty work. Baseline hashes, before/after diff and failed proof remain. Backend/API/schema/
migrations/configuration/dependencies/model budgets/authority/human pauses have no change.

Refresh ordinary synthetic preview5187 with final source; preserve the user's existing tab and leave a
new review tab. Stop the separately instrumented5188 host and retire only its reproducible browser-build
output after saving hashes. Retain audit source, screenshots, logs and JSON receipts. No deployment or
database copy. Update current position, journey, this design decision and the reusable lesson; no agreed
deferral changed, so `todo.md` needs no edit.

The founder can now start with the request and its reason, open detail when useful, and keep their next
thought in view as a reply arrives. Whether that feels effortless and respectful to real founders remains
a human evaluation; the interaction and preservation requirements above have direct local proof.
