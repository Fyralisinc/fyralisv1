# Provider-free Alpen latency proof

Baseline: a7bf72cbfc8308f4e19e7064a079a4c7ba6bf9e7. Candidate: the source commit
containing this artifact. Preserved V29 / V30 databases, frozen request cutoffs;
connections enforce default_transaction_read_only=on. No original receipt, model
answer or database was modified. Scripts consume source/context and Search
requests mechanically and print only counts, timings and projection digests.

Run from either checkout with PYTHONPATH=src:. and the existing Python environment:

    python profile_state.py BUNDLE 109 OUTPUT_JSON
    python profile_search.py BUNDLE 109 OUTPUT_JSON [COMPILER_VERSION]

BUNDLE is main-continuation-20260929-29 for batch 109, or
main-continuation-20260929-30 for batch 116, under
/Users/rachinkalakheti/fyralis-company-trial-alpen. Scripts derive the database
and batch ID from bundle metadata. State profiling reuses the baseline bootstrap
context at /tmp/alpen-profile-context-N.json in both checkouts (generated with
baseline code if absent). Bootstrap selection is outside measured preparation;
all subsequent authorization and State reads are included. The comparison strips
only the intentional compiler-version field from the rendered-turn digest.

Search profiling uses a new diagnostic request with the selected compiler version
and identical original cutoffs, questions, anchors and budgets. Original requests
stay untouched. v8 anchor behavior intentionally changes candidate membership;
compare result digests only within the same compiler before/after the SQL change.

The 109 before/after files without v7 suffix measure anchor changes before the SQL
optimization; query count drops but wall time increases in that sample. They are
retained to avoid claiming universal Search speedup. 116 before/after-sql and
109 v7 before/after separately isolate the lossless SQL optimization. These are
local observations, not a performance SLA or a semantic relevance evaluation.
