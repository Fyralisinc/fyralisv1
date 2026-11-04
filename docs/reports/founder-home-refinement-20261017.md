# Founder Home refinement — 2026-10-17

## Delivered

The actual product components now present a compact goal agenda: requests and interventions stay
with their explicit goal, primary actions appear in the first screen, and saved team progress and
met checks have readable summaries. Successful decisions remain acknowledged across Home, goal
detail and Company after the global receipt is dismissed. This build is available in the clearly
labelled fictional Rook preview at **http://127.0.0.1:5187/**.

## Requirement → affected paths → executed proof → limits

| Requirement | Affected paths | Executed proof | Remaining limit |
|---|---|---|---|
| Find a useful move immediately | `homeAgenda` → PersonalGoalHome → HomeGoalCard → compact GoalInterventionDetails / CSS | Five goal entries, two grouped decisions, explicit multi-goal and unreadable-goal cases; first CTA top444px at1280×800 and560px at390×844; no horizontal overflow | Existing saved order retained; layout does not establish urgency or real-company relevance |
| Keep distinct responsibilities visible | Explicit request links and actor interventions → grouped card | Atlas keeps its separate staffing intervention before and after recording the certification choice; unreadable-goal requests remain independently reachable | Shared constraints across different goals still require reading |
| Trust that a choice worked | App successful native commit → exact Goal/version/assessment session acknowledgement → Home, GoalBrief, Company cards and child summaries | Browser version conflict → refresh → choose again → commit succeeds; dismiss receipt → choice stays visible; Company labels the earlier assessment; selector rejects a different assessment/version, closed goal and missing basis | Session UI acknowledgement only; no canonical check completion, backend reassessment or cross-session reconciliation implemented |
| See team-owned and completed work clearly | Saved brief position → Other goals / Checks met | Maya,96%,October22 checkpoint visible on Home; later October20 Acme evidence removes its intervention and puts its result in Checks met | This is authored scenario evidence; met checks do not automatically close a Goal |
| Keep preparation through context changes | Home → shared draft → detail → source → Home | Edited text and copy status persist; Escape closes source and returns source-button focus; mobile edit/copy/Escape returns original action focus | Clipboard is not a tracked handoff, delivery or reminder |
| Recover without losing independent requests | Personal read failure → DecisionRequests fallback → restore → native retry | Personal actions disappear during failure while two decision requests remain; explicit restore and Try again return the normal agenda | No production latency or outage reliability measurement |
| Count the catalog accurately | GoalHome grouped footer | Group counts now distinguished from total goals; Company browser path inspected | Grouped roots can still obscure useful supporting work |

## Verification and artifacts

- `npm run build`: TypeScript and ordinary Vite production build pass (114modules).
- `node web/scripts/check-preview-ux.mjs`: eight native-client workflow groups pass, including
  corrected decision commit, rereads, source resolution, later resolution, failed-read recovery,
  unsupported Ask and no network fallback. Zero calls/real-data writes.
- Executed React rendering/selector proof: `artifacts/founder-home-refinement-20261017-01/check-components.tsx`
  bundled with local esbuild and `NODE_PATH` pointing to the existing web dependencies. All scoped
  assertions pass, including failed-read suppression, independent interventions and matching basis.
- Updated HomeAttention regressions and added HomeRefinement tests. A bounded normal Vitest attempt
  stalled before assertions (35seconds); retain `vitest.log`. Do not count these as a passing Vitest run.
- Browser exercised the actual App, native hooks/client and synthetic simulator at1280×800 and
 390×844. Screenshots, final DOM, build/native/render receipts live in the same artifact directory.
- One browser audit control panel obscured the follow-up close target and triggered the synthetic
  failure control. The observed read failure was recovered. Audit controls must be collapsed before
  testing overlapping product controls; this is a preview harness caveat, not a successful close test.
  The later unobscured mobile Escape close and restored focus did pass.
- Initial artifact build could not resolve JSX runtime from its artifact directory. Providing the
  existing dependency directory resolved it. No package, test infrastructure or runtime policy changed.

These checks establish controlled interactions. They do not establish live-model quality, real Alpen
personal relevance, human usability-study outcomes, exhaustive accessibility/device coverage or
production operation. No scientific validation or subjective best-product claim is made.

## Lifecycle and records

Added: one explicit-link agenda function, a small session acknowledgement selector, focused tests,
this plan/report and new proof artifacts. Modified: existing Home/detail/Company components, App
success wiring and their styles. Removed: superseded Home-only CSS for duplicated context/progress.
The standalone Home decision block is replaced where goal context is available; the same existing
DecisionRequests remains intentionally active for unavailable context, independent requests and Company.
This is a required fallback with scoped proof, not a temporary migration path.

Preserved: backend API/schema/migrations/configuration, native command and read authority, existing
private draft lifetime, canonical Goal/check values, model budgets, human pauses, real Alpen database
and running5176 preview, historical failures and proofs. Production assets were built for verification;
no new static assets were copied to5176. No provider call or external message ran.

Current/journey updated; a behavioral decision records explicit grouping and acknowledgement lifetime;
learnings records populated transition testing. TODO unchanged: no new explicit postponement or
backend scope was agreed. The existing product gaps below remain candid limitations.

## Remaining product gaps

1. A real handoff/checkpoint lifecycle must relieve remembering delivery, replies and nudges.
2. Recorded decisions need durable reconciliation with refreshed assessments. This session receipt
   qualifies an earlier view; it cannot replace that core path and is lost on reload/sign-out.
3. Shared constraints need supported cross-goal explanation; grouping by name/person is insufficient.
4. Ask still lacks grounded direct navigation/action continuation. Its preview answers are authored.
5. Company grouping and actual saved-data latency still need work. Real Simanta's saved intervention
   coverage remains a separate unresolved data capability; synthetic results do not repair it.


## Follow-through — 2026-10-17

The [Ask continuity pass](ask-goal-continuity-20261017.md) adds exact-source goal navigation and a retained
answer/action round trip. This partially closes Ask continuation; it does not establish semantic
shared-constraint understanding or durable handoff/reassessment. Preserve the earlier gaps as history.
