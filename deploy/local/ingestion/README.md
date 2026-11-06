# Disposable local ingestion infrastructure

This stack provides only the local Kafka and S3-compatible infrastructure used to qualify Fyralis
V1 adapters. It starts no Fyralis application role, connects to no source, writes no canonical
Evidence, and runs no model. Kafka and the RustFS S3/console ports bind only to loopback.

Use synthetic credentials and synthetic or sanitized data only:

```bash
cd deploy/local/ingestion
cp .env.example .env
# Fill both blank credential values with new disposable local values.
docker compose config --quiet
docker compose pull
docker compose up -d --wait kafka s3
docker compose run --rm kafka-init
docker compose run --rm s3-init
docker compose ps
```

Kafka auto-topic creation is disabled. The one-shot `kafka-init` service creates exactly the topics
in `topics.txt`. The one-shot `s3-init` service creates the raw bucket if absent, enables versioning
and verifies it is enabled. It is safe to rerun. Kafka, RustFS 1.0.4 and AWS CLI 2.31.18 images are
pinned by digest. Initial topic creation takes about one minute on the reference development host.

For a local S3-adapter test, expose the same synthetic values through the standard AWS SDK
credential chain; Fyralis does not accept credentials in `S3RawObjectStoreConfig`:

```bash
cd ../../..
set -a
. ./deploy/local/ingestion/.env
set +a
export AWS_ACCESS_KEY_ID="$FYRALIS_LOCAL_S3_ACCESS_KEY"
export AWS_SECRET_ACCESS_KEY="$FYRALIS_LOCAL_S3_SECRET_KEY"
export AWS_EC2_METADATA_DISABLED=true
export AWS_DEFAULT_REGION=us-east-1
export FYRALIS_S3_INTEGRATION=1
pytest tests/connectors/test_s3_raw_object_store.py
```

The opt-in test checks versioning, conditional create, duplicate/conflict rejection, verified reads,
raw capture and non-null object versions. To prove container replacement preserves custody, replace
only the local S3 container and rerun the same test (the data volume is retained):

```bash
docker compose -f deploy/local/ingestion/compose.yaml up -d --wait --force-recreate s3
pytest tests/connectors/test_s3_raw_object_store.py
```

Destroy the complete disposable environment, including its Kafka and RustFS data:

```bash
cd deploy/local/ingestion
docker compose down --volumes --remove-orphans
rm .env
```

Do not reuse these root credentials, volumes, or artifacts for a provider or production test.

## Replacement and evidence boundary

On 2026-11-06 the previous `minio/minio@sha256:14cea493…` failed to pull from Docker Hub
with `pull access denied`; the same digest at Quay returned `401 Unauthorized`. The replacement uses
the [official RustFS image and persistent single-node setup](https://github.com/rustfs/docs.rustfs.com/blob/main/content/en/installation/container/docker.md).
This qualifies a disposable local S3-compatible dependency through the unchanged production-facing
`S3RawObjectStore` adapter; it does not qualify RustFS or cloud S3 for production deployment.

The `minio`/`minio-init` services, `minio-data` declaration, MinIO credential variables and
`FYRALIS_MINIO_INTEGRATION` test switch are retired. Use `s3`/`s3-init`, the fresh `s3-data` volume
and the S3 variables above. Existing MinIO volumes and historical receipts are preserved, and RustFS
does not mount or migrate that data. If an old MinIO container remains, stop it before starting this
stack so it releases ports 9000/9001; retain its volume until its evidence is no longer needed.
No application runtime, adapter contract, schema, migration, provider credential or canonical path
changes with this replacement. There is no compatibility fallback or dual object-store writer.
