# Alpen batch 88: missing Investigation choice

2026-09-29. V17 replayed batch 87 with zero calls and exact 16/16 routes,
then stopped at batch 88 before a second call. The first call took 350.153
seconds. All 12 batch-88 routes remain pending. Its complete 22-item open
Investigation catalog was delivered. Two proposed openings provided neither
a novelty explanation nor a reuse ID; host review IDs alone did not provide
the required semantic choice. Canonical admission selected exactly those two
opening rows for local review, with 16 possible candidates each.

The native first-call schema now requires exactly one nonempty novelty reason
or reuse ID on every proposed opening. The prompt clarifies the complete
catalog path and the localized review instruction. Canonical candidate and
meaning checks remain unchanged. The native wire, provider contract and atomic
validator suites, scoped Ruff and diff checks passed. Commit `b6401e8e` was
merged to local main and frozen into V18. The saved batch-88 proposal received
one localized opening review call: 31,192 prompt characters, 28.612 provider
seconds, 19,800 input and 1,362 output tokens. The host then validated and
published exactly 12/12 routes in 77.939 seconds, and V18 advanced to batch
89. Saved sibling decisions were not reopened for model review.

V17 and earlier bundles, databases and receipts are preserved. No model
answers were reviewed, so this is a mechanical investigation only. No
migration, public API, persistence writer, configuration or compatibility
path changed. No cleanup was deferred.
