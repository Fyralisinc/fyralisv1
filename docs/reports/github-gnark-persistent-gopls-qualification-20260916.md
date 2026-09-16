# Persistent gopls qualification on public Alpen gnark — 2026-09-16

## Result

The disabled persistent `gopls v0.16.2` candidate passes the frozen GH-J3D operational gate on
`alpenlabs/gnark@56ce84b08e0e53c3e6324fc51bf5220c7c1f224e`:

- two fresh language-server sessions completed;
- all five frozen definition-navigation questions matched the GH-J3C transcript;
- sequential, two-request concurrent and restarted transcripts were byte-identical;
- both readiness measurements, all warm-query measurements and both process-tree RSS measurements
  remained below the pre-frozen limits; and
- accepted sessions had no network, read-only source and a disposable HOME/cache boundary.

This qualifies a Go partial-navigation candidate only. The receipt explicitly denies graph import,
runtime activation and every reference/call/implementation/impact claim.

## Frozen gate

The immutable policy was committed before execution and binds the exact Repository, commit, tool
binary, five-question set and these limits:

| Gate | Limit |
| --- | ---: |
| Fresh sessions | exactly 2 |
| Readiness | at most 30,000 ms |
| Warm definition query/batch | at most 2,000 ms |
| Process-tree peak RSS | at most 2,097,152 KiB |
| Concurrent requests | exactly 2 in flight |
| Isolation | network off; source read-only; disposable HOME |

The session cache identity hashes language, tool name/version/binary digest, Repository ID/name,
full commit SHA and policy digest. Unit gates prove that changing the commit, tool version or policy
digest changes the key. This proves the required cache-key semantics, not a production cache or
purge operator.

## Measurements

| Run | Ready | Max warm query/batch | Peak process-tree RSS | Sequential/concurrent digest |
| --- | ---: | ---: | ---: | --- |
| `run-1` | 4,876 ms | 1 ms | 1,705,696 KiB | `a030b708552a97229c11bcaaea772ff19c3e67f5e7ecb31fca7f155e5cce9c98` |
| `run-2` | 900 ms | 12 ms | 359,960 KiB | `a030b708552a97229c11bcaaea772ff19c3e67f5e7ecb31fca7f155e5cce9c98` |

The first run used a pre-fetched read-only module cache but an empty language-server HOME/build
cache. The second run restarted the server with the cache produced by run 1. This explains the
large cold/warm memory difference and must inform capacity planning; a single cold workspace can
approach 1.7 GiB on this corpus.

The content-free receipt SHA-256 is
`c0ab35eeadf00d9ff1439b15385d203edeb591a48220d48f9addb5ad9dcb7809`.
The policy SHA-256 is
`cdc92ed444cc154dc3dfb8c9cdeadea9aeb5a7c34737776cc6b978b0a32b7398`, and the derived exact-session
cache key is `61e921719618ef8d90efca6e7b97ccf23103da6f654ca933da3f49f79fa64c3f`.

## Failed attempt retained in the record

The first protocol-client attempt timed out at readiness because Python's buffered stdout reader
had already consumed bytes that `select` could no longer observe. It produced no receipt. Switching
the external evaluation client to unbuffered pipes fixed the protocol framing; the accepted tool,
questions, isolation and limits did not change. A separate shell invocation initially referenced a
Repository-relative virtual-environment path from the public Repository working directory and
failed before starting the client. Neither failure is provider or graph evidence.

## Architecture consequence

The next boundary may define and implement a disabled Go-only exact-definition navigation service
with a distinct `LANGUAGE_SERVER_EXACT_DEFINITION` authority. It must supervise one bounded
persistent session per exact generation, enforce the cache identity above, wait for readiness,
limit concurrency, time out and restart safely, recheck Repository access before returning source
locations, and expose no source body in operational receipts.

It must not persist these answers as complete reference/call edges, infer impact, activate model
retrieval or run on production/private repositories. Cold memory remains material; any deployment
gate needs an explicit workspace/concurrency budget and operational purge behavior.
