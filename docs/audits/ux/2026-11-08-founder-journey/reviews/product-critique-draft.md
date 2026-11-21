# Product model critique — source review draft

Read [the reconstructed model](../01-product-experience-model.md) first. This pass uses the current
source after reconstruction, the overloaded-founder persona in the audit brief, and the
`product-design` review rule registry. Recorded browser corroboration below comes from the parent
audit and is named explicitly; this scope owner did not control the browser. It does not claim
user research or live model qualification. No production change was made.

Severity is based on user consequence: P1 likely missed/failed important task; P2 meaningful
friction or incomplete recovery. A source-confirmed omission is stronger than a speculative taste
judgment, but weaker than an observed founder failure. Executed parent browser corroboration is
identified separately from remaining reproduction requests. Source-only findings must not be
treated as interaction-proven merely because another feature received a browser check.

## PM-01 — P1 — Home does not collect Work or delivery-contract requests for the founder's input

**Status:** Source-confirmed boundary, corroborated in the actual current React UI with two
fictional Work waits in the parent's extended synthetic browser audit. Resulting missed input
remains a persona-based risk, not an observed real-user incident. Request-contract wait omission
has source evidence only.

**Intended:** Home is the place to discover what needs the overloaded founder. Work can continue
while the founder leaves and later require an answer.

**Implemented:** Home receives personal Goals and the Decision waiting queue, not the Work list or
capability-request queue. Its waiting type contains only decision/approval/delegation and the
native producer iterates open Decisions. Work has its own `waiting`/`needs_attention` state and
human-decision question. The actual answer UI exists inside the Work receipt. A Home with no Goal
intervention/Decision can therefore show "No requests for you in this view" while native Work
requires input.

**Evidence:** [App.tsx:2252](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/App.tsx:2252),
[model.ts:483](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/model.ts:483),
[decisions.py:231](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/decisions.py:231),
[model.ts:755](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/model.ts:755),
[WorkReceipt.tsx:187](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/WorkReceipt.tsx:187),
[PersonalGoalHome.tsx:454](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/PersonalGoalHome.tsx:454).

**Recorded browser corroboration:** [E01 Home](../evidence/E01-home-with-work.dom.txt#L17)
shows the ordinary Goal attention agenda with no entry/badge for the fictional Work waits.
[E02 Work](../evidence/E02-work-hub.dom.txt#L38) exposes both waiting packets;
[E03 detail](../evidence/E03-waiting-work-detail.dom.txt#L39) exposes the exact human question
"Who should review packet A?" and its reply form. This establishes the cross-surface omission
for the supplied synthetic cases; it does not establish native Work dispatch or a real incident.

**Founder consequence:** The user must remember which subsystem might be waiting and poll Work,
Work requests and Home separately. This recreates the fragmented attention problem Fyralis is
intended to remove. A narrow qualifier does not make Home a useful all-work return point.

**Remaining reproduction:** The parent has executed Home→Work→human-wait detail with populated
Goal attention. Still probe an empty Goal/Decision attention agenda with the same Work waits to
test the strongest empty-state consequence, and repeat for a request-contract human question.
Do not use real company Work or resume a human-paused run.

**Smallest decision:** Decide and state Home's attention scope; if it owns founder input, project
authorized waits into that entry while preserving each native response/authority boundary. This
does not require conflating a Work answer with a Decision. Product-design owns the scope decision;
the native projection/UI owner owns implementation and a successful return→answer→same-case proof.

**Rule:** `rule/preserve-mental-model`, `rule/cover-reachable-states`.

## PM-02 — P2 — Uncertainty about attention is less prominent than absence of requests

**Status:** Source-confirmed filtering and disclosure depth; actual reading hierarchy requires
rendered corroboration.

**Intended:** The founder should distinguish "nothing needs me" from "Fyralis cannot currently
establish what needs me." Missing/stale proof must never become fabricated responsibility.

**Implemented:** The attention selector excludes missing assessments, mismatched Goal versions
and non-current freshness. Excluded linked Goals can appear under Other goals. When no actions
remain the lead empty state says "No requests for you in this view"; the count explaining missing
assessments is inside About this view and another coverage disclosure. The copy itself concedes:
"Missing assessments can hide goals that need you" and latest-version counts do not establish
latest-evidence currentness.

**Evidence:** [homeAttention.ts:99](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/homeAttention.ts:99),
[PersonalGoalHome.tsx:454](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/PersonalGoalHome.tsx:454),
[PersonalGoalHome.tsx:489](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/PersonalGoalHome.tsx:489),
[PersonalGoalHome.tsx:519](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/PersonalGoalHome.tsx:519),
[PersonalGoalHome.tsx:569](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/PersonalGoalHome.tsx:569).

**Founder consequence:** To decide whether they can leave, the founder must audit the attention
system's completeness. The conservative filtering is correct; the product-level visibility of
the resulting blind spot is the issue. A data limitation can look like a quiet agenda.

**Reproduction to execute:** Start with a personal Goal that has an evidenced current intervention;
refresh with the same Goal unassessed, stale or unavailable and no Decision. Compare the immediate
Home claim, exposure of the missing-coverage reason, and route to the saved context. Confirm that
the old intervention is never revived as current.

**Smallest decision:** Carry an honest incomplete-attention state alongside the request count at
the moment the user decides whether anything needs them. Preserve current-only actionable data;
do not restore stale obligations or dispatch assessment without authority. Product-design owns
the distinction; UI/projection owners prove current→uncertain→permitted recovery.

**Rule:** `rule/cover-reachable-states`, `rule/empty-state-action`.

**Challenge control:** Recording a Decision does not generally erase unrelated Goal work. The
parent's [S13 Home after Decision](../evidence/S13-home-all-after-decision.dom.txt#L53) still
contains the independent Atlas staffing request after the certification choice is committed.
That is positive preservation evidence. PM-02 concerns genuinely non-current/missing assessment
filtering and coverage presentation; it must not be generalized to "a Decision hides all work."

## PM-03 — P2 — Work and Work requests require an unexplained choice between two work models

**Status:** Source-confirmed entry points and different native semantics; founder misrouting is
unverified.

**Intended:** A founder describes what needs doing, understands the plan and gets a useful result.

**Implemented:** The navigation offers Work and Work requests as peers. Work says "Tell Fyralis
what needs doing" and sends the user to Ask; its empty state says "Start a request." Work requests
instead means selecting a Provider and evidenced Capability, then specifying quantity, exact unit,
destination, specification and acceptance criteria. It continues into explicit stock/resource
reservation, commitment, delivery and acceptance. Both are legitimate domain models, and one
request can include native Work, but their top-level nouns do not describe the distinction.

**Evidence:** [App.tsx:1844](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/App.tsx:1844),
[WorkHub.tsx:639](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/WorkHub.tsx:639),
[WorkHub.tsx:730](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/WorkHub.tsx:730),
[CapabilityRequests.tsx:350](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/CapabilityRequests.tsx:350),
[CapabilityRequests.tsx:1272](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/CapabilityRequests.tsx:1272),
[CapabilityRequests.tsx:735](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/CapabilityRequests.tsx:735).

**Founder consequence:** "Prepare a release handoff" and "ask another team to deliver a service"
look like the same work request at entry but require different choices and commitments. The user
can begin a formal contract when they intended a one-off assistant task, or believe Ask-created
work should be visible in Work requests. Repeated use of "request" increases the ambiguity.

**Reproduction to execute:** Present two unfamiliar outcome-only tasks to an authorized synthetic
profile with both navigation entries. Record the choice before revealing explanatory content,
then follow the wrong choice far enough to assess recognition and recovery without mutation.
Founder comprehension needs actual participant evidence; an evaluator choosing correctly is not
proof of intuitive information architecture.

**Smallest decision:** Clarify the business job and scope of each entry and the shared create-work
language. Preserve formal human commitment/acceptance as a distinct authority lifecycle. Do not
merge the backend objects merely to reduce the number of navigation labels.

**Rule:** `rule/canonical-verb`, `rule/name-object-scope-consequence`.

## PM-04 — P2 — Empty or disabled states send the founder to an unnamed operator workflow

**Status:** Source-confirmed in-app dead end; whether the actual pilot provides an external
human handoff is unknown.

**Implemented:** An empty capability catalog instructs the user to "Ingest company records and run
native Learning before creating a request." A Goal without update permission says an
administrator can enable assessment updates. The app's complete main-section union contains no
source-ingestion, Learning administration or administrator-contact route. The operator runbook
keeps roster, activation and model grants outside the founder product.

**Onboarding scope correction:** A separate operator trial web UI does exist:
`TrialOnboardingWebApp` provides Slack/Notion OAuth and resource selection and is launched by
`run_trial_onboarding.py`. This finding concerns the absent founder-shell handoff, not the absence
of every onboarding interface. External OAuth, credential setup, source acquisition and integration
back into the founder product were not exercised by this scope.
[trial_onboarding_http.py:171](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/trial_onboarding_http.py:171),
[run_trial_onboarding.py:26](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/scripts/run_trial_onboarding.py:26).

**Evidence:** [CapabilityRequests.tsx:1293](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/CapabilityRequests.tsx:1293),
[GoalBrief.tsx:1400](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalBrief.tsx:1400),
[ui.ts:51](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/state/ui.ts:51),
[alpen-hosted-pilot-20261102.md:55](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/runbooks/alpen-hosted-pilot-20261102.md:55),
[alpen-hosted-pilot-20261102.md:119](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/runbooks/alpen-hosted-pilot-20261102.md:119).

**Founder consequence:** The product explains an internal prerequisite without giving the human a
reachable next step, an owner or an expectation for resolution. The overloaded founder becomes
responsible for discovering the operator vocabulary and process.

**Reproduction to execute:** Open New request with an empty catalog, and open an unassessed Goal
under saved-read-only permissions. Exhaust available actions without changing grants. Confirm
whether a real launch/onboarding wrapper identifies a responsible person outside this app.

**Smallest decision:** Specify the supported human handoff and truthful alternative action for each
blocked entry. This does not imply adding an admin system, self-service grants or enabling models.
The product copy/operating owner can make the current boundary actionable without new authority.

**Rule:** `rule/empty-state-action`, `rule/error-states-recovery`.

## PM-05 — P2 — Correction forms still expose method schema names instead of a business input model

**Status:** Source-confirmed form/contract; no live-model binding failure is alleged here. This
does not repeat the repaired missing-input or discarded-feedback defects.

**Implemented:** Shared correction inputs contain machine key, type, cardinality, values and locked
values, but no human label, explanation or typed choice list. Labels are made by replacing
underscores in the key. Reference lists become "One value per line" textareas; alternatives are
plain comma-joined text. The backend schema includes reference kinds, numeric bounds and length
bounds, while the frontend type/rendering does not expose those meanings or constraints. Existing
component coverage demonstrates a `delivery_locations` reference list, integer and boolean; it
proves serialization, not that a founder knows which company reference to enter.

**Evidence:** [PreparationFields.tsx:3](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/PreparationFields.tsx:3),
[PreparationFields.tsx:63](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/PreparationFields.tsx:63),
[PreparationFields.tsx:112](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/PreparationFields.tsx:112),
[preparation_contracts.py:155](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/execution/preparation_contracts.py:155),
[PreparationFields.test.tsx:5](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/PreparationFields.test.tsx:5).

**Founder consequence:** After asking in ordinary language, the user can be required to translate
their business meaning into the selected method's schema. The correction is mechanically possible
but its meaning, permitted references and valid format may remain unclear. Native rejection then
adds another loop of founder effort.

**Reproduction to execute:** Use a synthetic selected method with a required company-reference
list, a bounded numeric slot and date/time input; reach actual correction feedback. Ask a founder
to complete the case using only the available information. Verify explicit correction and actual
successful native completion, not only rejection or serialized values.

**Smallest decision:** Supply the missing business meaning and authorized choice context at the
existing correction boundary; keep native validation/locking and avoid a second parallel editor.
Whether reference search is needed depends on actual resolver behavior and available candidates,
which were not runtime-qualified in this pass.

**Rule:** `rule/error-states-recovery`, `rule/name-object-scope-consequence`.

## PM-06 — Product question / known limitation — Full reload has a weaker writing guarantee

**Status:** Withdrawn from the implementation-defect count after independent challenge. This is a
source-confirmed deliberate persistence boundary, already excluded from the recovery promise by
the approved plan. It remains a product expectation/privacy question, not an unauthorized storage
fix. Same-person reauthentication loss in ST-02 is a distinct violated requirement.

**Implemented:** Goal/Ask/Work/method writing is kept in a React Map for the authenticated app
lifetime, with before-unload protection. Recovery tells the user it is kept "in this session" and
offers copy/resume. The operational guide explicitly says full reload loses unsent text; native
saved answers/work have separate custody. The separate prototype does persist additions in the
browser, so behavior cannot be generalized between the two experiences.

**Evidence:** [GoalDrafts.tsx:24](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalDrafts.tsx:24),
[DraftRecovery.tsx:39](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/DraftRecovery.tsx:39),
[alpen-hosted-pilot-20261102.md:114](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/runbooks/alpen-hosted-pilot-20261102.md:114),
[prototype.tsx:660](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/prototypes/goal-landscape/prototype.tsx:660).

**Founder consequence:** The interface supports detours and same-page relogin well, but a long
correction can still disappear on browser/process loss. "Session" may mean a sign-in, a tab, a day
or the product's server session to the user. The requirement to preserve interrupted work has a
narrower implementation than a reasonable founder may assume.

**Reproduction to execute:** In an isolated synthetic session, type an exact recognizable draft,
navigate through a source/Goal detour, lock/relogin, then full-reload with the user's explicit
leave action. Compare which steps preserve writing and what the UI communicates before loss.

**Smallest decision:** Agree the required recovery/privacy guarantee and make its boundary clear
where substantive writing starts. If durable recovery is selected later, it requires a reviewed
identity/privacy design; storing company text in localStorage is not an automatic remedy.

**Rule:** `rule/preserve-user-input`, `rule/preserve-mental-model`.

## PM-07 — P2 — An unassigned supporting inquiry looks like another request for the founder's answer

**Status:** Source-confirmed distinction with corroborating recorded browser evidence supplied by
the parent audit. No answer was submitted by this scope owner.

**Implemented:** The Goal's personal-request test uses interventions and Decisions. The generic
clarification component separately lists admitted supporting inquiries without an attributed
recipient; its form says "Your answer" and "Save answer," and its saved copy calls this "this
request." The parent's native Goal recording shows "No request for you is recorded" near the
top and, after Assessment & sources, a broad factual inquiry about publication/version history
with a Your answer textbox. The adjacent selected-check follow-up is explicitly labeled optional,
while the broad inquiry has no corresponding optional-help distinction.

**Evidence:** [GoalBrief.tsx:220](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalBrief.tsx:220),
[GoalFeedback.tsx:65](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalFeedback.tsx:65),
[GoalFeedback.tsx:202](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalFeedback.tsx:202),
[GoalFeedback.tsx:283](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalFeedback.tsx:283),
[App.tsx:2652](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/App.tsx:2652),
[N09-assessment.dom.txt:26](../evidence/N09-assessment.dom.txt#L26),
[N09-assessment.dom.txt:58](../evidence/N09-assessment.dom.txt#L58),
[N09-assessment.dom.txt:83](../evidence/N09-assessment.dom.txt#L83).

**Founder consequence:** The distinction is semantically valid but visually underexplained. The
founder must determine whether the lower question is assigned work, a blocker they are expected
to solve, or an optional place to contribute information. This adds responsibility ambiguity
immediately after the product reassures them that no request is recorded.

**Boundary:** This is not evidence of a fabricated assignment, contradictory native authority or
incorrect inquiry. Do not suppress the inquiry or treat it as a current-person obligation.

**Smallest decision:** Identify the inquiry as an open factual question with optional contribution,
separately from a source-backed request to this Person. Preserve its exact wording, sources,
native answer command, drafts and reassessment distinction. Product-design/copy own the semantic
label; the UI owner proves unassigned and explicitly assigned variants remain distinguishable.

**Rule:** `rule/name-object-scope-consequence`, `rule/preserve-mental-model`.

## PM-08 — P2 — Every human Work answer is preceded by a file-request instruction

**Status:** Corroborated in the parent's current React UI with a fictional Work case; shared
source explains the behavior. No real file or native Work response was submitted here.

**Implemented:** WorkHub passes the upload UI to every selected Work receipt whenever a Work
context exists. The receipt shows it for every human-decision wait, before Your reply. Its
unconditional hint says "Save the requested file here, then answer the question below." The
recorded E03 case asks only "Who should review packet A?" yet displays Files for your reply,
Upload original file and that instruction before the person's text answer.

**Evidence:** [WorkHub.tsx:588](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/WorkHub.tsx:588),
[WorkHub.tsx:623](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/WorkHub.tsx:623),
[WorkHub.tsx:766](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/WorkHub.tsx:766),
[WorkReceipt.tsx:133](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/WorkReceipt.tsx:133),
[WorkReceipt.tsx:203](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/WorkReceipt.tsx:203),
[E03-waiting-work-detail.dom.txt:45](../evidence/E03-waiting-work-detail.dom.txt#L45).

**Founder consequence:** A simple person/choice answer is framed as a two-step file submission.
The user must decide whether the question omitted an attachment requirement or the instruction
is irrelevant. The generic support UI adds an unrequested task ahead of the requested one.

**Smallest decision:** Present attachment support as optional unless the current question actually
requires a file, and make the immediate human answer the clear next action. Preserve legitimate
file upload and the truthful distinction that uploading does not submit/continue Work. UI/copy
owners should prove both a text-only question and an actual file-request question, including
successful reply and unchanged native wait/authority scope.

**Rule:** `rule/name-object-scope-consequence`, `rule/one-primary-action`.

## Product questions, not established defects

### PQ-01 — Is the company mental map discoverable as a coherent outcome?

The current app has real relationship grouping, Goal connections, State changes with Goal impacts,
capabilities and contextual questions. It would be inaccurate to claim "there are no connections"
or "only task cards." However, these views are spread across Company goals, Goal context,
Company updates and Ask. The catalog's default is All goals; grouping is conditional on recorded
relations. Search matches Goal title/desired state in the client, while server search receives the
query. Loaded-record filters explicitly have partial scope.
[GoalHome.tsx:254](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalHome.tsx:254),
[GoalHome.tsx:362](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalHome.tsx:362),
[GoalHome.tsx:460](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalHome.tsx:460),
[GoalConnections.tsx:22](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalConnections.tsx:22),
[GoalUpdates.tsx:71](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalUpdates.tsx:71).

The open question is whether a founder can reconstruct the important cross-team mechanism and
decide what to do without already knowing the right Goals or questions. Route inventory cannot
answer it. Use an unfamiliar-company scenario and require the founder's explanation of the real
blocker, relationships, uncertainty and next action. Do not add a graph or dashboard merely
because the word "map" appears in the brief. `product-design` coverage gap (proposed)
`rule/company-orientation-outcome`: a company-understanding entry enables a founder to explain the
important current mechanism, material uncertainty and next decision. Category: hierarchy and structure.

### PQ-02 — Is method teaching proportionate to one-off Work?

The native source deliberately separates running a plan from saving it for future scope and
allows this-case versus future-case correction. Those are useful authority boundaries, not
redundant clicks to remove automatically.
[WorkflowReview.tsx:776](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/WorkflowReview.tsx:776),
[WorkflowReview.tsx:882](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/WorkflowReview.tsx:882),
[WorkflowReview.tsx:1347](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/WorkflowReview.tsx:1347).

The product question is whether a founder asking for one result understands why a saved/proposed
method, trial, check and future-scope approval appear, and whether they can finish the one-off case
without being diverted into authoring. Existing source supports different user capabilities;
only a representative journey can show the burden. A saved-method catalog is not necessarily
required if outcome-first selection is reliable and saved work remains findable. No failure is
claimed solely because there is no catalog route.

### PQ-03 — What does "recorded" promise after a conversational update?

Ask can save an attributed report with status `saved_for_processing`; the receipt says the update
is recorded and links the source. Goal-specific reply/Decision copy more explicitly distinguishes
saved input from a pending reassessment. This is truthful recording, but completion expectations
after a company-scoped correction remain uncertain.
[conversation.py:226](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/product/conversation.py:226),
[ConversationReceipt.tsx:109](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/ConversationReceipt.tsx:109),
[GoalBrief.tsx:1676](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalBrief.tsx:1676).

A future audit must follow a correction through attributed persistence, processing, current
understanding and return after interruption before saying this loop is useful or broken.
No live processing or human-paused continuation was authorized here.

## Current strengths the audit must preserve

- The source differentiates unknown checks, blocked work, missing assessment, proposed Goal,
  recorded decision and achieved Goal. Unknown is not treated as failure or zero effort.
- Suggested action, adoption, human assignment, execution and future method reuse are distinct.
  Current Goal confirmation says what will be recorded and that work is not carried out.
- Contextual Ask can carry the Goal, source passage or Work reference and emits receipts describing
  native effects. A model interpretation is not itself permission.
- Current-session draft recovery is explicit and identity-bound; switching people does not silently
  transfer the previous person's private writing.
- The separate prototype states its curated copy, disabled actions and browser-local persistence.
  Its polish and saved sources must not be counted as native or autonomous qualification.

These are architectural/product strengths visible in source, not a blanket usability verdict.

## Review proof and remaining gates

Requirement → affected paths → executed proof → remaining gap:

| Requirement | Affected paths inspected | Executed proof in this scope | Remaining gate |
| --- | --- | --- | --- |
| Reconstruct before judging | Product brief, route state/App shell, models, Home/Goal/Ask/Work/Requests/methods, current plan/runbook, prototype. | Source/file/line review and separate reconstruction document. | Runtime route/state inventory and representative founder task completion. |
| Founder attention is coherent | Native Decision producer, Home props/filter/empty/coverage, Work wait and input UI. | Exact data-flow inspection; parent E01–E03 corroborates synthetic Work-wait omission; S13 preserves unrelated staffing after a Decision. | Empty-Home Work wait, request-contract wait, and genuinely stale/missing coverage variants; actual response/recovery. |
| Work concepts have clear scope | Main navigation, Work Ask entry, Request terms/commitment, method review/future approval. | Source semantics and text compared without changing them. | Unfamiliar-founder comprehension and wrong-entry recovery. |
| Blocked states have a next step | Empty capability, disabled assessment, route union, operator runbook. | Source establishes technical guidance and absence of matching main route. | Verify any external support/onboarding handoff in the actual pilot. |
| Correction is understandable | Shared input schema/component and existing scalar/list component assertion. | Source verifies present form and declared contract; tests read, not rerun. | Real native clarification→explicit correction→successful effect flow with user-understandable values. |
| Interruption preserves work truthfully | Draft provider/recovery and documented session/reload boundary. | Source confirms memory-only boundary. | Isolated browser recovery sequence and agreed recovery/privacy product guarantee. |

No recommendations above authorize paid calls, grants, background continuation, source writes,
data copies or new persistent storage. No application tests were needed for these audit-only text
artifacts. This document remains a source review draft for the coordinated audit, not a complete
live UX audit or production-readiness conclusion.
