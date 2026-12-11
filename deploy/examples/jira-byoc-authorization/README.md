# Jira BYOC authorization service

This is a Jira-specific authorization control plane operated by Fyralis. BYOC workers fetch issues,
comments and attachments directly from Atlassian. The service holds the publisher secret plus
customer refresh grants and identity/site metadata; it can obtain provider access. Do not describe
this as zero credentials or zero customer metadata outside BYOC. Employee sign-in is unrelated and
remains deferred. Think and route release must remain false in the BYOC worker/onboarding profile.

The implementation is locally qualified with synthetic Atlassian responses, real broker HTTP,
encrypted SQLite, native onboarding/projection, PostgreSQL credential lifecycle and managed refresh.
It has not been deployed or consented against a real production Atlassian publisher app. These
examples do not create cloud resources, configure public domains, authorize Jira or activate intake.

## Ownership and deployment

- **Fyralis service only:** publisher Client ID/secret, encryption key and encrypted refresh-grant
  database. Register exactly `SERVICE_ORIGIN/oauth/jira/callback` with Atlassian, configure classic
  read scopes and offline_access, enable sharing as required. No issue-content proxy is implemented.
- **BYOC onboarding and poll only:** one independently generated enrollment credential, broker URL,
  deployment ID and access-only Jira Secret. Raw/Evidence/Think roles need no enrollment credential.
  Never put publisher_app, oauth_client_id or oauth_client_secret_reference in a broker profile;
  config validation rejects them, without a direct-mode fallback. Remove publisher app mounts/RBAC
  from a new broker deployment rather than shipping an unused production publisher secret.
- **Native generation fence:** local approved activation remains mandatory. Connection approval is
  not inherited from a broker lease. Reconnect fences the local predecessor, retires its broker
  generation and requires fresh consent, scope/canary/review in the disabled successor.

Provision a high-entropy enrollment secret (at least32 random bytes), store its raw value only in
that deployment's managed Secret, and put its SHA256 digest in Fyralis's enrollment configuration.
Enrollment fixes tenant, connector and exact HTTPS callback. The service has no public self-
enrollment endpoint and accepts no caller-selected tenant or return URL. Do not reuse deployment
IDs for other tenants/connectors/callbacks. A changed binding is rejected even after service restart.
Credential rotation replaces the configured digest and BYOC Secret together; an in-flight login
using the old key must restart. One provider account belongs to one deployment in this pilot.
A conflicting account consent is rejected and fences the previous broker grant because provider
account grants may have changed. Resolve it by explicit consent in the correct deployment, never
by copying or independently rotating a refresh token into another tenant.

Use `service.example.json` as publisher-operated configuration. All configuration/key files must
be private0600, bounded and not symlinks. Mount publisher/encryption keys from the service's own
managed secret store. The encryption key is a Fernet key generated with `Fernet.generate_key()`;
store it separately from the database and keep a protected recoverable copy. Losing it loses access
to encrypted grants. Place the database in a private0700 directory on a persistent volume.

Run with the packaged interpreter/module:

```sh
python -m fyralis.app.jira_byoc_service --config /run/fyralis/jira-authorization.json \
  --listen 0.0.0.0 --port 8793 \
  --tls-certificate /run/tls/tls.crt --tls-key /run/tls/tls.key
```

A nonloopback listener requires TLS in the executable. HTTPS certificate verification is never
disabled by the BYOC client. Literal-loopback HTTP is accepted only for local qualification.
The callback origin is always HTTPS. `GET /healthz` is process availability; `GET /readyz` verifies
that the encrypted state is readable without touching provider APIs or writing state. Treat503
readiness as unhealthy. The HTTP handler logs no authorization codes, request bodies or bearer
headers. Ingress/proxies must also redact query strings and Authorization headers, disable response
caching and apply appropriate request/rate limits. Public service domain/TLS, monitoring, deployment
supervision and target-cloud operational/security qualification are outstanding launch gates.

For a bounded pilot use a single active service instance and one local persistent SQLite volume;
transactions serialize competing operations, including between processes sharing that local file.
Do not place SQLite on arbitrary multi-writer network storage or infer HA/load qualification.
No external provider retry loop or background content acquisition lives in this service.

## BYOC wiring and user experience

Apply `byoc-onboarding.example.json` with real deployment-owned identifiers and existing approved
Secret/mount/state paths. Provision FYRALIS_JIRA_BROKER_CREDENTIAL to onboarding and poll through
managed Secret env references. Both need controlled HTTPS egress to this service; source workers
still need their existing Atlassian API egress. No inbound server-to-server BYOC callback is needed:
the administrator's browser follows the registered HTTPS return URL and the BYOC backend redeems
its single-use handoff through an authenticated backchannel.

The partner sees **Continue with Atlassian**, not publisher credential fields. Provider code/state
ends at Fyralis; only a short-lived opaque handoff and local state return through the browser.
The handoff is bound to deployment, generation and a locally derived verifier. The backend receives
jira-broker-access-v1 containing access token/expiry, grant reference/revision and site metadata;
refresh and publisher credentials are forbidden by that strict DTO. Existing site/admin/project
verification and bounded canary/approval/activation are retained. Current direct-publisher profiles
are preserved for existing QA only, never automatically migrated or chosen after broker failure.

## Refresh, outages and recovery

The broker alone rotates a provider refresh grant. A request carries its known revision; if a newer
usable revision already exists (e.g. after lost response or failed BYOC projection), return it rather
than rotate again. Concurrent requests see a retryable pending response. A retryable service/network
outage releases the native refresh lease without marking the credential reconnect-required; existing
supervisor transport recovery retries. Expired tokens are not used as a fallback.

Before a provider exchange/rotation the service commits a pending phase. If it crashes, loses the
response or fails durable publication afterward, it cannot safely repeat that refresh. After the
bounded in-flight interval it requires explicit reauthorization; it never guesses that the previous
refresh token is usable. Native reconnect creates a reviewed successor, not automatic activation.
If handoff redemption succeeds but its response/local staging is lost, start fresh authorization;
redeeming that handoff twice is intentionally rejected. Source/grant authority failures remain fenced.

Retirement stops new broker leases. Already-issued provider bearer tokens may remain valid until
provider expiry/revocation; local generation checks stop native predecessor intake. Provider-side
revocation is a separate administrator action in Atlassian; this service does not pretend to offer
an undocumented revocation API or instant invalidation of copied bearer tokens.

Stop the service before making/restoring a filesystem backup of SQLite. Retain the corresponding
managed encryption key separately. A restored backup may contain obsolete rotating tokens: run the offline
`--fence-restored-state` maintenance command once before starting normally. It fences grants and
exits without serving; do not retain that flag in supervised startup arguments. It invalidates all
restored grants/flows and advances active grant heads, requiring reviewed native successor authorization. Never blindly resume an old
refresh token after restore. Local tests prove this fence. A correct-key cold restart of current
state preserves grants and revision ownership. Wrong/missing keys fail readiness without replacement.

December 3 provider-free qualification exercises the real offline maintenance CLI with network
connections/listeners blocked, then native HTTP successor authorization/refresh and reopened-store
retry without another refresh. Old generations stay rejected. This uses a fake provider and does
not qualify real Atlassian consent/revocation or coordinated source-database recovery; see the
[proof and limits](../../../docs/reports/jira-restored-successor-20261203.md).

Encryption-key rotation is operator maintenance: stop the writer, take a protected encrypted backup,
decrypt the single stored state with the old key, encrypt it with a new Fernet key inside one SQLite
transaction, update the managed key, then prove readiness before traffic. Do not overwrite ciphertext
or drop the old recoverable key until that check passes. Automated KMS rotation, managed cloud HA,
cloud backup/restore operation and production incident procedures are not proved by local tests.

## Qualification and cleanup

Local proof uses synthetic provider credentials, a real local HTTP server and separate disposable
PostgreSQL test databases. It does not reuse any human bootstrap/config token or real Jira grant.
No existing Kubernetes source configuration or provider installation was changed. Reuse shared Jira
OAuth/custody/successor/manager/transport tests; no other-source ingestion campaign or model call.

Before partner use: deploy this control plane under Fyralis control with managed key storage,
public trusted TLS, supervision/monitoring/backup procedures; configure the distributable publisher;
enroll the exact BYOC deployment; perform real administrator consent and a bounded native run through
pre-Think in the target cloud. Document partner acceptance of centrally held grants and any provider
review/organization restrictions. Marketplace approval and sharing are different provider gates.

Owner: source integration. Preserve historical direct QA profiles/receipts until each is explicitly
migrated by reauthorization. Do not put a broker bundle into an old direct profile or retire legacy
readers while those profiles remain active. No main application migration, queue, canonical, employee
access or Think contract changed. Local proof artifacts are disposable only after retaining receipts;
production grants/backups require an explicit operator retention/deletion procedure.


## Local managed QA (2026-11-20)

The fresh Jira lab now uses the managed service in its own namespace and a separate resource-level
publisher QA app. See [the local runbook](../../local/jira-onboarding/README.md). For private/local
service PKI, `jira.byoc_broker.ca_certificate_path` may name an absolute mounted public CA file.
Trust applies only to this HTTP client; hostname/certificate verification remains enabled. Omit the
field for the normal system trust store. Only onboarding/poll need enrollment and trust mounts, but
every worker parsing a shared onboarding profile must run a model supporting its broker fields.
Real local consent is distinct from publisher distribution and production cloud readiness.
