# Saved Goal reading latency

## Requirement and evidence

Opening existing company information should not repeat expensive work whose result is unused.
Read-only profiling of the actual Alpen preview database and identical serving source measured a
20-Goal cards page at 6.42s and current audit Focus at 13.38s. Cards made 162 Goal page loads;
Next performed a historical authorization pass and then the complete current authorization pass.
This continues the earlier read-time acquisition/State-history repairs, preserving their gates.

## Lifecycle and affected paths before implementation

- Modify shared Goal Gap reads with an explicit option to omit connection expansion when the
  consumer only uses the assessment. Company projection/review reads use it; ordinary Gap and
  Focus retain their connection detail. No assessment authorization is skipped.
- Modify the existing graph store to finish after authorized family discovery when that family
  has no relations/routes. Retire redundant endpoint reads for an empty result; nonempty graphs
  retain canonicalization, authorization and consolidation behavior.
- Modify saved Next reads to attempt the full current authorization first. Only an actual
  freshness failure invokes the historical authorization path. Both successful paths retain
  their complete source/access checks; no authorization cache spans reads or users. Acceptance,
  publication and provider dispatch policies are preserved.
- Tests: scoped native read/Next/graph controls, success then stale/revoked/correction cases,
  plus real Alpen before/after payload parity and read timings with writes/model calls forbidden.
- No new endpoint, schema, migration, worker, cache, database, provider allowance, UI contract or
  frontend change. Preserve company data, static assets, failed-run receipts and human pauses.
  No superseded compatibility path or flag. Existing optional connection behavior defaults to
  the full response and has a present caller; this is a read projection, not a deprecated path.
- After proof, freeze only these backend changes over the actual running preview source and
  restart the same preview with the same settled Ask ledger/settings. Never reset or spend it.
- Update current/journey and reusable decision/learning records. Do not imply this solves personal
  understanding coverage, full-catalog design, handoff tracking or production latency.

## Execution

Implemented the four read-path changes and published an isolated overlay over the previous preview
closure. Native checks and real before/after reads pass, including permission recovery through
fresh receipts. Initial test/restart failures and their corrections are retained in the
[report](../reports/founder-read-latency-20261017.md). No paid call or company write.
