# Disposable local ingestion infrastructure

This stack provides only the local Kafka and S3-compatible infrastructure used to qualify Fyralis
V1 adapters. It starts no Fyralis application role, connects to no source, writes no canonical
Evidence, and runs no model. The broker and MinIO ports bind only to loopback.

Use synthetic credentials and synthetic or sanitized data only:

```bash
cd deploy/local/ingestion
cp .env.example .env
# Fill both blank credential values with new disposable local values.
docker compose config --quiet
docker compose up -d --wait kafka minio
docker compose run --rm kafka-init
docker compose run --rm minio-init
docker compose ps
```

Kafka auto-topic creation is disabled. The one-shot `kafka-init` service creates exactly the topics
in `topics.txt`. The one-shot `minio-init` service creates the raw bucket and enables versioning.
All three images are pinned by digest. On the reference four-core development host, first-time
creation of all twenty-two currently active topics takes about one minute. That is stack initialization, not
signal-processing latency.

For a local S3-adapter test, expose the same synthetic values through the standard AWS SDK
credential chain; Fyralis does not accept credentials in `S3RawObjectStoreConfig`:

```bash
cd ../../..
set -a
. ./deploy/local/ingestion/.env
set +a
export AWS_ACCESS_KEY_ID="$FYRALIS_LOCAL_MINIO_ROOT_USER"
export AWS_SECRET_ACCESS_KEY="$FYRALIS_LOCAL_MINIO_ROOT_PASSWORD"
export AWS_EC2_METADATA_DISABLED=true
export AWS_DEFAULT_REGION=us-east-1
export FYRALIS_MINIO_INTEGRATION=1
pytest tests/connectors/test_s3_raw_object_store.py
```

Destroy the complete local environment, including its Kafka and MinIO data:

```bash
cd deploy/local/ingestion
docker compose down --volumes --remove-orphans
rm .env
```

Do not reuse these root credentials, volumes, or artifacts for a provider or production test.
