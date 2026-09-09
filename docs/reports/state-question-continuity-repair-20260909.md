# State question continuity: implementation and qualification

Date: 2026-09-09. Worktree: `fyralis-rook-demo-stage`, branch
`codex/rook-demo-known-identities`. Main and the original Rook database remain unchanged.

## Status

The implementation is present in the demo worktree. This round's bounded checks have settled,
but semantic qualification is incomplete; the integrated 18/78/238-record rerun has not started.
Do not treat a completed model trajectory
as a passing semantic gate. This report distinguishes the two.

The work expanded beyond the central question-boundary repair into the independent runtime
packages in the approved plan and a broad regression run. After the user questioned the elapsed
time, the immediate work was narrowed to the remaining question-boundary check and this report.
No additional company-scale run was launched.

## What changed

An entry still uses the existing stable entry handle and `dimension` field. The model must choose
a precise maintained question before writing the answer. Distinct responsibilities and distinct
work assignments belong in separate questions. Participants, conditions, duration, effective time,
and proposed-versus-confirmed status stay with the relevant claim. A later report routes to the
existing question when it changes that answer; a new source or reporting date does not itself
justify another question.

The existing complete-answer REVISE operation remains. Confirmation that work started does not
confirm its proposed end date, and silence does not cancel that date. Explicit supersession,
withdrawal, and correction must change the warranted answer. No edit DSL, claim tuple schema,
automatic split operation, semantic judge, or additional mandatory model call was introduced.

The latest candidate also distinguishes concurrent activity from a condition on a responsibility.
“Ari is the reviewer while attending training” does not make training part of the reviewer answer
unless the source actually makes the role conditional on it. This addresses an observed failure,
not a deterministic guarantee that the model will choose the right boundary.

## What the live experiments establish

All artifacts below are under `artifacts/evaluation/state-question-continuity-v1/`. The runtime
trees, source fixtures, physical prompts/responses, persisted per-step State, and replay receipts
are retained separately. The model is `gpt-5.6-sol`, medium reasoning, with a 300-second timeout.
State formation uses supplied canonical identities; evaluator expectations never enter the model.

| Run | Execution result | Semantic finding |
| --- | --- | --- |
| `baseline-central-1` | Completed, 5 calls | Reproduced a broad roles answer, but retained August 7 in this smaller packet. The original omission is not inevitable, and context size has not been established as its cause. |
| `candidate-central-1` | Stopped at step 2 | The component harness lacked the Investigation store offered by its tools. The harness was repaired; this failed receipt remains. |
| `candidate-central-2` and `candidate-central-4` | Stopped on the July 15 confirmation | Native author identity was not available through the same named-person authority path as body bindings. Repair also changed a frozen sibling. These runs do not count as semantic successes. |
| `candidate-central-3` | Completed, 5 calls | Separate delivery/review/pairing understanding retained the proposed August 7 limit. One successful sample was insufficient to claim reliability. |
| `candidate-controls-1` | First-call timeout | No persisted State and no semantic verdict on the held-out controls. |
| `candidate-v2-central-1` | Completed, 4 calls | Stable delivery question and qualified pairing duration; unnecessary pairing context also appeared in the reviewer answer. |
| `candidate-v2-controls-1` | Completed, 12 calls | Delivery-only isolation, repeated-report no-change, supersession, withdrawal, measurement scope, conflict, and correction behaved well. A new Relay assignment was incorrectly appended to the old generic assignment question. |
| `candidate-v3-central-1` | Completed, 5 calls | Delivery and pairing are separate; August 7 remains proposed. Reviewer answer still repeats concurrent pairing activity. |
| `candidate-v3-controls-1` | Completed, 12 calls | Relay receives a separate entry and does not inherit Anchor dates. Ending Anchor pairing still rewrites the reviewer entry because the latter contains pairing context. The strict isolation gate therefore remains open. |
| `candidate-v3-legacy-1` | Completed, 1 live call after a scripted actual predecessor | Preserved the legacy question identity and August 7 as proposed. The resulting text omitted the earlier epoch-work scope. This is not a complete qualification-preservation pass or a formation proof. |
| `candidate-v4-central-1` | Completed, 5 calls | The reviewer answer excludes pairing; the pairing preserves August 7 and epochs as originally proposed. The July 15 confirmation was not attributed to Evan because the final provider renderer omitted authenticated-author metadata. This is a wiring failure, not evidence that the model ignored a supplied author. |
| `candidate-v4-controls-1` | Completed, 12 calls | Separate Relay scope; qualified duration, supersession, withdrawal, correction, measurement conditions and conflict preserved. Delivery-only change touched one entry and repetition touched none. Reviewer reaffirmation still causes an unnecessary REVISE; Quarry's delivery answer still mixes other staffing context. |

The controls inspect actual predecessor/successor IDs. In v3, the delivery-only change modified one
entry; the repeated report modified none; the new Relay scope added one independent entry. The
pairing withdrawal modified two entries, exposing the remaining unnecessary coupling. The
measurement retained 18,200 rows/second, uniform keys, four workers, and exclusion of skew and
Harbor. The final correction replaced the erroneous original August 7 term with August 5 without
restarting withdrawn work or undoing the later July 30 plan.

In the v4 controls, formation also keeps pairing out of the reviewer answer, and Relay has its own
assignment question. The July 20 reaffirmation nevertheless produces a redundant reviewer REVISE
that adds report chronology without changing the responsibility. Quarry's delivery answer also
absorbs task/review context and introduces uncertainty about the existing owner without an explicit
withdrawal. Thus clearer wording improves some boundaries but has not closed the strict semantic
gate. The 12-step control is complete. No further prompt-tuning cycle was started in this round.

Across the retained experiments in this repair bundle, 81 physical model-call attempts and 10
embedding requests were recorded, including failed and repeated qualification runs. This is a
development/qualification total, not the cost of one company ingestion. Repeated live trajectories,
the late provider-projection miss, and the unnecessarily broad regression run explain the long
elapsed time. Dollar cost was not calculated.

The late author-rendering repair is separately verified. `_compact_evidence` must include the
issued author handle, and `_compact_record_catalog` must retain that handle's Object when the source
is model-visible. The actual rendered-prompt tests cover present, absent, and withheld-author
sources. Frozen v2/v3/v4 live runtimes predate this final renderer repair; even their correct inferred
attributions cannot qualify the repaired projection. Current fingerprints are general prompt v66 /
protocol v32 and State-only prompt v67 / protocol v49. The final renderer repair has no live result.

## Answering and retrieval

`candidate-v2-qa-2` ran ordinary answering over a clone of the candidate's actual persisted State:
five questions, six model calls, seven embedding calls. Broad staffing and person/history answers
retained the proposed duration and distinguished proposal from confirmation. Terminal replay made
no additional model or embedding calls. The embedding work covered State versions and question/
Search queries; raw Evidence was not embedded.

The component trajectory does not drain production workflow outboxes. Its QA receipts correctly
say canonical semantic processing is incomplete. It is not a full production ingestion proof.

The subsequent `candidate-v2-recovery-1` test used a 256-character bootstrap budget and made an
actual Search. Inspection of the physical model request revealed that State hydration had already
supplied S028 before Search. The earlier preflight inspection of bootstrap alone was insufficient.
This run proves Search execution and call-free replay, **not recovery of initially missing source
meaning**. A source-dependent recovery gate and an as-known cutoff QA gate remain open. No
historical receipt is rewritten to conceal this qualification error.

## Independent runtime repairs

These repairs address separate failures and do not validate the semantic question-granularity
hypothesis:

- Project authenticated native source authors into authorized Evidence context and trusted State
  admission. Body bindings still determine the owning target. An author does not become the sole
  participant in a plural activity, and a forged display author does not grant authority. Reads
  respect the registry cutoff; later registration cannot retroactively change historical exposure.
- Aggregate independently checkable State language failures within the existing bounded repair
  path. Keep valid siblings frozen and commits atomic. Harmless non-person `It`/`Its` diagnostics
  no longer consume repair while unauthorized named people remain rejected.
- Use one narrow Learning quote matcher at both validation boundaries. Normalize whitespace and
  initial character case only; return the canonical source span. Changed numbers, negation,
  acronyms, and substantive wording remain invalid; formatting differences do not create extra cases.
- Give an empty-observation inquiry rejection specific feedback through the existing repair journal.
  Real gap observations can support investigation, but cannot establish an unsupported comparative
  belief. The shared per-seed repair bound remains; this is not an unchanged transport retry.
- Preserve the temporal guard: older status alone cannot overwrite newer status. Older compatible
  context can be incorporated with the Evidence establishing the current answer; no guard was relaxed.
- Freeze the optional Learning obligation before releasing the demo ingestion checkpoint. Drain
  it under separate status and call accounting; settled optional failure cannot rewind mandatory
  ingestion. Unknown in-flight work remains an explicit recovery boundary. This is checkpoint
  draining through the existing journal, not a new independent background worker.
- Add checkpoint pauses so the same frozen demo database can advance 18 → 78 → 238 records without
  reingesting earlier sources. The existing Rook company fallback is retained.

## Verification and proof boundaries

The broadest focused check passed 153 tests across schema/provider contracts, author authority,
language diagnostics, the retained Rook grounding failure, Learning quotes and inquiry repair,
Learning timeout/reference repair, migrations, and the component/demo runners. The log is retained
in the artifact bundle. After the late renderer correction, 67 provider/topology tests pass,
including four new author-visibility controls. These counts overlap and must not be added as
independent tests. Type checking passes for 138 source files; architecture and public contract
snapshot checks pass. Earlier focused app verification passed 39 tests after restoring the missing
company-year fixture from an unchanged local copy.

The broad first regression run is **not green**: 155 tests failed. Its unchanged log and node list
are retained as `full-suite-first.txt` and `full-suite-first-index.json`. Failures include absent
historical artifact files, intentionally frozen qualification manifests, and assertion/contract
mismatches. Log classification finds 122 missing-fixture failures, 2 frozen-runtime failures and
31 assertion/contract failures; this classification is not an adjudication of causality. Two
experimental reconciliation-provider expectation failures also reproduce against
the pre-change frozen runtime. This is not evidence that every other failure is pre-existing;
the remaining broad-suite failures are not fully adjudicated. Historical proofs were not regenerated
to erase failures. The restored fixture bytes have their own hash receipt.

No claim is made for general model reliability, production operation, automatic identity resolution,
automatic migration of broad existing State, or the full two-month company demo.

## Lifecycle and consumer inventory

| Category | Added/modified | Superseded/removed | Preserved or still open |
| --- | --- | --- | --- |
| Observed-State contract | Shared formation/routing and qualification instructions; tool/provider descriptions and fingerprints | Ambiguous question/container wording | Stable dimensions/handles, complete-answer operations, atomic writes and old receipts |
| Retrieval and admission | Native-author metadata, trusted exposure, hydration, registry cutoff, store-side authority checks | Assumption that a named source author must also be a body-bound subject | Owning-target binding and Person authorization; no raw-Evidence embeddings |
| Learning contract | Inquiry repair payload and shared canonical quote resolver; contract v18/prompt v21 | Duplicate quote-matching behavior and reference-only repair dispatch names | Existing repair journal/budget; historical completed v17 replay |
| Persistence | Migration 034 admits Learning v18 using the existing journal column | No historical migration removed | No new State schema, split lineage table, question registry, queue or worker |
| Composition and demo | Durable optional handoff, independent Learning call cap and staged pause | Inline Learning as a prerequisite to checkpointing in the demo path | Other synchronous consumers keep their existing path; no background-worker claim |
| Consumers | Assimilation/reconciliation prompt paths, QA, State store, history, embedding projection, provider schemas, experimental adapter projections, public exports | Private cross-component imports replaced with public exports | Experimental declarative reconciliation remains non-selected |
| Tests/artifacts | Versioned fixtures, frozen runtimes, actual persisted trajectories, rejection controls and replay | Assertions tied to superseded active contract versions updated where relevant | Original Rook DB/receipts, baseline failures, invalid fixture version and unsuccessful candidates |
| Later work | None introduced speculatively | No automatic restructuring/local-edit machinery built | Representation-only conversion stays explicitly deferred in TODO |

## Remaining gates

1. Close the remaining semantic isolation and legacy-scope failures using the retained negative
   cases; verify the final author-render correction in a bounded live check. This round's current
   trajectories and their adjudication are complete, but those qualification gates are not.
2. Prove genuinely source-dependent Search recovery, availability-bounded historical answering,
   and the source-complete/compact Q009 synthesis comparison.
3. Qualify State-history Learning over narrower State without requiring a learned belief where only
   an investigation is warranted, including company fallback.
4. Finish the relevant unresolved regression adjudication and freeze the integrated candidate.
5. Only after the prerequisite gates pass, begin the staged company demo and review each checkpoint.

These are outstanding qualification work, not completed features or new claims of authorization.
