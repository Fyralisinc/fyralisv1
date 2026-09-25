# SCIP linter correction qualification — 2026-09-25

## Result

CX-22 qualifies one narrow, pinned correction to the SCIP `v0.10.0` linter. The correction makes
cross-document relationship validation use the global two-pass algorithm described by the
upstream source: first register every document symbol, then validate every relationship. It does
not change the SCIP schema, producer output, symbol rules, relationship rules or diagnostic
classification.

The corrected linter accepts two deterministic replays of the sanitized `scip-go 0.2.7` fixture.
Both replays pass all three frozen questions, including `Memory implements Store`, and produce the
same canonical semantic artifact. The representative public `alpenlabs/gnark` artifact remains
rejected for separate producer-output defects. No matrix is admitted and no graph is published.

## Pinned correction

| Input | Identity |
| --- | --- |
| Upstream source | `scip-code/scip` tag `v0.10.0`, commit `1c2b6db7e560d5233c944f36e4ac1377cc6963fc` |
| Official Go toolchain | `go1.26.8`, archive SHA-256 `d0f743b33e8d8945e6b1f432edd15785c70507121d6e2a723b21285eddf8b57b` |
| Fyralis patch | `51ddc5e091be963ccd144b617d638a3bfc9b1afb37f2896cd744f3f5d45eaad1` |
| Linux AMD64 binary | `0c8e5c2af711abe99c3fe9dbef9a999442ca487f2ffabdc2772fc13f1cae567e` |

The upstream regression fails before the production correction because the result depends on
document order. After the correction, that regression passes for ten complete test repetitions,
and `go test ./cmd/scip -count=1` passes. Rebuilding from the same exact source and toolchain
produces the same binary digest. The repository retains the complete patch and build manifest, not
a binary.

## Sanitized replay

The unchanged official `scip-go 0.2.7` release, Go `1.23.8` runner tree and full implementation
analysis ran twice through the existing networkless runner. The corrected linter reports clean
results. Both runs answer 3/3 frozen questions and produce canonical JSON digest
`9e10340efe586957586bc100e7c56dbaa86404f3e3c36b74c4054deba9e957e7` over 5,895 bytes. Raw SCIP
protobuf ordering remains non-deterministic and both raw digests remain retained as custody facts.

This qualifies the validator correction against the exact defect that motivated it. It does not,
by itself, qualify `scip-go` on a representative repository.

## Representative Go replay remains negative

The correction was then applied to the retained exact public artifact for
`alpenlabs/gnark@56ce84b08e0e53c3e6324fc51bf5220c7c1f224e`. The producer artifact is unchanged, so rerunning
the indexer cannot affect whether this linter-only correction accepts it.

| Gate | Result |
| --- | --- |
| Frozen navigation questions | 4/5; `Blueprint` remains ambiguous |
| Corrected independent lint | fail |
| Missing-symbol errors | 43,709 |
| Duplicate-symbol warnings | 37 |
| Lint wall time on this host | 1.02 seconds |
| Lint peak RSS on this host | 364,608 KiB |
| Raw SCIP artifact | 27,028,342 bytes; SHA-256 `0c358466d2d992d7db5093edb2aba4bedf93c9cacd785ad0ace6077c794cfe0a` |
| Canonical JSON artifact | 54,264,954 bytes; SHA-256 `b94c8c3bff959dbdca8bd4e1a5df4e6d8c375edb098e935d247c03cde296ecb7` |
| Admissible for graph import | **false** |

The ordering defect was therefore real and is corrected, but it was not the only reason the older
representative artifact failed. The remaining errors are not suppressed, rewritten or treated as
partial authority. A future producer candidate must pass the unchanged clean-lint, complete frozen
semantics, deterministic replay and representative resource gates before import.

## Lifecycle and scope

- Added: a reviewable upstream patch, exact build manifest, artifact instructions, regression test,
  retained report and a Git whitespace attribute scoped only to literal SCIP patch files.
- Modified: planning and implementation records only; runtime configuration is unchanged.
- Superseded: dependence on the known order-dependent `v0.10.0` relationship-validation loop for
  future candidate evaluation.
- Retired or deleted: nothing; rejected artifacts and reports remain historical evidence.
- Preserved: CocoIndex generic extraction, lexical/hybrid readiness, strict diagnostics, frozen
  semantic questions, access controls and disabled graph enrichment.
- Deferred: a lint-clean representative language producer, graph import, deployed composition,
  company execution, model/Think use and production activation.

No provider call, company data, model call, database write, schema change, migration, graph import
or production activation occurred in CX-22.
