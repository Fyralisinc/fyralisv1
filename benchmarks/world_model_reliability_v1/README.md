# Fyralis world-model reliability suite v1

This suite composes the frozen `world_model_v1` semantic oracle with independently versioned
runtime reliability conditions. It does not modify or replace the 100-event gold corpus.

The initial executable cases cover:

- exact runtime completion and access-safe observation;
- two alternate fixed-count batch partitions;
- a restricted-content public-noninterference counterfactual;
- crashes at the two existing assimilation workflow boundaries;
- one transient provider failure and durable recovery; and
- an explicit real-Learning capability gate; and
- two fresh identical-input executions for repeatability.

`WM-R008` seeds the five public mini-world trajectories as Evidence-grounded observed State, runs
the authoritative PostgreSQL Learning loop, requires one synthesized write plus call-free replay,
and emits the two public Learning task results. The deterministic provider-free model sees only the
runtime-selected trajectories; it does not receive the benchmark expectations.

Large 500/3,000/10,000/50,000-signal tiers are named in `suite.json` but disabled by default. They
are not implemented or executed by the initial small reliability closeout.

The same manifest contains a required 17-surface coverage ledger. It distinguishes executable,
partial, runtime-blocked and deferred boundaries across epistemic truth, State, belief identity,
source authority, Investigation, Retrieval/Search, answering, Learning, access, replay, provider
degradation, metamorphism, noise, semantic self-healing, Object evolution, long-horizon recovery and
efficiency. A named surface cannot disappear silently or be reported green merely because a nearby
case passes.

The suite is provider-neutral. Provider-free execution proves runtime mechanics only. Any live
model execution requires a separately declared provider, model, call cap and authorization.

Run the manifest-only validation or one bounded provider-free case from the repository root:

```bash
mkdir -p /tmp/fyralis-world-model-reliability
PYTHONPATH=src:. uv run --no-sync python scripts/run_world_model_reliability_suite.py \
  --validate-only \
  --output /tmp/fyralis-world-model-reliability/manifest.json
PYTHONPATH=src:. uv run --no-sync python scripts/run_world_model_reliability_suite.py \
  --case WM-R001 \
  --output /tmp/fyralis-world-model-reliability/WM-R001.json
```

The runner never selects a large tier unless both a large case exists and `--allow-large` is
explicitly supplied. Provider-free execution requires the default physical call limit of zero.
