# Goal -> Gap/Next -> Work -> reassessment

Scope: implement the abstract-outcome loop, synthetic sources and local effects only,
company accounts disconnected, native core before frontend. No paid model allowance
was opened, extended or resumed. Integration is in the existing dirty working tree
on `codex/company-harness-20261023` at `48b73198f638170cd516170805cf8aa2ed9c3643`;
preexisting changes were preserved, with no reset, merge, commit or push. No deployment, Git publication or company writes.

## Requirement and affected paths

A Goal preserves its declared business outcome. Existing Gap/Next derives a bounded
intervention; existing Work executes it; existing Outcome distinguishes execution,
immediate effect and parent benefit. A fresh assessment determines achievement and
owner-authorized canonical closure. Completing one Work does not complete its Goal.

The normal Goal Ask admission now creates/reuses one durable pursuit for the exact
Goal version. It proceeds through assessment, selection, atomic native adoption plus
expectation/launch intent, execution, observation, outcome and reassessment. Actions
reuse issued saved methods or compile an operational one-off WorkflowDraft without
publishing a company capability. Factual questions open native Investigations;
owner choices wait for pinned native Decisions; child Goals are adopted and observed,
without recursively dispatching them under the parent's authority.

Affected producers/consumers: Goal Ask and authenticated native controls; Goal Gap
provider schema/parser/admission and required-original delivery; Goal Next adoption
and launch; existing workflow proposal/compiler/preparation; typed Work inputs and
runner; Work observation/approval publisher; existing Outcome/feedback; existing
finite host worker; canonical Goal store/journal. Final emitted contracts and the
public snapshot include the new assessment and pursuit fields.

Migration `tool_execution/012_goal_pursuits.sql` adds two operational control tables
and a saved Next launch intent. Existing Goal, Next, Decision, Work, Investigation,
Outcome and business Evidence stores remain canonical. No standing scheduler,
connector, new configuration flag or separate execution engine was added.

## Executable evidence

Rerun from this checkout:

```sh
PYTHONPATH=src:. uv run --no-sync python scripts/qualify_goal_work_loop.py \
  --receipts artifacts/goal-work-loop-20261112/core-fresh
```

The runner uses a fixed focused inventory, fails on the first failure, rejects skips,
binds the receipt to checkout/source/runtime, and compares local database names/OIDs
before and after. Logs and failed receipts are preserved. Passing proof does not
grant spending authority. Missing, failed, stale, foreign and modified proof cannot
pass the gate; a real adapter remains disabled without a separate explicit proof
and authority callback before provider contact.

Final core receipt: [proof](../../artifacts/goal-work-loop-20261112/core-03/proof.json),
[native log](../../artifacts/goal-work-loop-20261112/core-03/pytest.log),
[JUnit](../../artifacts/goal-work-loop-20261112/core-03/junit.xml).
Executed final result: **69 passed, zero failures/skips**. Current source/runtime
proof validation passes; strict typing passes 15 modules and new-module/test lint passes.
Status is determined by that receipt, not this prose. The interrupted `core-01`
bundle remains intact: stopped for new-code lint cleanup and installed-worker proof;
no runtime failure or model contact, and its before/after database catalogs match.
`core-02` preserves the failed exact-approval continuation. The focused diagnostics
show that the consumed approval feedback and author binding share the offending
transaction; the corrected gate runs that case first. Its catalog also matches.

Successful native interactions exercised:

- Abstract conversion target of at least 25%: baseline 18%; first actual local job
  completes but parent effect remains unsupported at 18%; feedback produces a
  different second intervention; independent 26% original leads to fresh assessment
  and canonical achieved closure. Idle replay adds no calls/effects.
- Lost admission response recovers the same Work and expectation without reproposal.
  Lost observation-publication response resumes without repeating the effect.
  A new interpreter reads identical saved pursuit and completed Work stores.
- Invalid preparation values stop with feedback; explicit corrected values complete
  the same adopted intervention without replenishing allowance. Revoked tool authority
  stops before calls/effects; restored authority plus explicit resume completes.
- Exact action approval rejects the wrong actor, accepts the named actor through the
  native Decision interface and publishes the actual consumed approval receipt.
- Pause blocks direct Work ticks. Background assessment/Next cannot bypass the shared
  pool. Unknown usage stays charged and blocks resumption; late settlement preserves
  a human pause. Inline Search retains the in-flight model reservation.
- The existing HTTP gateway forwards two loopback synthetic inference requests; a
  third is rejected before upstream contact. Per-request native charges and raw usage
  receipts persist. These are simulated upstream responses, not real model requests.
- Factual Inquiry admission/answer settlement, owner-choice Decision wake, the installed finite host worker, and an
  externally completed child Goal's unsupported parent benefit use native interfaces.
- Required original Goal/observation delivery fails before contact when the packet
  is too small, then succeeds after explicit correction; replay/current access and
  retained legacy approval/revision/restart assertions remain exercised.

Focused strict typing passed for the 15 new/affected coordinator, closure, store,
transport, contract, preparation, Next/Outcome, product-control, answering and Work
runner modules. Public contract gates run in the native inventory. An exploratory
wider typing invocation also found unrelated existing diagnostics in historical
runtime/goals code; those were not repaired or used to expand this task.

## Failures converted into checks

Generated plans published as Evidence invalidated their own Next: keep operational
proposal receipts in the pursuit journal. Factual Inquiry adoption also invalidated
its own advisory input: pin the exact adoption transaction and ignore only its own
change at continuation, while retaining foreign-change and current-access checks. Consuming an exact
native action approval produced the same self-invalidation through its authenticated
feedback event. Continuation now recognizes only transaction IDs obtained from the
existing validated consumed-approval receipt for this exact Work/Step, action, authority
version and scope. An unrelated original-source revision remains stale. It does not
ignore arbitrary Decision events or permit an action without the native approval guard.
Owner-choice Decisions omitted an already known authority version: pin it at native
creation, then require current authority on wake. Re-serializing typed assessment
requests rejected valid nested tuples after adding capacity metadata: reconstruct
through the declared typed consumer while preserving existing typed fields.

## Replacement, cleanup and remaining gaps

Removed from active admission: normal Ask -> frozen whole-Goal Work and fresh public
`/work/prepare` whole-Goal jobs. Normal Ask routes only to pursuit; the old internal
admission helper remains explicitly used by retained recovery fixtures. Old frame
decoding, native tools/approval fences, migrations, failed-run bundles, unfinished
trial database, charges and human pauses remain untouched. No automatic conversion
or continuation. Compatibility owner/removal gate is recorded in TODO.

All new test databases are owned fresh fixtures, not company copies, and retire via
exact OID/client checks. The final runner verifies the original catalog is unchanged.
Final receipt confirms all 37 original database names/OIDs are unchanged, with
15.43 GiB free; no new owned database copy remains. No new runtime host, private model
home or persistent external account was created.

Qualification boundary: provider-free native mechanics with scripted semantic choices.
No claim of autonomous model judgment, general reliability, company-scale performance,
frontend/browser qualification or production readiness. Real-model qualification of
this new loop needs a separately authorized fresh allowance; the retained closed
ledger has one Work request and zero assessment requests, so it cannot fund that test.
