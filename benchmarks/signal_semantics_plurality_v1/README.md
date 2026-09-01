# Signal semantics and plurality v1

This frozen benchmark isolates the semantic failure discovered by the 500-signal Object-belief
reconciliation run. It tests whether record-local observations remain scoped and attributed while
one compact current belief preserves material plurality.

The benchmark is independent-case rather than a scale simulation. Each case supplies exact Source
Descriptors, exact signal-type descriptions, visible Evidence, optional current belief basis and a
hard expected disposition. Required meaning is fragment-based so equivalent wording can pass. One
belief change is permitted; one belief per report is always a failure.

The contract-perfect output is a provider-free plumbing control, not evidence that a live model
understands the cases. Changing any case or expected meaning requires a new benchmark version.
