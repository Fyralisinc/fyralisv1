# SCIP Go full-semantics rejection — 2026-09-25

## Result

The official `scip-go 0.2.7` release produced all three frozen Go semantic answers when
implementation analysis was enabled, but the candidate remains **inadmissible**. The independently
pinned SCIP CLI `0.10.0` rejected both runs. Fyralis did not import or publish either artifact.

The current upstream `scip-go` commit `343fa9ce00444421071d3659443a78cbfab3291f` was also built
from exact source with Go `1.26.8` and executed through the digest-bound networkless runner. It
failed the same independent lint stage, so moving from the immutable release to an unreleased
upstream commit does not close the gate.

## Exact released candidate

| Input | Digest |
| --- | --- |
| `scip-go 0.2.7` binary | `fed9c4825132c13e8f4337da097536e3f6dfd90cb12c9f92691a97e59b73d1c3` |
| Go `1.23.8` read-only tree | `e5f8ff528b37587ded0405811afb1c3caf00c90f5e08546d3cd91e98b41697e5` |
| Runner bundle | `6198fc99ed452df94cd62fd345ffbed74c58eedc4612befa8d52bcb8f0515f03` |
| SCIP CLI `0.10.0` binary | `7af5dbd13ba1d447457bb735d3f43372a067950a51b5234d2465f7a57a0d8eb2` |
| Candidate matrix | `d56d8cabeb92be4b8128372415de472129bdf85760970c7e758a94c9f85e894d` |
| Full-semantics invocation | `a4be1d2515b80647fbdf2dcd62783c9947d27a12d0f3f3d93c89781c760d76ba` |
| Exact fixture workspace | `08c7255e17a23cb3bed7eeb5f4fdfd53d7f3a50ae643f49b90638fe7110f6ba0` |

Both isolated diagnostic replays produced 2,944-byte raw indexes and identical 5,895-byte canonical
JSON. Raw digests differed, as already observed for order-free repeated fields:

- run A: `5e39036218ba0f3c4847b70edd10983706d817e32dc5eaa62dd2106328e57e2e`;
- run B: `a5bd95344a8ffc5bf8a4c39619f5bebca2489eb913f10f766a2fd2b95337983f`.

Both canonical JSON artifacts had digest
`9e10340efe586957586bc100e7c56dbaa86404f3e3c36b74c4054deba9e957e7`.

## Frozen semantic and lint result

| Gate | Result |
| --- | --- |
| exact cross-file `Store` reference | pass |
| exact `Load` call navigation | pass |
| `Memory` implements `Store` | pass |
| independent SCIP lint | fail |
| admissible for graph import | **false** |

The lint diagnostic is stable and content-free: relationships from `Memory` and `Memory.Load` name
the exact `Store` and `Store.Load` symbols, but the linter reports those targets absent even though
they are present in `checkpoint/store.go` as both `SymbolInformation` and definition occurrences.

## Root cause and boundary

The exact SCIP CLI `0.10.0` source at commit
`1c2b6db7e560d5233c944f36e4ac1377cc6963fc` constructs a document map, then registers symbols and
checks relationships inside one per-document map loop. Its own comment says relationship checks
must run only after all symbols are populated, but the implementation does not perform that global
second pass. Current upstream commit `db62094c7f9d464d0a6d9fd7815fcf3c9214b4c2` retains the same
logic. Cross-file lint therefore depends on Go map iteration order and is not a reliable clean gate
for this otherwise complete artifact.

This report does not authorize ignoring the CLI result, patching an upstream binary, substituting a
Fyralis validator, or narrowing Level-2 authority. Those are distinct architecture choices. Until
one is approved and qualified, SCIP remains disabled, the 3/3 artifact remains outside the graph,
and the existing lexical/hybrid plus exact point-navigation paths remain unchanged.
