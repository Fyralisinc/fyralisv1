# SCIP Go bundle candidate — 2026-09-25

## Result

The first real build-environment-dependent candidate executed successfully through the CX-20
networkless runner, but it is **not qualified for graph import**. The exact retained `scip-go
0.2.7` candidate with `--skip-implementations` passed independent SCIP lint and answered the frozen
reference and call-navigation questions. It failed the required implementation-relationship
question, so Fyralis imported and published nothing.

The official release page still identifies `scip-go v0.2.7` as the latest immutable release at the
time of this run: <https://github.com/scip-code/scip-go/releases/tag/v0.2.7>.

## Exact local matrix

| Input | Digest |
| --- | --- |
| `scip-go 0.2.7` binary | `fed9c4825132c13e8f4337da097536e3f6dfd90cb12c9f92691a97e59b73d1c3` |
| Go `1.23.8` read-only tree | `e5f8ff528b37587ded0405811afb1c3caf00c90f5e08546d3cd91e98b41697e5` |
| Runner bundle | `6198fc99ed452df94cd62fd345ffbed74c58eedc4612befa8d52bcb8f0515f03` |
| SCIP CLI `0.10.0` binary | `7af5dbd13ba1d447457bb735d3f43372a067950a51b5234d2465f7a57a0d8eb2` |
| Candidate matrix | `d56d8cabeb92be4b8128372415de472129bdf85760970c7e758a94c9f85e894d` |
| Invocation | `35f552dc3aedbe320c2f8c7e75883c73e41229147e449a26ce481b5272b08a83` |
| Exact fixture workspace | `08c7255e17a23cb3bed7eeb5f4fdfd53d7f3a50ae643f49b90638fe7110f6ba0` |

The runner mounted the indexer and Go tree read-only, disabled Go network/toolchain resolution,
used only disposable writable Go caches, independently linted the emitted index, converted it with
`scip print --json`, and rehashed the complete runner bundle after execution. The tree identity
binds entry type, repository-relative path, executable permissions, file size and file content,
including empty directories.

## Frozen semantic gate

| Question | Result |
| --- | --- |
| exact cross-file `Store` reference | pass |
| exact `Load` call navigation | pass |
| `Memory` implements `Store` | fail — relationship absent by construction |

Result: 2/3, `admissible_for_graph_import=false`.

## Replay observation

The raw protobuf index varied only in order-insensitive repeated symbol ordering:

- run A: `ee286aed70712fca3a9b628e6e66d9933239dac64c07f19128d6721dcc533445`;
- run B: `4c856495a600407cb3964e63903a96554d8e41eda5ccdfa0ac8f0e7ea2f6035f`.

CX-20 does not discard or rewrite that raw custody fact. For deterministic semantic comparison, it
sorts only SCIP protobuf collections whose order is not meaningful—documents, occurrences, symbol
information, relationships and external symbols—without deduplicating or filtering any item. Both
runs then produced canonical JSON digest
`81149e019a6a85914008b464eb5566245b22306865578ed0940ffb5cbb2433a2` and the same frozen answers.
Duplicate keys remain rejected before canonicalization.

This is a small sanitized execution and replay proof, not a representative resource qualification.
The earlier representative Alpen Go artifact remains rejected for extensive lint failures. No
company source, provider call, model call, database write, graph import or production activation
occurred. The local runner detects persistent input changes with pre/post verification; it does not
yet provide a content-addressed mount or private toolchain snapshot that rules out a concurrent
mutate-then-restore race. That stronger custody property remains required before deployed use.
