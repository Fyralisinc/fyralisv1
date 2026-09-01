# Object belief reconciliation v2

This frozen benchmark qualifies the first twenty Evidence events from `fyralis-world-model-v1`
under the accepted Object-local belief-reconciliation policy. The source benchmark remains
immutable; this package records the intentional assessment-ownership correction and the expected
belief topology for the new reconciliation engine.

Each `cases.jsonl` row identifies the Evidence event and exact logical effects. Logical belief IDs
are evaluator-only names: they are never shown to the model and do not create a runtime ontology.
`checkpoint_020.json` freezes the six active beliefs required after E020.

Important semantic differences from the older gold are explicit: an assessment belongs to the
Object being assessed with its speaker preserved as attribution; unchanged independent reports
support an existing belief rather than create a revision; and Security approval completion revises
Orion out of the obsolete blocked-pending-approval wording before deployment is confirmed.

Changing expected semantics requires a new benchmark version. `manifest.json` seals this package
and pins the exact source benchmark manifest digest.

Version 2 changes one semantic expectation from v1: E019 retains E018's tentative attributed causal
assessment while adding Nimbus's independently confirmed capacity condition. The resulting revision
therefore extends predecessor meaning instead of replacing it. All other cases and the E020 active
belief set are unchanged.
