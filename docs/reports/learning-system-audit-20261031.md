# Learning audit beyond the last timeout — 2026-10-31

No: the previous latency findings were not the complete remaining issue list. This audit finds
additional concrete work amplification, a cross-cycle capability finalization defect, an
inherited-definition admission problem and an execution-status gap. It also identifies an
unnecessary read-filter restriction and a missing same-session restore path. These are distinct
from ordinary model mistakes, legitimate authority rejection and semantic quality.

Investigation only. No runtime repair, paid inference, company API, DB copy, original-data write,
Alpen continuation, allowance/pause change or frozen-runtime edit. Work began October30 and
closed after local midnight. Artifacts/plan retain their20261030 identity. Concurrent changes
are preserved.

## Change the audit unit: complete interactions across knowledge generations

The old audit unit was usually a component or a particular saved rejection. The useful unit is
now an intended interaction: acquire a record, use/reuse it in a later cycle, change something,
publish, finalize, hand off, and recover. Check both the answer and the work performed.

This investigation varies **operation and generation of support** instead of feeding every
operation the same convenient current-question records. It inspects successful calls for
unnecessary body acquisition, independent result-event owners for hidden rejections, and the
actual runtime failure path separately from qualification-harness safeguards.

The checked laws are:

- A host-generated completion receipt must not require the model to repair host-selected fields.
- A supported edit must preserve unchanged inherited knowledge without making it newly authored.
- Permission-only checks should not acquire full record bodies when an equivalent authoritative
  visibility reader already exists.
- Read navigation, current-question support and permission are separate predicates.
- Durable research completion and physical execution failure must both remain observable.
- Delta delivery needs a recovery path when a receiver loses earlier delivery.

These laws do not justify removing fresh authorization, required State/Goal comparisons, CAS,
withdrawal detection, rollback or atomic publication.

## New confirmed defect: published updates cannot always finalize

Construct a capability from State A in an earlier cycle. A later question has new observed
State B and reads that exact saved capability. Run the actual native callbacks through MCP/SDK,
using the existing canonical apply function and synthetic in-memory persistence:

| Later operation | Canonical application/native publication | Native research finalization |
| --- | --- | --- |
| Add a supported episode from B; keep definition/assessment A |Published|Rejected|
| Retire the capability; preserve its historical definition/assessment A |Published|Rejected|
| Revise definition and assessment with eligible B support |Published|Accepted control|

`CapabilityReview.from_committed` automatically picks the first observation of the saved
assessment. For the episode and retirement it picks A. `decode_learning_effect` then validates
that **host-generated** review against the later question's State statements, which contain B.
It returns `/result/capability_review: Capability review requires exact issued observed-State
quotes`. The model authored no bad review; the current schema removes that field after a write.

This is an actual native wire/finalizer counterexample, not an observed Alpen model failure or
a new durable database publication. It proves that valid publication output is not closed under
ordinary finalization. The writer/reader's historical capability authority is distinct from
new-question support eligibility; the finalizer conflates them.

The existing operation tests run episode/revise/retire within the **same question** that created
the capability. A remains eligible there, so all those operations pass. Merely covering every
operation name missed the important interaction with a subsequent question.

Smallest direction: use the existing exact committed-write receipt as receipt truth; do not
manufacture an authored support selection and validate it as new-question evidence. Preserve
authorization of the complete historical publication and current write, including uncited inputs.
Retained-capability judgments still require their own current eligibility and review checks.

Evidence: `committed-operations.json`, `probe_committed_operations.py`, final native log.

## Related defect: an assessment-only revision rechecks unchanged definition support

`CapabilityReviseInput` permits an assessment change without a replacement definition. With
new eligible B grounding and the exact issued prior capability, `apply_capability_changes`
inherits the old definition, then validates all of its A step/handoff support against the
new question's statement map. It rejects with `Program/episode support requires an exact issued
observed-State quote`. Reintroducing A into that map makes the same edit succeed and preserves
the definition exactly.

This is reproduced at the pure canonical boundary, not a new durable writer test. In the real
store, the generic pure-validation failure is wrapped as CapabilityPublicationRejected, after
historical-basis authorization has already occurred. Existing same-question revision tests keep
A available and miss this case too.

Smallest direction: distinguish unchanged, already-bound definition support from newly authored
support. Keep the inherited dependency and fresh authority checks; do not require it to become
newly selected question material merely to preserve it. New/changed steps, assessment, versions
and provider consistency must still pass their ordinary admission.

Evidence: `inherited-revision.json`; the full revision control above remains separate.

## Additional measured latency: permission checks load27.7M characters

A passive profile of the exact frozen12 feedback authorization on the retained320 head records
**20,156 materialized Evidence records,7,214 distinct IDs and27,728,497 content characters**.
All recorded get_many callers in this count are `reauthorize_feedback`; their result is used
only to compare accessible IDs. The nine materializing calls cost1.898s within the15.086s
whole feedback profile. This is an additional amplifier alongside the earlier1,317 Object.get
calls for440 identities, not a new measurement of the complete125s callback.

The existing `PostgresEvidenceReader.visible_ids` checks the same7,214 identities in0.151s,
with identical access decisions on unchanged data, without loading source content. It evaluates
current document entitlement and compartments in the SQL statement. A fix still needs
withdrawal/restoration and concurrency proof; this parity probe is not that proof.

Inventory the other consumers rather than patching only the measured line:

- `reauthorize_feedback`: two access-only Evidence reads and two access-only Object loops.
- `reauthorize_original`: loads Evidence again, then uses only the accessible count/identity.
- Answer `_release`: loads Evidence bodies to obtain source locators; it needs locator metadata,
  not merely visibility. An ID-only substitution would be insufficient here.
- `_authorize_learning_state_versions` already uses support columns plus current evidence
  visibility; retain that metadata-oriented path rather than replacing it with full State reads.
- Source-page comparison genuinely checks saved content/membership. Its necessary comparison
  must remain; optimize repeated preparation, not the meaning of the check.

The same earlier audit blind spot is visible: finding Object body loading should have triggered
a producer/consumer search for **all discarded bodies in permission/metadata checks**. Stopping
at the first expensive API left a sibling implementation untouched.

Evidence: `feedback-evidence.json/.pstats`, server READ ONLY, zero write attempts/providers.

## Additional rejection source: inquiry navigation uses writer-style owner eligibility

Saved12 has two rejected `lookup_investigations` calls using known O3/O5 handles. O5 is known
to the conversation but outside the selected question's owner candidates. The third lookup
using O3 succeeds. The guard correctly enforces its current contract; the contract is the
simplification candidate. Omitting the optional focus filter permits a broader authorized
inquiry search, so the owner-only filter is not a general prohibition on reading those inquiries.

Read navigation should accept appropriate known/currently visible filter identities through
existing identity/permission machinery. Publishing for a provider or assigning a question still
needs the separate eligibility rules. Do not silently drop the filter and broaden a search.

These rejections are logged as `investigation_lookup_result`, not `learning_tool_result`.
An audit collecting only the latter misses them. Across the ten inspected bundles, those two
owners contain27 and2 rejected/needs-material/unavailable results respectively. That is an
event-owner inventory, not29 current defects: many older read failures are fixed already, and
some feedback is necessary. Latest12 has one capability-publication rejection plus these two
lookup rejections, even though all14 material/source reads succeed.

Evidence: `all-feedback-owners.json`; do not conflate reads passing with a rejection-free pass.

## Runtime status gap: recovered research can hide late execution failure

Run the actual `run_pass_with_tools` control flow with synthetic completed persistence receipts
and a transport failure after selection. The exception is suppressed and a completed outcome
returns when there is no Goal session, or when the Goal session is already completed. It is
propagated when dispatched Goal work remains incomplete.

The qualification harness has an explicit independent-driver guard, but
`BackgroundLearningWorker._run_learning_pass` consumes the runtime outcome. This leaves runtime
completion/recovery observability weaker than the harness. Recovering durable knowledge is
correct; losing the primary physical execution failure from the returned status is the gap.
No permission/budget bypass is demonstrated: the conversation allowance ledger still owns its
hold, and successful research must not be rolled back merely because final transport failed.

Smallest direction: preserve both completion receipts and execution-failure information in the
existing completion/error owners. The initiating operation must not become clean success solely
because its durable prefix recovers. A later explicit zero-call replay may return that saved
research without authorizing a new paid attempt.

Evidence: `late-failure.json`. This is fault-injected control-flow proof with mocked persistence,
not an actual new accounting overrun, completed Goal database or cold replay.

## Recovery gap and code-backed candidates, with narrower claims

**Same-session restore:** repeated Learning preparation correctly returns deltas: initial index7,
repeated index0; initial submission schema present, repeated schema absent. After simulated
receiver context loss, the same tool cannot request a full view. There is a capability schema
reader, but no equivalent result-schema fetch/prepare restore option. A new conversation resets
delivery, and Goal reads already have explicit restore. The missing same-session Learning
recovery is reproduced through provider callbacks; no claim is made that Alpen12 compacted.
Use an explicit restore mode on existing preparation rather than resending full context normally.

**Late cheap rejection:** duplicate change keys, local graph cycles and other pure structural
conditions are checked in apply_capability_changes after the store's complete historical-basis
authorization. Support-view errors have a cheap early check, but not every pure rejection family
does. This ordering is code-backed; no whole-writer timing for those invalid graphs was executed.
Move only checks independent of fresh DB state ahead of expensive acquisition. CAS, current
authority and transactional comparisons stay at their canonical boundary.

**Token target:** current accounting correctly states that backend token totals may arrive only
after inference. Cumulative context work is measured, but it is not an enforced predictive2M
token guarantee. Shorter host SQL does not by itself reduce repeated model conversation input.
Previous five3M+ overruns and latest unknown usage remain open qualification facts. Do not change
the allowance or claim that a byte reduction proves a token target.

These are recovery/design/performance candidates with the proof limits above; do not label them
all observed production failures or manufacture repair incidence from them.

## Boundary inventory and positive controls

| Boundary | Executed/current evidence | Remaining proof |
| --- | --- | --- |
| Discovery/preparation/contracts |Existing unchanged/changed contract and fresh-conversation tests pass.|Same-session full restore is absent.|
| Material and index reads |Known Discovery body reopening/eligibility/withdrawal callback controls pass.|Known-read→support attachment remains separate.|
| Selected history/partial scope |Bounded read feedback and cursor correction tests pass.|Not exhaustive semantic contradiction/coverage proof.|
| Search/explanation freshness |Current source uses saved explanation, not Search-count freshness.|Whole-cycle cost and relevance quality remain open.|
| Inquiry lookup |Actual saved reject/retry events and owner guard inspected.|Changing navigation policy needs native success/ACL proof.|
| Capability lifecycle |Real native episode/retire failure and full-revise success; pure assessment-only failure.|Actual transactional fix, withdrawal and cold replay not executed.|
| Research policy/correction |Captured quote reassessment, read-before-policy and explicit corrected submission controls pass.|Not proof of zero model mistakes or semantic completeness.|
| Goal Gap/Next |Saved latest timeline and earlier native/source qualification retained.|No new complete handoff or600s/45s success proof.|
| Worker/failure/recovery |Actual pass control-flow fault injection; current caller inspected.|Production journal/worker-status combination needs a native gate.|
| Permissions/dependency closure |Frozen existing-data body-loading profile and visibility parity.|No weakening of uncited, version or withdrawal checks justified.|
| Accounting |Existing byte/context-work accounting control passes; saved usage holds remain.|2M target and latest exact token total remain unproven.|

Twenty existing scoped controls pass in1.462s. The new diagnostics deliberately reproduce
unresolved violations; they are not an all-green Learning acceptance gate. The native lifecycle
probe uses the actual MCP registration/SDK and canonical apply, with synthetic in-memory
publication. No new durable publication/correction/cold replay is claimed.

## A better executable gate and smallest implementation order

1. Close inherited capability support and host-bound receipt finalization together. Cover
   create, episode, assessment-only revise, full revise, retirement and composition across
   persisted cycles, with old support absent from the new question. Keep relevant support
   withdrawal/version-conflict controls and a successful explicit correction.
2. Close known read→selected support and read-only inquiry navigation using existing exact
   readers/identity machinery. Distinguish candidate pool from newly selected support; do not
   prepare all discovered neighbors or broaden provider-write authority.
3. Preserve primary execution failure alongside committed results through runtime, worker,
   initiating operation and explicit cold replay. Test failure before acknowledgement, after
   capability commit, after research commit and after Goal completion.
4. Batch identity/Evidence access checks and extend the existing per-operation authorization
   boundary over the whole unchanged operation. Count unique versus repeated dependencies
   across several history generations. Do not keep a permission grant across a model wait,
   save, failed tentative boundary or changed dependency.
5. Add explicit restore to existing Learning preparation and move evidenced cheap structural
   checks before expensive historical work. Preserve ordinary delta delivery and canonical
   transactional checks. No new cache framework, registry, reviewer or service is needed.
6. Qualify complete-operation work on retained existing data before another paid run. Native
   tests need work-count failures as well as correct output, growing history as well as two
   cycles, and actual receiver/correction behavior as well as perfect fixture IDs. Use the
   saved trace to reproduce the expensive boundary cheaply if a budget fails.

Zero preventable host repair requests is a meaningful target. Zero model mistakes, semantic
omissions or genuine concurrent conflicts is not established by these mechanical controls.
Source-grounded Blockscout/capability semantics and useful Goal consequences remain separate
requirements; do not replace them with persistence, timing or test counts.

## Provenance, preservation and lifecycle

Source hashes are captured. During the audit another chat changes provider/worker files. The
provider Learning-body AST difference from frozen12 is the explicit native_tool_calls server
limit; scientific Learning, capability apply/review, feedback authorization and provider
question-correction owners remain identical. The worker adds execution-profile selection;
_run_learning_pass is unchanged. Diffs are saved, concurrent edits preserved. These findings
are not another demonstrated missing-merge incident or qualification of that independent work.

The Evidence profile uses verified frozen12; native probes use current owners. All1866 frozen
files and the eight previously hashed controller/accounting/canonical files match. Alpen data
access is server READ ONLY with a rejecting cursor and forbidden provider/subprocess launch.
The other probes/tests use synthetic objects and local MCP only. No DB copy requires retirement.
The stopped320 head and unknown-usage hold retain their existing diagnosis/cleanup ownership.

Diagnostic setup errors are retained separately: strict Python-vs-JSON fixture decoding, a
standalone/claimed-frontier fixture mismatch, and an initially invalid revision control. The
latter led to the inherited-definition counterexample, then an actually valid full-revision
control was used. They are not counted as live product failures. SDK diagnostic deadlines were
bounded for the subsequent probes.

Added: investigation plan/report, profiles, native counterexamples and receipts. Modified:
Current/Journey/Learnings only. No runtime, public contract, schema, migration, configuration or
test change; none retired. Decisions/TODO do not need an implementation decision or invented
deferral. Full transaction/replay qualification, semantic completeness and production latency
remain unexecuted. This inventory does not claim to exhaust every possible Learning interaction.
