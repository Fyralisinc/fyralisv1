# Component placement and founder empathy audit — 2026-10-29

## Judgment

Fyralis has the pieces of a capable company workspace. Its next improvement should be a clearer
composition of those pieces around the user's immediate job. Today a founder must interpret the
relationship between Goal progress, a Decision, a Work wait, a follow-up request, an Ask conversation
and a saved method. Each may be correct individually, yet their combined placement adds work.

The most useful change is a consistent order: the outcome and current situation, the exact input
needed from this person, the usable result or current work, and supporting explanation/evidence.
That order must change with state: a waiting task needs its unblock form; a completed task needs
its deliverable; a review needs its material and decision. Displaying the same full receipt in every
context defeats that distinction.

The warm paper/green palette, restrained surfaces, serif display headings and compact Home cards
are a sound foundation. The visual problems are primarily hierarchy, spacing, action labels,
repetition and context. More decorative treatment would add little to the observed journeys.
These are source-backed design judgments and rendered observations, not measured claims about
every founder or proof of a globally optimal design.

## Complete component inventory and coverage

The [full component-by-component inventory](artifacts/component-placement-audit-20261029-01/component-inventory.md)
records purpose, current placement, user interaction, assessment and evidence scope for every one
of the **46 named JSX-producing components across 28 definition files**. It includes low-level
renderers and nonvisual custody, the configured-only Requests subtree, the fixture-fed finding
view, the unused GoalCheckSummary and the separate Preview shell. An AST pass found these
definitions; every definition has a reviewed annotation, source location/hash and parent usages
in `component-review.json`. `semantic-outline.txt` indexes visible copy, controls, headings and
regions. The 449 control syntax sites are not a count of simultaneously visible controls.

The two entries are `web/src/main.tsx` and `web/src/preview/main.tsx`. The normal entry provides
React, QueryClient, Router and App; App supplies session gating and actor-scoped private drafts.
The preview entry supplies fictional responses around the same product components. It is not a
second production product. Styling was traced through the shared tokens and owning component
styles, including later cascade overrides. Source presence, conditional reachability, rendered
placement and successful native execution are different evidence levels in this inventory.

The native scene supplies six Goals, two Decisions, four Work records and twenty files. The
separate frontend preview supplies richer personal requests, outcome observation, route comparison
and authority presentation. This pass inspected 18 recorded browser checkpoints on desktop and
phone, including completed reads after initial loading. The preview was built to a temporary
directory; the production build and product source were not edited. Company APIs and live models
were disconnected. Previous teaching/result/recovery app proof is linked in the inventory, rather
than relabelled as a new execution in this audit.

Not every state was browser-rendered: Requests is unconfigured in both audit scenes; independent
qualification/reuse, malformed previews and history authority have prior bounded proof; several
error/role variants remain source-reviewed here. There is no claim to have exhausted all possible
human interactions, native business outcomes or assistive technologies.

## Placement map beyond named components

Several important product components are inline regions of ProductApp or large composites. They
are included explicitly so that the component count does not hide whole workspaces.

| Surface/region | Current placement and behavior | Recommended responsibility |
| --- | --- | --- |
| Session gate | Root loading/error/operator-secret entry | Clear employee entry; local operator access is installation UI, not a finished company onboarding design. |
| Header | Home, Company goals, conditional Work/Requests; Ask; Decisions; Updates; Account/More | Stable destinations plus one context-aware Ask entry; explicit active foreground destination. |
| Home attention queue | PersonalGoalHome → HomeGoalCard, distinct Decision fallback, Other/Pinned/Coverage | Needs from this person, stated as concrete actions; show shared bottlenecks and downstream impact. |
| Company catalog | GoalHome search/filter/display, cards, supporting Goal disclosure, change/finding dialogs | Understand and find outcomes and dependencies. It should not become another full action inbox. |
| Goal inspector | Back/options/parent, GoalBrief, outcomes, connections, supporting details | Compact situation → your required action → work summary/result → completion criteria → evidence/history. |
| Goal situation | GoalBrief position, status, Explain more, checks, source/update details | One concise interpretation; fresh vs historical truth remains explicit. |
| Goal Work section | GoalWorkOverview embeds the full native WorkReceipt before Your part | One job summary and its exact need/result, with a link to the full workspace. |
| Goal Your part | Decision rows plus condition interventions; follows Work section | A prominent, deduplicated set of actual obligations, with an action-specific form. |
| Completion criteria | Remaining checks, reasons, satisfied-check disclosure and blocked work | Explain what remains; do not create a second competing action list. |
| Ask composer | Global overlay, result footer, GoalConversation and source handoff | One coherent conversation pattern; keep Goal, source and native selected Work context explicit. |
| Ask result | Earlier turns, current question, answer, teaching/Work/report receipts, coverage and sources | Lead with the useful answer or current job. Keep sources attached and technical depth optional. |
| Saved-answer/ready banner | Shell above the foreground workspace | Return to the finished answer without hijacking current writing; restore the original subject. |
| Decision workspace | Modal opened from queue/card/Goal, then separate confirmation | Exact decision, material constraints and options; explicit effect of confirmation. |
| Decision receipt | Shell status with recorded choice/copy/related Goal | A compact saved confirmation with a clear next handoff, not a substitute for delivery. |
| Original source | Side drawer above other surfaces; readable text, exact text, metadata and Ask | Inspect named original material alongside the question; one visible keyboard layer. |
| Work navigation | Status/filter and selected receipt above the job list | Persistent job navigation separate from selected job detail; selection must reveal its destination. |
| Work results/need/controls | WorkReceipt re-used in six parent contexts | State-aware density and primary action; waiting input first, completed result first. |
| Work Files | Right column on desktop, below receipt/list on phone; upload/source/result tabs | Inputs and outputs belong to the selected job; inline attachment when the job asks for a file. |
| Teaching review | WorkflowReview inside a conversation receipt | Plan → employee nuance → explicit trial → verified result → optional future-use approval. |
| Work teaching/import | Permanent sidebar panel with Describe the work and advanced capture | Contextual invitation to teach, with advanced import available to the appropriate operator. |
| Work comparison | Empty unconfigured panel or configured comparison inside tools section | Show an actual relevant result where the method/outcome is being evaluated; explain setup only on demand. |
| Native tool console | Collapsed advanced section of Work, operation and JSON argument form | Operational/debug surface, subordinate to a founder's business task. |
| Updates | Full-page utility over the selected main section, mixed company/Goal feed | What changed, why it matters and whether anyone needs to act; receipts behind details. |
| Goal reports/outcomes | Clarification form near its question; effects below the full GoalBrief | Distinguish recording information, executing work and evaluating effects; prompt the human when needed. |
| Routes/authority | Buttons deep in Goal supporting details open utility and confirmation | Decision-specific context and clearly named scope; preserve native confirmation/currentness. |
| Requests lifecycle | Conditional main destination, provider/list/details with role-specific forms | Request → assessment → commitment → execution → reported delivery → separate acceptance/learning. |
| Draft recovery/sign-out | Header entry, private-writing dialog and sign-out confirmation | Preserve all unfinished writing and allow a safe resume of its exact subject. |

## Findings with the greatest effect on founder effort

### 1. The founder's decision appears after the execution console

In the native release Goal, the initial desktop situation card ends near the first viewport.
The related Work receipt follows, and **Your part starts at y=1548.78; Review approval starts at
y=1682.58 in a 720px viewport**. Stop work at y=1407.78 is encountered before the business decision.
This is a placement consequence of GoalBrief rendering GoalWorkLaunch before its next-move region.
It is not a slow-load-only observation: the measured screen had completed its native reads.

The situation also gives three short sentences a large vertical footprint, while a long parent
Goal chip competes with the title. Explain more expands a saved cited assessment and another
composer in the situation card. The explanation is useful, but should not displace the required
decision further down the page.

**Recommendation:** Put the exact human need immediately after a compact situation summary.
Present the waiting job as a compact line such as “Release packet waiting for R3 tests and a
reviewer · Open work.” Preserve the full native receipt in Work and an explicit expansion.
Completion criteria and original evidence follow. Do not weaken currentness or make a stale
assessment executable to achieve this layout. Evidence: `N02`, `N03`, Goal hierarchy metrics.

### 2. Waiting work leads with an unfinished file instead of the unblock action

The Work layout correctly leads with files for completed jobs. The same default exposes a
downloadable incomplete release packet and failed verification before the concrete missing
input. It then expands the six-step plan before the reply field. On phone, the current need is
at **y=1010.60**, reply field at **y=1807.84**, and the file upload at **y=2956.23** in an 844px
viewport. The upload is separated from the request by plan detail and the whole job list.
There is no page horizontal overflow; the major friction is vertical composition.

The user must infer that uploading into company-files, choosing a source revision and replying
to Work are separate steps. “Send reply” and “Update direction” share one textarea while their
different effects are not explained next to the choices. The system also asks for literal
`Reviewer: Preparer`, which exposes an implementation convention as employee work.

**Recommendation:** A waiting task should lead with “What I need from you,” the named file input
and explicit reviewer confirmation, followed by one appropriate continuation action. Preserve
exact artifact revisions, explicit human choice, native version checks and allowance boundaries.
Put result preview, plan and activity below. Distinguish a plan change as an advanced action.
Desktop adjacency is not enough; on phone these controls must remain a single task group.
Evidence: `N05`, `N06`, mobile Work metrics, WorkReceipt/WorkHub.

### 3. The product repeats the same need across different record types

The release Goal's Your part includes a Decision and three interventions whose action title is
the same release-packet request. They differ in why: tests, reviewer and final packet. Home has
separate release, operating-review and customer cards describing the shared release bottleneck.
Grouped Company goals also inserts the full DecisionRequests queue above the catalog, while the
header already offers that queue and Home already exposes those needs.

**Recommendation:** Explain a shared bottleneck once and show its affected outcomes. Within one
job, collect its distinct missing inputs together. Preserve independent Decision IDs, scopes,
recipients and acceptance requirements; shared words or company ownership are not enough to
merge obligations. A useful Home item could say “Resolve F-77 evidence · affects release review,
the customer update and the operating review,” with the distinct actions accessible inside it.
The observed relationships support that grouping in this scene; it is not permission to infer
unrecorded dependencies. Evidence: `N01`, `N02`, `N11`, GoalInterventionDetails/Home composition.

### 4. Generic request UI makes the user interpret the intended action

In the frontend preview, “Review Maya's recovery commitments” opens Request details containing
the original message saying the plan is ready. It does not contain the actual commitments.
The visible footer initially offers Done; a missing-material action appears deeper in the
scrolling body. Opening Draft a message yields a generic request for the missing context and a
Copy follow-up primary action. The same form is used for an allocation-confirmation request.

This is truthful about manual delivery. It still leaves the founder deciding whether they are
reviewing material, reporting an answer, asking someone else, or simply closing a reading panel.
The missing underlying material in the fixture is a data limitation; the generic layout and
verbs are a presentation decision in GoalFollowUp.

**Recommendation:** Label the actual action: Review material, Record confirmation, Draft
follow-up, Review decision, or Run prepared work. Show the material needed for that action first.
If it is absent, lead with that specific missing item. Keep Copy clearly distinct from Send and
keep saved reports distinct from verified business acceptance. Evidence: `P01`, `P02`, `P07` and
GoalFollowUp/RequestSource/Clarification.

### 5. Conversation context is fragmented across several interaction surfaces

The same Goal page offers global Ask, inline Explain more → follow-up, native Work reply, and
request-specific clarification/follow-up forms. Ask answers can embed another Work receipt or a
workflow review. Those routes have different subjects and effects, yet all look like ways to
tell Fyralis something. The prior audit reproduces writing loss across these remount boundaries
and invisible Ask focus under another modal.

**Recommendation:** Reuse the existing composer/answer/source components and native selected-Work
marker to establish one coherent conversation pattern. Keep the active subject and intended effect
visible: asking about a Goal, replying to a job, correcting a method, or recording a fact. A
context change must preserve the previous draft. Avoid a new chat store or execution engine.
Source access and native job authority still require fresh reads. Evidence: `N03`, component
parent graph, and [the prior interruption reproductions](continued-founder-product-use-20261029.md).

### 6. Company news can show execution plumbing as its headline

The settled native Updates feed displays a procedure report, an actor-role statement and an
“Authenticated local execution…” statement containing a long draft digest. GoalUpdates derives
company headlines by taking the first 180 characters of the current State statement. In this
scene, the founder sees internal provenance before a change's consequence or next action.

This is partly the authored scene's content, not proof that all live company updates have this
quality. The active consumer nevertheless has no separate business headline/consequence and
promotes arbitrary statement text directly into its largest text role.

**Recommendation:** Preserve the original statement/receipt under details. Lead with the
supported change and its practical consequence, or label it honestly as a saved procedure/work
record when that is all the evidence establishes. A fresh generated headline needs evidence and
qualification; CSS truncation alone does not create understanding. Evidence: `N07`, GoalUpdates,
GoalImpactLinks and its State producer.

### 7. Useful contextual modules are present but their placement lacks a clear role

An unconfigured Measured improvement card and a permanent Teach Fyralis panel sit below Files
in Work, while configured comparison is inside the advanced tools area. Outcome observation is
below the entire Goal brief. Card zoom has a top-level Display control while grouping, blocked
and needs-verification filters are under More filters. Routes/authority are deep supporting
controls; their actual review/confirmation presentation is more careful than their entry labels
suggest. Updates acts like a full destination while the previously selected main tab remains
highlighted.

**Recommendation:** Place each module where it resolves a current user question. Request an
outcome observation at an actual relevant checkpoint; show a comparison beside the method/result
being compared; offer teaching during a new task or meaningful correction; keep configuration
and raw tool invocation subordinate. Keep catalog filters tied to the user's browsing purpose.
Use one stable destination/foreground convention. Do not add fake due dates, relevance or
urgency to make a panel feel useful. Evidence: `N05`–`N11`, `P03`–`P06`, source inventory.

### 8. Availability and error placement can create a problem the user cannot resolve

The current preview has no Work navigation, but opening a Goal shows “Related work could not be
read under current access. Retry before starting another case.” Its session omits the optional
work flag. Main navigation treats omission as disabled; GoalWorkLaunch admits lookup unless the
flag is explicitly false. The preview has no native Work endpoint, and its error appears in the
middle of every otherwise useful Goal page. Retrying cannot install that feature.

**Recommendation:** Align availability with the same installation contract at each consumer,
and distinguish uninstalled, denied and temporarily failed reads. Keep the earlier no-duplicate
and fresh native-read controls when Work is installed. This is a reproduced current preview
compatibility issue and a source-backed contract mismatch; it does not establish failure on a
normal host that explicitly emits its work flag. Evidence: `P03`, `P07`, App navigation,
GoalWorkLaunch and preview operations.

## Intended founder experience, using the same Alpen case

Home should let the founder see one concrete need: F-77 has R3 code, R2 test evidence and an
unconfirmed reviewer. Its supported downstream impact is the release review, customer update
and operating review. It should distinguish the review-scope Decision from the work inputs.

Opening that item should show a concise situation and two explicit paths: review the recorded
choice, or supply the job's missing evidence. The existing waiting job stays the same job.
The file selector names the expected report; the reviewer field makes the human choice explicit.
Current input revisions and native controls remain authoritative.

After continuation, the same surface should show the current packet and checks. If it remains
blocked, the unresolved condition replaces the generic running state. The complete plan, older
invalidated commands, original sources, exact revisions and authority remain inspectable.
Fyralis should ask whether the taught nuance applies to future cases after a successful trial,
and show business acceptance only when real attributable acceptance exists.

This is an organization of current powers and contracts. It is not a request for new company
connections, a new execution system, a broader authority grant or invented employee answers.

## What should be preserved

- Current compact Home cards: concrete need, reason, Goal link and one dominant action.
- Explicit Decision confirmation and constraints. This audit selected an option and cancelled
  before committing; the options and effect of confirmation were visible (`N08`, `N09`).
- Result downloads tied to exact selected Work, named current verification and original receipts.
- Paragraph-specific cited answers and authorized original-source inspection.
- Five-part workflow review, explicit corrections, trial and separate future-use consent.
- Distinct local completion, business acceptance, observed effects and uncertainty.
- Session-private drafts, actor reset, current source/Goal/Work authorization and strict budgets.

Visual engineering should give these elements consistent roles: a compact context header, one
prominent current need, clearly named supporting actions, readable metadata and predictable
disclosures. The existing token palette is reusable. Small text, hardcoded legacy colors and
different component typography need a role-based review when implementation is authorized.
No full contrast, screen-reader or accessibility certification is claimed by these samples.

## Verification and implementation boundaries

No runtime repair is implemented. A follow-up should reuse the listed components and native
contracts, change their composition/state projections, and retire redundant default presentations.
No schema/migration, provider connection, scheduler, model allowance or new product store is
necessary merely to implement placement fixes. Any new semantic grouping/headline behavior needs
its own evidence contract and core gate; it must not be smuggled into CSS work.

Verify the affected positive journeys: Home → exact need → current job → explicit input → native
result; Decision review/cancel/commit; selected source → contextual Ask; correction → trial →
explicit future scope; observation → current Goal outcome readback. Check desktop and phone
placement, focus and scroll at each transition, and verify that denied/stale/uninstalled states
stay truthful. Retain separate tests for independent obligations and shared bottlenecks. No
unrelated suites or paid calls are implied by this audit.

| Placement gate for a follow-up | Successful observation |
| --- | --- |
| Open the waiting release Goal at 1280×720 | Its exact requested human action is visible in the first viewport, alongside concise context; detailed execution is secondary. |
| Open waiting Work at 390×844 | The missing report/reviewer need and a direct way to supply it form one group; the job list does not intervene between need and input. |
| Open completed Work | The exact current deliverable and verification lead; a waiting-task form does not obscure them. |
| See the same bottleneck across several Goals | One supported connection explains downstream impact, with every genuinely independent action still reachable. |
| Select a job or return from evidence | The selected destination is visible and focused; background polling does not move the user's reading position. |
| Open a review request | The user can tell whether to review material, record information, choose an option or draft a manual message before entering text. |
| Receive a company update | The main text explains supported change/consequence or honestly names a saved record; provenance remains inspectable. |

These are proposed interaction gates, not measurements of relief, guaranteed task times or a
claim that every review must fit on one screen. Compare complete founder tasks before and after
any implementation, including time to find the input/result, avoidable navigation and repeated
wording, while keeping authority and business-outcome checks intact.

The AST inventory and annotations have exact-name coverage and source hashes. Native app reads
matched the 621-file guarded candidate, with zero new Ask calls, zero physical model calls, zero
external attempts and the original four Work statuses. The authored setup calls are preserved
separately. Preview interactions establish presentation only. Findings that depend on other
fixtures/data are explicitly labelled.

The native owner stopped with exit 0, retired database `fyralis_teaching_app_ba7ba1bb830b`, OID
597199790, after exact-OID/zero-client checks, and retired its one checkout. An independent final
catalog/client check confirms absence. The control token, preview process and audit tabs are gone;
temporary viewport overrides were reset. The free-space observation is 21,807,026,176 bytes, not
a reclaim-delta claim. Original raw receipts remain under the temporary audit root; compact
hashed evidence is retained beside this report. Existing human data, dirty work, pauses and
allowances are preserved.

Changed records: report, complete inventory/evidence, current position, journey and a reusable
composition lesson. Decisions and TODO do not change: these are recommendations, not an adopted
architecture or an explicit agreement to postpone implementation. Application tests were not run
because application code did not change; documentation, coverage, link/hash and whitespace checks
are the appropriate closing gates.
