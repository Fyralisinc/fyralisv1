# Goal-to-Work system audit — 2026-11-12

The failure is broader than Next misclassifying an information need as a child Goal. The current
loop can preserve authority and stop unsafe execution, but several ordinary interruptions have no
usable continuation. Normal application composition and source delivery also differ materially
from the successful scripted harness. The core is not yet qualified for autonomous Goal completion.

This is an audit, not an implementation. Runtime, schemas, migrations, frontend, account
configuration, closed model allowances and existing data were not changed. Inspection covered Goal
admission, assessment/Next, proposal/preparation, native Work, approvals, observations, canonical
closure, persistence/recovery, worker composition and the frontend's static consumers. No paid
model calls, company-account calls or browser testing were performed. These findings do not claim
an exhaustive audit of unrelated Learning, ingestion or every external connector.

The checkout was `codex/company-harness-20261023`, HEAD
`48b73198f638170cd516170805cf8aa2ed9c3643`, with substantial preexisting dirty work preserved.
Evidence is in [the audit bundle](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/artifacts/goal-work-system-audit-20261112).
The probes deliberately assert observed defects: a passing probe reproduces a problem; it does not
mean Work passed acceptance.

**1. P1 — Expected mistakes can leave an intervention permanently stuck. Reproduced.**

Requirement: a rejected, settled proposal or stale plan must have an explicit, bounded correction
path that preserves the Goal, authority, charges and any effects already performed.

Three native scenarios fail that requirement:

- A valid, sealed workflow draft paraphrases the exact intended outcome. Rejection is appropriate,
  but the result is already saved. Restoring the correct proposer and explicitly resuming replays
  the same rejected proposal without asking for a correction. The preparation-correction command
  cannot help because adoption has not produced a launch intent.
- Next proposes an owner choice without supported options/authority. Native acceptance correctly
  rejects it as `decision_requirements_missing`. Explicit resume retries the same frozen Next;
  the corrected model is never called. It does not create an unauthorized Decision.
- A real original source changes after Work admission. Execution correctly rejects the old basis.
  Supplying the new original and explicitly resuming still uses the old Step/Work/Next. No effect
  occurs, but the Goal cannot replan through the current public controls.

Affected paths: [_prepare_draft](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/goal_pursuit.py:592),
[handoff](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/goal_pursuit.py:650),
[resume](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/execution/goal_pursuit_store.py:218),
[source handoff and preparation correction](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/goal_pursuit.py:1163).
Receipts: [proposal correction](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/artifacts/goal-work-system-audit-20261112/authoring-correction.json),
[Next correction](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/artifacts/goal-work-system-audit-20261112/owner-choice-correction.json),
[stale intervention](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/artifacts/goal-work-system-audit-20261112/stale-intervention.json).

Smallest correction: distinguish recovery of an uncertain contact from revision of a known rejected
result. Permit an explicit new proposal/Next attempt; permit abandoning an unexecuted stale Step
and reassessing. Reconcile any existing effect before replacing a Step. Do not clear immutable
history, retry uncertain writes or silently increase capacity. The existing successful workspace
value correction is narrower and should remain intact.

Acceptance: each original mistaken request receives actionable feedback, is explicitly corrected
through native controls and completes; stale sources and unapproved effects still reject; completed
effects are not repeated. This successful correction remains unimplemented/unverified.

**2. P1 — A lost response can contradict a successfully committed Goal closure. Reproduced.**

Requirement: once canonical Goal closure and its pursuit receipt commit atomically, a response loss
must recover that terminal result.

The audit completes the actual native closure, then injects a lost response. The outer exception
handler preserves `paused`/`cancelled` but overwrites `achieved` with `needs_attention`. The canonical
Goal remains `closed/achieved` and the closure receipt is present. Resume then fails because the
Goal version/status changed. This is a committed-success recovery defect, not a model judgment.

Affected paths: [canonical close transaction](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/goal_pursuit_closure.py:80)
and [advance error handling](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/goal_pursuit.py:954).
[Executed receipt](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/artifacts/goal-work-system-audit-20261112/closure-response-loss.json).

Smallest correction: recover the committed terminal receipt before writing attention; never
downgrade achieved state after commit. Acceptance: lose the response after commit, reopen in a
fresh process, observe identical achieved Goal/pursuit and no second close or spend. The current
probe reproduces the first-process defect; post-fix cold-process recovery remains unverified.

**3. P1 — Wait states do not have a complete wake/expiry contract. Reproduced and statically traced.**

Requirement: every wait must identify what resolves it, how that change reaches the coordinator,
and what happens at expiry, without spending on unchanged inputs or reopening a human pause.

After `insufficient_context`, the coordinator waits as `no_supported_next`. The audit updates the
watched CRM original and runs the real change dispatcher/delivery, proving the saved assessment
generation is dirty. Repeated pursuit polls still do nothing. Advancing past the shared deadline
also leaves it waiting. Explicit source supply is a separate wake path; ordinary watched changes
are not connected for this wait.

Observation waits call router **delivery**, but the standalone company Work loop does not run
router **dispatch**. The existing GoalGapWorker owns that other half. Running the Work loop alone
therefore does not establish automatic source-change wakeups. Decision waits check an existing
pinned authority version; the coordinator has no replacement-Decision path after that authority is
superseded. The latter is statically traced, not an independently executed authority-rotation case.

Affected paths: [no-supported-Next transition](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/goal_pursuit.py:899),
[wait maintenance](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/goal_pursuit.py:1326),
[_observation_wake](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/goal_pursuit.py:1419),
[finite Work loop](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/scripts/company_work_preview.py:501).
[Executed dirty-source/expiry receipt](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/artifacts/goal-work-system-audit-20261112/no-next-wake.json).
[Observation routing probe](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/artifacts/goal-work-system-audit-20261112/observation-source-routing.json)
also observes idle Work polls followed by successful native change dispatch/delivery. Its fixture
normalizes the prior watch digest through a native store event; it is routing mechanics evidence,
not a complete autonomous observation/reassessment acceptance run.

Smallest correction: give the existing wait reasons explicit resolution/expiry transitions and
connect the existing change dispatcher to the actual finite host. Resolve changed Decisions only
under current human authority. Acceptance: fresh watched evidence wakes once; unchanged polls
spend zero; due time/expiry settles visibly; a human pause stays paused. These repairs are pending.

**4. P1 — Normal installation cannot execute the model loop used by the trial harness. Reproduced.**

Requirement: the supported application composition must install the same qualified physical
transport and proof check as the tested model path, under explicit spending authority.

Installation sets `provider_free=False` and `require_live_gate=None`. No normal `src/` or `scripts/`
composition assigns that callback. The live dispatcher correctly rejects contact without it.
Using the native installed coordinator without harness overrides stops the first assessment with
zero model calls. The custom trial manually supplies the missing wiring. Optional proposer and
trusted verifier installation is another explicit prerequisite, not an automatic capability.

Affected paths: [installation defaults](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/goal_pursuit.py:87),
[company composition](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/company_work_installation.py:663),
[dispatch gate](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/providers/pursuit_dispatch.py:79).
[Executed receipt](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/artifacts/goal-work-system-audit-20261112/normal-installation.json).

Smallest correction: provide one supported host composition for qualified transport, current
source-bound proof, explicit allowance, proposer and verifier profiles. Keep the default denial.
Acceptance: the normal application root traverses admission through reassessment against a local
fake physical endpoint; missing/stale proof and missing authority reject before any contact.
Production composition and real-company operation remain unqualified.

**5. P1 — Operational capability and original evidence do not follow the plan end to end. Static
contract gap; authoring request contents inspected in an executed native probe.**

Requirement: Next must know which authorized routes can be carried out; authoring and Work must
receive or be able to retrieve the original material necessary to carry them out.

`GoalNextContext` exposes saved execution references and Decision authorities, but no descriptions
of the raw tools/resources available for constructing one-off work. Those tools first appear after
Next has already chosen its intervention. The authoring request carries Goal/Next objects with
opaque citation handles and zero original examples. The pursuit's Work origin contains the Goal
record and recommendation JSON, not the underlying cited originals. Knowledge read tools are
optional under `knowledge_scopes`; the synthetic world does not install them. Finally, authoring
source validation admits the draft key and Goal support/operation IDs, rather than the released
assessment/Next originals as a complete issued source packet.

This does not prove every job lacks usable inputs: saved recipes or explicit tools can provide
them. It does show that assessment's possession of an original is not a guarantee that the
downstream author or worker can use it. It also limits planning over newly composed capabilities.

Affected paths: [Next context](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/goal_next.py:55),
[authoring request/source admission](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/goal_pursuit.py:573),
[Work origin](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/goal_pursuit.py:388),
[optional knowledge tools](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/company_work_installation.py:649).
[Captured request inventory](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/artifacts/goal-work-system-audit-20261112/authoring-context.json).

Smallest correction: carry a bounded, authorized operational orientation into Next and preserve
the exact original-source references/content or a proven read route through authoring and Work.
Reuse existing disclosure and Work input custody; do not add another company memory system.
Acceptance: use a fresh source containing a unique instruction omitted from Goal/Next prose;
the model must read it and produce the correct local result. Revocation/correction must propagate
through every consumer. That autonomous source-to-effect case is not currently qualified.

**6. P2 — One revoked Goal can abort the shared worker poll. Reproduced.**

Requirement: revocation must stop that pursuit without preventing unrelated admitted Work from
being scheduled.

The existing Work-row loop catches permission failures per item. Its subsequent
`maintain_pursuits` call does not: reading a now-inaccessible Goal raises before the worker reaches
its normal Work candidate execution. The native poll demonstrably raises `GoalGapDenied`.
The preview host catches the outer exception and retries later, so this is batch interruption and
availability loss, not proof of permanent starvation in every host.

Affected paths: [pursuit maintenance](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/goal_pursuit.py:1321),
[shared pre-poll hook](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/company_work_installation.py:879),
[worker scheduling](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/execution/worker.py:25).
[Executed receipt](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/artifacts/goal-work-system-audit-20261112/worker-revocation-isolation.json).

Smallest correction: contain expected access/lease failures per pursuit, retain the fair cursor,
and preserve current authorization checks. Acceptance: revoke one Goal while another Work is
queued; the first spends nothing and the second advances in the same bounded poll. The audit
reproduces interruption; successful two-job isolation remains unverified.

**7. P2 — There is no supported fresh-allowance/restart lifecycle for an unchanged Goal. Reproduced
limitation; automatic restart would violate the preserved authority rules.**

Requirement: an owner must be able to explicitly authorize a new bounded attempt without editing
the business Goal simply to escape an old execution record.

Admission returns the existing pursuit for the same Goal version, including after cancellation or
expiry. The database enforces that single row permanently. Resume correctly refuses to refill an
expired/exhausted allowance. Together these leave no native public path for a separately authorized
new attempt on the unchanged Goal. The custom model trial's continuation authority is not a
product-level renewal command.

Affected paths: [admission reuse](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/goal_pursuit.py:162),
[unique admission](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/migrations/tool_execution/012_goal_pursuits.sql:1),
[control bounds](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/execution/goal_pursuit_store.py:218).
Receipts: [cancelled admission](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/artifacts/goal-work-system-audit-20261112/cancel-restart.json),
[expired admission](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/artifacts/goal-work-system-audit-20261112/expired-restart.json).

Smallest correction: add one explicit new-admission/renewal command with fresh authority and
immutable prior charges, pauses and effect lineage. An ordinary duplicate instruction must still
preserve cancellation. Acceptance: unauthorized/duplicate starts cannot reopen; a specifically
authorized new bounded attempt can proceed with no repeated old effects. This needs a deliberate
authority contract, not a counter reset.

**8. Qualification gap — The current successful world cannot establish useful autonomous work.**

The scripted world chooses the assessments/actions. Its apply/check tools persist a Work identity
and verify that identity; they accept no substantive business intervention. The trial driver would
publish 18% after the first completed intervention and 26% after the second by ordinal. That is
valid controller/feedback mechanics coverage, but a strategically useless second action could
receive the same improving measurement. The actual model run stopped before authoring or Work.

Evidence: [synthetic effects](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/tests/support/goal_work_loop.py:327),
[ordinal measurement oracle](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/artifacts/goal-work-loop-20261112/model-01/correction-01/trial.py:310),
[actual stopped trial](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/goal-work-model-trial-20261112.md:3).

Canonical closure requires a current achieved assessment and authorized cited originals; it does
not independently prove that the model interpreted a business metric correctly. This is a semantic
trust boundary, not evidence of an observed false closure. Keep that claim separate from the
reproduced lost-response defect in finding 2.

Smallest stronger gate: one hidden synthetic case where gathering the right facts and choosing an
appropriate executable action changes the local world; irrelevant actions cannot improve its
metric. Use the actual composition, bounded expected correction and independent result checking.
Pass this before claiming autonomous usefulness. No additional model spending is authorized by
this audit, and no inference that a broad autonomous system is reliable follows from one case.

**9. Known unfinished integration — Ask cannot yet present/manage the new pursuit lifecycle.**

The backend emits `goal_pursuit` and provides native read/control routes. Static search of the web
code finds the new shape only in `model.ts`; there is no pursuit status/control/poll consumer.
Therefore Ask admission is not a complete visible product interaction. This was deliberately
deferred until core proof and is not a newly discovered frontend regression. No browser claim is
made. Implement only the existing lifecycle projection/controls once the core gates above pass.

Affected paths: [conversation result](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/product/conversation.py:256),
[native routes](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/product/goal_work.py:62),
[frontend type](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/model.ts:632).

**Why previous gates missed these issues.** The positive correction gate covers a wrong workspace
value after launch-intent adoption, not a rejected proposal before adoption or a stale admitted
Next. The response-loss gates cover launch and observation publication, not committed final
closure. Wait coverage exercises explicit source supply and a correctly formed Decision, not
source-driven recovery from no Next. The harness installs provider-free/model-specific overrides
that normal composition does not supply. The passing historical proof remains valid for those
named checks; it is insufficient evidence for the broader completion claim.

**Minimal order of action.** First make native lifecycle recovery total for the evidenced cases:
terminal response loss, settled proposal/Next correction, stale-Step replacement, wait wake/expiry
and per-pursuit worker isolation. Then carry capability/source context across the existing
interfaces and wire one normal qualified composition. Define explicit renewal before expecting
Goals to outlive an execution allowance. Use the stronger synthetic world through that composition
before frontend qualification. Preserve one Work executor and canonical Goal lifecycle; none of
these findings requires a new orchestration framework.

Two additional leads were inspected but are **not promoted to reproduced defects**: lookup paths
have separate per-turn limits and do not all visibly reserve the shared pursuit tool pool; and
assessment/outcome source bounds differ (32 versus 16), with outcome input slicing. Exact physical
lookup accounting and a consequential source-overflow case need focused proof before changing
contracts. No blanket budget bypass or observed false business verdict is claimed here.

**Audit cleanup and proof boundary.** Audit probes live only under `artifacts/`; the report is the
only new repository document. Initial probe setup mistakes and a disproved owner-choice
no-destination hypothesis are preserved in the earlier logs. The native owner-choice guard does
reject incomplete requirements; the actual problem is correction afterward. No runtime fix,
feature flag, compatibility layer, migration, public contract, deployment or existing-data repair
was introduced. No current-position, journey, decision or TODO implementation record was changed,
because this audit neither implements nor agrees to defer a new change. Final custody checks and
the exact executed-probe inventory are recorded in the audit bundle's `summary.json`.

[Final audit verification](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/artifacts/goal-work-system-audit-20261112/summary.json)
confirms all 1,608 source-manifest files unchanged, the closed model-contact ledger unchanged,
the existing source-bound core proof still valid, ten current audit probes reproduced across
targeted runs, all 37 original database names/OIDs intact, and no remaining audit fixture database.
The shared catalog did change concurrently: a transient non-audit fixture disappeared and a new
human-live database appeared. Both changes are recorded; the new database was preserved. Free
space was approximately 15.13 GiB. The original 69-case suite was not rerun for this unchanged
runtime, and its still-valid receipt does not invalidate the newly reproduced defects.
