# Fyralis world-model benchmark v1

This frozen benchmark defines one defensible answer to what Northstar Systems currently believes
after each meaningful Evidence update. It contains 32 interacting Objects, 100 Evidence events in
20 ordered batches, 93 explicit State transitions, five full-company checkpoints, active
relationship projections, an answerability suite and a separate learning mini-world.

The benchmark judges semantics. It does not prescribe prompt wording, provider, State text format,
database schema or runtime architecture. A system adapter must project its output into the
structured submission contract described in `scoring.md`.

## Files

- `fyralis-world-model-benchmark-v1.md` freezes the purpose, interpretation rules and semantic
  decisions.
- `objects.yaml`, `sources.yaml` and `dimensions.yaml` define the world and dimension questions.
  They use JSON-compatible YAML so the validator needs no YAML dependency.
- `evidence.jsonl` is the ordered 100-event stream.
- `gold_operations.jsonl` declares every event's `ADD`, `REVISE`, `CLOSE` or zero-write outcome and
  whether it belongs in current State, Evidence, history or source description.
- `gold_state.jsonl` gives the exact fused belief, semantic value, basis, uncertainty, access scope,
  supersession lineage and retained history for every State write.
- `gold_relationships.jsonl` gives the lifecycle of active derived edges.
- `checkpoints/` freezes the entire current company model after Evidence 20, 40, 60, 80 and 100.
- `questions.jsonl` names the exact State, history, relationship and Evidence dependencies for 15
  answerability questions and includes a human-readable ideal answer.
- `learning/` is a separate five-trajectory learning world with one qualified positive pattern and
  one required negative result.
- `coverage.yaml` maps 22 hard semantic cases to their Evidence sequences and gold behavior.
- `scoring.md` defines structural metrics and the adapter/submission boundary.
- `manifest.json` freezes SHA-256 digests for every benchmark-contract file.

## Validate and score

```bash
PYTHONPATH=src:. uv run --no-sync python scripts/run_world_model_benchmark.py

PYTHONPATH=src:. uv run --no-sync python scripts/run_world_model_benchmark.py \
  --submission /absolute/path/to/submission.json
```

For adapter development only, emit the contract-perfect reference shape:

```bash
PYTHONPATH=src:. uv run --no-sync python scripts/run_world_model_benchmark.py \
  --emit-gold-submission /tmp/world-model-gold-submission.json
```

The emitted file is an oracle plumbing control, not a model-quality result.

## Freeze rule

Do not edit v1 expected outputs to make a runtime pass. A conceptual gold correction requires a
new benchmark version, a written rationale and a new manifest. The v1 manifest must continue to
verify byte-for-byte.
