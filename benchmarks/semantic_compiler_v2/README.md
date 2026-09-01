# Semantic compiler v2

This benchmark preserves the v1 semantic scenarios, removes lifecycle labels from the fixture
contract, and adds paired controls for independently changing stable questions.

The two new controls prove both directions of separability: a dependency can close while an
execution phase remains unchanged, and an execution phase can change while the dependency remains
unchanged. This is the general semantic-identity property; it is not a domain-specific instruction
given to the model.

`identity` and `optional_actions` are evaluator-only acceptance metadata. They are never rendered
into model requests. The scorer accepts bounded synonymous dimension labels only when the combined
dimension and statement retain the required meaning, while owner, operation, issued authority,
Evidence basis and access-scope rules remain strict.

`manifest.json` freezes this version. Historical v1 fixtures and receipts remain immutable.
