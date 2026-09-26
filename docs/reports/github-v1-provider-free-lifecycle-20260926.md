# GitHub V1 provider-free lifecycle qualification — 2026-09-26

## Claim

The GitHub V1 provider-free lifecycle matrix passes. An integrated sanitized PostgreSQL test now
proves that a later provider snapshot advances the authored and provider-lifecycle Evidence heads
for one pull request, emits `reconcile`, preserves prior revisions and replays idempotently. An issue
omitted from that refresh remains unchanged; no deletion Evidence or deletion cause is inferred.

Existing executable cases in the same focused run prove bounded multi-page polling and checkpoint
resume, stale-generation rejection, raw-payload volatility, same-revision semantic conflicts,
permission narrowing, installation-generation fencing and successful-inventory PR-overlay
retirement.

## Validation

The matrix ran against a fresh disposable PostgreSQL 16 database with the exact qualified pgvector
0.8.6 image:

```text
pgvector/pgvector:0.8.6-pg16-bookworm
sha256:eac621400b7b7ff52493883e41e930e3d104695fea5b68cc0c42370cf7880067
```

The focused command covered these suites and passed 49 cases:

```text
tests/connectors/test_github_acquisition_runtime.py
tests/connectors/test_github_normalization_adapter.py
tests/app/test_github_trial_postgres.py
tests/app/test_github_overlay_registry_postgres.py
```

The disposable database existed only for this run and was removed afterward. Its contents are not
recoverable; no retained receipt depended on them.

## Boundaries

This is provider-free component and integration qualification, not live-provider or production
qualification. It made no GitHub request, used no credential or customer data, performed no
external model call or Think activation, and changed no production source, schema, migration,
dependency or deployment setting.

The following remain open under TODO-20260916-085: fresh live multi-page refresh, actual provider
revision and deletion behavior, real permission revocation/narrowing, installation replacement,
rate behavior, webhook/scheduled operation, governed transport and production deployment.
