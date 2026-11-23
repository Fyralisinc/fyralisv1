# Fresh saved-company founder acceptance — 2026-11-03

Persona: overloaded founder, ordinary software fluency, interrupted attention, laptop and phone.
Job: find a consequential goal, understand its saved position and personal contribution, verify the
source, and follow up without reconstructing context. Used actual Alpen saved records, not substitute
preview answers. The funding goal has three unknown checks and no issued personal request; Home has
no established personal priorities. Neither absence was turned into invented urgency or progress.

Bounded acceptance fixes are complete. Full UX Audit verdict: **Incomplete** (the exhaustive matrix
was not requested/run; frozen-service LCP also fails the4s gate). No production/live-model claim.

## Ranked findings

1. **A03 — Catalog continuation loses the founder’s place.** Fixing the interaction earns priority
   over cosmetic editing because keyboard focus actually fell to the page during continuation.
2. **A04 — A long saved question becomes unrecognizable.** Returning to a real answer should not
   require opening a generic “Your message” control to learn which question it answers.
3. **A02 — Two assessment controls conceal different purposes.** Distinct labels remove a guess
   between full prose and provenance.
4. **A01 — The same uncertainty count appears twice.** One native navigation count is sufficient
   when every check is unknown; mixed progress still needs its total.
5. No further new finding warrants placement. The preserved frozen-service latency is an existing
   qualification gap, not a padded new finding.

Fresh skill-required critique: drafted4, kept4, generic0, duplicate0. A03’s count wording, split
continuation controls and focus loss remain one finding. Reviewer assessed findings only, not
independent browser execution. Follow-up warned against transferring native20→40 proof to terminal
focus; terminal identity/focus/activation are component proof below.

## Requirement → affected paths → patch → proof

**A03, Medium/P2, Interaction/Feedback.** Catalog at390×844 and1280×720. Reproduce: load funding,
show8→16→20, then continue using the native cursor. Before: header20 loaded versus8 displayed was
ambiguous; Show more Goals changed to Load more goals; replacing the button lost focus. Keeping the
node but setting native disabled also blurred focus during loading. Expected: one understandable
continuation, preserved position and no duplicate pending activation.
- `GoalHome.tsx` now keeps one button through local reveal, native loading and completion. It uses
  guarded aria-disabled to retain focus, a polite count and a terminal All results shown state only
  after continuation. Query/filter changes reset this feedback. Header says More company goals
  available only when partial; precise shown/loaded counts remain below the list. Native page size,
  cursor, search/assessment guards, source reads and authority remain.
- Evidence: `02-goals.png`, `23-continuation-pending.*`, `24-continuation-saved.*`. Actual native
 20→40 saved results appended,24 displayed; focus remained Loading more goals…→Show more goals.
  `continuation-focus-before.log` fails on original focus loss. `continuation-focus-final.log` proves
  stable node, pending/final guards, final-page content, retained focus and denied hydration withdrawal.
  Native terminal exhaustion was not forced through the whole company catalog.
- Product rules: `rule/preserve-mental-model`, `rule/keyboard-complete-flow`,
  `rule/name-object-scope-consequence`.

**A04, Medium/P2, Interaction.** Saved Ask at1280×720 and390×844. Reproduce: open the known-completed
company question in the saved-answer URL, reveal its answer. Before: long question hidden beneath
Your message and a generic Ask Fyralis heading. Expected: recognizable question without a giant h1.
- `App.tsx` shows the first120 normalized literal characters in the disclosure summary; exact original
  text remains unchanged on expansion. `ask-reading.css` supports wrapping. Latest-answer identity,
  per-turn scope, recovery receipt, sources, question budget and private draft keys are untouched.
- Evidence: `11-saved-answer-followup.png` before; `20-full-question.*`, `21-ask-after.*`,
  `22-ask-phone.*` after. `ask-recognition-before.log` fails on missing visible question;
  `ask-continuity-verification.log` passes long-message/original/Ask scope/explanation continuity.
- Product rules: `rule/preserve-mental-model`, `rule/no-redundant-entry`.

**A02, Medium/P2, Interaction.** Expanded funding goal, desktop/phone. Reproduce: read the support row
under the saved position. Before: Read assessment detail and Assessment details appear together but
open different material. Expected: know which reveals full prose and which reveals provenance.
- `GoalConversation.tsx`: Read full assessment. `GoalBrief.tsx`: Sources & assessment date; unassessed
  Goal sources & assessment remains distinct. Existing full content, citations and refresh control stay.
- Evidence: `04-funding-overview.png`→`13-goal-after.png`; `14-full-assessment.png` and native expanded
  metadata show both successful paths. Existing assertions renamed, not removed.
- Product rule: `rule/name-object-scope-consequence`.

**A01, Low/P3, Visual.** Same Goal row. Reproduce: open the all-unknown funding goal. Before:3 to verify
and3 checks unconfirmed. Expected: one uncertainty signal that reveals the actual checks.
- `GoalBrief.tsx` suppresses only the redundant static total when all checks are unknown. Navigation
  remains; catalog uncertainty and mixed/historical progress semantics remain. `GoalPageClarity` and
  `GoalOrientation` retain uncertainty/no-zero-track proof and exercise successful check reveal.
- Evidence: `04-funding-overview.png`→`13-goal-after.png`, `15-goal-phone.png`, `25-goal-phone-final.*`.
- Product rule: `rule/smallest-intervention`.

## Executed founder threads

- Home’s actual disconnected state → choose company goal → funding search → exact funding Goal.
- Saved position → unknown check → authorized source → mainnet search → contextual Ask draft → close
  restores original search and passage; question remains a draft. No send.
- Optional check follow-up → edit private message → close/reopen → exact writing retained.
- Known-completed saved company answer → supporting source → exact original → follow-up draft → Home
  → Return to answer → exact follow-up retained with company scope. No new answer was generated.
- Phone typo fundign → honest completed empty state → funding correction → saved results return;
  Goal return preserves the filter. Native continuation and Goal count/source/full-reading controls
  succeed. Phone controls measured44px; no horizontal overflow. Normal viewport restored.

Interaction manifest, screenshots, AX states and console captures are in
[the artifact folder](artifacts/founder-acceptance-20261103/). New sends were blocked by the owned
GET-only proxy. Only known-completed Ask IDs were read: a pending receipt GET can start native work.
No external message, actual-company command, model call, allowance/policy/pause change or database copy.

## Verification and limits

- `focused-verification.log`:34 affected Goal/source/catalog checks pass before the later continuation
  refinement; `continuation-focus-final.log`:25 checks pass on the final catalog implementation.
- `ask-continuity-verification.log`:30 Ask/read/context/explanation checks pass. `exact-controls-verification.log`
  passes8 changed-label cases; its one composite5s deadline passes in `final-corrections.log` with an
  explicit8s budget and every original draft/sign-out assertion retained. Global timeout unchanged.
- Earlier batched runs exposed additional5s scenario deadlines; no assertions were weakened to erase
  them. A new duplicate status role broke an existing query during refinement; the count now uses
  polite live text without another status role. Failed logs remain. These logs overlap; counts are
  not additive and this is not an all-repository green claim.
- `build-final.log`: TypeScript and Vite production build pass. Existing >500KB chunk advisory remains.
- Five selected axe scans:0 violations; captured console errors/warnings0. GET request/status summary
  is in `http-summary.json`; no authenticated403/404 or5xx. No layout collapse in selected desktop/phone.
- Initial-document LCP: Home14.220s; saved Ask8.348s; catalog0.496s. Goal’s later SPA navigation does
  not establish independent Goal LCP. Sampled INP24–56ms, adapter cumulative CLS≤0.089; official CLS
  session windows and field performance were not measured. Frozen service is preserved and does not
  contain the previous personal-read optimization. Current UI/catalog index proof is not a claim
  that slow saved assessments or the frozen backend have been deployed/fixed.
- Full stress matrix, physical-device/soft-keyboard behavior, participant comprehension, newly
  generated model quality and production operation remain unqualified. No fake Ask answer was used
  to turn those gaps green. No backend test was needed: executable native APIs were unchanged.

## Preservation and lifecycle

`source-before.json`, `before/`, `tracked-before.patch`, `implementation-only.patch` and
`preservation-summary.json` bind this change to the dirty checkout. No baseline frontend file was
removed. No saved request, source, decision, draft key, recovery identity or independent implementation
was retired. Removed now: duplicate all-unknown total, ambiguous reading labels, generic-only long
message disclosure and the two competing continuation button paths. No temporary compatibility flag,
new schema/migration/endpoint/configuration or worker path remains.

Updated current/journey, a focused behavioral decision, reusable focus/deadline lesson and DESIGN.
No TODO update: no new postponement agreement. Preserve original user tabs63/67/71/74/79, active saved
review94 and previews105/106, and their existing services. The retained review bundle omits audit instrumentation. Owned compact proof stays; owned GET-only
5192 supports the retained current saved-goal review. Disposable acceptance tabs are closed after
proof; no original tab is reloaded. No test writing is confused with a user request.

This feels more like a tool that keeps the founder’s place: one continuation, recognizable questions,
and a goal whose position leads its instrumentation. The saved funding uncertainty is still complex
because the underlying record is unresolved; hiding it would make the surface quieter and the work
less trustworthy. The slow frozen first read is still the clearest break in the feeling of relief.
