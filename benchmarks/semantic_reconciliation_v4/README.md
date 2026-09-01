# Semantic reconciliation benchmark v4

This frozen benchmark preserves the fourteen v3 company scenarios while replacing sparse existing-
belief output with total issued-belief decisions.

The model-facing contract is:

- every issued current belief appears exactly once as `current`, `unaffected` or `remove`;
- `current` plus a null answer means unchanged, while a non-null answer means changed;
- `unaffected` uses an exact empty/null shape and creates no typed State effect;
- a new belief uses `current`, a new stable question and a non-null answer;
- trusted parsing rejects missing, duplicate and wrong-owner decisions before deterministic
  compilation;
- lifecycle remains absent from the model contract.

V4 also corrects defects exposed by the immutable v3 live gate. SR11 requires both independent
SUPPORT for the still-enacted rule and CLOSE for the completed review. The semantic scorer accepts
ordinary plural morphology, and the SR04 expectation treats Friday plus migration-window meaning as
equivalent regardless of word order.

V1 through v3, all raw live receipts and every adjudication remain immutable.
