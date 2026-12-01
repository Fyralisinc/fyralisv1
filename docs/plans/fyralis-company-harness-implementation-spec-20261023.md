# Company harness implementation specification

## Next local expansion planned on 2026-10-24

The [modular company harness plan](company-harness-modular-expansion-20261024.md) specifies the
next expansion on the existing engine. Its contracts, packets, cleanup and actual-app gates are
proposed, not implemented. The human's latest instruction is "Don't implement yet" for that
expansion; earlier authorizations below remain historical and do not override this scoped hold.
Existing completed proof and unrelated active work retain their recorded boundaries.

2026-10-23. Implementation authorized by the human in this chat, on
`codex/company-harness-20261023`. Baseline `b28a5203` captures the consolidated working source,
tests, migrations, scripts, web and Markdown records. Original untracked proof/data artifacts
remain in place. The previous implementation hold is superseded for this work; it does not
resume historical campaigns or grant company-account effects or new model spending.

Subsequent authorization: “go for all of it” and “use anything necessary. you have all the live
call allowance” authorize this implementation and fresh live qualification. New work receives its
own finite request/physical-call receipts. Historical closed ledgers and human-paused campaigns
remain untouched. Connected accounts and current company recipients must still actually exist.

## Requirement and integration inventory

A requested outcome must reach permitted tools, recover correctly, and yield independently
confirmed observations. Tools, work, learned abilities and maintained mandates have distinct
identities. One tool dispatcher owns effects; native semantic writers remain authoritative.

| Boundary | Existing producer/consumer | Implementation responsibility |
| --- | --- | --- |
| Principal and source visibility | foundation.PrincipalContext, AccessLabel, can_read | Reuse without weakening tenant/compartment checks |
| Native Ask interpretation | providers/message_wire.py → product/conversation.py → native services | Add work proposal only after runtime core qualifies; retain current report/answer behavior |
| Runtime composition | app/compose.py:RuntimeApplication and compose_runtime | Explicit optional service injection after core; no implicit account connections |
| Capture | connectors/api.py, connectors/runtime, ingestion/observation.py | Preserve read-only capture; operational adapters use separate issued connections |
| Evidence | EvidenceLedger and normalized observation intake | Source-appropriate observations; tool traces cannot impersonate human reports |
| Goal outcomes | app/goal_outcome_observations.py:submit_observation | Remains Goal/expectation-scoped; ordinary work results stay operational until their actual source is ingested |
| Budgets | providers/model_budget.py, conversation_usage.py, preview AskCalls | Preserve existing ledgers; select explicit work reservation owner before concurrent paid dispatch |
| Authority | semantic_loop/authority.py:AuthorityBinding | Preserve Goal scope; external tool grants are separate, exact operation/resource bindings |
| Learning capabilities/library | Latest capability and Operating Program branches | Inventory and integrate before adding overlapping ability stores |
| Product availability | product/availability.py and GoalHostPolicy | Intersection of installed service, live connection and current grant; catalog is not permission |

## Work packages and gates

### 2026-10-23 continuation: explicit planning and complete interaction

The human now requests a small plan before execution, implementation of the remaining gaps on
the current branch, and complete Alpen workflow qualification. This supersedes no historical
pause or ledger. Work proceeds in these concrete tasks:

1. **Planning:** add a bounded versioned plan to the existing WorkFrame and a typed `plan`
   decision to the existing model lane. A new work item must persist a valid initial plan before
   invoking tools. Revisions retain history and reason, refer only to original completion keys,
   and cannot modify outcome, tools, grants, deadline or allowances. Planning contacts consume
   the same durable model allowance. Replan after steering and material source invalidation.
   Legacy saved receipts remain readable; unplanned active work must plan before another effect.
2. **Grounded admission:** reuse canonical identities and company context to select exact people,
   case, revisions and destinations. Replace bespoke exact-case template dependence with trusted
   bounded request construction; ambiguity stays explicit. Trusted code owns completion checks,
   scopes and limits, and recovery returns the original accepted request.
3. **External interaction:** bind exact actor/conversation/originating action to an expiring wait;
   durably deduplicate provider events, validate source custody, wake only the matching live wait,
   and handle wrong-revision artifacts through correction. No source/event text grants authority.
4. **Tools and verification:** add the actual missing pilot operations, including permitted Slack
   person-to-DM interaction and source-backed review checks. Inventory remaining families rather
   than treating MCP/catalog availability as connected implementation. Preserve the common
   dispatcher, action journal, qualified-code boundary and source information-flow controls.
5. **Complete Alpen proof:** instruction/admission -> persisted plan -> finding/fix/test discovery
   -> request -> outdated response -> corrected report -> packet/readback -> reviewer handoff and
   response -> changed revision -> targeted replan/repair -> stop. Prove restart, duplicate/late
   events, revoke/cancel, source race, uncertainty and finite budget at affected boundaries.
   Controlled transport/model proof and authentic Alpen participation remain separate gates.

Add/change inventory: execution contracts/runner/provider prompt, existing work/store/control and
Ask wiring, native operational adapters, forward migrations only for necessary durable records,
scoped tests and compact proof/runbook records. Preserve canonical knowledge/capability writers,
historical migrations/receipts, current company data, other dirty changes and original budgets.
Retire direct unplanned dispatch and any replaced ordinary request producer once its replacement
gate passes; retain exact host recipes as optional admission policies, not a second executor.
No new frontend, account, scheduler or general Python/shell activation is implied by these tasks.
Each task freezes its actual contracts before coding and records implementation versus proof gaps.

Continuation checkpoint: all five tasks now have implemented production boundaries and passing
controlled gates, including the complete R3→R4 request/correction/reviewer/maintenance lifecycle.
The [planning checkpoint report](../reports/company-harness-planning-20261023.md) records exact
paths, lifecycle cleanup and narrow proof claims. Original source-output custody/currentness and
transitive capability validation are included. Actual company API participation is held by the
human's later “keep working without the api for now”; live model quality, sustained operation,
remaining tool families and adoption are separate requirements and remain open.

2026-10-24 qualification: Requests now joins the same engine and canonical capability model.
After three preserved failed probes and minimal wait/progress corrections, fresh controlled run04
completes both R3 and R4 acceptance with 53/64 model contacts and no operator correction. Native
correction, full scripted workflow, integration and scoped contract/type gates pass. All four
owned pilot databases are retired. This closes the finite controlled workflow gate, not real
company handoff, elapsed maintenance or broad reliability; see the report's exact boundaries.

An implementing agent must read the packet, inspect its current named boundaries, and record its
exact changed files/proof. Shared interfaces change in one packet before dependent consumers.
Each packet names no-change categories so architecture preparation cannot create dormant runtime.

| Packet | Depends on | Files/boundaries | Acceptance and cleanup |
| --- | --- | --- | --- |
| I0 Integration | baseline | selected branch histories, docs/reports/company-harness-integration-20261023.md | Preserve latest source; resolve semantic conflicts explicitly; run only merged boundary checks |
| C1 Tool contracts/core | I0 selected source | src/fyralis/tools, tests/tools, architecture/dependencies.json | Real typed discovery/invocation, authorized resource closure, invalid→corrected success, current-grant revocation; no DB/UI/worker/config changes |
| C2 Operational adapters | C1 | tools adapters + existing connector/native service public APIs | Operation matrix with real transport requests, bounded responses, positive/error/reconciliation cases; preserve capture clients |
| C3 Action durability | C1 core proof | tool action store and forward migration | Persist intent before remote effect; compare-and-set transitions; crash/reconcile, duplicate/cancel/revoke cases; retire direct production dispatch |
| R1 Bounded runner | C2 dependencies + C3 | execution/contracts.py and runner.py | Multi-tool request and correction with scripted model; exact tool results and stop criteria, no durable work store yet |
| B1 Tool building | R1 | same repository/computation tools, versioned tool artifact | Candidate failure→correction→independent checks→trusted activation→invoke→withdraw; pure checker first |
| R2 Durable work | R1 proof | execution store/worker and forward migration | Restart/wait/cancel/steer/revocation/lease tests across actual store; remove in-memory production entry |
| P1 Product | R2 | native work application/HTTP, message wire, conversation, availability and shared UI | Request→work→confirmed result/source; ordinary answer/report controls; no duplicate executor |
| L1 Demonstrations | P1 + native intake | source shape/capture/import, existing Learning/correction | Attributed trace/rationale, human correction and unseen case; capture ends at boundary |
| L2 Abilities | L1 + existing library integration | canonical definition lineage, exact tool/version bindings | Version/no-change/retire/current/history; no duplicated truth/definition store |
| A1 Alpen pilot | L2 + exact connected tool gates | actual sponsor/finding/reviewer inputs | Real handoff, correction and response; scripts do not establish adoption |
| O1 Maintained outcome | A1 + R2 | existing work mode, dependency cursors and scoped wakeups | Changed revision→targeted repair; unrelated/lost/duplicate event controls; expiry stops dispatch |
| V1 Improvement | O1 + independent cases | existing checker + proposed repository/CI patch | Held-out improvement and actual adopted effect; remove replaced manual/duplicate steps only after proof |

Later packets must freeze their exact schema/transition/migration details before coding that
boundary, based on the prior core proof. Missing company actors, accounts, demonstrations or
adoption leave their connected/semantic gates open; they do not block independent code work.

## C1 exact contract rules

Public wire values extend foundation.Contract (strict, immutable, unknown fields rejected).
Trusted composition registers tool implementations; model input never supplies credentials,
principal, grant, executable code, transport origin or effect classification.

- Tool identity is `(tool_id, version)`. Registration cannot overwrite accepted behavior.
- Invocation contains a caller-chosen stable command ID, exact tool identity and a JSON object.
  Decode a bounded JSON object, reject duplicate keys and non-finite numbers, and validate the
  tool's registered Pydantic input type. Canonical JSON defines argument identity.
- A binding supplies its input/output types, effect class, connection ID, execution callback,
  resource-resolution callback and verification behavior. Types generate discoverable schemas.
- Resource references include provider/connection, immutable native ID, revision if known,
  source label and role (input/target/destination). Resolve through trusted code before dispatch;
  resource scope cannot be accepted solely from an unverified model assertion.
- The trusted connection resolver returns current tenant/actor/generation/status, never secrets.
  A connection generation change invalidates an earlier prepared operation.
- A current grant binds tenant/principal, exact tool versions, connection generation, resources,
  destination labels, expiry/revocation and permitted effects. Missing scope denies dispatch.
- All input resources must be readable; their compartment union must fit the output destination's
  audience. A routine scoped grant suffices; no artificial per-call human confirmation is added.
- Recheck connection/grant immediately before dispatch. Expired, revoked, disconnected or changed
  identities return typed feedback, not generic retries. Completion requires registered output
  validation and an operation-specific confirmation.
- Expected errors carry a safe code, message and correction fields, excluding credentials, raw
  provider bodies and sensitive values. Rejection consumes no effect dispatch. An error after a
  possibly sent write is uncertain until reconciled, regardless of its exception class.

C1 only proves injected adapters. It cannot be advertised as connected tool breadth or enabled
on the current production host. No C1 migration, default-policy change, worker or UI is needed.

## C3 state machine and transaction requirements

| State/event | Guard | New state/effect |
| --- | --- | --- |
| absent/prepare | Same principal/command has no conflicting body | prepared; immutable canonical intent persisted |
| prepared/dispatch | Current authorization and input revisions; atomic local ownership | submitted persisted before remote call |
| prepared/cancel | No dispatch ownership acquired | cancelled_before_dispatch; no remote call |
| submitted/confirmation | Stable external operation identity and matching readback | confirmed, append confirmation |
| submitted/known rejection | Adapter proves no effect occurred | failed, preserve safe correction |
| submitted/lost response or host | No conclusive provider receipt | uncertain, prohibit blind retry |
| uncertain/reconcile | Matching provider evidence | confirmed or known failed; otherwise remain uncertain |
| submitted/cancel | Effect may exist | Preserve action; stop future work and reconcile |
| any/replay | Same immutable intent and principal | Return current receipt; never repeat a confirmed effect |
| any/changed payload | Existing command has different canonical intent | conflict; correction uses a new linked command |

A local lease cannot cancel a remote effect. Reauthorization after revocation permits only the
reads still authorized to resolve uncertainty; inability to read leaves it unresolved. Automatic
retries require the adapter's declared idempotency guarantee, not matching message text. Durable
intents, ownership claims and result appends use short transactions; remote calls hold no DB lock.
Each implemented write adapter must specify its exact reconciliation key, pagination/completeness
requirements and ambiguous-result behavior before real use. No provider-agnostic exactly-once claim.

## R2 lifecycle specification gate

Before R2 storage: define an exhaustive event table for queued/running/waiting/needs_attention/
completed/failed/cancelled; optimistic work version, worker fencing token, wait identity, command
replay and action association. A steer invalidates incompatible prepared actions but cannot erase
confirmed ones. Cancel and dispatch race on durable ownership, not browser presence. Unknown
external effects prevent a fully settled result. Expiry/budget exhaustion stops new dispatch.

Use one work budget owner with atomic reservation before contact and append-preserving settlement.
A restart preserves unsettled reservations and spent calls. State the meaning of zero for each
limit explicitly: existing FairnessBudget uses zero as unbounded for selected token/cost fields;
a new tool-call limit must not accidentally inherit that meaning. Reuse existing arithmetic and
physical-call accounting only where its semantics match. Prove concurrent reservation and lost
settlement; do not transfer or reset an Ask ledger.

## Generated code, demonstration and maintenance invariants

2026-10-23 executable-code core gate: add `tools/wasm.py` and Wasmtime49 as a constrained
integer-only generated computation runner. Candidate WAT is bounded, validated and compiled;
no native precompiled artifact is deserialized. Reject every import (including WASI), restrict
the exported signature, provide no host callbacks and allow no guest memories/tables. Each call
gets fresh state and finite instruction fuel, including module start. Independent host fixtures
must qualify the exact artifact before common-registry activation. Prove infinite-loop/start,
memory/import/signature and artifact-tampering rejection alongside successful corrected code.
No schemas/migrations/config/background jobs change for this core. Retire temporary registrations
after qualification; preserve source/digests/failure receipts. This adds constrained executable
tools; it does not supersede provider adapters or qualify generated Python/shell/host access.

Generated code first receives no network/secrets and only a controlled artifact workspace. Name
and test the actual isolation mechanism before executing untrusted generated code; Python AST
filters and ordinary subprocess execution do not establish isolation. A registered trusted pure
checker is permissible before model-generated code execution qualifies. These are separate gates.
A wrapper's effective authority includes every child tool operation; code cannot self-activate.

Demonstration records retain capture scope, demonstrator, raw custody, observed actions, exact
artifact versions, attributed rationale, omissions and correction lineage. Reuse normalized intake
but add the proper source shape; do not call Goal-only outcome reporting for non-Goal traces.
Observed practice, personal preference, workaround, inferred explanation and authorized policy
remain distinct. A demonstration is one case, even with many screenshots or repeated reports.

A maintained mandate is a work mode with explicit release/finding population, desired condition,
freshness, dependency versions, permitted repair, budgets, end/review date and escalation.
Ready/needs_work/unknown are derived condition states, not terminal work states. New revision R3
invalidates R2 evidence and any R2-specific acceptance. An unrelated comment must not trigger
wholesale regeneration. Incomplete observation coverage is unknown. Ended subscriptions cannot
restart work; disable owned subscriptions only after in-flight reconciliation and shared-consumer checks.

## Golden Alpen qualification scenarios

These are synthetic mechanics fixtures until actual eligible cases are acquired. R1/R2/R3 are
placeholders, not actual commits or current Jira states.

| Scenario | Required result |
| --- | --- |
| Finding F, fix R2, test R1 | mismatch with exact references; no review dispatch |
| Correct with test R2 | consistency established; test sufficiency/auditor acceptance still unresolved |
| Missing executed revision | unknown with specific acquisition request |
| Security/engineering epics reference same findings | Preserve many-to-many identities; do not double count cases |
| Restricted finding, wider message destination | Deny transfer; permit corrected in-scope destination |
| Same command after lost response | Reconcile under same identity; no duplicate comment |
| Invalid input then corrected new command | Actionable feedback followed by confirmed success |
| Grant revoked or connection rotated after preparation | No new dispatch; original preparation/history preserved |
| R2 reviewed, fix advances R3 | R2 response historical; repair/review R3 before current acceptance |
| Demonstrator corrects a one-off omission | Revise applicability; do not make omission universal policy |
| Mandate expires while waiting | Stop new effects; reconcile existing actions; unresolved condition explicit |
| Upstream checker PR opened | Proposed improvement only; adoption/value gate remains open |

## Lifecycle inventory

Add: tool contracts/dispatcher/adapters, then exact qualified action/work functionality and affected
checks. Modify: explicit composition, native work interaction and relevant schemas only at their
packet. Supersede: prototype direct dispatch and old issuance only when a tested replacement exists.
Retire/delete: temporary code registrations/environments, ended owned subscriptions and duplicate
work producers after their named gates. Preserve: capture checkpoints, current knowledge writers,
Goal-only authority semantics, semantic receipts, historical migrations, failed proof and old pauses.
No compatibility flag or dual writer is introduced by C1. Every later temporary path needs owner,
removal evidence and a cleanup TODO if actually postponed. Forward migration identifiers are
allocated only after inspecting the merged manifest at their storage gate.

## Current packet status

| Packet | Current evidence | Remaining boundary |
| --- | --- | --- |
| I0 | Current source snapshot plus main/capability integration; capability and unified Ask native checks pass | Full system and production qualification remain separate |
| C1 | Typed dispatcher, native original read, authorization/correction and exposure-label controls implemented | No current host activation; full planned operation inventory remains open |
| C2 | Native original read, twelve Jira and six Slack operations, four workspace/repository operations, qualified checker and approved MCP bridge; controlled HTTP and actual MCP SDK transport | Remaining operation matrix and real provider accounts; bridge support does not qualify every provider family |
| C3 | PostgreSQL intent/CAS/events/acknowledgment/reconciliation; server-owned grants/connections, native operator reconciliation; controlled restart/upgrade/replay | Real provider failure/credential behavior and current account installation |
| R1/R2 | One bounded runner and durable store/worker, charged reservations, wait/reply/steer/cancel, fenced dispatch, exact completion and saved-input authorization | Host activation and sustained operational load; no automatic worker starts |
| B1 | Declarative checker and real generated WAT, independent qualification, immutable activation/invocation/withdrawal; no-import/fuel/memory/start and positive live code gates | General Python/shell and provider wrappers remain open; local Python sandbox probe aborted |
| P1 | Authenticated work APIs, host-issued exact Ask templates/current-instruction recovery, per-work resource closure, native Ask-to-result receipt, Goal Next pinned launch, shared work receipt/model lane and explicit native-store factory | Matched activated host/live Ask/user journey; full normal frontend test gate remains unverified |
| L1/L2 | Native attributed demonstration import/correction; fresh controlled assimilation/Learning publication and ordinary settlement → exact step/tool binding → correct unseen F-77 packet; one canonical definition/executor | Authentic Alpen walkthrough/correction, wider transfer and general reliability |
| A1 | Live model executes a controlled Alpen-shaped artifact case and generates an independently inspected packet | Current real finding/reviewer/provider handoff and actual response remain open |
| O1 | Exact population/cursors/freshness, targeted invalidation, bounded repair, expiry and native Evidence observer/worker hook; source labels/currentness and retained history authorization; source advance during reasoning → blocked effect → corrected success; earlier live R3→R4 repair | Real provider capture completeness/freshness and event integration, repeated stable/change/outage operation under an activated finite mandate |
| V1 | Matched held-out measurement core distinguishes proposal, adoption and observed results | Real adopted process/CI improvement, verified measurement provenance and business effect |

The work remains active implementation. The human authorized fresh live calls and necessary
resources; the current connected inventory does not provide verified Alpen Jira/Slack credentials.
See the [runtime proof record](../reports/company-harness-runtime-20261023.md). Later connected,
semantic and business gates must not be reported complete from component or controlled proof.
The [connected-loop checkpoint](../reports/company-harness-connected-loop-20261023.md) records
the continuation's exact changed paths, failed attempts, controlled live transfer and remaining
implementation/account/adoption scope. No new schema, dependency, UI or scheduler in that packet.

## R2 exact implementation contract — 2026-10-23 continuation

The R1 component gate now passes a native dispatcher correction, human wait, fixed completion
check and zero-allowance stop. B1's first executable core is a generated declarative equality
checker, independently qualified across consistent/mismatch/unknown cases. No arbitrary generated
Python runs: the local sandbox probe aborted; no sandbox fallback is authorized by that failure.

R2 adds one operational `tool_execution.work` row and append-only version events. The immutable
request includes requester-scoped command, outcome, checks, allowed tool versions, pinned Goal/
capability references, absolute deadline and finite model/tool limits. Zero permits zero calls.
The host authorizer caps and admits requests; browser/model input cannot install grants or limits.
No existing Ask/campaign usage ledger changes. The frame's charged call counts and pending phase
are committed before contact. A lost model reservation is attention, never an automatic retry;
explicit resume retains the charge. Tool recovery reuses the exact pending command/action journal.

| Event | Guard | Result |
| --- | --- | --- |
| submit/replay | same requester/command and byte-canonical request | one queued work; conflicting body rejected |
| claim | queued/running with expired/no lease; current visibility | running, new monotonic fence, bounded lease |
| reserve model/tool | current fence/version/lease, allowance and deadline | charged durable reservation before contact |
| model crash | abandoned model reservation | needs_attention; original charge retained |
| tool crash | pending tool reservation | same command replay/read reconciliation, never new write identity |
| wait | exact wait identity, expiry inside work deadline | waiting; release lease |
| reply/wakeup | exact current wait key/version and requester; duplicate command replay | queued, preserve attributed response |
| steer | expected version, nonterminal; pending action absent | append steering, queue; preserve original request/effects |
| resume | attention, current admission, limits unchanged | queued; retain uncertain tool for reconciliation |
| cancel | expected version, nonterminal | cancelled; fence worker; retain all pending/confirmed effects |
| deadline/wait expiry | native read/claim observes expiry | needs_attention; no dispatch |
| finish | all original deterministic checks match confirmed command outputs | completed operational work, not business benefit |

Locks cover only row transitions. No transaction spans model/tool calls. The dispatch guard checks
current fence/cancellation/deadline again at the shared tool boundary. Cancellation fences future
steps; an already sent remote effect remains in the action journal and requires reconciliation.
Post-cancel reconciliation is an explicit read-only operator operation, never a resumed work loop.
New schema/migration affects only operational work; preserve historical migrations, semantic
writers, existing source capture, frozen ledgers, human pauses and concurrent founder-journey edits.
No compatibility flag, alternate executor, default worker, scheduler or connected account is added.

### Goal Next execution contract

An optional execution reference pins a canonical capability version and execution-binding version.
Only host-issued available bindings enter the Next context; native and wire admission reject any
other reference. Existing recommendations serialize without that new optional field and stay
recommendation-only. A new explicit launch command pins the exact Next proposal digest, Goal
version and work outcome, then submits to the same work service through the capability binding.
The work stores the Next run ID and native Goal/capability context, reauthorized on reads and at
dispatch. Work creation is the durable launch receipt; no old recommendation is backfilled and
no remote effect runs in the Next acceptance transaction. Existing acceptance/expectation behavior
remains native and distinct from confirmed work effects and later Goal-outcome assessment.
