# Reuse prepared context across native tools

## Executable core and replacement lifecycle

V42 spent 111.853 seconds inside tools; its explicit context rebuild phases took
51.525 seconds, in addition to Goal lookups that also rebuilt State. V45 confirms
Goal reads before identity resolution still take the slow path. Implement checked
operation-to-operation preparation reuse, with identical fresh-context output as the
gate. Do not make performance depend on the model choosing a particular tool order.

Add an in-memory preparation stamp for the unresolved session and an append-only
context advancement operation. Modify native session turn/Goal/document/Search refresh
and resolved-preview reuse. Retire repeated bootstrap State discovery and prior Search
replay on unchanged canonical inputs; retire copying vectors and reranking State for
Goal-only changes. Preserve full preparation on changed canonical rows, changed identity
scope, incompatible input, recovery without a cache, and authority changes. Preserve
all receipts, frozen runtimes, failed databases, staged adapters, and transaction guards.

Affected contracts are internal prepared-context handoffs only. No persistent schema,
migration, configuration, model, prompt, public wire contract, background job, or feature
flag change. Regression tests and this plan/report/current/journey records change.
No temporary compatibility path: a cache miss calls the canonical existing preparation.
Any additional parallelism must follow measurement; do not parallelize shared mutable
session state or reads that depend on earlier cursors/private identity writes.

## Proof sequence

1. Goal reads before/after resolution: exact page/turn/receipt parity; no broad rebuild,
   no State rerank, no mutation of the original preparation, failed-save rollback.
2. Search and document interleavings: apply new work once, preserve added Object/State
   context, exact fresh-turn parity, replay recovery, invalid input and revocation.
3. Final publication, canonical same-count edits, real MCP wire and existing assimilation
   integration tests; relevant static gates. Model/embedding calls forbidden in tests.
4. Read-only stopped-Alpen saved-context benchmark, then full saved tool sequence where
   reproducible. Report measured tool/backend/guard/projection costs separately. A
   microbenchmark is not a whole-batch speedup or proof of a less-than-20-second budget.

Live qualification and broad continuation remain paused during these gates. Evidence of
an actual dependency change takes precedence over an optimization; never bypass newly
relevant semantic review to meet a latency target.

## Gate-discovered contract correction

The expanded gate found that the existing short-reference adapter transformed schema
enums but left dynamic h_/ih_ patterns unchanged. Correct those patterns at the same
native boundary to require R references, and keep exact issued-membership decoding.
Add nested-pattern tests and the real MCP demand-lookup/revision test to the gate.
Canonical/staged schemas and persistence retain long IDs; this repairs the current
native producer/consumer mismatch without adding a second contract or changing source
text. No migration or compatibility switch. This is required before live qualification.

## Closeout

581 distinct provider-free tests pass, including the 507-test combined assimilation
gate. Typing (236 source files), architecture, contracts, changed-file lint/format pass.
Exact saved Alpen request/turn/receipt parity at all eight additions; preparation
54.497→4.070 seconds. Native session Goal reads including freshness checks are
0.368–0.640 seconds; no total-tool-budget or live-speedup claim. Source databases
were read-only; all historical bundles preserved. Broad run/heartbeat remain paused.
See ../reports/incremental-tool-context-20261001.md for preserved failures, limits,
remaining necessary refreshes and complete lifecycle accounting.
