# Work contract core audit — 2026-11-07

The three live failures share a missing contract-aware input-binding step. The wider audit also
finds related defects in correction, Request execution, selection recovery and qualification.
The common pattern is a boundary reporting success or exposing an action while the next stage's
contract is incomplete. Correct method choice, valid input shape, acknowledged HTTP response,
confirmed tool operation and accepted business outcome are different states.

This is diagnosis and provider-free reproduction. **No production runtime fix is made.** Company
APIs remain disconnected, all existing model allowances remain closed, and no original work or
human pause is resumed. The audit uses three owned empty synthetic databases, all now retired;
none is a company copy. There are zero model-provider contacts.

## The deepest causes

1. **Semantic translation occurs before the information it needs is available.** Ask proposes
   arbitrarily named `work_values` before selecting a method. The selector subsequently sees
   input descriptions, but its result can return only applicability/reference/reasons. The native
   preparer then validates the earlier values exactly. No stage owns translating the original
   business instruction into the selected method's actual parameters. The operator performed
   that missing translation manually for live C.
2. **The lifecycle does not carry complete contracts between stages.** Preparation feedback is
   stored but erased from the workflow projection; correction is a prose passage consumed as a
   literal JSON value; case-only correction sometimes requires method-author permission; malformed
   selection, unavailable method and permission denial have inconsistent recovery states. Request
   execution has the same result-handoff problem in a separate consumer.
3. **Verification scope is narrower than the claimed outcome.** The current trial method's
   complete-search predicate permits Work completion without its requested ticket. The source
   gate likewise binds unrelated source while omitting actual imported dependencies. Authored
   correct-input controls prove mechanics, not autonomous input mapping or business completion.

These are supported by current source and executed witnesses, not inferred solely from a model
making three mistakes. They do not establish that every subsystem has these defects.

## Confirmed findings

### F1 — P1: No owner for request-to-selected-method input binding

`MessageInterpretation.work_values` is a bounded arbitrary dictionary. Its guidance asks for named
ability inputs before the selected contract exists. Product Conversation copies it into
`PreparationCommand.values`. `WorkflowSelectionRequest` exposes textual candidate inputs;
`WorkflowSelection` has no proposed binding/values result. `_prepare_selected` sends the original
dictionary directly to `WorkService.prepare_command`.

Live A supplied `permitted_resources`; B/C supplied `{}`. Selection was appropriate in all three.
This is a phase/information mismatch, not evidence that semantic method discovery failed.

Affected producers/consumers: `semantic_loop/types.py:448`, `providers/message_wire.py:184`,
`product/conversation.py:152`, `providers/workflow_authoring.py:90`,
`execution/workflow_authoring.py:220`, `app/workflow_authoring.py:1196,1121`,
`execution/preparation.py:195`. The same builder receives Goal Next, Request fulfillment/gap and
direct native Work preparation. Goal's UI currently requests a JSON parameter object; Request's
UI supplies no values at all.

Proof: [live selector/input records](artifacts/unseen-app-20261107/run01/selection-audit.json),
[all native construction sites](artifacts/work-contract-core-audit-20261107/run01/producer-inventory.json)
and [successful explicit C binding](artifacts/unseen-app-20261107/run01/continuation/live/correction-and-selection-audit.json).
Goal/Request origin constraints were inspected; their complete business lifecycles were not rerun.

### F2 — P1: Fixable input errors become unanswerable or technical correction states

The generic unknown-key guard returns `needs_clarification` with `slot=None`. The coordinator maps
that to `blocked` with no question. For a use-only employee: advance repeats the same failure,
answer returns409 because there is no question, and revise-case returns403 because that branch
requires author permission. The permission to use a saved method cannot repair this case proposal.

For an actual missing slot, `AuthoringFrame.preparation_feedback` retains structured information,
but `project()` omits it and the selected preparation schema. `WorkflowProjection` and its generic
textarea therefore have no authoritative slot type, multiplicity, constraints or alternatives.
`_selected_answer` uses `json.loads` for lists/integers; conversational `record_control` passes the
verbatim human passage into that same parser. Natural-language list answers are not normalized.

Affected paths: `execution/preparation.py:202`, `app/workflow_authoring.py:409,515,527,1070,1146`,
`app/workflow_authoring_store.py:84`, `web/src/api/workflows.ts:85`,
`web/src/app/WorkflowReview.tsx:679,850` and conversational `record_control:765`.

Executed proof: [unknown-key dead end and missing-key positive control](artifacts/work-contract-core-audit-20261107/run01/attempt02/probe-results.json).
The proper raw list does admit Work with the same method and one selection reservation. That
positive control is important: native admission works once someone supplies the contract-shaped data.

### F3 — P1: Request UI discards native preparation results, including denial

`CapabilityRequestHttpApp` correctly returns `{request, preparation}` when launch is not ready.
`sendOperation` types the response as `{request,replayed}`; `CapabilityRequests.submit` reads the
request and displays “Saved to this request.” It does not consume `preparation`. Both launch buttons
submit only purpose/command/version, and no parameter-correction surface is provided.

Targeted tests of the **actual React component** reproduce hidden `needs_clarification`, `denied`
and `unavailable` feedback, the saved message, an omitted values payload and cleared pending state.
This does not bypass backend denial; it hides the reason no Work was issued.

Paths: `app/capability_request_http.py:161`, `app/capability_request_work.py:149`,
`web/src/api/capabilityRequests.ts:104`, `web/src/app/CapabilityRequests.tsx:169,821,832`.
Proof: [three component witnesses](artifacts/work-contract-core-audit-20261107/run01/request-feedback.test.tsx)
and [executed log](artifacts/work-contract-core-audit-20261107/run01/request-feedback.log).
HTTP is mocked to the backend's actual envelope; this is not a full browser/Request-authority trial.

### F4 — P1 for task qualification: A read-completeness predicate can complete a write outcome

Using the exact current research method and real native admission/Work/tool journal, a control asks
for one sourced Jira Bug, performs only `jira.issues.search`, then completes. Native Work becomes
`completed` after one read; zero issue/comment/message writes occur. The configured check is only
`/complete == true` on search. It establishes complete returned records, not task fulfillment.

`completion_satisfied` correctly enforces that installed predicate. The defect is the method's
acceptance contract and the breadth of “completed/Verification passed” interpretation. It is
confirmed for these qualification methods, not every installed company method. No automatic Goal
completion, foreign grant bypass or unsupported change to a business record is demonstrated.

Paths: `execution/runner.py:42,313`, `tests/support/slack_jira_scenario.py:104`,
`tests/support/slack_jira_app.py:147`, `web/src/app/workPresentation.ts:109` and
`web/src/app/WorkReceipt.tsx:365`.
Proof: [native completed frame with no requested effect](artifacts/work-contract-core-audit-20261107/run01/attempt02/premature-completion-work.json)
and [independent simulator state](artifacts/work-contract-core-audit-20261107/run01/attempt02/company-state.json).

### F5 — P1: Selection-stage failure and absence have incomplete native recovery contracts

Two branches reproduce:

- The real Codex selection decoder rejects a scripted unissued reference with ValueError. The
  coordinator returns422 but leaves `drafting`, `stage_command_id` set and no result/feedback.
  A new advance gets409 “previous model contact is unsettled”; exact replay returns the same
  drafting state. The corresponding proposal branch has explicit exception recording. Cancel
  works and retains the charged native reservation; automatic retry is not inferred.
- A use-only selector returns `no_applicable_method`. The coordinator raises PermissionError,
  producing403, while its saved projection remains `drafting` with `can_continue=true`. A further
  Find/advance does not reconsider selection. A catalog publication/invalidation scenario was not
  simulated; that stronger claim remains unverified.

Paths: `app/workflow_authoring.py:441,645,1216,1261,1348`,
`product/workflow_authoring.py:62` and `web/src/app/WorkflowReview.tsx:755`.
Proof: [selection failure/cancel witness](artifacts/work-contract-core-audit-20261107/run01/selection-stage/probe-results.json)
and [no-method witness](artifacts/work-contract-core-audit-20261107/run01/attempt02/probe-results.json).
Responses are scripted and provider-free. No actual paid receipt or unknown-usage exception is created.

### F6 — P2: Disclosure validation belongs partly to an adapter rather than the native boundary

The Codex adapter validates selection membership and cited metadata. The native coordinator itself
does not call that validator before persisting/preparing a model result. With controlled disclosure
of only the Slack candidate, a scripted model selects the other currently authorized research
method and cites undisclosed metadata; native admission succeeds. Feeding that same result through
the real Codex decoder rejects it.

This is a native contract/adapter consistency defect. The current Codex adapter protects the
ordinary path, and the witness does **not** bypass current native tool/resource authority.
Paths: `providers/workflow_authoring.py:263`, `execution/workflow_authoring.py:241`,
`app/workflow_authoring.py:1216`. [Executed comparison](artifacts/work-contract-core-audit-20261107/run01/attempt02/probe-results.json).

### F7 — P2: Rejected correction writes are not accounted for by the workflow transition

`command()` appends human instruction Evidence before `_selected_answer` validates the list.
The rejected prose reply returns422 and leaves workflow revision/source IDs unchanged, but adds
one Evidence row. `_human` commits through its own connection before workflow save.

The row is attributed instruction, explicitly not company policy. No company-fact contamination
or authority escalation is demonstrated. The issue is the relationship between a rejected command,
accepted instruction custody and its durable workflow receipt. Preserve failed user attempts as
explicit failed-attempt evidence, or validate before writing accepted instruction custody; do not
silently discard history or reinterpret an orphan as a completed correction.

Paths: `app/workflow_authoring.py:266,529,548`, `app/workflow_authoring_store.py`.
Proof: [Evidence increment with unchanged workflow](artifacts/work-contract-core-audit-20261107/run01/attempt02/probe-results.json).

### F8 — P1 for proof claims: Safety, semantic qualification and dependency freezing are mixed

The G0 Ask controls inject the correctly named values that the real Ask did not produce. Existing
positive correction gates cover missing scalar reference/string slots; the list/unknown-key cases
and malformed-selection stage were not equivalent. Passing these controls cannot establish
automatic semantic binding. The previous report correctly kept that limitation separate.

The source manifest also has mismatched scope: it binds an unrelated frontend test, yet omits
`tests/evidence/conftest.py`, which is actually imported by the qualification host. Importing its G0
test entry points loads33 repository Python files absent from that manifest. Some are transitive
test helpers rather than active business operations; the measured claim is import-closure omission.
This explains both avoidable shared-tree invalidation and incomplete source custody. The drift
guard correctly stopped spending; it must be retained.

Paths: `tests/support/slack_jira_unseen.py:99`, `tests/execution/test_slack_jira_unseen.py:78`,
`scripts/qualify_unfamiliar_company_work.py:42`, `scripts/qualify_slack_jira_app.py:55`.
Proof: [actual host closure](artifacts/work-contract-core-audit-20261107/run01/import-closure.json),
[G0 test closure](artifacts/work-contract-core-audit-20261107/run01/g0-test-import-closure.json)
and [prior drift stop](artifacts/unseen-app-20261107/run01/source-drift.json).

## Horizontal coverage and working controls

| Lifecycle | Inspected boundaries | Executed proof / limit |
| --- | --- | --- |
| Ask → selected method → preparation | Interpretation wire, typed values, conversation, selector, native origin and admission | Existing real A/B/C receipts plus new native HTTP wrong/missing-key and positive correction witnesses |
| Conversational correction and direct review | Verbatim passage custody, `record_control`, list parser, projection, permissions | Direct native HTTP positive/negative controls; conversational use of the same parser traced, no new live conversation |
| Goal Next → Work | Exact released origin/digest/version, pinned binding, shared preparer, launch UI | Static producer/consumer trace; JSON parameter burden confirmed in source; full Goal lifecycle not rerun |
| Request gap/fulfillment → Work | Commitment/source/locked terms, shared preparer, HTTP result, consumer | Three actual-component result witnesses; complete native Request business lifecycle not rerun |
| Work → outcome | Plans, trusted checks, native tools, journal and final evidence | Actual one-read premature completion; maintained outcomes inspected and retain separate readiness/acceptance/currentness checks |
| Authoring → compilation → publication/reuse | Exact component references, arguments, internal handoffs/checks and pinned child bindings | Current preservation guards present; matching prior successful proof reused rather than unrelated reruns |
| Error/replay | Selection/proposal asymmetry, native CAS, persisted choice, authority and cancellation | Decoder failure, exact replay, new advance, no-method, positive correction and cancel witnesses |
| Qualification custody | Frozen sources/build, adapter guards, known closed usage and test dependencies | Actual loaded-module inventory and historical drift receipts; no new model allowance |

The existing native preparer, origin locks, grounded-reference authorization, typed handoffs,
immutable Work identity and action readbacks are useful foundations. Existing tests already prove
selected-method missing scalar inputs and lost-issuance recovery. Maintained outcomes distinguish
readiness, acceptance, unknown and expiry. The audit does not justify replacing those mechanisms or
weakening refusal/authorization to increase completion counts.

Historical recurrence supports the diagnosis: component references were previously visible to one
producer but absent from another contract; fresh human custody was lost during reuse; invalid Ask
repair lost required fields; optional-null serialization changed action identity; a substitute
transport capture missed the real startup path. These are different concrete bugs with the shared
lesson that adjacent boundaries need their own complete contracts and successful-flow proof.
[Prior lifecycle/repair record](capability-reference-repair-20261106.md),
[Ask correction](ask-correction-repair-20261106.md), [Jira custody](slack-jira-work-qualification-20261107.md).

## Repair order and minimum acceptance gates

1. **Prove a small contract-aware binding core in the existing preparation/coordinator flow.**
   Give semantic interpretation the selected method's actual contract, original instruction and
   authorized source context; return proposed values distinct from authority. Reuse existing model
   allowances and native grounding/validation. Keep raw instruction/custody, selected method/version,
   Goal/Request origin, locked terms and immutable limits. The model interprets meaning; native code
   issues identities, checks access and admits effects. The initial core gate must turn the recorded
   wrong-key/empty-value cases into successful authorized admission without aliases for `resources`
   or silent deletion of unknown intent. Include unfamiliar slot names, scalar/list/reference inputs,
   ambiguity, missing business information and denied resources.
2. **Complete the native correction and result contract across every consumer.** Carry structured
   binding issues/expected slot/visible alternatives to Ask, Workflow review, Goal and Request
   consumers. Support case correction under use/execute authority while preserving method-author
   boundaries. Keep verbatim provenance separate from normalized values. Each result union must
   handle ready, needs-input, denied and unavailable explicitly. Gate with actual Request component
   feedback tests, native unknown-key→correction→Work, and original C-style correction/pin/replay.
3. **Unify stage settlement and validation ownership.** Validate issued selection/citations natively;
   record known invalid results as correctable settled failures, absence as absence and authorization
   denial as denial. Preserve charged reservations, exact command/source identity, cancellation,
   stale-version refusals and unknown-usage stops. Account explicitly for rejected instruction
   writes. Gate malformed selection→bounded correction, no-method explicit recovery, post-admission
   lost response, scope revocation/restoration and rejected-command custody.
4. **Qualify the intended business result.** Use outcome-appropriate installed predicates and
   confirmed output identities; retain an explicit acceptance boundary when meaning requires
   independent review. Do not force every task to write, or treat a search-completeness boolean as
   evidence that a requested write/result exists. The one-read false-completion witness must stop
   qualifying that write outcome while legitimate read-only/existing-issue outcomes still succeed.
5. **Make the proof package match the execution package.** Freeze an isolated source/build and
   actual dependency/configuration closure before G0, including helper code; retain source/custody/
   allowance guards. Replay the actual bad model outputs through native successful correction before
   declaring mechanical readiness. New paid semantic qualification requires fresh explicit authority
   and unseen cases; this audit does not reopen the closed unused60 contacts.

Do not start with a new execution engine, persistence layer or general orchestration framework.
First demonstrate the binding/correction core using the existing origins, preparer and runner; add
durable/projection changes only for the proven lifecycle. These are recommendations, not an adopted
architecture or an implemented repair.

## Reproduction, preservation and remaining gaps

Rerun provider-free native witnesses from this checkout with a **fresh unused** output directory:

```sh
FYRALIS_AUDIT_OUTPUT=/tmp/fyralis-core-audit-new PYTHONPATH=src:. \
/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/.venv/bin/python \
docs/reports/artifacts/work-contract-core-audit-20261107/run01/probes.py
```

The analogous `selection-stage-probe.py` accepts the same fresh-output variable. The component
witness command/config and exact output are retained beside
[request-feedback.log](artifacts/work-contract-core-audit-20261107/run01/request-feedback.log).
Witness assertions deliberately reproduce bad states; they are not green acceptance tests for a fix.
Executed source copies and failed setup logs remain. The initial native probe used a wrong Evidence
table name; the actual migration supplied `evidence.items`. The external component probe needed a
local dependency link. Neither failure modified runtime code, opened an allowance or dispatched a model.

Three owned empty audit DBs are retired with exact-OID/zero-client checks and compact journals.
No owned DB remains. [Cleanup](artifacts/work-contract-core-audit-20261107/run01/cleanup.json),
[preservation](artifacts/work-contract-core-audit-20261107/run01/preservation-after.json),
[execution/source proof](artifacts/work-contract-core-audit-20261107/run01/execution-proof.json) and
[producer inventory](artifacts/work-contract-core-audit-20261107/run01/producer-inventory.json)
retain the audit trail. Concurrent Home UI work is preserved; audited production boundaries remain
unchanged. Existing closed ledgers and original database identities are preserved. No production-source/schema/
migration/policy/allowance/connector change, deployment, commit or original-pause resumption occurs.

Current position, dated journey and reusable learning are updated. Decisions/TODO receive no new
architectural commitment or agreed deferral. This is a deep audit of the intent-to-work lifecycle and
its shared consumers, not an exhaustive audit of Assimilation, all Learning/retrieval semantics,
connected company APIs or production operation. New live reliability, full Goal/Request business
journeys and behavior after real catalog publication remain separate qualification gaps.
