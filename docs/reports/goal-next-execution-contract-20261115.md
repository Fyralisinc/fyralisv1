# Goal Next execution contract — implementation 2026-11-15

The authorized repair makes an executing Goal's Next offer match its native execution paths,
keeps correction allowance tied to each completed assessment, and preserves waits through pause
and reconstruction. It reuses the existing Goal coordinator, preparation, Work and native controls.
Synthetic data only; no model or company-account contacts, and frontend testing remains deferred.

**Native acceptance is complete.** The final four-worker
[source-bound gate](../../artifacts/goal-next-execution-implementation-20261115/core-v4/proof.json)
passes all 322 cases with zero failures, errors or skips; the current native proof consumer accepts
it after completion. [JUnit](../../artifacts/goal-next-execution-implementation-20261115/core-v4/junit.xml)
records the selected interactions, including captured 18→18→0, exact approvals, paused-event
continuation and cold replay. [Final preservation](../../artifacts/goal-next-execution-implementation-20261115/preservation.json)
passes. This qualifies controlled native mechanics; actual-model semantic progress remains unverified.

## Requirement → affected paths → native proof

| Requirement | Implementation and affected boundaries | Executed native acceptance |
|---|---|---|
| An advertised choice must be executable under current authority | Host offer, full/bounded provider wire, native Next admission and handoff share eligibility. `managed_goal_ids` identifies eligible independently admitted children. New/unmanaged child Goals, unavailable oneoff/Decision routes and implied existing-Work resume are excluded. Saved operational reads remain Actions; factual inquiry reuse preserves its own route. | Offer/wire/admission correction and complete composed history pass. |
| Saved selection cannot widen a frozen pursuit grant | `src/fyralis/app/capability_execution.py` disclosure and current/historical preparation intersect templates, leaf tools and resources with the original grant; handoff/dispatch retain current rechecks. | Expanded candidate controls, out-of-grant denial, explicit in-grant correction and native completion pass. |
| Managed dependencies cannot form cycles | The existing native transaction serializes dependency check and adoption. Child status/current authority are rechecked; a blocked child exposes its reason without parent-driven execution. | Host offer cases and concurrent opposing-adoption correction pass. |
| A completed assessment gives its own bounded correction | `next_revision` separates one automatic Next correction per assessment from durable `attempt` identity. Resume, polling, replay and pause cannot replenish it; legacy missing fields retain former policy. | Recovery/history controls and captured multi-assessment journey pass. |
| Pause preserves the pending interaction | `paused_from_status` overlays active/waiting/attention state. Resume restores reasons, correlation, feedback and destinations; commandless native Decision/child waits reconstruct from adopted intent. Newly emitted waits are validated before persistence. | Declared wait preservation/continuation and the combined gate pass. |

The [approved audit/plan](../plans/goal-next-execution-contract-20261115.md) retains the exact N1–N14
acceptance requirements and original findings. Runtime changes are in the existing Goal offer,
provider/admission, preparation, pursuit and store paths; the public contract snapshot includes
the three additive fields. No SQL migration, scheduler, recursive child executor, new planner or
Question execution contract was added. Standalone advisory adoption remains broader than execution.
[Final scope review](../../artifacts/goal-next-execution-implementation-20261115/scope-closeout.json)
confirms planned runtime, qualifier-selection, snapshot and test changes with no active concurrency,
SQL migration, configuration or feature-flag change.

## Executed focused checks

[Offer](../../artifacts/goal-next-execution-implementation-20261115/offer/focused-v2.xml): 60 pass.
Recovery: [controls](../../artifacts/goal-next-execution-implementation-20261115/recovery/controls-after-v1.xml),
[history](../../artifacts/goal-next-execution-implementation-20261115/recovery/history-after-v1.xml)
and [legacy counters](../../artifacts/goal-next-execution-implementation-20261115/recovery/legacy-counters-after-v1.xml): 9 pass.
[Host offer](../../artifacts/goal-next-execution-implementation-20261115/host-after.xml): 2 pass;
[concurrent adoption](../../artifacts/goal-next-execution-implementation-20261115/host-concurrent-v2.xml): 1 pass.
[Scope correction/completion](../../artifacts/goal-next-execution-implementation-20261115/scope/corrected-selection-final.log)
and [authority/legacy preparation](../../artifacts/goal-next-execution-implementation-20261115/scope/authority-and-legacy.log) pass.
[Partial effects](../../artifacts/goal-next-execution-implementation-20261115/matrix/partial-green-junit.xml)
and [inquiry reuse](../../artifacts/goal-next-execution-implementation-20261115/matrix/reuse-junit.xml) pass.
[Expanded saved candidates](../../artifacts/goal-next-execution-implementation-20261115/host-candidates-v3.xml),
[composed 18→18→0 with paused exact approval](../../artifacts/goal-next-execution-implementation-20261115/matrix/paused-work-composed-junit.xml),
[paused empty choices](../../artifacts/goal-next-execution-implementation-20261115/matrix/paused-empty-junit.xml),
[native owner](../../artifacts/goal-next-execution-implementation-20261115/recovery/paused-owner-native-v1.xml),
[native child](../../artifacts/goal-next-execution-implementation-20261115/recovery/paused-child-native-v1.xml)
and [observation](../../artifacts/goal-next-execution-implementation-20261115/matrix/observation-paused-junit.xml)
continuations pass. Type checks are [clean for eight source files](../../artifacts/goal-next-execution-implementation-20261115/types-final-v3.log);
[scoped lint](../../artifacts/goal-next-execution-implementation-20261115/lint.log) and the
[four contract/matrix tripwires](../../artifacts/goal-next-execution-implementation-20261115/matrix-tripwire.xml) pass.
[Exact reply-origin correlation](../../artifacts/goal-next-execution-implementation-20261115/n10-correlation.xml)
passes for actor, conversation, thread and reply ID. The qualifier retains its original four workers;
[success/failure cleanup controls](../../artifacts/goal-next-execution-implementation-20261115/four-shard-cleanup.xml) both pass.

| Plan gate | Native acceptance classification — all selected cases pass in the final gate |
|---|---|
| N1 | Offer variants, positive handoffs and retained route coverage pass. |
| N2 | Provider/native eligibility feedback and explicit corrected release pass; composed native completion passes. |
| N3 | Template, current binding, leaf tool/resource and nested scope controls plus corrected completion pass. |
| N4 | Exact captured history closes 18→18→0 with two approvals, original constraints, verification continuity and cold replay. |
| N5 | Earlier correction and ordinary failure-resume histories preserve a later assessment's correction. |
| N6 | Same-assessment bounds, explicit recovery and legacy correction counters pass. |
| N7 | Work, owner, child, observation and both empty-result waits survive pause/reconstruction and native wake. Legacy `goal` is historical intent restoration; new managed adoption uses `reused_goal`. |
| N8 | Attention/feedback/counter preservation and retained authority/capacity/unknown guards pass. |
| N9 | Managed-child eligibility, serialized opposing adoption, blocked reason and paused child closure pass. |
| N10 | Exact actor/conversation/thread/reply-ID origin consumers, governed communication and approval cases pass. |
| N11 | N4 verifies original ID/body/time/cohort across assessments; retained achievement/attribution cases pass. |
| N12 | Existing-Work metadata containment, same adopted Work continuation and partial-effect replan/completion pass. |
| N13 | Legacy shape/counters, native commandless wait restoration and cold/terminal replay pass. Full-host committed-effect recovery passes isolated and in the final four-worker gate. |
| N14 | Enum/wait/option classification and retained assertion targets pass the completeness tripwire; this is not exhaustive semantic reliability. |

Before-fail and intermediate failure receipts remain in the
[versioned bundle](../../artifacts/goal-next-execution-implementation-20261115). These controlled
native checks prove their exercised interactions; they do not qualify autonomous semantic choices.
An N3 control found missing current leaf tools raised `ValueError` past candidate disclosure.
`CapabilityExecutionService.options` now excludes those candidates alongside `PermissionError`;
expanded candidate verification passes, with the original failure retained.
`core-v1` stopped because an old factual-component fixture omitted `inquiry_authorizer`, before its
saved-writer assertion. It formerly only released a Question; factual execution now requires that
native prerequisite. Explicit fixture authority passes the
[focused case](../../artifacts/goal-next-execution-implementation-20261115/factual-component-fixture.xml).
A targeted producer scan interrupted `core-v2` before a full run: the undetermined-information
fixture had the same omission, reproduced as
[`semantic_repair_exhausted`](../../artifacts/goal-next-execution-implementation-20261115/factual-authority-attribution-before.xml).
Both `install_world` setups are now explicit; other causal/requester and owner/child producers
already supplied authority. [Two focused controls](../../artifacts/goal-next-execution-implementation-20261115/factual-authority-after.xml)
pass, including authorized/unauthorized/absent-oneoff host offers. Runtime authority was unchanged.

Interrupted shards used native teardown. One `core-v1` DB awaited a closing client, then fresh
OID 663664517/client checks and [retirement](../../artifacts/goal-next-execution-implementation-20261115/core-v1/retirement.json)
confirmed absence. [Five `core-v2` fixture DBs](../../artifacts/goal-next-execution-implementation-20261115/core-v2/retirement.json)
were likewise retired after exact OID/zero-client checks. Failed receipts remain intact.

The eight-worker `core-v3` experiment hit the existing full-host recovery subprocess's 360-second
timeout after its preceding assertions passed. The same recovery then
[passed in isolation](../../artifacts/goal-next-execution-implementation-20261115/full-host-recovery-isolated.xml)
and in the final four-worker `core-v4` gate. The qualifier and worker-count assertions were restored
to their original four-worker configuration; no active parallelism change remains. The experiment's
one owned DB was [retired after fresh OID 663868671/zero-client checks](../../artifacts/goal-next-execution-implementation-20261115/core-v3/retirement.json).
Runtime budgets and trial policy are unchanged. Final combined native acceptance passes.
The rerunnable [source-bound qualifier](../../scripts/qualify_goal_work_loop.py) selects the
maintained contract, host, scope, recovery and matrix coverage alongside retained native controls.

## Cleanup and remaining claims

The baseline protects 41 original database name/OID identities, 3,661 historical files and all 105
known charges. Every allowance remains closed, including 18 requests/763s/22 tools, 12/895s/22 and
5/550s/21. [Final preservation](../../artifacts/goal-next-execution-implementation-20261115/preservation.json)
matches every original name/OID and every protected file byte-for-byte, with no extra/missing DB,
changed/missing file or held-checkpoint client. All owned native fixture DBs are retired. Free space:
17,908,875,264 bytes. No model requests were authorized or spent. Passing proof grants no spending
or continuation.

Retired for new admissions: unconditional execution offers, pursuit-wide Next correction eligibility,
destructive pause/resume and implied existing-Work resume. Deliberately retained: historical readers,
legacy serialized shape/correction policy, native exact approvals, source custody and unknown-effect/
usage holds. Compatibility owner is the coordinator/store; remove legacy execution fallback only
when no resumable legacy admission remains or it stays under a pinned archived runtime. Do not
migrate a held record or reopen its allowance for cleanup.

Actual-model route choice, evidence interpretation and eventual business progress remain unverified
for this repair. Goal achievement still requires a current native achieved assessment; completed
Work, child closure or no Next cannot substitute. Causal attribution remains separate. Frontend,
real-person communication and company-connected production operation remain unverified/deferred.
