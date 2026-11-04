# Alpen native latency repair qualification — 2026-09-23

## Decision

The proposed sparse source-review format did **not** qualify as a twofold latency repair.
It completed the frozen 22-Evidence batch semantically, but its best isolated result took
366.4 database seconds, above the predeclared <249-second single-batch signal and far
above the corresponding share of the five-batch <1,680-second gate. Do not resume the
paused v114 Alpen production run or promote this experiment as a throughput fix. The
larger five-batch live comparison was not run after the single-batch gate failed.

The sparse format and direct named-person instruction have been removed from the active
checkout. The existing full source-review contract remains. Three smaller changes remain:
same-session whole-draft reads after rejection now return compact feedback; an ambiguous
Object rejection identifies matching candidate text spans without granting identity; and
`lookup_objects` can redistribute the former 64 source/name-pair ceiling across at most
12 sources and 12 names per source. These are focused defect/tail repairs, **not** a proven
twofold optimization. The v122 prompt identifier records that active contract; no migration,
second provider, lower-quality model, new persistence dialect or background worker was added.

## Frozen comparison and receipts

All three isolated databases were cloned from the same 3-complete-batch/62-published-route
checkpoint. Their preflights retain the first four batch Evidence memberships from the v114
frozen preflight (`3901989cbedde897b1570b850f1377789660db0935d73ce66dc670165603e6fc`).
Batch four contains 22 Evidence records. Every completed isolated variant has four complete
batches and 84 published routes, hence all 22 batch-four routes published, with no partial or
abstained batch. Calls used Codex CLI, `gpt-5.6-sol`, medium reasoning and a 1,200-second timeout.

| Variant | Database | Batch-four DB seconds | CLI seconds | First State stage | MCP calls | Reported input / cached / output tokens | State effects / Goal versions |
| --- | --- | ---: | ---: | ---: | ---: | --- | ---: |
| Saved v114 native reference | paused historical receipt | 497.5 | 485.9 | 354.8s | 13 | 1,469,683 / unavailable here / 12,383 | earlier qualification; not re-scored here |
| v115 native on-demand-identity control | `fyralis_alpen_native115_20260923_01` | 439.3 | about 427 | 195.3s | 24 | 1,761,055 / 1,686,912 / 14,780 | 7 / 0 |
| v119 sparse review | `fyralis_alpen_sparse_20260923_01` | 366.4 | 354.0 | 310.4s | 11 | 862,327 / 780,928 / 13,896 | 11 / 3 |
| v120 sparse plus direct-person instruction | `fyralis_alpen_native120_20260923_01` | 427.1 | 409.7 | 368.5s | 10 | 1,019,602 / 918,656 / 17,215 | 12 / 4 |

The v115 control was initially observed with an interrupted process and 22 processing
routes; its final receipt and database later showed completion. That early snapshot is
superseded by the 439.3-second completed result above. Its zero Goals are material: faster
first staging alone did not preserve the same semantic output. The v119 and v120 Goals are
not interchangeable counts: they classified Oshi's pursuit differently and v120 added a
post-testnet bridge-feature pursuit. Whether any version is preferable requires a separate
source-grounded quality adjudication; a larger count is not automatically better.

The v119 call spent roughly 40 seconds in `apply_identity_decisions`, eight in Search and
three each in Stage and Amend. It first staged at 310 seconds and finished at 354. The v120
call spent roughly 46 seconds applying identity and 16 in Search; after Investigation lookup
finished at 208 seconds, no MCP tool was active until staging at 369 seconds. Its first
stage was rejected for ambiguous `bridge` wording and one targeted amendment settled at
about 405 seconds. This isolates the dominant remaining cost to the CLI/provider conversation
outside measured MCP execution, not PostgreSQL Search or staging. The event stream cannot
separate model inference, service queueing, streaming and CLI overhead within tool-free time.

The sparse proposal did reduce review rows: v119 staged 15 source rows plus seven explicit
no-change handles, and v120 also avoided whole-draft rereads. But it did not cut the
pre-stage decision time enough. The v115 control took 24 MCP calls and repeatedly repaired
ambiguous wording; v119/v120 used 11/10. The v121 12-by-12/64-pair lookup preflight was
frozen (`b1538b9e3060884dfa43a6530dd6735c875c9bfd94c51c98e494ee46690d2545`),
but no v121 model call was made: eliminating its observed early lookup-shape errors could
not recover the roughly 120 seconds by which v120 had missed the gate before staging.
Its untouched clone and preflight are preserved as evidence of what was prepared, not a
claimed live result.

## Lifecycle and proof boundary

Preserve the v114 production database and receipts, and every v115/v119/v120 clone,
preflight, CLI event/review/request record, final receipt and screen log in
`~/fyralis-company-trial-alpen/qualification-20260923-sparse/`. The active code keeps the
same canonical State/Goal admission and publication path. The superseded sparse review
schema, host no-change expansion and direct-person prompt were removed; their isolated
receipts remain immutable. No schema, migration, public API or configuration changed.
The unexecuted v121 preflight remains a versioned artifact and is not a production contract.

Focused parser/staging/recovery/identity tests and Ruff validate the retained mechanics.
They do not establish live-model semantic parity or throughput. Production continuation
requires a new frozen preflight and representative live gate that actually finishes the
same 88 Evidence in under 1,680 database seconds with no material State/Goal/identity
regression, exact routes and bounded call cost. That objective remains open. A future design
must reduce the long work before first staging; draft-read and lookup fixes alone cannot
meet the measured budget.
