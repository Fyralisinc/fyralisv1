# Goal cohesion — 2026-11-03

The founder identifies two questions with separate inputs and two lists to mentally join. Replace
that composition in the real App: one contextual sticky Ask, and one thread per remaining check
with its exact recorded personal request. Impeccable, Product Design and UX Audit informed this
scoped implementation. Strict full UX Audit remains **Incomplete**; the targeted change is not a
claim of founder comprehension, live-model quality or production readiness.

## Requirement → affected paths → proof

| Requirement | Producers, consumers and active wiring | Implemented behavior and proof |
| --- | --- | --- |
| One recognizable Ask entry in expanded Goal | App foreground/scope selection → existing global Ask composer/result; GoalBrief → GoalConversation → private GoalDraftProvider and native useAsk(scope) | Retire the inline Ask trigger/form/selection bubble. The dock names the Goal and aligns to its working width. New questions retain the full Ask result renderer. Genuine earlier local drafts/history/pending receipts continue in that same dock. Source-context handoff and explicit recovery preserve custody. Three new App regressions cover sole entry, contextual send/follow-up, selected passage plus existing draft and exact blocker action. |
| No mental joining of blocker and personal responsibility | current-version Gap conditions → personalInterventions(condition ID) → GoalBrief thread → GoalInterventionDetails → exact GoalFollowUp | Put a factual check, its status, Your input, the recorded request and its native review action together. Current blocked personal requests get Review blocker; an unassigned blocker opens its own reason/source disclosure. Goal-wide WaitingItem decisions have no condition ID and remain explicitly Goal-wide in the same area. Never infer a condition binding from prose. |
| Preserve independent requests and honest uncertainty | existing assessment/version/freshness/permission gates, replyRequestKey, sources, decision commit, feedback and Work | Repeated complete action wording can share a card heading; each condition/intervention reply identity remains. Existing proposed/unknown/earlier/closed/after-decision states stay qualified. No assignment is invented. Source, optional private follow-up/copy, decision correction and native Work paths remain. |
| Feedback is reachable when the composer moves | legacy native Ask controller → GoalConversation latest turn and dock feedback; global draft recovery → App focus restoration | A recovered conversation has visible checking/reply/interruption feedback and Read reply / Review interrupted reply. Explicit reveal focuses the latest turn below sticky navigation; typing does not scroll the page. Resume restores the cursor, and closing after clearing a recovered draft falls back to the sole launcher. |

## Executed proof and corrections

- Before changes: [128 path hashes](artifacts/goal-cohesion-20261103/baseline.json), full before-images
  and [checkout inventory](artifacts/goal-cohesion-20261103/checkout-status.txt). The two new initial
  regressions failed in [cohesion-before.log](artifacts/goal-cohesion-20261103/cohesion-before.log).
  No existing test declaration/file is removed. [Preservation mapping](artifacts/goal-cohesion-20261103/preservation.json)
  and [turn-only diff](artifacts/goal-cohesion-20261103/turn-changes.diff) preserve the dirty-checkout boundary.
- Test mapping: old inline follow-up cases now start from a real seeded private Goal draft through
  the dock. They retain native pending-ID recovery, two-turn context, separate next draft, passage
  selection, failed-report retry, source and permission assertions. Old overview-jump tests now open
  the actual blocker disclosure. Old split help-region tests target the combined progress region.
  Global contribution receipts remain with the retained answer, reachable from the saved-answer
  return control while assessment updates are pending/running/failed and after they complete.
- Twenty-eight directly affected App/Goal test files were exercised, including Home/Work/source/
  decision return consumers. Earlier integration runs and the correction receipts remain in the
  artifact directory. Final gate status is recorded below. No dependency, node_modules symlink,
  Vitest configuration or timeout was changed. Repeated recovery checks use scoped selectors and
  await visibility as well as focus; the native disclosure-close event order remains exercised.
- Native synthetic flow: Acme Review blocker opens the exact recovery-commitment review, including
  its authorized source; desktop and phone review controls work. Sole dock → question → answer →
  follow-up → original source → return succeeds; closing/reopening retains writing. Normal5187
  Resume conversation restores the exact draft and keyboard focus. No model or real send occurs.
- Native legacy flow: existing private writing → scroll below overview → dock send → Read reply
  → exact latest-turn focus. A declared lost-response503 → Review interrupted reply → Try again
  reads the same native request and completes with200, without another POST. The synthetic audit
  adapter explicitly stages accepted-but-lost-response and serves its saved read; this is controlled
  provider-free recovery, not live-server reliability. The preview's earlier unsupported saved-read
  path and failed attempts are retained, not promoted as successful proof.
- [Desktop nominal measurement](artifacts/goal-cohesion-20261103/desktop-metrics.json): axe violations0,
  console errors/warnings0, API5xx0, LCP676ms, CLS0.039, measured interaction40ms. The phone Ask state
  also has axe violations0 and console errors/warnings0. Native recovery has axe violations0 and
  no console errors/warnings, with only its declared503. [Receipt reuse and scan](artifacts/goal-cohesion-20261103/legacy-recovery-metrics.json).
- Responsive visual/geometry checks cover1280×720,390×844 and768×1024. At laptop height the actual44px
  Review blocker ends at613.8px, above the resting dock at621px. At phone width request/action stack
  within one card; neither becomes a separate context list. A native saved-data render exposed an
  older higher-specificity block-list rule: fixing the owning selector produces actual12px card
  gaps. [Saved Alpen tablet render](artifacts/goal-cohesion-20261103/06-saved-goal-tablet.jpg).
- Saved-data proof uses a separate GET-only proxy to frozen5176. ERPC's five unconfirmed checks,
  exact STR-4366 source disclosure and return were inspected; new sends/commands are blocked.
  This qualifies saved rendering/source access only. Restarting that disposable proxy reset its
  cookie jar while its older page remained open, producing reauthorization/cancelled reads; the
  captured saved run also has CLS0.158. Its performance gate is **not green** and no native latency
  repair is claimed. The page/proxy were retired. Original frozen hosts remain untouched.
- Independent findings critique: before Drafted3 / Kept2 / Generic0 / Duplicate1; after Drafted1 /
  Kept1 / Generic0 / Duplicate0. The after concern was the offscreen legacy reply, now covered by
  native reveal/recovery and the focused Read reply regression. Remaining full audit and participant
  gates are not represented by those counts.

## Design rationale and limits

The three concrete findings are duplicate Ask entry (interaction), separation of a condition from
its personal action (architecture/visual), and distant recovered reply feedback (feedback). Their
reproduction is respectively: open Acme and compare the body/dock; read its blocked check then locate
its action in the other column; recover a Goal conversation, scroll down and send. Before evidence:
[Acme](artifacts/goal-cohesion-20261103/01-acme-before.jpg),
[duplicate Ask](artifacts/goal-cohesion-20261103/02-duplicate-ask-before.jpg). After evidence:
[unified Goal](artifacts/goal-cohesion-20261103/03-acme-after.jpg),
[phone thread](artifacts/goal-cohesion-20261103/04-mobile-thread.jpg),
[reply reveal](artifacts/goal-cohesion-20261103/07-legacy-visible-reply.jpg).
These resolve in GoalBrief/GoalInterventionDetails, App and GoalConversation; no generic extra
findings are added to fill a Top5 list.

Co-locating check and action is informed by the spatial-contiguity experiments in
[Moreno and Mayer (1999)](https://www.davidlewisphd.com/courses/EDD8121/readings/1999-MorenoMayer.pdf).
Applying an instructional-learning result to founder work is a design inference, not measured
founder performance. A consistently identified Ask function follows
[W3C consistent identification](https://www.w3.org/WAI/WCAG22/Understanding/consistent-identification).
The purpose is to recognize one situation and its request without reconciling separate lists.

Hold this in your hands: open a Goal, scan its position, then its remaining cards. A personal request
lives with the check it advances. Read its sources or review that exact request. Ask at the same
edge whenever needed; return with context and writing intact. This interaction is demonstrated;
participant comprehension and preference still require founder use.

## Lifecycle and preservation

Added: scoped goal-cohesion.css, three integrated regressions, a standalone conversation-dock test
harness and bounded audit artifacts. Modified: four production components, affected selectors/
interaction tests, DESIGN, current position, journey, decisions and reusable learnings. Retired:
inline Goal Ask trigger/composer/selection bubble, split help column, duplicate overview blocker
jump and its unused focus refs. Preserved: all native requests/IDs, older actual private conversation
state, sources, optional work, existing data/receipts, human pauses, budgets, workers, dirty work and
user tab32. No backend contract, persistence schema, migration, configuration or dependency changes.
No temporary runtime flag, new draft store or compatibility data migration. The two controllers
remain existing owners for distinct real writing/history; they never expose two visible entries.
No explicitly deferred implementation item, so TODO is unchanged.

Owned audit5188 and GET-only5191 are retired after proof; their compact code/logs/metrics/screenshots
remain, generated bundles are removed. Ordinary5187 is refreshed from current source with a new
review tab; old user tabs are not reloaded. Frozen5176/5190 and earlier saved-read5189 remain. No DB
copy, company/model command, budget/pause change, publication or commit occurred.

Final gates: [52 acceptance checks in6 files](artifacts/goal-cohesion-20261103/acceptance.log) and
[10 final dock/focus checks](artifacts/goal-cohesion-20261103/dock-focus-final.log) pass. Together with
the unchanged passing affected gates and corrected focused receipts, all200 cases in28 directly
affected App/Goal files have passing proof. [Final TypeScript and production build](artifacts/goal-cohesion-20261103/build-final-verified.log)
pass; the existing bundle-size advisory remains. No unrelated suite was rerun. Source-only refs
retired after the earlier build do not alter behavior; the final build includes their removal.
[Owned resource retirement](artifacts/goal-cohesion-20261103/retired-resources.json) preserves compact
proof and removes generated audit bundles. Full UX Audit, the saved-data performance gate,
participant comprehension, physical-device behavior, live-model quality and production readiness
remain unqualified. The requested UI change and scoped successful interactions are complete.
