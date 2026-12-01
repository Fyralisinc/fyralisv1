# Fyralis company harness implementation plan

Date: 2026-10-23.

Status: implementation authorized on 2026-10-23 in a new integration branch. The requested order
is broad tool access, a resumable execution runtime,
then a learned Alpen ability. The October 23 scope expansion includes building and qualifying
tools, learning from demonstrations, and maintaining and improving ongoing outcomes. This document
records the design. The subsequent user instruction authorizes implementation and local proof;
connected company effects, paid calls, deployment and paused campaigns retain their existing
authority and budgets. See the [implementation specification and work packages](fyralis-company-harness-implementation-spec-20261023.md).

## 1 Product outcome and scope

Fyralis should turn a short company request into completed work with progressively less
explanation, preparation and supervision. It must understand the company's conditions, perform
permitted actions, retain progress through interruptions, establish what actually happened and
improve its approach from later evidence.

The planned delivery has five linked requirements:

- A broad, reusable tool surface across company knowledge, work tracking, communication,
  documents, development, computation, browser interaction and continuing work.
- A bounded way for Fyralis to build a missing company-specific tool, qualify its behavior and
  reuse an exact version through the same tool service.
- Procedural learning from company records and explicitly shared demonstrations, preserving
  the difference between what someone did, why they did it and what is an authorized rule.
- One complete Alpen ability: prepare and coordinate auditor review of reported security fixes,
  including a real correction, external confirmation, an asynchronous response and later reuse.
- An ongoing mandate to keep that review evidence current for a defined release scope, then
  test an improvement that prevents a recurring preparation error upstream.

Do not narrow the tool foundation to the audit example. Equally, a catalog of callable tools
does not establish that Fyralis can carry work through to completion.

This plan changes the milestone order in the
[Operating Program plan](fyralis-operating-program-library-end-to-end-20261015.md):
tool access and bounded execution move ahead of a durable program library. Preserve that plan's
source distinctions, authority boundaries, organizational adoption measures and outcome gates.
Its manufacturing and wider organizational redesign proposals remain separate later work. This
expansion includes one measured improvement to Alpen's audit preparation process, not a general
organizational redesign platform.

The first complete proof must connect these requirements: observe an authorized demonstration,
build a revision-consistency checker, prepare a real review packet, handle a correction, maintain
the packet when its inputs change and test a warranted preventive improvement. Keep the initial
population small. Broad integration coverage and this bounded company proof remain separate gates.

The immediate scope excludes automatic risk acceptance, launch approval, production deployment,
payments and physical machine control. Their supporting tools may expose preparation and reads;
enabling consequential effects requires a separately defined business scope. This exclusion
does not remove ordinary authorized document, issue, message and development actions from the
tool foundation. Preparing a CI-check change and opening its PR is included; merging or enabling
it in the company's pipeline requires the applicable adoption authority. The initial exclusions
are delivery boundaries, not permanent limits on the product's ambition.

## 2 Current foundation and exact gaps

Implementation update: the new branch preserves the latest consolidated source and integrates
first-class capability Learning, descriptive grounding and human-inquiry reassessment from
`2c141e75`. See the [source selection and proof](../reports/company-harness-integration-20261023.md).
The original planning snapshot below is historical. Current `CapabilityDefinition`/`CapabilityRecord`
and their canonical store now supply the ability lineage; extend them with separate execution
bindings rather than create a second ability store. Ordinary work observation intake and external
action authority still require the operational boundaries in the implementation specification.

The planning checkout is on codex/relationship-meaning-coverage at
78e1045459685251a01344c5b675e7c66ec3793c with substantial existing tracked and untracked changes.
HEAD alone does not identify the implementation. At planning time, the active-host pointer named
the unified Ask runtime-final closure with source digest
b6dfede2097f213234a13eb13220a2f56a61b59c9205dc42c06a9632068d387c.
The selected Ask, transport, composition, Next, conversation, request-journal, authority and
Learning-assessment files matched that closure. This is source comparison, not a new execution
qualification. Re-establish the selected baseline at implementation time.

| Existing boundary | Reuse | Missing behavior |
| --- | --- | --- |
| Evidence, Objects and State | Original custody, governed identities, observed versus synthesized knowledge, versions and access closure | Operational tool observations need a native intake path with their real source semantics |
| Source connectors | Slack, Jira, Notion and meeting/document acquisition, normalization and checkpoints | On-demand operational reads and external action adapters |
| Connection setup | Existing OAuth state checks, credential references, provider identity checks and selection | Operation-specific grants, write scopes, connection lifecycle and additional providers |
| Retrieval and Learning | Source/history research, maintained explanations, case assessment, correction and canonical publication | Ability discovery, proposed definitions and assessment of subsequent work |
| Product Ask | Cited answers, current-message interpretation, attributed reports and supported native commands | Multi-step tool use, work submission, work steering and ongoing status |
| Goal Next | Grounded action recommendations, inquiries, Decisions and prospective expectations | An executable ability reference and a durable work launch |
| Authority and Decisions | Named actors, scoped choices, versions, expiry and revocation | Grants tied to external operations, resources, destinations and optional work scope |
| Journals and workers | Command identity, transactions, leases, budgets and recovery patterns | External-effect uncertainty, durable waits and resumption after external events |
| Outcomes | Separate execution, immediate effect and parent Goal effect | Tool confirmations and business observations linked to the actual work instance |
| Code and artifact creation | Repository and computation adapters planned in T2 | Generated-tool specification, isolated qualification, trusted activation and retirement |
| Demonstrations | Existing attributed reports, original custody, source permissions and Learning | Scoped demonstration intake, observed-step reconstruction, rationale correction and later-case assessment |
| Ongoing outcomes | Existing Goal change routing, outcome review and the planned E2 waits | A bounded maintenance mandate, operational input dependencies and corrective execution through the same work service |

References to T2/E2 in this inventory are planned dependencies, not existing capabilities.

Specific implementation constraints:

- [SourceConnector](../../src/fyralis/connectors/api.py) is a polling interface. Do not turn it
  into a general command executor or make acquisition credentials implicitly writable.
- [ProductAskCliProvider](../../src/fyralis/providers/product_ask_cli.py) uses the shared structured
  product answer contract over CLI, without an external tool loop. The explicitly selected API
  adapter preserves the same prompt/decoder. [Current transport decision](../learnings/decisions.md#dec-20261031-pilot-cli-reasoning--app-ask-follows-the-cli-reasoning-setup).
- [Codex transport](../../src/fyralis/providers/codex_transport.py) disables shell, apps and web
  search. Do not globally enable those capabilities for Assimilation or Learning.
- [Goal Next acceptance](../../src/fyralis/app/goal_next.py) can record recommendation acceptance
  and an expectation; that is not external execution.
- [Product request recovery](../../src/fyralis/answering/product_requests.py) has short-request
  cancellation semantics. Multi-day work must have its own lifecycle.
- [AuthorityBinding](../../src/fyralis/semantic_loop/authority.py) has Goal-scoped authority.
  Existing grants cannot silently become Jira, Slack, repository or publication permission.
- [CapabilityAssessment](../../src/fyralis/semantic_loop/object_states.py) describes a subject's
  assessed ability. It is not an executable tool or ability definition.
- [Goal change routing](../../src/fyralis/app/goal_gap_worker.py) and
  [outcome maintenance](../../src/fyralis/app/goal_outcome_maintenance.py) already perform bounded
  invalidation/review. Reuse their visibility, currentness and recovery patterns; they are not
  a general operational monitor or authority to launch corrective external work.

## 3 Design boundaries

A tool performs an operation. An ability describes how to accomplish a class of outcomes in a
company. A work instance records one attempt under particular inputs and authority. An ongoing
mandate is a maintained mode of that work, with a desired condition, explicit scope and end/review
boundary; it is not a second Goal or an independent workflow engine.

Use one company knowledge system and one external execution path. Ask, Goal Next and an approved
recurring trigger must ultimately submit to the same work service. They do not acquire separate
executors. Existing native commands continue to call their existing application services.

The execution model may select tools, interpret results, revise a plan and propose effects.
Trusted code owns connection identity, allowed operations, validation, current permission,
dispatch, action identity, usage accounting and externally confirmed status.

The execution context may use shell, browser and application tools through qualified adapters.
The knowledge-formation contexts retain their existing capabilities. Tool output, documents,
messages and generated artifacts cannot grant additional authority or override host policy.

A company ability may begin as a source-derived procedure or an explicitly proposed procedure.
Claims that it reliably works require evidence. Ordinary authorized one-off work does not need
to wait for a learned generalization, and it must not automatically create a reusable ability.

Building a tool is ordinary bounded work using the repository and computation tools. Its source
and qualification are versioned artifacts; its callable contract uses the existing catalog.
Do not build a second tool registry, package platform or agent that can approve its own code.
Activation can occur under an existing scoped grant when that grant covers the qualified effect;
request a new decision only when the concrete change exceeds that authority.

A demonstration is original evidence of a particular performance and attributed explanation,
not an automatic policy or permission grant. Learning may propose procedure changes; trusted
publication and execution bindings retain their separate roles.

Maintaining an outcome and improving a method are different operations. Maintenance restores
the agreed condition under current authority. Improvement proposes and tests a changed method,
then adopts or rejects it using declared quality, effort and cost measures. Neither may quietly
change the requested outcome, enlarge permissions or replace a company approval requirement.

## 4 Delivery order and gates

| Stage | Deliverable | Exit gate |
| --- | --- | --- |
| P0 | Baseline, company integration inventory and implementation scope | G0 Exact paths, resources, authority and source fixtures are known |
| T1 | Small tool contract and dispatch core without production persistence | G1 Correct discovery, permitted invocation, verification and successful correction |
| T2 | Broad adapters and connection availability | G2 Required tool-family implementation matrix is complete |
| T3 | Durable external actions and controlled connected qualification | G3 Each pilot operation is confirmed and recoverable at its real external boundary |
| E1 | Bounded work loop using the same tool service | G4 A complete multi-tool task and correction succeed before durable work infrastructure |
| T4 | Build, qualify and activate a missing tool using E1 | G4T An independently checked tool version is callable, correctable and revocable through the same dispatcher |
| E2 | Durable work, waits, cancellation and resumption | G5 Interruptions, uncertain effects and multi-day waits preserve correct progress |
| E3 | Ask and Goal integration | G6 The actual user request reaches verified work results through one product path |
| A1 | Alpen discovery, demonstration learning and procedure core | G7 Source discovery and held-out usefulness; G7D a corrected demonstration transfers to a different case |
| A2 | Versioned ability definition, approval and reuse | G8 One maintained definition supports correct invocation, revision and historical reads |
| A3 | Bounded Alpen execution pilot | G9 Real review handoff, correction, response and outcome complete |
| O1 | Maintain the Alpen outcome across changing inputs | G9O Scoped change detection, targeted repair, fresh confirmation and stopping behavior succeed |
| A4 | Improve the procedure and prevent recurring work | G10 Held-out reuse plus an adopted, measured process improvement without bespoke runtime changes |

G2 is implementation breadth. G3 is connected qualification; track each operation separately.
A missing account or scope leaves its connected gate open. Do not quietly delete that tool family,
substitute a mock result or claim broad live readiness. Independent execution development may
proceed after G2 and the exact G3 operations it uses; release claims must identify outstanding
families. Alpen business execution requires all of its own G3 dependencies.

T4 follows the smallest E1 loop because creating a tool is itself work; it precedes the Alpen
pilot that depends on that tool. Its deterministic qualification precedes any separately budgeted
live code-generation evaluation. A1 demonstration capture can be prepared after T2, but G7D needs
the E3 intake path and G4T checker for the complete Alpen proof. O1 starts with a controlled
change-and-repair core before adding durable mandate metadata. It follows G9 for real Alpen use.
G10 separates improved procedure reuse from preventive process adoption; both are required to
claim the full expanded plan complete, and a blocked adoption remains an explicit open gate.

Implementation requires a subsequent user instruction, which may authorize several stages at
once. Passing a gate does not expand the authorized scope or spending limits, enable unattended
work or resume historical campaigns.

## 5 P0 Establish the baseline and account inventory

1. Select the implementation checkout and record its complete source/resource closure, including
   dirty changes, untracked package files, provider contracts, migrations and configuration.
   Preserve unrelated work. Use an isolated checkout if needed, without transferring proof claims.
2. Read current runtime and pause records. Identify the exact company, principal, database,
   current source cutoff, existing model allowances and active host consumers.
3. Inventory Alpen's actual applications, workspaces, repositories, document stores and identity
   mappings. Record read access, write access, current connection status and missing consent or
   credentials without copying secrets into the plan or model context.
4. Choose the actual email/calendar and document providers from this inventory. Implement one
   real provider for each required family first; do not prebuild speculative alternatives.
5. Define test destinations: a controlled issue/project, channel/thread, document folder,
   repository/branch and any mailbox/calendar fixtures. Real company cases remain separate.
6. Freeze original Alpen procedure records and retrieve eligible case histories only through
   authorized sources. Separate discovery inputs, historical reconstruction and withheld later
   material. Record missing case evidence.
7. Name the integration owner, runtime owner and Alpen operational sponsor before their
   respective connected gates. These are implementation roles, not people inferred from job titles.
8. Select an actual audit preparer and one explicitly shared demonstration: application/window
   scope, allowed recording or artifact inputs, retention, intended use and stop control. The two
   historical records below contain no such demonstration; acquiring it is a real dependency.
9. Identify the first missing-tool question and independent expected results before generation.
   For Alpen, start with finding/fix/test revision consistency using actual artifact formats.
10. Agree the maintained outcome's finding population, release reference, freshness window,
    review/end date, corrective permissions, escalation recipient and total operating budget.
    Establish the existing preparation method and improvement measures before observing results.

G0 requires an explicit required-operation matrix, a bounded fixture set and all unresolved
connection or business-authority dependencies. Do not run providers merely to discover which
environment or policy should have been selected.

## 6 T1 Define and prove the tool core

### Tool and connection contracts

Start with typed Python contracts and injected adapters. No production migration or autonomous
model loop is needed to establish the core.

| Contract | Minimum information |
| --- | --- |
| Tool definition | Stable identifier/version, description, input and output schemas, resource kinds, read/effect classification, verification method and supported recovery semantics |
| Connection | Tenant, provider/workspace identity, secret reference, authenticated external actor, granted scopes, selected resources, generation and connection status |
| Resource reference | Provider, connection, immutable native ID where available, readable locator and expected revision or freshness information |
| Invocation | Trusted principal, tool version, exact arguments, resource/destination scope, optional work/ability version and bounded usage authority |
| Result | Structured output, external IDs/revisions, observation time, verification basis, partial/truncated status and typed error or uncertainty |
| Action grant | Issuer/actor, permitted operations and resources/destinations, validity, revocation, applicable limits and optional work or ability restriction |

The model can request a tool by meaning, inspect its schema and invoke only an issued identifier.
A catalog response reflects actual connection and policy availability. Distinguish disconnected,
readable, executable, approval-required and temporarily unavailable operations.

Use MCP discovery/invocation when a suitable maintained server exists and direct clients where
that is simpler. Both enter the same trusted dispatcher. Server annotations are descriptive
input, not a substitute for locally enforced effects and authority. Freeze the reviewed tool
schema/version; a changed remote schema must be revalidated before it changes allowed behavior.

Do not accept arbitrary endpoint URLs, credentials or unconstrained HTTP mutation from model
arguments as a shortcut around adapter coverage. Browser and code tools are explicit capabilities
with their own workspace, resource and network boundaries.

### Execution behavior

1. Resolve the connection and native resource under the current principal.
2. Validate arguments and permissions, including the proposed information destination.
3. Refresh decision-critical data when the snapshot is insufficient for the effect.
4. Prepare the concrete operation and identify any missing input or required approval.
5. Invoke the adapter under the assigned allowance.
6. Read back the result or obtain the operation's supported confirmation.
7. Return what is confirmed, uncertain or still missing, with actionable correction feedback.

Use a small fixture covering one native service, one read adapter and two different write
semantics. Prove an invalid-but-correctable request can be corrected and completed, and that
denied access remains denied. A rejection-only test does not pass G1.

G1 also covers resource identity, stale input, result truncation, permission changes and a tool
returning success without the intended external state. Preserve generated artifact identity
separately from knowledge claims.

## 7 T2 Implement broad tool access

The following inventory is the required initial surface. Exact identifiers are chosen with the
contracts; these operation descriptions do not claim existing endpoints in Fyralis.

| Family | Required initial operations | Reuse and additions |
| --- | --- | --- |
| Fyralis knowledge and native commands | Search/read State, history, originals and subjects; inspect Goals/Next/Decisions; submit attributed reports; invoke permitted native Goal/Decision commands | Wrap existing authorized services; no direct SQL writes or second semantic writer |
| Jira | Search/read issue, comments, linked work, history and attachments; discover fields/transitions; create/edit issue, comment, assign, link and perform allowed transition; read back | Reuse acquisition parsing, identity and HTTP handling where suitable; add operational adapters |
| Slack | Resolve users/channels; read/search available conversations; post/reply/edit permitted messages; read back message/thread | Reuse source identity, capture and credential patterns; add write grants and operation-specific scopes |
| Documents and artifacts | Read/search files and revisions; create/edit documents, tables and review packets; generate/export PDF/spreadsheet artifacts; inspect destination sharing | Reuse source custody and document identifiers; add authoring adapters and controlled artifact workspace |
| Repositories and development | Read code/diffs/PRs/reviews/checks; create branch, edit files, run selected checks, create/update PR and request permitted review | Add repository adapter and isolated execution workspace; no implicit merge or production deployment |
| Email and calendar | Search/read threads; draft/send authorized messages; inspect availability; create/update/cancel permitted meetings; read back | Add the actual company provider identified in P0; respect recipient/calendar scope |
| Computation and operational data | Bounded Python/shell execution, table analysis, approved database reads, logs/test-result inspection and export | Add supervised process jobs, explicit mounts, network scope, time/output limits and cancellation |
| Tool and small application authoring | Specify/build/test a parser, checker, report generator, narrow adapter or task-specific view; package and inspect its immutable artifact | Reuse repository/computation/document tools; T4 adds qualification and activation, not a separate general IDE |
| Browser | Inspect current page, navigate, fill forms, execute permitted submissions, retrieve confirmation/artifacts | Add controlled sessions; use for actual API gaps, with the same effect and destination checks |
| Demonstrations and human observations | Import an explicitly shared walkthrough/recording or capture scoped steps; retain artifact revisions and attributed explanations; ask a targeted clarification and accept correction | Extend native intake and conversation; start with one structured browser/API trace plus narration, without a general desktop recorder |
| Human and continuing work | Prepare a decision request, receive a response, inspect/steer/stop work, poll a specific condition; prepare/activate/review/end a maintained mandate | Initially expose commands/hooks; E2 supplies durable waits and O1 supplies bounded outcome maintenance |

A tool family is implemented only when its declared operations have working adapters, input/output
contracts and scoped native tests. A string in a catalog or a mocked success response is not
implementation. Unavailable permissions remain visible at connection and invocation time.

For each adapter:

- Preserve native provider IDs and explicit cross-system references. Resolve aliases through
  existing identity machinery; do not merge users or work cases by display name.
- Return sufficient source content and completeness metadata for the task. Fetch Jira link and
  history data explicitly where needed; the existing capture field list is not full workflow history.
- Separate credential scope from company authorization. Reading a restricted finding does not
  permit posting it to a wider channel or external auditor.
- Define rate-limit and transient-read retry behavior. Never use a generic write retry policy.
- Support a positive correction path for provider validation errors without inventing choices.
- Keep long-running computation/browser jobs inspectable and cancellable. They must not retain
  broad credentials or execute outside the permitted workspace/network.
- Inspect upstream maintenance, schemas and dependency footprint before adding an MCP server or
  package. Do not build another connector framework around each provider.

The broad catalog is discoverable, but sessions receive only relevant permitted schemas. Allow
additional discovery during work instead of a fixed prompt containing every tool.

G2 has a row per operation: owning stage, implemented, local/native proof, connected proof,
authority scope, known limitation and owner. T2 proves adapter primitives and capture/import
transport. Generated-tool activation belongs to T4, semantic demonstration learning to A1 and
durable continuing/maintained work to E2/O1; mark those pending their own gates rather than claiming
them at G2 or creating a circular dependency. Do not describe code-only coverage as connected coverage.

## 8 T3 Make external actions durable and qualify connected operations

### Single action journal

After G1 demonstrates the dispatch core, add the minimum append-preserving action records needed
for real writes. These records are operational history, not company State.

An action records its tenant, command identity, tool/connection version, principal, exact
argument digest, resource/destination, applicable grant/approval, attempts, external operation ID,
confirmation and error/uncertainty. Secrets are referenced and never journaled.

Use the same command identity only for the same intended operation. An explicit corrected payload
gets a new action identity linked to the rejected attempt. A retry of unchanged uncertain work
retains its identity and first reconciles the external state.

States are prepared, submitted, confirmed, failed, uncertain and cancelled-before-dispatch.
An asynchronous provider acknowledgment can remain submitted until its completion is observed.

Write intent before dispatch, make the remote call outside the transaction, and persist the
response afterward. A crash in that gap produces uncertainty. Reconcile using provider-supported
idempotency or stable readback evidence. If no reliable reconciliation exists, stop for resolution;
do not manufacture exactly-once guarantees or silently resend.

A cancellation after dispatch cannot erase an effect. Preserve the action, cancel further work,
and expose any required compensation as a distinct authorized operation.

### Approval and connected proof

A trusted configured grant can authorize routine actions within a declared scope. When approval
is required, prepare the exact operation first and bind approval to its arguments, destination,
relevant input versions and scope. Material changes invalidate that approval. Recheck current
authority and critical facts immediately before dispatch.

Reuse actor authentication, currentness checks and the existing decision presentation, but keep
external ActionApproval as a typed binding to the prepared action. A Goal Decision may be linked
as context; committing a descriptive option is not itself permission to perform an external
effect. Work without a Goal must not require creating an artificial Goal or broadening a legacy
Decision scope. Record both the requesting human and the actual external service actor.

Use controlled destinations to prove each enabled write and its readback. Test expiry/revocation,
stale input, provider validation correction, response loss, duplicate delivery and interruption
at the real adapter boundary. For operations that cannot be safely faulted in a live account,
label the controlled recovery proof separately from normal connected success.

G3 requires operation-specific confirmation and reconciliation evidence. Historical intake tests
or a successful API status code cannot substitute for it.

## 9 E1 Prove the smallest work execution loop

2026-10-23 planning requirement: after enough authorized context to understand the request, the
same execution model must create and persist a short versioned plan before invoking a tool.
The plan names steps, dependencies, unknowns and the original completion keys; it grants no
authority. Execute -> inspect -> revise the plan -> continue. Revisions preserve history, record
why they changed, and keep the outcome/limits fixed. Planning uses the same work allowance and
survives restart. Steering or a material dependency change requires a current plan before further
effects. See the [concrete continuation tasks](fyralis-company-harness-implementation-spec-20261023.md#2026-10-23-continuation-explicit-planning-and-complete-interaction).

Add one bounded execution driver over the T3 tool service. Initially use an in-memory work
checkpoint with a scripted provider and controlled adapters to prove the loop before adding
durable work tables, dashboards or a scheduler.

A work request contains the user's outcome, current context references, completion criteria,
permitted scope, budget and an optional ability version. A model may propose a missing completion
criterion; it cannot silently redefine the requested outcome.

The loop:

1. Read relevant company understanding and identify missing operational facts.
2. Discover permitted tools and refresh the facts needed for the next decision.
3. Prepare a bounded next action or a specific human decision.
4. Execute through the common tool service and inspect confirmed results.
5. Correct an expected mistake, revise the remaining plan or wait on an explicit condition.
6. Finish only when the declared completion evidence is satisfied; otherwise preserve partial
   progress and explain the exact unresolved decision or condition.

Use the existing provider and budget infrastructure, but define a distinct work interaction
contract. Do not repurpose Question answer JSON as an executable command language or globally
enable external tools on all Codex conversations. Do not introduce a separate classifier,
planner and judge call for every step without a measured need.

The model can reason flexibly within its scope. Do not encode every company procedure as a rigid
DAG. Trusted transitions, grants and completion checks remain deterministic where their meaning
is mechanical.

G4 is a complete request-to-result interaction across several tools, including one explicit
correction and one scoped human decision. A manually authored procedure may qualify the runtime;
it cannot qualify autonomous discovery.

## 10 T4 Build and qualify a missing tool

### Smallest useful tool-building loop

The first requirement is a useful missing operation, not a general ability to generate code.
Reuse T2 repository/computation tools and the E1 work loop. Search the permitted catalog and
existing company utilities first; adapt an existing checker when it satisfies the requirement.
Prefer a temporary script for a one-off computation. Publish a callable version only when reuse
is justified by the selected ability or an actual recurring task.

1. Record the required input/output behavior, supported cases, expected effect and completion
   checks. Identify what existing tools cannot do, along with time/cost and dependency limits.
2. Generate or adapt a small implementation in an isolated workspace, without company secrets.
   Use selected dependencies and fixtures; source files and imported content cannot grant access.
3. Run it against independently chosen examples, boundary cases and a known expected mistake.
   A test suite written solely by the same generation attempt is insufficient qualification.
4. Give actionable feedback, correct the implementation and rerun the affected checks. Retain
   the failed candidate and compact failure evidence; do not change expected results to make it pass.
5. Package exact source bytes, input/output schema, runtime/dependency versions, effect class,
   resource/network scope, owner, verification method and qualification receipt as one artifact.
6. The trusted tool service validates that artifact and its applicable activation grant, then
   registers an exact version in the T1 catalog. Test invocation through the real dispatcher.
   Generating a manifest or passing local tests cannot itself activate the tool.
7. Reuse the version, observe real failures and retire or replace it when needed. A changed
   implementation or material dependency requires new qualification; never mutate accepted bytes.

The first generated tool is pure computation over authorized input artifacts: no credentials,
external network or writes outside its temporary workspace. Enforce that boundary in the process
runtime, including subprocesses and dependencies. Returning a file is not publishing that file.
Future composed/effectful tools must invoke permitted child operations through the same dispatcher;
the effective permissions cover every child effect. A read-only wrapper cannot conceal a write.
Adapter code that needs direct provider transport goes through the same reviewed adapter boundary
as T2 before activation; arbitrary HTTP code is not an escape hatch.

### Concrete Alpen tool

Proposed operation: `alpen.review_evidence_consistency`. It joins the actual finding references,
reported fix revisions and test artifacts into a checkable manifest. It does not decide whether
the fix is secure, the tests are sufficient, or an auditor has accepted it.

| Element | Initial contract |
| --- | --- |
| Inputs | Resolved finding IDs and links; repository identity and intended fix revision; test/check artifact ID, executed revision, relevant run metadata and original locator |
| Output | Per finding: consistent, mismatch or unknown; exact compared references; missing fields; reason and evidence locators |
| Known mistake | Packet points at illustrative revision R2 while the supplied test artifact identifies R1; return mismatch with the affected finding |
| Successful correction | Supply a verified R2 test artifact; confirm revision consistency while leaving test adequacy and reviewer acceptance separately unresolved |
| Other cases | Missing test revision stays unknown; duplicate epics do not duplicate cases; unrelated repository or ambiguous revision mapping cannot pass |

R1/R2 are illustrative placeholders, not actual Alpen commits. Use real permitted artifact formats
at implementation. Resolve commit/merge relationships from original repository/check metadata;
matching labels or assuming an ancestor was tested is insufficient. Where equivalent coverage is
claimed, retain the explicit evidence and responsible judgment rather than inventing equality.

G4T requires the build → failed candidate → corrected candidate → trusted activation → invocation
→ revocation/retirement lifecycle. First prove it with controlled code and fixtures, then evaluate
bounded live generation separately. Use a withheld fixture to test the behavior, not just the
generator's own examples. Full G4T completion requires a model-authored or model-adapted tool that
passes those checks and is actually invoked through dispatch; controlled code alone qualifies
only the mechanism. A successful checker run establishes consistency of supplied evidence;
it does not establish review readiness or security effectiveness.

### Small applications and cleanup

The same authoring tools may produce a task-specific review table showing finding, fix revision,
test evidence, outstanding question and proposed action. Start with the existing document/table
surface. Add an interactive view only if the pilot demonstrates a concrete interaction need;
its actions call the existing work service and its data respects current access checks. There is
no separate database of findings, approval system or application-hosting platform in this plan.

Retain only useful accepted tool versions and required historical artifacts. Remove candidate
runtime registrations, temporary environments and unused generated views after retaining compact
qualification receipts. Tool revocation blocks new and resumed invocations of that version;
do not silently switch a pinned run. References from active abilities, work and mandates must be
resolved by an explicit compatible migration, pause or retirement before deleting runnable assets.

## 11 E2 Persist work and support long waits

### Minimum durable state

After G4, add work instances and the checkpoints/wait records they require. Reference the existing
action journal instead of duplicating effect receipts.

| Record | Required meaning |
| --- | --- |
| Work instance | Stable identity, requester/principal, intent, completion criteria, source/Goal context, scope, budget, optional pinned ability version and current status |
| Checkpoint/event | Durable progress, accepted decisions, pending actions, current next step, actor and version; compact context sufficient for resumption |
| Wait | Specific external condition or human response, resource/cursor, expiry or review time, and responsible work instance |
| Usage | Model/tool/computation usage and reservations attributable to the run, including failed attempts |
| Result | Confirmed effects, remaining gaps and completion evidence; distinct from a business-benefit assessment |

Use statuses queued, running, waiting, needs_attention, completed, failed and cancelled. A wait
carries a reason such as human_decision, external_event or budget_pause. Expiry moves work to a
declared attention/review state; it does not fabricate completion.

Reuse PostgreSQL transaction, lease and command patterns already present. Add a scoped worker for
execution where needed, separate from knowledge Learning ownership. Activation is explicit.
Start with polling the particular resources a work instance is waiting on; add provider events
only where needed, with authentication, deduplication and bounded acknowledgment.

Release database locks while calling providers or waiting. A worker lease fences local ownership,
but cannot alone prevent an already-sent external operation; action reconciliation is still required.

### Resumption and control

- Resume from durable events and confirmed actions, not an assumed surviving model conversation.
- Reauthorize the principal, tool connection, target and unread/private results on each resumed use.
- Recheck decision-critical facts; an old pinned procedure cannot preserve revoked permission.
- Accept a user steering update under a versioned command. Show effects on pending actions and
  completion criteria; preserve completed effects and prior intent.
- Stop new dispatch on cancellation. Reconcile in-flight actions before declaring their status.
- Deduplicate overlapping work on the same external resource. Where serialization is necessary,
  check resource revision immediately before mutation and handle conflicts explicitly.
- Never retry a model or action beyond its existing authorized allowance. Persist exhausted or
  uncertain attempts and make their continuation requirement visible.
- Keep the work lifecycle independent of the twenty-minute Ask request cutoff. A completed Ask
  submission may reference a work instance that waits for days.

G5 covers host loss before/after dispatch, external acknowledgment loss, duplicate wakeups,
permission revocation during a wait, stale resource correction, concurrent submission,
cancellation with a partial effect and restart after the model conversation is gone.

## 12 E3 Integrate Ask and Goals through one work path

Extend the existing conversation interpretation with a passive proposed work intent and optional
reference to an existing work instance. Trusted code decides whether it is authorized and ready
to submit. Preserve explicit distinctions among questions, reports, suggestions, quotations,
hypotheticals, one-off commands and recurring authorization.

Existing saved answers and ordinary Question requests retain their fast path and release checks.
A work command cannot be satisfied by replaying a similar saved answer or reporting a plan as done.

Add native work commands for prepare/submit, read, steer, approve where needed, cancel and resume.
The product calls these commands, and the execution worker calls the same tool service. Account
connection or requested permission expansion cannot be silently granted by message interpretation.

Use this same interaction for “learn this from my demonstration,” “build the missing checker” and
“keep this outcome current.” The interpreted intents propose scoped work; they do not authorize
recording, tool activation or a recurring mandate by themselves. A direct instruction or existing
grant can supply the authority, so routine permitted steps do not require repeated confirmation.
Show the captured demonstration scope, proposed reusable procedure and maintained outcome's
scope/end conditions in the ordinary work receipt. Correcting a demonstration and ending a
mandate are native steering commands, not a second feedback or automation UI.

For Goal Next, add an optional executable ability reference and invocation proposal. Recheck the
Goal/Next versions, input closure, available connection and action authority at acceptance.
Launch work once under a stable command identity, then associate its actual outcome observation
with the existing expectation. Keep recommendation-only behavior for advice or unavailable
execution; do not backfill old recommendations into work.

The UI change is necessary for this behavior, but stays small: shared conversation receipts show
prepared work, progress, waiting reason, decisions, confirmed effects, cancellation and resume.
Goal detail links to the same work instance. Do not build an unrelated dashboard or duplicate
report/update flow.

Define submission cancellation separately from cancelling accepted work. Before durable work
creation, cancellation prevents launch. After creation, leaving the chat or closing its short
request does not stop the work; an explicit work cancellation does. Return the stable work ID
after a lost submission response so a retry cannot launch a second instance.

G6 follows the browser request through native submission, correction/approval, external action,
restart, status read and original result. Also prove an ordinary saved answer still works without
starting execution. Limit frontend tests to the changed client, receipts and work interactions.

## 13 A1 Discover the Alpen ability and learn from demonstrations

### Actual source basis

| Record | Supported meaning | Limit |
| --- | --- | --- |
| August 30 engineering Slack message, ev_1f80e7458ab81792070151328bddc02a | Findings are tracked in Jira; bridge-audit work refers to SECFIND-785 and STR-3244; some security/engineering epics duplicate linked work; critical/high findings are prioritized before public launch | Does not establish today's status, complete case histories or a universal closure rule |
| September 15 Fortnightly Sync, ev_fbab56e1baf4e9351944d17a10e5b1b8 | Describes team fixes followed by auditor fix review and report publication; accepted-risk closure should be documented in Jira | Does not establish the approver, completed review for every finding or launch authority |

The preserved originals are in
[supporting-sources.json](/Users/rachinkalakheti/fyralis-company-trial-alpen/goal-brief-live-20261013-01/supporting-sources.json).
The [earlier source analysis](../reports/operating-process-models-system-design-20261015.md)
provides context. Recheck source access and gather actual case histories at P0.

### Discovery and case reconstruction

Use the existing Learning system to find useful operating procedures among mixed company
observations. It should investigate the recurring handoff from a reported fix to an auditor
decision, while retaining unrelated material and other plausible mechanisms.

Reconstruct cases using explicit finding IDs, issue links, exact fix revisions, tests, reviewer
requests and responses. Preserve many-to-many relationships where epics cover multiple findings.
Two linked epics are not automatically one finding or independent cases.

Keep four evaluation tracks with independent provenance:

- Reconstruction supplies the audit topic and tests accurate procedure and uncertainty.
- Discovery starts with mixed material and no requested audit topic or prefilled ability.
- Demonstration learning supplies one real performance and its explanation, then tests a
  different case. It does not count as unprompted discovery or as multiple independent cases.
- Longitudinal reuse withholds later cases, corrections and outcomes until after the first version.

The initial learned output is a proposed, schema-checked ability definition with references to
accepted company understanding. No persistent library is required for this first semantic gate.
Source-stated procedure is observed knowledge. New claims about reliability or failure mechanisms
must pass current Learning grounding and falsification rules. A failed gate cannot be repaired by
weakening those rules or relabeling the original output as successful.

G7 requires useful scope, case identity, conditions, explicit unknowns and a sensible response to
a withheld case. Assess whether the procedure reduces preparation and supports a real next action,
not just whether it reads well.

### A scoped demonstration, with its reasoning preserved

Acquire an explicitly shared walkthrough from the actual Alpen preparer. The initial capture
surface is a structured trace of selected browser/API actions plus the person's narration and
linked before/after artifact versions. A shared recording or annotated document is an alternative
input, not a requirement to build background screen recording. Native capture needs a clear
start/stop and visible scope. No ambient watching or ingestion of unrelated windows is authorized.

Reuse raw custody, source access, identity and attributed-report ingestion. Add only the source
shape needed to retain the demonstration: demonstrator, authorization/capture scope, time, case,
ordered observed actions, artifact references, narration and later correction links. Distinguish
what was visible from what was inferred, and mark omitted or unreadable steps. Exclude credentials
and unrelated private content; record redaction without treating missing content as observed.

An illustrative Alpen walkthrough would show the preparer:

1. Open the security epic and its linked engineering work; identify the actual finding and
   explain which tracking location owns this particular handoff.
2. Locate the reported fix and test run, explaining the intended revision and any ambiguity.
3. Select the evidence needed by this auditor, remove information outside the recipient's scope
   and assemble the review packet.
4. Explain which unresolved questions require an engineer or reviewer, and what evidence would
   allow the next action. Prepare or perform the real handoff only under its existing authority.

These are proposed capture targets, not observed actions in the two historical source records.
Reconstruct a draft procedure and return the material uncertainties to the demonstrator. For
example: “You omitted the engineering link; is it redundant here, restricted for this recipient,
or something every review should omit?” Ask about consequential ambiguity rather than narrating
every click or requiring a complete process specification from the person.

Classify each extracted element with its source and uncertainty:

| Element | Treatment |
| --- | --- |
| Required condition | A stated rule attributed to its source; verify the applicable policy/owner before treating it as company-wide |
| Personal preference | Preserve as a preparer's preference unless authorized as a shared method |
| Workaround or case exception | Record its triggering condition and limit; do not generalize it automatically |
| Observed action | Retain exactly what happened and the artifact state; absence of a click does not prove a step is unnecessary |
| Inferred rationale | Keep as a hypothesis until clarified or supported by further evidence |

A correction such as “I skipped it only because this auditor already had the prior packet” must
revise the candidate's applicability and remain linked to the original trace. The example is
illustrative; do not seed it as a real Alpen rule. Source-described procedure can support a
provisional ability after one demonstration, while learned effectiveness still requires the
existing independent-case and falsification rules.

G7D follows capture → attributed intake → candidate procedure → material human correction →
revised procedure → a different case. The new case must require adaptation, such as a different
auditor or missing test revision, rather than replaying the same clicks. Verify that Fyralis
recognizes the missing condition, uses the qualified checker where applicable and seeks the
specific needed evidence. Include a conflicting instruction or source correction and preserve
uncertainty rather than selecting whichever report arrived last. Withhold case outcomes and
expected answers from the learning inputs. Mechanical capture/replay and live procedural learning
remain distinct qualification results.

If key facts are still missing, use the same work service to acquire them: run an already
permitted targeted check, retrieve the exact original, or request a specific human observation.
The request and the returned observation are separate records; no response cannot become a fact.
For Alpen, ask for the test run tied to the intended revision, not a broad request to explain the
whole process. This closes the knowledge gap using existing tools without a new learning agent.

## 14 A2 Maintain one versioned ability

### Definition and ownership

Reuse the integrated CapabilityDefinition/CapabilityRecord lineage and native publication/history
service. Render a readable Markdown artifact from that accepted definition, with exact version
metadata and source references. Reuse the older program library's byte-recovery patterns where
needed, without installing its competing canonical store. A human edit proposes a validated native
revision; it does not overwrite canonical bytes. Add the minimum separate execution binding only
after G7 establishes usefulness. Do not embed arbitrary code or add a generic workflow language.

| Field | Meaning |
| --- | --- |
| Identity and version | Stable ability identity, exact immutable revision and predecessor |
| Outcome and applicability | The class of work it can perform, exclusions and completion criteria |
| Inputs | Typed case/resource references, required facts and freshness requirements |
| Procedure | Readable steps, conditional judgment, known exceptions and relevant tool versions |
| Evidence | References to source-stated procedure, demonstration actions/rationale/corrections, learned explanations and actual cases, preserving their different strength |
| Verification | Evidence required for execution and intended immediate result |
| Authority requirements | Required grants/approval scopes, never self-issued permission |
| Tool dependencies | Exact qualified checker/adapter versions, supported input forms and behavior when a dependency is withdrawn |
| Maintenance use | Supported maintained condition, inputs whose change may invalidate it, and stopping/escalation requirements; the actual mandate supplies authority and limits |
| Evaluation history | Qualified cases, corrections, limitations and the candidate revision they concern |

Use a trusted publication service for validation, ownership, concurrency and immutable history.
An approved execution binding references an exact definition version and permitted scope.
A model-authored lifecycle label cannot activate it.

Current authorized retrieval should find abilities by outcome and applicability, then verify tool
availability. Initial lookup can use existing retrieval mechanisms and simple metadata; a separate
index or graph requires a demonstrated need.

When Learning revises empirical company understanding, ability maintenance should identify the
affected definition. Reference version changes for relevance; let Learning judge semantic impact.
Do not automatically rewrite executable behavior from every State update.

Keep procedure, generated implementation and active mandate separate but linked: a corrected
demonstration may revise the procedure; a parser defect may revise the tool; a changed release
scope may revise the mandate. Each change updates only the responsible artifact and affected
dependencies. Do not republish company knowledge merely to change code or copy tool source into
the Markdown definition. Activation checks that all required tool versions remain qualified.

New runs use the active approved definition. In-flight work remains version-pinned unless explicitly
migrated; withdrawn authority or invalid critical assumptions still stop affected actions.

G8 covers create, revise, explicit no-change, retire, current/history reads, concurrent revisions,
source correction/revocation, restart and unsupported definition rejection followed by successful
explicit correction. Keep earlier runs and their definitions readable under current access checks.

## 15 A3 Execute the Alpen review handoff

The proposed ability is: prepare and coordinate auditor review of a reported security fix.

A future authorized request could be: “Prepare the bridge audit findings for auditor review and
keep the remaining blockers moving.” Resolve its actual findings and desired completion boundary
before acting. A3 qualifies the bounded handoff. Continuing to maintain readiness after that
handoff requires the explicit O1 mandate. The following sequence is a design scenario, not a
claim about current issue state.

1. Resolve the relevant work represented by SECFIND-785, STR-3244 and their actual children or
   linked findings. Refresh issues, comments, links, permissions and case identity.
2. Read the reported fix, exact code revision, tests, finding requirements and auditor instructions.
   Record missing evidence without inferring that a merged PR resolves a finding.
3. Apply the corrected, provisional demonstration-derived procedure. Invoke the exact qualified
   `alpen.review_evidence_consistency` version; an R2 fix with R1 tests yields a specific mismatch.
   Obtain a permitted R2 run or request it from the responsible person, then recheck. A passing
   consistency result still leaves test adequacy and auditor acceptance separately assessed.
4. Prepare a packet connecting the finding, fix revision, relevant test output and unresolved items.
   Reuse a document/table for the review view and show the exact proposed updates there.
5. Check the destination and permitted information scope. Prepare the actual review request and
   any Jira updates before obtaining a required decision.
6. Under the bounded grant, publish the packet, send the request and update the appropriate
   tracking references. Confirm each effect independently.
7. Wait for the actual auditor response. Preserve progress through restart without duplicate
   messages or collapsing security and engineering tracking improperly.
8. If the reviewer requests retesting or different evidence, obtain the needed material, correct
   the packet and complete the review interaction within scope.
9. Capture the response and confirmed changes as original observations. Evaluate the handoff and
   its immediate effect through existing Outcome services.
10. Present any required disposition decision with its evidence. Risk acceptance, finding closure,
    report publication and launch approval retain their own authority and completion requirements.

Select a small real eligible population with an operational sponsor and actual reviewer access.
A provisional procedure may be approved for that bounded pilot without claiming learned
reliability. The first completion criterion is a verified review handoff and recorded response;
broader disposition can be added only when its requirements and authority are established.

G9 requires real permitted work and at least one successful explicit correction. Exercise lost
responses and revoked approval in controlled targets where needed, keeping that proof distinct
from business participation. A software-test observation does not establish Alpen adoption.

## 16 O1 Maintain an ongoing outcome

### Mandate and smallest core

A future Alpen instruction could be: “Keep the bridge audit review evidence current for this
release candidate until the agreed review date; fix evidence gaps within this scope and bring
me the decisions you cannot resolve.” Name the actual release reference and date at activation.
This is a maintained condition, not an instruction to repeatedly send the original review request.

Use an E2 work instance in maintained mode. Add only mandate fields and input-dependency/wakeup
metadata shown necessary by a controlled core exercise. Bounded passes share its work identity,
action history and total allowance. Do not create a new scheduler, perpetual model conversation,
business-outcome database or shadow Goal hierarchy.

| Mandate field | Concrete Alpen meaning |
| --- | --- |
| Desired condition | Current, traceable review evidence for every in-scope finding; unresolved blockers have responsible follow-up and remain needs work or unknown, never ready |
| Target and membership | Exact release/candidate reference and finding IDs, or an explicitly agreed membership rule; linked SECFIND-785/STR-3244 are starting points, not proof of the full population |
| Freshness and invalidators | Fix/test revisions, finding requirements, reviewer requests and approved recipient scope; agree a freshness window and what must be rechecked before dispatch |
| Allowed correction | Refresh originals, rerun specified checks, amend the packet and send permitted updates; no new risk acceptance, finding closure or release approval |
| Limits | Account/resource scope, cycle and total model/tool budgets, maximum check frequency, review/end date, accepted working hours or response expectations |
| Responsibility | Requester/sponsor, unresolved-decision recipient, actual engineer/reviewer commitments; assigning or messaging someone does not prove they accepted work |
| Stop and review | Explicit cancellation, scope/release change outside the mandate, authority loss, exhausted budget or end date; define the resulting final review or attention state |

Start with a controlled fixture: valid packet → changed fix revision → invalidated readiness →
targeted evidence repair → verified current packet. Prove this decision using existing E2
checkpoints before adding persistent mandate fields or production wakeup wiring. Reuse native
currentness/change-delivery patterns where their permissions and source semantics fit; operational
repository and reviewer events still need their own qualified adapter observations.

### Change, repair and stopping behavior

1. Record the actual input versions behind the current packet and readiness assessment. Subscribe
   or poll only the selected resources. Prefer an existing authorized event feed; otherwise use
   bounded polling with a persisted cursor and periodic reconciliation of missed events.
2. Deduplicate deliveries and coalesce related changes. A reliable unchanged-input check needs no
   model call. Unknown or incomplete event coverage makes freshness unknown, not implicitly ready.
3. Determine what changed and what it affects. An unrelated comment should not rebuild every
   packet. A new fix revision invalidates the evidence tied to the prior revision. A changed
   requirement whose impact is unclear requires assessment before readiness can be restored.
4. Submit the bounded corrective pass through the same runner and dispatcher. Refresh inputs,
   recheck the generated tool, rerun the permitted test or request the missing observation, and
   revise only the affected packet. Reconcile any uncertain prior write before another dispatch.
5. Verify the current artifact and relevant reviewer response. Show the condition with its source
   versions and observation time. Inform the responsible people of a material change, unresolved
   decision or failure according to the mandate; avoid repeated unchanged reminders.
6. Return to a durable wait while the condition holds. If a reviewer or test environment is shared
   with another active work item, expose the conflict and use accepted priorities/commitments.
   Do not silently reserve capacity, promise a deadline or build a general resource optimizer.
7. At cancellation, expiry or review, stop new corrective dispatch and reconcile in-flight work.
   Complete only if the agreed end condition is established; otherwise report the unresolved
   boundary. A paused/expired mandate is not ongoing protection and cannot silently renew itself.

Illustrative sequence: the first handoff uses R2 test evidence. A later permitted fix changes the
target to R3 while the packet still points to R2. Fyralis marks that finding's readiness stale,
obtains the R3 evidence, rechecks consistency and updates the existing packet. If the auditor's
earlier response covered R2, preserve it as historical and obtain the required R3 response before
claiming current acceptance. Other unaffected findings keep their established evidence. A change
to a different release outside scope requires steering the mandate, not automatic expansion.

G9O proves that sequence plus an unrelated-change control, missed/duplicate event recovery,
restart, revocation and expiry without new effects. Then observe at least one actual permitted
change/repair cycle in the pilot; fixtures prove mechanics, not sustained company operation.
Readiness is a derived assessment; work is normally waiting when ready and remains active until
its agreed end boundary. Reuse Goal expectations/outcome assessments when a real Goal is linked;
do not invent a Goal or label a packet-consistency check as launch readiness.

## 17 A4 Improve the method and prevent recurring work

Preserve what was expected, what was attempted, what the tools confirmed, what the reviewer
reported and what later happened. Feed original observations through existing intake/Assimilation
and let Learning assess supported changes.

For example, an actual reviewer return or preparer correction may reveal that a packet used
older test evidence. Correct that case and retain a candidate explanation. Matching the intended
revision is already an explicit T4 check in this plan; learning does not need to rediscover it or
invent past failures. The empirical question is where the mismatch arises and whether changing
the process reduces the work needed to catch and correct it. A claim about a recurring mechanism
still needs the existing grounding and falsification evidence.

Keep two explicit improvement gates:

- **G10a, procedure improvement:** a warranted procedure/tool revision improves a withheld later
  case, measured against the frozen baseline. Attribute a demonstrator correction, newly observed
  company fact and empirically learned mechanism separately. Do not count repeating a seeded rule
  or replaying its training case as newly learned understanding.
- **G10b, preventive process improvement:** use the same qualified checker to propose a small
  upstream change that prevents or exposes the mismatch before packet assembly. Show actual
  adoption and observed effects under the original quality and cost measures.

For G10b, first inspect Alpen's real repository/check pipeline and artifact ownership. A concrete
candidate is a CI step that emits a review-evidence manifest tied to the executed revision, then
runs the checker when the finding/fix mapping is available. The packet preparer consumes that
manifest rather than manually reconstructing provenance. If CI lacks finding context, produce
only the revision-bound test artifact there and validate the join during packet assembly. Do not
invent unavailable data or force the pipeline to maintain a second finding database.

Prepare the actual patch and a controlled demonstration with the repository tools. Reuse the
qualified checker source/version and result schema; no independent checker implementation with
diverging rules. Compare correct, mismatched and missing-input cases, runtime cost and bypasses.
Open the PR under existing authority. A human or separately authorized adoption path merges and
enables it; opening a PR alone does not pass G10b. Initially it can report findings without blocking
other work. Making it a required check is a separate concrete policy change under its applicable
authority, not a choice the generated script makes.

After adoption, observe later eligible cases, false alarms, manual work avoided, overrides and
new maintenance costs. A qualified tool can still be a poor process improvement. If results
regress, propose reverting/disabling the introduced behavior under the same authority, preserve
its receipts and return to the last accepted method. If no improvement is warranted, record an
explicit no-change finding; do not manufacture success or broaden the experiment automatically.
The ability's generated prose and the checker output cannot corroborate their own business value.

Diagnose procedure weakness separately from stale inputs, adapter failure, missing authority,
reviewer change, poor adoption or misleading measurement. Do not rewrite the procedure to conceal
a tool or data defect.

Freeze the measurement definitions before the pilot:

| Measure | Definition to record |
| --- | --- |
| Human preparation effort | Active preparation and correction time per eligible case, including work outside Fyralis |
| Clarification burden | Requests requiring a human answer; distinguish necessary decisions from avoidable information requests |
| Review quality | Missing required evidence and avoidable returns, with reviewer reason |
| Completion time | Time to the agreed actual review outcome; distinguish external waiting from system work |
| Recovery burden | Manual interventions, duplicate effects and unresolved action uncertainty |
| Maintained readiness | Time an in-scope packet is demonstrably current, duration of known stale/unknown intervals and response time to material changes; never count monitoring outages as ready |
| Maintenance quality | Necessary repairs versus unnecessary reruns/messages, missed changes, false alarms and out-of-scope actions |
| Adoption | Eligible cases offered, used, bypassed or overridden, with reasons |
| Prevented work | Observed preparation/correction steps removed after adoption, minus shifted work, false alarms and maintenance; a proposed saving is not an observed saving |
| Cost | Total model/tool/computation usage, including tool generation, demonstration effort, failed attempts, polling and maintenance |
| Transfer | A held-out case or second procedure using the same runtime, with any new adapter work reported |

Compare against the existing human/assisted procedure on matched eligible cases where feasible.
Historical replay can test recommendation quality, not counterfactual business savings.
G10 requires G10a and G10b without worsening material completion quality, plus explicit limits
from sample size, case mix and concurrent changes. The held-out population must contain at least
one independent new case; repeatedly updating the same case does not satisfy an independent-case
learning requirement. A small pilot cannot establish broad causality or company-wide reliability.

When the upstream method proves useful and is adopted, retire the superseded manual assembly
step and duplicate scheduled checks for this exact scope. Preserve a documented fallback for
missing artifacts and a dispatch-time freshness check: an earlier CI pass cannot guarantee that
inputs remain current. Keep the O1 worker responsible for its mandate and CI responsible for its
one declared check; never leave two independent systems issuing the same external follow-up.

## 18 Implementation map and lifecycle

Proposed module names below organize responsibility; they are not instructions to create all
files before their gates. Reuse a suitable existing implementation before adding one.

| Area | Reuse | Add or change | Retire or deliberately preserve |
| --- | --- | --- | --- |
| Connections | connectors/http.py; runtime custody/types; trial_onboarding and OAuth identity/secret patterns | tools/connections.py and operation-specific installation/availability support; strengthen lifecycle only for evidenced needs | Preserve capture connections and checkpoints; no silent write-scope expansion |
| Tool contracts and adapters | Existing native services, source parsers, selected maintained provider clients | tools/contracts.py, catalog.py, dispatch.py and narrow adapters; unify MCP/direct-client enforcement | Remove temporary direct-dispatch prototypes before any product release |
| Tool building and small views | T2 repository/computation/artifact tools, E1 driver and existing artifact custody/version patterns | Minimal tool-artifact qualification/activation in the same tools service; first pure checker and document review table | No second registry or general app platform; remove candidate registrations/environments after receipts; preserve referenced accepted versions |
| External authority | PrincipalContext, actor binding, existing expiry/revocation/Decision mechanics | app/action_authority.py and a typed grant/approval service with operation/resource scope | Preserve Goal-only grant meaning and history; no automatic conversion |
| Action durability | Journal, transaction, command and usage patterns | tools/action_store.py after G1; exact external operation and confirmation records | Preserve failed/uncertain receipts; no blind resend or rewritten past status |
| Work execution | Provider abstraction, budgets, leases, native readers and T3 dispatcher | execution/contracts.py, runner.py, store.py, worker.py; app/work.py and its HTTP adapter after core gates | Retire in-memory production entry points after G5; retain useful test fakes |
| Providers | ask_responses.py, codex transport and private tool plumbing | A work-specific tool loop and scoped issuance; version its prompt/wire | Preserve read-only knowledge contexts and ordinary answering |
| Ask | product/ask.py, conversation.py, provider message wire and request recovery | Passive work interpretation, native submission/reference, work steering and result receipts | Supersede the small fixed action enum only where work dispatch is needed; preserve native commands and historical decoding |
| Goals | app/goal_next.py; semantic_loop/goal_next.py; native expectations | Optional ability/invocation reference and stable work launch association | Preserve advisory recommendations; never execute historical accepted recommendations automatically |
| Evidence intake and demonstration | Connector normalization, EvidenceLedger, attributed reports and feedback/correction services | Minimal demonstration source shape and scoped capture/import; tool observations linked to actual work/action IDs; retain rationale attribution | Preserve original versus generated/attributed distinctions; do not submit a tool trace as a human report or force a Goal onto it |
| Learning | scientific_learning.py, learning_assessment.py, semantic_loop/learning_work.py and the existing worker | Source/demo procedure reconstruction and correction, ability maintenance and process-improvement proposals after G7/G7D; same semantic admission | No separate demonstration-learning agent or truth store; preserve independent-case/falsification policy and historic pauses |
| Ability definitions | Integrated CapabilityDefinition, CapabilityRecord, native capability store/publication and the older library's useful artifact-recovery patterns | Minimal separate exact-version execution binding after G7; readable artifact from the canonical definition | One capability/ability lineage; no parallel abilities/store.py or competing current program store; old versions stay historical |
| Ongoing mandates | E2 work/waits/usage, GoalGapChangeRouter visibility/currentness patterns, bounded outcome-maintenance patterns | Maintained work mode, explicit dependency versions/cursors and scope/end/repair limits after the O1 core; same worker and dispatcher | No second scheduler or shadow Goals; expire triggers and resolve dependency references on retirement |
| Outcomes and improvement | goal_outcomes.py, outcome observations/maintenance, T2 repository/check tools and the qualified checker | Link work to native expectations where applicable; frozen comparison artifact, proposed CI change and actual adoption/effect observations | Preserve execution versus effect versus broader benefit; retire replaced manual/duplicate scheduled work only after measured adoption |
| Composition and operator | app/compose.py, GoalHostPolicy, product availability, run_current and preview host | Explicit tool/work configuration, generated-code limits, capture scope, mandate activation/budgets/end conditions and matching runbook; server-owned policy | No automatic scheduler activation, global capability widening or new default model |
| Product | web/src/api/client.ts, useProductData, shared conversation/Goal receipt surfaces | Work status/steering, demonstration scope/correction and mandate condition/end receipt, linked source artifacts | Remove temporary duplicate work views after shared path proof; interactive generated views require an evidenced need |
| Evaluation and public API | Current focused native/provider/UI fixtures and public_api_snapshot.json | Changed-contract cases, explicit work/source fixtures and snapshot after native contract stabilizes | Retire superseded active fixtures only; preserve historical proof bundles |
| Documentation | Existing architecture and source reports | This plan, stage reports, current position, journey, material decisions and actual cleanup TODOs | Old plan is historical context with revised sequencing pointer, not a second active delivery order |

No production code, configuration, schema or migration changes are part of this planning delivery.

## 19 Persistence and migration sequence

Use existing PostgreSQL and transaction conventions. Keep authored definitions distinct from
operational records and empirical knowledge.

| First required stage | Persistence change | What remains unchanged |
| --- | --- | --- |
| T1 | None; injected contracts and fixture execution | Production schemas and runtime defaults |
| T2 | Only connection/grant storage proven necessary by the actual installed-provider lifecycle | Existing source checkpoints, raw custody and credentials remain valid |
| T3 | External action/grant records and append-preserving attempts/confirmations | Semantic journals and existing historical command identities |
| T4 | Artifact bytes/manifest and qualification references using existing custody; minimal exact-version registration/activation extension only if T1 catalog cannot express it | No general package store; no runnable code embedded in company State |
| E2 | Work instances, checkpoints/waits and usage association to existing action receipts | Product Ask request lifetime and old saved requests |
| E3 | Minimal association from native request/Next/expectation to a work instance | Existing Goal intent, recommendation and historical receipt meaning |
| A1 | Versioned demonstration observation payload through existing raw/Evidence intake; add storage only for a demonstrated missing field or association | Original observations/corrections stay immutable; no demonstration memory database |
| A2 | Immutable ability versions and trusted activation/approval bindings | State/Evidence remain canonical for empirical company claims |
| O1 | After its core gate, extend E2 records with mandate bounds, relevant dependency versions and wakeup/reconciliation cursors | Same work/action history, budgets, outcome services and worker ownership |
| A4 | Comparison/qualification artifacts and adoption/outcome references through existing stores | No experiment platform or second process-policy store |

Choose concrete tables/columns only after the respective core gate; avoid premature generic event
stores. Allocate migration numbers at implementation time and extend the manifest. Never edit or
reuse historical migrations. Prove a fresh install, upgrade from the selected baseline, old-record
read/replay and transaction rollback at each changed storage boundary.

Do not backfill approvals, executable abilities or work instances from historical prose. Existing
data remains unchanged unless a later explicitly authorized migration requires a narrowly defined
structural addition. Roll back deployment by disabling new submission/dispatch and reconciling
in-flight work, not by dropping operational history or reversing external effects silently.

## 20 Retirement and compatibility gates

| Item | Owner | Removal or preservation gate |
| --- | --- | --- |
| Old library-first milestone ordering | Plan maintainer | Superseded by this plan for company-harness work; preserve the original plan and source history |
| Direct adapter/prototype invocation | Tool implementation owner | Remove from active wiring before G3 release once all callers use trusted dispatch; keep bounded test doubles |
| In-memory work implementation | Runtime owner | Remove production entry point after G5 restart/recovery passes; test-only core remains useful |
| Temporary preview work UI | Product owner | Remove after G6 shared Ask/Goal path passes and no active callers remain |
| Generated-tool candidates and environments | Tool implementation owner | After G4T, retain compact failed/successful qualification artifacts; remove unaccepted runnable registrations and unneeded environments |
| Superseded generated-tool version | Tool and ability owners | Block new dispatch on withdrawal; inspect catalog, ability versions, active work/mandates and CI consumers; migrate or pause affected work before removing runnable assets; retain historical bytes/receipts |
| Demonstration capture and candidate procedures | Learning/integration owners | Stop capture at its authorized boundary; retain/redact source under agreed custody policy; retire rejected/current candidate projections while preserving corrections and supported source history |
| Ended mandate triggers and subscriptions | Runtime owner | No new dispatch, in-flight action reconciliation complete and restart proves no wakeup can reactivate it; remove owned subscriptions/cursors only when no shared consumer remains |
| Replaced manual assembly step or duplicate CI/poll check | Alpen operational sponsor with runtime/tool owners | G10b actual adoption and measured quality gate, known fallback and dispatch-time freshness preserved; remove duplicate action producers and update procedure/runbook |
| Temporary generated review view | Product/tool owner | Keep only if used and needed; after native/table replacement, remove its route/deployment and credentials while preserving referenced output/receipts |
| Old current-message action issuance where replaced | Ask owner | All current producers emit the new typed work/native command contract; historical saved decoding stays |
| Recommendation-only actions | Goal owner | Deliberately retained for advisory/unavailable execution; replace only an explicitly executable acceptance path |
| Capture connectors and checkpoints | Integration owner | Deliberately retained as input acquisition; no retirement merely because operational adapters exist |
| Immutable old receipts/definitions/migrations | Core owner | Preserved as historical evidence; no cleanup that rewrites their meaning |
| Controlled external artifacts and owned DB copies | Qualification owner | Preserve compact lessons/receipts, confirm no current consumer, then perform only authorized cleanup and catalog/readback checks |

Do not introduce a migration flag or dual writer without an owner and a specific removal gate.
Permanent connection/permission configuration is not a temporary compatibility flag. Any actual
postponed cleanup belongs in docs/learnings/todo.md immediately; planned future records do not
justify inventing cleanup debt now.

Before each stage closes, search active producers and consumers across persistence, composition,
provider schemas, scripts, classifiers, evaluation adapters, tests, docs and public snapshots.
Resolve every obsolete current use of a replaced contract.

## 21 Requirement and proof matrix

| Requirement | Affected paths | Smallest meaningful proof | Claim limit |
| --- | --- | --- | --- |
| Tool breadth | Catalog, adapters, connections | Required-operation matrix plus scoped positive/error cases | Code coverage is not live account access |
| Correct authority | Host, grants, adapter dispatch, destination checks | Permitted action, forbidden target, changed grant and successful scope correction | Tests do not establish organizational approval |
| Successful tool correction | Adapter schema, feedback, next invocation | Invalid request, actionable error, corrected request and confirmed result | Rejection alone is insufficient |
| Built-tool usefulness and control | Repository/computation jobs, artifact qualification, catalog/dispatch | Missing operation, generated candidate failure, correction, independent held-out check, exact-version invocation and revocation | Controlled code mechanics differ from live generation; checker success is not security acceptance |
| External recovery | Action store, provider confirmation/readback | Response loss and restart without duplicate effect or false completion | No general exactly-once claim |
| Work continuation | Runner, store, worker, waits | Real boundaries with restart, stale input, duplicate wakeup and cancellation | Scripted provider proof is mechanical |
| Unified interaction | Ask, Next, native work API and UI | Request to work result/source, correction and resume; saved-answer control | Only changed frontend contracts are tested |
| Ability discovery | Learning, mixed sources, candidate definition | Unprompted discovery and source-reviewed scope/unknowns | Supplied-topic reconstruction is separate |
| Demonstration learning | Scoped capture/import, attributed intake, Learning and shared correction UI | Real performance, rationale ambiguity, human correction and adaptation to an unseen case | One demonstration is neither company policy nor multiple empirical cases |
| Ability maintenance | Publication, versioning, retrieval, activation | Revision/no-change/retirement, authorization and historical run reuse | Persistence does not prove usefulness |
| Alpen execution | Actual connected tools, sponsor/reviewer, outcomes | Real authorized handoff and explicit correction through response | Controlled fault proof is separate from adoption |
| Maintained outcome | E2 work/mandate, dependency observations, runner, checker and status receipt | Real changed revision to targeted repair; unrelated-event control; lost/duplicate wakeups, restart, expiry/revocation | A fresh packet is not current auditor acceptance or release approval |
| Procedure improvement | Learning revision and independent later cases | G10a frozen before/after criteria, held-out reuse and intervention accounting | No unsupported causal or company-wide claim |
| Preventive improvement and cleanup | Qualified checker, repository/CI change, sponsor adoption, outcome evidence | G10b adopted change, later observed quality/work/cost, regression response and no duplicate follow-up producer | Proposed patch or opened PR is not adoption or demonstrated savings |

Run only checks affected by the stage's changed code, contracts or data flow. Do not rerun
unrelated suites or make unrelated test infrastructure a blocker. Broaden a check only for an
identified changed boundary or observed regression.

## 22 Operational and authorization boundaries

Set model, tool, wall-time and computation allowances before each live screen. Account for
mandatory provider stages, correction attempts, waits/polls and maintenance from the actual
selected schedule. Never reuse an old fork's budget or an exhausted ledger.

Separate four receipts: provider-free mechanics, connected tool operation, live-model semantic
quality and real business adoption/outcome. A pass in one cannot be relabeled as another.

Use current working data by default. If a proof requires an isolated full company copy, record
source, target and why. Keep all original run evidence and pauses. After compact receipt retention,
retire an owned completed copy only after exact-OID/current-client/consumer checks, without FORCE,
then verify absence and free space. Apply the repository's continuation pruning rule where relevant.
No new full backup is needed solely to delete a copy.

Known decisions to resolve at their point of use:

- P0 selects the real email/calendar/document providers and access scope.
- T2 selects maintained MCP versus direct adapters from actual functionality and dependencies.
- T3 identifies the human issuer and external destinations for each grant.
- T4 chooses the missing-tool specification, sandbox/dependency boundary and independent fixtures;
  an existing activation grant may cover the concrete version without a new per-version prompt.
- A1 establishes whether sufficient independent cases exist; missing evidence is an acquisition
  requirement, not a reason to fabricate a learned mechanism.
- A1 also establishes the real demonstrator, capture scope, retention and material unresolved
  rationale; recorded human performance does not expand external action permissions.
- A3 names the actual reviewer/sponsor, eligible cases and authority for the handoff.
- O1 fixes the actual maintained condition, population/release, freshness, total budget and end
  boundary before activation; a plan for recurring work is not an activated monitor.
- A4 freezes comparison criteria and identifies adoption/rollback authority before testing a
  process change; learning cannot silently make a check blocking or redefine success.

## 23 Closeout and records

The initial planning delivery created the plan, sequencing decision, implementation hold and
predecessor pointer. This October 23 revision integrates tool building, demonstration learning,
ongoing maintenance and measured preventive improvement into the same stages, contracts, Alpen
example and cleanup gates. It updates current position, journey, the scope decision and hold.
No production component is added, changed or removed. No new empirical learning is claimed.

For each future implementation stage, report: requirement, affected paths, executed proof and
remaining gaps; then list what was added, modified, retired and deliberately preserved. Include
active compatibility owners/removal gates and any current owned-copy consumer.

Update current position and append a dated journey entry. Add a decision only for a resolved
material choice, a learning only for an evidenced reusable lesson, and a TODO only for explicitly
held/resumed/completed work or actual deferred cleanup.

## 24 References

- [Operating Program plan](fyralis-operating-program-library-end-to-end-20261015.md)
- [Operating process analysis and Alpen sources](../reports/operating-process-models-system-design-20261015.md)
- [Localized capability State](fyralis-v1-localized-capability-state.md)
- [Unified Ask conversation](unified-ask-conversation-20261022.md)
- [Active-system audit and proof limits](../reports/fyralis-active-system-audit-20261022.md)
- [Current implementation records](../learnings/current.md)
- [MCP tool discovery and invocation](https://modelcontextprotocol.io/specification/2025-06-18/server/tools)
- [Jira issue operations](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issues/)

External protocol references inform adapter design; recheck the selected provider contract at
implementation time. They do not establish that an Alpen account grants those operations.

