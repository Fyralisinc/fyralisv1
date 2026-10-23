# Alpen batch 137: exhausted Search allowance aborted the batch

V49 completed batches 132–136 with one physical call and exact route publication
per batch. Batch 137 stopped during its first call with
`search_budget_exhausted`: one call, zero repairs, and 0/18 routes published.
V49 and its database remain unchanged.

The model made two permitted Search calls, four questions each. The first
returned four results, three new; the second returned four new results. Both
reported truncated coverage and four omission reasons. The second result also
reported `remaining_search_rounds: 0`. The model then asked a third Search with
two near repeats of earlier questions. The host correctly denied new Search,
but qualification killed the provider before the denial reached the model.
No final proposal was saved. This was a control-flow failure at a known budget
boundary, not a Search execution failure or evidence that more Search rounds
would improve the answer.

The native tool description and final-round text now explicitly tell the model
to finish with issued context when the allowance is zero. If it still asks,
`search_budget_exhausted` returns a small terminal result with no new context
and no extra Search round, allowing the same physical model call to finish.
Other Search rejections and host defects retain the qualification stop. The
response must represent unresolved material gaps rather than inventing missing
facts; this change does not relax grounding or admission.

Lifecycle: modify the native MCP Search adapter and its focused tests. The
canonical Search limit, retrieval, ranking, persisted receipts, model setting,
schema, migration, configuration, and frozen inputs are preserved. The
superseded behavior is the fatal stop for an already exhausted Search allowance.
No feature flag, compatibility writer or deferred cleanup is introduced.

Provider-free proof covers the actual MCP/process boundary with qualification
stop enabled: a first Search reports zero remaining, an extra Search returns
terminal guidance, and the child process continues. Existing tests still prove
that other rejected calls stop qualification. Shared batch and static gates
pass. The live gate is an isolated clone from V49 batch 137; no model answer
quality claim follows from mechanical publication.
