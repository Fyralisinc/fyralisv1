# Answer cohort recovery — 2026-09-07

The original correction question now passes on the isolated prompt branch in one live model call,
without ingestion, Learning, Search or reviewer calls. It reports assigned D/E/F = 0/0/0 days,
unassigned A/B/C = corrected5/4/5 days, and a bounded episode association rather than causality.
All13 original support Evidence IDs are cited. Exact answer replay is call-free.

## Root cause and smallest repair

The saved world model contained the required six project histories and corrected comparison. The
question State SQL allowed lexical candidates only when seed_object_ids was empty. Bootstrap supplied
Project A as a seed; this suppressed topic matches on other projects and the company summary. All
three original answer turns therefore carried only A's three State entries. This was deterministic
candidate exclusion, not a model failure to understand visible ownership facts.

Remove the seed-empty condition and its SQL parameter. Seeded and named Objects still rank first;
lexical matches now remain eligible. Existing authorization, frozen snapshots, membership checks,
12-Object/64-entry/8000-character maxima and round-robin selection remain. At the original frozen
snapshot, the exact same question and A seed select all six observed reviews plus the company belief.
This restores the intended soft-orientation contract without adding comparison-specific logic.

A second independent problem prevented Search recovery. Both model queries said "Projects BBBBBB,
CCCCCC, DDDDDD, EEEEEE, and FFFFFF" and named "Project AAAAAA" fully. The exact-name lexicon/compiler
recognized only A, producing hard_object_ids=(A,) in both queries. The original first Search returned
four A-related records (only one new); the second returned four already-seen records. This is not
merely poor ranking or an undersized budget. Plural/elided-name query scoping is still unresolved.
The successful new answer uses the repaired State context and its Evidence; it does not qualify that
Search parser. No registry aliases, name-specific rewrite or hard-filter change was introduced.

## Evidence and boundaries

Source immutable bundle:
`artifacts/evaluation/correction-followthrough-v1/live-20260907T032316Z`.
Source manifest SHA256: `c5f663e4290e06d02994c41c892532cbb85d5a21e4e7acaf65630991ad4099ce`.
Post-correction dump SHA256: `b790dffb7212e193d52c866018e75e778c90cd84a43f0d1acf8118e802f4a7b9`.

Separate diagnostic root: `artifacts/evaluation/answer-cohort-recovery-v1`.
`before.txt`, `after.txt`, and `trace_saved_snapshot.py` preserve the read-only reproducer.
Live bundle: `live-20260907T034452Z`; DB `fyralis_answer_48d13268609e`.
Runtime digest: `5d165db4821e1fa05df3a0b49d7a630ae50788336ab557489bacb33d323d1eb0`.
Receipt: completed,1/4physical calls, unchanged State/Learning, unchanged source, no failure.
Answer text and13 citations inspected separately from the operational completed flag.

The first zero-call preflight accidentally used the corpus executor's default2020 clock and exposed
an old belief. The preflight assertion caught it; that receipt remains. The harness now starts at the
saved answer's frozen time. Final zero-call preflight `preflight-20260907T034443Z` verifies all six
observed reviews and supporting handles before the live gate. Disposable preflight DBs were removed;
failed/passed bundles and live clone remain. No source receipt was rewritten.

Provider-free regression: an unrelated seed suppressed a relevant incident fact before the patch;
both seeded/unseeded variants pass afterward.33 focused State/comparison/access/uncertainty tests
pass, plus Ruff and strict mypy for the modified State module. 37 additional Learning and claim-support
consumer checks pass (70 focused tests total). No large-corpus latency or general semantic-quality claim.
Removing the gate increases lexical candidate work for seeded queries; existing output budgets do
not constitute a physical performance bound or qualification at retained10k scale.

## Lifecycle and consumer inventory

Modified `PostgresObjectLocalStateStore.search_current`; removed its seed-empty lexical guard.
Runtime QUESTION initialization and Scientific Learning `_search_observed_state` share this store:
both now retain topic matches with seeds. Learning focus remains a ranking anchor; no caller,
trajectory or write contract changed. Existing query tests cover bounds/access; Learning tests cover
the second active caller. Added the independent checkpoint-only assay and a seeded regression.
No active compatibility path, reviewer, schema, migration, public type or prompt change. Historical
migrations, original artifacts, source DB and main checkout preserved. Registry and embeddings remain
outside scope. Full-story coherence, varied propagation cases and shorthand Search scoping remain
unqualified; this result closes only the diagnosed context-exclusion failure and this question.
