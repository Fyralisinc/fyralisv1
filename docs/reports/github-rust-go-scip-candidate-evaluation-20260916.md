# Rust and Go SCIP candidate evaluation — 2026-09-16

## Conclusion

Neither evaluated matrix is admissible for the complete Fyralis Level-2 graph. Both can answer the
frozen exact cross-file definition and call-site navigation questions, but neither produces a
lint-clean artifact that also answers the required implementation question.

This is a useful negative result. It prevents Fyralis from treating a code-intelligence index as a
precise implementation or impact graph merely because it contains many occurrences.

## Frozen questions

The immutable sanitized corpus in `tests/code_index/fixtures/scip_rust_go_v1/` asks the same three
semantic questions in Rust and Go:

1. Does a cross-file type/trait/interface use navigate to its exact definition?
2. Does a method call navigate to its exact declared method?
3. Does the interface or trait expose the concrete implementation relationship?

The evaluator matches exact SCIP symbol identity and exact expected source locations. Missing or
ambiguous occurrences fail. A candidate is admissible only when every frozen question passes and
an independently pinned SCIP CLI reports a clean lint result. The evaluator emits no graph edge and
the fixture explicitly authorizes neither graph import nor runtime activation.

## Exact tool matrices

| Component | Version | Artifact SHA-256 |
| --- | --- | --- |
| rust-analyzer standalone | `0.3.3049-standalone` | binary `8500d7c69a9b3df8929f06f6b95c42364ac83bc9aa6ae5fed22051ab87d0aa8a` |
| scip-go | `0.2.7` | release archive `5bfe39016ca04f5b3b1cce41d1b63ea120a7d7e93b55407bfb17a6b02d18135a` |
| Go toolchain | `go1.23.8` | Linux-amd64 archive `45b87381172a58d62c977f27c4683c8681ef36580abecd14fd124d24ca306d3f` |
| SCIP validation CLI | `v0.10.0` | release archive `eeb28ebbff443c01609fb1691809958f3f0c7a8651af689a5bc8560061cd8ab0` |
| SCIP JSON diagnostic CLI | `v0.5.1` | binary `234383e78a6582af5f05323924ee9946862cb4efc5da640d06b03389411e55b4` |

The older CLI is used only for its stable camel-case JSON diagnostic representation understood by
the local evaluator. Admission is controlled by the current pinned `v0.10.0` lint result.

## Results

| Language/mode | Lint | Questions | Definition | Call | Implementation | Admissible |
| --- | --- | ---: | --- | --- | --- | --- |
| Rust/rust-analyzer | clean | 2/3 | pass | pass | missing | no |
| Go/scip-go with implementations | non-clean | 3/3 | pass | pass | pass | no |
| Go/scip-go `--skip-implementations` | clean | 2/3 | pass | pass | missing by construction | no |

Rust indexing took 3.72 seconds and 472,940 KiB peak RSS on the three-file fixture. Clean Go
indexing without implementations took 0.06 seconds and 12,940 KiB peak RSS on the three-file
fixture. These are tool-startup observations, not production sizing results.

The full Go artifact's implementation edges pointed from `Memory` and `Memory.Load` to the
interface symbols and answered the frozen question, but both SCIP CLI `v0.5.1` and `v0.10.0`
rejected those relationship targets. Fyralis does not bypass lint to retain them. rust-analyzer's
clean artifact did not emit a trait-to-implementation relationship at all.

## What this permits

The result supports further exact-public-commit evaluation of definition/reference and call-site
navigation as a separately named partial capability. It does not permit importing relationships
into the graph, claiming trait/interface implementation coverage, deriving impact, activating
retrieval, invoking a model, or enabling Think.

Before any partial capability is implemented, its contract must distinguish “reference
navigation” from “call edge”: matching a symbol at a syntactic call site proves navigation to the
declared method, not dynamic dispatch, runtime reachability, or complete callers. Representative
Alpen runs must also pass build discovery, lint, deterministic replay, resource bounds and exact
question scoring on a larger frozen question set.
