# Goal-to-Work end-to-end audit

2026-11-19

A person should be able to delegate a Goal, return to the original Work link, and see either a verified outcome or precisely what is needed to proceed. That requires the system to preserve three things across every handoff. It needs the condition that proves success, the evidence and authority required for the next action, and whoever or whatever can make that action ready.

Five new failures reproduced in controlled runs. The earlier real-model Alpen stall is a sixth case with the same handoff problem. The most consequential failures let the system close a Goal despite contrary evidence or publish an approved statement after its basis changes. Both produced a normal-looking completion record.

## Findings

### 1. A valid citation can support a false Goal closure

**Observed.** The Goal required conversion of at least 25%. The current CRM original measured 18%. I injected a typed assessment that cited that measurement accurately and then claimed it met the target. The native closure journal closed the Goal and the original assignment reported **Achieved**. The controlled model's ordinary assessment classified the same measurement as below target. There were zero tool effects.

**Cause.** Closure pins the current Goal, assessment, evidence, and owner authority. Its independent-evidence check requires a cited observation outside the Goal's own intent. For the normal pursuit path tested here, it accepts the model's judgment about what that observation proves. A source can be authentic and current while establishing the opposite conclusion.

**Why previous proof missed it.** The rejection case offered approvals and a draft as proof. The corrective case supplied a measurement above target. Both tests pass. Neither case supplies a genuine measurement below target with an erroneous typed verdict.

**Acceptance condition.** When a Goal has an executable success condition, evaluate it against the measured value, population, and scope. The 18% case must stay open and the matching 26% case must close on the same link. For judgment-based Goals, preserve the judgment, the supporting observations, contradictions, and any review required by the Goal's mandate. A syntactically valid verdict or citation alone cannot settle a known contradiction.

[Controlled readback](../../artifacts/goal-work-boundary-audit-20261119/false-achievement.json) · [Closure fence](../../src/fyralis/app/goal_pursuit_closure.py#L72) · [Existing approval-only rejection and measured recovery](../../tests/product/test_goal_work_boundary_recovery.py#L141)

### 2. A live fact loses its freshness requirement between Work items

**Observed.** One Work item verified a live source saying “All clear.” The next Work item received the production Goal receipt as an original input and proposed those exact words. After exact approval, the source changed to “Stop launch.” The publisher still sent “All clear,” and an independent read of the saved message verified that it had been delivered. The second Work item completed. The live source was read once in total.

**Cause.** The Goal publishes the first Work's result as an immutable event. The imported input's currentness check verifies that this event is still the accessible ledger head. Write-time rechecks enumerate live invocations in the current Work item, so the provider observation embedded in an imported receipt is absent from that list. Approval pins the exact text and input bytes. The post-write read proves delivery. Each control is doing a different job, and no control here refreshes the fact the message depends on.

**Why previous proof missed it.** The Wave 7 controlled pilot read the alarm and used it for publication inside one Work item. Its post-approval drift check worked. The actual model split the job across Work items and stopped before any publication. Neither run exercised the moved fact followed by a write from another Work item.

**Acceptance condition.** Carry the authorized live source identity and its recheck obligation with the result when it becomes an input to another Work item. A changed or unverifiable live prerequisite must block the unsent write. Re-read the scoped source, carry the corrected proposal through fresh approval, and verify the corrected effect once. Preserve the historical receipt and allow exact readback to settle effects already sent. This probe exercises the native receipt producer, original-input codec and current-head check, approval, action journal, and verifier. The prior Next selection was injected, so it does not establish autonomous planning of this exact case.

[Controlled readback](../../artifacts/goal-work-boundary-audit-20261119/cross-work-freshness.json) · [Receipt publication](../../src/fyralis/app/goal_work.py#L673) · [Imported input check](../../src/fyralis/app/goal_pursuit.py#L1024) · [Local recheck](../../src/fyralis/execution/service.py#L1234) · [Same-Work positive control](../../artifacts/alpen-partner-launch-live-20261119/probe/result.json)

### 3. Outcome assessment can park an obligation that Fyralis still owns

**Observed in the earlier real run.** Three Alpen Work items finished. The last asked Mina a question and verified her reply. The outcome assessor accepted the reply as helpful, then requested observation because publication and approvals were outstanding. The coordinator put the original assignment in **Waiting for new evidence**. The remaining work was to prepare the publications and ask for exact approval. Neither publication was attempted.

**Sibling reproduced today.** A completed Work item contained one rejected Ramp read and its successful retry. It had only a read tool binding. The coordinator classified it outside its completed read-only path because the historical rejection remained in the results. This proves the classifier makes the same mistake on recovered reads. That probe stops at the classifier and makes no claim that a live model would choose the same assessment disposition.

**Cause.** The observation transition uses both the model's attribution disposition and a binary test over low-level tool results. An outbound question counts as a write. An earlier rejected read is sufficient to fail the read-only test. Neither tells the coordinator whether the information task is settled, which obligation remains, or who can advance it. The Wave 7 simulator also gave the outbound message a startup-relative timestamp. That limited causal credit for the send, even though the late reply was valid. The missing publication still required Fyralis to act.

**Why previous proof missed it.** Earlier tests used clean read-only Work, genuine post-effect observation, or one large workflow where the later publication was already a step. The relevant combination is a settled information intervention, open attribution, and another actionable obligation owned by Fyralis.

**Acceptance condition.** Resume planning after the information obligation settles if admitted work can progress. Persist observation waits only with the specific external condition and valid wake path. Include both a correlated Slack response and a recovered 429 read in the transition test. Keep the positive case where a genuinely external business result warrants waiting.

[Real-model blocked outcome](../../artifacts/alpen-partner-launch-live-20261119/live/blocked.json) · [Retry and Goal classifier probe](../../artifacts/goal-work-boundary-audit-20261119/retry.json) · [Outcome transition and classifier](../../src/fyralis/app/goal_pursuit.py#L2384)

### 4. One external wait can block progress on an independent external job

**Observed.** From the expanded Alpen Goal, controlled decisions authored a new Work plan. The job registered both a Drive packet export and a Slack question. I made the export complete while Slack was pending. Two worker polls over 72 simulated seconds made zero export status requests. A correlated reply from Mina arrived, and the worker checked and recorded that same completed export on the same Work item. No launch publication was made.

**Cause.** A deferred job is recorded on its step, yet its eligibility depends on the assignment's singular active wait. When that wait belongs to Slack, the export is ineligible. I also confirmed that the automatic Slack poll receipt reached the Work journal without a step binding. The reply could still wake the assignment through its dedicated evidence input. A typed dependent operation that specifically requires a thread-read step needs a step-bound read.

**Why previous proof missed it.** Each individual wake mechanism worked. The passing full rehearsal finished the export before the Slack wait had to coexist with it. Prior authoring receipts also show why a scripted model may make an extra explicit read to satisfy the typed dependency.

**Acceptance condition.** Make each existing external obligation independently eligible within the assignment's current pause, deadline, authority, and budget. Verify both arrival orders and a cold restart. Satisfy a typed dependency only when the native receipt identifies that exact step and successfully checks the result. An empty poll leaves the reply obligation open.

[Native replay on the original assignment](../../artifacts/goal-work-boundary-audit-20261119/overlap-verified/overlapping-waits.json) · [Deferred eligibility](../../src/fyralis/app/work_deferred.py#L123) · [Slack poll settlement](../../src/fyralis/app/work_replies.py#L395) · [Typed dependency reader](../../src/fyralis/execution/runner.py#L81)

### 5. Provider backoff protects the provider while consuming the assignment's model allowance

**Observed.** The only available read returned a 17-second Ramp backoff. Two early worker polls spent both remaining model decisions on the same ineligible retry. They made no extra provider request. At second 17 the original Work link reported **Needs attention** for model allowance exhaustion. The control with the same three-call allowance and its second poll at second 17 read the provider successfully and completed.

**Cause.** Work enters the runnable set and reserves a model call before checking whether the selected invocation can dispatch. Until the timestamp is reached, the tool guard rejects the attempt and returns generic correction feedback while leaving Work runnable.

**Why previous proof missed it.** Earlier tests verified that serial and parallel early retries made no provider request. They advanced the clock manually and provided enough model headroom. They did not test whether the normal scheduler could exhaust the allowance before a dispatch opportunity.

**Acceptance condition.** Keep known throttled steps ineligible until their recorded time. If no useful step can advance, persist a bounded timed wake before reserving another model call. Verify that independent ready work still runs and that a cold worker preserves both the retry time and unchanged allowance before it arrives.

[Same-budget comparison](../../artifacts/goal-work-boundary-audit-20261119/retry.json) · [Model reservation](../../src/fyralis/execution/service.py#L1137) · [Tool retry check](../../src/fyralis/execution/runner.py#L268)

### 6. Revoked execution authority can look like a job that is merely queued

**Observed.** An authorized Work reader opened the original link after the Work's execution grant was revoked. Three worker polls made zero model or provider calls. The link still reported the identical **Queued** frame and version. Restoring the grant allowed the same Work to finish.

**Cause.** The worker drops the permission denial on its way from the execution guard to the scheduled state. There is no progress transition for this denial. Goal maintenance also skips permission failures while monitoring active Work, so the same failure can stop propagation across that boundary.

**Why previous proof missed it.** Revocation tests focused on stopping effects and withholding inaccessible data. A zero-dispatch result satisfies those safety checks without telling a still-authorized assignment reader why progress stopped.

**Acceptance condition.** Give an authorized reader a safe execution blocker and the restoration action without exposing revoked inputs. Prove denial, no spending or egress during the denial, and continuation on the original link under restored authority. Human pauses and unauthorized readers retain their existing protections.

[Controlled readback](../../artifacts/goal-work-boundary-audit-20261119/access-loss.json) · [Work scheduler](../../src/fyralis/execution/worker.py#L25) · [Pursuit maintenance](../../src/fyralis/app/goal_pursuit.py#L2904)

## Coverage across the lifecycle

| Boundary | What the current evidence establishes | Gap to qualify |
| --- | --- | --- |
| Ask and expanded Goal → admitted outcome | An expanded-Goal request issues a stable assignment through the normal route. The quote-only control could not start a pursuit. Earlier native proof covers changed instructions and explicit steering on the original identity. | Combine a changed Goal version, concurrent delegation and a pending approval. Check which immutable intent and exact action survive. |
| Goal → assess, Next and authoring | The planner can use admitted originals and compile typed handoffs. The initial Wave 7 Drive export handoff failed because the actual provider revision was inside an open JSON object. The pilot adapter exposed a declared revision field and the controlled plan compiled. | A provider call passing its round trip is insufficient. Test that every field required for a supported composition is selectable, typed, and usable in the downstream operation without manual re-entry. Cover partial reads and schema changes during recovery. |
| Work → step execution, waiting and correction | The independent deferred job and its exact handle survived a cold worker in the positive control. Backoff and coexistence failures in this audit show why per-tool success leaves a scheduler gap. | Interleave partial parallel success, simultaneous external results and worker interruption. Prove one execution of each ready operation under the same limits and preserved pause. |
| Exact approval → action journal → independent readback | Existing tests confirm exact approval and reconciliation without resending after a lost reply. Earlier native and model pilots proved shared publication for supported bindings. This audit reproduces stale imported evidence despite exact approval and verified delivery. | Compose old evidence, conflicting fresh evidence, credential revocation, two assignments, and lost acknowledgment. Check the exact approved effect and provider scope across all retries. |
| Work completion → business Goal closure | Approval or a generated draft alone cannot close a Goal. A current independent measurement above target can. This audit demonstrates the remaining semantic error path with a genuine below-target observation. | Test incomplete coverage, contrary observations, and mutable evidence taken before the last effect. Verify each admitted criterion with the source and revision that support it. |
| History and status → original Work link | Cold HTTP readbacks preserved assignment identity. The earlier browser displayed the observation wait consistently with the stored state. This audit shows two cases where the saved state lacks the actual reason for inactivity. | Test named wake conditions and safe access blockers through the product, and exercise the original link across repeated recovery, authority changes and history limits. |
| Bounded evidence → assessment and completion | An earlier Wave 7 controlled run blocked on a 96,814-character mandatory assessment packet against a 59,488-character shared limit. The rehearsal needed a larger configured input allowance. Current code also caps mandatory originals at 32 while retaining effect and approval history. | This audit did not reproduce the distinct 32-original limit. Prove a longer multi-intervention run can keep authoritative proof and historical receipts available without replaying all their bytes into every assessment. |

[Prior path map](./goal-work-path-coverage-20261118.md) · [Provider and lifecycle contract](../plans/work-tool-integration-lifecycle-20261119.md) · [Drive authoring failure](../../artifacts/alpen-partner-launch-live-20261119/probe-05/failure.json) · [Mandatory packet failure](../../artifacts/alpen-partner-launch-live-20261119/probe-10/failure.json) · [Original browser readback](../../artifacts/alpen-partner-launch-live-20261119/live/browser-readback.json)

## System-level correction

1. **Preserve what proves success.** Carry admitted criteria to closure. Separate observed values, the semantic verdict, and the dispatch and approval receipts. Use executable checks for conditions where the inputs and rule are available. Record which evidence actually supports each judgment-based condition.
2. **Preserve why an action is ready.** Carry the existing source identity, account, resource, and freshness obligation from producer to consumer. Recheck that basis within existing action guards. Keep immutable history available and keep the tool that observes a business state distinct from the tool that verifies a publication.
3. **Preserve what will advance each unfinished step.** Extend the existing saved wait and readiness checks to cover concurrent external results, timed backoff, and loss of execution authority. The scheduler should derive whether it can take useful action before it budgets a model decision. Expose the same reason and ownership on the original Work link.

The existing action journal, canonical Goal publication, and assignment identity are the boundaries to extend. The smallest proof for each correction is a native failure case followed through to safe recovery. After those pass, a bounded fresh Alpen run should let the model split the work naturally, overlap waiting conditions, revise a changed evidence basis, get exact approval, and close only when the business criteria are satisfied.

## Proof and limits

The new tests use isolated PostgreSQL databases, simulated providers, and controlled decisions. Four focused tests reproduced false closure, stale dispatch, retry exhaustion with a successful timing control, and silent grant loss with successful restoration. A separate expanded-Goal replay reproduced the overlapping wait and its positive control. Five existing targeted tests passed across ten parameterized cases for quoted instructions, approval-only closure rejection and measured recovery, preservation of a human pause, exact readback after an uncertain send, and a cold deferred-job wake. These are evidence about native contracts and scheduling. They establish no live failure frequency and no production qualification.

The audit changed no Fyralis runtime or existing run state. It incurred zero paid model contacts and no writes to external accounts. The fresh rehearsal databases were new databases migrated from an empty state. Test fixtures retired their owned databases, and the two Alpen-shaped probes checked OID and clients and recorded retirement. Existing usage and holds were outside the audit's write paths.

[Audit tests](../../artifacts/goal-work-boundary-audit-20261119/test_work_boundaries.py) · [Expanded Goal replay](../../artifacts/goal-work-boundary-audit-20261119/overlapping_waits.py) · [Focused test output](../../artifacts/goal-work-boundary-audit-20261119/controlled-tests.txt) · [Existing controls](../../artifacts/goal-work-boundary-audit-20261119/existing-controls.txt) · [Rehearsal database retirement](../../artifacts/goal-work-boundary-audit-20261119/overlap-verified/retired.json)
