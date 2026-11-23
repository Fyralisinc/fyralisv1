# Managed document profiles

The chart keeps all workloads disabled with zero replicas by default. The existing
`evidenceCoordinator`, `notionAggregate` and `documentProjection` profiles retain their separate
owners. `documentRoutes` selects the existing fourth Evidence-coordinator workload; it adds no CLI
role, database principal or provider credential.

| Values profile | Workload selector | Dependencies | Database principal |
| --- | --- | --- | --- |
| `evidenceCoordinator` | default normalized delivery | Existing normalized transport and database | `evidence-coordinator` |
| `notionAggregate` | `notion-aggregate` | Raw Notion Kafka, raw object store, database, existing onboarding configuration | `notion-aggregate` |
| `documentProjection` | `document-projection` | Existing normalized transport, database, configuration and reviewed state | `document-projection` |
| `documentRoutes` | `document-routes` | Database, configuration and reviewed state only | `document-projection` |

For the two managed Notion owners, reuse the existing server configuration ConfigMap:

- Set `roles.notionAggregate.runtime.sourceOnboardingConfigMapName` and
  `roles.documentRoutes.runtime.sourceOnboardingConfigMapName` to `sourceOnboarding.configMapName`.
  Use the same `sourceOnboardingConfigMapKey` as `sourceOnboarding.configMapKey`.
- Set `roles.documentRoutes.runtime.stateClaimName` to the existing `sourceOnboarding.stateClaimName`.
  Configuration and state mount read-only. The aggregate needs only the configuration mount.
- Keep configured artifact paths under `/var/lib/fyralis/source-onboarding`, matching the shared
  state mount. Configuration supplies the tenant; these profiles do not introduce a second tenant
  value. The aggregate runtime rejects an explicit environment tenant that disagrees with it.
- Populate the rendered `notion-aggregate-database` Secret reference with the existing
  `notion-aggregate` database credential. Routes reuse the rendered `document-projection-database`
  Secret reference and `database-url` key. Rendering checks references, not Secret contents or
  actual database grants.
- Provide the existing raw Kafka/S3 settings and credential references for the aggregate. Set its
  `databaseNetwork`, `rawTransportNetwork` and `rawCustodyNetwork` selectors to the actual private
  targets serving those endpoints. Routes require only `databaseNetwork`. Active policies allow
  DNS and those dependency selectors; inactive policies deny all egress.

Both managed profiles force source intake, route release and Think off even when global gates are
on. Routes use the Pod UID as their internal lease owner and receive no Kafka, S3, OAuth or model
credential. Each workload retains its own ServiceAccount, probes, resource limits and optional
scaling policy. Enable only the reviewed owners with a digest-pinned image and a matching migrated
policy bundle; changing this chart does not activate a source.

The pinned Helm render/schema and deployment-validator gates establish packaging contracts only.
They do not qualify a target cluster, provider operation, storage/network reachability, cloud IAM,
backup/restore, full Notion data-source coverage or public webhook delivery. No such deployment or
provider call is performed by these checks.

## Google Workspace read-only key mounts

Onboarding and polling share the existing DWD Secret/key referenced by the server configuration.
Add that same reference to `sourceOnboarding.credentialSecrets` and
`roles.pollBackfill.runtime.credentialSecrets`, with `writable: false`. For example:

```yaml
name: google-workspace-dwd
key: service-account.json
mountPath: /var/run/secrets/fyralis/sources/google/service-account.json
writable: false
```

The file path must equal the configured Google `secret_mount_root` plus `secret_key`.
The Secret is precreated in the release namespace; values contain references, not its JSON key.
All credential files mount read-only. `writable` controls Kubernetes Secret PATCH authority and
is a strict boolean; omission preserves existing mutable token behavior. A mount-only DWD key
adds no PATCH permission. When every credential is mount-only, the existing Role has `rules: []`.
Rotating OAuth token and app profiles retain their named PATCH permissions.

Set `roles.pollBackfill.runtime.stateReadOnly: true` for the Google-only polling profile.
Its default remains false, while the existing Notion/Miro app conditions still force read-only
state. Onboarding retains its writable review state. Raw normalization, document projection and
document routes use the shared read-only configuration and reviewed state without the DWD key.
Set `roles.documentProjection.runtime.normalizedKafkaClusterId` from the trusted broker/provisioning
metadata. Enabled document workers reject an empty identity. This stable deployment value becomes
`FYRALIS_KAFKA_CLUSTER_ID` for durable delivery receipts; it is never taken from a source envelope
or a per-Pod identity. The inactive default stays empty and emits no extra environment field.
Enable the existing `documentProjection` owner separately from `evidenceCoordinator`; it consumes
the existing normalized transport using the `document-projection` database credential.
These packaging contracts do not establish a real Workspace administrator grant or live DWD access.

## Optional guided Notion webhook setup

`notionWebhookSetup.enabled` defaults to `false`. Enabling it requires active
`sourceOnboarding` and `roles.webhookApi`, source intake on, and Think/route release off. Both
workloads must reference the same existing configuration ConfigMap/key and state PVC. Example
additional Helm values:

```yaml
notionWebhookSetup:
  enabled: true
  signingSecretName: notion-webhook-signing
  signingSecretKey: verification_token
  apiServerCidr: 10.96.0.1/32 # Replace with this cluster's Kubernetes API service host.
  apiServerPort: 443
```

Precreate this dedicated Secret in the release namespace with the `verification_token` key present
and initially empty. Never put an OAuth token or provider client secret there. The existing
server-owned shared configuration must include this optional fragment under `slack_notion`:

```json
{
  "notion_webhook": {
    "state_directory": "/var/lib/fyralis/source-onboarding/notion-webhook-state",
    "secret_target": {
      "namespace": "YOUR_RELEASE_NAMESPACE",
      "secret_name": "notion-webhook-signing",
      "secret_key": "verification_token"
    },
    "secret_mount_root": "/var/run/secrets/fyralis/notion-webhook-signing"
  }
}
```

The target namespace must also match the existing Notion OAuth target namespace. This is the
existing configuration's optional custody capability, with no additional tenant, provider IDs or
manual signing-token field. The Secret name/key must match the Helm values and remain distinct
from all OAuth, application, database and other credential Secrets. Keep it out of generic
`credentialSecrets`; the optional bundle adds its whole-directory read-only projection to both
workloads so later Secret updates can reach the mounted resolver. It uses no `subPath` Secret mount.

The receiver keeps its whole reviewed-source state read-only. Only the private
`notion-webhook-state` subdirectory is writable. An exact same-image nonroot initializer creates
that directory with mode `0700`; it receives no API or signing credential mount. Receiver Pod and
ServiceAccount automatic token mounting remain disabled. Only the main receiver receives the
explicit short-lived API token/CA projection. Its Role permits PATCH of exactly the one named
signing Secret, without GET/list/create/delete. The existing operator Role adds that same name.
Both workloads add only one host-sized `/32` or `/128` TCP443 Kubernetes API egress rule. Validate
the actual service route and network-policy/DNAT behavior in the target cluster; rendering does
not establish reachability or authorization.

The authenticated Sources operator starts setup and copies the generated nonce URL into the
connection's [Webhooks settings](https://app.notion.com/developers/connections). The unsigned
verification request stores its token through the fixed Secret target. After the mount matches,
only the authenticated operator can reveal the candidate token, paste it into Notion's Verify
subscription form and explicitly confirm that Notion accepted it. A signed selected-resource
probe then supplies candidate integration/subscription identities for separate operator review.
Neither identity is inferred from the OAuth client ID. Failed/expired/ambiguous setup requires a
fresh explicit attempt. See Notion's [setup and signature contract](https://developers.notion.com/reference/webhooks)
and [supported events and delivery behavior](https://developers.notion.com/reference/webhooks-events-delivery).

Notion keeps using the nonce URL after review. Supported signals enter audit object custody only;
they never enter the raw Notion Kafka topic or canonical document publication. Polling remains the
content/reconciliation owner. Selected page and data-source signals are supported; row-page hints
without a trusted current-parent witness remain rejected. Localhost/private callback origins show
setup unavailable while polling continues. This chart creates no public ingress or subscription,
and these render contracts do not qualify public delivery, provider verification or cloud operation.

## GitHub code role

`roles.codeIndex` now runs the native guided GitHub policy through the packaged CLI. Its active
runtime requires exact source ConfigMap/App-key references, public database CA, distinct raw/code
buckets and approved egress targets. It uses the image's verified offline Jina bundle and actual
code/ingestion dependencies, with running-process HTTP probes and a bounded writable workspace.
The role always keeps Think/route release off and rejects overlapping autoscaling. See
`deploy/examples/github-code` for the closed profile, credential rotation and deployment prerequisites.

Deployment CLI validation requires the signed manifest bundle and verified image digest before
rendering. See `deploy/release/README.md`; offline template tests are packaging proof only.
