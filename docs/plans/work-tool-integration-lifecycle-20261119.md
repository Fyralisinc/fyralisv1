# Work tool integration and lifecycle plan

## Product outcome

A person delegates an outcome. Fyralis uses current company context, chooses permitted operations, handles changes and interruptions, and returns an independently supported result on the original Work link. It asks the person for the one fact or decision that would change the next step. Adding a capable provider should primarily require connecting an account and configuring its operations. The same Work engine should carry the assignment through planning, approval, dispatch, review, and recovery.

The audit reproduced three system gaps in the current checkout. Work can advertise a tool with an empty effective resource scope. The registry rejects one operation and version on a second account. The worker can execute and complete a bound step before the predecessor named in its plan. Current tests also exercise strong primitives for typed transfers, MCP dispatch, saved-method composition, and verified recovery of uncertain effects. Preserve those primitives as the shared execution path. [Tool registration](../../src/fyralis/tools/dispatch.py#L157) · [Work catalog](../../src/fyralis/execution/runner.py#L120) · [Plan contract](../../src/fyralis/execution/contracts.py#L233) · [Native composition test](../../tests/product/test_goal_work_components.py#L123) · [Effect recovery controls](../../tests/tools/test_negative_reconciliation.py)

## The smallest architecture

1. **Reuse the tool protocol.** For a suitable MCP server, discover and call the operations it exposes, use its input schema and structured output schema when available, and negotiate optional capabilities. Native adapters supply equivalent facts. Installation binds a trusted server or adapter to an exact company account and actor. A reviewed configuration adds only the facts the protocol and provider cannot supply for this use, such as allowed records, effect classification, a completion check, or how to recover a submitted write. Safe structured reads are the first configuration-only case. Structured handoffs require validated values. Text-only output can inform reasoning under its source and access restrictions. [MCP tools](https://modelcontextprotocol.io/specification/2025-11-25/server/tools) · [MCP authorization](https://modelcontextprotocol.io/specification/2025-11-25/basic/authorization) · [Existing adapter](../../src/fyralis/connectors/operations/mcp.py#L97)
2. **Give the planner and runner the same authority facts.** Build the effective offer from the connected account, current principal, assignment scope, and supported operation version. Include the available input and output contracts, current resource references, the action type, and any required approval or reachable verification route. Use bounded discovery for a relevant subset. Pin the exact choice when adopted and recheck the relevant facts before dispatch. Credentials stay with the connector. A grant change, schema change, or new listing triggers a precise refresh of affected choices. [Existing Goal offer](../../src/fyralis/app/goal_pursuit.py#L706) · [Dispatcher authority](../../src/fyralis/tools/dispatch.py#L186)
3. **Run a short, revisable plan with enforceable prerequisites.** The model chooses useful steps from current facts, writes content where needed, and revises its approach as evidence changes. The executor derives readiness from saved prerequisites, exact transfers, and required decisions. Saved and one-off methods compile into the same executable rules. An independent pair of reads is the first useful parallel case. The durable action journal and result readers remain the execution and recovery authority. [Typed handoffs](../../src/fyralis/execution/handoffs.py#L52) · [Current Work tick](../../src/fyralis/execution/service.py#L1137) · [Durable action journal](../../src/fyralis/tools/actions.py#L207)

Five identities need explicit custody. A **definition** identifies an operation and its contract version. An **installation** identifies where it runs, including account and actor. An **invocation** identifies one exact intended call on a Work step. The **provider record or job ID** identifies what the provider returned. A **business occurrence key**, where the connector can establish one, identifies the same intended effect across independent assignments. Identical content can be legitimate on different occasions. A saved grant and approval identify the precise authority and action they covered. Version changes keep prior receipts readable under current access and give new choices their own current identity.

## Lifecycle coverage

| Boundary | Cases that must have an explicit outcome | Expected behavior |
| --- | --- | --- |
| Connect | First install, two accounts with the same tool and record ID, reconnect, scope reduction, account replacement, expiry, disconnect, wrong tenant | Keep installs and resources distinct. Expose only the effective scoped offer. Credential refresh for the same verified account rechecks authority. A different account requires an explicit new binding. Bind credentials to their approved destination and keep them out of Work history. |
| Discover and upgrade | Empty catalog, unavailable server, incomplete page, repeated cursor, optional output schema, same name with changed schema, removed tool, incompatible protocol capability | Bound discovery. Treat an incomplete catalog as incomplete. Keep approved versions pinned. A changed definition requires validation before adoption or resumed execution. Newly listed capabilities need the appropriate grant. Read only the current authorized subset. |
| Resolve the target | Exact ID, ambiguous name, inaccessible record, deleted or moved record, similar records in different providers, revision changes | Bind the account, resource kind, native ID, and revision where relevant. Cross-provider matches require trusted identity evidence. Ask a focused question when ambiguity affects the outcome. |
| Admit an assignment | Already achieved, new one-off, applicable saved method, intentional repeat, duplicate Ask delivery, changed instruction, scoped read-only access, unavailable ability | Close an already-achieved Goal from current proof. Deduplicate the same admission. Apply steering to the same authorized assignment when allowed. Start from the verified work already done. Return a specific missing fact, grant, or tool when one blocks the next step. |
| Plan and transfer | Independent reads, required order with and without data transfer, conditional branch, join, missing field, partial data, invalid or stale transfer, plan revision | Dispatch only ready steps. Materialize exact typed values from the admitted predecessor receipt. Define what makes a prerequisite satisfied. Invalidate affected downstream steps and approvals when their basis changes. Retain completed unrelated steps. |
| Approve and dispatch | Exact approval, decline, duplicate or stale approval, conflicting reviewers, changed source or destination, concurrent edit, grant change between approval and send | Approve the immutable payload, destination, and relevant revision under the current policy. Recheck live authority and inputs at dispatch. Require a provider precondition when the effect depends on an unchanged revision. Surface the missing capability if the provider cannot enforce it. A changed action needs current approval. |
| Move data between tools | Restricted input to a shared destination, sensitive query to an external read tool, provider text presenting instructions, changed output visibility | Check what data each destination may receive, including arguments to reads. Preserve source labels and exact result custody. The model can use provider text as evidence under its scope. Tool results and server metadata can supply data and claimed capabilities. Runtime policy supplies authority. |
| Ordinary read | Empty complete result, partial or truncated page, late page, stale response, throttling, transient outage, malformed response, inaccessible result, excessive size | Distinguish empty, incomplete, denied, and unavailable. Use bounded authorized pagination and read retries when the result contract permits them, including retry time when supplied. Keep exact receipts and provide bounded inspection for large results. |
| External effect | Rejected before send, definitive provider rejection, acknowledged effect, effect with lost acknowledgement, partial batch, ambiguous missing readback, confirmed absence, conflicting confirmation | Persist one exact intent before egress. Keep each known effect and unresolved item in the original journal. An uncertain effect permits scoped reconciliation. Authoritative absence permits a linked correction with current authority. Read back the exact record and version before treating the effect as verified. |
| Deferred operation | Accepted async job, provider asks for input, late event, duplicate or foreign event, completion before local wait, missing result, handle expiry, cancellation racing completion | Persist a provider handle and its scope, declared wake condition, and deadline. Correlate only attributable events and reread the provider when needed. Reuse supported MCP task operations or provider job APIs. Record whatever completed before a cancel and verify whether the provider honored cancellation. [MCP task lifecycle](https://modelcontextprotocol.io/specification/2025-11-25/basic/utilities/tasks) |
| Human intervention | Missing information, exact approval, steering, pause, resume, cancel, evidence or approval arriving during a pause | Explain why the input matters and show who moves next. A paused assignment can retain an authorized receipt without dispatching. Resume returns to its precise wait or next ready step. Cancellation fences new dispatch and leaves in-flight effects available for authorized reconciliation. |
| Concurrent work | Two independent reads, one branch fails, conflicting branch evidence, overlapping assignments, retries and duplicate deliveries, competing mutations to the same resource | Retain each branch outcome and recheck it at the join. Test serial writes for same-assignment ordering and use connector-backed effect identity or conditional updates for shared destinations. If current effect identity or evidence is insufficient, surface the unresolved conflict. |
| Limits and leases | Deadline while waiting or in flight, model or tool allowance exhaustion, unknown model usage, expiry with a saved response, worker restart or takeover | Reserve before egress. Recover settled results within the existing authorization. Preserve each unknown usage hold and distinguish it from an unknown external effect. A separately authorized successor has its own assessment ownership and allowance. Human pauses require explicit resume. |
| Verify and close | Correct effect but Goal unmet, partial delivery, insufficient proof, independently verified product result, business outcome verified, lost completion receipt, changed Goal version or changed facts after closure | Separate action, independent verification, and the business objective. Close the current Goal only with its required current evidence. Partial delivery completes the assignment only when the authorized outcome allows it. The original link shows scope, verified results, any remaining blocker, and earlier runs. Historical results stay attributed to what was verified at the time and require current read permission. |

## Recovery rules that apply across tools

- **The system keeps separate facts for attempt, effect, and outcome.** A transport error can coexist with a committed effect. A provider's accepted job can still be running. A successful write can leave the Goal unmet. Each supported result carries the next safe action the runtime can take under current authority and its existing budget.
- **Unknown effects have an explicit destination.** Read, reconcile, or surface uncertainty. Evidence such as a timeout, an empty page, or an ambiguous `404` leaves the effect unresolved. Only a provider-backed match or authoritative proof of no effect changes that disposition. A compensation is a new action with its own intent and authorization. Any future retry based on a provider idempotency guarantee needs qualification of that exact key and scope.
- **Human and data constraints survive every transition.** Approval binds the precise action. Pause suppresses new work. Current access governs both dispatch and historical reads. Provider outputs, tool descriptions, attachments, and replies supply observations under their source trust. The runtime remains the owner of grants, identity, and the authority to make another call.
- **A wait has a bounded wake path.** Persist what will change the decision, the authoritative source or actor, the next eligible check, and the deadline. Reuse a valid saved result first. Continue only when an input, available route, or retry window has changed. An expired or uncorrelatable wait becomes a specific blocker on the same assignment.
- **Parallel execution keeps the same fences.** Reserve independently for ready reads. Land results under their branch identities. Join once on the required current results. Preserve the successful sibling through a transient failure, worker handoff, or retry. Serial execution is the first write policy. Cross-assignment collisions still need a shared effect key, a provider precondition, or an explicit conflict outcome.

## Release gates and implementation order

These are qualification gates for the proposed work. Existing proofs cover selected paths and supply cases to reuse. A release claim requires exercising the changed paths with their actual native producers, consumers, and persisted recovery.

1. **One new integration through the ordinary entry point.** Install a previously unseen MCP reader with structured results in two isolated accounts that use the same operation name and record ID. From Ask or an expanded Goal, discover the right account, find the result on a later page, and attach the source to the original assignment. The installation should need connector registration and scoped configuration. A grant with no resource overlap disappears from the executable offer. A wrong or ambiguous account receives safe, actionable feedback and the corrected assignment completes. Exercise an upgrade and a revoked connection with saved history retained under current access.
2. **One enforced sequential effect.** Extend the same job with a versioned change and an independent check. Reproduce the skipped predecessor and refuse dispatch until its required result exists. Use a typed transfer, exact approval, and fresh source scope. Change the revision after approval and prove correction and fresh approval succeed without replaying earlier verified effects. Kill the worker at the uncertainty points. Prove the branch with authoritative readback reaches verified closure on the original link with one effect. In a second branch, withhold readback and prove the unresolved status persists. Restore readback and finish the same assignment. Validate the canonical Goal separately.
3. **Add the two missing execution shapes.** First prove a late, duplicated, or unavailable provider result can resume through an authenticated deferred handle or an existing correlated wait. Then run two independent reads with a durable join. Throttle one read while the other succeeds. Restart and retry only the eligible branch. Check that the join executes once, honors pause and cancellation, and retains a verified result on the original link. Measure time saved and number of avoidable repeat calls before extending parallel execution.

Run safety cases where independent lifecycle events collide. Test approval against revocation before egress. Test provider commit and response loss with restart and an overlapping assignment. Test pause with a late result, cancellation with an in-flight successful effect, schema drift with a prepared command, and expiry with both an unknown usage hold and a verified business result. Cut execution around reservation, provider send or commit, acknowledgement, receipt storage, next-step publication, and closure. For each cut, check the conserved facts and the next permitted transition. Cover declared state transitions and use combinations at the authority, effect, and persistence boundaries that can change an outcome. [Existing path matrix](../reports/goal-work-path-coverage-20261118.md) · [Assessment ownership regression](../../tests/product/test_goal_work_boundary_recovery.py#L561)

Qualify existing tool grants, Work frames, method bindings, and receipts when introducing installation identity. Resolve an older tool reference to its recorded account where native custody establishes one. Keep ambiguous historical bindings held for explicit reauthorization. Use representative legacy Work read, replay, pending effect, and resume checks against the current decoder. Exercise each affected product entry point against the shared admission and execution path.

Use evidence suited to each claim. Controlled native tests prove dispatch, persistence, correction, and recovery. Simulator checks compare pagination, throttling, permissions, and uncertainty against official contracts and sanitized transactions. A scoped provider sandbox qualifies authentic account behavior. Bounded real-model runs on held-out instructions test whether the model chooses and adapts through those paths. Require a current source-bound proof at the runner before separately authorized model contact. Sample time to first useful action, time to verified outcome, human wait, avoidable model contacts, and duplicate effects on the same case before and after. Preserve prior holds, receipts, and pauses for every run. [Prior model-call audit](../reports/goal-work-model-call-audit-20261119.md)

Each phase earns further scope by reaching a verified result through the product. A supported integration declares the operations, authority, and recovery it can substantiate. A provider with opaque effects or missing authoritative readback remains eligible for separately qualified reads and gives the user a specific blocker for the consequential operation. This makes coverage a checkable property of the supported contracts and their transitions as the tool set grows.

## Implementation and proof

| Requirement | Affected paths | Executed proof |
| --- | --- | --- |
| Install one new structured MCP reader on two accounts | MCP registration, scoped catalog, dispatcher, Goal Next, Work invocation and result custody | Real MCP client and server sessions exposed the same operation and native record `100` twice. Ask used both accounts and the later page. Cross-account references and stale connection generations failed before egress. A changed schema required requalification. |
| Enforce order, approve the exact write, and recover a lost response | Authored prerequisites, compiled Work, typed transfers, signed Decision approval, effect journal, independent verification | An early publish was rejected. The reviewer approved amounts `17` and `25` against revision `1`. A commit saved revision `2` and the response was lost. The original link showed the unresolved effect. After recomposition, operator reconciliation read the saved revision and resumed the original assignment. A separate check verified it. The provider received one publish. Existing native controls also retained uncertainty on inconclusive readback and required explicit correction after verified absence. |
| Resume an exact deferred job | Configured start and status tools, native Work wait and worker wake, authorized result readers | The worker observed a pending export, waited for its next eligible poll, then resumed on the correlated result. Native controls exercised a foreign handle, revoked poll authority, and an interruption after the terminal status receipt was saved. Work reused the saved result and continued. |
| Execute independent reads in parallel and preserve progress | Work frame, runner, dispatch reservation and receipt boundaries | Both account reads overlapped. The failed branch retried while the other advanced to its next page. Worker-loss proof preserved a committed sibling. The same signed assignment verified the publication and export, achieved the canonical Goal, and rendered its verified result in the browser at its original URL. |

The implementation adds account-scoped MCP registration, authored readiness
checks, parallel read decisions, and opt-in native job polling. The existing
catalog, dispatcher, approval, authority, and action journal remain the shared
paths. Historical tool identifiers continue through their recorded binding.
The change supersedes implicit readiness for authored dependencies. It retires
no historical runtime, schema, migration, or record. Changed model and public
contracts include the new execution shapes and continue to decode prior
requests. Documentation, regressions, and receipts record the exercised paths.

The runs used controlled model decisions and real MCP sessions with simulated
ledgers. Provider-specific polling and reconciliation rules remain explicit
host configuration. Live provider and model qualification, remote job
cancellation, and a full cross-provider collision matrix remain unverified.
The native test recorded overlap and call counts. It collected no serial
latency comparison. The staged suite does not establish the entire coverage
matrix above.

[Signed journey test](../../tests/product/test_mcp_work_lifecycle.py) ·
[Native regressions](../../artifacts/mcp-work-lifecycle-20261119/final-native.xml) ·
[Recovery controls](../../artifacts/mcp-work-lifecycle-20261119/recovery-controls.xml) ·
[Original Work link](http://127.0.0.1:54624/?view=work&work=goal-pursuit%3Af279d530d6fa096ac194290d93f45d93db8be128de8cda425e520033f169114e) ·
[Signed result and exact approval](../../artifacts/mcp-work-lifecycle-20261119/preview-proof.json) ·
[Hold comparison](../../artifacts/mcp-work-lifecycle-20261119/hold-proof.json).

The retained local preview uses one blank migrated synthetic database,
`fyralis_mcp_work_ab972f8ef30f` (OID `671041572`), currently kept to serve that
original link. No full company database was copied. Test databases used the
scoped fixture cleanup. Free space was 97 GiB at closeout. The preview denies
mutating HTTP requests, with session establishment allowed.

A subsequent fresh Goal used GPT-6.2 Sol at high effort and both simulated MCP
accounts. It authored a method from scratch, recovered the failed read,
received exact approval, and reached verified closure on its original Work
link. This run qualified those behaviors for one real-model pilot. Deferred
jobs and lost write responses retain the controlled proof above.
[Real-model pilot](../../artifacts/mcp-real-model-pilot-20261119/closeout.md).

Todoist, a provider absent from the existing Fyralis runtime, was qualified in
a second pilot. Its official MCP server exposed a different input and response
shape. One new provider adapter handled that shape and used the existing
connector module interface. Source hashes confirmed the shared runtime was
identical. The real model authored a fresh workflow, obtained exact approval,
and achieved the Goal on the original Work link.
[Todoist pilot](../../artifacts/todoist-mcp-pilot-20261119/closeout.md).

A cross-provider pilot composed the existing Jira reader and Todoist connector
without changing runtime source. The real model read the approved paragraph
from Jira, proposed the exact Todoist description, and verified one update
after approval. Goal closure on the original Work link cited both receipts.
[Cross-provider pilot](../../artifacts/jira-todoist-pilot-20261119/closeout.md).

The Alpen expansion installed 20 scoped reads and exercised them together in
one controlled Work assignment with dependencies, deferred execution, revised
plans, exact approval and Jira verification.
[Alpen operations and stress proof](alpen-tool-expansion-20261119.md).
