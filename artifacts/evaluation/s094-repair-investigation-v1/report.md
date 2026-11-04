# S094 failure: relationship authorization and repair protocol

Investigation on 2026-09-09. Read-only database checks and deterministic repair recombination; no runtime changes, provider calls, or restart. Evidence: physical-018/019 under rook-grammar-resume188-v1/run; semantic run assimilation-batch:2b4332724eeef06c4613797b1c1bacab:1; probe.py/probe.txt in this directory.

## What happened

Record222, S094, is Zoe Hart's security-private reply to S080. It reports a staging authorization fix and passing regression reproduction, requires Tomas's operational check before reopening shared links, and explicitly preserves uncertainty about production exposure. Its single bound Object is Tomas Silva. Zoe is separately identified as native author.

The model proposed one Object-State call containing two revisions to Restricted staging trace review, plus a continue_investigation call. The revisions updated containment and exposure knowledge respectively, preserving staging/production uncertainty. The investigation continuation passed validation and was frozen, but remained uncommitted pending atomic finalization.

Admission rejected the State call with object_state_affected_entry_not_authorized. The repair removed the second revision and inserted withdraw_add with that existing entry's ID in the dimension field. There were no original ADDs. The repair validator rejected this as repair_add_withdrawal_invalid, and the runtime terminated unresolved_no_write after two calls and one repair.

## First failure: semantic relevance becomes a graph authorization gate

admission.py starts relationship reachability from bound_object_ids of current trigger Evidence. Native author IDs are available in the same AdmissionContext but are not included in this reachability calculation. It then traverses stored full_support_grounded_object_ids to reached owners, excluding owner self-reference as authorization for siblings.

The saved snapshot yields reached={Tomas Silva, Restricted staging trace review}.

- Containment entry: support-grounded Objects are document, Zoe, Tomas. Intersection excluding owner contains Tomas: eligible.
- Exposure-scope entry: support-grounded Objects are document and Zoe. Intersection excluding owner is empty: ineligible.
- Communication constraints entry likewise lacks Tomas, though no revision was proposed for it.

The model-visible Object is affected_existing and all three entries are labeled writable_observed_state. The hidden entry-level graph test is stricter than the shared displayed scope. The source actually discusses exposure, but textual relevance, the native author's identity and the reply-to-S080 link do not satisfy that gate. Additional Evidence retrieval cannot by itself change this trigger-root condition.

This is not a compartment/access denial, missing source, bad citation, or unissued entry. The safety rationale is legitimate: reaching an owner through one relationship should not authorize arbitrary sibling changes. However, the proxy used here does not capture the source's explicit semantic relevance. Blindly adding every source author as a root would risk turning a frequent reporter into a broad relevance shortcut; author identity and update relevance should remain distinct.

The proposal looks relevant and preserves uncertainty, but this investigation does not establish that every added clause is optimal for the document-scoped question. Structural acceptance and semantic quality remain separate.

## Second failure: repair feedback exposes the wrong granularity

The error identifies call1, which contains two revisions; it does not identify the rejected entry or show the failed relationship intersection. The repair prompt says to use current Evidence overlapping the exact entry, even though S094 was already cited and the decisive failure was graph reachability. That guidance is incomplete rather than an actionable description of this case.

The generic repair preamble starts with ADD accounting and withdraw_add despite an empty original add list. The response schema permits withdraw_add and accepts any nonblank dimension string; contextual legality is deferred until recombination. This exposes an inapplicable operation and permits an entry ID to pass its initial string validation.

Nevertheless, the prompt explicitly says revisions must be revised/closed or replaced by a reconsidered KEEP, with ABSTAIN available if unresolved. The model violated that instruction. We cannot infer its internal reasoning, but its output shows it attempted to abandon the rejected revision using the available withdrawal-shaped field. It correctly omitted the frozen investigation sibling.

A deterministic counterfactual replaces withdraw_add with a KEEP for the second entry and current-trigger reconsideration. Repair recombination accepts this and preserves the frozen investigation call byte-for-byte. This proves a legal protocol route existed; it is not proof that KEEP is the best semantic decision for the new exposure statement.

## Third failure: a recoverable response mistake becomes terminal

_validate_repair_additions rejects withdrawal keys not present among original ADDs. With zero ADDs, this response necessarily fails. It raises _StructuralResponse, which becomes terminal UNRESOLVED_NO_WRITE; it is not converted to another bounded correction. The remaining three semantic repairs were never offered, and the model never received the withdrawal error. This is not timeout, repair exhaustion, or intentional ABSTAIN.

Atomicity protected the database: the valid-looking containment revision and frozen investigation continuation were not partially committed. Earlier completed batches remain preserved. Atomicity itself is not the flaw; the terminal classification of this correctable mistake is.

## Why tests missed the compound failure

Existing tests separately cover rejecting unauthorized affected entries, rejecting invalid withdrawals, and requiring repair disposition accounting. They establish the gates, not that an ordinary semantically relevant source can navigate all gates with clear feedback. Missing coverage is the composition: source author distinct from bound addressee, sibling entries with different relationship sets, multiple revisions in one call, an accepted frozen sibling, and a malformed attempted withdrawal with repair budget remaining.

## Smallest coherent repair direction

1. Decide and expose exact entry update eligibility consistently. Preserve identity/access checks and the protection against arbitrary sibling changes; do not hide semantic relevance behind an owner-wide writable label and an undisclosed graph intersection.
2. Include the rejected entry ID, operation and actual failing condition in diagnostics. Generate repair guidance for operations actually present. Do not suggest ADD withdrawal for revision-only failures; list KEEP or ABSTAIN when they are the valid alternatives.
3. Classify a wrong withdrawal as a bounded correctable response error, retaining the original repair obligations and frozen siblings. Do not silently discard the revision or commit partial writes. Preserve identical behavior on journal replay.
4. Reproduce this exact case plus negative controls and interrupted repair before another live continuation. Do not merely increase retries or remove grounding wholesale.

No fixes implemented in this investigative turn. The run remains stopped with checkpoint217 and later committed sub-batch progress preserved.
