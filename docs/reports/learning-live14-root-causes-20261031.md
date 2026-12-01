# Learning14 timeout and capability rejection: saved-trace investigation

2026-10-31. No model call, company API, database write/copy/migration, continuation, budget reset
or frozen-runtime edit. Diagnostic SQL uses the retained384copy with server READ ONLY and the
existing write-rejecting cursor. New diagnostic artifacts and documentation only.

Two concrete host defects explain the avoidable correction and substantial remaining latency:
Search ranking replaces capability-provider eligibility, and complete Goal operations still
traverse overlapping historical dependencies across separate authorization scopes. The shared
600s workflow also has an ineffective phase reserve. Increasing the deadline is not a core fix.

## Capability correction: a previously issued provider disappears after Search

The previous live closeout described O5 as outside issued owner choices. More precisely, O5 was
**initially issued**, then removed from the current ranked owner list. It was not invented or
misspelled by the model:

| Native result | Issued owner handles |
|---|---|
| Initial preparation, ordinal2 | O4, O3, O57, **O5**, O1, O54, O58 |
| First Search, ordinal4 | O4, O58, O59, O6, O60, O3, O61, O1 |
| Second Search, ordinal10 | O4, O58, O59, O74, O75, O6, O60, O1 |

O5 is the **Alpen system**; O1 is **Alpen Labs**. Search results introduce other subjects,
including Chainflow and Koshi, while the question remains about Alpen EE/OL behavior. The model
publishes the documented Alpen batch/proof workflow with providerO5 and supportS283/S330. The
host rejects it; the model changes provider to the company fallbackO1 and publication succeeds.

`search_question` replaces `owner_candidates` using `_owners_and_active`. That function ranks
focus, trajectory and connector Objects, keeps only eight, and reserves the company fallback.
`publish_capabilities` passes this latest ranking to `apply_capability_changes` as `owner_ids`.
The latter treats absence as an invalid provider. Stable handle issuance and support accumulation
therefore coexist with unstable provider eligibility. **A retrieval limit has become an admission
restriction.** Search eviction is not source withdrawal or an identity/access change.

The saved original proposal reproduces the exact rejection through existing native normalization
and pure canonical application. Adding only its previously issued provider to the eligible set
allows the *same original definition and support* to pass. A separate existing identity-visibility
read confirms O5 remains accessible. This is a bounded admission reproduction, not a new
publication or proof that every store/CAS/withdrawal condition would pass.

The rejected call spends6.117s in host work;31.112s then elapse before the corrected call begins.
Those latter seconds include model/transport work, not measured inference alone. Neither a new
explanation nor a new four-step workflow was required to correct ranked-owner membership.

Affected current paths: initial issuance, Search replacement, capability catalog filtering,
explicit capability reads, capability publication and scientific owner admission. This trace
directly exercises the publication defect. Other consumers have the same dependency but their
eviction failures are not demonstrated here. Capability read permissions and provider authority
must not be collapsed into unconstrained use of any global known handle.

Evidence: [pure reproduction](../../artifacts/learning-live14-investigation-20261031/provider-probe.json),
[fresh visibility](../../artifacts/learning-live14-investigation-20261031/provider-current-visibility.json).
Code: scientific_learning.py `search_question`, `_owners_and_active`, `read_capabilities`,
`publish_capabilities`; capabilities.py `apply_capability_changes`; LearningHandles remains
append-only and is not losing O5's identity.

## Deadline: the complete observed600s, including the late successful save

The accounting below unions overlapping native intervals and includes the three inquiry lookups
that are not represented by `learning_tool_result`. It clips the final callback at the actual
600.018s process timeout. Outside-tool time is model/transport/scheduling time; the trace cannot
separate backend inference or provide missing token usage.

| Phase | Wall seconds | Measured native seconds | Outside tools |
|---|---:|---:|---:|
| Learning through accepted research |296.036|82.508|213.528|
| Goal Gap through delivery of Next context |239.271|118.419|120.852|
| Next until process deadline |64.711|23.616|41.095|
| Total |600.018|224.543|375.475|

Initial Goal context takes39.868s. Gap submission, including advancing into preparing Next,
takes62.600s. Next context is delivered at535.307, leaving64.711s. The model starts its final
submission at577.094, with22.924s left; the callback actually needs24.181s.

Canonical timestamps locate the durable effects inside that callback:

- Goal Gap is saved at488.716s; the Next row is registered at511.087s.
- The completed Next row is updated at592.675s, before the transport deadline.
- The authorized Next callback returns at601.276s, after the deadline.

Thus publication and a failed driver are consistent. The remaining8.601s after the saved Next
is the completion/readback part of the callback. The transport expires independently while the
host finishes its current operation; the timeout checkpoint waits for that safe boundary.
There is no normal terminal CLI response or backend usage total. Keep the failure/unknown-usage
hold even though all published results can be cold-replayed.

Three extra Next reads consume0.693s of host work, including one explicit restore. They do add
conversation work, but are not the dominant measured host cost. A repeated Learning preparation
also costs5.295s although selection already returned the preparation. Neither observation
justifies attributing the entire375.475s outside tools to unnecessary reasoning.

Evidence: [complete accounting](../../artifacts/learning-live14-investigation-20261031/deadline-accounting.json),
[all instrumented tool intervals](../../artifacts/learning-live14-investigation-20261031/timeline.json),
[canonical save times](../../artifacts/learning-live14-investigation-20261031/publication-timing.json).

## Why Goal host work remains expensive

A provider-forbidden, server-read-only frozen14 profile reproduces existing Next preparation,
its separate pre-yield authorization and ordinary answer preparation on the retained384head:

| Existing boundary | Profile wall seconds | Historical capability basis checks |
|---|---:|---:|
| Next prepare |16.813|16 across8 distinct publication bases|
| Next compute before model yield |7.787|8|
| Answer preparation |7.020|8|
| Total |31.621|32 across the same8 distinct bases|

This executes4,195 SQL statements and opens565 connections. Capability/Learning/Goal-feedback
authorization dominates the profile:25.8s cumulative capability-basis authorization inside31.6s
wall. SQL execution accounts for24.0s; connection opening1.29s is separately observed. Nested
cumulative function times must not be added together.

The necessary closure is old Learning → capability → historical Goal feedback → older Learning.
Within a single authorization scope the latest memo does work: repeated deeper checks are often
hits. However, `GoalNext.prepare` ends its first scope, loads feedback, then opens another for
the capability catalog. The same unchanged bases are traversed again. Subsequent generator and
answer preparation also establish fresh scopes. `GoalReasoningSession._advance` wires these
owners together, but does not make their entire read-only portion one operation. Component
deduplication therefore does not remove repetition across the active caller chain.

Not all boundaries are redundant. A canonical save or model wait needs fresh current permission,
version and consistency checks. The defect is repeatedly reloading and walking overlapping
historical workspace while establishing those checks, plus scopes ending inside uninterrupted
read-only preparation. One broad scope across publication would be incorrect.

A second profile of the actual completed Next reader returns the exact saved answer in9.466s:
1,213 SQL statements,169connections, eight publication bases and five distinct completed-Learning
loads. This reproduces the cost family of the final8.601s, not its exact live timing. The fresh
post-save read is required: existing tests prove withdrawal immediately after save must block
release, and restoration must recover without another model call. Do not delete that check.

These are instrumented read-side profiles, not full callback/publication reruns or a45s claim.
They do not decompose every live39.868/62.600/24.181s interval. The complete saved timeline is
accounted, while finer host attribution is limited to these executed operations.

Evidence: [Next preparation profile](../../artifacts/learning-live14-investigation-20261031/next-preparation.json),
[completed Next read](../../artifacts/learning-live14-investigation-20261031/completed-next-read.json),
their executable scripts/pstats in the same artifact directory. Both use0providers and0writes.

## The phase reserve still does not reserve time

The provider gives Learning+Gap+Next a single600s wall deadline. Its first200s are described as
Learning time, but the host only closes **new Search** after200s. Reads, capability authoring,
publication and scientific finalization can continue. Several of these tool results omit time
budget updates. In this trace the final Search finishes129s, so the200s Search guard never limits
the later work; Learning settles at296s. It has already used96s of the intended Goal reserve.

There is no demonstrated bound that the remaining Gap/handoff/Next work and final completion
fit. The final callback starts with less time than it actually takes. This allocation defect
was already identified in the earlier deadline report; the last repair did not fix it. The
last repair chiefly qualified correctness, metadata-only reads and reuse within narrower
operations.600s may or may not suffice after removing the evidenced waste. This run does not
justify increasing it or claiming that backend inference alone makes it insufficient.

## Why the audits missed it

This is **not another missing merge**: six relevant current files exactly equal frozen14,
including the provider, scientific loop, capability apply, answering, Goal coordinator and Next.
[Exact provenance](../../artifacts/learning-live14-investigation-20261031/source-provenance.json).

The test selections missed two dimensions of the actual workflow:

1. The persisted cross-cycle native fixture explicitly rewrites the provider to the company
   fallback, which `_owners_and_active` always reserves. Its exact-binding path avoids Search.
   It cannot expose a previously issued non-fallback owner being evicted by new ranked results.
   Other owner tests check membership in the *latest* candidate list; that matches today's
   implementation without proving reference continuity across the user interaction.
2. Freshness/rollback/replay tests correctly prove withdrawal controls, but do not bound complete
   caller-chain work on this historical head. Local reuse and a fast two-cycle fixture do not
   prove complete Learning→Gap→Next latency. The known phase-reserve gap remained unclosed.

I treated narrow successful native gates as enough readiness for another full qualification
without establishing the complete-operation budget. The previous report explicitly left600s
unproven; it was not a passed requirement. That explains recurrence without pretending the new
audit establishes every possible failure or removes model variability.

## Smallest correction direction and fail-fast proof, not implemented here

1. **Decouple rank from provider eligibility.** Preserve relevant previously issued provider
   identities for this question, or resolve an explicitly selected known provider through the
   existing identity/evidence machinery. Fresh identity/source permissions, snapshot, grounding,
   existing-provider immutability and CAS remain mandatory. A top-eight display/ranking change
   must not revoke an otherwise valid provider. Merely tightening an enum to the latest wrong
   list would mask the defect and force less precise company-fallback descriptions.
2. **Scope reuse around complete read-only operations.** Join currently split unchanged
   preparation segments using the existing authorization boundary; use existing batched current
   identity/source checks. Stop at saves and model waits. Preserve the post-save release check,
   uncited dependencies, conflicts, rollback and cold replay. No new cache/registry/service.
3. **Make the existing phase allowance operational.** Account for host finalization and Goal
   work before allowing discretionary research to consume the reserve. Keep necessary reads
   and supported uncertainty; checkpoint unfinished work rather than manufacture conclusions.
   Do not silently relax600s or pretend a successful save resolves unknown model usage.

The cheap native gate needs a non-fallback provider issued before Search, enough new subjects
to evict it from ranking, then the original unchanged capability proposal through correction,
publication and replay. It must separately reject actual permission withdrawal and wrong-question
references. The performance gate must cover the full Goal read/prepare/yield/save/release chain,
with unique-base/work-count assertions on the retained head, including post-save freshness and
successful correction. A fake-clock complete phase test must prove budgeting includes host work;
a timeout/rejection-only test cannot prove successful completion. No further paid qualification
is needed to reproduce the demonstrated defects.

## Preservation and proof limits

Only new diagnostics/report/current/journey/learnings records are written. No runtime change,
new schema/migration/configuration, model/API call, worker/scheduler, original-data write, copy,
pause/allowance reset or retirement is performed. The retained384copy stays stopped as requested.
The before/after preservation receipt checks frozen14 and saved accounting/trace files plus
historical budget/pause control files. Query guards reject writes; current clients are checked
at closeout. No broad application suite, synthetic database or new cold replay is run: the
existing successful14 cold receipt remains evidence, not a new semantic/production qualification.

The [final preservation receipt](../../artifacts/learning-live14-investigation-20261031/preservation-after.json)
passes: eight saved14trace/accounting/controller files,40historical accounting/pause control files
and the frozen14manifest remain exact.384/13capabilities and320/12capabilities retain their
respective OIDs and checkpoints. Both databases have zero remaining clients. No full-table
fingerprint rerun or all-original-file rehash is claimed for this read-only investigation.

Current position and journey record this diagnosis. Learnings records the reusable rank versus
authority and complete-operation proof lesson. No architectural implementation decision or new
agreed TODO deferral is invented. Implementation, full callback savings, valid phase scheduling,
future repair incidence, full non-LLM45s and successful real-model600s remain unproven.
