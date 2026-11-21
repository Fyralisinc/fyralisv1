# Goal Next execution contract and recovery — 2026-11-15

Implementation is complete with controlled native proof. See the
[implementation closeout](../reports/goal-next-execution-contract-20261115.md).
The original pre-implementation audit and approved plan below are retained as history.

**Audit and implementation plan only. No runtime/code changes, application tests, model requests,
database mutations or frontend work were performed.** All earlier allowances remain closed.
Source and receipt inspection supports the findings below; source-reachable failures still need
the proposed native reproductions. The existing 261-check proof is current but does not cover
these missing transition histories. [Audit scope](../../artifacts/goal-next-execution-audit-20261115/scope.json).

## Required end state

For the current Goal, authority and remaining allowance, the system must either:

1. execute a supported next commitment, observe its result and reassess the original Goal;
2. wait on an explicitly identified person, event, dependency or new evidence, with a working resume path;
3. return bounded, actionable correction feedback for a settled planning error; or
4. hold safely for denied authority, unknown effects/usage, exhausted capacity or repeated errors.

Only a current native business assessment of achieved may close the original Goal. Work completion,
approval, a child closing or the absence of a Next is insufficient. Causal attribution remains separate.

The executable offer must match the consumer. A grounded `ready` recommendation is currently broader
than a runnable one. New autonomous child-Goal creation is outside this minimal repair; existing
independently admitted children remain supported. Legitimate bounded operational read Actions remain
supported. Do not force every useful read into one predetermined Question route.

## Findings and source boundaries

| Finding | Evidence and qualification |
| --- | --- |
| New/unmanaged Goals pass Next admission, fail at handoff | Observed in the 22-request trial; schema permits null existing_goal_id and admission only checks non-null IDs. [Wire](../../src/fyralis/providers/goal_next_wire.py), [admission](../../src/fyralis/semantic_loop/goal_next_admission.py), coordinator lines1179–1190. |
| Handoffs are advertised without executable prerequisites | Coordinator lines568–596 always offers factual/owner_choice/action/managed_goal; oneoff absence fails at947–950; owner_choice with null request fails acceptance. Confirmed from source. |
| Saved candidates are broader than preparable, frozen-grant candidates | [options](../../src/fyralis/app/capability_execution.py) lines435–464 lacks template/grant filtering; preparation requires a template. Possible scope expansion when host authority widens under the same policy identity is source-grounded and needs native reproduction. |
| Existing-work reference does not resume Work | Action fields are validated/projected, but coordinator always creates a fresh Work identity. No existing-work resume branch consumes those fields. Confirmed from source. |
| Canonical inquiry reuse does not reuse Work | Factual reuse keeps the investigation ID but still authors and launches fresh read Work. Confirmed; preserve this distinction. |
| Next correction is accidentally pursuit-wide | `attempt` is both phase retry identity and Next correction eligibility; it increments on ordinary resume as well as correction and survives completed cycles. Observed failure and source confirmation. |
| Pause destroys scheduling/recovery state | Store control lines330–346 clears reason/message and resumes as active. Waiting owner/child handoffs can become active no-ops or stale failures; observation/no_next waits can infer again without new input; paused recovery can bypass correct/replan. Source-reachable, not executed during this audit. |
| Managed-child dependency cycles can pass | Self is excluded from candidates, but A→B and B→A are not excluded by the active/waiting child test. Source-reachable; concurrent adoption also needs a gate. |
| Outreach guidance conflicts with factual authority | Guidance calls contacting someone a Question, but factual Work permits read effects only. Native Slack posting is a write. Source-confirmed. |
| One bounded provider path omits Next guidance | AskResponsesProvider bounded Product Question uses the shared schema/decoder but not shared Next guidance. Source-confirmed; not established as the trial cause. |

Primary coordinator: [goal_pursuit.py](../../src/fyralis/app/goal_pursuit.py).
State/control: [contracts](../../src/fyralis/execution/goal_pursuit.py),
[store](../../src/fyralis/execution/goal_pursuit_store.py).
The [actual trial](../reports/goal-work-feasibility-model-trial-20261115.md) records the observed branch.

Evidence continuity was also checked: both post-Work and post-Outcome assessments retain the same
native verification original as an observation. Actual requests15 and20 contain its ID, verification
marker, observation timestamp and failed=18 value. A missing-result handoff is not established.
Do not introduce another evidence store or force an achievement verdict to address that semantic
disagreement. Preserve this packet continuity in acceptance tests; model interpretation remains a
separate qualification requirement.

## Every Next option

This table is the independent expected contract for executing pursuits. Standalone advisory Next
remains broader: humans may adopt new Goals there; adoption alone does not execute them.

| Option/state | Executing-pursuit route after repair | Missing prerequisite / recovery |
| --- | --- | --- |
| Action with saved method | Exact current binding, preparation template, permitted leaf tools/resources → native binding/preparation → Work | Exclude unusable candidates; reject forged/stale/out-of-grant refs before release/adoption, then correct within bounds |
| Action without saved method | Available oneoff proposer, verification profiles and granted operational tools → author/compile → Work | Null execution unavailable when oneoff is absent; unsupported method returns feasibility feedback to Next |
| Operational read Action | Existing supported Action route, including saved read methods | Preserve it; effects determine authority, not whether wording resembles a question |
| Action with existing_work_* | Do not advertise as a resume route; force these fields null in executing mode | Explain that this semantic State reference is not a native resumable Work ID; choose a supported fresh step, inspect progress, or wait |
| New factual Question | Authorized inquiry route plus usable read-only oneoff tools/profiles → inquiry adoption + read-only Work | Do not advertise when that route is absent; no permission expansion |
| Reused factual Question | Current issued canonical inquiry + same supported read-only route | Reuses inquiry identity only; still fresh Work. Closed/revoked/foreign reuse receives actionable correction |
| Owner-choice Question | Non-null issued authority/scope/options → governed Decision → correlated human wait | Null/unissued request cannot release ready in execution mode; request missing facts or use no_next/insufficient_context |
| Contact someone for information | Action using granted communication write tool → native exact approval when required → correlated reply wait → observation | Keep factual Questions read-only. Without communication/reply route, wait or report unavailable; never invent a connector or authority |
| New child Goal | Not offered by an executing pursuit | Native admission rejects and identifies supported alternatives; no implicit recursive executor |
| Existing unmanaged child | Not offered | Same correction, without side effects |
| Existing managed child | Issued current Goal + accessible independently admitted active/waiting pursuit + acyclic dependency → wait for its outcome | Missing/paused/cancelled/attention child excluded at selection; current eligibility rechecked before adoption |
| Managed child changes while waiting | Preserve dependency wait; expose current blocked reason; observe closure once and reassess parent | Never resume/cancel the child from the parent or infer parent success; unresolved dependency remains visible until its event, explicit recovery or deadline |
| no_next / insufficient_context | Explicit no-supported-next wait, preserving reason and wake predicate | No closure and no repeated inference on unchanged input; relevant new evidence/capability must wake/reassess |
| Inactive Goal / absent or stale Gap | No inference; obtain the current authorized assessment/admission | Preserve existing currentness and authority fences |

Factual saved-method selection is not added in this repair. Saved read methods remain available as
Actions; factual Questions retain their current oneoff route. Adding Question.execution would also
require new purpose-specific binding disclosure and origin validation; it is unnecessary for the
current fix. Canonical inquiry sharing remains Question behavior.

## All runner states and legal next transitions

Global guards take priority over any choice. Paused and terminal states never dispatch. Unknown
usage/effect is held under its original identity. Current authority and all shared bounds remain
mandatory. Local idle polling spends no models; configured external reply polling may use its
already-granted read-tool allowance at the existing finite interval.

| Status / phase | Legal continuation | Required wait/stop behavior |
| --- | --- | --- |
| active / assess or reassess | Native Gap → achieved: close; not_achieved or undetermined: select | Missing result, inaccessible original, authority or capacity fault is explicit; business truth is independent of causal credit |
| active / select | Resolve from executable offer → handoff, or explicit no-next wait | Invalid proposal gets existing bounded semantic feedback; settled exhaustion retains actionable failure; no unknown-response retry |
| active / handoff | Author/prepare/adopt exact Work, open governed Decision, or attach eligible child | Revalidate current offer and sources before effects; needs_input gets an exact reply target; unsupported gets bounded Next correction |
| active / execute | Tick the exact adopted Work → observe, or supported Work wait | No fresh Work identity for continuation; uncertain/failed action held/reconciled before replanning |
| active / observe | Publish confirmed results/approval/child outcome → reassess | Operation completion is not business success; partial confirmed effects remain observable |
| active / close | Revalidate current achieved assessment and canonically close once | Stale/revoked proof cannot close; replay cannot add effects or charges |
| waiting / work | Exact company approval, requester answer or correlated external event → same Work | Wrong actor/thread/question rejected; denial retained; no resend or inferred permission |
| waiting / owner_choice | Current authorized Decision commitment → reassess | Revoked authority holds/replans; a preference does not replace exact action approval |
| waiting / goal or reused_goal | Existing child closure → observe → reassess | Child wait/pause/failure is exposed; no parent-driven child restart or dependency cycle |
| waiting / observation | Relevant new original → observe/reassess | Unchanged input does nothing; causal uncertainty cannot overturn an already established Goal achievement |
| waiting / no_supported_next | Relevant input/availability change → reassess → select | No-input poll/reopen/pause-resume does not spend a model call |
| needs_attention / correct | Exact settled current Next/proposal/binding correction → same native origin | Same-scope automatic bound remains enforced; explicit correction preserves charges/feedback |
| needs_attention / replan | Reauthorize; settle any effect; observe known partial results before reassessment | Never cancel/recreate an uncertain effect; no refund or deadline extension |
| paused / any underlying state | Explicit authorized resume restores its prior active/waiting/attention state | Keep reason, message, failure, destination and wake digest; do not turn resume into correction |
| achieved or cancelled | Historical reads and idempotent acknowledgement only | No continuation; separate native admission required where permitted |

## Minimal ordered changes

### 0. Write the failing native contract cases first

Reuse existing worlds, profiles and shared runner. Reproduce the source-confirmed cases below with
controlled provider outputs through real native interfaces. Preserve the captured actual sequence.
Do not implement a fix for a suspected scope/cycle gap until its native control reproduces it or
identifies the existing protection. Keep semantic and mechanical claims separate.

### 1. Make the existing execution offer authoritative

Modify `GoalNextOperations`, coordinator.operation_context, GoalNext preparation,
capability candidate disclosure, preparation authority, `goal_next_wire`,
`validate_goal_next` and the bounded AskResponses prompt path.

- Add only `operations.managed_goal_ids`, bounded by the existing16 related candidates. Preserve
  related_goals as semantic context. New offers emit an exact tuple, including empty; absent/null
  denotes historical unspecified offers, not permission to execute a new Goal.
- Compute actual handoffs. Gate null Action execution on oneoff availability; gate factual on an
  authorized read-only oneoff route and satisfiable read verification profiles; gate owner_choice
  on real Decision authorities; gate managed_goal on eligible native destinations.
- Filter saved execution refs using current template availability and all leaf tools/resources
  allowed by the frozen pursuit grant. Use the same effective tool rules as oneoff discovery.
- Independently intersect current/historical Goal-step preparation authority with the frozen
  pursuit grant. Current host authority expanding must not expand an already admitted pursuit.
- Generate schema choices from this offer and apply the same pure eligibility rules in native
  admission. Enforce non-null owner Decision requests and managed existing IDs; disable misleading
  existing-work resume fields in execution mode. Keep standalone advisory behavior unchanged.
- Keep current rechecks at handoff and dispatch. Serialize managed dependency check+adoption in
  the existing transaction, using a transaction-scoped lock for competing dependency adoptions;
  reject self/ancestor cycles from existing pursuit links. No dependency table or scheduler.
- Align all provider guidance, including bounded Responses: concrete saved operational reads
  remain Actions; sending an information request is an Action with normal write approval/reply
  handling. Narrow lexical inquiry rejection for exact eligible saved Actions; do not add a
  prohibition based solely on all-read compiled tools. Preserve canonical inquiry reuse rules.
- Known eligibility/protocol exhaustion must retain typed actionable correction feedback. Budget,
  authority and unknown-outcome failures remain hard holds; do not turn them into semantic retries.

### 2. Separate correction eligibility from phase identity

Modify the pursuit model, fresh admission/restart, `_correct`, `_assess_pursuit` and automatic
correction condition. Add nullable `next_revision`: new admissions explicitly start at0; missing
historical values preserve the former attempt-based eligibility without granting extra retries.
Keep `attempt` exclusively as the durable phase/run identity; never reset it to create retry budget.

One automatic Next correction is available per accepted completed assessment. Increment it on Next
correction; reset only when a different completed assessment becomes the basis of a fresh selection.
Same-assessment replay, ordinary resume, pause, polling and reconstruction cannot reset it.
Proposal and binding revisions keep their existing draft/intervention scopes. Every physical
request still consumes the same global allowance; no retry budget, time or tool refill is added.

### 3. Make pause an overlay and restore native waits

Modify pursuit model/store control and commandless handoff recovery. Add nullable
`paused_from_status`. Pause preserves status origin, wait_reason, message, failure, destinations,
wake digest and counters. Repeated pause cannot overwrite the original status. Resume restores it
after existing authority/capacity checks: waiting stays waiting; attention still needs correct/replan.

Read adopted non-Work handoff intent before trying to reconstruct fresh selection. Restore/reconcile
its exact native Decision/child wait instead of returning an active no-op. An event arriving while
paused is consumed once after explicit resume; pause itself never resumes a child or grants approval.
Legacy paused state may be recovered only from unambiguous native receipts/current records. An
ambiguous legacy pause remains held with an actionable reason; never guess active.

Declare the supported wait classifications at the existing native transition boundary. Revalidate
the final pursuit model before persistence, including the correlation required for a newly emitted
waiting state. An undeclared wait must fail before storage/dispatch; historical records remain
readable. This is a small totality check in the existing writer, not a replacement state-machine
framework. The independent matrix must cover that declared set and the existing status/phase enums.

### 4. Prove the complete state/history matrix, then refresh the gate once

Add focused native matrix tests in `tests/goals/test_goal_next_execution_contract.py` and
`tests/product/test_goal_next_execution_matrix.py`; extend existing pursuit/control/feasibility
cases where they already own the behavior. Extend the fixed qualifier to select the matrix.
Use the independent tables above as the expected oracle; do not generate expected outcomes by
calling the implementation's eligibility helper.

## Exact native acceptance gates — proposed, not executed in this audit

| Gate | Required positive completion and rejection boundaries |
| --- | --- |
| N1: advertised option closure | Every offered variant completes its actual handoff: saved Action, oneoff Action, operational read, factual new/reused inquiry, owner Decision, managed child, no_next and insufficient_context. No unavailable variant appears as an executable choice. |
| N2: producer parity | Full CLI wire, bounded Responses wire and native/scripted admission use identical offer constraints. Inject a new Goal, unmanaged existing Goal, null owner request, null Action without oneoff and forged saved ref; receive actionable feedback, explicitly correct and complete through native interfaces. No provider contacts. |
| N3: method/scope closure | Template-less, retired, missing-tool, out-of-grant resource and nested out-of-grant component are excluded/denied. Widen current host authority under unchanged policy identity: frozen pursuit still cannot gain tools/resources. Correct to an in-grant saved method and complete. |
| N4: exact captured history | Unsupported write → Next repair → read-only Action → mistyped-source correction → real reads → fresh undetermined Gap → injected unmanaged Goal → native feedback → supported corrected Next → approved first write still18/100 → fresh incident → approved second write0/100 → canonical closure/cold read. Same original Goal/cohort/constraints throughout. |
| N5: recovery across history | Parameterize predecessor as earlier Next correction or ordinary assessment-failure resume. After a different completed assessment, cause a second post-release feasibility/currentness error: one automatic Next correction remains available. This must be tested separately from N2, where pre-release admission already catches the bad choice. |
| N6: bounded same-context recovery | Two settled Next failures under the same assessment stop after one automatic repair. Same-assessment replay, pause/resume and full reconstruction do not restore it. Explicit current native correction can finish without refunds, altered receipts or changed Work identities. |
| N7: every paused wait | Parameterize owner_choice, reused_goal, legacy goal, work, observation and no_supported_next; pause → reconstruct → resume unresolved: correct wait restored, no model/effect duplication. Native event/new original → one continuation to normal completion. Complete destination while paused: zero paused dispatch, one consumption after resume. |
| N8: paused recovery and capacity | Pause attention requiring correct/replan; resume retains attention/feedback, then exact recovery succeeds. Exhaust model/tools/time, revoke authority or leave unknown usage/effect after an earlier correction: continuation remains blocked. No budget/counter refresh. |
| N9: dependency integrity | New/unmanaged/paused/cancelled/inaccessible child excluded. A→B then B→A, and concurrent opposing adoptions, cannot persist a cycle. Valid admitted child completes, parent observes it and reassesses; stalled child exposes its reason without parent-driven restart. |
| N10: communication and permission | Synthetic native communication Action → exact approval when required → send once → native external wait → wrong actor/thread rejected → correlated reply admitted → same Work continues → parent reassesses. Owner preference remains distinct from exact write approval. Decline/timeout stays explicit and never implies success. |
| N11: source/truth continuity | Actual observed native verification ID/body/timestamp/cohort survives post-Work and post-Outcome packets. Achieved current evidence closes regardless of open causal credit; not_achieved selects another step; undetermined obtains supported information. Work completion/no_next/child closure alone cannot close parent. |
| N12: existing Work and partial effects | Existing-work metadata never pretends to resume or silently creates duplicate work. Existing adopted Work resumes under the same ID. Extend partial-effect replan beyond reassessment through corrected selection and completion; no confirmed command is repeated and no uncertain effect is discarded. |
| N13: durable compatibility | Load saved legacy records without rewriting their serialized shape or granting new correction capacity. Reconstruct before/after correction commit, adoption, approval, event and later assessment: IDs, source custody, scope, counters and feedback remain exact; terminal replay spends/writes nothing. |
| N14: completeness tripwire | Assert matrix covers every Next status/type/Question purpose and every pursuit status/phase/wait/recovery kind. Adding a contract variant without a classified native test fails the gate. Cover each option's supported route, unavailable prerequisite, stale-after-release case and earlier-correction history; mark impossible combinations explicitly. |

Use existing synthetic external-event and reply intake, not direct Goal/Work state edits. Scripted
provider responses must react to actual native feedback and issued identifiers. Assertions about
internal context alone or rejection alone do not pass N1–N13. Every applicable correction needs
its positive native continuation. Repeated invalid model choices may safely stop; tests do not
establish that a real model will always make productive business decisions.

## Lifecycle, cleanup and stop rule

- Added: three small typed fields above and maintained matrix assertions. Modified: existing
  option producer/wire/admission, preparation scope, coordinator and state-control paths. No new
  planner, recursive child executor, Question.execution feature, scheduler, SQL table or migration.
- Preserve historical receipts, failed bundles, closed ledgers, held DBs, canonical inquiry identity,
  native approval routes, standalone adoption and current saved/oneoff/read Action behavior.
- Retire hardcoded unconditional offers, deferred-only executable checks, pursuit-wide correction
  eligibility for new admissions, destructive pause/resume and implied existing-work resume.
- Public contract snapshots must cover the additive fields. No frontend flow change/browser gate is
  planned; current product state projection remains separate from these execution internals.
- Compatibility owner: GoalPursuit coordinator/store. Legacy missing next_revision retains former
  policy; historical readers remain supported. Remove the legacy execution fallback only when no
  resumable legacy admission remains on the deployment or it is retained under its pinned archived
  runtime. Do not migrate a held/paused record or reopen its allowance to reach this cleanup gate.
- Native fixture DBs are retired with fresh OID/client/absence checks; preserve compact failure and
  model/tool receipts. No current held model checkpoint is resumed, cloned or deleted by this plan.
- Run focused failing gates first, then their positive corrections. Freeze the final source and run
  the affected source-bound core gate once. Verify source/contract/matrix coverage and preservation.
  Stop when those gates pass; do not broaden into frontend or unrelated suites.
- Any later actual-model trial requires a separate exact approval. It tests semantic route choice
  and eventual business progress; passing native mechanics is not that approval or qualification.

Implementation must update current/journey and meaningful decisions/learnings/TODO records, with
explicit added/retired/legacy-preserved behavior. This planning-only audit does not alter those
runtime-position records or claim any proposed gate has passed.

## Implementation closeout — 2026-11-15 — native acceptance complete

The approved repair adds managed_goal_ids, next_revision and paused_from_status within the existing
offer, provider/admission, preparation, pursuit/control and dependency transaction paths. Public
snapshots carry them without a SQL migration. Final original-four-worker core-v4 passes 322 cases
with zero failures/errors/skips and current proof-consumer acceptance. Selected N1–N14 coverage,
captured 18→18→0/two approvals/cold replay, native paused-event continuations, scope/currentness,
source continuity, partial effects and committed-effect recovery pass.

Failed v1/v2 fixture-authority controls and the rejected eight-worker v3 timeout remain evidence;
original four-worker configuration is restored. All owned fixture DBs are retired. Final preservation
confirms 41 original name/OIDs, 3,661 byte-exact prior files, 105 charges, all closed allowances and
zero held-trial clients. No model requests were authorized/spent or company/frontend work performed.
Original audit/proposed wording above remains history. Legacy compatibility retains its recorded
owner/removal gate; autonomous semantic progress, frontend and production remain unverified.
[Implementation, exact N1–N14 proof and cleanup](../reports/goal-next-execution-contract-20261115.md).
