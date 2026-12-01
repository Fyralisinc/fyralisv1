# Alpen Goal continuation live qualification, batch 126

On 2026-10-01, V46 used an unchanged database clone of V35 and frozen local-main
runtime `65f51372adfa88a1495908e45aaa83c565b789d3`. The runtime includes the
host-owned Goal continuation change and the native short-reference schema correction.
The model remained `gpt-6-sol` with high reasoning. The worker was restricted to
batch 126 and one physical model call, with a stop before repair.

The full assimilation gate passed 471 tests, typing, architecture and contracts before
the call. Its first attempt found that a late Object lookup issued `R#` State references
while the native output schema still required internal `h_...` references. The shared
reference schema was corrected and the exact late-lookup case plus a direct mapping
regression passed before the gate was rerun successfully.

V46 completed batch 126 with one physical model call, zero repairs, zero tool
rejections and exact 17/17 route publication. Twelve tool requests completed:
two document reads, two Search calls, three Goal lookups, three Evidence reads, one
Object lookup and one resolve-and-read. The worker stopped at the one-batch limit.
The frozen runtime hashes, source database counts and 17 source-checkpoint pending
routes remained unchanged. No model answer contents were reviewed.

| Measured interval | Seconds |
|---|---:|
| Runner total | 369.555 |
| Provider, including tools | 334.933 |
| Observed tool windows, union | 83.136 |
| Provider outside observed tool windows | 251.797 |
| Host outside provider | 34.622 |

The provider reported 648,514 input tokens, including 559,488 cached input tokens,
and 9,325 output tokens, including 5,499 reasoning tokens. No cost was reported.
The provider remainder includes inference, transport and scheduling, so it is not a
pure reasoning-time measurement. Host-phase measurements are nested and cannot be
summed. Prepared context reuse took 0.025 seconds, admission validation 0.241 seconds,
and publication 4.086 seconds in the final host phase. The earlier successful V42
batch 126 took 371.126 seconds; these two model trajectories are not a controlled
speed comparison. V46 does not include the separate incremental-context latency
work being developed in another task.

The frozen bundle, worker logs, timing breakdown and preservation receipt are at
`/Users/rachinkalakheti/fyralis-company-trial-alpen/goal-continuation-qualification-20261001-46`.
V35, V45 and all earlier bundles and databases remain preserved. The broad Alpen
continuation and its heartbeat remain paused.
