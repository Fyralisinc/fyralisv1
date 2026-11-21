# Stable managed ingress preparation and local proof — 2026-11-14

The local Service-based ingress core is implemented and passes restart/recovery proof. Stable
public ingress is **not activated**: the administrator has no registered domain and nothing managed
in Cloudflare; no account/zone access or tunnel credentials are available here. The current working
temporary endpoint is preserved. No domain, account, paid plan or dummy token was created.

| Requirement | Affected paths | Executed proof / current state |
| --- | --- | --- |
| Replace the bare onboarding pod | `onboarding.yaml` → Deployment `github-onboarding` → existing PVC/Secrets/config | Managed Deployment ready; old bare pod deleted; source authority and persisted artifacts preserved |
| Keep origin URLs independent of pod identity | ClusterIP onboarding Service and existing webhook Service → actual backends | Stable Service URLs work before/after both backend pods are deleted; replacements ready in 12.899 / 19.355 seconds |
| Route webhook and onboarding correctly | Generated remote-tunnel JSON → pinned official cloudflared client | Actual client validates config offline and selects expected rules for exact webhook, query string, Sources, webhook-like subpath and unrelated hostname; last host gets 404 |
| Preserve origin TLS/auth boundaries | HTTPS Service → trusted local CA + explicit localhost SNI; HTTP webhook Service → native signature verifier | Health/login 200, protected Sources 401, untrusted CA rejected; good signatures 204 and bad signatures 503 with no rejected GUID published |
| Complete recovery through durable consumers | Local signed archived-body replays → managed custody/normalization/control owner | Both exact new GUIDs reach CONTROL_COMPLETE before/after replacement; canonical items/appends 45/45, backfill unchanged, no new quarantine; predecessor disconnected with 123 captures, successor healthy |
| Preserve file-backed recovery consumers | Backup qualifier exec target → new onboarding Deployment | Four required active-authority/App credential paths are readable through the new native exec boundary; no credential values printed or new backup/restore claim made |
| Retain the working public route | Temporary tunnel → host bridge → current managed Services | Renewed real GitHub-native redelivery receives 204; exact S3/raw/control custody and fresh marker work lineage into canonical Evidence pass; counts remain 45/45 |
| Prepare stable connector ownership | Two-replica named-tunnel Deployment → token-file Secret → remote fixed-hostname config | Server dry-run passes; image is digest-pinned and token/CA mounts are prepared. Deployment is not applied without a real token; live named connection/restart/rotation remain externally blocked |

Chosen hostname pattern: **`connect.<administrator-owned-domain>`**. The local fixture
`connect.fyralis.invalid` is reserved and was used only for offline rule selection; no DNS/Cloudflare
registration or public reachability is claimed for it. The local proof uses real Kubernetes,
PostgreSQL, Kafka and S3-compatible stores with archived live GitHub data, but locally signed events
are not provider-origin events. The separately renewed temporary-route proof is actual GitHub
delivery 3853987028947435520, HTTP 204, raw partition 0 offset 327, control partition 2 offset 5.
That public provider attempt is not a named-tunnel proof.

The connector manifest uses the official cloudflared 2026.11.0 image resolved locally to digest
`sha256:b94b96edf2c9c4360f8879c8580cfaa99077f19c849ec595ca2f711b27d4f344`. Token-file support is
documented in [Cloudflare run parameters](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/configure-tunnels/run-parameters/).
Two replicas and rolling maxUnavailable=0 allow a connected replacement before planned retirement;
the edge/network behavior remains unverified until credentials exist. Readiness uses the connected
`/ready` endpoint; liveness checks `/metrics` so upstream unavailability alone does not force a
restart loop. The read-only non-root connector mounts only its tunnel token and public origin CA,
not GitHub keys, application state or Kubernetes API credentials.

Inventory/lifecycle: added named-connector YAML, exact config renderer, local ingress qualifier and
16 scoped input/correction checks. Modified onboarding Pod → Deployment/Service, backup reader target
and public-provider qualifier origin validation to accept an exact owned HTTPS hostname as well as
the current temporary origin. No canonical writer, source lifecycle/scope, provider permissions,
credentials, OAuth, schemas, migrations or acquisition budget changed. Historical receipts, PVC and
credential stores remain. Removed the bare onboarding pod and active pod-specific forward target;
the temporary bridge now targets the Service. Updated every active reference in the local runbook.

The original failure family was process-owned temporary hostnames disappearing. The corrected core
removes pod addresses from origin routes and provides a named-token connector, not automatic new
hostname/permission churn. Config input rejects the mistaken ephemeral hostname or ambiguous URL;
corrected hostname generation passes the actual cloudflared parser and native Service/pipeline gate.
Readiness alone is not treated as delivery evidence. No unrelated application/frontend suites or
model calls were used. Scoped tests, affected-script Ruff/mypy, server validation and diff checks pass.

Temporary compatibility owner: **source-ingestion integration/root**. The host quick tunnel, TLS
router, Service forward and webhook NodePort remain solely to keep current delivery working.
Removal gate: owned-hostname named connection + provider delivery + connector restart proof pass,
then stop those host processes and convert the webhook Service to ClusterIP in the same cutover.
The named path routes directly to Services and does not consume this bridge. It is not left as a
second permanent production ingress architecture. Operator sessions remain in-memory and require
login after onboarding replacement; bootstrap was not consumed by the proof.

[The handoff](../../deploy/local/github/STABLE_INGRESS.md) contains account/domain steps, exact
permission scopes, generated provider configuration, Secret installation, callback/origin alignment,
token rotation and cleanup gates. [The sanitized receipt](artifacts/github-managed-ingress-20261114.json)
preserves separate local/temporary-public proof and the precise unqualified boundaries.

What is still required:

- **External:** register an owned domain, activate its Cloudflare zone and supply scoped setup access
  or the named tunnel's token through protected local storage. We can derive account/zone/tunnel IDs;
  the administrator need not type them. Cloudflare's
  [API setup guide](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/get-started/create-remote-tunnel-api/)
  specifies tunnel/DNS access and the fixed CNAME routing model.
- **After access exists:** provision/read back remote config/DNS, connect the real token mount,
  align the stable onboarding origin, update the existing App webhook with its JWT, then prove
  public provider delivery across connector restart/rotation. This is not complete or claimed live.
- **Production limits:** single-node kind, one onboarding/webhook replica and local transport/storage
  remain; two connectors on one node do not prove node/zone HA. Named-tunnel failover, revocation,
  settings drift, deployment monitoring, release/identity/backup and partner SLO gates remain open,
  alongside earlier empty-page DLQ/pgvector findings. Grounding is pending; Think stays disabled.

Phase 4 and the overall production Phase 6 exit remain open. This closes the named local Service /
configuration preparation gate, not the externally blocked stable public-ingress qualification.
