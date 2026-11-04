# Fyralis page-by-page UX audit — 2026-10-23

## Judgment

The current product is visually restrained, but it is not consistently digestible. The largest
problem is relevance and hierarchy: broad records, repeated qualification and secondary controls
often receive as much space as the answer or action the founder came for. Hiding that material
behind a disclosure postpones the overload; it does not resolve it.

The most serious real reproduction is on the ERPC Goal. Opening **Company developments and
capabilities** renders **1,097 direct entry cards**, approximately **107,811 words** in the section's
rendered text and **204,788px** of section height at1280px width. The opening entries include
company operating arrangements, unrelated audit administration and other broad company material.
Some ERPC entries are present too. This is not a claim that every entry is irrelevant: the problem
is presenting the company's broad context as a single Goal's relevant reading burden.

The simpler direction is: show the useful conclusion first, the user's actual next action when
one exists, and evidence/details on demand. Preserve uncertainty and original sources without
repeating the same uncertainty in several forms.

## Scope and evidence

This is an expert walkthrough, not a measured usability study or a claim to have exhausted all
possible interactions. The inspected live release is `0d5ee900a4976d175df90c4ebe2f02f6fb58c1a8e4f2065bcdb077bac748e0c6`
at5176, using the original Alpen database. Real reads covered Home, the company catalog, assessed
ERPC and unassessed ASM Goals, inline explanation, original STR-4366, Updates and expanded Goal
context/history. The active-host pointer and the relevant serving functions were checked.

The same release's existing fictional Rook preview at5187 covered populated Home, requests,
factual reply/save/return, Decision choice/confirmation, next-step review, outcomes/report form,
Goal editing/creation, routes/comparison, authority, global Ask/answer/follow-up, drafts/sign-out,
login, read failure and successful retry. Its authored Ask answer is presentation evidence only.
One fictional unknown-date reply was saved. No real business contribution or choice was made.

Desktop observations use1280×720. Phone-layout observations use390×844 on the controlled preview;
they do not cover a physical device's on-screen keyboard or assistive technology. The preview's
55px synthetic banner is not product UI and is excluded from design judgments where relevant.
The temporary viewport was reset. The synthetic tab and owned preview server were closed.

Screenshots, accessibility snapshots, two small measurement receipts and the serving-code check
are in [the evidence directory](artifacts/fyralis-page-ux-audit-20261023-01/). Repeated snapshots
are supporting observations, not independent tests or evidence of lower failure incidence.

## Page and surface inventory

High means it materially interrupts understanding or creates a substantial reading burden.
Medium means avoidable effort or ambiguity. Keep means the current structure is appropriately
focused; it can retain small copy/layout improvements without redesign.

| Page or surface | Current judgment and observed evidence | Smallest useful change |
| --- | --- | --- |
| Home with personal work | **Medium.** Clear purpose and direct requests are good. Five initial Goals still form a substantial reading queue; the two-action Atlas card is appreciably larger. After saving the fictional Birch reply, Home acknowledges it and the remaining request count decreases. | Keep the personal agenda. Lead each item with its specific ask and one short reason; keep detailed progress in the Goal. Preserve independent requests. Do not invent a frontend urgency order. |
| Home without personal connections | **Medium.** Real Simanta Home offers Ask, Find a Goal and Check personal connections, but the useful saved assessments sit behind another disclosure. The founder must decide how to discover value. | Show a small, explicitly unranked set of already available saved assessments below the entry message. Keep the missing-personal-context explanation short. Do not imply nothing is happening at the company. |
| Company Goals | **High on phone, medium on desktop.** Seven filters, zoom, search, Add Goal, record-order and coverage text precede cards. Cards repeat proposed status, progress status, two dates, check totals, verification count, prose and an action. Show more and Load more expose two pagination layers. | Keep search and a compact primary browse/filter control. Move zoom and less-used filters to existing secondary controls. Show title, one meaningful condition and one concise position per card; place dates/origin/source behind detail. Provide one visible continuation control that consumes loaded cards before requesting another page. Keep partial-coverage truth visible once. |
| Assessed Goal overview | **Medium.** Where things stand is a strong anchor. The ERPC summary packs technical mechanism, attribution, chart conflict and six unverified stages into one paragraph. Check totals repeat below, and No request for you adds another full block. | Structure the saved position as a short conclusion plus its material uncertainty. Put actual personal input immediately after it when present. Make no-personal-request reassurance a quiet line. Keep exact checks accessible without repeating totals in several places. |
| Goal without an assessment | **Medium.** The real ASM page truthfully says Assessment queued. Explain more opens a message that no fuller assessment exists, followed by another invitation to ask. | Keep the truthful queue state. When no saved explanation exists, name the action Ask about this Goal; make the existing Goal statement/source accessible directly. Do not generate automatically just because the page opened. |
| Explain more / inline Goal conversation | **Keep the inline expansion; medium content issue.** It stays in place and has a real follow-up field. ERPC expands to four dense cited paragraphs before the composer. The controlled Atlas explanation repeats its short overview verbatim. | Preserve this interaction. Start with the simplest useful explanation, avoid duplicating an identical saved summary, and put deeper technical detail behind a named expansion when suitable saved structure exists. Keep material conflict/uncertainty in the visible explanation. |
| Goal checks, work, relationships and history | **Medium.** Several separately named disclosures require the founder to distinguish Work coverage, Recorded work, Connected evidence/State, Sources/update details, other context and history. | Group existing secondary records by the question they answer: work, related Goals, evidence/history. Retain independent data and authorities; consolidate presentation and repeated notices. Avoid another navigation layer around every field. |
| Goal company developments/capabilities | **High; first repair priority.** Real ERPC produces1,097 entry cards and a roughly205,000px section. The shared company owner brings in broad context, and the consumer renders all returned entries. | First enforce relevance to this Goal using existing admitted Goal-impact/evidence connections. Keep broader company context an explicit separate exploration. Then provide bounded entry-level continuation and search, with truthful coverage. Merely showing the first few unrelated company records would leave the core problem. |
| Optional next-step review | **High.** The controlled retention Goal repeats the recommendation twice and repeats its position/no-intervention prose. Close review and Reconsider next move are dark buttons; Adopt recommendation is visually secondary. | Present one recommendation, one reason and the effect of adopting it. Make the actual commit the primary action at the appropriate confirmation stage. Keep close/reconsider secondary. Reuse the existing native recommendation/confirmation path. |
| Global Ask composer | **High.** Goal scope is clear, and one input accepts mixed intents. Four shortcuts compete with Send; on phone, previous-answer quotation plus controls consume almost the whole screen. | Keep one composer and explicit scope. Remove redundant navigation/pin/Next shortcuts from its default view. Collapse long quoted context while keeping it reviewable. Keep Send and stop/retry as the relevant actions. |
| Ask answer and follow-up | **High.** The global journey is modal composer → separate answer page → another modal for follow-up, with the previous answer copied into a context box. This adds a mode change to each turn. Inline Goal Ask already demonstrates a calmer pattern. | Reuse the inline conversation and cited-answer components on the result surface. Keep a persistent follow-up input below the answer and preserve turns/place. Keep fuller coverage and supporting source lists secondary. Do not add another model stage to summarize an answer just for layout. |
| Original source | **High.** Real STR-4366 opens under the generic heading Ticket. Project/reporter identifier/type/status/priority consume the first source screen; Jira markup is raw. The user must find why the citation matters. | Lead with a recognizable title/identifier/date. Show a precisely linked supporting passage when one exists; otherwise clearly open the full source without claiming a precise match. Put structured metadata behind Source details, and offer safe formatting plus exact original text. Preserve provenance/access checks and source-context Ask. |
| Company Updates | **High.** Real headlines repeatedly say OL or Blockscout. Some Goal updates say only that the record changed. Dates are recorded dates for older source events. Two reads initially show Goal updates, then replace the first visible items with developments. On phone a modal and nested card padding leave a narrow reading column. | Use a normal reading destination for the feed. Lead with the actual supported development, its occurrence/recording distinction and why it matters when established. Reuse a saved concise summary; do not fabricate a headline or impact from an object name. Demote generic record-change notices to activity/history. Preserve the reader's position when more items arrive. |
| Decision inbox and decision detail | **Mostly keep.** The detail clearly presents a question, constraints, two choices and a separate confirmation. The inbox repeats Decision requests / Needs your decision and the same generic Your input line per card. | Retain the choice/confirmation contract. Remove redundant headings/instructions in the inbox. Surface trade-offs only when the native record actually supplies them. |
| Contextual request / factual reply | **Mostly keep; medium secondary clutter.** Factual input is one question and one field; it permits unknown answers. Request detail provides source context and a missing-material route. Generic Done, Draft a message and Open Goal context add secondary choices to an already focused task. | Keep the direct answer/action. Use one clear finish acknowledgement and make ancillary draft/navigation tools secondary. Review requests should show the required material or state exactly what is missing. Source evidence of an ask is not necessarily the material needed to perform it. |
| Outcomes / report observation | **Medium.** The retention example says Still observing, no later results, available records do not support benefit, and Benefit not established, then adds the next evidence/checkpoint. The report form is appropriately one field. | One outcome statement, one meaningful uncertainty and the next checkpoint; put fuller attribution/execution detail behind evidence. Preserve the simple contextual observation form and existing report lineage. |
| Add/Edit Goal | **Keep.** Editing is one field. Creation adds the authorized owner selector. It is substantially simpler than the reading surfaces. | Retain the structure. When only one owner is permitted, a simple owner label can replace an unnecessary choice. Preserve attribution and the distinction between saving a statement and assessing progress. |
| Route proposals | **Medium.** The initial card offers Accept route before showing the comparison. The confirmation then supplies Current/Proposed effects and keeps commit separate. | Lead with Review proposed route, reuse the existing comparison, and put Accept at the actual confirmation. No new planning subsystem is needed. |
| Delegated authority | **Medium.** The basic grant is compact, but generic decision authority, raw timestamp strings and a cramped Proposed marker are harder to scan than who can do what. | Lead with person, permitted action, Goal scope and expiry; put exact timestamps/record status below. Preserve explicit acceptance and all native restrictions. |
| Unsent writing and sign-out | **Medium recovery, keep exit protection.** Writing survives movement and sign-out warns clearly. The recovery card says Ask Fyralis message, shows a large read-only field and offers copy/view/discard, but no direct Resume Ask action or descriptive Goal heading. | Reuse the existing draft key/context to resume the original composer directly. Show a compact preview with its Goal/context; exact text and copy stay available. Retain explicit discard and same-person scope. |
| Session entry, loading and errors | **Mostly keep.** Controlled protected entry is one field; real local5176 still opens directly. Home read failure preserves independent Decisions and offers a retry; recovery restores the agenda. Some read failures are explained below the remaining content, where the scope change is easy to miss. | State the affected scope once near the section heading, preserve valid work and give one relevant retry. Keep local-access behavior unchanged. Broader native failure incidence and physical-device keyboard behavior are not qualified by this walkthrough. |

## Root causes and affected boundaries

### 1. Goal context confuses shared ownership with relevance

The serving `ProductGoalService.context` path (the `context` method in
`src/fyralis/product/goals.py:1719`) builds targets from the Goal owner, grounded objects and
contextual objects. A company owner is a very broad target. The limit20 is an **object-target**
limit. Each selected object's entries remain unbounded: `_state_changes(..., limit=None)` returns
them, including entries without a Goal impact. The GoalContext component in
`web/src/app/GoalFeedback.tsx:793` maps every returned entry into a full article. The paginated
client therefore does not create a small human-readable page of entries.

The two native functions and GoalFeedback were compared to the actual serving runtime and match
the inspected source. See `serving-code-boundary.json` and `41-alpen-context-metrics.json`.
The development fixture's impact-filtered state is smaller and did not expose this real scale.
The separately authored controlled preview is not proof of the native selection boundary.

Repair should reuse `_state_goal_impacts` and admitted supporting connections to establish direct
relevance; it must not equate sharing a company or a broad object with affecting the Goal. Broader
context still has value, but belongs in an explicitly broader exploration with proper entry
continuation. Do not silently discard material while claiming complete coverage.

### 2. Screens accumulate fields instead of presenting a clear narrative

`GoalHome`, `GoalBrief`, `GoalFeedback` and the utility branches of `App` each render useful facts,
qualifications and actions. Their combination repeats position, progress and negative assurance.
The previous overload lesson already says one visible confirmation and one answer path; it must
also hold at realistic scale and in expanded states. A functional input, preserved draft or
successful native response does not prove comprehension.

Use existing saved brief/title/summary and structured uncertainty. Consolidate layout before
changing prompts or schemas. Where prose itself lacks a supported concise summary, record that
content-contract requirement explicitly; CSS ellipsis and a new UI inference call are not a deep fix.

### 3. Reading and acting use inconsistent containers and emphasis

Inline Goal Ask, global modal Ask, separate Ask results and modal Updates make the founder switch
interaction models. Primary button styling does not consistently identify the useful next action.
Reuse GoalConversation/CitedAnswer, the existing draft/ReadingContext and native confirmed actions.
Everyday reading deserves page space; dialogs suit bounded edits and explicit choices. This is a
presentation direction, not authorization to change command authority or activate execution work.

## Recommended implementation order and acceptance gates

1. **Repair Goal-context relevance and bound expanded reading.** Reproduce the real ERPC owner
   case, a directly supported impact, an unassessed Goal, denied sources and entry continuation.
   Assert authorized relevant entries are accessible, unrelated owner entries are not implicitly
   presented as Goal context, and complete/partial coverage stays truthful. A first-N slice alone
   cannot pass this gate.
2. **Remove repeated presentation and correct action hierarchy.** Reuse current summaries,
   checks and command forms. Render the same facts once in the overview; preserve independent
   personal requests, uncertainty, source access, adoption confirmation and saved-reply recovery.
   Compare desktop and phone screenshots on assessed, unassessed, stale and multiple-action Goals.
3. **Unify the reading/conversation experience.** Reuse the inline interaction on Ask results;
   retain writing, scope, quiet completion, citations, retry and access withdrawal. Follow-up must
   not require another modal. Recovery must return directly to the intended composer.
4. **Make Updates an actual digest.** Use supported development summaries and meaningful dates,
   demote record-only notices, preserve position during asynchronous arrivals, and retain loaded
   search/coverage truth and evidence-based Goal links. Do not imply event freshness from ingestion.
5. **Reduce catalog/phone chrome and polish secondary records.** Keep search/browse prominent,
   hide advanced controls until useful, and preserve access to sign-out and unsent writing through
   a compact account/recovery entry. Verify the first useful Goal/action is reachable without
   navigating a screen of controls. Test an actual phone keyboard before a mobile-ready claim.

All of these are recommendations from the audit. No redesign or backend repair is implemented
by this report. They can be delivered in the existing components; no new product schema, model
stage, duplicate Ask architecture or background process is proposed.

## Requirement → affected paths → executed proof → gaps

| Requirement | Affected paths | Executed evidence | Remaining gap |
| --- | --- | --- | --- |
| Digestible initial and expanded pages | App, PersonalGoalHome, GoalHome, GoalBrief, GoalConversation, GoalFeedback, GoalUpdates, source drawer and existing styles | Actual Alpen Home/catalog/assessed and unassessed Goals/explanation/source/Updates/context; controlled rich content; desktop and phone snapshots | The findings above remain to implement; founder comprehension has not been measured. |
| Intuitive action and recovery | Existing Decision/request/Next/outcome/editor/route/delegation/draft/session consumers | Controlled choice→confirmation; factual answer→save→Home receipt; source/context navigation; Ask→answer→follow-up; draft/exit protection; read failure→retry→restored agenda; Escape closes Decision inbox | Controlled success is not native command qualification or production reliability. No real write or new live answer was requested. |
| Preserve live records, ledgers and operating state | Original5176/Alpen DB, inference and embedding ledgers, existing host/runtime/pause policy | Read-only real browser use; no real command submitted. Ledger counters remain20 inference calls and6 embedding calls/5195 input bytes, matching the opening host receipt. No release restart, migration, copy or worker activation | No new database-wide hash campaign was run for this read-only audit. Other tasks' concurrent source changes are outside this audit. |

Added: this report and local audit evidence. Modified: current-position/journey documentation only.
Preserved: live frontend/backend/assets, company records, budgets, receipts, original sources,
human pauses and unrelated in-progress work. Removed: no application capability or historical
record. The audit-owned synthetic host/tab and temporary viewport were cleaned up. Application
tests were not rerun because executable behavior did not change; scoped documentation/receipt
checks are the appropriate gate. Existing decisions/learnings/TODO remain unchanged: the prior
overload lesson applies, and these proposed changes have not been agreed as an implementation or
deferral.
