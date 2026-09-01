# Signal semantics plurality v4

This frozen extension preserves all 18 v3 plurality/saturation cases byte-for-byte and adds ten
consequential-reconciliation cases. The new cases test the four independent admission outcomes
(Evidence only, State only, Investigation only, and State plus Investigation), bounded Search,
Investigation continuation, reusable State-backed resolution, rejection, and cooling.

The benchmark's semantic rule is:

> State is consequential current understanding. An Investigation is consequential unresolved
> understanding. Retrieval may be broad, but persistent writes remain narrow.

`cases.jsonl` is byte-identical to frozen v3. `consequential-cases.jsonl` is evaluated through the
actual `BeliefReconciliationRequest`, `BeliefReconciliationOutput`, and `compile_reconciliation`
contracts. Contract-perfect provider-free results prove fixture/compiler/scorer coherence only;
live-model quality and scale require separate receipts.
