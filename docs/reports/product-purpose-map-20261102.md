# Fyralis product purpose and component map — 2026-11-02

Fyralis helps overloaded founders and executives stay oriented, understand what matters, contribute
judgment and move Goals forward without rebuilding fragmented context. Premium means precise,
calm and capable: useful information close to the decision, powerful actions in their proper context,
and the founder's writing, attention and authority respected throughout.

## The product from the founder's point of view

| Job | Primary place | What it must answer | Boundary to preserve |
| --- | --- | --- | --- |
| Orient | Home | What needs my involvement, and why me? | A relationship or missing fact alone is not a personal obligation. |
| Understand | Goal, Ask, sources | Where do we stand, why, and what is uncertain? | An answer, assessment, original source and historical record are different kinds of support. |
| Contribute judgment | Goal/Home request review, conversation | What exactly do you need from me, and what will saving this do? | Draft, factual report, choice and authorization are distinct. |
| Deliver and verify | Goal Work, Work, Work requests, outcomes | What is being done, what needs input, and what result is accepted? | A recommendation or method does not authorize execution; completed work does not automatically complete a Goal. |
| Resume | Existing foreground and Unsent writing | Can I continue the same thought without retyping or finding the context again? | Private writing remains in its original owner/basis and is never silently sent. |

```mermaid
flowchart TD
  Home[Home: personal needs] --> Goal[Goal: outcome, position, checks and your contribution]
  Home --> Decisions[Decisions filter: explicit requests]
  Catalog[Company goals: discovery] --> Goal
  Goal --> Ask[Ask: understand, update or correct]
  Goal --> Work[Work: execution, waits and results]
  Updates[Company updates: recorded developments] --> Goal
  Ask --> Sources[Sources: exact evidence]
  Goal --> Sources
  Agreements[Work requests: scope and acceptance] --> Work
  Drafts[Unsent writing: resume in place] --> Goal
  Drafts --> Ask
  Drafts --> Work
```

## Destinations and deliberate distinctions

- **Home:** three compact request entries to start; clear Goal navigation, explicit Review and Show more. All needs and Decisions remain one starting place. Progress, relationships and reasons belong in the opened review or Goal.
- **Company goals:** a catalog for discovery and relationships, including Goals outside the personal attention view.
- **Ask:** one global entry with explicit subject and a reading result; local Goal follow-up keeps its Goal-version conversation and selection nearby.
- **Company updates:** a stable chronology. Mixing it into Home would turn recorded change into an implied personal task.
- **Work:** selected execution, waits, outputs and files. Explicit job selection protects file/reply scope.
- **Work requests:** a provider agreement, delivery and acceptance lifecycle. It can be available when Work execution is unavailable, so merging it into a Work-only gate would lose access.
- **Unsent writing:** conditional recovery to the original form. It is not an independent task queue.
- **Route/authority records and method/tool inspection:** supporting controls, exposed under role/context gates. Their safeguards are purposeful; they do not belong in the default founder reading path.

The founder explicitly rejected the earlier Home as overwhelming. Making their overloaded job easier is the top design constraint. This current map incorporates the resulting request-led redesign; prior proof artifacts remain historical.

Company goals now uses title, standing, saved status and check state for scanning; Preview reveals prose and supporting context. Detailed Goals establish outcome and saved position before a visible check map and contextual contribution. Only the reason/evidence for an individual check needs opening. All-unknown checks are explicitly unconfirmed, and proposed standing remains visible. Search preserves its current matching results while pending, withdraws failed reads, and retains expanded context across return. Native browser zoom replaces custom card sizing.

Ask begins in a compact bottom dock; the answer follow-up stays at that same edge. Navigation remains stable and preserves each subject's exact writing. Closing restores focus; Cmd+K is immediate. Ask now leads with the latest reply, a compact follow-up and one source/context disclosure. Back preserves the active conversation; only explicit Dismiss clears it. Header/keyboard and source handoffs keep the actual conversation, while Updates opens company Ask. Full local history stays available; the model still receives the existing bounded latest-two-turn excerpt. Summary prose deduplication never drops distinct citations.

## Every production component

The November2 inventory walks the TypeScript/JSX source and entry points. Its **44 named
production components** below have a purpose and placement decision; subsequent helper additions
and placement refinements appear in the dated updates. Anonymous repeated rows and
controls remain enumerated under their owning file in the machine inventory. A decision to retain
is a positive purpose judgment, not a claim that every state has fresh human-comprehension proof.

| Component | Job | Purpose | Placement | Decision and reason |
| --- | --- | --- | --- | --- |
| [AnswerGoalLinks](../../web/src/app/AnswerGoalLinks.tsx#L4) | Understand | Open Goals that cite the answer's evidence without implying one shared blocker | Beside answer paragraphs | retain — Contextual navigation differs from the general Goal catalog |
| [AnswerProgress](../../web/src/app/AnswerProgress.tsx#L4) | Trust | Explain an in-progress answer without replacing the send action | Every active Ask surface | retain — Waiting, cancellation and browsing need honest feedback |
| [App](../../web/src/app/App.tsx#L104) | Trust | Authenticate and recover the workspace before showing private company context | Entry boundary | retain — Access and session recovery are necessary protections |
| [ProductApp](../../web/src/app/App.tsx#L176) | Orient | Keep the active subject, navigation, overlays and saved replies coherent | Shell and composed surfaces | refine — Prioritize request-led Home and readable Ask replies, retain exact long messages on demand, preserve evidence roles, private writing and one foreground |
| [Field](../../web/src/app/CapabilityRequests.tsx#L23) | Contribute | Collect a labelled field of a work agreement | Request terms forms | retain — Shared labelled native inputs; no independent product concept |
| [CapabilityRequests](../../web/src/app/CapabilityRequests.tsx#L49) | Deliver | Negotiate scope, commitment, delivery and acceptance with a provider | Role-gated request workspace | refine — Keep provider agreement lifecycle distinct; protect native reload/sign-out, explicit in-workspace discard and immutable pending submissions |
| [ReviewCard](../../web/src/app/CapabilityRequests.tsx#L946) | Trust | Read a recorded request review and its evidence | Within the selected work request | retain — A review is evidence and does not itself authorize execution |
| [TermsFields](../../web/src/app/CapabilityRequests.tsx#L969) | Contribute | Specify outcome, quantity, destination, deadline and acceptance terms | New or revised work request | retain — Scope and acceptance cannot be replaced by a generic chat instruction |
| [CitedAnswer](../../web/src/app/CitedAnswer.tsx#L63) | Understand | Read exact answer prose, a supported summary/full answer and every attached original | Ask, Goal conversations and historical answer readers | refine — Identical prose never discards independent evidence; summary and full-text citations remain reachable without rewriting claims |
| [SourceDisclosure](../../web/src/app/CitedAnswer.tsx#L156) | Trust | Keep larger citation groups available without a wall of links | Beside the cited paragraph | retain — Claim-local evidence serves a different job from the complete source inventory |
| [ConversationReceipt](../../web/src/app/ConversationReceipt.tsx#L14) | Contribute | Explain what an update, correction or action actually recorded | After a conversation response | retain — Answers, saved reports and committed actions have different consequences |
| [DecisionRequests](../../web/src/app/DecisionRequests.tsx#L6) | Contribute | Review every pending explicit request, including requests without Goal context | Home Decisions filter and incomplete-context fallback | retain — Complete request identities must not be reduced to the visible Goal join |
| [DraftRecovery](../../web/src/app/DraftRecovery.tsx#L7) | Resume | Find and resume private writing in its original subject and form | Conditional Unsent writing entry | retain — Recoverability is not a second task inbox |
| [GoalAssessmentHistory](../../web/src/app/GoalAssessmentHistory.tsx#L7) | Trust | Read earlier progress assessments without treating them as current authority | When current assessment is unavailable | retain — Historical evidence cannot silently supply current checks or execution consent |
| [GoalBrief](../../web/src/app/GoalBrief.tsx#L52) | Orient | Understand exact personal requests and the saved position, then inspect completion checks | Goal page core | refine — Lead with outcome, saved position and visible check states beside contribution; verification checks offer an explicit private draft without inventing assignment, adoption or execution; exact versions, sources and uncertainty remain |
| [GoalConnections](../../web/src/app/GoalConnections.tsx#L4) | Understand | Explain recorded personal relevance and typed relationships to other Goals | After Goal completion context | refine — Own typed relationship navigation once, retain rationale and expose a properly separated accessible name |
| [GoalConversation](../../web/src/app/GoalConversation.tsx#L23) | Understand | Expand the saved assessment and discuss a Goal or selected passage in place | Inside the Goal position | refine — Open real assessment detail when present; otherwise focus an in-place follow-up, retaining Goal-version writing and history |
| [GoalDraftProvider](../../web/src/app/GoalDrafts.tsx#L25) | Resume | Keep private drafts and their owner/basis in memory for recovery | Authenticated workspace boundary | retain — Custody and recovery are shared mechanics, not visible navigation |
| [FactualClarifications](../../web/src/app/GoalFeedback.tsx#L24) | Contribute | Answer admitted factual questions that block understanding | Relevant Goal | retain — A factual reply is not a choice or execution authorization |
| [Clarification](../../web/src/app/GoalFeedback.tsx#L95) | Contribute | Submit a bounded answer to one admitted question and correct failures | Within factual clarifications | retain — Question identity, evidence and freshness must survive the form |
| [GoalOutcomes](../../web/src/app/GoalFeedback.tsx#L361) | Understand | Read explicit outcome expectations and their measured results | Relevant Goal | retain — Completion criteria and measurement differ from work execution status |
| [Outcome](../../web/src/app/GoalFeedback.tsx#L409) | Contribute | Record an observation or evaluate one defined outcome | Within Goal outcomes | retain — Keep admission, evidence and explicit evaluation controls |
| [GoalContext](../../web/src/app/GoalFeedback.tsx#L788) | Trust | Inspect deeper recorded company context and its basis | Goal supporting detail | retain — Useful for investigation, secondary to the founder's immediate task |
| [GoalEditor](../../web/src/app/GoalFeedback.tsx#L885) | Contribute | Create or revise an explicit desired outcome under current authority | Goal catalog or Goal options | retain — Changing the Goal has a versioned consequence and needs a dedicated form |
| [GoalFollowUp](../../web/src/app/GoalFollowUp.tsx#L19) | Contribute | Review an explicit request or prepare a private manual follow-up from an open check | Home/Goal request review and optional completion-check draft | refine — A check draft opens its exact message immediately, assigns nobody, guesses no recipient and sends nothing; dated source context remains available after the writing |
| [RequestSource](../../web/src/app/GoalFollowUp.tsx#L412) | Trust | Read exact evidence supporting a human request or selected check | Request review and private follow-up context | retain — Personal-request review retains source-first evidence; optional check drafting keeps originals available below the message without automatically expanding a transcript |
| [GoalHome](../../web/src/app/GoalHome.tsx#L84) | Orient | Find and browse company Goals beyond the personal request list | Company goals directory | refine — One direct Goal opening per row; filters, sources, requests and relationships are available on demand; custom card zoom is retired in favor of native browser zoom |
| [InsightDetail](../../web/src/app/GoalHome.tsx#L857) | Understand | Explain an authored connected finding in the old record fixture | Fixture-only catalog investigation | retain — Authoring proof must stay distinct from production semantic capability |
| [ChangeDetail](../../web/src/app/GoalHome.tsx#L948) | Understand | Inspect a recorded Goal change and its basis | Catalog investigation | retain — Historical change is not automatically new progress |
| [GoalImpactLinks](../../web/src/app/GoalImpactLinks.tsx#L4) | Understand | Trace a recorded company update to the completion checks that cite it | Company updates and context | refine — Keep exact-update-version and progress limits in plain language without exposing State implementation vocabulary |
| [GoalInterventionDetails](../../web/src/app/GoalInterventionDetails.tsx#L3) | Contribute | Open the exact requested action; inspect its reason, intended effect and evidence | Goal personal request rows and expanded check context | refine — Compact action wording never merges independent condition/intervention identities; private follow-up and source review remain explicit |
| [GoalUpdates](../../web/src/app/GoalUpdates.tsx#L40) | Orient | Read company developments and recorded Goal changes in stable reading order | Company updates | retain — A chronology differs from personal needs; keep record-only updates explicitly labelled |
| [GoalWorkLaunch](../../web/src/app/GoalWorkLaunch.tsx#L46) | Deliver | Expose authorized Work context only when that operation and actor exist | Relevant Goal | retain — Visibility must follow actual operation availability |
| [GoalWorkOverview](../../web/src/app/GoalWorkLaunch.tsx#L72) | Deliver | Find work already serving the Goal before creating separate work | Goal Work section | retain — Avoid duplicate launches while preserving independently requested work |
| [ActorGoalWorkLaunch](../../web/src/app/GoalWorkLaunch.tsx#L287) | Deliver | Review and explicitly start an executable recommendation under its actor and basis | Inside Goal Work | retain — A recommendation alone does not authorize execution |
| [HomeGoalCard](../../web/src/app/HomeGoalCard.tsx#L7) | Orient | Distinguish opening the Goal from reviewing its exact request | Compact Home request list | refine — Three initial rows reduce competing information; all independent requests remain reachable, while status/progress/relationships live in review and Goal context |
| [PersonalGoalHome](../../web/src/app/PersonalGoalHome.tsx#L40) | Orient | Provide the founder's one starting place with All needs and Decisions | Home | retain — Keep one compact request-led starting place; disclose missing personal goal connections clearly without denying independent decisions, and retain company context on demand |
| [CompanyAssessmentCoverage](../../web/src/app/PersonalGoalHome.tsx#L587) | Trust | Explain missing or outdated assessments without claiming no work needs attention | About this Home view | retain — Coverage limits matter but belong in supporting detail |
| [SourceReading](../../web/src/app/SourceReading.tsx#L48) | Understand | Read a safe, lightly formatted view of exact source content | Source drawer | refine — Retain original bytes and metadata; unknown kinds stay Source rather than asserting Document |
| [WorkHub](../../web/src/app/WorkHub.tsx#L40) | Deliver | Follow current authorized work, its waits, results and files | Role-gated Work | refine — Remove repeated workspace chrome; retain explicit job selection for exact file/reply scope and keep technical controls secondary |
| [WorkReceipt](../../web/src/app/WorkReceipt.tsx#L20) | Deliver | Read one job's result or waiting need and respond, pause or stop under authority | Work, Goal and fulfilled request | retain — Execution status is not Goal completion; receipt and currentness guards remain |
| [WorkResult](../../web/src/app/WorkReceipt.tsx#L527) | Understand | Read typed outputs and open their exact files or sources | Within a Work receipt | retain — Readable outputs first; technical receipts remain available as supporting detail |
| [TextList](../../web/src/app/WorkflowReview.tsx#L87) | Contribute | Edit a labelled list of method requirements | Workflow review forms | retain — A form primitive, not another founder-facing concept |
| [WorkflowReview](../../web/src/app/WorkflowReview.tsx#L98) | Contribute | Review a proposed reusable method, inputs and future-use consent | Explicit teaching or comparison result | retain — Saving a method does not itself authorize future execution |

## Rendering helpers, entry points and shared mechanics

| Helper | Job | Purpose | Placement | Decision and reason |
| --- | --- | --- | --- | --- |
| [link](../../web/src/app/AnswerGoalLinks.tsx#L12) | Understand | Name and open a specific Goal while remembering the answer opener | AnswerGoalLinks renderer | retain — Supports the same roundtrip rather than a second destination |
| [renderAskComposer](../../web/src/app/App.tsx#L997) | Contribute | Ask naturally or continue the answer with exact writing and visible removable context | Bottom Ask dock and persistent answer follow-up | refine — Retain known scope by conversation identity; initial native saved reads default to neutral company or server-selected Work, never inferred output goals or the last visited page; explicit source continuation and independent-question boundaries remain |
| [readableText](../../web/src/app/CitedAnswer.tsx#L4) | Understand | Render emphasis and code without executing model or source markup | CitedAnswer formatting | retain — Preserve the full words and citation group |
| [readableBlocks](../../web/src/app/CitedAnswer.tsx#L18) | Understand | Reflow lists and long prose into readable blocks without summarizing | CitedAnswer formatting | retain — Readability must not rewrite meaning |
| [sources](../../web/src/app/GoalBrief.tsx#L332) | Trust | Open the source attached to a specific check or work record | GoalBrief local renderer | retain — Contextual source access reduces reconstruction |
| [renderIntervention](../../web/src/app/GoalBrief.tsx#L394) | Contribute | Show one issued human intervention with its exact condition and controls | Goal personal part and check details | retain — Similar wording does not merge independent requests |
| [reviewRequest](../../web/src/app/HomeGoalCard.tsx#L45) | Contribute | Open an exact decision request from its Goal card | Home card renderer | retain — Keep request identity and independent obligations |
| [reviewIntervention](../../web/src/app/HomeGoalCard.tsx#L56) | Contribute | Review the exact issued intervention or its saved reply | Home request row renderer | retain — Preserve condition/intervention identity without duplicating Goal administration |
| [inline](../../web/src/app/SourceReading.tsx#L35) | Understand | Render source code spans as text rather than active markup | SourceReading formatter | retain — Formatting must preserve source meaning and security |
| [renderUpload](../../web/src/app/WorkHub.tsx#L588) | Contribute | Attach revision-bound files to the current reply or workspace | Beside Work reply or files | retain — File scope and pending-upload recovery must remain exact |

The production entry `web/src/main.tsx` supplies query/router context and mounts App. The separate
Preview component supplies clearly fictional data and controls; it is proof infrastructure, not a
founder feature and not part of the ordinary production bundle.

Shared nonvisual mechanics remain necessary: UI state/URL governs foreground and return; dialog
focus governs keyboard layers; GoalDrafts owns private writing; useProductData owns authorized fresh
reads, invalidation and native commands; model/client contracts keep meaning and action consequences
typed. None is a new founder-facing destination.

## Composed surfaces inside ProductApp

| Surface | Purpose and placement |
| --- | --- |
| Authentication and recovery | Establish access and recover the session before displaying company records. |
| Main navigation and Account/More | Show the active workspace and the few meaningful destinations; keep specialist records contextual. |
| Ask composer | State the subject, preserve selected context and writing, and require explicit Send. |
| Ask reading result and earlier turns | Read the answer, expand detail, inspect coverage, open source/Goal and return without another generation. |
| Saved-answer strip | Keep a completed reply available after deliberate navigation. |
| Decision review and choice confirmation | Read constraints/evidence, correct a tentative choice and explicitly record it under current authority. |
| Decision receipt | Explain the exact saved consequence and offer deliberate manual sharing. |
| Goal page composition | Put personal part, position/checks, outcome measurement, relationships and deeper record evidence in order. |
| Goal record and source catalog | Keep original Goal evidence distinct from assessment evidence and preserve every referenced source. |
| Company updates | Read recorded changes and their assessed links to Goals without inventing urgency. |
| Route and authority record workspaces | Inspect and govern specialized records without equating them to general execution permission. |
| Source drawer | Read the source, original bytes, date/metadata and ask about a selection; return to the precise opener. |
| Goal editing and private-draft recovery | Preserve the original form/subject and make consequential changes explicit. |

## Inputs, consequences and reachable states

| Family and owning units | Inputs → useful output | Deliberate action and scope | Recovery / admission boundary |
| --- | --- | --- | --- |
| Home / PersonalGoalHome / HomeGoalCard / DecisionRequests | Authorized personal relationships, request identities and matching assessments → a reason to involve this person | Filter attention, open exact Goal/request; no inferred commitment | Pending, failed→retry, no-link and empty states differ; full request feed remains independently readable. |
| GoalBrief / GoalConnections / GoalUpdates / GoalAssessmentHistory / GoalImpactLinks | Goal version, typed edges, assessment/checks/history → present position, uncertainty and related outcomes | Read evidence/earlier assessments or navigate a recorded relationship | Historical/unavailable evidence cannot become current authority; a cited update does not establish progress. |
| GoalFeedback forms / GoalFollowUp / GoalOutcomes / Outcome / GoalInterventionDetails | Current recommendation, choice, factual report or outcome basis → review and explicit recorded consequence | Save the exact correction/choice/measurement under the displayed basis | Draft and consent remain separate; conflict/failure offers correction rather than silent resubmission. |
| Ask composition / CitedAnswer / ConversationReceipt / GoalConversation | Question, subject/version, optional selected passage and prior turns → cited answer or precise receipt | Explicit Send, Stop, follow-up, source/Goal navigation and return | Private writing stays scoped; pending/error recovery and unavailable history remain explicit; an answer is not automatic authorization. |
| ProductApp source drawer / SourceReading / SourceDisclosure | Authorized evidence ID and exact stored passage → readable original plus metadata/raw text | Read/ask about this source or selected passage | Failed/denied reads replace cached detail; unknown kinds stay Source; close restores the original opener. |
| WorkHub / WorkReceipt / GoalWorkLaunch | Selected Work ID, waits, revisions, files and outputs → requested input, progress and result | Reply/upload/retry/stop/run only within the exact selected object and existing authority | Upload does not send a reply; explicit selection protects file scope; existing private drafts and consent guards remain. |
| CapabilityRequests / TermsFields / ReviewCard | Provider, role, evidenced capability, terms, delivery and acceptance criteria → explicit request lifecycle | Create/revise/commit/record/accept only through existing role-gated controls | Requests can exist without Work execution; retained in-app form is keyed to actor; no automatic commitment or reload-persistence claim. |
| WorkflowReview / WorkHub teaching and improvements | Versioned method proposal, qualification evidence and selected comparison → inspectable method/review | Explicit edit/save/review/qualification actions in the advanced work context | Proposal, qualification and permission to execute remain distinct; unchanged authored mechanics reuse earlier proof. |
| DraftRecovery / GoalDraftProvider / dialog and UI state | Private draft owner, basis, subject and active layer → resume the original form | Deliberately resume, navigate or close without sending | Same-section/foreground rules, role changes and explicit scope boundaries preserve custody; recovery is not a new inbox. |

[Executed corrections and limits](founder-session-20261102.md) tie the changed boundaries to
failing regressions, successful native interactions, role gates and preserved prior behavior.

## Coverage and evidence

- [Machine inventory](artifacts/founder-session-20261102/component-inventory.json): every named JSX-producing component/helper, imports, nested component usage, static controls and semantic sections.
- [Coverage gate](artifacts/founder-session-20261102/coverage.json): no missing purpose mapping, no extra mapping, and no component without a JSX reference. Run `node docs/reports/artifacts/founder-session-20261102/inventory.mjs` to recheck.
- [Purpose decisions](artifacts/founder-session-20261102/purpose-decisions.json): the explicit owner/job/placement/disposition for each named unit.
- Native interaction evidence, focused failures and corrected checks are under [the artifact directory](artifacts/founder-session-20261102/).

Source review covers the complete inventory. Fresh native evidence covers the exercised product
paths and role fixtures; component and earlier native proof cover additional states. The accompanying
closeout distinguishes those from live-model behavior, production operation and actual founder
comprehension. Counts establish inventory coverage, not semantic certification or universal reliability.

## 2026-11-03 — Visual orientation refinement

The founder explicitly supersedes obligation-first expanded Goal. Home now has a Goal heading,
bounded request and explicit Review control; the catalog moves prose into Preview. Expanded Goal
pairs a visible check map with contribution after its position. CheckProgress counts known checks,
uses uncertainty directly when all are unknown and qualifies earlier snapshots; CheckIcon and
ForwardIcon share consistent authored SVG. These are presentation helpers over existing GapRead,
not new domain concepts. Proposed standing, sources, exact identities and independent requests
remain. [Current component paths, proof and limits](goal-orientation-20261103.md).
