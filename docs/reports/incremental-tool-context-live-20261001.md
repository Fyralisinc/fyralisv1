# Incremental native tool context: bounded live Alpen qualification

On 2026-10-01, V47 ran only Alpen batch 126 from an unchanged clone of the same
V35 checkpoint used by V46. Frozen runtime `a452a2f11f86d7e5dfadb9df09d60e85330c7be1`
included checked context reuse across native tools. Model `gpt-6-sol`, high reasoning,
and the one-physical-call, stop-before-repair rule were unchanged. The offline
qualification had passed 582 distinct tests and typing, architecture, contracts,
lint and formatting checks before this run.

V47 completed with one physical model call, zero repairs, zero tool rejections,
and exact 17/17 route publication. The worker stopped at the one-batch limit.
The source checkpoint retained its 17 pending routes; source counts and frozen
runtime hashes were unchanged. No model answer contents were reviewed.

| Measured interval | V46 before reuse | V47 with reuse |
|---|---:|---:|
| Runner total | 369.555 s | 278.371 s |
| Provider, including tools | 334.933 s | 242.427 s |
| Observed tool windows, union | 83.136 s | 41.577 s |
| Provider outside observed tool windows | 251.797 s | 200.850 s |
| Host outside provider | 34.622 s | 35.944 s |
| Completed tool requests | 12 | 7 |

Common tool types showed lower individual wall times. V46's two document reads
took 5.693 and 6.946 seconds; V47's took 1.126 and 1.604 seconds. V46's three
Goal lookups took 7.603, 7.702 and 7.404 seconds; V47's two took 0.942 and
0.356 seconds. The two Search calls took 21.078 and 16.903 seconds in V46,
and 16.294 and 11.856 seconds in V47. Search still contains necessary backend
work and is the largest measured tool interval in V47.

V47 reported 306,358 input tokens (237,056 cached), 7,483 output tokens
(4,299 reasoning). V46 reported 648,514 input tokens (559,488 cached), 9,325
output tokens (5,499 reasoning). Neither run reported cost. The changed model
trajectory and tool count mean the 91.184-second runner difference and the
41.558-second tool-window difference are **observations from one live sample**,
not controlled causal speedup estimates. The provider remainder includes inference,
transport and scheduling. Tool windows may include queue time; their union avoids
double counting overlaps. The provider-free saved progression separately held
turns, requests and receipts equal while preparation fell from 54.497 to 4.070
seconds across eight operations.

V47 receipts, timing breakdown and preservation proof are in
`/Users/rachinkalakheti/fyralis-company-trial-alpen/incremental-context-live-qualification-20261001-47`.
V46 and earlier bundles/databases remain preserved. No batch 127 was started;
the broad Alpen continuation and its heartbeat remain paused. This qualifies
mechanical execution and measured latency for one batch, not semantic answer
quality or general latency across the full frozen plan.
