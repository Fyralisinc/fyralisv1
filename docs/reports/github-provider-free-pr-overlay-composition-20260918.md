# GitHub provider-free PR-overlay composition — 2026-09-18

## Result

GH-K21 passes its provider-free engineering gate. An already sealed exact pull-request relationship
can now be composed with the current canonical PR Evidence and separate exact local base/head
checkouts into one ready changed-file graph and active overlay registration. No GitHub request,
model call or Think run occurs.

## Proven behavior

- Sealed custody is replayed under the exact acquisition authority and must match its receipt.
- The PR base must be the current single-Repository default composition.
- Fork heads, stale/narrowed authority, missing ready authored PR Evidence and checkout mismatch fail
  closed.
- The head generation reuses the qualified base policy and changes only exact commit and branch role.
- Only nonremoved provider-listed head files enter the ready graph.
- Removed paths and both sides of a rename enter the effective-view exclusion manifest.
- The overlay Evidence ID comes from the canonical current `READY_FOR_THINK` authored PR item and
  its trusted Repository commitment; matching provider-lifecycle Evidence must still say `open`.
  Neither value comes from an operator argument.
- Authority, Evidence and clean checkouts are rechecked after construction and before registration.
- Exact retries replay the ready graph, overlay registration and content-free receipt idempotently.

## Validation

Focused component and disposable-PostgreSQL tests cover the real GitHub importer, default graph,
PR custody replay, changed-file overlay build, canonical Evidence resolver, registry and operator
parser. The full 416-test GitHub/code-index/provider/architecture selection passed. Repository-wide
Ruff semantic checks, focused strict mypy, the contract snapshot and changed-file formatting passed.
The repository-wide formatting check remains explicitly non-green on the inherited 75-file
baseline; none of the GH-K21 files is among them. `make lint` could not run because `uv` is absent,
so its available constituent checks were run directly from `.venv`.

## Claim boundary

This is provider-free composition only. It does not prove live PR acquisition, GitHub provider
compatibility, checkout creation, model quality, production custody, deployment or activation.
An interrupted build can retain an unregistered ready generation as historical data; that graph is
not a default head and is unreadable through active overlay retrieval.
