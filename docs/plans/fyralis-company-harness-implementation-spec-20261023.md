# Company harness implementation specification

2026-10-23. Implementation authorized by the human in this chat, on
`codex/company-harness-20261023`. Baseline `b28a5203` captures the consolidated working source,
tests, migrations, scripts, web and Markdown records. Original untracked proof/data artifacts
remain in place. The previous implementation hold is superseded for this work; it does not
resume historical campaigns or grant company-account effects or new model spending.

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
| C2 | Initial native original read, Jira issue/comment and Slack history/post adapters; real controlled HTTP verification | Other required operations/families and actual provider/account inventory; do not call four operations broad coverage |
| C3 | PostgreSQL intent/CAS/events/acknowledgment/reconciliation; controlled concurrency and positive restart recovery; baseline upgrade/rollback/replay | Connected provider failure semantics, server-owned grants and native operator command surface |
| R1–V1 | Ordered contracts, dependencies and golden cases specified at their current level | Implementation and later semantic/business gates remain open; no fabricated generation/demonstration/adoption proof |

The work remains active implementation. The connected provider/destination question is pending;
absence of an answer supplies neither account choice nor company-action permission. Later gated
packets must not be reported complete merely because the early contracts and journal work.
