# Fyralis entity-resolution benchmark v1

This is the frozen ER1 provider-free benchmark for the zero-seed entity-resolution program. It
measures the current deterministic exact behavior and defines the adjudicated outcomes that later
milestones must satisfy. It does not activate a runtime resolver.

## Boundary

Each case contains the exact current `EvidenceCandidate`, a principal, and a benchmark registry
snapshot. Adjudicated mention spans, candidates, decisions and downstream authority are stored in
the same frozen fixture for scoring, but `EntityResolutionBenchmark.runtime_cases()` constructs a
closed runtime projection that excludes every `expected_*` field and all adjudicated candidate and
Object selections. The current exact control receives only that projection.

Benchmark entity keys stand in for existing canonical Object IDs inside the visible registry
snapshot; they are ordinary runtime catalog input, not hidden gold. Empty-registry cases contain no
entity keys at all.

## Coverage

The 28 cases cover:

- Slack, Jira and GitHub native identities;
- exact names, approved aliases, duplicate aliases and cross-kind surfaces;
- abbreviations, initials, overlap, renamed accounts and temporal identifier reassignment;
- native/display conflicts and invalid native-reference-to-span pairing;
- false and absent mentions, empty-registry generic and native cold start;
- ambiguity correction, merge representative selection, replay and input order;
- restricted and cross-tenant Evidence; and
- corrected authority in Retrieval, State and explicit legacy Memory.

The benchmark distinguishes extraction, candidate-generation, exact-resolution, decision-policy,
correction/replay, downstream-authority, access, order and provisional-containment failures. A
submission may also propose canonical merges so the scorer can count and reject false merges.

## Frozen thresholds

This small safety corpus is an executable specification, so every adjudicated global and
source/Object-kind slice metric is frozen at 100%. Candidate recall is measured at top 5. These are
qualification thresholds for this corpus, not a claim about production distributions. Any future
statistical or live-model qualification needs a separately versioned extension corpus and reviewed
thresholds; it must not weaken these safety cases.

The following limits are always zero: unauthorized/cross-tenant exposure, authoritative-identifier
contradiction, provisional leakage into canonical consumers, false canonical links and false
canonical merges. Replay and order stability must remain exact.

## Running

```bash
python3 scripts/run_entity_resolution_benchmark.py
python3 scripts/run_entity_resolution_benchmark.py --control gold --require-pass
```

The default command reports the frozen baseline for today's exact behavior. That baseline is
expected not to qualify: its failures are the evidence authorizing the bounded work in M2-M4 and
later candidate/review milestones. The gold control must pass and is used only to prove scorer
representability and sensitivity.
