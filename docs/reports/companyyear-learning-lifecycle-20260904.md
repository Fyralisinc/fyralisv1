# Automatic CompanyYear Learning lifecycle qualification

Date: 2026-09-04

## Outcome

Provider-free qualification passed. The single authorized live attempt failed after one successful
discovery call because the model returned two seeds and the assay's explicit ceiling was one seed
per frontier. No retry was made.

This proves that the existing CompanyYear scheduler can automatically write a fallback learned
belief after one durable drain, challenge it after the next drain, revise the same synthesized
State lineage and replay without Learning calls. It does not live-prove that end-to-end lifecycle.

## Frozen scope

- Source commit: `07a063520e1b9f890061a7a79303e110e78c0d40`.
- Six records in two durable three-record assimilation drains.
- Provider-free normal State assimilation; only Scientific Learning used the live model.
- At most one seed per frontier and one optional Search round per seed.
- Six physical model calls maximum and zero retries.
- Disposable uniquely named PostgreSQL database, migrated before execution and dropped afterward.

No production runtime, prompt, schema, migration, configuration or deployment byte changed. The
change consists of a regression test, qualification runner, receipts and documentation.

## Provider-free result

The immutable preflight passed with zero physical provider calls:

- automatic Learning checkpoints completed at through ordinals 3 and 6;
- each checkpoint followed its durable worker drain;
- two discovery and two hypothesis requests produced two learned-belief outcomes;
- the second learned belief revised the first on the same CompanyYear State-entry lineage;
- the predecessor was inactive and exactly one successor was active;
- no Investigation opened; and
- exact replay added zero Learning requests.

Receipt:
`artifacts/evaluation/companyyear-learning-lifecycle-v1/provider-free-preflight-v1.json`

SHA-256: `b30950c15e89f624c4af86198a7b260d2bea18915fd93862ee20ae3637559f0f`

## Live result

The first discovery call succeeded and returned two grounded hypotheses over the same three Project
State versions:

1. a shared portfolio-level dependency or constraint may explain the three blocked statuses; and
2. a shared reporting or evidence-refresh process may make the statuses stale.

Both were explicitly falsifiable. The assay then raised
`automatic lifecycle assay permits at most one seed per frontier`, as designed. Consequently:

- physical model calls: 1 of 6;
- hypothesis calls: 0;
- Search calls: 0;
- live learned-belief writes: 0;
- second automatic frontier: not reached; and
- retry count: 0.

The disposable database was removed. The failure is an assay-scope failure: the live model produced
valid discovery plurality that the qualification lane intentionally forbade. It is not proof of a
production scheduler failure, and it does not upgrade the provider-free result into live evidence.

Receipt:
`artifacts/evaluation/companyyear-learning-lifecycle-v1/runs/20260904T174000159169Z/receipt.json`

SHA-256: `38fab606915259dee3bcbda37c44d2af8d1ce1145090a77989890110ee816fa5`

## Validation

- Ruff passed for the new runner and test.
- Focused mypy passed for the new runner and test.
- The new lifecycle and existing multi-seed CompanyYear tests passed.
- Existing automatic Learning scheduling, failure/replay and same-lineage revision checks passed.
- The exact assay passed once provider-free against a disposable migrated database.
- No complete repository suite was rerun because no runtime or shared contract changed; the prior
  closeout suite remains the relevant baseline.

## Closeout boundary

Added: one automatic lifecycle regression, one bounded assay and immutable receipts.

Modified: Learning plan and implementation journey.

Superseded: the claim that automatic scheduling and fallback revision had only been proved in
separate provider-free paths.

Retired or deleted: nothing.

Preserved: scheduler, prompts, provider schemas, database schemas, migrations, configuration,
fallback admission, Investigation semantics and all prior receipts.

Still unproved: a live automatic fallback write plus later live challenge/revision, interruption
recovery, scale, deployment and production operation.
