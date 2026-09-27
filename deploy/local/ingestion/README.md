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
docker compose up -d --wait
docker compose wait kafka-init minio-init
docker compose ps
```

Kafka auto-topic creation is disabled. The one-shot `kafka-init` service creates exactly the topics
in `topics.txt`. The one-shot `minio-init` service creates the raw bucket and enables versioning.
All three images are pinned by digest. On the reference four-core development host, first-time
creation of all sixteen topics takes about one minute. That is stack initialization, not
signal-processing latency.

Destroy the complete local environment, including its Kafka and MinIO data:

```bash
docker compose down --volumes --remove-orphans
rm .env
```

Do not reuse these root credentials, volumes, or artifacts for a provider or production test.
