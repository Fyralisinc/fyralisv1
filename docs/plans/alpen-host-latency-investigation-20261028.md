# Read-only investigation of remaining Alpen host latency

Investigate the measured 130.823 seconds in the completed isolated single-admission trial.
Trace startup, real recorded retrieval and publication preparation to SQL/Python work, compare
original earlier performance receipts and implementation history, and identify the smallest
evidenced optimizations. Do not change runtime behavior or infer a physics limit from a target.

Use the preserved exact frozen candidate and source/model/tool/canonical receipts. For fresh
measurements, connect only to stopped source database `fyralis_subject_alpen_a3d31c9501424720`,
OID590918131, with server-enforced read-only transactions and statement deadlines. Reconstruct
recorded reads using ephemeral session bookkeeping; stop before canonical writers. Never resume
workers, recreate an allowance, call a model/company API or create a database copy. Any publication
writer cost not freshly reproduced remains explicitly bounded by saved live observations.

Record SQL counts/time/rows, connection costs, dependency scope growth/reuse and Python time.
Use EXPLAIN ANALYZE only for bounded read statements; preserve exact authority and result parity
in any read-only counterfactual. Do not disable JIT, alter indexes or change database settings
outside a diagnostic read-only connection. Historical lost fixes must be demonstrated against
current code; a remaining cost is not automatically another missing merge.

Add only investigation scripts/receipts and meaningful report/Current/Journey/Learning records.
No schema, migration, frontend, contract, policy, budget or application change. This analysis
does not authorize a paid rerun or an implementation. Keep Alpen paused and company APIs disabled.
