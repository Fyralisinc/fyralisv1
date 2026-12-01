# Why native staging remains slow and Goal roles were missing

Read-only investigation completed 2026-10-27. No product changes, model/company/embedding calls,
database copies, write replay, run resumption or allowance changes. Source and receipt audits
ran in parallel with in-memory control-flow witnesses and server-read-only accumulated-data reads.

## Main conclusion

The preceding fix was incomplete. It made the reusable context core faster, but the actual native
staging path bypasses that reuse and can repeat the expensive work around validation. The tests
protected individual components, not the aggregate cost of the complete native stage. This is
not explained merely by a slower model or more raw source data.

Participant failure has two different origins: one newly authored Goal loses an already understood
reviewer association between State and Goal projections; two other associations were already absent
from an older Goal and survived reviewed consolidation. Current semantic review makes that exposed
historical debt a publication requirement. All necessary originals and identities reached the author.

## Staging: measured cost and causal chain

The real live tool took128.889s. Its second author stage took40.286s and correction stage46.122s.
An independent read-only reconstruction uses the latest frozen runtime and saved live context on
unchanged paused-base OID572062845, with recovery persistence disabled and providers forbidden:

| Same complete context | Wall time | SQL executions |
| --- | ---: | ---: |
| Cold ordinary turn |32.426s|1,077|
| Reused ordinary turn |0.627s|17|
| Native prepare_turn on that unchanged context |30.372s|827|

All three complete turns have identical SHA256, including17 owners,59 State entries,30 Goals,
56 direct roots and two retained Searches. Native preparation spends24.995s in SQL execution.
It reruns the batched lexical candidate statement7.217s; repeats display-name reads69 times for
6.203s; repeats contextual identity/alias reads61 times for6.045s; and identity-family reads168
times for2.950s. These nested/component timings must not be added to their enclosing wall times.

There are two remaining multipliers:

1. **Reuse is bypassed at native admission.** `_admit_atomic_native` calls `session.prepare_turn`
   after tentative identity application (`app/shared_identity_batch.py:1959`). That method calls
   fresh `prepare_identity_context` unconditionally (`:3157`), unlike ordinary `turn`/
   `_prepare_current_context` (`:3127–3155`). The read-only measurement proves unchanged inputs
   still take about30s rather than0.6s through this entrypoint.
2. **One tool can repeat the admission.** `StateReviewSession._stage` calls canonical validation
   again when preview changes the issued request (`providers/state_review_session.py:428–479`).
   Native preview rehearses the real writers, rolls back, widens authorized preexisting matched
   roots/retained handles, and restores only pre-preview preparation (`shared_identity_batch.py:
   1817–1888`). The next request can therefore rebuild, followed by a second fresh admission.
   The actual unmodified `_stage` in-memory witness confirms1 validator for stable context and2
   when context settles after the first pass.

Thus the first tool can contain fresh admission preparation, changed-scope rehydration and another
fresh admission. Later stable tools do less. This is an evidenced repetition mechanism and a
plausible explanation of129s versus40s; the exact live count and seconds per native subphase were
not logged. The read-only reconstruction does not execute tentative identity writes or reproduce
that original live transaction. Do not turn the plausible three-build attribution into a measured fact.

**The inner lexical fix also stops too early.** `_search_lexical_many` shares candidate/support
preparation, but still calls `_pack_lexical_rows` per question (`object_states.py:1746`). Each pack
loads representatives and calls `_state_context_objects` for candidate focus and final selected
context (`:1820–1852,1970–1973`). That helper reloads identities/aliases and display names
(`:3785–3860`). The61 contextual queries and69 display-name queries expose work still multiplied
around the shared query. This is not permission to reuse authorization decisions: immutable
packing projections may only share work within the same governed transaction/snapshot.

## Historical fast result and why the gate missed this

V47's41.577s tool-window figure is real. Its receipts also show35.944s outside the provider,
so disjoint host/tool work was77.521s. It did not exercise native stage_state_changes or a separate
Goal-participation review. Its resolve_and_read retained a governed post-identity preparation;
final adoption took0.0089s and publication3.999s. Old incoming assertion explicitly prohibited
final reconstruction. That mechanism was lost in consolidation and is not fully restored by
ordinary-context incremental reuse. We should not have generalized41.577s to all non-model work.

The current pinned publication witness directly calls validate_atomic_joint, bypassing the outer
StateReviewSession. It permits one cold preparation per admission; the whole stage can invoke
that admission twice and still pass. Incremental tests isolate turn/Search reuse and never call
prepare_turn. The two-pass correctness test uses a tiny callback. Each individual test can pass
while their composition remains slow. This is an inadequately specified work guarantee, not
evidence of another undiscovered merge that removed a passing matched native129s-scale test.

## Why participants were missing

- **One new omission:** the full checkpoint-review question, author identity and parent-thread
  relationship were in the initial author packet. The author attributed that person and linked
  them contextually in its State answer, but omitted them from the new VK-design Goal. The model
  had understood the relation; the two independently authored projections did not retain it together.
- **Two inherited omissions:** Search2 delivered the whole upgrade original crediting its designer
  and substantive technical reviewer. It was already in the existing historical-sync Goal's basis.
  Read-only original history shows those roles absent from all seven versions: version6 used that
  original on October17, and the reviewed October25 version7 retained only ASM as contextual.
  The exact old October17 rendered prompt was not recovered, so this does not establish which
  wording governed the original omission.
- **Acceptance checks supplied links, not missing semantic joins.** Source prerequisite validation
  checks proposed Person additions. An omitted Goal revision has no row to validate. Mechanically
  settled:true is therefore compatible with missing Goal meaning. The independent source-to-proposal
  reviewer is the first effective omission detector; it acquired no new authorized source here.
- **Current scope includes exposed historical role debt.** Both author and reviewer require
  participation-only revisions on relevant issued Goals, including supporting-original roles and
  valid closed Goals. Current evidence does not show a policy mismatch between them. The batch
  nevertheless has a broader obligation than learning its30 new triggers, and older reviewed data
  was not brought to that completeness standard.

The author packet is210,790 characters,30 Goals and95 identities; participation_context alone
is34,842 characters and repeats Goal descriptions. The reviewer has a narrower133,318-character
purpose-built task against the actual proposal. This is observed duplication/task asymmetry,
not proof of a particular internal model-attention cause. Existing tests script the missing-role
review and correction; they do not prove a fresh model produces complete roles on first attempt.

The omissions caused a repair contact. Author+review had already used1,972,944 reported input
tokens, leaving27,056 under2M. Correction used176,660 more. Four-contact preflight reserved enough
contacts but not enough input capacity for the full correction/re-review graph; re-review was
correctly blocked. Raising that limit would not fix first-attempt role completeness.

## Smallest justified repair direction and proof still needed

Keep strict identity/source authority, transaction rollback, canonical admission and independent
review. Blindly retaining tentative post-identity caches across rollback is unsafe. Reuse a
preparation only after current governing dependencies match; settle exposure/root changes before
repeating full writer rehearsal where possible. Batch contextual identity/name projection within
the existing governed read, preserving each question's selection and budgets.

For roles, make each relevant pursuit's original evidence, retained participants and role conclusions
coherent in the author packet, so one interpretation drives both State and Goal decisions. Avoid
blindly copying all mentioned people or transferring roles between different pursuits. Define how
exposed historical debt participates in current-batch completion; do not silently weaken either
policy or claim old reviewed data is complete.

The missing proof is composed: actual native stage → preview/rollback/scope stabilization →
amendment → independent review → publication/replay, counting aggregate preparations and contextual
reads. Separately qualify fresh authoring on this one-new/two-legacy role case, false participant
transfers, unchanged knowledge and complete-operation budgets. Neither component correctness nor
this read-only investigation proves that proposed repairs work. No product repair is made here.

## Receipts and preservation

artifacts/assimilation-staging-participants-investigation-20261026/ contains the read-only cost
census/profile, summary.json, gate/counterexample.py/json, gate/findings.md,
history/historical-native-stage-audit.json and history/findings.md, plus
participants/evidence.json, participants/collect_evidence.py and participants/findings.md.
Private raw SQL is in ~/.local/share/fyralis/investigations/assimilation-staging-participants-20261026/.
All four preserved frozen runtimes match their manifests. Original and paused databases are used
only through server-read-only connections; no recovery is persisted. No allowances, pauses or
company data changed. Current/Journey and this report record the investigation; Decisions/TODO
remain unchanged because no implementation/policy decision or agreed deferral was made.
