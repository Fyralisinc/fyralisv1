# System contract audit and repair — 2026-10-25

## Why the earlier hardening was insufficient

The previous qualification exposed failures in the composition of valid local contracts.
Research acknowledgment, research publication, Goal input authorization, source scope, review
completion and call accounting each had different meanings of “done.” Tests often exercised one
meaning at a time. One participation fixture also endorsed the same fee-pursuit transfer that
independent source review later found unsupported. That was an incorrect semantic oracle.

This audit follows the actual interaction graph across meaning, model input, native protocol,
canonical state, privacy, resources and durable recovery. It uses the preserved failed live
qualification as counterevidence. The changes are on the existing consolidated branch; the
original selected runtime and held run are outside the write boundary.

## Requirement → affected paths → repair → proof

| Requirement / deepest evidenced defect | Existing paths changed | Executed gate |
| --- | --- | --- |
| Acknowledged pending research must remain usable as observed context. Completed-only authorization conflated privacy closure with publication authority. | LearningRunInput, Scientific Learning, Goal session, composition authorizer, native provider | Two pending research results and two capabilities → same-contact Gap and Next; full uncited-input reauthorization, purpose/receipt forgery rejection, later host publication and zero-call readback |
| Every question sharing model memory must retain that dependency. Immediate Gap → Next omitted the Learning reference that separately pending Next already propagated. | goal_update_steps → existing GoalNext.resolve_steps | Direct Next receipt, flattened dependency, revoked uncited source denial and restoration |
| An exact role quote does not establish a role in a particular Goal. Review lacked Goal basis, source lineage and acquisition. | Author context, participation v12 packet/schema, existing authorized Search, native reviewer and shared batch | Actual SDK acquisition/read/submission; source-shaped VK roles remain required while miner max_fee facts remain separate from EE user fees |
| New review reads cannot silently count as authored working context. Newly acquired State/Goals were being marked seen during mechanical candidate repreview. | Shared batch authored-context baseline, current-context admission and saved recovery | Source-only acquisition retains the candidate; newly exposed State/Goal requires explicit author context review, including cold resume |
| An acknowledged judgment must cover its final input. Acquisition remained available after acknowledgment. | Native reviewer Search/range-read seal and accepted input digest | Post-ack reads cannot execute; a changed final packet cannot be rebound to the old approval |
| Used original sources must fit bounded delivery and expose completion. A fixed 4,000-character page split a normal 5,582-character source. | Native Goal source tool/status cards | One bounded read and first submission for the actual source shape; long escaped Unicode pages, sequential continuation, typed factual grounding and mandatory human feedback retain access/completeness checks |
| Unknown spend must not become available allowance. Usage lacked exact invocation settlement and Ask fabricated missing input as zero. | ConversationBudget, transport, current command, Ask backend and historical ledger codec | Missing/null versus explicit zero, interrupted calls, invalid/foreign/duplicate reports, parallel reservations and reload holds |
| Transport selection must preserve metering and authority. Custom runner selection did not cover the independent native runner. | CodexCliProvider constructor and all native dispatch consumers | Actual native review refuses before contact without an explicit paired native transport; explicit transport retains MCP environment and abort |
| Concurrent usage and evidence metadata must stay with their invocation. CLI usage and trial request context were mutable instance fields. | CLI reported usage, trial ContextVar request context and serialized trial transport | Overlapping CLI invocations consume their own reports; separate trial author/review contacts retain their own request identity |
| Mandatory workflow stages must fit before starting. Personal Goal author → independent review lacked the existing atomic path's contact feasibility check. | Shared stage lower bound, current command and Ask stage preflight | One contact refuses before author; the lawful author/review envelope remains usable |
| A call cap must include interrupted and concurrent calls. Generic model adapter charged only completed delegates. | Existing BudgetedModelAdapter reservation, finally receipt and serialized CompanyTrial admission | Cancellation, concurrent admission, unsettled export refusal and out-of-order completion reload; hard process death remains a separate durable-reservation boundary |
| A secondary receipt fault must not replace the original failure/cancellation or lose its charge. Cleanup I/O could mask the primary error. | Generic/trial/embedding wrappers, current runner and Ask native/API receipt paths | Disk/sink faults retain the original error identity plus secondary diagnostics and charges; a receipt-only failure still stops the workflow |
| Described architecture must not be mislabeled as performed practice. Existing grounding offered only action/practice, and definition fields could omit deployment limits. | Capability grounding, definition schema/guidance and canonical create/revise admission | documented_program survives native publication/readback with explicit conditions and unproven outcomes; bounded pure composition retains those fields; missing boundaries receive actionable correction |

These are different proof claims. Source-shaped semantic choices and transport decisions are
injected. Exact quotes and a Goal-basis quote are necessary grounding, not automatic semantic
entailment. The fixtures preserve qualification, people and useful State; their assertions do not
establish that a fresh model will choose those meanings on its first attempt.

## Active-path and state-transition audit

The executable provider inventory covers atomic intake, ordinary reconciliation, shared-identity
alternatives, standalone identity, general semantic questions, Goal review, identity review,
personal Goals, whole Scientific Learning, single-question/legacy Learning, Goal reasoning,
Product Ask, Work, and embeddings/accounting wrappers. Its AST checks detect new dispatch entries
and native registrations. They are wiring alarms, not proof that every semantic interaction works.

Concrete transitions inspected include:

- Research: unselected → selected → prepared → explained → acknowledged completed/pending,
  interrupted budget checkpoint → resume, and capacity-pending → later host publication.
  Acknowledged pending results use observed_context only for Goal privacy closure. Human-question
  issuance and completed-research references remain completed-only. Unacknowledged research
  defers Goal work honestly; an attempted failed combined conversation cannot silently launch
  a fresh repair contact.
- Goals: original read → typed Gap → immediate or separately pending Next → saved readback.
  Shared inputs remain authorized even when uncited. Working context introduced by review is
  distinct from a newly delivered supporting original.
- Intake: author stage/amend → canonical rollback preview → independent source review → source
  acquisition → retained-candidate repreview or explicit context review → atomic publication.
  Lost acknowledgment and incompatible old pending contracts preserve the candidate and stop
  before new claims; completed saved results reauthorize without repeating inference.
- Resources: exact prompt/schema preflight → reserved invocation → terminal known or unknown
  settlement → next-contact admission. Explicit zero is known; unknown interrupted use remains
  charged. Native tool calls, CLI contacts and backend inference requests are separate units.
- Capabilities/Requests/Work: descriptive definition → request-specific assessment → separately
  authorized acceptance/commitment/execution binding. Documented designs preserve their mode,
  conditions and unsupported terminal outcomes. active and needs_review describe record status
  and currentness, not demonstrated capacity, availability or execution permission.

Unchanged alternatives retain their existing native/terminal semantics. This audit does not
replace every terminal adapter with another native orchestration layer or promise that semantic
review can never disagree. Newly found concrete shared-boundary defects were fixed in their
existing owner rather than creating a second company model, retrieval service or budget store.

## Lifecycle and preserved boundaries

Added: purpose-specific observed input, v12 source/pursuit grounding, bounded source read status,
invocation coverage counters, focused positive/negative/replay gates and compact proof receipts.
Modified: existing producers, composition, codecs, source delivery, review, admission and wrappers.
Removed from active behavior: completed-only blocking of acknowledged shared research, blind
seen-context promotion, post-ack acquisition, fabricated zero usage, silent native transport
fallback and completion-only adapter charging. Historical failures and old source fixtures remain.

No SQL migration, new canonical store, company connector configuration, frontend flow, new
allowance, frozen selection or paused-run continuation is introduced. Historical Learning
references omit the new default purpose on serialization. Old ledgers remain readable but cannot
infer proven usage coverage. New batches issue v12; unfinished v11/pre-binding work stops before
claims, while completed authorized receipts remain readable. The batch orchestration owner keeps
that compatibility lookup until every retained pending dependency has an explicitly authorized
versioned handoff. Historical receipt decoding remains while those receipts depend on it.

## Evidence and remaining gates

The machine-readable proof index and preservation receipts are under
`artifacts/system-contract-audit-20261025/`. Failed diagnostic iterations remain alongside final
gates; they are not relabeled as successes. No full Alpen copy or fresh model/company call is
part of this audit. Owned synthetic test databases are retired by their exact-identity harness.

Fresh before/after checks pass with no changed rows/files/accounting, no added run files and no
original database clients. The prior immutable 702-file qualification runtime is also byte-exact;
none of its file names was removed from the current candidate source.

The original v8 runtime, 1,239 completed batches, held 1240, exhausted allowance, failed review
hold, data and pauses remain unchanged. The original check compares all columns/rows in 22 table
sets, 10,071 run files and 14 accounting files, plus full Goal-review rows and runtime selection.

Still unverified: fresh live first-attempt semantic authorship/review, correct automatic transfer
of deployment qualifiers from varied source language, and production repair incidence. A native
conversation can exceed a terminally reported token threshold before the next admission check;
this transport does not offer an observable enforceable backend in-flight token ceiling. Generic
adapter reservation is in-process; durable hard-kill accounting requires the existing operational
reservation owner. None of those limits is turned into permission to spend, resume or promote.
