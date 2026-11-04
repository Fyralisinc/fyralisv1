# Founder journey continuity — 2026-10-17

## Delivered

The actual product frontend is refined in the explicitly fictional Rook workspace at
**http://127.0.0.1:5187/**. Home and Goal detail now use one focused preparation dialog. Company
opens with individual goals; grouping is optional. Existing factual replies sit beside the next
move, before detailed checks. Empty server search/Pinned results retain honest recovery.

This is a controlled UX iteration. It does not establish real Alpen semantic coverage, scientific
usability validation, broad accessibility, production operation or any person's endorsement.

## Founder lens and full journey review

The design criterion is the founder's burden: understand the request, decide whether intervention
matters, act within their authority, inspect evidence when uncertain, and return without remembering
where they were. These are design judgments and observed interactions, not measured emotions.

| Journey | Observed experience and response | Boundary remaining |
|---|---|---|
| Arrive at Home | Personal requests, decisions, team-owned work, older assessments, missing progress and met checks remain distinct. Keep the existing compact agenda and evidence-based priority. | A useful fixture cannot prove the real company agenda is complete. |
| Explore company goals | The previous default exposed only two root groups while seven goals sat underneath; decisions dominated the first screen. Default All goals now exposes eight bounded cards, with the ninth available through Show more. Explicit Grouped remains available. | Record order is preserved; no new urgency or strategic ranking is inferred. |
| Open a goal | Saved status, personal reason and next move remain visible. Home/detail/catalog use the same concise “checks met” wording. | Checks met are not a percentage of business completion. |
| Prepare the next move | Previously Home opened a dialog while detail jumped to an inline editor below all checks. One editor now preserves the reading position, puts context behind disclosure, and keeps close/copy controls outside the scrolling body. | Copying does not deliver a message or track a handoff. |
| Inspect evidence | Source inspection layers above preparation or decision review; Escape returns to the source control with the draft intact. | No new backend access/privacy qualification is claimed. |
| Already know the answer | The existing issued-question/root-update capability was below the full breakdown. Its unchanged component now appears after the next move and before checks. Input labels retain readable casing/size. | Saved information still awaits actual processing/reassessment; the UI does not mark the goal complete. |
| Investigate with Ask | Mobile answer → existing goal → preparation → answer retains the answer and returns focus to its goal link. | The synthetic answer is authored, not a live model result. |
| Review a decision | Hiring request → constraints/options → original source → Escape returns to decision source. No decision was committed in this pass. | This pass does not requalify native commit/reassessment or durable follow-through. |
| Search and return | Search/filter context survives goal exploration. A visible opener gets focus on return; unavailable opener recovery uses existing search/Home. | Exhaustive keyboard/screen-reader qualification remains open. |
| Search finds nothing | Initial local filtering displayed recovery, then an actual zero-record API response incorrectly replaced it with “No Goals are visible” and removed recovery. Empty constrained results now retain their search/Pinned explanation and Show all goals. Recovery clears constraints, restores cards and focuses search. | More available pages remain explicitly bounded; no completeness is inferred. |
| Data changes or fails during work | Later Acme evidence withdraws its open action; failed personal reads remove the editor but retain independent decisions. Explicit restore → Try again → reopen succeeds. | Controlled scenario transitions do not prove production failure rates. |

A filtered subset also cannot establish that a goal has no parent. Removed the subset-derived
“Company Goal” card label; declared records consistently remain Goals. Group summaries distinguish
direct supporting goals from blockers across supporting work using the existing graph.

## Requirement → affected paths → executed proof → remaining gaps

| Requirement | Affected producers/consumers and active wiring | Executed proof | Limit |
|---|---|---|---|
| Same action, same focused preparation | GoalFollowUp, Home consumer, GoalBrief intervention/check/generic triggers; shared private GoalDraftProvider; app-shell portal; source dialog | Desktop exact action → edit → source → Escape → Done; original action focus and inspector scroll287 both restored; Home reopens identical edited text and copies it. Mobile goal preparation returns to retained Ask. | Drafts live only in the authenticated app session; no new persistent handoff. |
| Withdraw invalid personal preparation | Existing Home eligibility and GoalBrief assessment/failure/version checks | Later cited resolution removes old Acme editor/action; personal failure removes editor, independent decision requests stay; explicit retry succeeds. | Replacement/failed-read detail assertions added but normal Vitest remains unexecuted. |
| Put existing input next to the request | App passes unchanged FactualClarifications into GoalBrief's presentation slot; existing native client/mutation/receipt/source read | Onboarding next move precedes reply, which precedes checks. Actual synthetic Save answer → saved report; the unknown check stays unknown and receipt says awaiting assessment. Final label is14px, normal case. | No live backend source processing or generated reassessment exercised. |
| Direct catalog and truthful empty states | GoalHome default/filter URL handling, native useCompany server-filtered results, card metadata and recovery | Actual empty server search and empty Pinned recover to all goals. Deep search → goal → return retains query and focus. Actual React server rendering separately covers empty search, empty pinned, genuine empty company, default eight cards and explicit two groups. | Native API is the existing simulator; no real Alpen catalog changes. |
| Readable and stable mobile editor | Shared dialog styles, private draft, focus trap and source layer | Actual390×844 viewport; bounded dialog/close/footer, width390 and no horizontal overflow; computed style checked. | No physical-device keyboard or exhaustive accessibility study. |

## Verification and artifacts

Bundle: `artifacts/founder-task-continuity-20261017-01/`.

- Final ordinary TypeScript/Vite production build passes. The separate synthetic esbuild output
  is served by the existing5187 process. No backend/runtime/static publication to5176 or5188.
- `check-catalog.tsx` executes actual React rendering; `catalog-render.log` passes. This is
  component rendering proof, separate from the browser interaction evidence.
- `browser-journey.json` and desktop/mobile screenshots record actual App/hooks/client interactions,
  scope, source/answer/draft continuity, reply saving, honest unchanged checks and read recovery.
- Updated existing GoalHome and FounderJourney assertions and added GoalBrief replacement/failure
  coverage. A bounded normal Vitest attempt stopped after40seconds before assertions. A separate
  direct jsdom/testing-library harness also produced no assertion output and was stopped after93s.
  Both remain unqualified; no unrelated test infrastructure repair or repeated attempts.
- The first TypeScript build caught invalid Testing Library `exact` options in changed tests;
  corrected before passing builds. Earlier logs remain. Browser instrumentation also attempted an
  unsupported DOM comparison method; positional DOM observations replaced it without app changes.
- Computed-style inspection caught old detail CSS overriding mobile editor font declarations.
  Move the shared editor's remaining styles out of GoalBrief into its own stylesheet; final browser
  style/geometry checks determine the result rather than assuming declarations took effect.
- Scoped formatting, whitespace and superseded-consumer searches are retained in closeout evidence.
  Browser warning/error log was empty at capture.

## Lifecycle and records

Added: shared component stylesheet, targeted regression assertions, this plan/report and versioned
proof artifacts. Modified: existing App, Home/detail/catalog consumers, check-summary wording,
affected component/preview styles and tests. Superseded/removed: detail's inline follow-up disclosure,
duplicate Home dialog shell and Home-owned dialog CSS, detail-owned shared editor styling, obsolete
inline focus rule, subset-derived Company Goal label, and constrained-result empty-company branch.

Preserved: shared draft semantics, full source context, actual command/permission/correction/receipt
boundaries, native actor/freshness gates, server ordering/pagination, explicit hierarchy, historical
proofs/failures, dirty checkout work, real Alpen hosts/data, closed campaigns, Ask ledger and human
pauses. No backend/API/schema/migration/configuration/model/worker change or new data capability.
No temporary feature flag or compatibility path is introduced. No new model calls or external send.

Current/journey and the meaningful behavior/lesson records are updated. TODO is unchanged: no new
explicit feature deferral or cleanup subsystem was agreed. Shared blockers and durable handoff
remain under their prior deferral. The proposed supporting-Inquiry deployment remains unexecuted.

## Product gaps that still matter most

1. **Relieving follow-up memory.** Preparation stops before verified delivery, acknowledgement and
   next checkpoint. Keep that truth visible until the existing deferred capability is authorized.
2. **Real agenda completeness and freshness.** The earlier Alpen coverage audit and read-only
   operation remain separate unresolved limits. Better navigation cannot create missing understanding.
3. **Decision/result reconciliation.** A recorded choice or factual report needs an updated saved
   assessment to establish what changed. This pass retains receipts without fabricating resolution.
4. **Actual founder usability evidence.** Validate comprehension, time to find the next useful move,
   recovery and confidence with representative users; this browser audit does not scientifically
   prove cognitive or emotional benefit.
