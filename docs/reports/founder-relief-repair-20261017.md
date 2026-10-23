# Founder relief repair — 2026-10-17

## Result and scope

Repaired the presentation and interaction rules behind the ten findings in the
[founder relief audit](founder-relief-audit-20261017.md). Production React source and the fictional
Rook preview at5187 changed. Existing Alpen runtimes5176/5188, databases, workers, schemas,
permissions, budgets and human pauses did not. No paid calls or real company writes occurred.
The fictional scenario data was preserved; browser mutations were reset after qualification.

## Method

Use evidence-based principles, then verify the specific interaction. The
[CHI2019 Human-AI guidelines](https://www.microsoft.com/en-us/research/publication/guidelines-for-human-ai-interaction/)
support making capability, uncertainty, correction and consequences understandable. Their study
involved49 practitioners evaluating20 AI products; it does not prove that this product creates relief.
[Progressive disclosure](https://www.nngroup.com/articles/progressive-disclosure/) supports putting the
current task first and keeping optional detail discoverable. Apply consistency to saved state,
error prevention to unsent writing, and user control to explicit save/exit actions.

No claim of scientifically established emotional benefit: comprehension, task success and perceived
relief with actual founders still need a usability study. Geometry is a measured interface change,
not a measure of cognitive load.

## Requirement → affected paths → executed proof → limits

| Requirement / audit finding | Shared repair and affected paths | Executed proof | Remaining boundary |
| --- | --- | --- | --- |
| 1. Checks met must permit stopping | `allGoalChecksMet` → GoalBrief, App inspector and Ask shortcuts. Suppress generic generation prompts; preserve independent personal requests and native Goal status. | Actual React render: all-met, independent decision, stale/version mismatch. Browser pipeline detail: no Find next control. | Checks met does not establish canonical Goal closure or company-wide safety. |
| 2. A recorded choice must count consistently | Existing decision acknowledgements → `currentGoalConditions` → catalog counts/filters and Home categories. Suppress earlier generic follow-ups and generation. Label older Home checks; preserve independently evidenced staffing intervention. | Saved Atlas choice → receipt → detail without obsolete follow-ups → catalog Blocked excludes Atlas. Independent staffing request remains. Rendered newer assessment restores current checks. | No decision-to-condition relationship is inferred. Real backend persistence/reload was not requalified; synthetic reload resets the scenario. |
| 3. Preparation must help perform the actual task | Home/detail → shared GoalFollowUp: review begins with sources; confirmation begins with existing factual questions. Optional message preparation asks for needed context. Reuse FactualClarifications and the native API client. | Home → cited source → return; onboarding → saved answer → original attributed report. No invented date or completion. Mobile confirmation input16px, visible at y613–703. | A source saying a plan is ready is not the plan. Missing working material remains missing; no invented plan, recipient or new decision link. |
| 4. Team work must not become implied founder homework | GoalBrief explicitly distinguishes no recorded request; voluntary Next sits in a closed disclosure. Remove unsolicited check follow-up buttons in that state. Preserve owner/checkpoint in saved prose. | Render and browser retention: Maya/96%/October22 remain; no primary personal next-move panel. | No recorded request is not proof that the goal is safe. Recommendation adoption still does not deliver work. |
| 5. Home must be scannable | HomeGoalCard and GoalInterventionDetails show action + reason once. Compact overview links to other/checks-met/unknown sections, with focus transfer. Remove duplicated section heading/count and redundant mobile company-navigation link. |390×844: first heading382px vs420; Atlas907 vs1172; hiring1599 vs2102; other section1789 vs2337; checks-met2224 vs2772. Document width390, no horizontal overflow. Direct checks-met jump focuses destination. | These are layout measurements. Real task-time/comprehension improvement has not been measured. |
| 6. Unknown progress must explain actual maintenance | Existing saved refresh_state, coverage endpoint and permissions → Home coverage + GoalBrief maintenance. Expose existing refresh control when available; distinguish idle, queued, running, stopped and unavailable activity. | Render idle/pending/running/failed states and missing refresh permission. Browser saved choice shows no queued update and unavailable refresh command. | No maintenance operator was enabled or promised. Coverage/read does not itself process evidence. |
| 7. Unsent writing must not disappear silently | Existing GoalDraftProvider owns unsaved flags, beforeunload protection and sign-out confirmation. Follow-up edits/name, recommendation text, factual answers, outcome observations and Goal edits participate. Successful native save/copy clears corresponding flag. Key provider to authenticated actor/session. | Browser: edit → source/navigation → retained text; sign-out → Keep working retains; explicit discard reaches sign-in; new session has blank answer. Saved factual answer releases unsent state. Reload request with unsent text left the editor/text intact. | The browser driver exposed no beforeunload dialog; warning UI itself is not qualified. Private memory is not crash/session-expiry persistence. No browser storage was introduced. |
| 8. Wording must describe meaning and consequence | GoalFeedback effect labels, GoalBrief receipt, App Ask/inspector/record wording. Optional exploration is named accordingly. | Browser retention shows “No demonstrated benefit” alongside explanation that results are missing, not proof the review failed. Production build and source scan. | Existing outcome distinctions and native execution limits remain. |
| 9. Tools opened from a goal must match it | App scopes scenario.target_goals and delegation.target_goal_ids using exact IDs; labels context and empty results. | Retention routes and authority show no linked records instead of unrelated Atlas records. | No semantic or parent-child match inferred. Unlinked company records are not silently treated as goal records. |
| 10. Transient failure must not change identity | App retains previously authorized company/person labels only; resets on actor/session change or401/403. PersonalGoalHome accepts the retained label; failed request data stays withheld. | Browser503 retains Rook/Alex/AM, keeps independent decision request, shows retry; restore + retry recovers goals. Explicit logout clears authenticated tree. | Actor switching and401/403 identity-label paths were inspected, not separately browser fault-injected. |

## Proof inventory

`artifacts/founder-relief-repair-20261017-01/` contains:

- `build.txt`: normal TypeScript and Vite production build succeeded.
- `check-core.tsx`, `core-proof.json`: executed production selectors and actual React server rendering;
  all-met/independent request, team-owned work, saved choice/catalog filters, replacement assessment,
  preserved unrelated intervention and maintenance states.
- `vitest.txt`: a scoped45-second attempt stalled before assertions. No pass is claimed. Existing
  Vitest/jsdom infrastructure was not investigated or repaired; updated tests remain unqualified.
- Browser screenshots/snapshots: final desktop/mobile Home, mobile preparation, closure, context and
  factual receipt, decision/detail/catalog consistency, scope-empty utilities, read-failure identity,
  unsent confirmation and explicit sign-out. `mobile-metrics.json` records final geometry.
- Browser error log after final clean reload: no error entries returned.

The first attempted script used the wrong working directory and produced no artifact or application
change; it was corrected and the render proof completed. An attempted changed-decision recovery was
unnecessary because this scenario did not have its fault enabled: the native simulated commit had
already succeeded. Only the successful decision path is claimed in this pass. Earlier conflict
qualification remains in the prior audit; it is not counted as a new result.

All browser checks used the production components/hooks/client against the existing fetch simulator.
They qualify these frontend interactions, not model judgment, durable backend operation or Alpen
coverage. The real dataset may not contain an intervention, action material or a current assessment.

## Lifecycle and records

Modified existing presentation selectors, Home/detail/preparation, native reply consumers, draft
owner, utility scoping, copy and component-owned CSS; added one scoped regression file and proof
bundle. Updated affected interaction expectations. Removed duplicate compact markup/conditional
branches and duplicate visible Home headings, old imperative-as-message behavior, obsolete primary
all-met prompts, pre-decision generic actions and unrelated goal-tool records. No new schema,
migration, backend service, runtime policy, feature flag, compatibility layer or persistent store.

Historical assessments, source/decision receipts, previous reports and dirty checkout work remain.
No new architecture or cleanup was postponed. Existing shared-blocker and durable handoff deferrals
remain unchanged. Current/journey, a meaningful behavioral decision and a reusable lesson were
updated; TODO did not change because this pass introduced no new deferral or completed a tracked
backend task.
