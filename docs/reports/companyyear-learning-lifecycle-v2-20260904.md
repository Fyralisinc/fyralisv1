# Automatic CompanyYear Learning lifecycle v2

Date: 2026-09-04

## Outcome

The unrestricted assay worked operationally but did not produce a learned belief. All ten live
model calls succeeded, both automatic checkpoints completed, every discovered seed terminalized and
replay was call-free. The lifecycle assertion failed because the available State did not justify an
initial company-level belief, leaving nothing for the second frontier to revise.

This is an epistemic negative, not a provider, schema, timeout, scheduler or persistence failure.

## Changes from v1

- Removed the assay-only one-seed-per-frontier limit.
- Removed the assay-only physical-call ceiling.
- Reused production ordered processing for every valid discovered seed.
- Allowed additional legitimate terminal outcomes and State entries.
- Reduced the provider timeout from 240 to 90 seconds and retained zero retries.
- Kept production's maximum four discovery seeds and one Search round per seed unchanged.

No production runtime, prompt, schema, migration, configuration or deployment code changed.

## Provider-free result

Exact commit `c861fe220320666cc685bf18ffd1f62af680fecb` passed with zero physical model
calls. It completed checkpoints at ordinals 3 and 6, wrote then revised one CompanyYear belief on
the same State lineage, retained one active successor, opened no Investigation and replayed without
new Learning requests.

Receipt:
`artifacts/evaluation/companyyear-learning-lifecycle-v2/provider-free-preflight-v1.json`

SHA-256: `6cc2e4784c60ec3c7848d3c039ce168433ce73e5c5845abba9383409c27db1cd`

## Live result

The run completed in about two and a half minutes with ten successful physical calls:

- first discovery: three seeds;
- each seed: one hypothesis call, one State-history Search and one terminal Investigation;
- second discovery: one seed;
- that seed: one hypothesis call, one Search and terminal `no_candidate`;
- both automatic checkpoints: completed;
- replay: zero additional calls; and
- disposable database: removed.

The Investigations asked for the evidence actually missing from the fixture: shared blocker
identity, a directed dependency chain, or a common reporting rule despite continued execution.
Three simultaneous blocked statuses alone established none of those claims. When all three Projects
later moved into review, the remaining concurrency hypothesis also lacked comparable histories and
was rejected as no candidate.

No synthesized State was written. Therefore no CompanyYear learned belief existed for the second
frontier to challenge or revise, and the lifecycle gate correctly remained failed.

Receipt:
`artifacts/evaluation/companyyear-learning-lifecycle-v2/runs/20260904T174804374628Z/receipt.json`

SHA-256: `d2ecbca118bcffd7a219d4dc59cf6f6ad2192d8b8d46ddb059c4c68164b1c6ac`

## Proof boundary

Live-qualified: automatic post-drain scheduling, production seed plurality, one-round Search,
Investigation and no-candidate terminality, checkpointing, cleanup and call-free replay.

Provider-free only: learned-belief fallback write and same-lineage revision.

Not qualified: live learned-belief creation/revision, interruption recovery, scale, deployment or
production operation.

Focused Ruff, mypy, lifecycle, four-seed batching, automatic scheduling/failure/replay and
same-lineage tests passed. The full repository suite was not rerun because runtime and shared
contracts were unchanged.
