# Plant pilot foundations: source review and minimal extension

Date: 2026-11-10. Status: design review; proposed changes are not implemented.

Follow-on: [branch-specific implementation plan](../plans/work-context-and-walkthroughs-20261110.md)
with contracts, sequence, native/model/participant gates and compatibility accounting.

## Finding

Fyralis already has most of the semantic foundations behind the seven proposed features.
The smallest useful addition connects those foundations through explicit work context,
an ordinary inquiry walkthrough, contact eligibility and a useful authorized reading surface.
Operational changes can then use the existing reviewed-method, Work and outcome paths.

A walkthrough to understand someone's work and a reviewed method to execute work have different
completion conditions. The first may end with an attributed explanation, a useful unknown or no
action. The second has trial, qualification, activation and execution authority. Preserve both.

## Inspected source and evidence boundary

- Inquiry candidate: `codex/learning-from-people-20261109` at `340b7557`, clean before this report.
- Consolidated pilot worktree: `codex/pilot-understand-ask-20261109` at `ae228130`, with 26 tracked
  local modifications at inspection. Its current files are not identical to its committed base.
- Shared workspace: `codex/company-harness-20261023` at `48b73198`, with 118 tracked local
  modifications at inspection, including newer workflow, access and frontend work.
- The inquiry branch contains the general human loop. The other inspected worktrees do not contain
  its `human_requests.py` or `HumanQuestions.tsx`. Shared workflow/Ask/UI files also differ.
  Treat these as separate candidates, not one already integrated product.
- The experimental operating-program-library worktree was consulted for its documented value
  comparison. It is not a prerequisite or assumed active subsystem of the inquiry candidate.

Current source, typed contracts, composition and selected test assertions were inspected. The
existing inquiry source-bound native proof was checked and matches the inquiry candidate.
No application tests, company database operations, model calls, employee messages or deployment
were performed. Prior receipts remain prior evidence; no qualification transfers across worktrees.

## Existing end-to-end owners

1. Source onboarding and raw custody acquire authorized originals; normalization and canonical
   admission retain source identity, revisions, authorship, dates and access.
2. Identity, Objects and Assimilation turn admitted originals into supported observed State.
   State has versioned entries, history, observed/synthesized formation, support lineage,
   grounded/contextual objects and effective times.
3. Scientific Learning examines State histories, searches originals, synthesizes understanding,
   publishes descriptive capabilities and maintains canonical investigations.
4. Ordinary Learning can issue a grounded human question. `HumanInquiryService` is also the
   implementation behind the compatibility name `CapabilityInquiryService`; there is one service.
5. Human replies and voluntary reports save as immutable Evidence before inference.
   The explicitly authorized `HumanInquiryWorker` uses native intake and targeted reconsideration.
   `PilotAutomationLoop` processes a bounded human contribution before ordinary Learning.
6. The canonical inquiry retains its current account and remaining need. Authorized Ask can
   provide another reader a cited answer; saved results have existing replay and source custody.
7. Descriptive capabilities, reviewed executable methods, Work, Decisions and Goal Outcomes
   cover different parts of applying understanding and evaluating subsequent evidence.

## Proposed feature mapped to the existing foundation

| Proposed feature | Existing foundation | Actual extension |
| --- | --- | --- |
| Guided walkthrough | Ordinary human reports, HumanInquiryNeed, same-inquiry follow-up, canonical current account; conversational workflow teaching also exists for executable methods. | A general understanding entry through the existing composer/report path, then native intake and ordinary inquiry review. A narrative alone must work without artifacts, Work, a Goal or a fabricated capability. |
| Capture during work | Save-before-reasoning, authenticated human author, corrections, request replay, scoped browser drafts, document/source custody. | Explicit reporting owner, subject and event context; optional field media after a real capture need is selected. Browser drafts and offline export adapters do not establish durable offline mobile submission. |
| Practical plant map | Objects/aliases/source references, State's object links and histories, capability providers, steps and handoffs. | An authorized work-centered view and source-specific identity mappings. Represent selected equipment/processes using current kinds; source identifiers and units come from the actual source. A new manufacturing ontology or graph database is unnecessary for this slice. |
| Better investigation and attention | Discovery and hypothesis prompts, semantic inquiry matching/reuse, recipient evidence, daily caps, snooze, decline, referral and targeted review. | Reuse those judgments. Add trusted contact windows/eligibility only for the chosen workflow, apply them to current delivery, and use practitioner feedback to correct specific quality failures. |
| Handover/situation view | Native State/history, CurrentInquiry, cited Ask and saved answers, source reading, existing Home/Goal/Work presentations. | A concise view for a selected process/line and time window, including reported changes, constraints, unresolved questions and relevant operating knowledge. Reading must not create a new autonomous synthesis job. |
| Reusable operating knowledge | CapabilityDefinition already has inputs, outputs, conditions, exclusions, unknowns, steps, components and handoffs; versioned episodes and descriptive grounding retain actual evidence limits. | Make the existing authorized catalog readable in the work context. Preserve descriptive practice versus an approved executable binding; expose freshness/review warnings. Do not add another SOP truth store. |
| Improvement follow-through | Reviewed workflow teaching/trials/qualification, existing Work/Requests/Decisions, Goal expectations, observed outcomes and maintenance. | Surface the appropriate existing path. Use Goal Outcomes for a real accepted Goal/Next expectation; use inquiry conditions and linked observations for ordinary learning. Task completion and reported effects do not establish causal business improvement. |

### Important boundaries found in code

- [HumanFeedbackRequest](../../src/fyralis/app/goal_clarifications.py) currently carries text,
  kind, optional Goal/version and quoted context. It has no typed subject or event-time selection.
  A no-Goal report with multiple permitted reporting owners is rejected with an instruction to
  choose a Goal. Explicit owner selection closes that actual usability/contract gap.
  Question replies have an exact correction-evidence field; voluntary reports have a correction
  kind but no typed correction target. A walkthrough needs that existing lineage pattern too.
- [review_report](../../src/fyralis/app/capability_inquiries.py) loads observed anchors from the
  report owner and takes up to 64. It does not select an explicit process/equipment subject.
  It rejects when no accessible owner anchor exists. The Alpen trial began with restored State;
  it does not qualify bootstrap from a first oral explanation.
- [HumanInquiryNeed](../../src/fyralis/semantic_loop/capability_inquiries.py) requires actual
  observed-State anchors and focus objects. Intake of the first explanation should supply genuine
  anchors before review. Missing anchors must remain an explicit saved/needs-context condition;
  neither fabricated State nor relaxed evidence admission is an appropriate shortcut.
- [TeachingCapture](../../src/fyralis/app/demonstrations.py) requires artifacts and bounded steps.
  Its capture reader and host authorization must be installed. Advanced capture in Work is not an
  artifact-free interview API.
- Conversational [workflow authoring](../../src/fyralis/app/workflow_authoring.py) already accepts
  descriptions, corrections, trial approval and explicit future-use consent. Its method contract
  binds installed tools and native preparation. Reuse it when a person chooses an executable
  result; do not force exploratory explanation into its trial/activation lifecycle.
- [HumanRequestStore](../../src/fyralis/app/human_requests.py) is a small interaction projection,
  not a shift calendar or a global value-ranking service. Current native inquiry matching already
  addresses semantic reuse; verbatim delivery checks are a separate control.
- The active [human inquiry guide](../../src/fyralis/semantic_loop/capability_inquiries.py) already
  covers consequential unknowns, successful practices, neutral questions, correction, referral,
  uncertainty, evidence choice and observable tests. Add short walkthrough-specific guidance only
  if a focused case exposes a missing behavior. Increasing prompt size is not evidence of quality.
- [ProductAskRequest](../../src/fyralis/product/ask.py) supports Goal, Work and a selected State
  entry. Equipment/process reading needs explicit authorized subject context, not an implicit
  assumption that the actor is the subject or a hard filter that drops adjacent evidence.
- [GoalOutcomeService](../../src/fyralis/app/goal_outcomes.py) already has maintenance for changed
  observations and review timers. Its expectation originates in a real accepted Next episode;
  it is not a general experiment record for every inquiry.
- Source onboarding's `machine_sources` denotes machine-credential providers such as Fireflies
  and Grafana. Its existence is not evidence of PLC, historian or plant-device integration.

## Smallest implementation packages

### 1. Context-aware reporting and walkthrough entry

Extend the existing human report request with explicit permitted owner selection and bounded
subject/event context. Preserve the user's original words and distinguish event time from source
creation and submission times. References are discovery context; native readers must authorize them.
Reuse the answer path's exact correction-target pattern for voluntary-report corrections, retaining
the original and appending one new attributed report rather than overwriting either account.

Carry this context through the existing append writer, event payload, identity/Assimilation and
targeted review. Select real supported State anchors for the chosen subjects after intake.
Handle an absent anchor visibly without losing the report or silently dispatching repeated work.

Add a small "Explain this work" entry using the existing composer and contribution history.
The employee starts with a real example; the existing inquiry asks one useful follow-up about
cues, choices, conditions or exceptions. Every accepted turn follows the ordinary evidence path.
Do not create a second interview transcript database or semantic coordinator.

Affected owners: `goal_clarifications.py`, `human_goal_evidence.py`, the existing human service/
worker and HTTP DTOs, composer/HumanQuestions, typed frontend models and source-bound proof inputs.
Existing JSON event payloads and Evidence attributes should be evaluated before adding a migration.

### 2. Work-centered understanding and handover reading

Add a thin authorized projection over current Objects/State, capabilities and inquiries, plus a
source-cited saved answer when interpretation is requested. Select a process/line and explicit
period; include supported changes, current limits and remaining questions.

Use current native readers and actual source references. Preserve as-assessed versions, access
withdrawal, currentness and coverage warnings. Keep relationships to neighboring equipment/teams
available where relevant. Do not maintain a parallel editable summary as company truth.

This single surface supplies the first useful plant map, situation account, handover material
and readable operating knowledge. Richer visualization is unnecessary to prove its value.

### 3. Contact policy and focused quality correction

Use the existing trusted team configuration for the selected contact windows and person scope.
Apply timing to the existing request eligibility/delivery path while preserving snoozes, declines,
limits and human pauses. Start with employee-opened review; an external reminder adapter is a
separate delivery choice, not a prerequisite for inquiry reasoning.

Keep semantic selection in current Learning. Reuse its inquiry matching and responsibility
evidence. Qualify walkthroughs, successful practices, wrong premise, uncertain owner, conflicting
accounts, already-known answer and justified no-question outcomes. Correct only demonstrated
prompt/runtime defects. Compare usefulness and employee effort, not valid-output counts.

### 4. Existing decision and outcome paths in context

From the work-centered view, offer the appropriate explicit next step: investigate further,
record a decision, review a proposed method or record what happened. Install only the selected
existing path under its real rights.

For an adopted Goal/Next episode, use existing expectations, observations and outcome maintenance.
For an ordinary inquiry, retain the discriminating observation in its resolution/next-needed and
admit subsequent evidence through the same report/source route. A separate general experiment
subsystem is not needed to prove this first learning-and-improvement loop.

### 5. Conditional capture/source adapters

Select these after seeing the plant's actual workflow: reviewed voice transcription, a necessary
photo/document extraction route, durable offline submission, translation or a missing plant-source
normalizer. Each feeds the same original custody and Evidence pipeline. Existing offline company
export tooling is not mobile offline support; transcript ingestion is not on-device recording.
Explicit unsupported inputs remain visible. Add only the adapter required for the chosen workflow.

## Integration, lifecycle and proof

Before implementation, freeze the selected combination of inquiry, source, access/UI and any
required Work behavior. Inventory independent incoming changes and retain the existing
consolidation guarantees. Work has deliberately unpromoted changes; an analysis is not a request
to activate all of them or to resume old company/model campaigns.

Preserve the current semantic stores, canonical inquiry IDs, human-report writer, capability
versions, source histories, execution authority, budgets and pauses. Add only typed context,
small interaction/read surfaces and the selected contact/capture adaptation. Modify their active
producers and consumers, public snapshots and source-bound gate inputs together. No runtime
contract is retired merely by this recommendation; no new compatibility store is proposed.

The first acceptance flow should prove:

1. A selected real record or first artifact-free human explanation enters native custody.
   Include no initial State and no Goal; any new State must derive from that actual explanation.
2. A person with multiple reporting scopes selects the correct owner/process; unauthorized context
   fails before disclosure, and an explicitly corrected scope succeeds without losing the draft.
3. Native Learning chooses a useful unknown and source-supported recipient without being given
   the intended fact, person and conclusion. Already-answered/no-question cases also work.
4. A reply saves with models unavailable, then authorized intake/review uses that exact original,
   corrects a premise and preserves the same inquiry. Include the no-State-change path.
5. A distinct permitted reader receives a useful work/shift account with actual citations.
   A later contradiction updates or qualifies the account and reusable knowledge.
6. Restart/retry/access withdrawal and restoration preserve accepted work, source custody,
   contact controls and original pauses. Reuse existing matching proof for unchanged paths.
7. A real selected decision/improvement uses its existing native authority and outcome path.
   Practitioner review evaluates useful understanding and observed decision benefit separately
   from successful execution or replay.

Start with authored/native checks on the affected interfaces, then a separately authorized bounded
model and participant trial. The new source-bound gate must pass inside the live runner before
spend. Current native proof and the archived Alpen episode support existing boundaries only;
they do not establish the proposed extensions, employee value, field capture or production readiness.

This review changes documentation only. It neither creates a new architectural decision nor
records a human agreement to defer implementation, so current/journey/decisions/todo are unchanged.
