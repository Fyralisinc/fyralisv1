# Semantic reconciliation benchmark v3

This frozen benchmark preserves the fourteen v2 company scenarios while tightening the remaining
unchanged-answer boundary.

The model-facing contract is:

- a new belief supplies `stable_question` and a non-null `current_answer`;
- an existing belief supplies its issued handle and `current_answer: null` when unchanged;
- an existing belief supplies a complete non-null answer only when its meaning changed;
- trusted code restores unchanged issued bytes and derives SUPPORT versus NO_CHANGE from source
  lineage;
- lifecycle remains absent from the model contract.

V3 also corrects two evaluation defects without rewriting v2: stable-question meaning may be
completed by its current answer, and closure ending semantics are scored independently from literal
wording. SR14 now follows the active epistemic ceiling: a newsroom completion claim closes the
visible readiness assessment but does not itself establish governing release status.

Restricted independent corroboration is required SUPPORT. It may add restricted provenance but
must not hide or revise the public belief.
