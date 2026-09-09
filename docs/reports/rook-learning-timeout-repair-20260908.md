# Bounded Learning timeout recovery — 2026-09-08

Implemented one retry per seed for a settled hypothesis CodexCliTimeout. A failed attempt with no
response and no reference-repair journal qualifies; other provider failures, semantic failures,
unknown inflight attempts and repeated timeouts do not. No automatic background work or live call.

On explicit seed continuation, retain the failed attempt and append physical attempt3. Logical
hypothesis rounds remain1/2 with the existing bounded Search. The reconstructed request must match
the failed attempt digest exactly. Replay associates attempt3 with the failed logical round through
that digest; it does not rerun a completed response or completed search. A successful retry replays
call-free; a second timeout is terminal. Inflight retry crashes retain the indeterminate failure path.
Current seed/run status may advance, but the failed attempt row and provenance remain unchanged.

Provider-call accounting now reads durable semantic_calls, so the failed physical call is counted
in the outcome. Removed the now-unused completed-reference-repair counting helper. Reference-repair
resumption uses the stored physical attempt number. Caller transport caps remain unchanged; the
saved Rook run has7 model/7 embedding attempts charged, leaving41/121 under48/128 caps.

Verification:48 Learning tests pass, including timeout in either logical round, repeated timeout,
unchanged failed row, exact request reuse, call accounting and call-free replay. Negative controls
reject non-timeout failure, unknown inflight process death and changed request digest. Targeted
mypy/lint pass. No schema/migration/public API shape or configuration flag changes.

Actual Rook proof: cloned original database into fyralis_rook_timeout_proof_b664c6b364. With no live
provider configured, completed seed1 replayed without a call; seed2 recovered with one scripted
hypothesis response and then replayed call-free. All17 State entries and the original failed attempt
row remained byte-equivalent as JSON. This clone contains a scripted no_candidate outcome and must
never be used as the live continuation source. Original fyralis_rook_downstream_151112a1038d was
untouched. Clone and proof retained under artifacts/evaluation/rook-learning-timeout-repair-v1.

Lifecycle: modified the existing hypothesis attempt/claim/replay/accounting paths; added seven
regression cases and clone proof; retired unused accounting helper. No dual runtime or cleanup flag.
Preserved failed receipts and original database. Updated journey/decisions/TODO/learnings/plan.
New runtime fingerprint has an offline July8 preflight. Live continuation must use an explicitly
provenanced fresh clone of the ORIGINAL failed database and matching runtime metadata, carry forward
all original physical receipts/call counts, and preserve the original bundle. Do not silently change
its frozen.json or start from the scripted proof clone. No live recovery or first-week completion
is claimed in this implementation turn. Assimilation clock and supplied binding gaps remain open.
