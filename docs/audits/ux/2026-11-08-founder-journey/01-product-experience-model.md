# Reconstructed product experience

Audit date: 2026-11-08. Scope owner: product model and founder experience reconstruction.
Source inspected in `/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1`, branch
`codex/company-harness-20261023`, HEAD `48b73198f638170cd516170805cf8aa2ed9c3643`.
The working source includes later work; HEAD is an identity marker, not a claim that committed
bytes alone describe this product.

This document reconstructs the product before judging it. It is a source audit, not a rendered
walkthrough or proof of live model quality. No browser, company command, model contact, source
connection, database change or production edit was performed by this scope owner. The companion
[product critique](reviews/product-critique-draft.md) distinguishes source-confirmed behavior from
inferred user consequences and unresolved product decisions.

## Product promise and persona

The repository describes Fyralis as turning company source material into grounded understanding
of people, projects and changing circumstances, with original Evidence as authority and derived
State retaining history and provenance. This is a company-understanding product, not merely a task
manager or a chat front end. [README.md:3](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/README.md:3)

The current frontend brief makes the founder's overload the primary requirement: assemble context,
distinguish what needs them, make useful action easy and preserve work through interruptions. It
explicitly assigns Home to attention, Company goals to discovery, Goal to outcome/current
position/checks/requests, and Ask to contextual understanding. [PRODUCT.md:3](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/PRODUCT.md:3)

For this audit the primary persona is a Founder/CEO juggling fragmented Slack, email, Jira and
other company work. They arrive with a business concern, not a known native Goal, assessment or
capability identifier. Their desired result is a usable company mental map: what is happening,
why it matters, what is blocked, what needs their judgment, what Fyralis can help do, and where
the work stands when they return. These are persona-based expectations from the audit brief,
not findings from participant research. Human-initiated Work remains the intended control model.

## Intended, implemented and expected experience

| Layer | Reconstructed meaning | Evidence and limit |
| --- | --- | --- |
| Intended | Relieve overload by connecting context to useful founder action. | `web/PRODUCT.md:3-15`; broad company understanding in `README.md:3-5`. |
| Implemented | A Goal-centered product with a personal attention view, company Goal catalog, contextual Ask, job execution/files, a separate delivery-contract workspace and contextual authority tools. | Current section union and URL state: [ui.ts:3](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/state/ui.ts:3); navigation: [App.tsx:1813](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/App.tsx:1813). |
| Expected | The founder can orient across the company and its commitments without reconstructing each subsystem's model or polling several inboxes. | Audit persona inference; requires founder research and representative runtime journeys to confirm. |
| Current saved pilot | Reading existing authorized records; enabled operations depend on the authenticated session. The verified team launch example disables models, Work and company writes. | [App.tsx:338](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/App.tsx:338), [alpen-hosted-pilot-20261102.md:47](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/runbooks/alpen-hosted-pilot-20261102.md:47). A visible component or synthetic success is not authority to activate it in the pilot. |

## People and authority

The UI does not expose a single universal "admin" or "member" role. It receives independently
enabled operations: Ask, Work, capability requests, company writes, assessment refresh, Next
resolution/acceptance, Goal creation/revision, clarification, observations, decisions, route and
delegation transitions. [model.ts:37](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/model.ts:37)

An authenticated founder profile carries tenant, principal, attributed Person and policy revision.
Session context binds the browser's requests to that loaded identity. This separates who is
reading, whose contribution is recorded and which operation is permitted. [model.ts:56](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/model.ts:56)

| Person or mode | Observable product access | Important boundary |
| --- | --- | --- |
| Reader / saved-view founder | Authorized Home, Goals, original sources and stored results. | Cannot infer permission to ask a new question, update an assessment or initiate work from being able to read the record. |
| Founder with selected write operations | Corresponding Goal, clarification, decision or other enabled controls. | Permissions are independent; `company_write` does not substitute for every narrower operation. |
| Work user | Work navigation, authorized jobs, input requests, results/files and contextual Ask. | Native job controls and selected method permissions remain authoritative. |
| Request participant | Request roles determine request, plan, execute, acceptance and learning controls. | Request creation does not mean provider commitment. [CapabilityRequests.tsx:601](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/CapabilityRequests.tsx:601) |
| Method author / promoter | Review approach, trial, revise this case or future method, approve future reuse scope. | Running a case and making a method reusable have separate controls. [WorkflowReview.tsx:776](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/WorkflowReview.tsx:776), [WorkflowReview.tsx:1347](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/WorkflowReview.tsx:1347) |
| Operator | Source credentials/captures, roster, deployment, recovery, allowances and model activation outside the founder interface. | The roster/restart path is trusted configuration; no in-app signup/admin/SSO interface is established. [alpen-hosted-pilot-20261102.md:55](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/runbooks/alpen-hosted-pilot-20261102.md:55), [alpen-hosted-pilot-20261102.md:106](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/runbooks/alpen-hosted-pilot-20261102.md:106) |

## Domain model exposed to the founder

These objects have different successful outcomes. Combining them in the audit would conceal real
authority and completion differences.

| Object | What it represents | Visible lifecycle / completion |
| --- | --- | --- |
| Original Evidence | A saved source with source locator and original timestamps. | Opening a citation reads an authorized original; it does not create a fact or action. [model.ts:455](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/model.ts:455) |
| State / company development | Derived understanding of an Object over time. | Current/previous statement, dated sources and Goal impacts appear in Company updates. [GoalUpdates.tsx:71](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalUpdates.tsx:71) |
| Goal | A desired state, owner, standing, status, versions and source support. | Proposed and declared remain different; Goal closure is distinct from assessment checks. [model.ts:11](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/model.ts:11) |
| Assessment / Gap | An assessment of that Goal version with completion checks, currentness, questions and evidence. | A check can be satisfied, unsatisfied, blocked or unknown. Assessment can be unassessed/current/stale/unavailable with separate refresh state. [model.ts:80](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/model.ts:80) |
| Intervention | A source-backed request for a particular Person to act or confirm, tied to a check. | A saved reply is input; it does not establish completion. [model.ts:29](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/model.ts:29), [PRODUCT.md:12](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/PRODUCT.md:12) |
| Supporting inquiry | An admitted factual question whose resolution would improve the assessment. | The generic answer form is available without proving that this Person is its recipient; it is not equivalent to a personal intervention. [GoalFeedback.tsx:65](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalFeedback.tsx:65), [GoalFeedback.tsx:283](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalFeedback.tsx:283) |
| Next recommendation | A question, action or supporting Goal proposed for the current assessment. | Acceptance can open investigation, create/reuse a supporting Goal, open a decision request or record recommendation adoption. It is not automatically execution. [model.ts:143](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/model.ts:143), [GoalBrief.tsx:849](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalBrief.tsx:849) |
| Decision / approval / delegation request | An unresolved choice backed by matching human authority. | Explicit choice and receipt; external communication remains separate. Waiting-on-you derives from open Decisions. [decisions.py:231](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/decisions.py:231) |
| Work / job / case | A native execution request, plan, scoped actions, waits, results and assessed outcome. | Queued/running/waiting/needs-attention/completed/failed/cancelled. Waiting can require a human decision or external event. [model.ts:739](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/model.ts:739) |
| Work request | An agreement about capability, quantity, unit, destination, specification, deadline and acceptance criteria. | Request → assessment/information → commitment → work started → delivery → acceptance / learning. It can contain native Work. [CapabilityRequests.tsx:552](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/CapabilityRequests.tsx:552), [CapabilityRequests.tsx:735](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/CapabilityRequests.tsx:735), [CapabilityRequests.tsx:834](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/CapabilityRequests.tsx:834) |
| Method / workflow | A reusable way of carrying out Work, with scope, inputs, rules, checks and stop conditions. | Drafting, input, review, trial, verification, save review, promotion, reusable, blocked, cancelled. [workflows.ts:78](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/api/workflows.ts:78) |
| Private writing | Unsent questions, replies, corrections, Goal drafts and follow-ups. | Preserved in an in-memory authenticated app lifetime; export/copy/discard/resume paths. It is not durable native Evidence. [GoalDrafts.tsx:24](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalDrafts.tsx:24), [DraftRecovery.tsx:39](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/DraftRecovery.tsx:39) |

## Current information architecture

The route is one app shell with query-state navigation, not a conventional page-per-feature router.
`view=company`, `view=work`, `view=requests`, `goal=…`, `work=…`, `home=decisions` and `panel=updates`
encode important destinations. Ask-open state and selected Decision are transient. Back/forward
restores location state and folds Ask/Decision. [ui.ts:3](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/state/ui.ts:3), [ui.ts:144](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/state/ui.ts:144)

| Surface | Entry and actual job | Principal states/actions |
| --- | --- | --- |
| Session gate | Initial session read; individual access-secret login on 401. | Loading, unavailable/retry, wrong secret/correct, identity switch with explicit discard or cancel. [App.tsx:148](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/App.tsx:148) |
| Home | Default personal attention entry. | Relevant Goal actions and Decision queue, All/Decisions filter, more cards, Other goals, pinned goals, coverage disclosure, browse company, conditional add Goal. [PersonalGoalHome.tsx:284](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/PersonalGoalHome.tsx:284) |
| Company goals | Browse/search authorized Goal records. | All/pinned, optional grouping, more filters, previews, open Goal, source, related work/changes, paginated loaded scope. [GoalHome.tsx:296](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalHome.tsx:296) |
| Expanded Goal | Read a selected outcome in context. | Outcome/scope, situation, current/historical checks, Your part, connected work, follow-up drafts, next suggestion/adoption, native job controls, assessment/sources/history, Goal options. [GoalBrief.tsx:1426](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalBrief.tsx:1426), [GoalBrief.tsx:1562](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalBrief.tsx:1562), [GoalBrief.tsx:1900](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalBrief.tsx:1900) |
| Ask | Persistent contextual entry from company, Goal, source passage or selected Work. | Ask, report/correct, work intent, interpreted native effect receipts, answer/citations, follow-up, stop/recovery, return to reading. [App.tsx:1632](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/App.tsx:1632), [GoalConversation.tsx:427](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalConversation.tsx:427) |
| Work | Conditional main navigation. | Job list/status filter/detail, refresh, reply/steer/recover, files/upload/download, Ask to start, teach/import walkthrough, advanced native tools/comparisons. [WorkHub.tsx:639](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/WorkHub.tsx:639), [WorkHub.tsx:903](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/WorkHub.tsx:903) |
| Work requests | Conditional peer navigation. | Provider selection, new/revised terms, assessment/question, commitment/resources, work, reports, acceptance, exception/cancellation, learning, originals/history. [CapabilityRequests.tsx:344](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/CapabilityRequests.tsx:344) |
| Workflow review | In an Ask effect receipt, not a main route. | Inspect outcome/context/method/checks/limits, correct case/future scope, run reviewed trial, result, save method separately. [ConversationReceipt.tsx:89](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/ConversationReceipt.tsx:89), [WorkflowReview.tsx:752](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/WorkflowReview.tsx:752) |
| Company updates | Top action / `panel=updates`. | Dated company developments and Goal record changes, topic search in loaded records, separate pagination, sources/Goal impacts, capability disclosure. [GoalUpdates.tsx:71](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalUpdates.tsx:71), [GoalUpdates.tsx:349](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalUpdates.tsx:349) |
| Context utilities | Goal options, not permanent navigation. | Scenario/route alternatives and delegated authority; explicit transitions and scope review. [App.tsx:3522](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/App.tsx:3522), [App.tsx:3791](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/App.tsx:3791) |
| Sources and Unsent writing | Citation/disclosure or top recovery entry. | Read original and return; copy/resume/review changed scope/discard writing. [DraftRecovery.tsx:55](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/DraftRecovery.tsx:55) |
| Separate trial onboarding | Independently launched operator-facing Python web UI, outside the React founder shell. | Operator bootstrap/session, Connect Slack/Notion, external OAuth callback, selected conversations/pages and Save disabled trial configuration. [trial_onboarding_http.py:51](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/trial_onboarding_http.py:51), [trial_onboarding_http.py:171](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/trial_onboarding_http.py:171), [run_trial_onboarding.py:26](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/scripts/run_trial_onboarding.py:26) |

No onboarding, connector-management, roster administration or generic company-Object browser is a
main section in the exhaustive React section union. This is the founder-shell boundary, not an
absence claim about the repository. `TrialOnboardingWebApp` is a separate operator trial interface
launched by `scripts/run_trial_onboarding.py`; its source shows Slack/Notion OAuth and resource
selection. This source pass did not launch it, acquire credentials, follow external OAuth or prove
an end-to-end connection back into the founder product. The main-shell handoff remains a separate
discoverability/operating question.

## How information and action move

```mermaid
flowchart TD
  Sources[Approved company originals] --> Evidence[Immutable Evidence and source identity]
  Evidence --> Understanding[Derived company understanding and history]
  Understanding --> Goals[Goals and their relationships]
  Understanding --> Updates[Company updates]
  Goals --> Assessment[Version-bound assessment and completion checks]
  Assessment --> Home[Personal Goal attention]
  Decisions[Authorized open Decisions] --> Home
  Home --> Goal[Expanded Goal]
  Goals --> Goal
  Goal --> Ask[Contextual Ask]
  Updates --> Ask
  Evidence --> Ask
  Ask --> Answer[Cited answer and native effect receipt]
  Answer --> Report[Attributed report queued for processing]
  Report --> Evidence
  Answer --> Method[Selected or proposed method review]
  Method --> Trial[Explicitly reviewed trial / Work case]
  Trial --> Result[Work result and checks]
  Result --> Reuse[Separate future-scope approval]
  Goal --> Next[Suggested next action]
  Next --> Adopt[Explicit adoption / question / supporting Goal]
  Next --> Start[Separately permitted Work start]
  Requests[Work request contract] --> Commitment[Human commitment / delivery / acceptance]
  Commitment --> Trial
  Trial --> Wait[Human input or external-event wait]
  Wait --> Work[Work view or saved job receipt]
```

This graph is a domain/navigation reconstruction, not an executed transition-coverage graph.
In particular, native Work waits do not flow into the current Home waiting contract. Ask can also
perform bounded native controls through a direct human instruction; method approval is not the
only possible control in a later saved conversation.

Ask is not only question answering. Current interpretation can record an attributed report,
prepare Work, create a method-authoring review when no applicable saved method is available, or
record a supported control against an authorized exact Work/method reference. Verbatim current
instruction and native checks prevent source quotations from becoming controls.
[conversation.py:49](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/product/conversation.py:49),
[conversation.py:132](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/product/conversation.py:132),
[conversation.py:226](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/product/conversation.py:226).
This source inspection does not establish how reliably a live model interprets any particular phrase.

## Representative end-to-end journeys and completion boundaries

| Founder journey | Implemented path | What counts as success | Interruption / remaining uncertainty |
| --- | --- | --- | --- |
| First arrival | Individual secret → authorized Home; no personal relevance → browse company Goals; conditional add Goal. | Can reach relevant existing company context and understand what it covers. | How the user receives the secret, identifies the responsible operator or knows source setup is complete is outside the in-app route. |
| "What needs me?" | Home → relevant Goal/request → selected check or Decision. | Resolves an actual human request, or understands none is recorded in this view. | Home is not an aggregate of Work/job/request-contract waits. Missing/stale assessment coverage is separately disclosed. |
| "What is happening across the company?" | Company goals, grouped relations, Company updates, contextual Ask and related Goals. | Understands business situation and connections, not just a count of records. | No single company-wide synthesis outcome is established by route coverage; semantic completeness is unverified. |
| Understand a concern | Open Goal → situation/check → original → Ask with selected context → answer → return. | Receives supported understanding with factual uncertainty and original source accessible. | Rendered focus, reading position, latency and semantic answer quality require separate proof. |
| Supply a correction | Goal follow-up or Ask report/correction → recorded report → reassessment when permitted. | Correct attributed input is saved and eventually reflected in current derived understanding. | A saved report/reply is not assessment completion. Native receipt and subsequent assessment are separate. |
| Start useful work | Ask for outcome → selected/proposed method → required input correction → review → run → Work result. | The intended business effect/result is independently satisfied, within permitted scope. | Method drafting alone, rejected inputs or a completed transport are insufficient. No live behavior was exercised by this scope. |
| Adopt a recommendation | Goal next step → type-specific review → open question/supporting Goal/decision request or adopt recommendation. | The described native record is created/recorded. | External execution and communication are separate, explicitly stated. [GoalBrief.tsx:928](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalBrief.tsx:928) |
| Arrange delivery | Work requests → choose provider/capability → terms → assess/answer → human commitment → execution/report → acceptance → learning. | Agreed delivery is fulfilled/accepted, not merely a request saved. | Domain fit for a general founder task is an open product question. |
| Return while work runs | Open saved Work/Goal/Ask receipt → freshly authorized read → respond to current wait or inspect result. | Resume the same case without duplicate effects or losing scope. | Home does not supply a unified work-wait entry. Browser restart and unsent writing have different persistence. |
| Reuse a method | Complete trial → check result → approve future scope → later Ask selects saved method. | Approved method can be used for a matching future case. | No top-level saved-method catalog is represented by current frontend routes; discoverability/retrieval needs runtime corroboration. |
| Sign out/restart/switch person | Lock → same-person sign-in preserves in-memory writing; changing person requires discard review. | Reads/actions belong to the correct person; writing is not handed to another user. | Full reload loses unsent writing; saved native answers/work have independent custody. [alpen-hosted-pilot-20261102.md:108](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/runbooks/alpen-hosted-pilot-20261102.md:108) |

## Separate Goal landscape prototype

The `web/src/prototypes/goal-landscape/` experience is not the native product's Goal implementation.
It starts from `/snapshot.json` and renders `GoalLandscapePrototype`, while native App mounts
`GoalBrief`. [main.tsx:8](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/prototypes/goal-landscape/main.tsx:8),
[App.tsx:2453](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/App.tsx:2453).

Its header explains that overview wording is curated for design review; originals/requests remain
available; new answers, company changes and sends are disabled. Ask/follow-up writing stays in
preview memory, while additions/drafts persist only in that browser.
[prototype.tsx:653](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/prototypes/goal-landscape/prototype.tsx:653)

Additions are a separate local document, scoped by tenant/person, with kinds requirement/Goal/action,
required/helpful relations, optional native-check attachment, history, archive/restore and draft
review. They do not change native assessment conditions or grant action authority.
[additions.ts:10](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/prototypes/goal-landscape/additions.ts:10),
[additions.ts:26](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/prototypes/goal-landscape/additions.ts:26),
[additions.ts:129](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/prototypes/goal-landscape/additions.ts:129).

A prototype interaction that appears clearer cannot be counted as a native product improvement;
native actions cannot be counted as implemented in the prototype. Curated overview quality does not
establish autonomous semantic quality. The prototype's explicit disabled boundaries are planned
scope, not permission failures to "repair" during this audit.

## Product ambiguities to preserve for judgment

1. Does "Home" promise all the founder's outstanding input or only Goal/Decision attention? The
   current label is broad; the contract is narrow.
2. Is the primary product contract a company mental map, a Goal directory, or a work assistant?
   The repository supports all three intents, but their integration and prioritization are not
   established by source consistency alone.
3. Which founder situations belong in Work versus Work requests? They have separate native
   lifecycles, but their peer names do not explain the routing decision at entry.
4. Who owns a missing/stale assessment or unavailable capability: the founder, a human operator or
   a bounded background process? A message that an administrator can enable updates does not
   establish an operational handoff.
5. How much of a reusable method should a founder need to understand before accomplishing a
   one-off outcome? Explicit authority and future reuse approval are necessary; whether every
   intermediate concept needs equal product visibility is a separate design decision.
6. What recovery guarantee should private writing offer across a crash/full reload? Current
   in-memory privacy is explicit engineering intent; persistent recovery is not implemented.
7. What counts as a sufficiently complete company picture when Goal assessments, loaded pages,
   source snapshots and recent evidence can have different coverage/currentness? Present types
   distinguish many states, but do not establish founder comprehension.

## Coverage and evidence accounting

Reconstructed: main navigation and query routes; session/role distinctions; Home attention
selection; Goal/check/Next/Decision semantics; Ask interpretation and receipts; Work/files;
request contracts; method lifecycle; source/writing returns; operator onboarding/roster boundary;
and the separate prototype's persistence/action boundary.

Not executed in this scope: UI clicks/typing, screenshot inspection, keyboard/screen-reader paths,
viewport qualification, performance measurement, analytics review, source acquisition, database
or native mutation flows, paid/live-model behavior, production operation or founder research.
This is inventory/source coverage and cannot be labeled runtime journey coverage. No application
behavior changed; no unrelated application tests were run.
