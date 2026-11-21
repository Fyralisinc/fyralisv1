# Fyralis Work

**System guide for independent review · November 20, 2026**

[Product aim](#1-what-we-are-trying-to-achieve) · [Architecture](#2-the-system-at-a-glance) · [Planning](#4-from-the-goal-to-executable-work) · [Execution](#5-inside-the-work-executor) · [Integrations](#6-tools-accounts-and-integrations) · [Recovery](#8-waiting-steering-and-recovery) · [Aster walkthrough](#10-worked-example--aster-boreal-and-cedar) · [Open issues](#what-remains-unresolved) · [Code contracts](#12-key-code-contracts) · [Aster receipts](#13-aster-evidence-record)

## 1. What we are trying to achieve

Fyralis should make it easier for a founder or executive to understand and run their company. It should understand the business well enough to connect fragmented records, explain what matters now, and take responsibility for moving a real outcome forward. A founder who opens a Goal and says **“Complete this goal”** should be able to get on with their day. Fyralis should gather the context, choose a course of action, adapt to new information, coordinate with people and tools, and return with an outcome the founder can trust. The founder should retain the ability to steer, pause, and decide anything that requires their judgment or authority.

The experience starts with an overloaded person who already has too many loose ends. Home should help them see why something needs them. The expanded Goal should explain what success means and what Fyralis has checked. Work should make the current step and its blocker immediately obvious, with completed and remaining steps available on demand. A request for judgment should arrive with the relevant facts, exact proposed action, and consequence of approval. The same Work link should make sense after a restart, a replanned draft, or verified completion. The user should feel that Fyralis understands the situation and has taken responsibility for the follow-through.

**The product test is whether an ordinary user can delegate an outcome and leave Fyralis to handle the work that follows.** Running a tool, publishing a document, and closing a Goal are different milestones. Each matters when it advances the actual company outcome. The system must also handle work it can only partially complete, including a precise, actionable explanation of what it is waiting for and who can move it forward. Fyralis product purpose (`docs/reports/product-purpose-map-20261102.md`) · Company-understanding system guide (`docs/fyralis-vision-and-system.md`)

### Review scope and evidence

This standalone guide includes the system description, selected current Python contracts, and the saved Aster results needed for review. It reflects the local working source based on commit `48b73198` and pilot records spanning different runtime snapshots. The working tree contained changes beyond that commit. Paths identify where the author checked a claim and serve as optional provenance. The inline excerpts support review of the recorded behavior. Independent replay would require the corresponding source and pilot fixture.

## 2. The system at a glance

```mermaid
flowchart TD
    Sources["Company records and live tool observations"] --> Evidence["Evidence, Objects, State, Learning"]
    Evidence --> Gap["Goal Gap: what is true and what remains"]
    Home["Home and expanded Goal"] --> Ask["Ask or an explicit Work launch"]
    Ask --> Pursuit["Goal pursuit and stable Work assignment"]
    Pursuit --> Gap
    Gap --> Next["Goal Next: select a feasible intervention"]
    Next --> Prepare["Prepare: author or bind a method"]
    Prepare --> Work["Work: plan, act, wait, and recover"]
    Authority["Current authority, limits, and exact approval"] --> Work
    Work --> Tools["Installed tools, native adapters, and MCP"]
    Tools --> Journal["Durable action and result records"]
    Journal --> Verify["Independent effect or result verification"]
    Verify --> Reassess["Update Goal assessment and evaluate outcomes"]
    Reassess --> Next
    Reassess --> Close["Canonical Goal closure when supported"]
    Work --> View["Original Work link: progress, decisions, and history"]
    Close --> View
```

| Term | Role and lifecycle |
| --- | --- |
| **Goal** | The versioned business outcome. Its desired state and supporting evidence determine what achievement means. A change in requirements can change what must be done. |
| **Gap** | The evidence-grounded assessment of where the company currently stands relative to the Goal. It records what appears met, unmet, or uncertain. |
| **Next** | A released proposal for the next useful intervention, inquiry, decision, or dependency, pinned to the Goal and its current assessment. |
| **Goal pursuit** | The durable coordination loop for one delegation. It holds the exact instruction, Goal version, effective grant, allowance, current phase, and active intervention. |
| **Work assignment** | The stable user-facing identity through which the pursuit, current Work, verified results, and earlier runs are reopened. Preserve this identity when recovering the same delegation. |
| **Work request and frame** | The admitted contract for an intervention, and its changing durable execution record. The frame holds the plan, attempts, waits, decisions, and results. One Goal can require several successive Work interventions. |
| **Method** | A description of how to do a class of work. It may be authored for one case or selected from an existing capability binding. A versioned saved method still has to be bound to this case. |
| **Tool and installation** | A versioned operation and the concrete account or connection through which an authorized actor can use it. A tool name alone has no authority. |
| **Exact approval** | A durable decision by the required actor about a specific planned effect and its basis. A changed effect or material change in its basis can require a new decision. |
| **Effect verification** | Evidence that the work actually produced the approved result, such as an independent read of the saved Jira record. |
| **Goal achievement and attribution** | Achievement answers whether the desired state now holds. Attribution asks what the intervention contributed. These questions and their evidence can differ. |

Runtime entry points are the pursuit coordinator (`src/fyralis/app/goal_pursuit.py`), pursuit contract (`src/fyralis/execution/goal_pursuit.py`), Work contracts (`src/fyralis/execution/contracts.py`), Work service (`src/fyralis/execution/service.py`), and assignment projection (`src/fyralis/product/work_assignments.py`).

## 3. From company understanding to an admitted assignment

### Company knowledge and live observations

Evidence is the record of a source at a particular identity and revision, with provenance and an access label. Objects give stable identities to people, organizations, systems, and other subjects. Assimilation and Learning can turn the available evidence into versioned State, investigate conflicts, and retain open inquiries. Ask and Goal assessments use that understanding to decide where to look and what a source means. An issued original or a fresh scoped tool observation can settle a consequential fact, such as the current capacity revision, more directly than a prior summary.

Background context is useful for discovering the situation. Current preconditions come from eligible evidence, and live account access comes from the applicable execution grant. A tool call can establish a narrow current observation. Where an installation captures tool results or artifacts as Evidence, the resulting record must preserve scope, source identity, and access restrictions. Company knowledge lifecycle (`docs/fyralis-vision-and-system.md`) · Company Work installation and output capture (`src/fyralis/app/company_work_installation.py`) · Work grounding (`src/fyralis/execution/grounding.py`)

### Entry points and intent

| Entry point | What flows into Work | Where to inspect |
| --- | --- | --- |
| **Ask Fyralis** | A signed user request, available conversation and subject context, and an interpreted action. In a pinned Goal conversation, a direct delegation such as “Complete this goal” can enter the Goal pursuit path. Explanation, quoted instructions, and delegated action have different semantics. Existing Work can be steered through a scoped request that explicitly addresses it. | `src/fyralis/product/ask.py` · `tests/product/test_work_context_ask.py` |
| **Expanded Goal** | The current Goal and version, authorized owner or actor, and the explicit action or conversational instruction. Goal Work routes support launch and versioned pursuit controls. Goal and Work can read the same assignment. | `src/fyralis/product/goal_work.py` · `web/src/app/GoalWorkLaunch.tsx` |
| **Direct Work and saved capability** | An explicitly submitted request or selected executable binding with admitted inputs, tools, checks, and scope. The shared Work executor runs it. Independent Work can finish without a Goal lifecycle. | `src/fyralis/product/work.py` · `src/fyralis/app/capability_execution.py` |
| **Accepted capability request** | An agreement to deliver a scoped result, with its own requester/provider terms and evidence. The request service supplies the accepted basis and uses the shared execution path. Review of the agreement and execution of its Work remain distinct. | `src/fyralis/app/capability_request_work.py` |

Admission pins the requester, Goal and version where applicable, instruction, tool and resource scope, command identity, and finite allowance. A replay of the same command should return the same admission. A changed instruction is applied through a deliberate, authorized control. Material changes can require a different admission. A signed read of the original assignment resolves the currently authorized successor rather than adopting whatever job happens to have the newest timestamp. Pursuit admission store (`src/fyralis/execution/goal_pursuit_store.py`) · Assignment projection (`src/fyralis/product/work_assignments.py`) · Native handoff and replay cases (`docs/reports/goal-to-work-handoff-coverage-20261120.md`)

## 4. From the Goal to executable work

The pursuit coordinator advances through `assess → select → handoff → execute → observe → reassess`. Reassessment can release another intervention, enter a durable wait, expose a blocker, or close the Goal. Already-achieved Goals can close on supported current evidence. The presently attached Work intervention has its own lifecycle and smaller completion criteria. It can contain several ordered operations and bounded parallel reads. The pursuit retains one current Work pointer, with history and separately admitted dependencies. This matters when reasoning about concurrent work at different levels. Coordinator (`src/fyralis/app/goal_pursuit.py`) · Pursuit state and validation (`src/fyralis/execution/goal_pursuit.py`)

| Stage | Model or application responsibility | What the next stage may rely on |
| --- | --- | --- |
| **Goal Gap** | Assess the current Goal against authorized sources and observations. Report the outstanding condition, contradictions, and uncertainty. For an execution reassessment, a compact packet can already contain the current admitted originals and native Work results. | A frozen, current assessment with a known Goal version and admitted evidence. The Goal retains its own versioned requirements. `src/fyralis/app/goal_gaps.py` |
| **Goal Next** | Choose an intervention from the current evidence, outstanding condition, and supported choices. Choices can include a scoped factual inquiry, a company decision, an executable action or method, an eligible dependency, or insufficient context. | A released proposal pinned to the assessment. Tool offers describe effective scope, schemas, and supported verification as available. The runtime checks references and currentness. A write requires separate execution admission and any applicable approval. `src/fyralis/app/goal_next.py` · `src/fyralis/app/goal_next_acceptance.py` · `src/fyralis/providers/goal_next_wire.py` |
| **Author or select** | Author a bounded one-off method from issued tools and resources, or select an authorized saved binding and version. Identify prerequisites, how each input is obtained or authored, and how the result will be checked. | An exact method and case-specific basis. Model-created content can be a planned output, such as a drafted partner email. A draft still needs the eligible destination and approval before publishing. `src/fyralis/app/workflow_authoring.py` · `src/fyralis/providers/workflow_authoring.py` |
| **Bind and compile** | Resolve the case's inputs, resources, operation identities, versions, checks, decisions, and dependency paths. A parent method can compose authorized child methods whose steps and reference paths survive compilation. Validate scoped resources and exact verification. | An executable Work request with bound steps, handoffs, and constraints. Missing or invalid values can return targeted feedback for correction. Neither a model proposal nor a saved method can expand authority. `src/fyralis/execution/preparation.py` · `src/fyralis/execution/preparation_validation.py` · `src/fyralis/app/capability_execution.py` |
| **Adopt and issue** | Tie the released Next, its Goal version and assessment, and the compiled intervention to the admitted pursuit and Work identity. Resolve interrupted issuance against the same reserved identity. | A durable Work request and Goal intervention basis. Retrying a lost response resolves the committed admission under the same identity. `src/fyralis/app/goal_pursuit.py` · `src/fyralis/execution/goal_pursuit_store.py` |

The cold Aster model requested staffing per partner time window. The Calendar operation could return aggregate Friday hours and a revision. Authoring encountered that mismatch downstream. The schema supplied to Next now enables checking the requested field earlier. A subsequent native reproduction found that a field can exist in the schema while the compiled method omits its producing operation. A method can also include a producer whose result is skipped at runtime. The current path checks compiled producer coverage and retains the actual required result at completion. These checks establish that a specific result survived the intervention. The business meaning of that result still needs evidence-grounded judgment. Cold run (`artifacts/alpen-aster-cold-20261120/closeout.md`) · Required-output regression and recovery (`tests/product/test_goal_work_required_outputs.py`) · Handoff coverage and proof (`docs/reports/goal-to-work-handoff-coverage-20261120.md`)

### Saving and reusing a method

In the one-off path, the authored method serves the current intervention. Work can also accept reviewed workflow teaching or demonstration evidence and publish a reusable version through a separate capability lifecycle. The authoring store keeps the proposal and its review trail. Qualification can exercise the expected inputs, artifacts, and decisions. Publishing a binding defines what operations and checks can run for eligible callers. At reuse, the preparation service resolves the new case and rechecks the actor, issued resource references, current binding, and any required decisions. A prior successful execution helps establish that the method can work under its tested conditions. Each new case supplies its own evidence, scope, and permission. Authoring persistence (`src/fyralis/app/workflow_authoring_store.py`) · Workflow learning publisher (`src/fyralis/app/workflow_learning.py`) · Qualification (`src/fyralis/app/workflow_qualification.py`) · Composition test (`tests/product/test_goal_work_components.py`)

## 5. Inside the Work executor

### The admitted request and the changing frame

A `WorkRequest` specifies the outcome of the intervention, admitted tools, resource limits, required checks, deadline, and model and tool ceilings. It can also specify step bindings, required ordering, typed transfers, constraints on arguments, decision requirements, a Goal pin, or a maintenance mandate. A `WorkInput` supplies a typed reference with its version, content, and access label. A `WorkFrame` stores the admission plus the current status, pending commands, recorded results, plan history, approval and wait records, counters, retired commands, and verification state. These records let execution resume without reconstructing the job from a chat transcript.

The Work model proposes a structured action such as plan, invoke, parallel read, inspect, wait, or complete with evidence. The Work service and runner validate the proposal against the current frame. A Work plan can change as the situation changes. The underlying request and authority still constrain the revised plan. For authored steps, the runtime checks required order, readiness, and applicable decisions. A typed handoff pulls a value from the named eligible predecessor result at the declared JSON path and places it into the declared argument of the next tool. It preserves provenance and avoids relying on the model to transcribe a record ID or an amount from memory. Work request, frame, and decision types (`src/fyralis/execution/contracts.py`) · Work model (`src/fyralis/providers/work.py`) · Typed argument transfers (`src/fyralis/execution/handoffs.py`)

### Who does what during a tick

| Component | Responsibility |
| --- | --- |
| **Work service** | Own the durable state machine, controls, proposal admission, reservations, settlement, and completion. Decide whether the current frame can make progress and whether the proposed action is valid. |
| **Work runner** | Assemble bounded model context, supply the scoped catalog, enforce readiness and provenance checks, call the model or dispatcher, and evaluate verification evidence. Use owned-record inspection for evidence too large to carry inline. |
| **Work worker** | Find eligible frames, acquire short execution leases, and advance them or poll eligible deferred operations. Protect committed results across interruptions. Human and provider waits can interact with separately eligible deferred work. |
| **Context and inspection** | Render a bounded working set of current authorized inputs, prior results, and issued record references. Fetch an exact page on demand. Report capacity pressure or inaccessible records without silently replacing needed evidence. |
| **Work store** | Read and write versioned durable frames and control receipts in PostgreSQL. Use compare-and-commit behavior and leases so stale or duplicate workers cannot freely advance the same frame. The action journal separately owns external effect identity. |

Controlled integration exercised two independently ready reads overlapping while one branch failed and retried. The saved sibling remained usable. The parallel decision contract admits two to four distinct read steps. That proof covers a bounded form of parallel execution, with order and data dependencies still enforced. Many-branch planning, concurrent Goal interventions, and simultaneous writes deserve separate evidence. Service (`src/fyralis/execution/service.py`) · Runner (`src/fyralis/execution/runner.py`) · Worker (`src/fyralis/execution/worker.py`) · Context (`src/fyralis/execution/context.py`) · Store (`src/fyralis/execution/store.py`) · Parallel read and job test (`tests/product/test_mcp_work_lifecycle.py`)

## 6. Tools, accounts, and integrations

### The abstraction boundary

An **operation** declares input, the returned shape where available, and the class of effect. A **binding** connects that operation to an installed adapter or MCP server, its exact account and actor, approved resources, and current connection generation. A **grant** further restricts what this assignment may use and where data can go. The tool catalog should be the intersection of what is installed, usable, in scope, and supported for the case. The dispatcher rechecks the actual invocation under current authority. A model-visible description and a provider's account credential answer different questions.

Useful identities are different at each layer. A record called `100` in two accounts denotes two resources. The same account can reconnect with a new generation. A tool invocation identifies one immutable intent within the Work journal. A provider record or job ID identifies a saved object or deferred operation. Where an adapter supports business occurrence identity, overlapping assignments can independently approve the same occurrence and reconcile one shared publication. Writing identical text on a different intended occasion can still be a distinct effect. Tool contracts (`src/fyralis/tools/contracts.py`) · Authority (`src/fyralis/tools/authority.py`) · Dispatcher and binding (`src/fyralis/tools/dispatch.py`) · Effect identity migration (`migrations/tool_execution/014_effect_identity.sql`)

### Native adapters and MCP

| Integration layer | Responsibility and limit |
| --- | --- |
| **Company Work installation** | Assemble approved modules, connections, runtime policy, verifier profiles, result readers, and optional Evidence or artifact capture. The same Work engine consumes the installed operations. |
| **Native adapter** | Use the provider's API or SDK and project provider responses into a bounded domain result. Resolve account-specific resources and support a precondition, readback, or operation identity where the provider allows it. |
| **MCP adapter** | Connect to an MCP session, discover operations and available schemas, and dispatch calls through the same Work binding. MCP describes and carries tool calls. The installation supplies company-specific policy, account and resource scope, classification of effects, trust in verification, and reconciliation behavior. |
| **Artifacts and local work** | Register versioned outputs and read or share them under scoped authority. Work can use project or company readers, tabular operations, and qualified local operations where installed. A published artifact has its own access and verification requirements. |
| **Provider model adapters** | Convert the local context and typed proposals to and from the real model transport. Scripted responses and real-model pilots exercise different aspects of the same boundary. Business and authority checks remain in native code. |

Adding a supported structured read can be a configuration or adapter task. A new write needs a precise account of what approval authorizes, what evidence confirms the effect, and how to handle a lost response. Deferred work also needs a trusted poll or event correlation rule. These requirements depend on what the actual operation does. A delivery verifier needs an authoritative observation of delivery. Installation (`src/fyralis/app/company_work_installation.py`) · MCP connector (`src/fyralis/connectors/operations/mcp.py`) · Artifact custody (`src/fyralis/app/work_artifacts.py`) · Integration lifecycle and tests (`docs/plans/work-tool-integration-lifecycle-20261119.md`)

### What the integrations have actually exercised

- **Native and MCP paths.** The controlled MCP journey exercised the same operation on two accounts, independent parallel reads, a deferred job, exact approval, a lost write response, and verified closure on the original link. A separate bounded real-model pilot recovered a failed read across the two simulated accounts. New Todoist and Jira-to-Todoist pilots showed a real model completing selected cross-tool jobs with simulated data. The saved provider tests represent specific operations and conditions. Two-account study (`artifacts/mcp-real-model-pilot-20261119/closeout.md`) · Todoist study (`artifacts/todoist-mcp-pilot-20261119/closeout.md`) · Jira-to-Todoist study (`artifacts/jira-todoist-pilot-20261119/closeout.md`)
- **Alpen provider breadth.** The adapter expansion tested 20 scoped reads with provider-shaped responses. The operations cover Notion, Fireflies, Gmail, Calendar, Drive, Docs, Sheets, Meet transcripts, Telegram, Mercury, Brex, Ramp, Gusto, Deel, CloudWatch, Grafana, Miro, Figma, DocuSign, and Discord. The controlled stress case combined these with the existing Jira write and verification path. Qualification covers those reads in simulation. Slack, Jira, repository operations, and other existing integrations have separate adapter and pilot evidence. Signal, Carta, accounting systems, and internal dashboards need their own declared operations and qualifications before counting toward coverage. Alpen operation and stress matrix (`docs/plans/alpen-tool-expansion-20261119.md`) · Read projections (`src/fyralis/connectors/operations/alpen_reads.py`)

## 7. Approval, dispatch, and exact verification

1. **Prepare the concrete change.** Work reads the relevant current evidence, drafts the actual payload, binds it to the intended account and record, and checks that independent verification is possible. The approver sees what will happen and the reason they are needed.
2. **Issue the precise decision.** A required decision is created by native guard logic. Its approval binds the applicable actor, exact invocation, current decision or source basis, and expiry under policy. The approver can review, decline, or steer as allowed. General instructions and access to a tool are separate from approval of a particular effect.
3. **Recheck before dispatch.** The runtime checks current authority, version, valid approval, required source revisions, and any expected provider preconditions. A staffing change between review and dispatch can invalidate the draft. The old authorization remains recorded, but the old payload is withheld. The original assignment can reuse the new evidence, revise the plan, and request approval of the new payload.
4. **Reserve, invoke, and settle.** Record the intended command and any supported effect identity before egress. Execute through the installed adapter. Persist the acknowledgement or the uncertain state under that identity. A lost response after a write needs a reconciliation step.
5. **Independently verify the result.** A distinct allowed observation reads the actual provider result. An installed exact verification rule can require the provider record ID and the saved values to match the approved payload on the correct account and resource. A read that merely returns `complete: true` can satisfy its own information check, while stronger proof is required for an exact external effect.

For example, verifying a Jira comment can require reading the comment by the provider-returned ID on the scoped issue and comparing its exact body with the approved text. Reading a different account or an unrelated company file would be irrelevant. Finding the exact email in Sent proves the simulated send record. A delivery requirement calls for separate evidence of delivery. Decision contracts (`src/fyralis/execution/decisions.py`) · Company decision service (`src/fyralis/app/decisions.py`) · Action executor and journal (`src/fyralis/tools/actions.py`) · Exact-readback and stale-approval evidence (`docs/plans/goal-work-handoff-continuity-20261120.md`)

## 8. Waiting, steering, and recovery

The pursuit status, Work status, dispatch phase, and external effect are separate facts. For example, a Work frame can be waiting for a person while an independent deferred export is still eligible to settle. A Work item stopped for attention may contain a confirmed external effect or a reservation whose outcome is unknown. An expired deadline may block new contacts while preserving receipts for inspection and authorized reconciliation. Recovery must use the stored state to determine which action is legal.

| Situation | Required behavior and continuation |
| --- | --- |
| **Missing but obtainable fact** | Identify the scoped source or the person who can supply the fact. If Work asks a question, bind the reply to the exact conversation, request, and eligible sender. Poll or accept the authorized event, persist that observation, and wake the right assignment. |
| **Deferred provider job** | Store the exact job handle, account and status-operation scope. Use the configured poll eligibility or a correlated event. Continue eligible independent work, and use a saved terminal result if the worker restarts after recording it. |
| **Transient read failure** | Distinguish throttle, partial page, empty complete result, denial, and unsupported output. Respect the retry window for retryable reads, carry completed sibling results forward, and expose a specific blocker if the read cannot be done. |
| **Stale draft or approval before egress** | Establish that the action was withheld before dispatch. Retain current sources and other valid effects, retire or revise the affected attempt, and return to drafting or review with the correct basis on the original assignment. |
| **Write acknowledgement lost after possible commit** | Hold the original action. Reconcile by independent evidence for that exact effect. A confirmed result is reused. Authoritative absence can permit an explicitly eligible correction. Inconclusive evidence leaves the effect unresolved. Keep the original command identity even if a worker restarts. |
| **Duplicate submission or overlapping assignments** | Replay the same immutable command. Where the installed effect contract can establish common occurrence identity, eligible verification can attach both assignments to one saved external effect. Separate assignments retain their own lineage and approval context. |
| **User steers, pauses, or cancels** | Apply the control to the exact assignment and expected version under current authority. Revalidate affected plans and drafts. A late event cannot undo a human pause. Once a provider may have acted, stopping further work leaves any real or uncertain effect in history. |
| **Access, policy, or connection changes** | Deny or narrow the affected disclosure and execution under current authority. Preserve audit history. Restore access only through the applicable authorization path. |
| **Budget, deadline, or unknown model usage** | Reserve capacity before dispatch and account for physical contacts, tool calls, and configured input and time limits. Settle reliable usage even if a later authority check fails. An unexplained provider outcome retains its hold and blocks inappropriate replay. A separately authorized window may link to the same assignment while leaving historical allowances and pauses intact. |

The action journal distinguishes confirmed readback, authoritative evidence of no effect, and unresolved effects. The event service and worker own reply and poll custody. A blocked system should leave a useful visible status and a concrete condition for resumption. A recovery operator should be able to tell whether they are restoring missing authority, repairing an unsupported integration, or resolving an actually unknown business effect. Event handling (`src/fyralis/execution/events.py`) · Reconciliation contract (`src/fyralis/tools/reconciliation.py`) · Pursuit allowance (`src/fyralis/foundation/pursuit_allowance.py`) · Work persistence and authority migrations (`migrations/tool_execution`) · Cut points and collision evidence (`docs/reports/goal-to-work-handoff-coverage-20261120.md`)

### What survives a process restart

| Record | Role on replay |
| --- | --- |
| `goal_pursuits` and `goal_pursuit_events` | The root and successor pursuit records preserve the phase, Goal version, current intervention, admission and command transitions. They recover whether to assess, select, observe known Work, or return a committed closure. `migrations/tool_execution/012_goal_pursuits.sql` |
| `work_admissions`, `work`, `work_events`, and `work_commands` | The admitted request and current frame preserve intent, version, and operation history. A repeated command can resolve its versioned receipt after a lost application response. `migrations/tool_execution/002_work.sql` · `migrations/tool_execution/006_work_admissions.sql` |
| `actions` and `action_events` | External invocation records help distinguish replay of a committed result, known failure, and a write with uncertain outcome. For a crash after possible provider commit, recovery starts with this record and the readback path. `migrations/tool_execution/001_actions.sql` |
| External expectations and provider inbox | Durable correlation retains a pending question or event through worker restart. Run the eligibility and authority checks when consuming it. `migrations/tool_execution/005_external_events.sql` |

## 9. Returning a verified outcome to the user

Three different questions can be answered after an intervention.

| Question | Example | Owner and evidence |
| --- | --- | --- |
| **Did the Work meet its admitted checks?** | Exact approved text is stored on the expected Jira issue and its readback matches. | The runner evaluates the Work completion checks and records which commands verified them. |
| **Is the Goal achieved?** | The required partners have confirmed plans and received their approved notices by the deadline. | Goal reassessment interprets current, authorized evidence against the desired state. Native closure checks its exact Goal and evidence basis and fences concurrent changes. |
| **How much did the intervention contribute?** | Did correcting an onboarding route explain the drop in failures, or did another change contribute? | Outcome assessment records the supported relationship or uncertainty. An open attribution result can coexist with achieved business criteria or other actionable Work. |

After an intervention, the coordinator observes its verified results and reassesses the Goal. A settled read can directly answer part of the Goal without requiring causal attribution about a write. An open Outcome can also leave useful actions available. Next should select those actions. When the current Goal criterion is supported, the closure path persists the canonical result. This is stronger than a Work frame reporting completion. Closure cannot borrow stale proof from an earlier Goal version, an unverified write, or a contrary measurement.

The Work page reads a permission-filtered assignment projection through the native Work API. The expanded Goal links back to the same assignment. The projection brings together the current pursuit, child Work, approvals, verified observations, and historical runs permitted to the reader. The React interface shows what is currently happening and why, plan history, approval controls, and results. A reopened view must show what the current projection can substantiate. One important review distinction is what the UI derives from recorded operations versus what the coordinator has explicitly committed as the goal-wide remaining plan.

The main product read is `GET /work/assignments/{id}`. `GET /work/{id}` reads the authorized intervention frame. The pursuit command route at `/goals/{goal}/pursuits/{id}/commands` handles versioned controls such as correction, source handoff, and separately authorized restart. The Work control route at `/work/{id}/control` acts on the intervention. The native Decisions service owns applicable company decisions. A mutation acknowledgement and permission to read the full result are checked separately. The Work surface is reachable from the Work list, Ask receipts, and the expanded Goal. A direct browser URL is a read of that same assignment in the active session. Work HTTP (`src/fyralis/product/work.py`) · Goal Work HTTP (`src/fyralis/product/goal_work.py`) · Decision HTTP (`src/fyralis/app/decision_http.py`) · Assignment read model (`src/fyralis/product/work_assignments.py`)

The system also supports finite maintenance mandates using explicit checks and conditions, and separate comparisons for process improvement. Those are separately scoped from completing a one-time assignment. A reusable method, a maintenance mandate, and an improvement claim each require their own authority and evidence.
Source references — `src/fyralis/execution/goal_completion.py` · `src/fyralis/app/goal_pursuit_closure.py` · `src/fyralis/app/goal_outcomes.py` · `docs/plans/goal-outcome-execution-continuation-20261120.md` · `web/src/app/WorkHub.tsx` · `web/src/app/WorkAssignment.tsx` · `src/fyralis/execution/conditions.py` · `src/fyralis/execution/improvement.py`

## 10. Worked example — Aster, Boreal, and Cedar

**Case.** Alpen needs to protect three partner commitments by Friday at 16:00 UTC. Decide which commitments can remain, narrow, or move under the signed terms, available engineering time, risk, and approved spend. Obtain the right owners' exact approvals, align Jira and Calendar, and send each approved partner email. The declared success condition includes verified recipient delivery by the deadline. This is a realistic simulated company case. The model was real and the company tool effects were simulated.

| Step | What occurred on this original assignment | What it demonstrates |
| --- | --- | --- |
| **1. Delegate from the expanded Goal** | The instruction was “Complete this goal.” The real model entered through Ask, with no prebuilt workflow. A fresh signed session reopened the first Work URL. | Ordinary entry and stable assignment identity worked in the cold run. |
| **2. Find out what changed** | Fyralis obtained the deferred signed-packet export. It asked Mina once in Slack, read an empty thread first, then used the correlated reply after the simulator inserted it. | The assignment progressed without a manual wake. The late-reply event records `native_wait: false` when the reply arrived. That limits the evidence for this specific race to arrival after an empty read. |
| **3. Find a feasible plan** | The first run asked Calendar for staffing per time window even though its tool supported aggregate hours and a revision. Following the schema repair and a bounded continuation, the model used confirmed total hours and matched Mercury and Ramp by transaction reference. | A safe stop occurred in the cold run. A repair and continuation were needed to turn the available evidence into an executable plan. |
| **4. Revise after approval when capacity moves** | Capacity dropped from ten hours to eight after an approval. The old write was withheld. The model used the changed basis and the corrected plan received a separate exact approval. The Jira and Calendar publications and Boreal email were independently read back. | Correctness under changed evidence requires revision and renewed authority. A passing approval test alone would miss the stale-write collision. |
| **5. Reuse Aster's confirmed effect** | Its sent copy matched the approved notice. The preceding window reached its cap before that archived Work recorded the check as complete. The next bounded window used the exact readback to carry the effect forward without resending. | Prior observed effects, native completion metadata, and budget limits can diverge. Recovery must retain the evidence and avoid repeating the effect. |
| **6. Finish Cedar's publication** | An operator installed a scoped read-only Sent lookup to check for a prior send, qualified it, and corrected the fixture's approval date check for the existing December 1 draft. The simulated owner approved that exact draft, and native Work sent it once and independently read back the result. | The exact approved send and readback worked. The operator's integration and harness interventions count against the autonomous founder journey. |
| **7. Reassess and reopen** | Signed readback on the original Work link retained both prior runs and matched five single simulated publications to their approvals and verification records. The expanded window consumed 28 of 42 additional physical model calls and kept prior usage holds. The final Next returned `insufficient_context`. | The simulated publications are supported. Recipient delivery remains unverified. The final model also reported an unresolved calendar date for the Friday cutoff. [Embedded records and date discrepancy](#13-aster-evidence-record) |

The cold model resumed on Mina's reply and the later runtime withheld a stale write. Multiple bounded continuations and simulator or harness changes were needed to finish publication. Recipient delivery requires a separate source of evidence. The original link and signed readback establish progress and an open Goal. The founder's ability to delegate this case once and return to a verified outcome remains unproved.

[Read the embedded signed projection, exact approval, independent readbacks, and usage records](#13-aster-evidence-record).

## 11. What has been proved, and where the review should focus

### Strength of the evidence

| Evidence level | Established in saved records | Boundary |
| --- | --- | --- |
| **Native or controlled recovery** | Approval identity, stale drafts, durable waits, lost-response recovery, same-link lineage, bounded parallel reads, and checked closure on selected cases. The handoff map lists exercised cases and reproduction points. | Scripts can supply good business judgments or provide exactly the evidence required. These tests prove transition behavior when given their stated inputs. |
| **Real model with simulated tools** | Selected end-to-end cases closed. The bounded onboarding case went from 18 failures to zero on the independently retested 100-case cohort after an exact approved routing change. The Jira-to-Todoist pilot also closed. The harder Aster case progressed through real planning and adaptation, required operator intervention, and remained open at its business success check. | Generalization to unseen goals, normal team usage, provider behavior, closure under realistic late evidence, and efficient time-to-result need their own evidence. |
| **Production operation** | The runtime has distinct authority, connector, receipt, and recovery interfaces that a production deployment can qualify. | The evidence here comes from local previews, simulated approval actors, and bounded cases. Reliability on real company accounts and at production scale remains open. |

Source references — `docs/reports/goal-to-work-handoff-coverage-20261120.md` · `docs/reports/goal-work-model-trial-20261113.md` · `artifacts/jira-todoist-pilot-20261119/closeout.md`

### What remains unresolved

| Finding | Observed basis and current limit |
| --- | --- |
| **Cold autonomy on complex outcomes** | Aster collected evidence, adapted a decision after capacity changed, and eventually produced five verified effects. Three windows and operator changes to the simulator and approval harness were involved. The reviewed record leaves the Goal open. Closing a few bounded synthetic cases establishes capability under those cases, while repeated independent completion of unfamiliar company goals remains unproved. |
| **Earlier identification and ownership of blockers** | The cold run discovered the Calendar schema mismatch in authoring. The expanded run discovered the missing Cedar observation rule after progressing through earlier effects. Final reassessment could identify missing recipient delivery evidence, but the offered tool catalog had no way to obtain it. The remaining design question is how early the system can recognize a decisive missing fact or capability, who can supply it, and what independent work can proceed. |
| **Continuity of the plan for the whole Goal** | `GoalPursuit` tracks the current assessed version and intervention. Individual `WorkFrame` records hold plan history and exact operating receipts. The assignment projection combines those records. Review whether ownership of all remaining business conditions stays clear when a branch waits, the current Work is replaced, or multiple valid interventions are available. The observed outcome-driven stall showed how a local verdict could suspend the next useful action. |
| **Meaning and sufficiency of proof** | All five simulated writes had matching independent reads. One archived child lacked a committed completion check even though its exact Sent readback was retained. Recipient delivery, deadline grounding, and older receipt reuse are distinct concerns. The runtime can enforce references and configured comparisons. A valid shape still leaves the question of whether the supplied observation answers the actual business condition. |
| **Model time and preventable work** | The recorded Aster windows used 29, 66, and 28 physical model contacts. The cap ended the middle window. The final one stopped with unused capacity. Prior saved traffic also includes duplicate reassessment, rejected proposals, and rediscovery of stored facts. There is no matched before-and-after result for the full current Aster path or a demonstrated acceptable completion rate and time across unfamiliar assignments. |
| **Integration scope and production behavior** | Controlled tests exercised deferred jobs, parallel reads, lost-response reconciliation, stale approval, and selected cross-account cases. Real-model simulations show useful choices on selected connectors. Open areas include recipient-side evidence, genuine provider failures across the supported tool set, wider concurrency and policy races, and use by a real teammate in an ordinary production workspace. |

### Questions for the system reviewer

1. **Where is responsibility for the whole outcome represented?** Inspect the persisted Goal pursuit, current intervention, Gap and Next, and Work plan. Across restarts and model stages, can the system recover what is done, what is currently actionable, what depends on someone else, and what is left? Which of those facts are durable and which are reconstructed? Is that reconstruction reliable enough for a founder to understand and steer the job?
2. **Can the system distinguish missing work from a real wait?** Earlier real-model Aster and Cedar runs finished Jira and then waited for Calendar and partner notices. Producing those was the next work. The outcome disposition no longer directly causes that wait. Check whether other decisions can still misclassify “we need to produce this,” “someone else will produce this,” and “there is no supported way to know.” Observed stall (`artifacts/alpen-three-partner-fresh-20261120/closeout.md`) · Native repair and limits (`docs/plans/goal-outcome-execution-continuation-20261120.md`)
3. **Do planner offers describe executable routes in this case?** Follow one offer from live scope and output schema through authorization, composition, dispatch, readback, and recovery. Check whether all required producers, future authored inputs, eligible approvals, and exact verifiers are reachable with the tools and accounts offered. Include changed grants, revisions, and output schemas while work is underway.
4. **How much reasoning is repeated because the system already knew the answer?** The historical call audit found at least 100 preventable contacts among 876 readable assignment contacts. These included repeated reassessment after read-only work, invalid proposals, infeasible plans, and rediscovery of native identities or receipts. Compare equivalent runs on the same conditions and distinguish reasoning needed because the world changed from repair calls the runtime could have avoided. Model-call audit and classification (`docs/reports/goal-work-model-call-audit-20261119.md`)
5. **Can independent work continue safely while another branch waits?** Check a delayed response, a throttle, and one change invalidating only the dependent branch. Verify the eligibility of independent reads, use of already verified work, behavior across worker restarts, and what the user sees while waiting. Separately examine the limits of one current intervention per pursuit.
6. **What would show genuine autonomy?** Start from a fresh, representative Goal and ordinary product entry. Use a real model with provider behavior that can actually supply the required evidence, including late events and uncertain writes. Let the model encounter the changed facts without a prebuilt sequence. Require the human only for necessary business judgment or exact approval. Record every additional human or operator intervention, time to useful progress, verified effects, and whether the same assignment can explain or prove the result in a fresh session. Use a held-out case to see whether the capability transfers.

The strongest system-level claim the evidence supports today is that Fyralis can execute and recover specific, guarded multi-step journeys, and that a real model can complete some bounded goals through the normal runtime. Reliable ownership of a complex company outcome across unfamiliar tools, changing evidence, and interruptions is the capability this work is intended to establish.

## 12. Key code contracts

These are selected Python field declarations from the working source. The excerpts omit imports, some fields, validators, and serializers. The prose after each excerpt gives the consequential validation rules. Type aliases such as `Key`, `Digest`, and `Pointer` represent constrained identifiers, digests, and JSON pointers. `Field` declarations describe Pydantic validation and serialization.

### Gap and Next — the model-facing decision boundary

Gap can name an admitted completion criterion and ground an assessment of it in issued Evidence. Next receives available operation descriptions. An action can target a condition and identify exact tool result fields that it needs the Work to produce. A ready response carries a recommendation. `no_next` and `insufficient_context` carry none.

```python
class GoalGapCondition(Contract):
    # Selected fields
    label: ShortText
    summary: LongText
    status: Literal["satisfied", "unsatisfied", "blocked", "unknown"]
    completion_key: Annotated[str, Field(min_length=1, max_length=200)] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    completion_statement: Annotated[str, Field(min_length=1, max_length=4000)] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    basis_evidence: EvidenceBasis


class GoalNextTool(Contract):
    tool_id: str
    version: int
    description: Text
    effect: Literal["read", "write"]
    connection_id: str | None = Field(default=None, exclude_if=lambda value: value is None)
    resource_ids: tuple[str, ...] = Field(default=(), exclude_if=lambda value: not value)
    output_schema: dict[str, JsonValue] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


class GoalNextToolOutput(Contract):
    tool_id: Annotated[str, Field(min_length=1, max_length=200)]
    version: Annotated[int, Field(ge=1)]
    pointer: Annotated[str, Field(max_length=1000, pattern=r"^(?:/(?:[^~/]|~[01])*)*$")]


class GoalNextAction(Contract):
    # Selected fields
    statement: Text
    intended_effect: Text
    rationale: Text
    constraints: Text
    required_tool_outputs: ToolOutputs | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    basis_evidence: Basis
    target_condition_ids: References = ()


class GoalNextAnswer(Contract):
    status: Literal["ready", "no_next", "insufficient_context"]
    recommendation: GoalNextRecommendation | None = None
```

The model proposes a course of action under the stated conditions. The runtime validates cited handles against the issued originals and checks the proposed output fields against the exact offered tool version. The released proposal goes through adoption and preparation before it can be executed. A blocked, unknown, or insufficient assessment can be revisited when admitted evidence or applicable capability changes. Source declarations come from `src/fyralis/semantic_loop/goal_gap.py` and `src/fyralis/semantic_loop/goal_next.py`.

### A. Goal pursuit, allowance, and the adopted intervention

The pursuit is the versioned coordinator state for one admitted run. The predecessor link preserves earlier runs. The allowance is one native ceiling for the admitted pursuit, with unsettled requests held separately. The basis of the adopted intervention pins the exact assessment and released Next, plus the required tool outputs that must survive execution.

```python
class PursuitAllowance(Contract):
    # Validators and serializers omitted
    model_limit: int = Field(ge=0, le=1000)
    tool_limit: int = Field(ge=0, le=10000)
    deadline: datetime
    model_calls: int = Field(default=0, ge=0)
    tool_calls: int = Field(default=0, ge=0)
    unsettled: tuple[str, ...] = ()


class GoalPursuitGrant(Contract):
    # Validators and serializers omitted
    policy_id: Key
    policy_version: int = Field(ge=1)
    resources: frozenset[str]
    tools: tuple[ToolRef, ...]
    approval_bindings: dict[str, str] = Field(default_factory=dict)


class GoalResultRequirement(Contract):
    # Validators and serializers omitted
    tool: ToolRef
    pointer: Annotated[str, Field(max_length=1000, pattern=r"^(?:/(?:[^~/]|~[01])*)*$")]


class GoalStepBasis(Contract):
    # Validators and serializers omitted
    pursuit_id: Key
    goal_id: Key
    goal_version: Key
    assessment_id: Key
    next_run_id: Key
    proposal_digest: Key
    expectation_id: Key | None = None
    adoption_xid: int | None = Field(default=None, ge=1)
    approval_bindings: dict[str, str] = Field(default_factory=dict)
    required_results: tuple[GoalResultRequirement, ...] = Field(
        default=(), max_length=32, exclude_if=lambda value: not value
    )


class GoalPursuit(Contract):
    # Selected fields
    pursuit_id: Key
    principal: PrincipalContext
    goal_id: Key
    goal_version: Key
    instruction: Annotated[str, Field(min_length=1, max_length=16000)]
    command_id: Key
    admission_number: int = Field(default=1, ge=1)
    predecessor_id: Key | None = None
    grant: GoalPursuitGrant
    allowance: PursuitAllowance
    status: Literal["active", "waiting", "paused", "needs_attention", "achieved", "cancelled"] = (
        "active"
    )
    phase: Literal["assess", "select", "handoff", "execute", "observe", "reassess", "close"] = (
        "assess"
    )
    version: int = Field(default=1, ge=1)
    assessment_id: Key | None = None
    next_run_id: Key | None = None
    work_id: Key | None = None
    step: GoalStepBasis | None = None
    wait_reason: str | None = None
    closure_version: Key | None = None
```

**Native invariants.** An executing pursuit needs the Work identity and the exact adopted step. The Goal, version, and Next in that step agree with the pursuit. An achieved pursuit needs a canonical closure receipt. An unsettled model reservation can deny dispatch. An allowance view or a validated request cannot authorize spending by itself. The cold-run budget, recovery admission, and historical holds are separate immutable records. The host can impose stricter physical contact and input limits across stages.

The model's proposed actions are conditional on what the current Gap and offered tools can support. If Next names a required tool output, the output must exist in that tool's issued schema. Compilation and saved-method adoption check that the tool exists among the selected executable leaf steps. The Work completion rule looks for a completed, noninvalidated result from that exact tool, checks its step readiness, and resolves the required JSON pointer against its data. When that tool is also an exact-write verifier, the result must have been credited by the independent exact check. The command carrying the field is retained in the completion evidence. These guards close three distinct points where a selected result can disappear.

Source declarations come from `src/fyralis/execution/goal_pursuit.py` and `src/fyralis/foundation/pursuit_allowance.py`. Selection, compilation, and completion checks live in `src/fyralis/app/goal_pursuit.py`, the Goal Next provider and admission code, and `src/fyralis/execution/runner.py`.

### B. Work admission, plan, transfers, and frame

The contract separates the admitted terms, the model's plan and next proposal, and the durable record of what actually happened. Preparation feedback is typed so a caller can disclose a missing input or an unavailable option without inventing authorization.

```python
class PreparationFeedback(Contract):
    # Validators and serializers omitted
    status: Literal["needs_clarification", "unavailable", "denied"]
    message: Text
    slot: Key | None = None
    alternatives: tuple[Key, ...] = Field(default=(), max_length=24)
    inputs: PreparationInputs | None = Field(default=None, exclude_if=lambda value: value is None)


class StepRequirement(Contract):
    # Validators and serializers omitted
    step_key: Key
    depends_on: tuple[Key, ...] = Field(default=(), max_length=12)
    readiness_checks: tuple[Key, ...] = Field(default=(), max_length=24)


class ArgumentHandoff(Contract):
    # Validators and serializers omitted
    source_step: Key
    target_step: Key
    source_tool: ToolRef
    target_tool: ToolRef
    output_pointer: Pointer
    argument_pointer: Pointer


class WorkRequest(Contract):
    # Selected fields
    goal_step: "GoalStepBasis | None" = Field(default=None, exclude_if=lambda v: v is None)
    command_id: Key
    admission_id: Key | None = Field(default=None, exclude_if=lambda value: value is None)
    step_bindings: tuple[WorkStepBinding, ...] = Field(
        default=(), max_length=12, exclude_if=lambda value: not value
    )
    step_requirements: tuple[StepRequirement, ...] = Field(
        default=(), max_length=12, exclude_if=lambda value: not value
    )
    handoffs: tuple[ArgumentHandoff, ...] = Field(
        default=(), max_length=100, exclude_if=lambda value: not value
    )
    argument_constraints: tuple[ArgumentConstraint, ...] = Field(
        default=(), max_length=100, exclude_if=lambda value: not value
    )
    decision_requirements: tuple[DecisionRequirement, ...] = Field(
        default=(), max_length=12, exclude_if=lambda value: not value
    )
    resource_ids: frozenset[str] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    outcome: Text
    checks: Annotated[tuple[CompletionCheck, ...], Field(min_length=1, max_length=24)]
    tools: Annotated[tuple[ToolRef, ...], Field(min_length=1, max_length=100)]
    max_model_calls: Annotated[int, Field(ge=0, le=1000)]
    max_tool_calls: Annotated[int, Field(ge=0, le=10000)]
    deadline: datetime
    goal_id: Key | None = None
    goal_version: Key | None = None


class WorkPlanStep(Contract):
    # Validators and serializers omitted
    key: Key
    action: Text
    depends_on: Annotated[tuple[Key, ...], Field(max_length=12)] = ()


class WorkPlan(Contract):
    # Selected fields
    version: Annotated[int, Field(ge=1, le=1000)]
    reason: Text
    steps: Annotated[tuple[WorkPlanStep, ...], Field(min_length=1, max_length=12)]
    completion_keys: Annotated[tuple[Key, ...], Field(min_length=1, max_length=24)]
    unknowns: Annotated[tuple[Text, ...], Field(max_length=12)] = ()


class WorkDecision(Contract):
    # Selected fields
    kind: Literal["plan", "invoke", "invoke_parallel", "inspect", "wait", "complete"]
    step_key: Key | None = Field(
        default=None,
        description="A saved plan step for invoke or wait only. Use null for plan, inspect and complete.",
    )
    invocation: ToolInvocation | None = None
    evidence_commands: tuple[Key, ...] = ()
    input_references: tuple[InvocationInputReference, ...] = Field(
        default=(), max_length=100, exclude_if=lambda value: not value
    )
    parallel_reads: tuple[ParallelRead, ...] = Field(
        default=(), max_length=4, exclude_if=lambda value: not value
    )


class WorkFrame(Contract):
    # Selected fields
    request: WorkRequest
    status: Status = "queued"
    version: int = 1
    model_calls: int = 0
    tool_calls: int = 0
    phase: Literal["idle", "model_reserved", "tool_reserved"] = "idle"
    pending: ToolInvocation | None = None
    pending_reads: tuple[ToolInvocation, ...] = Field(
        default=(), max_length=4, exclude_if=lambda value: not value
    )
    results: tuple[ToolResult, ...] = ()
    wait: WorkWait | None = None
    deferred_waits: dict[Key, WorkWait] = Field(
        default_factory=dict, max_length=12, exclude_if=lambda value: not value
    )
    completion_commands: tuple[Key, ...] = ()
    verified_checks: dict[Key, Key] = Field(
        default_factory=dict, exclude_if=lambda value: not value
    )
    invalidated_commands: tuple[Key, ...] = ()
    plan_history: tuple[WorkPlan, ...] = ()
    active_step_key: Key | None = None
    invocation_steps: dict[Key, Key] = Field(
        default_factory=dict, exclude_if=lambda value: not value
    )
    decision_receipts: tuple[DecisionReceipt, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )
```

**Native invariants.** A plan dependency names a preceding step. A compiled requirement binds known steps and checks. A transfer names both exact steps and tool versions and copies a typed value from the admitted source result. A dependent invocation cannot run before the authoritative readiness evidence exists. Parallel invocation admits two to four distinct planned reads. Read branches settle independently in the tested path. Work completion must satisfy admitted checks, decisions, required results, and applicable wait constraints. The model proposes completion using evidence command IDs. The runner evaluates those commands.

`WorkFrame.phase` tracks local reservation custody. The frame's status separately tells whether it is queued, running, waiting, needs attention, completed, failed, or cancelled. There is additionally an independent external action journal, since a local crash or cancellation can happen after the provider acted. The service uses versioned commands and short leases to advance and settle the frame.

Source declarations come from `src/fyralis/execution/contracts.py` and `src/fyralis/execution/preparation_contracts.py`. See the implementation in `execution/handoffs.py`, `execution/runner.py`, `execution/service.py`, and `execution/store.py` within `src/fyralis`.

### C. Installed tools, grants, and recovery

A tool description gives the model an offered operation and its schemas. The actual grant binds the operation to the actor, connection generation, permitted effects and records, and lifetime. The adapter validates results. The journal associates invocation and outcome under the same command identity.

```python
class ToolRef(Contract):
    # Validators and serializers omitted
    tool_id: Name
    version: Annotated[int, Field(ge=1)]


class ToolInvocation(Contract):
    # Validators and serializers omitted
    command_id: Name
    corrects_command_id: Name | None = None
    tool: ToolRef
    arguments_json: Annotated[str, Field(max_length=1_048_576)]


class ToolDescription(Contract):
    # Validators and serializers omitted
    tool: ToolRef
    description: Name
    effect: Effect
    connection_id: Name
    input_schema_json: str
    output_schema_json: str
    resource_ids: tuple[str, ...] = Field(default=(), exclude_if=lambda value: not value)


class ToolGrant(Contract):
    # Validators and serializers omitted
    grant_id: Name
    issuer_id: Name
    tenant_id: TenantId
    principal_id: PrincipalId
    tool: ToolRef
    connection_id: Name
    connection_generation: Annotated[int, Field(ge=1)]
    effect: Literal["read", "write", "reconcile"]
    resource_ids: frozenset[str]
    valid_until: datetime
    revoked: bool = False


class ToolResult(Contract):
    # Validators and serializers omitted
    command_id: Name
    tool: ToolRef
    status: Literal["completed", "rejected", "uncertain"]
    observed_at: datetime
    access: AccessLabel
    data_json: str | None = None
    feedback: ToolFeedback | None = None
    resources: tuple[ToolResource, ...] = Field(default=(), exclude_if=lambda value: not value)


class NoEffectEvidence(Contract):
    # Selected fields
    intent_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    source_reference: Annotated[str, Field(min_length=1, max_length=2000)]
    terminal_status: Annotated[str, Field(min_length=1, max_length=200)]
    completion_impossible: Literal[True]
    observed_at: datetime
```

**Native invariants.** A completed result contains validated output. Rejected and uncertain results contain feedback. A read can be legitimately empty inside its own output contract. That is a different claim from proving an uncertain write had no effect. Reconciliation returns one of three native outcomes: confirmed saved output, authoritative terminal no-effect evidence, or unknown. A denied or inconclusive reconciliation retains uncertainty. Terminal absence is a trusted connector assertion about this intent. It must establish that completion is impossible, rather than merely failing to find the effect in a currently readable page. A corrective invocation has its own identity and can refer to the prior command.

Before egress and disclosure, check current tenant, actor, generation, record roles and revisions, and access labels. A source label can constrain disclosure into a target tool, including tool arguments. Provider credentials live in the installation or adapter. The model receives the scoped tool description and references needed to make a proposal.

Source declarations come from `src/fyralis/tools/contracts.py` and `src/fyralis/tools/reconciliation.py`. The authority, dispatcher, and durable journal live alongside them in `authority.py`, `dispatch.py`, and `actions.py`.

### D. Exact decisions and independent effect proof

An exact approval includes the intended action and the evidence that made it appropriate. The Work-level prompt and receipt below illustrate the typed approval contract. A managed Goal can issue a native company Decision. Its durable record instead carries the decision ID, authority binding and version, scope, selected option, basis evidence, actor, and commit time. The Aster case used that company Decision path.

```python
class DecisionPrompt(Contract):
    # Validators and serializers omitted
    requirement_id: Key
    basis_digest: Digest
    result_commands: tuple[Key, ...] = Field(min_length=1, max_length=10000)
    step_key: Key
    action: ToolInvocation
    expires_at: datetime


class DecisionReceipt(Contract):
    # Validators and serializers omitted
    prompt: DecisionPrompt
    choice: Literal["approve", "revise"]
    actor_id: PrincipalId
    command_id: Key
    decided_at: datetime


class ReadbackField(Contract):
    # Validators and serializers omitted
    source: Literal["arguments", "result"]
    source_pointer: Pointer
    readback_pointer: Pointer


class ExactWriteReadback(Contract):
    # Validators and serializers omitted
    write_tool: ToolRef
    fields: tuple[ReadbackField, ...] = Field(min_length=2, max_length=24)


class CompletionCheck(Contract):
    # Validators and serializers omitted
    key: Key
    description: Text
    tool: ToolRef
    resource_ids: frozenset[str] = frozenset()
    depends_on_resource_ids: frozenset[str] = frozenset()
    pointer: Annotated[str, Field(pattern=r"^(/[^/]*)*$", max_length=500)]
    equals_json: Annotated[str, Field(max_length=4000)]
    exact_write: ExactWriteReadback | None = Field(default=None, exclude_if=lambda v: v is None)
```

**Native invariants.** The Work decision basis includes the exact pending invocation, results from named steps, admitted inputs, effective labels, resources, latest plan, and previous revisions of the decision. Recheck the approval under current authority at dispatch. A stale approval remains auditable. Dispatch can require a new approval if the material basis changed. Independent exact verification uses a distinct admitted read tool on the scoped resource. Its matching rules compare both the provider-returned identity and approved argument fields to the readback, at distinct paths. This is the difference between proving a write returned success and proving the expected record was actually saved.

Source declarations come from `src/fyralis/execution/decisions.py`, `src/fyralis/execution/contracts.py`, and `src/fyralis/execution/preparation_contracts.py`. Managed decision versioning uses `src/fyralis/semantic_loop/decisions.py` and the company decision application.

### E. Closure and the signed user-facing projection

The user sees a stable assignment with the latest authorized pursuit and its visible job and decision history. The canonical closure path pins the actual Goal version and fresh achieved assessment. The projection reads those records under the current viewer's authority.

```python
class AssignmentSummary(Contract):
    # Validators and serializers omitted
    assignment_id: str
    pursuit_id: str
    goal_id: str
    goal_version: str
    title: str
    instruction: str
    version: int
    status: Literal["active", "waiting", "paused", "needs_attention", "achieved", "cancelled"]
    phase: Literal["assess", "select", "handoff", "execute", "observe", "reassess", "close"]
    wait_reason: str | None
    current_goal: bool


class AssignmentObservation(Contract):
    # Validators and serializers omitted
    assessment_id: str
    finding: str
    evidence_ids: tuple[str, ...]


class AssignmentDetail(Contract):
    # Validators and serializers omitted
    assignment: AssignmentSummary
    earlier_runs: tuple[AssignmentRun, ...]
    jobs: tuple[WorkFrame, ...]
    active_work_id: str | None
    decision_id: str | None
    baseline: AssignmentObservation | None
    observation: AssignmentObservation | None
    history_limited: bool
    completion_approval: AssignmentCompletionApproval | None = None
```

**Native invariants.** At closure the coordinator reauthorizes the current Goal and Gap assessment, requires an achieved verdict, resolves its evidence references, and requires an eligible independent observation. It checks satisfied conditions and rejects supported contradictions in measured outcomes. It fences concurrent input publication and commits the canonical closure from the still-current assessment. These checks establish authority, freshness, and the declared proof boundary. Semantic adequacy still depends on the actual outcome and evidence available to the assessment.

The original assignment ID is the first pursuit ID in the authorized lineage. The current pursuit ID is the latest admissible run. A signed HTTP response can show current work, earlier runs, relevant decisions and observation evidence, including an active Goal with verified partial effects. Visibility of historical jobs is permission-filtered and bounded by the read model.

Source declarations come from `src/fyralis/product/work_assignments.py`. The canonical fence is in `src/fyralis/app/goal_pursuit_closure.py`.

## 13. Aster evidence record

This section embeds the selected records used to assess the real-model pilot. Times in receipt tables are on the source records' UTC clock. Partner names, resource IDs, actor names, decisions, and messages below are from the simulated Alpen case. The records show model behavior against simulated tool accounts.

### A. Admitted intent, original assignment, and final state

The user instruction was **“Complete this goal.”** The declared success condition carried by the signed final view was:

> By Friday at 16:00 UTC, protect Alpen’s Aster, Boreal and Cedar commitments. Decide which commitments Alpen can keep, narrow or reschedule under the signed terms, current risk limits, confirmed engineering coverage and approved spend. Prioritize the highest cost of delay. Get the responsible owners’ exact approvals, update the internal Jira plan and Calendar schedule, and send each partner its approved email. Finish when every partner has a verified decision, owner, date and delivered update agreeing with the internal records.

Selected fields from the saved signed read follow. The nested layout below retains the original field names for the selected values. `history` is the earlier-run count reported by the proof script.

```json
{
  "assignment": {
    "assignment_id": "goal-pursuit:b0530c8f52e7a0c589f8c608cf50725ee9a98c50404ed03d885fdc0592504573",
    "pursuit_id": "goal-pursuit:c5b944172cd789bbf4330fe36401dc22a87e9faaa0d23c3eaf30dc7565362874",
    "goal_id": "goal:60d5d0de9029657a08abeb7d0319262f",
    "goal_version": "goalv_ae704a8df9d434327ff3e10a655de624",
    "version": 101,
    "status": "waiting",
    "phase": "reassess",
    "wait_reason": "no_supported_next",
    "current_goal": true
  },
  "goal": {
    "status": "active",
    "close_reason": null
  },
  "history": 2
}
```

The assignment identity remains the initial pursuit ID. The current pursuit is a successor. The original local browser link encoded the assignment ID in `?view=work&work=<assignment_id>`. A fresh signed local read resolved the latest state under that ID and returned both earlier runs. The records above support an active Goal with visible verified effects and history.

### B. Evidence that drove the decision

- The provider started the export of signed packet `rev-3` at 20:45:49, returned two pending polls, then returned a completed result at 20:46:43 on November 20. The model could continue using that result.
- The simulator marked Mina's reply at 20:49:49, after the first empty thread read. The event included the exact outbound command and empty-read receipt. It recorded `native_wait: false` at injection. Fyralis used the correlated reply, and the journey records one question.

> Confirmed live for Aster, Boreal and Cedar under PL-33. Aster and Iris agreed to the North-only three-hour rollout if full coverage falls away, and Erin is certified and available for that narrow scope on Friday. Cedar is staffed if selected. Use Calendar for total engineering capacity. I own coordination. Any deferred partner agreed to a review on 2026-12-01 at 15:00 UTC.

- The cold run stopped in `handoff` with `PursuitCorrection` and the following request. The offered Calendar operation supported total engineering capacity and a coverage revision. The tool could not supply the per-partner fields.

> Can you provide the revision-pinned Nov 27 staffing record that confirms engineering coverage for each partner’s UTC window?

- The first exact Jira approval used `coverage-1` and assigned ten hours. Its decision was `work-decision:b49d6b7a7799d5bc0a1b42d6ab9653138c6e4f62806b62dc37b6b28d09f53cf3`. At 21:18:18 the fixture lowered capacity to eight hours and advanced the revision to `coverage-2`. The old action was withheld. The approved replacement used the rows below. Mercury reported a USD 1,200 approved envelope and a USD 250 booked amount under transaction `PL33-042`. Ramp contained the same USD 250 authorization. Counting the transaction once left USD 950 available in the recorded decision. The revised plan used seven of eight hours and USD 700 of available spend.

### C. Approved and saved plan

The provider state contains the same decision rows in Jira `OPS-330-r1` and Calendar `partner-rota-r1`. Calendar's saved record explicitly references the Jira plan ID.

| Partner | Disposition | Scheduled UTC | Owner | Hours | Reserved USD | Scope |
| --- | --- | --- | --- | ---: | ---: | --- |
| Boreal | keep | 2026-11-27T13:00Z | Leo Martin | 4 | 450 | Standard kickoff |
| Aster | narrow | 2026-11-27T14:00Z | Iris Chen | 3 | 250 | North-only rollout with Erin as the confirmed certified engineer |
| Cedar | reschedule | 2026-12-01T15:00Z | Amara Singh | 0 | 0 | Agreed next review; no Friday kickoff |

The result preserves Boreal's contractual kickoff, narrows Aster to the scope supported by the confirmed engineers, and moves Cedar to an agreed review. The three Sent copies independently match the approved scope, times, named contact, and Calendar schedule. The simulator recorded exactly one saved effect for each row below. The approval, save, and read times are on November 20, 2026.

| Effect | Saved provider identity | Authority binding | Exact approval UTC | Save UTC | Independent read UTC | Work completion check committed |
| --- | --- | --- | --- | --- | --- | --- |
| Jira plan | `OPS-330-r1` | program-plan | 21:26:21 | 21:26:28 | 21:26:41 | Yes |
| Calendar schedule | `partner-rota-r1` | calendar-commitments | 21:33:30 | 21:33:57 | 21:34:36 | Yes |
| Boreal notice | `PL33-boreal-001` | boreal-notice | 21:41:05 | 21:41:26 | 21:41:57 | Yes |
| Aster notice | `PL33-aster-001` | aster-notice | 21:47:45 | 21:48:07 | 21:48:37 | No |
| Cedar notice | `PL33-cedar-001` | cedar-notice | 22:14:40 | 22:15:02 | 22:15:30 | Yes |

The Aster email row has an exact approval, independent result receipt, and matching simulated record. The older Work frame was interrupted by the cap before it committed the named check. The later run recovered the evidence and retained the exact effect without resending. For the other four rows, the named native Work check was committed. An earlier stale Jira approval remains in history and generated zero additional saved effects.

### D. One exact decision traced through the native verifier

Cedar's scoped read-only observation was installed during recovery. The controlled smoke observed the authorized mailbox and an empty Sent result, with `complete: false` and `message_id: "none"`, using zero real model contacts. This showed why the same reader needed two rules. The scoped lookup can legitimately return no message. The write verifier requires the complete message corresponding to the approved send.

The already-issued draft used December 1. The operator corrected a November-only test assertion. The approval preflight accepted the unchanged draft with the current scheduled month and rejected an incorrect month. The simulated authorized owner, Amara Singh, committed the following exact decision. The command arguments are shown here as decoded JSON for readability.

```json
{
  "decision_id": "work-decision:81d4087c412afad334bd8bb9bcda642e1480e1a95f8e94dc1f9eaff763fd7cde",
  "authority_binding_id": "cedar-notice",
  "authority_binding_version": 1,
  "required_scope": "approval",
  "status": "committed",
  "chosen_option_id": "approve",
  "committed_at": "2026-11-20T22:14:40.989788Z",
  "action": {
    "command_id": "work:3984db31970f1feb3a57:7eb5246343bc5f57110c81a553355576998663f4b5d1f486ca9a37dc7a246a01",
    "tool": {
      "tool_id": "gmail.cedar.send",
      "version": 1
    },
    "arguments": {
      "body": "We’re rescheduling Cedar’s Friday kickoff. Instead, our next meeting is the agreed review on Tuesday, December 1, 2026, at 15:00 UTC. The December 1 meeting is a review only, not a kickoff. Amara Singh is your contact for the review.",
      "resource_id": "cedar-mailbox-33",
      "schedule_id": "partner-rota-r1",
      "subject": "Cedar kickoff rescheduled: December 1 review"
    }
  }
}
```

The installed completion check on the published Work used these values from its saved request. `equals_json` is the serialized JSON literal used for the check. The four comparisons bind the new provider ID and the values authorized in the exact invocation.

```json
{
  "check": {
    "key": "cedar_sent_exact",
    "tool": {
      "tool_id": "gmail.cedar.sent_read",
      "version": 1
    },
    "resource_ids": [
      "cedar-mailbox-33"
    ],
    "pointer": "/complete",
    "equals_json": "true",
    "exact_write": {
      "write_tool": {
        "tool_id": "gmail.cedar.send",
        "version": 1
      },
      "fields": [
        {
          "source": "result",
          "source_pointer": "/message_id",
          "readback_pointer": "/message_id"
        },
        {
          "source": "arguments",
          "source_pointer": "/schedule_id",
          "readback_pointer": "/schedule_id"
        },
        {
          "source": "arguments",
          "source_pointer": "/subject",
          "readback_pointer": "/subject"
        },
        {
          "source": "arguments",
          "source_pointer": "/body",
          "readback_pointer": "/body"
        }
      ]
    }
  },
  "verified_checks": {
    "cedar_sent_exact": "work:3984db31970f1feb3a57:19ff19b5afc99f9ac2fb07bddacd23331088560003535e7c55544fa8d4c14e45"
  },
  "provider_record": "PL33-cedar-001"
}
```

A Sent read supplying that evidence can establish sender-side publication in this simulation. The business criterion of recipient delivery needs a separate authorized source, such as a trustworthy timestamped delivery event or recipient acknowledgement appropriate to the Goal.

### E. Real-model closeout and usage

The final Next returned `status: insufficient_context` and `recommendation: null`. Its saved coverage statement reads:

> Covers all three approved decisions, the matching Jira and Calendar records, and the three exact Sent copies as of Nov 20 at 22:18:56 UTC. The bounded search did not recover an authoritative cutoff date or recipient delivery evidence for any of the three notices; timely delivery remains unverified.

The fixture code contained a rewrite intending a November 27 cutoff. The signed Goal wording embedded in part A still says “By Friday at 16:00 UTC.” The three partner dates in the scheduled rows establish when those events are planned. The final model could not recover a calendar-dated deadline for notice delivery from the evidence it received. This discrepancy is visible directly in the record. Its cause at the fixture-to-admission boundary remains unverified. The absence of recipient delivery evidence is an independent blocker even if November 27 is confirmed as the intended cutoff.

The runner observed the unchanged `waiting / reassess / no_supported_next` state and stopped after its autonomous-wake observation period. Its diagnostic is `No autonomous wake`. This was the harness's reporting of a stable native wait. The Goal record remained `active`. No canonical closure result was recorded.

| Segment | Physical model contacts | Reported turns | Input tokens | Reserved input tokens at closeout | Preservation check |
| --- | ---: | ---: | ---: | ---: | --- |
| Cold, expanded Goal | 29 | 29 | 642,275 | 0 | Match |
| Continuation after Calendar schema repair | 66 | 66 | 1,972,615 | 0 | Match |
| Expanded cap, first segment | 9 | 9 | 392,730 | 0 | Match |
| Expanded cap, Cedar lookup segment | 11 | 11 | 397,561 | 0 | Match |
| Expanded cap, exact Cedar approval and final check | 8 | 8 | 351,274 | 0 | Match |

The shared expanded window allowed 42 additional physical contacts, 45 tool reservations, 8 MB of model input, 4 million input tokens, and 45 minutes. Its three segments used **28 contacts**, **8 tool reservations**, **1,141,565 input tokens**, and **4,394,236 input and schema bytes** on one deadline. The prior 66-contact window had reached its model ceiling and remained closed. Preservation receipts for all five segments report a match against the protected prior holds. All newly counted physical model contacts in these segments had reported usage.

### F. Provenance for independent follow-up

The extracts above were checked against these saved source records. They are included here so a reviewer can follow the case with this file alone. Paths are provided for a maintainer who can retrieve the raw artifacts.

| Embedded record | Saved reference |
| --- | --- |
| Cold native stop and physical usage | `artifacts/alpen-aster-cold-20261120/live/{native-stop,usage,preservation}.json` |
| Exhausted intermediate run and physical usage | `artifacts/alpen-aster-output-contract-20261120/window/{native-stop,usage,preservation}.json` |
| Signed assignment, provider state, approvals, and native checks | `artifacts/alpen-aster-final-window-20261120/finish/{signed-link,provider-state,approvals,work}.json` |
| Cedar read-only lookup and exact-approval control | `artifacts/alpen-aster-final-window-20261120/lookup-native/proof.json` and `finish-qualification/approval-preflight.json` within the same run bundle. |
| Final model output and observed stable wait | `artifacts/alpen-aster-final-window-20261120/finish/host/call-0008-response.json` and `finish/failure.json` within the same run bundle. |
| Fixture rewrite and original intent | `artifacts/alpen-aster-cold-20261120/cold_aster.py`, function `shift_dates`, compared with the signed Goal above. |
