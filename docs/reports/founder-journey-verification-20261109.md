# Founder journey test and accessibility closure — 2026-11-09

The remaining frontend failures and timeouts are resolved. The final complete run passes **86 files /
578 tests**, TypeScript and production build pass, and the bounded live accessibility pass covers
Home, company goals, expanded Goal, source reading, Ask/follow-up/return, Work and Delivery requests.
Existing company data, requests, draft custody, receipts and original previews were preserved.

This closes the resumed frontend gate from the [22-finding repair](founder-journey-repair-20261109.md).
It does not replace that report's native proof or certify physical assistive technology, live-model
quality or production operation. [Plan and acceptance boundary](../plans/founder-journey-verification-20261109.md).

## Requirement → affected paths → executed proof

| Requirement | Small affected boundary | Successful flow and controls |
| --- | --- | --- |
| Current journey tests retain their intent | Existing App/Goal/Home/Ask tests and fixtures | Assessment/source reading, actual check selection, decision cancel/correction/save/return, same-person writing and different-person isolation all pass in the final suite. |
| A source follows current access | `SourceContextBoundary.test.tsx` through current `useProductEvents`, client fetch and `useEvidence` | Authorized source → invalidate frame → 404 with cached content suppressed → explicit access restoration → next poll/frame → original source. Exactly three source reads/two event reads; closing/reopening still cancels and refreshes the read. |
| A primary action is concise and identifiable | Home card/catalog control, Goal check/count controls, Ask launcher/return/Goal action | Visible words agree with accessible names. Reasons, underlying blocked state and retained Draft are descriptions, not an inflated action name. Full-row pointer targets and independent Preview both work. |
| Keyboard close returns to visibly usable Ask | `App.tsx`, `ask-dock.css`, `AskDock.test.tsx` | Enter on Close folds immediately, restores focus and retains exact writing. A reproduced clipped outline is repaired with a 2px inset focus ring. Actual phone image and geometry verify it. |
| Reading, action and return preserve context | Existing dialog/source/Ask/Work/Request wiring | Native source and optional follow-up trap Tab/Shift+Tab and Escape to their exact openers; fictional Work/Delivery successful submissions announce saved results; Ask returns with the same conversation and unsent follow-up. |

No native API/typed response, runtime event transport, schema, migration, permission, budget,
pause, durable draft key or persistence contract changed in this slice. Names and descriptions
are the presentation change; existing request/check/action identities still determine navigation
and dispatch. New focused accessibility assertions supplement existing lifecycle assertions.

## Failures reproduced and repaired

The eleven originally reported cases were rerun with the old five-second deadline before editing:
six passed, three had obsolete UI expectations and two exceeded the whole-journey deadline.
[Initial red output](artifacts/founder-journey-verification-20261109/remaining-before.json) and
[timing diagnostic](artifacts/founder-journey-verification-20261109/deadline-diagnostic.json) remain.
The two slow cases finished normally in approximately 5.9/6.5 seconds. The test policy now gives
whole-App journeys a finite 15-second deadline and defaults to one worker to avoid contention;
individual find/wait assertion deadlines remain short. The final full run explicitly uses two
workers and its longest single test is 9.3 seconds. No test was skipped to obtain a pass.

An intermediate complete sweep found eleven additional failing assertions. Those exposed stale
selectors/fixtures and an obsolete EventSource test double, rather than requiring another product
architecture. The replacements preserve these substantive assertions:

- One `Assessment & sources` disclosure and exact original source replace removed disclosure names.
- Empty Home offers Browse recovery after decisions disappear; a vanished filter is no longer expected.
- Goal completion-map queries use actual visible request/reply names and separately assert **Blocked**.
  A saved reply still does not prove the condition complete.
- Selected source context compares the actual trimmed selection, preserving the full selected passage.
- Same-person refresh/different-person isolation fixtures change the canonical principal/actor/session
  context together. Writing must survive the former and be cleared for the latter.
- Pending company search retains its query and current searching message; unavailable assessment offers
  the actionable copy-only setup handoff.
- Request return names the visible Delivery requests destination and still preserves the draft/one-send
  behavior. Independent `AnswerGoalLinks` keeps its own contextual name; an overly broad test rename was
  corrected rather than changing that separate producer.
- Source revocation/restoration now exercises the actual fetch event consumer. Fake time advances only
  its declared 15-second poll, replacing a disconnected EventSource emitter and wall-clock wait.

Failed/intermediate logs remain historical evidence, including a stopped diagnostic whose Vite
transforms became stale during edits. Only the final frozen run is the complete green qualification.
[Failure sweep](artifacts/founder-journey-verification-20261109/full-final.json),
[final run](artifacts/founder-journey-verification-20261109/full-closure.log),
[TypeScript](artifacts/founder-journey-verification-20261109/typecheck-closure.log),
[build](artifacts/founder-journey-verification-20261109/build-closure.log).
The build retains its existing Zod annotation and large-chunk warnings; this is not a zero-warning
build or a new performance qualification.

## Actual accessibility journey

[The interaction manifest](artifacts/founder-journey-verification-20261109/browser/manifest.json)
contains 45 before/intermediate/after scenes with AX, DOM, viewport screenshots and observation
receipts. All image dimensions are checked against their actual DOM viewport. Earlier failures
are preserved, including F14's Ask-to-Goal label mismatch, superseded by F19's clean exact action.
N07 proves keyboard return only: its last axe payload belongs to the preceding dialog; N08 is the
fresh post-return scan. It is excluded from the score.

The final v6 browser inputs match all 241 captured input hashes; the final test freeze matches all
180 captured frontend/config/asset/test inputs. Sixteen fresh v6 scenes have **zero axe violations**,
including zero Critical/Serious violations, zero captured console warnings/errors, no horizontal
overflow and no reported offscreen controls. This is a scene-level result, not blanket conformance.
[Rerunnable source/evidence check](artifacts/founder-journey-verification-20261109/scripts/check-evidence.py)
and [receipt](artifacts/founder-journey-verification-20261109/evidence-check.json).

- **Home and catalog:** desktop 1440×900 and phone 390×844 populated fiction; native saved-data
  catalog/Home at 320×844. Home names one exact Goal action and associates its supporting context.
  Catalog title hit testing opens the correct Goal; Preview expands without navigating. The native
  viewer honestly says personal priorities are unavailable and offers company-goal recovery.
- **Expanded Goal and decision:** selected condition, input requested/reply saved versus factual
  state, explicit decision cancel/correct/confirm, saved receipt and subsequent reading are preserved.
  Counts/checks have matching visible names and pressed state. The native saved Goal opens at desktop,
  normal 1280×720 and 320px reflow, without inventing a request for the viewer.
- **Source/follow-up:** an actual saved STR-4262 passage can be searched, cleared and read with its long
  source URL at 320px without horizontal overflow. Escape restores Source 4. Optional private follow-up
  opens its named textbox, wraps Tab/Shift+Tab and Escape restores that exact check's button; nothing sent.
- **Ask:** keyboard shortcut, retained draft, keyboard close and visible return focus, answer/follow-up,
  source/Goal routing and Work/Delivery detours are exercised. Final return retains the exact unsent
  “Keep my next question while I check work.” and the same answer, with a correctly named destination.
- **Work/Delivery:** isolated fictional reply and information submissions reach accepted results and
  saved status announcements. After a removed submitter, the next native Tab reaches the appropriate
  confirmed result or revision control. Final v6 reads/inputs are rescanned; no real command is issued.

Independent review found the Ask focus-outline clipping risk. The primary reproduced the computed
positive offset inside an overflow-hidden ancestor, applied the small inset repair and captured F18;
the reviewer visually confirmed the visible ring. [Independent review and resolution](artifacts/founder-journey-verification-20261109/independent-review.md).

### Incomplete automated checks were reviewed, not suppressed

Axe reports uncertain contrast for some overlapping/sticky content and uncertain label inclusion
for symbolic × close/dismiss buttons. These remain in raw outputs. The final native source,
Goal and follow-up, and current Home/catalog/Work/Delivery/Ask have separate computed solid-background
contrast receipts: **626 text/placeholder samples across nine scenes**, none below its applicable
threshold; minimum observed ratio 4.61:1. Actual screenshots support legible unobscured text.
This does not claim every font/glyph/scroll position was exhaustively measured.

The × controls have explicit purpose-specific Close/Dismiss names and demonstrated keyboard
activation/return. Their symbol is the conventional icon, not missing literal instructional text.
Decorative arrows/stars are hidden from assistive names and do not carry task information. Current
F21's remaining uncertain contrast node is that decorative star. N06's header/status contrast is
separately sampled at or above threshold. No axe rule was disabled. Historical partially obscured
nodes are not retroactively relabeled as automated passes.

As a physical object, the journey now has distinguishable controls that open where expected,
return to a visible focus target and keep private work through detours. That supports a calmer,
more dependable interaction; it does not establish the founder's subjective comprehension or delight.

## Preservation, lifecycle and limits

All 171 files in the starting frontend inventory remain present: 139 unchanged and 32 deliberately
modified; the complete changed-file list is in the evidence receipt. The larger dirty checkout was
not reset, stashed, restored, staged or published. Company reads used the separate frozen native
service through a GET/HEAD-only proxy: **all recorded native reads are GET/200, zero forwarded commands**.
The closure HTTP snapshot is frozen separately from the still-running preview's polling log. Fictional
effects are in isolated preview memory. No actual company write, provider/model call, OAuth,
database copy/migration, allowance/pause change or deployment was performed.

Removed now: obsolete test names, disconnected EventSource test wiring, duplicated context inside
primary action names and clipped Ask focus behavior. Preserved: all existing capabilities, source
truth, receipt/request identities, prior failed proof and user previews. No compatibility flag,
alternate event transport or replacement persistence layer was added. Runtime v1–v5 evidence is
retained; only current v6 is served at 5200. Temporary test tabs were closed; original tabs and the
new read-only review remain, and temporary viewport overrides were reset. Test build output is
isolated in this artifact directory, preserving existing `web/dist`.

Current/journey records and the reusable accessibility/testing lesson are updated. No architecture
decision or explicitly agreed deferral arose, so decisions/TODO records need no empty changes.
Physical screen-reader/speech-control operation, physical phone touch/soft keyboard, actual browser
zoom/OS text-size settings, full WCAG certification, real company writes, autonomous model behavior
and production remain unverified. The original exhaustive audit's global certification is not
promoted to Pass by this bounded closure.
