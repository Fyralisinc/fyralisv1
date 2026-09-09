# Rook first-18 live pilot — State formation failed

Run: artifacts/evaluation/rook-downstream-v1/live-7c7d11222127
Database retained: fyralis_rook_downstream_86b27f93def6
Cutoff: July 3, 2026, 23:59:59 UTC. 18 records and Q001–Q003 only.
Limits: 32 model / 128 embedding attempts. Actual: five model, zero embedding calls.
Source/runtime invariance passed. No later source records were ingested.

The executor completed its four operations and all three answers replayed without calls.
However, its completion receipt is operational only: the model proposed 19 State additions across
nine Object updates plus an investigation, admission rejected multiple calls, and the bounded repair
abstained. The whole uncommitted proposal was discarded. Saved State is empty. Automatic Learning
ran its frontier and returned no_work, without provider calls. All three QA answers used bootstrap
Evidence; none invoked Search. Neither State embeddings nor substantial Learning were exercised.

## Confirmed causes

The staging adapter supplies source metadata but omits `native_signal_type`. Current admission
requires this on State basis Evidence (`admission.py`, admit_epistemic_form); absent metadata raises
object_state_signal_type_missing even for attributed reports. The actual first provider packet has
no signal_type_catalog. The no-call composition and ingestion controls never exercised this semantic
admission contract. This is a concrete adapter integration gap.

Additional proposal calls fail object_state_entry_basis_not_bound_to_target. The supplied span ledger
is not an exhaustive ownership/basis association contract; inspect each proposed target and source
before changing those bindings. Do not infer that every rejection requires relaxing admission.
The actual repair prompt ends its fourth diagnostic at `call_4:object_st`; the repair response cites
that truncation and the absent signal-type catalog before abstaining. No fixes or rerun were made.

## Answers reviewed separately

Q001 preserves the conditional July24, single-region shadow scope, unchanged operational dashboards,
and differentiated owners. Q002 distinguishes the two Alexes and Harbor/Relay work; identity itself
is supplied, so this is not discovery proof. Q003 preserves the unanswered backup-lifecycle boundary
and avoids inventing a deletion deadline, but omits the explicit July2 date in the expected detail.
These are source-reading results, not proof of durable company understanding.

Original receipt, provider prompts/responses, ingestion ledger, operation snapshots, Learning journal
and database dump remain intact. pilot-review-v1.json records the separate semantic failure without
rewriting the operational receipt. Next repair should supply valid source-type semantics through the
existing adapter, investigate the rejected target/basis pairs and preserve full repair diagnostics,
then repeat only this bounded pilot. No larger run is qualified.
