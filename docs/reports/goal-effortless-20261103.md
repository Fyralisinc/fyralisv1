# Expanded Goal: orientation and contextual depth — 2026-11-03

Persona: an overloaded founder moving between decisions, missing context and unfinished writing.
The Goal should establish its recorded position, show what is blocking completion, and expose the
actual next contribution before asking the founder to interpret another screen.

## Requirement → affected paths → executed proof

| Requirement | Affected paths | Executed proof |
| --- | --- | --- |
| Immediate orientation | `GoalBrief`, owning `goal-effortless.css` | Compact native position and check counts; first decision visible on desktop and 390×844 phone. No inferred completion percentage, priority or assignment. |
| Visual, interactive completion map | Native conditions → status-count buttons → existing check anchors | Native blocked-map click expands/highlights/focuses the actual check. Saved Alpen's four unconfirmed checks remain uncertainty, not zero-progress work. |
| Depth at the point of need | New `GoalExplainButton` → Goal/position/remaining/done/check/request/next contexts → `App` | Tooltip says Explain more; accessible name identifies its item. Native keyboard focus/Escape works. One explicit click sends one existing `quick_answer` Ask with exact quoted context and Goal identity. |
| Understand, read sources, follow up, return | Existing `useAsk`, `readingContext`, full Ask result, citations and native source reader | Native selected blocker → answer → original source → same item; phone explanation → same-request recovery → same-context follow-up succeeds. Result heading names the selected item. |
| Preserve requests and writing | Existing scoped GoalFollowUp and private Goal/global draft custody, native waiting IDs | Separate staffing request remains reachable. Its edited message and unsent Ask question survive explanation/source/Goal round trips. Existing Home exact-action arrival remains intact. |
| Preserve interrupted work | Existing pending Ask receipt, explicit explanation owner, native resume | Declared accepted-response loss: 503 → Back → fresh Explain unavailable → Return → explicit Retry GET200 for original receipt. No replacement POST. Late answer tests retain newer writing/focus. |
| Preserve current/earlier truth | Native Goal version, assessment, status and actual decision receipts | Post-decision explanation includes the visible saved choice and assessment qualification. Needed-context includes independent requests. Long Goal prose cannot displace the selected item/native references. |

The map navigates to native checks; it does not review or submit them. Personal input remains with
its real condition; independent decisions retain Goal-wide scope. Unknown, historical, closed and
after-decision state stays qualified. No request is linked through prose. Optional supporting work,
completed checks, source detail and preserved conversations remain available progressively.

Explain is read-only through the existing `quick_answer` contract, not auto intent dispatch. It does
not replace or send an unsent question, change assessment, accept Next, assign work or commit a
decision. Normal typed follow-ups retain the existing native message contract. A pending or
interrupted global receipt blocks another Explain until recovery; its tooltip explains why. On
success, temporary explanation ownership clears, while the answer retains its submitted context.

## Lifecycle and preservation

Added: small branded explanation control/request type, owning Goal CSS and 14 focused regressions.
Modified: `GoalBrief` composition/anchors/context and `App`'s explicit read-only Ask handoff,
loading/error/recovery/result focus and selected-item heading. Superseded: the passive expanded-Goal
track presentation, excessive vertical spacing and generic explanation-result title. Catalog progress
remains unchanged. There is still one sticky Ask composer and the existing full result surface.

Preserved: native requests and IDs, draft/reply/source/conversation custody, decision confirmation,
Home filters/arrival/return, current API and useAsk behavior, authority/admission, saved company data,
workers, budgets, human pauses, frozen hosts and unrelated dirty work. No backend, schema, migration,
dependency, configuration, provider policy, persistence, compatibility flag or database-copy change.
No branch consolidation, commit, deployment or new provider/company command was performed.

The [137-file baseline](artifacts/goal-effortless-20261103/baseline.json), before-images,
[turn-only diff](artifacts/goal-effortless-20261103/turn-diff.patch) and
[final hashes](artifacts/goal-effortless-20261103/changed-files.json) separate this work from the
already dirty checkout. All pre-existing test files are byte-preserved; the new coverage is separate.

## Corrections and verification

Initial two regressions failed before implementation. Independent source review then caught five
real gaps: pre-decision context replacing the visible saved choice; omitted waiting requests in a
section explanation; expanded recovered reading appearing above position; long Goal prose consuming
the quote budget; and an interrupted request being replaced. Each was corrected with focused proof.
Completed explanation metadata now clears, so it cannot suppress an unrelated saved-answer recovery.

Native review also corrected exact-action focus being captured by a new F icon, result focus being
blocked by preserved unsent text, a few pixels of phone action clipping behind the actual footer,
and default browser styling on the new error Retry. Full reading remains available; these fixes do
not truncate the displayed position or delete source context. Retry uses the product's forest action
treatment and Stop stays tertiary.

- [Final explanation gate](artifacts/goal-effortless-20261103/explanation-final.log): **14/14 pass**,
  including exact section/item requests, no unintended commands, private writing, follow-up context,
  duplicate-click guard, late reply, lost-response resume, long Goal, saved decision, recovered
  reading order and disabled native Ask admission.
- [Directly affected gate](artifacts/goal-effortless-20261103/affected.log): 32 actual files, 234
  cases; 233 passed and one existing continuity test exceeded its five-second limit. The subsequent
  focused 57-case run had 56 pass and one different existing reading test exceed that limit while
  runs overlapped. Both files then passed **11/11 serially**, without timeout/configuration changes.
  [Serial proof](artifacts/goal-effortless-20261103/serial-recovery.log). No fresh all-frontend-suite
  pass is claimed. Original failed receipts remain.
- [Final TypeScript + Vite build](artifacts/goal-effortless-20261103/build-final.log) passes. The
  existing >500KB bundle advisory remains; current JS is about 604KB before gzip.
- Native desktop: blocked-map reveal → exact item → keyboard Explain tooltip → Escape → preserve
  unsent Ask text → one read-only explanation → authorized source → return. Write the independent
  staffing-request message, close, explain completed work, return and reopen: exact draft retained.
  The text field is visible at y341.73–481.20 in the retained screenshot; nothing is copied or sent.
- Native phone 390×844: full first decision button y700.84–744.84, actual footer starts y757.02;
  document width390. Explain controls have 44×44 targets. Clicked-item result heading and Ask-result
  focus are verified after success and after native saved-request recovery.
  [Geometry](artifacts/goal-effortless-20261103/phone-overview-geometry.json).
- All four map routes are exercised natively: blocked, remaining, unconfirmed and met. Each reveals
  its actual native condition above the footer and opens no dialog or command.
  [Route/focus geometry](artifacts/goal-effortless-20261103/native-map-navigation.json).
- Desktop nominal selected axe violations0, console errors/warnings0, API5xx0; local LCP696ms,
  CLS0.0368, INP40ms. Phone Goal and recovered Ask scans also have axe0 and console0. Phone session
  LCP624ms, CLS0.00123, INP32ms. Recovery intentionally includes one declared503 and a successful
  same-receipt GET; it is not silently counted as a nominal green-network run.
  [Desktop](artifacts/goal-effortless-20261103/desktop-goal-measurements.json),
  [phone Goal](artifacts/goal-effortless-20261103/phone-goal-measurements.json),
  [declared recovery](artifacts/goal-effortless-20261103/phone-recovery-measurements.json).
- Current code against saved Alpen records through an owned GET-only proxy: company search → real
  roadmap Goal → four unconfirmed checks → exact native check → authorized source → return. No
  question/submission was issued. Selected axe/console/API failure counts0. Native first-read LCP
  **8384ms** remains an open latency limitation, not repaired by this frontend change.
  [Saved read evidence](artifacts/goal-effortless-20261103/saved-goal-measurements.json).
- Independent source/desktop/phone critique closed the concrete findings above. This is bounded
  critique and native interaction proof, not participant comprehension or exhaustive qualification.

Screens: [Final Goal overview](artifacts/goal-effortless-20261103/14-goal-final.jpg),
[check arrival](artifacts/goal-effortless-20261103/03-check-map-arrival.jpg),
[tooltip](artifacts/goal-effortless-20261103/04-explain-tooltip.jpg),
[preserved draft](artifacts/goal-effortless-20261103/07-request-draft-preserved.jpg),
[phone overview](artifacts/goal-effortless-20261103/08-goal-phone.jpg),
[phone explanation](artifacts/goal-effortless-20261103/09-phone-explanation.jpg),
[recovered answer](artifacts/goal-effortless-20261103/11-phone-recovered-explanation.jpg).

## Remaining boundaries and records

Strict exhaustive UX Audit is **Incomplete**: the complete stress/scenario matrix, physical device
keyboard, participant comprehension, fresh model explanation quality and production operation were
not qualified. Synthetic answers are authored interaction fixtures. Saved reads do not establish
generation quality; the real initial-read latency remains open. No paid/provider calls, paused-run
resumption or company mutations were used to manufacture proof.

Plan, DESIGN, current position, dated journey, decision and reusable learning record this change.
TODO needs no new entry: no implementation work was explicitly deferred. Owned temporary audit and
read-proxy hosts, tabs and generated bundles are retired after preserving compact receipts. The
regular 5187 synthetic review preview is refreshed; original user tabs, prior work and frozen
saved-data hosts remain untouched. No temporary runtime contract remains to clean up.
