# Founder goal browsing and focus — 2026-10-14

The user asks for a deep frontend refinement. The violated requirement is that a founder can
find a goal, understand its known position and useful next step, inspect evidence and return
without losing context. Existing Alpen records are the content authority.

## Observed failures

The read-only Alpen browser opens to an unprepared personal view with only Check again. Company
exploration still uses a second spatial layout: 40 goals overlap in twelve fixed positions,
39 carry attention emphasis, and ordinary wheel scrolling changes zoom. The empty Waiting rail
consumes space. Goal detail declares "Not assessed yet" while its request is still loading and
repeats missing information in four panels. Source drawers do not manage keyboard focus; personal
and source Escape handlers can dismiss two layers. The compact company cards already exist but
are not the company exploration path.

## Small executable change and lifecycle

- Modify App, GoalHome and local UI state: company exploration uses the existing card grid;
  clearer Your goals / Company goals navigation, persistent browse state, explicit available
  filters, and a readable full-width focus with return focus. Preserve server priority order
  for personal cards and preserve and label company catalog order.
- Modify GoalBrief: distinct loading/error/missing/saved states, one concise missing assessment
  message, saved position then useful next move then completion detail. Permit reading an existing
  decision independently of Next freshness; commitment checks remain in the decision workflow.
- Modify PersonalGoalHome: an actionable route to company goals when personalization is absent,
  explicit no-match/empty states and accessible layered source inspection.
- Add a small shared dialog focus hook for the affected source, detail, Ask, decision and utility dialog paths.
- Retire/delete the spatial layout, pan/wheel zoom, its obsolete controls/state/styles and their
  tests. Replace affected assertions with card/filter/return/loading/source workflows.
- Preserve real data, product/API contracts, authorization, source reads, saved assessments,
  priority semantics, historical receipts and migrations. No backend, schema, migration,
  configuration, paid inference, worker or paused-run changes. No compatibility path or flag.
- Update current/journey and the material navigation decision; document proof and remaining
  data limitations. No TODO change unless new deferral is explicitly agreed.

## Affected paths and proof

Existing company/cards and personal-goals readers → useProductData → GoalHome/PersonalGoalHome →
selected Goal focus → GoalBrief → original source drawer → return to same cards. Waiting actions
continue to the existing decision workflow. Ask navigation and Goal pinning still target the same
Goal IDs. Test these frontend boundaries with existing controlled data; typecheck, format/build,
then inspect actual read-only Alpen browsing, loading, source and return at desktop/mobile sizes.
No backend suites are needed because transport/authority/publication contracts are unchanged.

This improves interaction and honesty; it cannot manufacture missing Simanta relevance, priority,
progress or recommendation records. Live semantic completeness and production operation remain
unproved. Retain the earlier core-stage reassessment as separate work, outside this frontend task.

Execution and limitations: [closeout report](../reports/founder-frontend-flow-20261014.md).

## Authorized follow-through — founder responsibility and closure

The user authorizes fixing the interaction audit's issues. Requirement: understand the known
goal position, see whether and how involvement helps, act deliberately and leave with an honest
record of what happened. Fix the frontend's responsibility boundary rather than manufacture
missing semantic understanding.

Lifecycle before implementation:
- Modify the existing personal fallback, goal cards/brief, action confirmations, updates and
  navigation. Add goal-scoped follow-up drafting and visible decision receipts using saved facts.
- Retire raw company-State trajectory from the goal-progress presentation and duplicate Next/
  condition panels. Preserve explicit secondary company-record inspection and authorized sources.
- Retire the unbounded notification list/badge and misleading Choose route/Delegate labels;
  preserve the same authorized record transitions with accurate labels.
- Modify shared goal-family matching so card and detail surface the same saved decision.
- Add URL-backed goal/view navigation and scoped regression checks. Preserve current goal IDs,
  personal server ranking, command authority, freshness/admission controls and actual data.
- Runtime paths affected: existing product reads→React cards/focus/context; Waiting→decision
  commitment→receipt; material changes→grouped goal updates; dialog focus and browser history.
- No backend writer, schema, migration, model invocation, new dependency, budget, continuation or
  paused run changes. Semantic relevance/priority/ownership cannot be inferred by these UI edits.
  API contracts and durable command results remain authoritative. No compatibility flag or second
  frontend architecture is introduced; unused superseded presentation is removed now.

Verification: scoped type/build and regression checks for these changed boundaries, followed by
actual read-only Alpen browsing and existing fixture actions. Prove positive action/return paths
as well as stale rejection, including parent decision access, completed decision feedback,
follow-up copying, bounded updates/context and URL reload/Back. Do not trigger paid generation or
real company writes to qualify UI behavior. Record remaining semantic/delivery limits honestly.

Execution correction: the initially considered bounded object-record excerpt still required the
expensive, non-goal-specific snapshot. Remove that browser request and its hook/client method
entirely. Goal detail uses shared saved assessments, explicitly recorded Goal connections,
work history and authorized original sources. Preserve the backend full-context endpoint and
historical trajectory model/fixtures for their other consumers; do not substitute object history
for Goal progress. No temporary object-excerpt component remains.


## Keep digging — continuity and independent actions

Observed/source-confirmed requirement failures: an unfinished follow-up disappears on leaving a
Goal; company refresh publishes a first-page prefix over the previous visible catalog; pagination
ignores cancellation; a directly opened assessed Goal can disappear when returning to a catalog
still loading; independent decisions disappear behind assessment loading/error; recommendation
review presents several competing operations. Ask result context also follows the currently
selected Goal rather than its saved response and can cover a newly selected view.

Lifecycle before this follow-through:
- Add authenticated-session memory for user-edited follow-up/recommendation drafts, scoped to
  their saved Goal/assessment/recommendation basis. Clear on authenticated app unmount. No browser
  persistence, ownership inference, message delivery or canonical company writes.
- Modify API pagination + company hook: consume cancellation; stream only the first read and
  atomically replace an existing catalog on refresh. Preserve frozen cursors/batch size and
  the current complete snapshot until a successful replacement. No backend contract change.
- Modify App/cards to retain one authorized last-opened Goal link during incomplete initial
  loading, distinct from ranked catalog membership. Clear that link on a failed read; preserve
  filters/search and catalog authority. Distinguish initial pagination from refresh copy.
- Modify GoalBrief to preserve independent recorded decision access in pending/error states,
  and make recommendation review the entry to confirmation/drafting/reconsideration. Preserve
  freshness, server admission, explicit confirmation and receipts.
- Modify Ask result lifetime/context across navigation, and expose company-update read failure
  rather than an empty success state. Retire obsolete focus-context query invalidations.
- Add scoped regression checks for navigation/draft recovery, cancelled pagination/retry,
  refresh continuity, slow/failed assessment decision access and Ask view changes.
- Preserve all original data, IDs, priorities, source authorization, schemas, migrations,
  configuration, backend workers, spending guards, historical artifacts and human pauses.
  No second runtime/compatibility flag; no backend model calls or real command mutations.

Prove through scoped TypeScript/build and relevant checks plus actual Alpen reads and explicitly
fictional UI actions. Vitest was previously stalled; do not turn unrelated runner repair into
this task or claim an uncompleted test gate passed. Browser controls may supplement but do not
establish backend semantic completeness, mobile behavior or production reliability.


Continuity execution: implemented the listed frontend/read-client paths without backend contract
or canonical-data changes. Remove both retired focus-context invalidations. TypeScript/build and
native API cancellation/retry checks pass; actual Alpen draft recovery and controlled full-App/
hook action-return checks pass. Retain the stalled 45-second Vitest log as an unverified gate.
Current/journey/report/README/decision/reusable lesson updated; TODO unchanged because no new
postponement or resumption was agreed. No temporary compatibility path or product flag remains.


## Keep going — clear action results and recoverable reads

Requirement: a founder can tell whether an action succeeded, correct an expected conflict directly,
and trust that displayed details/actions belong to the current successfully read goal or decision.
Source inventory finds pin state selected from the first attention entry, pin writes removing all
attention for a goal, pin failure hidden in collapsed details, unscoped recommendation mutation
errors, decision conflict feedback requiring manual reopen, Cancel focusing the first option,
and failed query results retaining visible cached sources/decisions/goal details. Card assessment
labels/citations also use unmatched Goal versions, and personal next-step text precedes the title.

Lifecycle before changes:
- Modify App pin state and adjacent pending/success/error feedback, including Ask confirmation;
  modify the existing cache update to preserve non-pin attention. Keep the same server command,
  CSRF/authority and canonical result. No optimistic success or inferred saved pin.
- Modify decision read/confirmation/retry: direct refresh after conflict, clear previous selection
  when the read version changes, disable stale confirmation during failure/reload and restore the
  actual chosen option on Cancel. Existing explicit commit and backend admission remain intact.
- Add one small common successful-read projection gate for personal, Waiting, focus, evidence,
  decision, outcome, route and authority hooks. Inventory their App/cards/brief/source/utility
  consumers; hide failed cached data consistently. Preserve company's explicitly labelled retained
  snapshot during network refresh errors and its denied-read gate; preserve session handling.
  Add direct Retry at the affected unavailable reader surfaces. No provider policy change.
- Scope Next/accept/refresh feedback to its actual Goal; do not carry one goal's failure into
  another. Retire duplicate hidden mutation messages. Correct mismatched assessment display/source
  use in cards, and show a goal title before its personal recommendation.
- Add targeted regression checks and controlled full-App failure→retry→success workflows, including
  a decision conflict followed by a changed valid choice and successful native commit response.
  Keep failed attempts as evidence. No live model calls or real company mutations for UX proof.
- Preserve backend schemas/migrations, APIs, paid allowances, source facts, personal rank/semantics,
  paused runs, prior proof and unrelated dirty files. No new dependency, flag or compatibility path.
  Update current/journey/report and material decision/reusable lesson; TODO only if agreed work changes.

Verification scope: type/build/format; actual Alpen reads; controlled API/native frontend hooks for
pin failure/correction, mixed attention, read failure/cache hiding/retry, decision conflict/correction,
Cancel focus and cross-goal feedback. Existing Vitest startup repeatedly stalled, so do not spend
another broad attempt or fix unrelated infrastructure; identify executed browser/direct assertions
and leave the automated gate unverified unless an actual scoped run completes.


Decision-source inspection found existing basis_evidence_ids are saved but inaccessible inside the
workspace. Show those existing authorized source links beside the request, using the same layered
source drawer and focus return. No new evidence or reasoning is generated. Include decision→source
→failed read→Retry→source→return-to-decision in the scoped successful workflow proof.


The native Retry check reveals focus falls to the page when its button disappears on success;
a nested source's previous decision-source button can also disappear after a failed decision read.
Extend the existing dialog focus hook with a captured connected parent-panel fallback and return
successful source/decision Retry to its same panel. Key those two panels by their read identity so
an older request cannot focus a newly opened different panel. Verify actual failed-read correction
and layered source→decision return; preserve Escape ownership and ordinary control return.


Action/recovery execution: implemented the scoped paths, including all eight failed-detail-read
consumers, explicit pin source/cache ownership, native decision correction, saved basis sources,
scoped feedback and read-identity focus return. Controlled full-App/native-client positive recovery
and late-response checks pass; TypeScript/production build pass. Preserve the unverified Vitest
gate. Record proof/gaps in current/journey/report and the material read/command decision/reusable
lesson. No new TODO agreement, compatibility path, backend change, paid call or held-run action.


## 2026-10-17 — Continue across the whole founder experience

Requirement: retain useful context while navigating, distinguish personal responsibility from
company uncertainty, and let a founder move from a specific unresolved condition to a useful
check-in without remembering and re-entering its context. Existing saved facts remain authoritative.

Fresh read-only Alpen use reproduces a blank personal fallback, multi-minute incremental catalog
loading, saved card progress disappearing into a detail skeleton, a declared extracted goal labelled
Proposed, and a detached generic follow-up above a duplicated completion/blocker presentation.
Source inspection also finds company updates do not enable their company read from a populated
personal Home, and failed personal reads prevent independent company context from loading.

Lifecycle before implementation:
- Modify existing App read enablement and Ask scope label; independent company updates/context
  load when requested even if personal data is populated or unavailable.
- Modify existing GoalHome filtering to expose actual recorded decision relationships, retaining
  server order, explicit partial coverage, empty/loading/error states and URL restoration.
- Modify PersonalGoalHome to lead with a compact coverage notice and available independent
  requests, pins and assessed company goals, without claiming they are personal priorities.
- Modify GoalBrief to keep a matching saved card assessment readable while detail loads; withhold
  detail-dependent actions until that read succeeds. Preserve failed-read hiding and version checks.
  Correct declared/proposed copy using standing. Consolidate completion checks, place unresolved
  conditions first and let each open the existing follow-up with its exact condition selected.
- Modify GoalFollowUp only for explicit condition selection/focus and accurate copy feedback.
  Preserve session drafts, edits per condition, chosen recipient and no-send semantics.
- Retire duplicated condition/blocker explanations and the detached follow-up placement. Keep
  historical receipts, original goal/source inspection, decisions, current recommendation admission,
  recorded work and existing routes. No compatibility flag, dependency or second implementation.
- No backend contract, schema, migration, provider, configuration, spending limit or held-run
  changes. Catalog latency and missing semantic assessments/relevance remain separately measured
  limitations; these frontend changes cannot establish them.

Proof: scoped TypeScript/build/format, focused executable checks and full-App controlled positive
flows (slow overview -> detail; failed read -> retry; condition -> edited draft -> source -> return;
child decision filter -> review; populated personal Home -> updates), plus actual Alpen browsing.
Use existing real reads or explicitly fictional existing fixtures. No new model calls or company
commands. Do not rerun the unrelated stalled Vitest infrastructure for reassurance.

Live verification amendment: the actual saved audit Focus returns HTTP 200 with 40,791 bytes in
21.44 seconds; the frontend aborts the same route at 15 seconds, causing repeated failure/retry.
The core path reauthorizes the saved assessment and Next plus history/graph; no model is invoked.
Change only the client read deadline to a bounded 45 seconds and its existing deadline regression.
Preserve saved-overview rendering, failure hiding, source authority and backend guards. This fixes
a client deadline that rejects an evidenced successful read; it does not claim to make backend
reads fast. Verify the real browser completes, with no model call or backend runtime change.
The native success timing/response are preserved in the current UX artifact bundle.

Execution: the listed frontend changes, bounded client deadline correction and failed-retry
fallback suppression are implemented. Controlled native-App correction/action flows, actual Alpen
audit/source flow,390 px checks and final type/build pass. Retain the selected Vitest timeout as
unverified. No new backend contract, model call, company mutation, human-pause or budget change.
See [the dated report](../reports/founder-ux-20261017.md) for proof and unresolved value gaps.


## 2026-10-17 — Immediate attention, confirmed blockers and next action

Requirement: on entry a founder can see recorded requests, locate actual blocked goals and
understand the useful next interaction without opening every record. Actual Alpen Home currently
puts a large missing-personalization notice above useful context; cards hide condition labels,
and no blocker/verification filter exists. Current unknown conditions are not confirmed blockers.

Lifecycle before implementation:
- Modify existing Home, goal cards, Goal brief and decision-request surfaces. Add shared request
  presentation and a small version/freshness-checked condition selector used by card filters and
  readouts. Show direct saved requests even when personal relevance/catalog reads are incomplete.
- Add Blocked and Needs verification filters, keeping recorded order and existing URL restoration.
  These select exact assessed goals; do not infer parent blockage, urgency or personal assignment.
- Surface the recorded blocking condition on cards and provide direct navigation to the checks
  in the brief. Put blocked checks first; preserve original source and condition follow-up paths.
- Reduce the empty-personalization notice and show available company assessment status/action
  beside its existing summary. Preserve explicit coverage and independent error/retry states.
- Retire duplicated request renderers/boilerplate superseded by shared presentation; preserve
  native decision commit, source authority, draft lifetime and stale/read-failure gates.
- Affected producers are existing Waiting, personal-core/current-priority and company Goal/Gap
  projections. Consumers are Home/cards, goal focus, decision workspace and follow-up/source panels.
  No backend, API contract, schema, migration, configuration, new dependency, worker, paid call,
  budget or human-pause change. No compatibility flag or second architecture. Preserve receipts.
- Scoped positive/recovery proof: requests visible independently, blocked versus unknown/stale/
  mismatched/closed filtering, card → checks → source/follow-up, URL return, partial/failed read,
  desktop and narrow layout, type/build. Use labelled existing fixtures and actual Alpen reads.
  Vitest startup remains a separate unverified gate; no infrastructure repair.


Attention follow-through executed with frontend-only changes and the documented authority limits.
Replace duplicate request renderers and bound card/request summaries while preserving full access.
Final type/build/style, direct selector checks and actual/controlled browser paths pass; Vitest is
unverified after a bounded startup stall. Preserve the same preview process, ledger, paused runs and
backend. See [proof and remaining gaps](../reports/founder-attention-20261017.md).


## 2026-10-17 — Home should present the intervention, not require discovery

The user rejects the remaining hunt through goals. Requirement: Home itself states what input is
needed, the goal affected, why the person is connected, what is blocked/unknown, and an available
next interaction. Filters alone do not satisfy this. The first useful unit is a concrete action
within a goal, supported by existing evidence; goal browsing is secondary.

Inventory: authorized Waiting requests and blocking_goal_ids; personal core Goal/Gap/Next and
relevance; current saved personal cards with rank/relationship/next and source support; company
Goal/Gap pages for clearly labelled fallback. Existing source reads, decision commit, draft storage
and GoalFocus remain authoritative. Saved personal review reauthorizes input and reports freshness.

Lifecycle before implementation:
- Replace PersonalGoalHome's catalog-first branch and passive assessment fallback with a bounded
  Home action surface: independent requests first, then goal-linked blockers, saved next moves and
  confirmation checks. Show saved relationship, goal, reason, source date and direct action together.
- Add a small pure selector for eligible current personal/company records. Preserve saved rank;
  use explicit sections when there is no rank, without manufacturing urgency, ownership or impact.
  Missing personal links remain explicit; fallback company checks are never called assignments.
- Narrow GoalFollowUp's input from an entire Focus to its actually required Goal + Gap. Reuse the
  exact session/basis-scoped drafting implementation from Home and detail. Add an ephemeral Home
  follow-up dialog bound to current authorized record IDs, never a copied stale record. Hide it on
  failed/revoked/changed input; preserve edits across navigation on the same saved basis.
- Add recorded affected-goal context to request presentation. Keep existing authority and explicit
  confirmation for decisions/Next; expose existing next guidance on Home without a new model call.
- Retire personal ranking/next presentation from the company catalog once Home owns it. Preserve
  company search/grouping/filter/zoom, all linked-goal access in secondary Home context, source
  inspection, history, historical receipts, drafts and URL-backed goal navigation.
- Modify only frontend composition, types at the component boundary, styles and scoped tests.
  No backend/API/schema/migration/configuration/dependency/model spending/worker/paused-run change.
  No compatibility flag, new durable object, background process or personal repair pipeline.
- Proof: positive Home → exact follow-up/source/decision/goal flows; ranked, blocked, unknown,
  stale, mismatched, closed and unlinked cases; failure → actionable retry → success; draft recovery;
  partial/no personal coverage; desktop/390px; actual Alpen read-only flow. Keep known Vitest startup
  failure separate and do not repair its infrastructure or repeat broad suites.


Home implementation now uses the shared Goal+Gap draft and retires the personal catalog mode.
During verification, reject goal-ID-based suppression of checks: a linked decision does not prove
it covers every blocker. Separate personal-next provenance from mere priority-card presence.
Positive/recovery and mobile native-client browser flows, selectors and type/build pass; Vitest
remains unverified without another stalled infrastructure attempt. Publish only existing-preview
static assets; preserve original runtime/ledger. See the [Home report](../reports/founder-home-actions-20261017.md).

## 2026-10-17 — Reduce hidden work and preserve action continuity

Requirement: scanning Home and moving into a goal must keep useful action apparent and available;
a simple check-in should not require assembling a long message or completing unnecessary fields.
Observed: Home's select hides all but one check; initial GoalBrief shows a current saved Gap but
withholds its follow-up until the unrelated richer Focus finishes; the draft repeats a long status
paragraph and requires a named recipient even though its only effect is private clipboard copy.
A complete catalog background refresh also says remaining goals are loading after pagination ends.

Lifecycle and affected paths before implementation:
- Replace HomeGoalCard's selected-check dropdown with a bounded, visible list of exact unresolved
  checks and per-check follow-up. Keep each source/summary in an adjacent expandable row, counts
  of confirmed/remaining checks, all-check access, exact status and saved ordering.
- Modify the shared GoalFollowUp presentation/template in Home and detail: short editable question,
  optional name, dated saved context/source accessible separately, clear copy-only feedback. Copying
  an unnamed private draft does not send a message or create a company assignment. Existing native
  admission/authority and external communication requirements remain unchanged.
- Use the already allowed matching initial Gap to offer follow-up in GoalBrief. Preserve failed-read
  hiding through retry and version/assessment draft identity; richer Next arrival must not collapse
  a draft being edited. All Home/GoalBrief callers share the same component and session draft map.
- Fix Home's remaining-pages status to depend on an actual remaining cursor, not any background read.
- Retire the Home check select and its CSS. No backend/API/schema/migration/configuration/dependency,
  persistent draft, provider, budget, worker or pause change. Preserve all historical receipts.
- Scoped proof: scan→exact check→short draft→edit/copy/source; initial held Focus→draft→Focus success
  without losing edits; failure→hidden draft→explicit retry→success; absent/optional recipient and
  copy failure correction; saved basis and closed-goal gates; desktop/mobile; actual Alpen reads.
  Preserve known Vitest limitation rather than repairing unrelated runner infrastructure.


The quality pass implements the scoped replacement above. Optional customization now stays in a
collapsed control, while the message itself is immediately editable and copyable. Controlled native
browser paths prove continuity across initial load, success, failure, explicit retry and nested source
inspection. Component/type/build/style checks pass; Vitest remains unverified. See the
[report and remaining limits](../reports/founder-flow-quality-20261017.md).
