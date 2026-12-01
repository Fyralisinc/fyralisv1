# Founder UX refinement — 2026-10-17

## Requirement and scope

A founder or executive should be able to orient around goals, find recorded requests for their
input, understand what remains uncertain and prepare a specific follow-up without rebuilding
context. The user explicitly broadened this work beyond Ask to the entire product experience.
This pass modifies the existing frontend and its read deadline. Existing company evidence,
assessments, priorities and authority remain the content source.

Fresh actual Alpen use found a sparse unprepared personal view, incremental company pages taking
minutes, the saved card overview disappearing while focus loaded, an extracted but declared goal
labelled Proposed, and a generic follow-up detached from a repeated completion/blocker listing.
Read-wiring review found company updates did not start their read from a populated personal Home,
and personal failure prevented useful independent company reads. These are current interaction
failures, separate from missing semantic understanding.

## Requirement → affected paths → executed proof → limits

| Requirement | Affected paths and change | Executed proof | Remaining boundary |
| --- | --- | --- | --- |
| Keep context when opening a goal | App combines matching company/personal overview candidates → GoalBrief keeps the saved overview while detail loads | Full App with native client and held focus: saved position/conditions visible, detail actions absent; failed read hides both; delayed retry keeps them hidden until success | Existing saved overview only; no invented progress or authorization bypass |
| State goal standing accurately | GoalBrief uses standing for Proposed; source extraction only describes origin | Declared extracted fixture and actual Alpen audit both show From company sources | Does not alter the canonical standing |
| Connect uncertainty to a useful intervention | One completion list: unresolved conditions first, established conditions in a disclosure; each unresolved condition opens the existing dated follow-up with that exact condition selected | Fictional Rook: Rollback verification → edited recipient/message → Legal → Rollback restores edits → copy feedback → original source → return. Actual Alpen: Auditor fix reviews opens its saved wording and matching source | Recipient remains user-chosen; no delivery, assignment or reply tracking |
| Keep distinct responsibilities visible | GoalHome Needs your decision filter uses existing direct/descendant decision links; preserves URL and record order | Full App shows Atlas plus its recorded ancestors, excludes other goals, opens the existing decision review. Failed Waiting read shows error, then Retry reveals linked goals | No invented priority or implication that an empty result means no company obligations |
| Independent reads should remain useful | App enables company read for updates, failed personal reads and missing personal records; PersonalGoalHome keeps independent requests/assessments available | Populated personal Home has zero company requests until Updates opens, then one request and actual fixture update. Personal read failure still exposes existing decision/assessments; Retry restores personal cards | Real Simanta relevance remains incomplete |
| Reading should complete within the frontend deadline | Native client focus timeout 15 seconds → bounded 45 seconds | Actual authenticated audit Focus returned HTTP 200, 40,791 bytes, in 21.44 seconds. The old browser failed twice at 15 seconds. Corrected browser completed, rendered its saved assessment/Next/conditions and opened the original source. Native client check proves success, timeout rejection and explicit successful retry with 45 seconds deadlines | Backend latency remains unacceptable for frequent use; this fixes premature client failure, not query performance |
| Maintain keyboard and small-screen usability | Direct follow-up selection focuses its panel; successful immediate goal retry restores goal focus if the user has not moved elsewhere | Browser focus observations; 390 × 844 Home → goal → follow-up, document width 390 and form width 354, no horizontal overflow; temporary viewport reset | Bounded desktop/narrow checks, not a complete accessibility/device qualification |

Controlled checks use the existing fictional Rook fixture with explicitly labelled simulated API
responses, the real App, hooks and native API client. They make no real company command or model
call. Actual Alpen checks use the existing preview and its real authorized reads; no fixture
facts are substituted into that preview. The original September 15 source opened successfully.

## Qualification and preserved failures

- Final strict TypeScript and Vite production build pass; scoped formatting passes.
- Existing regression files now cover overview version/failure gates, delayed correction,
  selected-condition edit continuity, declared-source labels, decision filtering and independent
  updates. The existing API deadline regression is updated to 45 seconds.
- One bounded attempt to execute six selected new Vitest cases starts the runner but completes no
  assertions before 45 seconds. Preserve `scoped-vitest.log`; this is an unverified automated gate. No
  unrelated infrastructure repair or repeated suite run is used as proof.
- Direct native API-client assertions execute and pass: successful actual recorded response,
  timeout rejection, explicit retry success, exactly 45,000 ms for all three requests. Receipt:
  `client-proof.json`; no external request or provider call in that check.
- The first harness used an incorrect Waiting response shape; corrected to the existing
  `{items: ...}` contract before decision checks. Initial test-only TypeScript `exact` options
  were corrected to Testing Library's actual contract; final typecheck passes.
- The live read timeout surfaced after publication. Preserve its successful native response and
  timing, then publish the client correction and verify actual browser success. No backend
  authorization, call budget, worker or paused-run policy is altered.
- Failed-read review caught an overview resurfacing during a retry. App now suppresses the
  overview when the most recent detail error is newer than its successful data. The held retry
  proves it remains hidden; a successful release restores the saved detail. An independent
  decision remains available throughout. User focus elsewhere is not stolen on delayed success.

## Lifecycle and artifacts

Modified existing App, GoalHome, PersonalGoalHome, GoalBrief, GoalFollowUp, two style sheets,
API client and affected regression files. Removed the duplicated condition/blocker columns,
detached follow-up placement and their superseded styles. Recorded work remains available in a
secondary disclosure. Ask's header now states its selected-goal scope.

No new backend contract, schema, migration, provider, dependency, compatibility path or feature
flag. No backend source/runtime change. Original source access, decision commitments, Next
admission, session-only draft retention, failed-read hiding, IDs, ordering and budgets remain.
No company records or messages were written, no model calls made, no held run resumed. Existing
Ask ledger remains 3/6 calls spent, exactly the same usage snapshot. The original preview host
PID 4611 and database remain. Only its three static frontend assets were replaced; their prior
versions and new digests are saved.

Artifacts: `artifacts/founder-ux-20261017-01/` contains before-source/static snapshots, the labelled
full-App browser harness, native successful response/timing, executable client check and receipt,
selected-run log, mobile screenshot, final live screenshot and publication/qualification receipts.

Records updated: current position, journey, the existing founder/frontend plans, this report,
a material interaction decision and the reusable failure/retry lesson. TODO is unchanged: the
user made no new explicit postponement agreement. Existing semantic gaps are reported below,
not silently declared complete or newly authorized for processing.

## Remaining product value gaps

The frontend still cannot give Simanta a trustworthy complete ranked list of his goals because
those relationships/priorities are not present. Most company goals still lack usable saved
assessments, and the catalog still mixes broad goals with implementation work. The frontend
must not infer relevance, strategic level, ownership, completion or a current blocker from prose.

Catalog loading remains slow, and the measured audit focus takes 21.44 seconds. Preview company writes
remain blocked by the existing host: visible pin/assessment/commit commands are not thereby
qualified for this preview. Follow-up copying prepares a message; sending, acknowledgement and
closure remain outside this flow. No broad live-model quality, production entitlement, exhaustive
interaction coverage or production readiness is established by this pass.
