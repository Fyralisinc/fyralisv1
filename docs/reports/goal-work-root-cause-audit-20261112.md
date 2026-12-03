# Goal-to-Work: end-to-end failure investigation — 2026-11-12

The recurring cause is incomplete agreement between stages, compounded by testing a different
control loop from the one used in paid trials. Native guards usually reject the right thing, but
the producer, correction path or trial runner does not always know how to complete the permitted
interaction. Several actual failures are product integration defects; the latest failure is in the
trial runner. These should not be collapsed into either “the model cannot work” or “the core is done.”

The verification approach was too fragmented. A successful scripted native journey was used as a
prerequisite for a separately authored trial runner whose approval continuation had not been tested.
Source hashes identify the code used; they do not prove the behavior of an unexercised runner.

This audit changes no runtime, existing test, schema, permission, model policy or frontend. Four
provider-free diagnostic probes reproduce defects; one additionally proves successful continuation
of the same native job. Passing diagnostic tests here means the findings were reproduced, not that
the defects were repaired. No model/provider or company-account requests were made.

## What the evidence establishes

The intended path is: abstract Goal → current assessment/Gap → useful Next → workflow/preparation →
native Work → exact permission if required → effects/readback → outcome observation → reassessment
→ canonical Goal closure, or another bounded intervention. The Goal remains the desired business
outcome; the operating steps are derived beneath it.

| Boundary | Current evidence | Remaining limit |
|---|---|---|
| Ask inside a selected Goal → pursuit | Current Conversation routes explicit complete_goal through prepare_goal=start_pursuit; scripted native admission/reuse is gated | Recent actual trials call start_pursuit directly, so they do not qualify real-model Ask interpretation or browser entry |
| Assessment → Next | Latest actual model recognizes18/100 failures and selects queue remediation with approval | One synthetic case; general semantic quality is not established |
| Next → workflow → Work | Actual source-reference admission, one compiler correction and Work launch pass in the latest trial | Correction continuity and other binding paths have gaps below |
| Exact approval | Latest actual trial creates Bob's scoped Decision and commits the simulated exact-action approval | Real-person notification/delivery is not exercised |
| Approval → execution → reassessment/closure | The unchanged native worker completes the same synthetic job in this audit with scripted semantic choices | The actual-model run stops at its runner assertion before a write; no autonomous completion claim |
| Canonical closure/recovery | Current131-check native proof includes measured results, authority, pause/currentness, lost-response and cold-read controls | Semantic judgment still requires actual-model qualification |
| Frontend and company operation | Backend pursuit routes and TypeScript projection exist; source inspection only | Pursuit fields have no active web consumer beyond model declarations; frontend is explicitly deferred. Company accounts remain disconnected |

Older Work-only proof includes real-model method reuse and one small model-authored WAT patch with
executed behavioral tests. That proves useful execution components, not the new abstract-Goal loop.
The earlier whole-Goal Work job and its45/46-call cohort are separate historical paths; they are not
a successful new-pursuit trial or additional capacity for the recent25-charge cohort.

## Failure history: different symptoms, a shared boundary problem

| Incident | What failed | Interpretation/current position |
|---|---|---|
| Work provider rejected oneOf schema | Native schema dialect was not translated to provider-supported wire format | Historical adapter defect repaired; unrelated to whether the model can author a patch |
| Earlier whole-Goal completion | Approval scope, important originals and original Goal intent were missing from the assessor's bounded packet; generated reports acquired apparent acceptance authority | Genuine custody/protocol gaps; native repairs exist, historical live completion remains unclaimed |
| First fresh Goal assessment | Undated18% baseline was presented as current | Fixture defect; the model correctly requested a dated comparable measurement |
| Corrected conversion case | Factual discovery was adopted as a child Goal | Next/handoff purpose mismatch; current unmanaged-child correction and Question paths are implemented |
| Onboarding Next | Inquiry-as-Action rejection became generic invalid_shape | Adapter feedback loss; typed static Next-rule forwarding repaired |
| Approval-planning trial | Next treated native approval as prior approval evidence and emitted an executing Action without an expectation | Advisory/execution and approval-route mismatch repaired; latest actual Next crosses it |
| Source-reference trial | Outcome mismatch was corrected, then an invented instruction source ID was rejected | Issued-source guidance/feedback repaired; serial feedback and correction continuity remain broader issues |
| Latest12-request trial | Work approved/resumed, but the runner asserted a wait must still exist | Runner defect independently reproduced; no write or actual-model reassessment occurred |

Recent actual-model accounting remains25 known charges, with5 requests/652 seconds/26 tools closed.
No older charge, unknown-usage exception, human pause or allowance was reopened by this audit.

## Confirmed current findings

### F1 — P1: The paid runner is not the runner proven by the native gate

The current native causal journey checks whether the current Work frame still has an approval
wait. The paid runner instead unconditionally asserts frame.wait.native_decision_id whenever the
pursuit snapshot says waiting/work. These are separate durable records, updated on separate worker
steps; they are not an atomic combined state.

The saved latest trace is exact: Workv9/v10 waits on Bob's Decision; the Decision commits; Workv11
becomes queued/tool_reserved and clears wait; the pursuit still holds its earlier wait until its
next worker poll. The runner asserts before that poll. The normal coordinator explicitly checks
the changed Work version and wakes the pursuit. No authority bypass or provider failure caused it.

The audit invokes the unchanged paid runner's actual run() function against fresh native services
with scripted models. It reproduces that assertion, then continues the same pursuit with the
existing worker and optional current-wait handling. Failures measure18→18→0, both configuration
writes execute, the canonical Goal closes and terminal polling does not repeat effects. No runtime
fix or paid call is used. This establishes the runner cause for this synthetic transition; it does
not prove that the next actual-model decision will be correct.

The131-check gate selects native journeys and hashes src/tests/scripts. The trial runner lives in
artifacts and is not selected/imported by that gate. Its separate preparation hashes the driver but
only exercises construction/bounds/cold read, not run() through approval. That is the proof gap.

Paths: [paid assertion](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/artifacts/goal-work-source-handoff-20261112/trial-12/model_trial.py:160),
[native wake](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/goal_pursuit.py:2103),
[gate targets](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/scripts/qualify_goal_work_loop.py:21).
Evidence: [same-job diagnostic](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/artifacts/goal-work-investigation-20261112/runner-resume.json).

### F2 — P1: Workflow correction does not receive the rejected workflow

The authoring request has current_draft and its guidance says to correct that draft while preserving
unrelated nuances. Ordinary workflow authoring supplies it. Goal pursuit never sets it. Captured
paid proposal_intent receipts in both the source-failure and latest trials show current_draft=null
on the corrected request, with a new draft ID and error text. Each authoring contact uses a fresh
structured-stage invocation; the previous output is not included in that request.

Consequently a correction is a fresh reconstruction, not a bounded edit of the rejected proposal.
The old source-failure correction changed instruction aliases and renamed the read step while
fixing outcome text. The latest correction succeeded, so this is not proof every reconstruction
fails. It is a verified continuity gap that increases opportunities for unrelated regressions.
Passing a prior draft requires preserving its immutable receipt while issuing the new native
identity correctly; simply attaching the old draft would violate the current identity validator.

Paths: [pursuit request](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/goal_pursuit.py:852),
[existing typed field](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/providers/workflow_authoring.py:62).
Evidence: [actual correction packets](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/artifacts/goal-work-investigation-20261112/correction-continuity.json).

### F3 — P1: Validation reveals correctable errors sequentially, with only one automatic correction

The source patch now reports outcome and source violations together. It still raises before pure
workflow compilation. A draft can therefore fix those errors on its only correction and only then
learn that a material rule is unsupported or unchecked. Identity/type failures need their own safe
handling, but a typed draft's independent pure contract checks need not conceal one another.

This is not hypothetical history: replaying the original failed paid draft through the current pure
compiler reveals unsupported_rule and unchecked_rule for its business-result rule, in addition to
the already-recorded outcome/source errors. Those compiler errors were unavailable to that first
correction. The latest first draft repeats the business-threshold mistake and its single correction
succeeds. The current serial ordering remains a code-confirmed gap, not a newly executed complete
combined-error native scenario.

There is a semantic ambiguity underneath it: “execute and measure this intervention” does not mean
“guarantee the parent business target.” The request contains both Goal and Next, while generic
workflow guidance demands verification of every material rule and mentions acknowledged unsupported
gaps that the compiler nevertheless rejects. Goal hypotheses belong to observation/reassessment;
Work's operating obligations need their own trusted checks. The compiler is right to refuse an
unverifiable guarantee. Increasing retries or weakening checks would hide the issue.

Paths: [early raise before compiler](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/goal_pursuit.py:977),
[unsupported-rule rejection](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/execution/workflow_authoring.py:729).
Evidence: [saved-draft pure compiler replay](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/artifacts/goal-work-investigation-20261112/serial-validation.json).

### F4 — P1: Settled input-binding errors are still confused with unknown contacts

Proposal correction was repaired, but the adjacent binder has a separate lifecycle. It stores
binding_intent, calls the model, then stores binding_result. A known, settled malformed response
leaves the intent without a result. Resume then calls that “an unsettled contact” merely because
the intent exists, even though allowance.unsettled is empty. It never contacts the corrected binder.
The failure is classified execution with no correction recovery.

A native probe reproduces the settled exception, explicit resume and false-unsettled message with
only one binder call. Explicit correct_preparation with valid workspace values then completes the
same accepted Work. Thus the current manual technical escape works; autonomous expected-error
correction does not. This is the same known-rejection-versus-unknown-contact family previously
repaired in proposal handling, missed in another model-producing path.

Path: [binder intent guard](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/goal_pursuit.py:1146).
Evidence: [native failure and successful manual correction](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/artifacts/goal-work-investigation-20261112/binding-recovery.json).

### F5 — P2: Capacity exhaustion is reported as stale Next/provider failure

With exactly one authorized scripted model request, the initial assessment completes and Next's
reservation is denied. No overspend occurs. The saved failure is stale_step/replan, with message
“Next did not release: provider_call_failed,” despite model_calls=model_limit=1 and no unknown usage.
Replanning does not supply capacity. This is a wrong diagnostic/recovery classification, not a
failure of the spending guard. The exception handler tests deadline/unknown usage but misses this
call-limit case after the underlying native denial was normalized at another boundary.

Paths: [reservation denial](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/execution/goal_pursuit_store.py:368),
[failure classification](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/goal_pursuit.py:1330).
Evidence: [native one-request witness](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/artifacts/goal-work-investigation-20261112/capacity-classification.json).

### F6 — P2: Original-source size limits disagree across authoring and Work

Evidence content has no corresponding64k maximum. Teaching examples permit64,000 characters.
The native WorkInput permits64,000 characters for the entire serialized original plus metadata.
A63,999-character valid original passes teaching-example construction, but the actual original_input
factory emits64,711 characters and fails WorkInput validation. Escaping can widen this difference.
There is no corresponding successful large-original read route selected by this factory.

This is an executed producer/consumer boundary witness, not a claim that a large-document full Goal
was run. It explains why tiny synthetic inputs do not cover real document handoffs. The repair should
choose a complete authorized read route or truthful bounded preparation feedback, not truncate the
original or enlarge every limit blindly. The separate16-original step bound similarly needs explicit
feasibility handling; no scale qualification was performed.

Paths: [teaching limit](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/providers/workflow_authoring.py:44),
[original wrapper](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/goal_pursuit.py:620),
[WorkInput limit](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/execution/contracts.py:376).
Evidence: [actual typed-construction witness](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/artifacts/goal-work-investigation-20261112/original-size-boundary.json).

### F7 — P1 trial infrastructure: Failure cleanup destroys the executable checkpoint

The trial exports selected native tables and unconditionally drops its database in finally, including
the latest state with an approved, queued, unexecuted action. The records are valuable evidence, but
the current runner has no import/restore path from that export into a supported native continuation.
The restart API expects the predecessor and related native state to exist in its database. The
next supported attempt therefore starts fresh and repeats assessment/planning unless a restoration
path is built. This made small leftover budgets unusable for a fresh full loop. It is a trial-continuity defect, not loss of production company data.

Future qualification should retain its single current working synthetic checkpoint when continuation
is intended, under explicit hold/remaining authority; retire it only after terminal completion or an
explicit disposition. Preserve receipts and recheck native OIDs/clients for retirement as before.
Do not create a backup copy for every phase or turn a preserved checkpoint into automatic permission.

Paths: [unconditional trial retirement](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/artifacts/goal-work-source-handoff-20261112/trial-12/model_trial.py:286),
[restart requires native predecessor](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/goal_pursuit.py:244).

## What is repaired, and what must stay protected

The earlier audit's missing normal transport composition, raw-tool orientation, original-source
custody, watched-change dispatch, wait expiry, per-pursuit isolation and achieved-response recovery
have current implementations and named native proof. They should not be presented as still missing.
The current code has one Work executor and a finite pursuit coordinator; replacing them with another
planner or agent framework is not supported by these failures.

Keep exact source/currentness checks, explicit person/tool/action authority, immutable receipts,
known-versus-unknown usage, human pauses and native completion predicates. An approval proves an
approval; a Work receipt proves the recorded effect; a current original observation supports the
Goal assessment. General semantic accuracy is not guaranteed by those mechanical controls.

## Why the effort kept taking so long

The latest paid attempt consumed4m08s and7 requests. The preceding fixed native refresh consumed
23m35s; its JUnit records total1,412.669 seconds. The three slowest lifecycle cases consume about
9m06s. Repeated full refreshes plus restarting fresh experiments dominated elapsed time. They
were useful mechanics checks but did not test the exact runner that subsequently failed.
The important improvement is proof relevance and retained continuation, not simply fewer checks.

## Smallest ordered closure plan

1. Use one tested trial-driving path. Reproduce both approval states with the exact paid runner,
   allow the native worker to handle already-resumed Work, and verify the same job reaches measured
   results, reassessment, closure and cold read. Bind this runner/probe to the native gate. Keep one
   current synthetic checkpoint on a repairable interruption; test that pausing/holding never spends.
2. Make correction a revision. Supply the rejected proposal and actionable applicable feedback,
   preserve original receipts/unchanged reviewed requirements, issue current IDs explicitly and
   distinguish the intervention's completion from its parent hypothesis. Collect independent pure
   contract/compiler findings together before the existing bounded correction; do not add retries.
3. Apply the known-error lifecycle to binding too. A settled malformed binding needs a revisioned
   correction; unknown dispatch/usage must remain blocked. Test both plus successful same-Work
   completion and the existing manual input correction. Propagate capacity denials to capacity
   recovery rather than provider/stale-work errors, with zero excess contact.
4. Align source handoffs before authoring spend. Validate the complete emitted packet or select an
   existing authorized full-content read route. Test the63,999-character witness positively, source
   revocation and intact originals. Treat count/size infeasibility as preparation feedback.
5. Only then run one explicitly authorized real-model core case on the exact tested runner. Pass
   requires actual configuration effect, exact approval, independent changed measurement, useful
   reassessment and canonical closure with durable readback. A partial boundary pass is partial.
   Native Ask entry, frontend, real people/accounts and broader reliability remain separate gates.

This report performs no implementation. Its proposed gates do not replenish the five
closed requests, reopen a prior pause or authorize company-account operations.

## Executed evidence and preservation

Four diagnostic probes ran: exact runner failure plus same-job native successful continuation;
settled binder failure/resume/manual correction; capacity classification; original packet size.
Saved-draft compiler replay and correction-packet inspection use original actual-model receipts.
All probes use local synthetic data and scripted semantic responses, never a paid provider.

The prior131-check source-bound proof is still current: src, migrations, scripts and existing tests
are unchanged. All25 recent charges and original request/response/usage/history hashes are unchanged;
5/652s/26 tools remain closed. All37 original database identities and authentication are unchanged;
fixture-owned probe databases were retired with their native fixture OID/client/absence checks.
Free space is16,306,061,312 bytes. Evidence is in
[the audit bundle](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/artifacts/goal-work-investigation-20261112/verification.json).
Current position/journey and a reusable lesson were updated. Decisions/TODO are unchanged: this audit
neither resolves an architectural choice nor records a newly agreed implementation deferral.
