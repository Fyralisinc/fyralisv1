# Founder UI verification — 2026-11-02 continuation

**Verdict: Pass for the bounded local UI journeys below.** The TypeScript/Vitest blockers are
resolved, and the remaining surface walkthrough is complete. Home, Ask Fyralis and Goal details
received the deepest interaction, state, accessibility and responsive checks, following the human’s
latest direction. This is not an exhaustive test of every application control, live model quality,
real-company performance, native backend authorization, or assistive-technology certification.

Persona: a cognitively overloaded founder/executive, switching between fragmented context and
interrupted phone/laptop work. Preserve the existing warm paper/evergreen interface, private writing,
recorded requests, uncertainty, sources and explicit commitments. Impeccable supplies craft and
rendered checks; Product Design supplies scope/recovery decisions; UX Audit supplies interaction
and hard-gate evidence. No invented personal ranking or automatic action was introduced.

The [first-pass report](premium-founder-ui-20261102.md) remains historical evidence. Its tooling,
accessibility, network, performance, role and volume gaps are superseded by this bounded proof.
Evidence below is in [the qualification directory](artifacts/premium-ui-20261102-qualification/).

## Top five by founder impact and repair cost

1. **M1 — Honest Home states.** Pending/failed personal reads no longer imply missing personal
   connections or expose the company fallback. Known decision requests remain reviewable.
2. **M3 — One clear Goal action.** A recorded decision keeps the filled primary action; independent
   requests remain visible, aligned and actionable with a secondary treatment.
3. **H1 — Readable supporting context.** Replace failing local metadata colors with existing muted/
   green tokens across catalog, Goal context, related goals, sources and Updates.
4. **H2 — Reachable source and conversation controls.** A 14px Goal source target failed axe’s
   minimum-target rule. Goal sources, inline Send, citation links and prompt controls now reach 44px.
5. **M4 — Coherent reading structure.** Home headings, the Ask main/h1, Updates headings, modal
   headers and named citation/upload groups now expose the intended navigation structure.

## Requirement → affected paths → executed proof → limits

| Requirement | Owning paths and preservation | Executed proof | Limit |
|---|---|---|---|
| Home explains its actual read state | `PersonalGoalHome.tsx`: successful no-link fallback only; one assessment-eligibility array drives cards and empty copy. `HomeGoalCard.tsx`/owning CSS retain presentation with h2 cards. | `home-loading-before.log` and `home-empty-assessment-before.log` fail first; HomeAttention regressions pass. `120-home-earlier-version-empty`, `165-goal-back-to-home`, `204-home-error-verified`, `209-home-recovered-verified` show empty, pending, error and successful explicit retry. | Synthetic transport; native personal-link discovery is unchanged. |
| A Goal makes the next action clear without losing context | `GoalBrief.tsx`, `GoalInterventionDetails.tsx`, `goal-brief.css`: retain decision-first order, independent requests and sources; secondary style and spacing only. | Failing `goal-action-hierarchy-before.log`; final `100-goal-hierarchy-final.jpg`, `142-goal-*`, and successful secondary review/draft/close in152–155. Explicit mistaken-choice cancel → corrected choice → commit in101–108; badge2→1 and overview still needs assessment. | No new priority or authority semantics. Saving a choice does not establish goal completion. |
| Ask preserves scope, correction and reading continuity | `App.tsx`, `GoalConversation.tsx`, `CitedAnswer.tsx`: one named main/h1, associated keyboard hints, valid source groups, applicable length advice and announced failures. All ten active Ask-result test consumers now query the main landmark. |4,400-character draft remains intact; send disabled → corrected question → successful result in110–113 and FounderEmpathy regression. Source return, answer → Goal → answer and inline question/collapse/draft continuity in143–163/194–198. `198-cited-ask-verified-accessibility.json` has0 violations/incomplete items. | Authored cited answers prove UI mechanics, not inference or exhaustive retrieval. |
| Interruptions retain private writing and focus | Existing draft custody, `GoalFollowUp.tsx`, `DraftRecovery.tsx`; modal headers stop announcing extra banners. No persistence-policy change. | Exact multiline/CJK/Arabic draft recovery in84–93; secondary Goal draft in152–157; native Escape restores its opener. `152-followup-verified-accessibility.json` and `157-draft-verified-accessibility.json`:0 violations. | Existing in-session custody and refresh/sign-out warnings remain; no durable draft guarantee was added. |
| Supporting detail stays readable/reachable | Owning catalog, Goal, conversation and feed CSS; no new palette. `.brief-source`44px applies to every existing brief-source producer. | Original contrast failures33/52/59/99/124/128; final170-volume-* and182-age-* plus193/198. `162-inline-targets-final.json`: Send44×44 and citation44px high. `seasoning-final.json`: five brief-source targets44px at each horizon. | Decorative arrow contrast reviews remain machine-incomplete; they are aria-hidden and inherit the parent text colors. No screen-reader user study. |
| Access limits explain unavailable actions | Existing operation checks remain; decision modal adds its own read-only explanation. | Viewer can search/read Goal and sources; Ask preserves typed text but cannot send; decision choices disabled. Final141 explains the limit; no unauthorized command is sent. | UI presentation/containment, not a new backend authorization qualification. |

## Completed surface walkthrough and manifest

The previous 9/15 surface-family walkthrough is now 15/15 visited. The three core journeys have
full typed-input, primary-action, detail-open, before/after capture, console/network and expected-state
proof. Supporting static review surfaces have no text input; those entries are explicitly N/A rather
than invented form interactions. Authority was reviewed and cancelled; no authority was granted.

| Surface | Native-browser interaction and evidence prefixes |
|---|---|
| Home |80–93,108,120–121,165–166,199–209: personal requests, secondary goals, fallback, drafts, successful failure recovery |
| Catalog |31–33,55–56,122–128,170: search, source return,0/1/100/1000 records and last-record lookup |
| Goal |43–48,54,57,100,142,151–163,180–182: create/revise/full statement, request hierarchy, sources and inline Ask |
| Decision |101–108: cancel wrong option, review corrected choice, explicit save, receipt and honest roundtrip |
| Ask |36–40,109–113,143–151,163–164,194–198: scope, length correction, keyboard submission, citations and retained answer |
| Original source |33–36,148–150,171–182: exact passage, metadata, contextual Ask and return; no source-edit form |
| Updates |49–54,189–194: search, filter, expand, source/Goal paths and return |
| Follow-up |84–87,91–93,152–155: evidence review, private writing, interruption and restored opener |
| Draft recovery |88–92,156–158: exact writing, current Goal and close; no message sent |
| Work |10–19,219–223: filter/select waiting work, typed native reply, completed receipt and confirmed result |
| Requests |16,20–30: empty, exact report review, missing checkbox correction, acceptance/history, create and withdrawal with reason |
| Goal editor |41–48,215–218: Unicode input, attributed save, explicit revision, unassessed result |
| Routes |58–63,69–70,183–186: compare, cancel, explicit synthetic acceptance and saved state; no text field |
| Authority |64–68,187–189: scope, validity, review and cancel; no grant/revoke or text field |
| Authentication |71–75: protected sign-out, fictional credential input, login and authorized Goal restoration |

[Raw manifest](artifacts/premium-ui-20261102-qualification/interaction-manifest.json) entries carry
actual timestamps, URLs and console reads; matching `.txt`/`.jpg` files retain the observed state.
At the closeout snapshot: 202 entries, 133 screenshots, 202 console reads, 42.30 minutes first→last,
median entry gap 0.677s. The earlier51-entry/51-capture manifest is retained separately. This is real
interaction evidence, not a screenshot-only sweep. Latest statistics are in `qualification-summary.json`.

## Hard gates and realistic bounds

- **Console errors0; warnings0; unexpected network5xx0; authenticated403/4040** in selected normal
  qualification captures. One deliberately injected personal-read503 is separately declared/countable
  in `controlled-fault-plan.md`/`controlled-fault-result.json`; the successful product retry follows it.
  Expected session401 after sign-out remains visible in its record. A subsequent gate correctly
  rejected the cumulative earlier fault; clean-session editor proof216 supersedes212 for normal gates.
- **Axe4.14.0 Critical 0/Serious 0** in all selected final surface captures. Initial failures and the
  intermediate nested-main mistake are preserved. Valid main/source-group markup and final clean
  captures replace those failures. Remaining non-text arrow/occlusion color reviews do not establish
  assistive-technology certification.
- **Layout collapse0** in 18 executed Home/Ask/Goal gates at 375/768/1024/1280/1440/1920px, including
  unsent writing. `final-layouts.json`, screenshots142/147/166, and executable `core-regression-gates.mjs`.
- Representative final Goal→Ask session: **LCP592ms / CLS0.000883 / INP32ms**, with 13 observed
  interactions before the controlled failure. Thresholds4,000ms /0.25 /500ms pass. These are local,
  unthrottled synthetic measurements, not field performance or real answering latency. The audit
  entry alone records browser PerformanceObserver, fetch, axe and console data; production has none.
- Stress:0/1/100/1000 Goals; last-record, zero-result and mixed-script search; long/overlength writing;
  same-page interruption; keyboard send/Escape/focus return; restricted operations; pending/current/
  earlier/unassessed/failed states;1/7/30-day source dates. Source seasoning checks date presentation,
  not backend freshness recomputation. Invite/org provisioning has no UI here; the lifecycle lens
  uses empty, unconnected and populated workspace states. OS reduced-motion/forced-colors emulation
  and VoiceOver were unavailable through this browser API; existing reduced-motion CSS was reviewed.
  RTL translation and print are outside this English-only workspace’s supported product contract.

First-time lens, as a practical guide: start on Home and open the recorded request that needs you.
Read its original evidence, then review the decision or prepare a private follow-up. Ask can explain
that same Goal without losing your place; cited answers let you inspect the original and return.
A recorded choice reduces the decision queue, while the old assessment stays explicitly historical.
To explore beyond your own requests, use Company goals and search. This is a heuristic walkthrough,
not a blind participant study or a measured founder-comprehension score.

## TypeScript, Vitest and preservation

`npm run build` now passes TypeScript and Vite. The actual type error was Testing Library’s unsupported
`exact:true` option in App.test; exact string matching remains. Compiler/worker cold-start failures
were caused by macOS `compressed,dataless` dependency files under Documents. Install the unchanged
package/lock into `~/.local/share/fyralis/dependencies/ui-qualification-20261102`, keep the original at
`web/.preserved-dependencies-20261102/node_modules`, and link `web/node_modules` to the resident tree.
The ignore pattern covers both directory and symlink. No package version or lockfile changed.

Full frontend suite: **41 files /309 tests pass** (`frontend-suite-delivery.log`). After the final
upload-group semantic repair, the affected WorkHub/WorkReceipt suites pass36 tests (`work-label-final.log`).
The final source-target CSS change is verified in the native44px/axe gates; final `build-shipping.log`
passes. `check:preview:ux` passes with0 model calls/real-data writes (`preview-check-closed.log`).
The existing >500kB Vite chunk advisory remains; local measured budgets do not justify speculative
code splitting or a production-latency claim.

JSDOM incorrectly exposed closed-details descendants to role queries. Test setup now models native
closed-disclosure visibility after imported CSS; tests open the real summary before acting. It clears
session storage between cases while preserving same-case remount/recovery tests. A dedicated positive
open/close regression prevents drift. Tests keep source access, exact draft content, correction,
version, permission and stale-response assertions. Hidden inventory assertions explicitly request
hidden elements and still verify user-visible expansion. No `.only`, blanket skips or guard weakening.

Coverage mappings: the concise catalog’s old `Blocked · Legal approval` assertion becomes `Blocked`;
exact Legal-approval context remains asserted on the Goal detail in App.test. Personal fallback tests
now reflect the existing automatic read without inventing personal priorities. Native preview checks
retain unknown condition status after a saved clarification, exclude that pending action from Home,
and assert all four exact cited source IDs, including the decision-only hiring Goal. Standalone client
checks now provide/restore JSDOM window/history/session storage for saved-Ask recovery. An accidentally
scanned preserved vendor tree is recorded; nesting it under `node_modules` restores the normal Vitest
exclusion without changing application test discovery.

## Findings, lifecycle and records

Findings: **8 retained, all fixed and rechecked; open Critical 0 / High 0.** Independent fresh-agent
self-critique: Drafted 8 / Kept 8 / Generic 0 / Duplicate 0 (`self-critique.md`). H1 contrast and H2 source
target severity follow UX Audit’s axe Serious→High rule. Other findings are M1 Home read states,
M2 empty eligibility, M3 Goal hierarchy, M4 semantic reading structure, L2 applicable correction advice,
and L3 explained read-only decisions. Reproductions, original evidence and smallest patches are in
`findings-draft.md`, with final severity/proof overrides in this report and `self-critique.md`.

Added focused regressions, authoring-only audit fixtures/instrumentation and versioned proof. Modified
existing UI composition/semantics/styles and affected test consumers. Removed misleading loading/error
fallback rendering, inconsistent empty predicates, competing request styling, tiny source targets,
unsupported labelled generic groups and stale hidden-control test interactions. No backend runtime,
API contract, schema, migration, provider, budget, human pause or deployment changed. The original
paused Alpen campaign and5176/5190 runtimes remain untouched. No database copies or live calls.

Current source/build hashes and the114-file continuation before-image are recorded in
`source-provenance-final.json`; the earlier108-file baseline and first-pass artifacts remain.
The temporary instrumented host is stopped. The ordinary synthetic preview is left on5187 as a
reviewable deliverable, clearly labelled fictional and isolated from real actions/models. This is a
clean handoff, not a new production instrumentation path or a feature flag. Resident dependencies are
actively used; the original tree remains preserved. No commit or deployment was made.

Current/journey updated; decisions records the Goal action hierarchy and truthful Home read states;
learnings records dependency/disclosure and complete-interaction lessons. TODO has no meaningful
change: no new human-agreed deferral. Quick wins above are implemented. Structural/advanced work has
no evidenced need for another dashboard concept or more animation; real founder comprehension,
assistive-technology use and live answering latency remain separate qualifications.

I would want this to feel like a well-edited working notebook: the request addressed to me first,
the source within reach, a clear point at which I commit, and my unfinished thought where I left it.
The tested Home→Goal→Ask→source→return journeys now carry that shape consistently. The local proof
supports the interface; founders using it in real work must establish its actual cognitive benefit.
