# Alpen Rust/Go language-server point-query quality — 2026-09-16

## Executive result

Exact definition point queries are a materially better candidate than accepting the rejected
whole-repository SCIP artifacts, but they do not yet justify graph import.

- `gopls v0.16.2` answered all five frozen Go questions exactly and produced byte-identical
  normalized transcripts across two isolated replays.
- rust-analyzer `0.3.3049-standalone` answered four of five frozen Rust questions and produced
  byte-identical normalized transcripts across two isolated sessions.
- Every transcript is commit- and Repository-bound and explicitly denies graph-import authority.

The qualified production graph therefore remains Tree-sitter Level 1. The Go result supports a
later bounded partial-navigation design; the Rust result remains a candidate with one unresolved
semantic expectation.

## Contract and execution boundary

The evaluation contract accepts only an exact tool identity, exact Repository ID/name/commit and
one answer for every frozen question. Missing, extra, duplicate, ambiguous or wrong locations fail
closed. A successful score means only that a point query returned the expected definition location;
it does not prove a stored graph edge, complete references, runtime calls, implementations or
impact.

Both tools ran against the same public exact commits used in GH-J2 and GH-J3B. Source and tool
inputs were read-only, network access was disabled during analysis, HOME was disposable, and only
external run/cache directories were writable. Generated transcripts and raw diagnostics are mode
`0600` under mode-`0700` directories. No provider credential, private source, model or Fyralis
database was involved.

## Tool identities

| Tool | Version | Binary SHA-256 |
| --- | --- | --- |
| rust-analyzer | `0.3.3049-standalone` | `8500d7c69a9b3df8929f06f6b95c42364ac83bc9aa6ae5fed22051ab87d0aa8a` |
| gopls | `v0.16.2` | `671e294bbb52b0aa4880600f017d029cdc22410b3d7dc1f53daf78636568a21a` |

`gopls v0.16.2` was selected because the official release identifies it as the first line supporting
Go 1.23, matching the already pinned `go1.23.8` qualification toolchain. It is an evaluation tool,
not an application dependency.

## Results

| Language | Exact commit | Frozen answers | Deterministic replay | Graph import |
| --- | --- | ---: | --- | --- |
| Rust | `alpenlabs/alpen@3ff81c5b69ee3d791e11c62dc272ed5989b81e6c` | 4/5 | byte-identical | denied |
| Go | `alpenlabs/gnark@56ce84b08e0e53c3e6324fc51bf5220c7c1f224e` | 5/5 | byte-identical | denied |

The normalized Rust transcript SHA-256 is
`9d0676b832c67c8c0711dd46099b3196d5f7c85675aeda6a3fc7e67f9cbff1f8`; the normalized Go
transcript SHA-256 is `a030b708552a97229c11bcaaea772ff19c3e67f5e7ecb31fca7f155e5cce9c98`.

Rust's `TaskStore::get` call resolves to the blanket `impl<T: TaskStore> TaskStore for Arc<T>`
method at `traits.rs:208`, while the pre-frozen expected answer is the trait declaration at line
187. The observed answer is useful and may be semantically defensible, but changing the frozen
target after the run would invalidate the gate. It remains a failure pending an explicit contract
for multi-hop or alternate valid targets.

Go point lookup resolves the `constraint.Blueprint` type exactly, removing the token-level
ambiguity found in the SCIP occurrence scorer. The remaining four interface and method locations
also match exactly.

## Resource observations

The five Go CLI point queries each started a fresh language-server process. Warm-cache wall time
ranged from 6.44 to 7.68 seconds, with observed peak RSS from 1,300,552 to 1,673,740 KiB. A persistent
server should amortize loading, but that must be measured rather than assumed. The Rust persistent
session answered all five questions in about 15 seconds; the outer Bubblewrap/Python measurement
does not reliably include the server namespace's peak RSS, so no Rust memory claim is made.

An initial Rust client attempt issued queries before the server advertised a healthy quiescent
workspace and returned five empty answers. That artifact was rejected. The accepted client waits
for `experimental/serverStatus` with `health=ok` and `quiescent=true`; two accepted runs match.
One Go replay was also started from the wrong working directory and failed immediately with no
accepted transcript; rerunning from the exact Repository root produced the byte-identical result.

## Architecture consequence

Do not import either result yet. A point-query service has different operational semantics from a
precomputed graph: it must own a persistent exact-commit workspace, process isolation, readiness,
timeouts, memory/concurrency budgets, normalized alternate targets and a cache bound to tool,
Repository, commit, method and position. It must never convert “go to definition” into a precise
call or impact claim.

The next smallest gate is a Go-only persistent-session prototype that measures cold load, warm
latency, peak memory, bounded concurrency, restart determinism and exact-commit cache invalidation.
Rust first needs a frozen alternate-target/multi-hop rule that accepts the `Arc<T>` delegation only
if its relationship to the trait declaration is independently proven. References,
implementations, dynamic dispatch and impact remain separate future gates.
