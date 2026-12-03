# Isolated native TLS ERP qualification infrastructure

Run from the repository root with its installed virtual environment:

```sh
.venv/bin/python deploy/local/erp-core/run.py \
  --receipt /tmp/erp-native-tls-receipt.json \
  -- .venv/bin/python -m pytest path/to/authorized_integration_test.py
```

Without a command, the runner performs infrastructure proofs and exits. It propagates the child
command's status. A successful receipt includes that status and confirms retirement of owned
resources. The receipt contains no credential, certificate private key, KMS material, DSN or payload.
The optional receipt path must not name an existing historical receipt.

This is test infrastructure, not a deployed Fyralis service or a production qualification. It uses
only cached digest-pinned PostgreSQL 16, Kafka 4.0.2 and RustFS 1.0.4 images; `--pull never` prevents an implicit
image upgrade or download. Each invocation selects unused loopback ports and unique owned container
names. The native Kafka client and controller listeners require TLS and trusted client certificates.
RustFS serves HTTPS itself; there is no terminating TLS proxy. Hostname verification remains enabled.
The local root/KMS credentials and two-day test CA/server/client keys are generated under a private
temporary directory outside the repository. RustFS KMS keys are provisioned through its signed native
Admin API, not fabricated directly in its key directory.

The runner creates one empty synthetic raw bucket, enables versioning, and proves an SSE-KMS
PUT/HEAD/GET with exact recovered bytes and matching encryption/key metadata. It additionally checks
that those plaintext payload bytes are absent from the owned object-store files. This focused probe
is evidence about this pinned test backend; it does not audit the encryption implementation.
Kafka metadata readiness, a TLS handshake and rejection without a client certificate are checked.
Both services reject their server certificate when the generated CA is not trusted. Integration
commands must additionally prove their actual acquisition/publication/recovery behavior.

## Child environment contract

| Variable | Meaning |
| --- | --- |
| `FYRALIS_ERP_KAFKA_BOOTSTRAP_SERVERS` | Owned Kafka loopback endpoint |
| `FYRALIS_ERP_KAFKA_SSL_CA_LOCATION` | Generated trusted CA file |
| `FYRALIS_ERP_KAFKA_SSL_CERTIFICATE_LOCATION` | Generated client certificate |
| `FYRALIS_ERP_KAFKA_SSL_KEY_LOCATION` | Generated client private key |
| `FYRALIS_ERP_TLS_CA` | Generated CA for the authenticated gateway |
| `FYRALIS_ERP_TLS_EDGE_CLIENT_CA` | Separate client CA trusted by the gateway, never by Kafka |
| `FYRALIS_ERP_TLS_SERVER_CERTIFICATE`, `FYRALIS_ERP_TLS_SERVER_KEY` | Central qualification gateway TLS identity paths |
| `FYRALIS_ERP_TLS_CLIENT_CERTIFICATE`, `FYRALIS_ERP_TLS_CLIENT_KEY` | Edge qualification client identity paths |
| `FYRALIS_ERP_TLS_CLIENT_A_CERTIFICATE`, `FYRALIS_ERP_TLS_CLIENT_A_KEY` | Client CN `erp-synthetic-client-company-a`, mapped only to company A |
| `FYRALIS_ERP_TLS_CLIENT_B_CERTIFICATE`, `FYRALIS_ERP_TLS_CLIENT_B_KEY` | Client CN `erp-synthetic-client-company-b`, mapped only to company B |
| `FYRALIS_ERP_S3_ENDPOINT` | Owned native HTTPS S3 endpoint |
| `FYRALIS_ERP_RAW_BUCKET` | `erp-synthetic-raw` in the owned backend |
| `FYRALIS_ERP_S3_SERVER_SIDE_ENCRYPTION` | `aws:kms` |
| `FYRALIS_ERP_S3_KMS_KEY_ID` | Actually provisioned local test KMS key ID |
| `AWS_CA_BUNDLE` | Generated trusted CA for botocore |
| `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | Ephemeral synthetic S3 credentials |
| `AWS_DEFAULT_REGION`, `AWS_EC2_METADATA_DISABLED` | `us-east-1`, `true` |
| `FYRALIS_TEST_ADMIN_DSN` | Fresh invocation-owned isolated PostgreSQL TLS admin connection; generated credentials stay outside the repository and in child process environment |
| `FYRALIS_ERP_DOCKER_GATEWAY_NETWORK` | Invocation-owned network for the central profile |
| `FYRALIS_ERP_DOCKER_KAFKA_BOOTSTRAP_SERVERS` | Native internal TLS listener, `erp-kafka.test:29092` |
| `FYRALIS_ERP_DOCKER_S3_ENDPOINT` | Native internal HTTPS endpoint, `https://erp-s3.test:9000` |
| `FYRALIS_ERP_DOCKER_DATABASE_DSN` | Owned internal PostgreSQL TLS connection; central only |
| `FYRALIS_ERP_TLS_DIRECTORY` | Host certificate directory, mounted as `/tls` in the central test container |

Use `KafkaRuntimeConfig(security_protocol="SSL", ssl_ca_location=..., ssl_certificate_location=...,
ssl_key_location=...)`. Use `S3RawObjectStoreConfig(endpoint_url=..., bucket=...,
server_side_encryption="aws:kms", kms_key_id=...)`. Do not enable insecure transport options.

The current runner creates a separate empty PostgreSQL cluster for each invocation. Its generated
credentials remain in a private environment file and process memory. Native TLS certificate and
hostname verification are required for both its loopback and internal endpoints; readiness checks
`pg_stat_ssl` on the actual connection. It never connects to or changes the existing local
PostgreSQL container. Tests use the repository's owned-empty-database fixture and exact-OID/no-client
retirement checks inside this owned cluster. No source database is copied. Earlier receipts using
the existing synthetic PostgreSQL administrator remain historical proof and are not rewritten.

The runner also creates one owned gateway network. Kafka advertises separate external and internal
TLS listeners, and S3/PostgreSQL have internal aliases. This lets the actual central candidate run
on only that network while the edge additionally joins a separately owned private-provider network.
Internal DSNs, raw-store credentials, broker credentials, server keys and the complete central
runtime must never be mounted into the edge artifact. The private network is provided by the
specific edge proof, rather than attached to the central profile.

Company A/B client identities are signed by the separate edge-client CA. The gateway trusts that
CA for client authentication; clients still verify the gateway's native server CA. Kafka trusts only
the native CA, so an edge gateway certificate cannot become a broker credential. The runner must
execute that negative TLS check, in addition to checking that the edge receives no native secrets.

Kafka memory is bounded to 768 MiB (384 MiB heap), RustFS/PostgreSQL to 512 MiB each, and each container to one CPU.
Kafka segments are 10 MiB with bounded retention. These are infrastructure safety bounds, not the
ERP capacity profile or production SLO. Each owned container has an invocation-specific ownership
label. In `finally`, the runner verifies that label before removing only its own containers, checks
that those exact container names are absent, and removes its temporary keys/data. Failed startup
also follows this cleanup. It never prunes Docker volumes/images or resets an existing topology.
SIGKILL or host loss may bypass Python cleanup; identify the exact invocation ownership label before
any manual cleanup. Preserved content-free receipts remain outside the retired temporary directory.

## Setup failure retained

The first native KMS key-creation probe returned HTTP 400 because the test Admin API signer omitted
`x-amz-content-sha256`. The response was `InvalidRequest` with the missing-header reason; no key was
created. The test signer now supplies the exact SHA-256 payload header before SigV4 signing. The
subsequent signed API create plus encrypted PUT/HEAD/GET passed. This was a test setup correction,
not an object-store policy change, storage downgrade or bypass of an authorization control.

Configuration references: [Apache Kafka TLS](https://kafka.apache.org/31/security/encryption-and-authentication-using-ssl/),
[RustFS native TLS](https://docs.rustfs.com/en/integration/tls-configured),
[RustFS local KMS](https://docs.rustfs.com/en/security-compliance/encryption/kms), and the pinned
[RustFS KMS Admin API implementation](https://github.com/rustfs/rustfs/blob/46337942d55f3a8e6a97b147ca98d9ea8115555d/rustfs/src/admin/handlers/kms_keys.rs).
