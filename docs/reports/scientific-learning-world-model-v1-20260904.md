# Scientific Learning direct World Model corpus v1

Date: 2026-09-04

## Result

The exact-commit provider-free gate passed in 1.098799 seconds.

```text
checked-in observed State corpus
  -> real Scientific Learning discovery
  -> initial CompanyYear belief
  -> later observed counterexamples
  -> same-lineage belief revision
  -> call-free replay
```

The run created zero Assimilation jobs. Learning saw only the versioned observed State histories;
the seven minimal Evidence records existed solely to satisfy real provenance, access and learned-
write admission.

## Corpus

`benchmarks/scientific_learning_world_model_v1/corpus.json` defines:

- one CompanyYear Organization and four Projects;
- four initial release-review outcomes: three missing-owner/slow-approval cases and one
  assigned-owner/same-day contrast; and
- three later revisions: missing-owner/same-day counterexamples on the original Projects.

The corpus contains no expected learned output, synthesized State or model response.

## Observed execution

- Physical provider calls: 0.
- Assimilation jobs: 0.
- Minimal provenance Evidence: 7.
- Observed State versions: 7.
- Discovery calls: 2.
- Hypothesis calls: 2.
- Initial outcome: `learned_belief`.
- Counterexample outcome: `learned_belief` revision.
- Synthesized State versions: 2 on one lineage.
- Active synthesized successors: 1.
- Investigations: 0.
- Frontier and seed replay: call-free.
- Disposable database removed: yes.

## Reproduce

```bash
PYTHONPATH=.:src uv run --no-sync python scripts/run_scientific_learning_world_model.py \
  --receipt /tmp/scientific-learning-world-model.json
```

The default receipt is immutable and therefore intended to be written once for an exact source
commit. Use a new explicit path for local repetitions.

## Evidence

- Source commit: `bd4c76dce7ac8bd956a14cde9b41a561076a6957`.
- Corpus SHA-256: `06f804200e8d8451fe6e2c432116c8010509a49ff00fe516a74a2cb426a0094f`.
- Receipt: `artifacts/evaluation/scientific-learning-world-model-v1/provider-free-receipt.json`.
- Receipt SHA-256: `f70903810b4859c0024739bc1dc68aed86fb5ab289a1ae72623f55a115885a2d`.

## Proof boundary

This proves direct observed-State loading, Scientific Learning discovery, fallback persistence,
counterexample-driven same-lineage revision and replay. It does not prove Assimilation quality,
live-model judgment, Search quality, scale, deployment or production operation. The existing small
Evidence-to-Assimilation path remains the separate composition smoke test.
