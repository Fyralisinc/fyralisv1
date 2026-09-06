# Fyralis entity-resolution benchmark v2

This ER2 benchmark is a versioned extension of the frozen ER1 corpus. It preserves the same 28
adjudicated outcomes and current exact baseline while adding normalized native-span structure to
three `EvidenceCandidate` fixtures that could not safely associate an opaque source identifier with
canonical text in v1. It qualifies extraction only and does not activate a runtime resolver.

## Boundary

Each case contains the exact current `EvidenceCandidate`, a principal, and a benchmark registry
snapshot. Adjudicated mention spans, candidates, decisions and downstream authority are stored in
the same frozen fixture for scoring, but `EntityResolutionBenchmark.runtime_cases()` constructs a
closed runtime projection that excludes every `expected_*` field and all adjudicated candidate and
Object selections. The current exact control receives only that projection.

Benchmark entity keys stand in for existing canonical Object IDs inside the visible registry
snapshot; they are ordinary runtime catalog input, not hidden gold. Empty-registry cases contain no
entity keys at all.

Provider-native structure that cannot be recovered safely from canonical content alone uses the
existing string-valued `attributes` field. `identity_annotations.v1` is a canonical JSON array of
`namespace`, `value`, `surface`, `start` and `end`; its offsets and surface refer to the exact
persisted content. This is a normalization convention within the unchanged `EvidenceCandidate`
contract, not a seed mapping or a canonical Object assertion. Slack/Jira tokens remain directly
parseable; GitHub opaque IDs and the Jira v2 display-name correction fixture exercise the
structured form. The retained Jira v1 source profile is unchanged.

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
python3 scripts/run_entity_resolution_benchmark.py --root benchmarks/entity_resolution_v2
python3 scripts/run_entity_resolution_benchmark.py --control extraction --require-pass
python3 scripts/run_entity_resolution_benchmark.py \
  --root benchmarks/entity_resolution_v2 --control gold --require-pass
```

The explicit-root current command reports today's exact behavior against v2. That baseline is
expected not to qualify: its failures are the evidence authorizing the bounded work in M2-M4 and
later candidate/review milestones. The gold control must pass and is used only to prove scorer
representability and sensitivity. The extraction control selects v2 by default, is mapping-free,
grants no Object authority and must pass only the ER2 extraction/safety gate; later candidate,
exact-resolution and decision-policy metrics intentionally remain red.
