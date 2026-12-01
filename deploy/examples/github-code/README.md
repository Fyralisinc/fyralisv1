# Native GitHub code in a BYOC deployment

This profile attaches the code role to an existing GitHub connection reviewed and activated through
Fyralis onboarding. It does not create another App or enable Think. Apply the complete release
migration bundle and exact `code-index` database policy before starting the role. Historical local
qualification images are not production releases.

Build on a publisher machine with the release policy's exact Python/build tools:

```bash
python scripts/fetch_pinned_code_model.py --output-dir /absolute/private/code-model
python -m scripts.build_release --code-model-root /absolute/private/code-model --output-dir dist/release
```

The fetch uses the fixed public model revision and seven SHA-256 pins. A preloaded offline bundle
can be supplied instead; corrupted files must be corrected explicitly. The builder stages only the
wheel, hashed dependency lock and verified model files, runs offline nonroot model inference and
keeps its clean-source, migration, scan and external OIDC signature gates. Code, CocoIndex, local
Jina embedding and ingestion dependencies are included. No runtime model download, remote model
account or embedding API secret is required. Production uses the resulting verified image digest;
keyless signing remains bound to the release policy's approved publisher identity.

Before rendering `values.json`, configure these deployment references with the customer's managed
credential store. Do not put credential values in the values file or source ConfigMap:

- The role-specific database Secret has `database-url` for an applied nonowner `code-index` login.
  Its generated name is `<release>-fyralis-code-index-database` (long names use the chart's hash).
  The ConfigMap named by `databaseTrustConfigMapName` contains the database CA as `ca.pem`.
  The runtime forces `verify-full` with that CA, including when a URI requests weaker TLS.
- `<release>-fyralis-code-index-raw-custody` contains `access-key-id` and `secret-access-key`.
  Use a tenant-dedicated identity limited to the two buckets: bucket readiness/ListBucket, GetObject
  and PutObject for raw `raw/v3/*` and code `code/v1/*`; no object deletion, public access or broad
  account administration. Configure bucket retention/immutability in the customer's storage policy.
  For `aws:kms`, grant the exact customer's key and set its ARN in `rawS3KmsKeyId`.
- `appSecretName` and `appSecretKey` identify the customer-owned App private key already saved by
  guided onboarding. Do not reset/reinstall an existing App. Use a directory projection, not a
  subPath, so Kubernetes updates become visible. Align the onboarding GitHub
  `private_key_mount_root` with `/var/run/secrets/fyralis/sources/github`, its Secret target with
  these names, and keep only the GitHub policy/profile in the projected source ConfigMap.
- The source ConfigMap supplies the same tenant, source instance and connector identity used by
  onboarding; the role derives repositories, PRs, branches and commits from reviewed authority and
  provider APIs. Never insert an enabled authority or repository ID with SQL to bypass onboarding.
- Supply an approved HTTPS CONNECT gateway and its exact namespace/pod selector. Permit GitHub's
  API and the configured object-storage endpoints at that gateway; the role has no open Internet
  NetworkPolicy rule. Select the actual database endpoint's namespace/pod labels too. These are
  deployment routing prerequisites, not customer onboarding fields.

Render using the verified release digest and validate with `scripts/check_deployment.py` plus its
manifest/signature-bundle/wheel/SBOM/scan arguments before applying. The example leaves every other role at its
existing chart default; combine it with reviewed ingestion/control-plane values when deploying a
whole stack. It creates no credential values. Runtime probes address private port8799; no public
Service/Ingress is created. Only the4Gi ephemeral workspace is writable; source configuration,
public database trust and the App key are read-only. One Recreate replica keeps the existing2Gi/2CPU
and ten-request/five-second budget. Baseline graphs become available before background vectors.

Rotate object-store credentials in the managed store, update the referenced Secret and roll this
one workload because environment projections are process-bound. For App key rotation, project the
new valid key before retiring the old provider key; installation-token refresh rereads the directory
projection. Use reviewed reconnect for a changed App/installation or revoked authority. Preserve
source generations, attempts and raw/snapshot custody during recovery. Ephemeral workspace loss is
recovered from durable acquisition/job/checkpoint rows and immutable storage; it is not a reason to
reauthorize, clear queues or increase budgets.

Target-cloud account, TLS endpoints, scoped IAM/KMS, gateway routing, release signing and operational
qualification must be supplied and executed for the actual deployment. Local kind, unsigned working
tree images and component TLS tests do not prove those gates. Employee access and public-domain
setup remain deferred; Think and route release stay off.

Signed publisher/consumer commands and the required clean-tag GitHub run are documented in
`deploy/release/README.md`. Local unsigned images cannot pass deployment release verification.
