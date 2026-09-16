# Alpen Rust/Go Level-2 candidate quality — 2026-09-16

## Executive result

The exact public Alpen Rust and Go repositories do not qualify either evaluated SCIP matrix for
Fyralis graph import. Both tools answered four of five pre-frozen partial-navigation questions, but
both representative indexes failed independent SCIP lint at very high volume. No candidate edge is
imported, persisted, retrieved, embedded or shown to Think.

The practical architecture remains:

```text
exact commit -> Tree-sitter Level 1 graph (qualified)
             -> semantic candidate index (diagnostic only; rejected)
```

This result is stronger than a synthetic-only pass: it shows the current tools are useful for some
navigation, but their representative artifacts are not safe as authoritative graph projections.

## Frozen evaluation

Five questions per language were committed before index evaluation. The Rust set covers
`BlockSubmitter`, `TaskStore` and `ReceiptStore` references plus two method-call sites. The Go set
covers `frontend.API` and `constraint.Blueprint` references plus three interface method-call sites.
The question manifests bind the exact repository IDs and commits:

- Rust: `alpenlabs/alpen`, repository `795558005`, commit
  `3ff81c5b69ee3d791e11c62dc272ed5989b81e6c`.
- Go: public Alpen fork `alpenlabs/gnark`, repository `986979814`, commit
  `56ce84b08e0e53c3e6324fc51bf5220c7c1f224e`.

As in Level 1, the Go fork proves tool/corpus behavior, not authoritative first-party ownership of
the upstream gnark decisions.

## Rust result

rust-analyzer `0.3.3049-standalone` used the Repository-pinned nightly `2026-09-01` toolchain,
excluded vendored libraries and used four analysis threads. Its SCIP CLI necessarily invokes
`cargo check --compile-time-deps` for out-dir discovery. The run therefore occurred in a Bubblewrap
sandbox with no network, no real home directory, read-only source/toolchain/cache inputs and only a
disposable output directory writable. Build-script and proc-macro analysis was disabled in the
rust-analyzer configuration, but compilation needed by the CLI still remained inside that sandbox.

- Wall time: 3 minutes 38.58 seconds.
- SCIP size/digest: 28,187,814 bytes,
  `d7d29172bfad4d380001ade223ace923644b8801466fd61777c8ff041e489779`.
- Current-CLI JSON digest:
  `885208527588f7f9c2daec15029849aa3cec3ec425a5bd62f8ddc7a9e444efe5`.
- Frozen questions: 4/5 passed.
- SCIP CLI `v0.10.0` lint: non-clean, 93,453 errors and 6 warnings.

The failed question called `TaskStore::get` through `Arc<dyn TaskStore>`. rust-analyzer resolved the
call to the blanket `impl<T: TaskStore> TaskStore for Arc<T>` method rather than the trait-declared
method frozen as the target. The indexer also reported duplicate symbols and definitions that
should have appeared in SCIP documents but did not. Most lint errors were unresolved external
symbols because excluded dependency/sysroot definitions were not represented.

The outer process measurement does not capture child-process peak RSS across the Bubblewrap PID
namespace, so no representative Rust memory claim is made.

## Go result

`scip-go==0.2.7` used exact `go1.23.8`, skipped tests and implementation relationships, and indexed
161 packages. Modules were downloaded separately; the index run then occurred with no network in a
Bubblewrap sandbox using isolated disposable module/build caches.

- Wall time: 29.64 seconds.
- SCIP size/digest: 27,028,342 bytes,
  `0c358466d2d992d7db5093edb2aba4bedf93c9cacd785ad0ace6077c794cfe0a`.
- Current-CLI JSON digest:
  `b94c8c3bff959dbdca8bd4e1a5df4e6d8c375edb098e935d247c03cde296ecb7`.
- Frozen questions: 4/5 passed.
- SCIP CLI `v0.10.0` lint: non-clean, 43,709 errors and 37 warnings.

The failed question was deliberately fail-closed: line plus token matched both the `blueprints`
field symbol and the `constraint.Blueprint` type occurrence. The other exact interface and method
navigation questions passed. The representative artifact nevertheless contains repeated symbol
information and unresolved targets at a volume incompatible with authoritative import.

As with Rust, the outer Bubblewrap measurement does not establish child-process peak RSS, so no Go
memory claim is made.

## Security and lifecycle observations

The first two Rust attempts were interrupted while the CLI execution boundary was being verified.
Source inspection showed `rust-analyzer scip` hard-codes compile-time dependency checking even when
analysis of build scripts and procedural macros is disabled. The accepted measurement therefore
uses OS isolation, not configuration alone, as the execution boundary. No source or generated build
cache entered Git. Reproducible Cargo/Go build and module caches were deleted after measurement to
recover local disk; exact indexes, JSON diagnostics, lint outputs and timing files remain external
and mode `0600` under mode-`0700` directories.

## Decision

Keep the qualified Tree-sitter Level-1 graph. Reject both representative SCIP matrices for graph
import. Do not filter lint output, synthesize missing definitions, rewrite symbol targets or admit
only the five observed answers from an otherwise invalid artifact.

The next useful experiment is narrower: evaluate language-server point queries (definition,
references and implementations) against a frozen question set without requiring a whole-repository
SCIP artifact. If that is deterministic and resource-bounded, Fyralis can consider a derived
question-time or per-symbol projection with an authority distinct from `SCIP_EXACT`. Precise calls,
dynamic dispatch and impact remain separate claims.
