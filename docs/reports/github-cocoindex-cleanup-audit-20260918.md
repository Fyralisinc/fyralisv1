# CocoIndex post-selection cleanup audit

Date: 2026-09-18

## Decision

Do not delete the owned Python/Rust/Go analyzers or their direct Tree-sitter grammar packages. They
are not an obsolete parallel generic chunker in the selected application path: the CocoIndex profile
actively invokes them to retain exact symbols and structural relationships for those languages. The
representative Alpen result's 11,428 symbols depend on this enrichment.

Do not yet remove the owned service profiles either. No active GitHub application or composition
script selects them after CX-4, but current specialized, unactivated engineering lanes still use
their contracts:

- the Python profile is the currently implemented host for strict Python SCIP import and exact
  reference navigation;
- the multi-language identity remains part of the qualified Go language-server snapshot/navigation
  contracts; and
- the earlier public exact-tree qualification recomputes the owned Rust/Python/Go baseline used to
  verify retained source provenance before the CX-3 comparison.

Deleting these items now would either remove qualified semantic capabilities or force a second
unmeasured migration into a cleanup boundary. That would violate the repository's simplicity and
replacement-lifecycle rules.

## What was retired

The owned profiles are retired as generic *application selection*. CX-4 already removed their only
active company-trial selector. A new architecture regression scans all `fyralis.app` modules plus
the company-trial composition script and rejects imports of the legacy profile-selection, grammar-
bundle or chunk-policy constants. This prevents an application from silently switching back while
allowing the specialized code-index and historical qualification owners to remain explicit.

No runtime source, schema, migration, dependency or historical artifact is deleted in this audit.
The old profiles are not part of deployed composition; production activation remains absent.

## Exact later cleanup gates

1. Decide whether Python SCIP exact-reference import remains a product capability. If yes, qualify
   it over the CocoIndex generation's retained Python symbols before removing the Python service
   profile. If no, retire its public contracts, tests and reports explicitly.
2. Decide whether the Go point-navigation lane will be composed. If yes, migrate its exact snapshot
   identity to the selected CocoIndex generation and rerun custody/admission/navigation gates. If
   no, retire that candidate as one bounded historical subsystem.
3. Replace the CX-3 baseline verifier only if a new exact source-provenance mechanism can reproduce
   the frozen public receipt without the old profile. Preserve the original receipt and report.
4. Search again for all constant, analyzer and grammar consumers. Remove a dependency only when no
   selected enrichment or specialized capability imports it.

Until those facts are resolved, the smallest correct architecture is one selected generic chunk
profile plus explicit language-specific enrichment and dormant specialized qualification profiles.
It is not two accidental active generic architectures.
