# Why Alpen opened and accumulated inquiries instead of completing the Learning loop

Date: 2026-10-09. Read-only investigation of frozen continuation215, with current
code compared against the actual saved v36 Learning candidate and the frozen
Alpen worker. No new inference, product implementation, inquiry mutation, company
database migration or canonical worker action occurred.

## Finding

The upstream question-quality failure is opening selectivity. Assimilation repeatedly
turned missing implementation, deployment or verification evidence into persistent
inquiries, with a plausible operational consequence as its materiality justification.
The historical v80 policy already prohibited routine uncertainty and preferred the
highest-consequence upstream unknown. Structural admission verifies evidence/access,
identity and review coverage; it does not establish that a proposed question deserves
persistent research. The recorded output shows an assurance-checklist pattern despite
the stated selectivity policy. Missing Learning dispatch does not explain why these
questions were opened, and should not have been presented as the primary cause of
their quality. Not all100 questions are trivial; some concern consequential security,
design and commercial decisions.

The lifecycle failures below explain persistence and failed follow-through:
The executed Alpen path was ingestion with passive inquiry handling. The intended
independent Learning consumer was never constructed or run there. More seriously,
Learning's resumption contract excludes ingestion-created inquiries: it can see
their questions for novelty checking, but does not receive those cases as resumable
work. Passive activation then mostly produced automatic keep-open effects. When
Learning was finally tested, it selected fresh questions and failed at the already
full inquiry pool after saving its final proposals.

My earlier explanation, "Learning had not run against the backlog," was incomplete.
Starting the existing worker alone would not have repaired that origin restriction.
Learning can independently investigate related State and can reuse an ingestion
inquiry through novelty lookup; those abilities do not provide the missing direct
resumption and closure handoff for that inquiry's original case.

## Intended behavior versus exercised behavior

The [background plan](../plans/fyralis-v1-background-learning.md) decouples Learning
from ingestion latency: five completed batches make work due, a separate consumer
drains frozen State, and failure must not block ingestion. The
[selectivity plan](../plans/fyralis-v1-investigation-selectivity-and-convergence-plan.md)
describes material uncertainty as temporary case state, with precise activation,
research, working-state progress and evidence-grounded closure. The scientific
loop adds hypothesis testing and reusable understanding. These are complementary
paths; neither merely recording questions nor completing source publication proves
that the company-learning cycle is operating.

The frozen source has 335 completed batches, 3,119 observed State versions, no
synthesized State versions, zero Learning batches, zero Learning seeds and zero
background Learning jobs. All 177 inquiry creations came from assimilation.
The [local source runbook](../runbooks/company-sources-local-v1.md) explicitly
requires starting Learning in a separate process. The Alpen harness did not do so.
This is an operational composition gap in this exercised path, not evidence that
every supported application path disables Learning.

## Reconciled measurements

| Observation | Verified result | Meaning |
| --- | ---: | --- |
| Opening admissions | 190: 177 opened, 13 reused | 188 model opening proposals plus two scripted recovery openings account for all admissions |
| Current inquiry states | 100 open, 75 expired, 2 resolved, 0 rejected | Most questions were neither answered nor semantically rejected |
| Activated cases | 261 | Activation was passive selection, not completed investigation |
| Keep-open events | 259 | Two other activated cases resolved |
| Explicit model continuations | 20 | Recorded semantic follow-through was uncommon |
| Host fallback keep-open events | 239 of 259 | A surfaced case omitted from the model's decisions was preserved automatically |
| Open-case recorded progress | 86 zero, 14 positive | These operational counters are not independent quality judgments |
| Latest effects on open cases | 84 keep-open, 16 no effect | Even many revisited cases lacked an explicit lifecycle decision |
| First full pool | Canonical batch279 | Another 56 batches completed before the335 cutoff |
| Actual Learning discovery | 100 question strings, 0 resumable cases, 3 fresh seeds | Existing inquiries oriented duplicate checks but were unavailable for direct resumption |

The two scripted openings were recovery recreations of previously expired Bridge
UI and prover-network questions. Their zero-call source rows are not additional
live Learning discoveries. The 177 rows contain 175 distinct exact question
strings; the two repetitions are historical expired/open pairs, not exact-text
duplicates simultaneously open.

All 335 normalized model-attempt receipts and 339 assimilation-run lifecycle
receipts were inspected. The 339 include non-batch recovery runs. Native tool logs
were matched to 144 source batch outcomes through133 preserved lineage bundles:
they contain269 completed Searches. There are no rows in the source's ordinary
`semantic_runs.searches` journal, so that journal alone cannot establish zero
native Search. This audit does not claim complete native-log coverage of all335
batches or that every missing fact was retrieved.

## Confirmed causes

### 1. Plausible operational materiality passed without demonstrated research value

Seventy of the100 open inquiries were created under
`semantic-object-state-only-v80-native-plural-perspectives`. Its preserved runtime
in `main-continuation-20261001-61` explicitly says routine monitoring is insufficient,
prefers the highest-consequence upstream gating unknown, and permits omission of an
opening that is not worth making. This is not simply missing prompt guidance.

The opening records show how that threshold was interpreted. The baremetal-binaries
case asks whether reviewer approval is now configured and demonstrated by a publish
run; its justification is uncertainty about an artifact-publication control. The
development bridge CD case asks whether YAML and replica drift were repaired; its
justification is that deployment ability affects delivery. The backup-alert case asks
for a genuine Slack delivery after routing and muting were verified. These may matter
operationally, but an absent confirmation plus a broad consequence does not by itself
establish the value of persistent company research. The same pattern can turn many
ordinary tickets into separate follow-up cases.

`Admission.bind_investigations` binds issued seeds/focus Objects, checks authority and
normalizes the supplied question, materiality and resolution condition. It does not
judge the supplied materiality. `validate_opening` checks duplicates and novelty-review
coverage; `review_inquiry_opening` explicitly leaves semantic judgment to the model.
This separation is intentional in the original selectivity plan: trusted code checks
structural authority. It means accepted admissions cannot serve as proof of selective
question quality. A precise acceptance-test checklist and a distinct resolution scope
can satisfy the contract while contributing little new company understanding.

The measured output supports a failure to apply semantic selectivity. It does not
identify an exclusive internal model cause, establish that every operational question
is inappropriate, or classify all100 questions as trivial. The repair priority is to
qualify which unknowns merit research and which should remain qualified observed State
or source-local uncertainty, before making the system better at processing every
existing case. Legitimate consequential decisions remain eligible. Broader mechanism
questions should be compared with isolated verification checks on the same sources.

### 2. The five-batch cadence was eligibility, not an automatic dispatcher

The actual frozen `runtime/scripts/alpen_worker.py` calls `compose_runtime` with
the assimilation/identity provider, capabilities and embeddings. It omits
`scientific_learning_model`. Composition defaults that parameter to `None`, and
therefore both `scientific_learning_loop` and `learning_worker` are `None`.
The driver only runs `SharedIdentityBatchRunner`; it neither starts another
Learning process nor calls its worker.

`BackgroundLearningWorker.run_once` evaluates the five-batch rule only when called.
The maintained `scripts/run_current.py learn --watch` supplies a Learning provider
and polls that worker. A cadence constant and completion receipts cannot launch a
process. The separate-process design correctly isolates ingestion failures, but
the exercised run had no consumer, supervision or assertion that Learning was
operating. Its success gate checked exact source-route publication, not Learning.

### 3. Learning's resumable inquiry population is restricted by its producer

Discovery issues all authorized open question strings, then builds resumable cases
using an inner join from `investigations.created_by_run` to
`learning_seeds.seed_id`, restricted to Learning scope and access digest. This
retains original Learning seed population and target. It also excludes ordinary
assimilation-created inquiries, which have no such seed.

In this source, the join admits zero of100 open inquiries before any additional
new-State relevance filter. The actual saved model request confirms100 strings
and zero resumable cases. All three returned seeds have a null
`resume_investigation_id`. The same restriction exists in the executed v36 copy
and current v37 code. A model cannot nominate an excluded inquiry for resumption:
trusted discovery rejects unissued inquiry references.

Therefore the shared persistence primitive is not a shared lifecycle. Learning's
future-evidence/resumption machinery works for its own inquiries, while ingestion
inquiries remain dependent on ingestion's passive activation. A new learned
conclusion about related State does not automatically close that original case.

### 4. "Kept open" frequently meant no explicit semantic update

The Semantic Loop adds a `KEEP_OPEN` decision with reason
`surfaced_without_semantic_update` for every activated inquiry the model omits.
It retains the existing working state and next-needed step and supplies no new
supporting Evidence. This is the source of239 keep-open effects, verified by
matching activation handles against normalized explicit continuation calls.

The fallback protects unresolved questions from accidental deletion. It also
means that an activation or successful batch does not prove that the model
investigated or advanced the case. The store increments no-progress; after three
such evaluations it suppresses broad `focus_resolution` activation. Exact-focus
and direct-lineage routes remain eligible. This controls repeated prompt exposure
without scheduling deeper follow-through, changing lifecycle status or freeing
capacity. Some open cases have eight, ten or eleven no-progress evaluations.

These receipts prove no explicit decision was recorded; they cannot prove what
the model internally considered. Ingestion can still write useful State while
leaving inquiry lifecycle unchanged.

### 5. Correctly preserving uncertainty removed the old capacity release

The75 expired cases all have `inactivity_window_elapsed`; they were not answered.
The recorded Alpen recovery decision stopped treating unrelated bulk ingestion
sequence as a reason to expire an inquiry. Current activation accordingly performs
no sequence-based expiry. That is an appropriate epistemic guardrail.

The fixed100-open limit remained, while direct Learning follow-through for
ingestion-created cases was absent and passive semantic closure was rare.
Preservation, weak follow-through and a finite pool consequently interacted to
produce saturation. Reintroducing blind expiry would release slots while hiding
unanswered questions; saturation alone does not justify doing that.

### 6. The policy permits fragmentation by resolution scope

The lookup ranks lexical/focus candidates and validates review coverage and a
novelty explanation. It leaves semantic equivalence to the model. Complete-catalog
review IDs may be attached by the host, so receipt coverage is not proof of an
independent equivalence judgment. The model still supplies novelty or reuse.

Two open STR-3251 questions illustrate the consequence. One asks whether the
message-payload guard was moved before allocation; the other asks about MsgPayload
and VarVec bounds across the issue's scope. They share the exact originating
Evidence record. The second opening reviewed the first and explicitly justified
the broader decode-path scope. This was not a missed lookup candidate. It is a
strong consolidation candidate, but this audit does not adjudicate the pair as
strictly equivalent or authorize merging it.

Much of the pool asks whether a fix, deployment, security control or acceptance
test was actually completed. These can be material questions. The current policy
does not require them to form a compact evolving case or a reusable causal theory,
so it permits more persistent questions as scopes and assurance needs change.
Count100 alone does not prove all those openings were inappropriate.

### 7. Full capacity was discovered after acknowledging the final proposal

Native submission preflights novelty/reuse, saves the accepted model response, and
then publishes effects. Opening validation does not preflight capacity. The store
checks the tenant count transactionally during `apply_effects`; Learning passes a
hardcoded `max_open=100`. `InvestigationCapacityExceeded` is not handled there as a
recoverable publication condition. All three saved Alpen proposals therefore
failed, and pass recovery hit the same condition. No learned State, new inquiry
or completed pass was published.

Transactional enforcement is necessary because capacity can change after a
preflight. The failure is that saturation is neither conveyed as useful selection
context nor represented as a safe publication-blocked outcome. Increasing the cap
would bypass this instance without repairing dispatch, shared resumption or case
quality; it could simply permit more questions.

## What the source-level cases show

All100 open question texts were reviewed. Detailed case inspection covered five
open questions (including both STR-3251 scopes) and both resolved controls, with
18 complete original records across four selected Jira source scopes plus their
inquiry and State basis. This is not a semantic answerability audit of the whole
pool or the entire26,351-record corpus.

| Case | Source finding | Implication |
| --- | --- | --- |
| STR-3251, two open scopes | Source says Done but a comment says PR1829 may fix it and needs checking; a confirmed old allocation-before-cap issue is shared by both inquiries | Verification uncertainty is legitimate; duplicate/consolidation policy is a separate issue |
| STR-4332 cross-talk | Later reports distinguish completed noise suppression after the optimus park from a separate stale-payout alert, with changed/partial closure criteria | Some local questions can narrow as the mechanism changes; preserving the original assurance checklist without scientific follow-through can retain stale scope |
| STR-3309 direct-call guard | Done is recorded, but captured records show the problem and proposed fix without implementation/test proof | Closing purely from status would manufacture stronger certainty |
| STR-4409 Testing II | A closing report says confirmation happened directly, while retention/cleanup and whether Testing II is expected remain unclear | The question needs precise separation of completion, confirmation and the remaining decision |
| Mainnet Slack alerts, resolved | Later report describes a firing and resolved test reaching the intended channel and notification counters | Passive closure works when decisive evidence matches the original condition |
| Electrs, resolved | Later report establishes tip, readiness, sustained memory behavior and index size | Evidence-grounded local resolution is possible without a learned generalization |

Observed State already preserves the STR-4332 distinction between parked-source
quiet, a narrower payout silence and unverified permanent magic-byte isolation.
Thus the inquiry problem is not proof that ingestion lost every causal distinction.
It is the missing autonomous follow-through across cases, and the inability to
use that follow-through to manage the inquiry lifecycle.

## Why the existing proof did not catch this

Inspected worker tests supply a Learning loop, create completion fixtures and call
`run_once` directly. They qualify cadence, frozen drainage and recovery under an
already-started consumer. Inspected future-evidence/resumption tests create their
inquiries through Learning. Neither setup exercises the missing Alpen dispatcher
or the ingestion-to-Learning inquiry handoff. This is a boundary-coverage finding,
not a claim that the whole test suite was rerun or every test was inspected.

The prior126-check read repair establishes selected-read mechanics. It cannot
prove worker deployment, origin-neutral resumption, full-pool recovery or deep
semantic learning. Likewise the live screen's three researched explanations are
not evidence of a successful publication cycle. The old three-Search limit did
not cause a missing worker or the zero-resumable population; more depth alone
cannot repair those boundaries.

## Smallest proposed repair sequence — not implemented by this audit

1. Qualify opening value and consolidation on the same frozen company evidence.
   Compare a routine missing confirmation, a genuinely consequential waiting
   decision, overlapping scopes and a reusable cross-case finding. Require a
   concrete account of how an answer changes company understanding or an actual
   decision; generic operational severity alone is insufficient. Preserve legitimate
   uncertainty in observed State without automatically creating a research case.
   Fewer rows alone is not the semantic gate, and no additional model judge or
   schema is justified by this audit.
2. Make the exercised source runner explicitly own starting and supervising the
   existing independent Learning consumer under the same principal and frozen
   authority. Preserve ingestion independence. Prove a real fifth-batch dispatch
   and an inspectable failed/paused consumer; do not equate "due" with "running."
3. Provide authorized origin-neutral inquiry resumption using the existing inquiry
   identity, original question/focus, seed Evidence and observed State. Do not fake
   a historical Learning seed or turn working-state text into factual support.
   Prove an ingestion-created inquiry can be researched, advanced and closed by
   Learning, with stable identity, source authority and replay.
4. Handle transactional capacity as durable publication backpressure in existing
   journals, preserving the exact final response and accepted siblings. Prove a
   full pool stops safely and can later publish that response without rerunning
   discovery or fabricating closure. Capacity must remain checked at commit.
The first tests the upstream product-value/policy failure; the remaining three
address concrete lifecycle boundary failures. Source-complete narrowing and closure
also need qualification; more closed questions alone is not a semantic gate. Any future
implementation needs its own lifecycle inventory and frozen source-first gate.
No adoption decision or user-agreed deferral was made in this analysis.

## Evidence and lifecycle

Versioned audit exports, calculated receipts, source scopes, saved discovery,
native-log lineage and source hashes are referenced by
[validation.json](../../artifacts/learning-inquiry-root-cause-alpen335-20261009/validation.json).
The opening-priority correction additionally records the historical v80 policy,
current admission paths and sampled opening justifications in
[opening-priority-followup.json](../../artifacts/learning-inquiry-root-cause-alpen335-20261009/opening-priority-followup.json).
Private full company records remain under
`/Users/rachinkalakheti/fyralis-company-trial-alpen/learning-inquiry-deep-audit-20261009-01`.

Added: this report and versioned analysis receipts. Modified: current/journey and
the reusable boundary lesson. Superseded: the earlier explanation that merely
starting Learning would make it resume the existing backlog. Retired/deleted:
nothing. Preserved: every historical bundle, database, migration, inquiry status,
failed response, runtime and unrelated checkout change. Deferred: no explicit
agreement; proposed repairs remain unimplemented. No runtime contract, schema,
configuration, dependency, test or model setting changed. Decisions/TODO remain
unchanged because no implementation choice was adopted and no deferral was agreed.
