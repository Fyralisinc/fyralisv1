# Continued founder product use — 2026-10-29

## Judgment

The next source of friction is interruption. Successful execution is easier to follow after the
six-priority changes, but a founder can still lose unfinished wording, type into an invisible
composer, or select a result without seeing it. A repeated local job also exposed a controlled
demo limitation that the progress UI did not make obvious.

This is a further actual-app audit, not an implementation. No runtime, frontend, migration,
configuration, permission, model allowance or integration was changed. The previous six-priority
proof remains bounded to its recorded cases; this report adds different interruption and repeat-use
cases. Findings below are not claims that every product interaction was tested.

## Method and preservation

One new finite `company` scene ran on 5240–5242 with its own small synthetic database. It started
with six Goals, two Decisions, three completed local jobs, one waiting release and twenty files.
All product actions used the actual app, ordinary sessions and native services. An independent
read-only source review nominated scenarios; browser observations determined the findings.

The native provider supplied authored semantics. It made zero physical model calls and zero
external attempts. The final source guard matched all 621 recorded candidate files, including
runtime, frontend sources/build, migrations and named fixture support. Existing dirty work was
preserved. No real employee message, company integration, release approval or live-model
generalization was attempted.

Compact screenshots, accessibility snapshots, native summaries and the downloaded original result
are in [the evidence bundle](artifacts/continued-founder-product-use-20261029-01/). Original native
success/failure journals remain at `/tmp/fyralis-continued-product-use-20261029-01`.

## 1. Preserve unfinished writing across the actual boundaries

**Requirement:** Checking another job or asking a follow-up must not silently discard the
founder's explanation. Writing must remain private, associated with its original subject, and
must never be submitted automatically or reused against a different revision without review.

**Observed:** I entered a substantial reply in waiting F-77, opened the completed onboarding
job, then returned. The reply was empty; there was no Unsent writing entry. Separately, an
onboarding clarification survived Home → Return to answer, but vanished after asking
“What is blocking F-77?” and expanding the earlier teaching answer.

**Affected paths:** `WorkReceipt.tsx` keeps `message` in component state; `WorkHub.tsx` keys that
receipt by selected Work ID. `WorkflowReview.tsx` keeps its answer/correction state locally;
`App.tsx` and `ConversationReceipt.tsx` render earlier answers through different component
instances. The existing `GoalDrafts.tsx`/`DraftRecovery.tsx` already preserve private Goal and Ask
writing and clear it at the authenticated lifetime boundary.

**Smallest direction:** Extend the existing private draft mechanism to Work and workflow
authoring, keyed by native identity and the relevant revision. Preserve the whole unsent form,
not just the text field. Keep current authority checks and explicit submission. Do not introduce
company text in localStorage or another workflow store.

**Proof and acceptance:** `W01` → `W02` proves Work draft loss; `T01` → `T02` is the positive
Home-navigation control; `T03` proves loss across an intervening answer. `D01` → `G01` proves
existing Goal draft resume/save. A repair must cover sibling jobs, earlier answers, stale revisions,
successful submission clearing and actor changes, including an actual corrected native action.

## 2. Make keyboard focus agree with the visible dialog

**Requirement:** Keyboard input must go to the visible interaction surface. A shortcut must
either visibly switch context or leave the current dialog in control.

**Observed:** With Add goal open, Cmd+K opened Ask behind it and focused the hidden Ask textarea.
Typing a harmless marker placed it in Ask while the goal editor remained visibly on top. The
same happened from Original source. Escape first closed the invisible Ask. The explicit
“Ask about this source” button correctly closed the source, opened Ask visibly and retained the
source context.

**Affected paths:** `App.tsx` global shortcut/openDefaultAsk, goal/source/Ask overlay state,
`useDialogFocus.ts`, and the stacking rules in `app.css`, `goal-home.css` and
`product-feedback.css`. Add goal also initially focused its close button despite its textarea's
autoFocus attribute.

**Smallest direction:** Reuse the working explicit handoff and make shortcut routing aware of
the active dialog. One visible layer should own focus and Escape. Preserve unsent editor text
when switching; use a deliberate initial field instead of relying on competing focus effects.

**Proof and acceptance:** `K01`/`K02` record the visible editor and hidden typing; `K03` reproduces
the source variant; `K04` records the successful explicit handoff. Recheck source, editor,
decision and draft dialogs with Cmd/Ctrl+K, typing, Tab/Shift+Tab, Escape and focus return.

## 3. Detect repeated failure and define the second-case output policy

**Requirement:** Repeating a useful task must handle existing output names deliberately, and
the founder must see when the system is making no progress.

**Observed:** After re-entering the lost clarification and choosing the exact DOCX revision, one
submission produced the revised five-part review (`T04`). I explicitly ran it. Its fixed
`onboarding-handoff.*` names already existed from the initial scene. After two successful source
reads, `document.render` was rejected thirty times with “Read the current artifact head and
correct expected_revision.” The UI continued to say running; the repeated errors were inside
Activity. The native tool allowance stopped dispatch at 32 results. An initial Stop raced a
version update and gave explicit retry feedback; a second Stop succeeded at the stable current
version. The job ended cancelled, not completed.

**Qualification boundary:** The fixed names and failure to adapt belong to the authored
`onboarding_proposal` and `GenericWorkModel` in `tests/support/workflow_teaching_scenarios.py`.
This does not prove a live model would repeat the mistake. The production artifact revision
guard correctly prevented overwrite, and native budgeting bounded execution. The UI's hidden
repeated feedback and lack of an early no-progress handoff are genuine observable product
behavior. Rejection/budget containment does not qualify successful second-case operation.

**Affected paths:** fixture proposal argument constraints and model decisions; existing
`document.render`/artifact head/revision contract; Work runner feedback and operation budget;
`WorkReceipt.tsx` current state, action feedback and collapsed operation history.

**Smallest direction:** Specify whether a new case creates separately named outputs or explicitly
revises current outputs. Correct the demo through that same native contract. Surface repeated
unchanged rejection as an actionable blocker before spending the remaining budget. Do not weaken
revision checks, overwrite automatically, raise allowances or treat a generic retry loop as recovery.

**Proof and acceptance:** `R01`/`R02` and `repeat-conflict-receipt.json` retain every rejection and
the final cancellation. `R03` plus `original-result-oracle.json` proves the original Markdown
download still exactly matches its native revision-1 SHA-256. A future fix must actually finish a
second case, verify its own outputs, preserve originals, and retain stale-version/denial controls.
Successful second-case completion was not achieved in this pass.

## 4. Bring selected work into view and make navigation explicit

**Requirement:** A navigation action should visibly show the requested destination, even when
the underlying section was already selected.

**Observed:** At 390×844, switching from waiting F-77 to completed onboarding left the new result
above the viewport. Its bounding box was y=-330.61 to 77.40; the fixed header ended at 101. All
downloads/checks were above or behind the header while focus remained on the selected list item.
Separately, Home did nothing from an Ask answer opened within Home. “Back from Ask result” worked.

**Affected paths:** `WorkHub.tsx` user selection and result-before-list layout; `App.tsx`
foreground answer state and section-change effect; `state/ui.ts` section navigation. Polling
should preserve reading position, but an explicit user selection needs a deliberate destination.

**Smallest direction:** On user selection, reveal/focus the selected result or current need with
the fixed-header offset. Avoid scrolling on background refreshes. Make top-level navigation
select the foreground view explicitly rather than depending solely on a changed section value.

**Proof and acceptance:** `W03` screenshot and `visual-observations.json`; `N01` plus subsequent
successful Back. Test a long waiting job → short completed job → return on phone/desktop,
keyboard selection, same-section navigation and background updates without scroll jumps.

## 5. Keep goal names recognizable when assessments become unavailable

**Requirement:** New evidence can invalidate progress claims without making familiar goals look
like different items.

**Observed:** The same supplier Goal changed from “Review overdue supplier exceptions” to
“Overdue supplier order exceptions are reconciled using accepted quantities and reviewed.” The
release, onboarding and operating-review labels similarly became long declaration excerpts.
Current assessment unavailability was truthfully stated, but familiar short names disappeared.

**Affected paths:** `goalPresentation.ts:goalTitle`, current Gap projections and their card,
Home, detail and context-label consumers. Short names currently come from a current assessment
brief; losing that brief changes the naming source.

**Smallest direction:** Establish a stable, authorized display label for the Goal/version,
separate from claims about its current assessment. Do not silently reuse a denied or stale
assessment as current knowledge. This needs an explicit naming contract before implementation.

**Proof and acceptance:** Early company AX in `K01` versus `G04` shows the same seeded Goal
records with different display labels; native IDs stay unchanged. A repair must preserve identity
through new evidence, assessment unavailability and explicit refresh while keeping revised Goals
and source-authority changes distinct.

## Successful controls and lower-priority observations

- A private new Goal draft resumed and saved through the native declaration path; the Goal was
  honestly unassessed. Search, pin, reload and the pinned view retained it (`G01`, `G05`).
- Browser Back restored the previous Friday search and matching Goal after the debounced query
  settled (`N03`). The intermediate `N02` snapshot was not a persistent history mismatch.
- Empty search → Show all goals recovered the catalog (`G02`–`G04`). During transition it briefly
  said no Goals were visible; the pinned empty-state helper suggested pinning despite an existing
  pinned item. These are secondary loading/copy findings, not permanent data loss.
- Source inspection and the explicit source-to-Ask action retained the original citation context.
- Stop preserved the original completed job. The new failed job did not replace that identity.

Two source-only candidates remain unqualified: owner selection in a multi-owner Goal draft, and
unsent Requests forms across navigation. This scene has one eligible Goal owner and does not
expose a configured Requests flow. They are not counted as reproduced findings.

## Closeout and lifecycle

No implementation is shipped by this audit. Added: this report and compact evidence. Updated:
current-position/journey records and the reusable interruption-testing lesson. No new architectural
decision or explicit postponement agreement was made, so decisions/TODO are unchanged. No runtime
tests were added or run for documentation-only changes; actual app observations, native receipts,
download hash comparison, candidate-source comparison and scoped text/whitespace review are the
executed proof.

The finite owner stopped with exit 0. It retired database `fyralis_teaching_app_276fd5386f37`,
OID 597195759, after exact-OID/zero-client checks, and retired its one local checkout. An independent
catalog/client check confirms absence; the control token is gone and the audit tab is closed.
The observed free-space value was 21,885,505,536 bytes, not a claimed reclaim delta. Original
receipts and the compact bundle remain. No human-owned database, paused run or allowance changed.

Remaining gaps are the unimplemented findings above, successful second-case output recovery, and
live-model/company operation. The audit establishes concrete reproductions and successful controls;
it does not establish production reliability or a complete accessibility certification.
