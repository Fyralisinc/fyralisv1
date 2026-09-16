# GH-J5 sandboxed gopls adapter qualification

Date: 2026-09-16

## Outcome

The disabled GH-J5 adapter passes provider-free component tests and one exact public gnark run. It
launches no deployed role and authorizes no graph import, GitHub read, model call or Think use.

The accepted run used:

- Repository `alpenlabs/gnark`, ID `986979814`, exact commit
  `56ce84b08e0e53c3e6324fc51bf5220c7c1f224e`;
- workspace tree SHA-256
  `921a39141f72b5ec27027ea2b6e60e8f8cd0b7256535cf8c63aa061d6a8a43d8`;
- `gopls v0.16.2`, binary SHA-256
  `671e294bbb52b0aa4880600f017d029cdc22410b3d7dc1f53daf78636568a21a`;
- Go 1.23.8 with complete toolchain-tree SHA-256
  `f5a8936802104a33206d11ccfb9f7fc26ea3c94d1a24e6427af8d86d66de0208`;
  and
- immutable process-policy SHA-256
  `676470aac60ad85f53eeea95fd167edd7358a12b0d4e64d8ddca74f73f5e095b`.

## Isolation and behavior

The adapter copies the verified workspace into a private disposable directory and re-verifies the
copy. Bubblewrap exposes the copy, analyzer, toolchain and `/usr` read-only; only disposable HOME,
Go cache/module paths and `/tmp` are writable. All namespaces are unshared, the network is absent,
capabilities and inherited environment are removed, source locations are restricted to
`/workspace`, and stderr is discarded rather than persisted with possible source text.

Stdio JSON-RPC supports bounded concurrent requests and the one `workspace/configuration` callback
required by gopls. Initialization, messages, locations, timeouts, process-tree RSS, restart and
shutdown are bounded. Close and failed initialization delete the complete copied source/cache
session. The adapter itself carries no source authority; it satisfies the injected session protocol
behind GH-J4, which checks tenant/source/generation/Repository access around every query.

## Corrective finding

The first real launch stopped before a query because `gopls v0.16.2` omitted
`positionEncoding`. LSP therefore uses UTF-16 code units. GH-J4 had labelled its ASCII-derived
positions as UTF-8; that label and cache policy were corrected before activation. The historical
questions still resolve because every frozen token prefix is ASCII, but they are not claimed as a
Unicode protocol proof. A non-BMP synthetic bound test now protects the corrected contract.

## Exact public result

The final run answered all five frozen questions at their expected files and lines. Sequential,
five-thread/two-admitted concurrent and post-restart outputs were identical with content-free
transcript SHA-256 `8c7d65f08a431c601d83ed3ee5f6b86cb43141e1a8eb8230d221f1b828293587`.

| Measurement | Result |
| --- | ---: |
| verified snapshot + toolchain + readiness | 3,641 ms |
| maximum sequential definition query | 1,182 ms |
| five-request concurrent batch | 16 ms |
| verified restart + readiness | 3,640 ms |
| peak observed process-tree RSS | 228,404 KiB |
| resource overflow | false |
| residual session entries after close | 0 |

## Lifecycle accounting

- Added: one disabled sandbox/process adapter, one executable synthetic LSP fixture, one immutable
  process policy, thirteen adapter tests and this report.
- Modified: the uncomposed GH-J4 coordinate contract/tests plus plan, decision, TODO, learning and
  journey records.
- Superseded: the unactivated UTF-8 coordinate label and old service-session configuration digest.
- Retired or deleted: no runtime, schema or historical evidence; disposable live-run copies and
  caches were deleted automatically.
- Preserved: GH-J3D receipts, Level-1/Python-SCIP/embedding behavior, connectors, databases,
  Evidence/Object/State/Think and all deployed composition.
- Deferred: generic Repository admission, immutable production artifact mounts, hard cgroup
  CPU/memory/PID enforcement, telemetry, multi-workspace lifecycle, private/deployed qualification,
  Rust navigation and every durable semantic relationship/model/Think path.

## Proof boundary

Thirteen adapter tests cover input identity, symlink/size bounds, sandbox shape, exact artifact
rejection, real synthetic subprocess protocol, restart, source-snapshot isolation, snapshot
tampering, RSS termination, UTF-16 line bounds, private state and cleanup. Combined GH-J4/J5 tests
total twenty-seven. The real run is exact public local evidence, not a production control or broad
Go compatibility claim.
