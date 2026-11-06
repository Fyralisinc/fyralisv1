# Local ingestion object-store repair — 2026-11-06

The disposable local stack now uses official RustFS 1.0.4 through the unchanged
`S3RawObjectStore` production-facing adapter. Fresh image pulls, fresh-volume startup, HTTP health,
idempotent versioned bucket initialization, conditional raw custody and persisted object versions
across container replacement pass. This is provider-free local dependency qualification, not cloud
S3 or production operation qualification.

## Failure and replacement

The previous Docker Hub image
`minio/minio@sha256:14cea493d9a34af32f524e538b8346cf79f3321eff8e708c1e2960462bd8936e`
failed with `pull access denied for minio/minio, repository does not exist or may require docker login`.
The same digest at `quay.io/minio/minio` failed with `401 Unauthorized`. A registry-only repair
therefore did not work. No claim is made about the registry owner's reason for withdrawing access.

The [official RustFS Docker instructions](https://github.com/rustfs/docs.rustfs.com/blob/main/content/en/installation/container/docker.md)
provide the single-node persistent-volume setup. The actual fresh pulls resolved to:

| Component | Release | Immutable reference |
|---|---|---|
| RustFS | 1.0.4 | `rustfs/rustfs@sha256:ed9210d6411d77ffceb70d94b964a3cb7d225983368bc25bebe01e995293dcc2` |
| AWS CLI initializer | 2.31.18 | `amazon/aws-cli@sha256:1a491b258590cc66866cd550f592edff80082f44daf1d903820daeca2f4954de` |

Both references were subsequently pulled by digest through the committed Compose definition.
The RustFS binary reported git commit `46337942d55f3a8e6a97b147ca98d9ea8115555d`, version 1.0.4.

## Executed proof

The project `fyralis-s3-repair-20261106` created a fresh
`fyralis-s3-repair-20261106_s3-data` volume. Only synthetic credentials and the sanitized fixed raw
test body were used. No provider, PostgreSQL, Kafka or model call was required by this gate.

1. Fresh `docker pull rustfs/rustfs:1.0.4` and `docker pull amazon/aws-cli:2.31.18` succeeded.
2. `docker compose -p fyralis-s3-repair-20261106 -f deploy/local/ingestion/compose.yaml
   up -d --wait s3` created the volume and reached healthy.
3. `run --rm s3-init` returned `Enabled`, twice, proving fresh initialization and idempotent rerun.
4. `curl --fail http://127.0.0.1:9000/health` returned status `ok` and version `1.0.4`.
5. With `FYRALIS_S3_INTEGRATION=1` and SDK synthetic credentials,
   `pytest tests/connectors/test_s3_raw_object_store.py
   tests/deployment/test_local_ingestion_infrastructure.py` passed **15 tests**. The real S3 case
   verified conditional creates, duplicate equality, conflicting-byte denial, verified V1/V3 reads,
   raw capture, enabled versioning, and exactly one non-null version per key despite duplicates.
6. `up -d --wait --force-recreate s3` replaced the container while retaining the volume. The same
   **15 tests passed** again.
7. `docker kill --signal KILL fyralis-s3-repair-20261106-s3-1`, followed by
   `up -d --wait s3`, returned healthy; all **9 S3 adapter tests passed**.
8. Before a second forced replacement, the three exact key/version-ID/ETag tuples were captured.
   Immediately after replacement, before any rewriting test, the tuples were byte-identical.
   The subsequent **9 S3 tests passed**, including verified reads and no extra versions.
9. Scoped Ruff and `git diff --check` passed. A global scan found no active old image, MinIO
   credential variable or old integration-switch consumer in `src`, `scripts`, `deploy`, `tests`,
   `README.md` or plans; the local README deliberately records the retirement names.

The exact persisted identifiers are retained in the companion
[receipt](artifacts/local-ingestion-object-store-20261106/receipt-v1.json).

## Lifecycle inventory

Added: generic local `s3` and `s3-init` services, fresh `s3-data`, explicit versioning assertions and
this versioned proof. Modified: local Compose, `.env.example`, operator README, deployment config
tests and the existing opt-in S3 test. Superseded/retired now: MinIO image references, services,
volume declaration, credential names and test switch. No runtime adapter or second custody path
was added; the production S3 configuration and SDK credential chain remain the same.

Deleted now: only the obsolete active configuration and test names. Preserved: all historical
migrations, failed/successful reports and receipts, any existing old MinIO volume/data, Kafka
configuration and production deployment settings. No schema, migration, semantic contract,
canonical writer, source normalization or model behavior changed. There is no temporary
compatibility flag or dual writer to remove later. Old local MinIO data is intentionally not
mounted into RustFS; this change does not claim to migrate or restore that data.

The root integration owner updates shared learning records and the all-source qualification report.
Local container replacement/crash recovery does not prove backup restoration, multi-node durability,
cloud grants or production operation.
