# Scientific Learning CompanyYear lifecycle qualification

Date: 2026-09-04  
Source commit: `0320819670689a79a513827046a52ed27d8961b4`  
Model: `gpt-5.6-sol`, medium reasoning  
Live ceiling: one frontier, one targeted seed, three physical calls

## Outcome

The gate passed. Later observed Object State can now find a relevant CompanyYear-owned belief,
challenge it before novel hypotheses and revise the same trusted target. The live model used two
calls and did not request Search.

```text
later Project State
  -> grounded-Object relevance finds active CompanyYear belief
  -> discovery emits that challenge first
  -> one hypothesis call tests four Object histories
  -> same target + same dimension revision
  -> trusted runtime keeps the write on CompanyYear
```

The final live proposal was:

> In the four observed company releases, assigning a rollback owner did not guarantee same-day
> readiness approval: an owned release could still incur a multi-day wait. This supports neither a
> causal effect nor a general rate estimate. Future expectation should allow delays despite
> ownership unless another readiness state distinguishes outcomes; repeated additional histories
> showing uniformly same-day approval for owned releases would weaken this belief.

The response grounded all four issued Object histories and explicitly used Atlas, Beacon and Cedar
as falsification pressure. It retained the exact active target
`learned-companyyear-rollback-v1`, retained dimension
`rollback ownership association with readiness waits`, and selected revision rather than
retirement. There were no counterexample IDs, but the contract permits falsification cases without
labeling them actual counterexamples; the rationale explains why the three same-day cases pressure
but do not refute the narrowed claim.

## Provider-free runtime proof

The focused PostgreSQL fixture performs the persistence half end to end:

1. Write an initial learned belief to the trusted CompanyYear fallback.
2. Append three later observed Project-State revisions.
3. Retrieve the active belief through overlap with its persisted grounded Object IDs.
4. Require discovery to target that belief before any novel seed.
5. Revise the same State-entry lineage on the same CompanyYear Object.
6. Verify the predecessor is inactive, exactly one narrowed successor is active, no Investigation
   opened, and frontier plus seed replay made zero additional model calls.

Focused Scientific Learning/provider checks, Ruff, strict mypy and the public-contract snapshot
passed before the live attempt.

The one complete provider-free repository suite reproduced exactly 49 previously documented
baseline failures in legacy evaluation/preflight and one existing architecture-boundary path. No
changed Learning, provider-schema or lifecycle-assay test failed.

## Live accounting

- Call 1: discovery, 3,160 rendered characters, success.
- Call 2: hypothesis, 7,074 rendered characters, success.
- Search: none.
- Calls used: 2 of 3.
- Failures: none.
- Retry: none.

## Artifacts

- Provider-free preflight:
  `artifacts/evaluation/scientific-learning-lifecycle-v1/provider-free-preflight-v1.json`
  - SHA-256: `522464d8a645a76632bb9b776543230a4654a75e661b4ee0cd76da07ab6229eb`
- Live receipt:
  `artifacts/evaluation/scientific-learning-lifecycle-v1/runs/20260904T164649434606Z/receipt.json`
  - SHA-256: `9ca5c2f0e27e7fd6b61e5155cd50c5fea2cea1293eab8888aec0c664d4db3a4d`

## Proof boundary

This is combined evidence, not one live database run:

- Provider-free proves trusted relevance, target routing, PostgreSQL same-lineage persistence,
  Investigation non-writing and call-free replay.
- Live proves the production prompt/schema/model can discover and produce the intended bounded
  revision on the frozen lifecycle fixture.
- It does not prove automatic CompanyYear scheduling, interruption recovery, deployment,
  production operation or general learning quality across arbitrary companies.

No migration, database table, prompt, response model, index, raw-Evidence Learning path or second
judge was added.
