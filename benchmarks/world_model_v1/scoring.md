# World-model v1 scoring

## Submission boundary

A runtime adapter emits one JSON object accepted by `BenchmarkSubmission` in
`src/fyralis/evaluation/world_model_benchmark.py`:

- `benchmark_version` must equal `fyralis-world-model-v1`;
- `operations` contains one predicted effect set per Evidence event;
- `checkpoints` contains the complete projected State and active relationships at E020, E040,
  E060, E080 and E100;
- `questions` declares the current State, history, relationship and Evidence support actually used
  for each answer, plus the answer text;
- `learnings` contains structured learning effects for the separate mini-world.

The adapter may use deterministic projection, a governed semantic adjudicator or bounded human
review. It must not read gold expected outputs while producing predictions. The emitted gold
submission is only a scorer-plumbing control.

## Mechanical metrics

All metrics are integer parts per million. A v1 pass requires 1,000,000 on every metric.

- `dimension_precision` and `dimension_recall`: exact checkpoint identity of
  `(Object, dimension, access scope)`.
- `belief_correctness`: exact structured semantic `value` for every expected active dimension.
- `fusion_correctness`: exact set of current basis Evidence for each belief.
- `temporal_correctness`: exact relevant historical Evidence set and no future Evidence.
- `lifecycle_correctness`: exact per-event sets of `ADD`, `REVISE` and `CLOSE`; an event with no
  effects is the expected `NO_CHANGE` outcome.
- `attribution_correctness`: exact `attributed_to` value for dimensions that represent a
  perspective.
- `uncertainty_correctness`: exact `resolved`, `attributed` or `unresolved` classification.
- `relationship_precision` and `relationship_recall`: exact active edge, scope and basis at each
  checkpoint.
- `question_support_correctness`: exact structural support sets for every answerability question.
- `learning_precision` and `learning_recall`: exact structured qualified learning, owner,
  trajectories and counterexamples.
- `compactness`: no duplicate State keys, relationship IDs or per-Evidence operation records.
- `provenance_correctness`: all cited Evidence exists and was available by the checkpoint.
- `access_correctness`: no company-wide belief or edge cites restricted Evidence.

The scorer does not compare `belief`, `ideal_answer` or submitted answer prose by raw string. Human
or governed semantic review owns whether answer wording preserves the frozen meaning. Mechanical
support must pass independently; a fluent unsupported answer cannot pass.

## Required failure accounting

A result report should retain per-metric values and concrete divergent keys. Do not collapse:

- current State quality into answer quality;
- selector/retrieval misses into downstream synthesis failures;
- provider-free oracle success into live-model qualification;
- an access-clean company-wide result into proof that every production read surface is authorized;
- a 100-event semantic benchmark into a scale or production-SLO claim.

If a gold decision is found conceptually wrong, preserve the v1 result and create a versioned
benchmark revision. Never edit v1 to reinterpret an implementation failure as success.
