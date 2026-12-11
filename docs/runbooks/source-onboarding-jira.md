# Native Sources onboarding control plane

This runbook covers the production-shaped `fyralis source-onboarding` control plane. The historical
filename is retained so existing operator links do not break. The control plane gives one trusted
company operator a single Sources hub for every native connector implemented in V1:

- Slack, Notion, Jira and GitHub;
- Google Workspace Gmail, Calendar and Drive;
- Fireflies, Grafana and Telegram;
- Discord and Signal;
- HiBob, Ashby, AWS, Figma and Miro.

The catalog always shows all 15 sources. A card that says **Setup unavailable on this server** means
that this deployment did not configure that source's executable onboarding adapter or required
runtime. It does not mean that a generic fallback exists, and it must not be presented as a
successfully connected source.

## What onboarding does

Every configured source follows the same guarded lifecycle while retaining its provider-specific
authorization mechanism:

```text
authenticate operator
  -> authorize/install, enter credential, pair device, or configure delegation
  -> verify the provider tenant and principal
  -> discover and explicitly select scope
  -> write one disabled installation generation
  -> run a bounded native canary
  -> review a content-free result
  -> explicitly activate that exact generation
```

Activation writes an enabled installation artifact. The web request does **not** start an ingestion
worker, write canonical Evidence or run Think. The separately deployed native worker consumes the
enabled artifact. This separation prevents a browser request from becoming a second ingestion path.

The setup modes are intentionally different:

| Mode | Sources | Operator action |
| --- | --- | --- |
| OAuth / app installation | Slack, Notion, GitHub, Discord | Authorize the provider app and return to the exact callback. |
| Machine credential | Jira, Fireflies, Grafana, HiBob, Ashby, AWS, Figma, Miro | Submit the least-privileged provider credential to a pre-created Secret target. |
| Device authorization | Telegram, Signal | Complete TDLib or `signal-cli` account/device authorization and select exact conversations. |
| Enterprise delegation | Google Workspace | Configure domain-wide delegation, then select Gmail subjects, calendars and Drive roots independently. |

## Deployment contract

Use the Helm chart's optional `sourceOnboarding` workload. It is disabled by default and must run as
an isolated, single-replica HTTPS control plane:

```yaml
sourceOnboarding:
  enabled: true
  replicas: 1
  configMapName: fyralis-source-onboarding
  configMapKey: source-onboarding.json
  passwordHashSecretName: fyralis-source-admin-password
  databaseSecretName: fyralis-database
  credentialSecrets:
    - name: fyralis-jira
      key: api-token
      mountPath: /var/run/secrets/fyralis/sources/jira/api-token
    - name: fyralis-fireflies
      key: api-token
      mountPath: /var/run/secrets/fyralis/sources/fireflies/api-token
  environmentSecrets:
    - environmentVariable: FYRALIS_SLACK_CLIENT_SECRET
      name: fyralis-slack-oauth
      key: client-secret
  tlsSecretName: fyralis-source-onboarding-tls
  stateClaimName: fyralis-source-onboarding-state
  runtimeClaimName: fyralis-source-onboarding-runtimes
  ingressNetwork:
    namespace: ingress-system
    podLabel: source-onboarding-proxy
  databaseNetwork:
    namespace: fyralis
    podLabel: postgres
  providerNetwork:
    namespace: egress-system
    podLabel: provider-egress-proxy
```

The main configuration is one key in `configMapName`; the same projected directory may contain
source-owned non-secret authority or pin metadata. Provider credentials and private keys never
belong in the ConfigMap.

The workload receives:

- `FYRALIS_DATABASE_URL` and `FYRALIS_SOURCE_ADMIN_PASSWORD_HASH` from Secrets;
- OAuth client secrets and provider runtime credentials only through `environmentSecrets`;
- exact pre-created credential Secrets, mounted read-only and patchable only by exact Secret name;
- a persistent state volume for installation artifacts, Telegram sessions and Signal state;
- an optional runtime volume containing pinned TDLib and `signal-cli` binaries;
- TLS material from a read-only Secret;
- network access only to DNS, PostgreSQL and the configured provider-egress proxy.

The role can PATCH only the exact Secret names listed in `credentialSecrets`. It cannot create,
list, read or delete Secrets. Submitted credentials are verified against their projected mount
before provider calls begin, because Kubernetes projection may lag a successful PATCH.

Run database migrations through the normal release process before starting the workload. The
controller restores the exact lifecycle generation from PostgreSQL and fails closed on stale or
inconsistent artifacts.

## Source prerequisites

- **Slack / Notion:** provider app client ID, client secret environment reference, exact HTTPS
  redirect URI and expected workspace identity.
- **Jira:** site URL, account identity, API-token Secret target and explicit project selection.
- **GitHub:** GitHub App ID, installation callback/configuration, private-key Secret mount and
  explicit repository scope.
- **Google Workspace:** service-account JSON key mount, domain-wide delegation client ID, exact
  read-only Directory/Gmail/Calendar/Drive scopes, subject allowlist and principal mappings. Gmail,
  Calendar and Drive have separate selection, canary and activation state.
- **Fireflies:** paste only the API key and choose principal or enterprise-team coverage. Fyralis
  fixes the official API endpoint and discovers the credential owner from Fireflies before showing
  the authority for review.
- **Grafana / HiBob / Figma / Miro:** exact base URL where applicable, credential Secret target and
  the source-owned discovery/canary configuration.
- **Ashby:** API credential plus a distinct customer-generated webhook signing token. The Sources
  page gives the exact `/webhooks/ashby` callback and requires separate `jobCreate` and `jobUpdate`
  registrations with signed ping validation; unsigned production delivery is rejected.
- **AWS:** the Sources page generates the customer-specific CloudFormation role template and opens
  the AWS create-stack page. The administrator supplies only its RoleArn, then reviews discovered
  enabled regions and product-supported resource types; Fyralis owns the external ID and workload
  identity, requests no access key, and ingests only tagged or previously tagged resources returned
  by the Resource Groups Tagging API.
- **Telegram:** protected onboarding authority, pinned TDLib library metadata, writable persistent
  session directory and prepared/enabled installation paths.
- **Discord:** bot/app authorization with explicit guild/channel scope and provider identity check.
- **Signal:** pinned `signal-cli` runtime, persistent Signal account state and linked-device or
  account authorization.

Examples under `docs/examples/` show the strict configuration shapes. In particular,
`source-onboarding-google-workspace.json` is the complete Workspace example; the removed Gmail-only
example is not an active contract.

## Operator procedure

1. Open the configured HTTPS Sources origin. Plain HTTP and wildcard binding are rejected unless
   the process has an explicit TLS certificate and key.
2. Enter the operator password through the login POST form. Never place it in a URL or command
   argument. The browser receives an HttpOnly, Secure, SameSite cookie.
3. Open a source card. Read its prerequisites before beginning authorization.
4. Complete the source-owned authorization step and confirm the provider-reported tenant/principal.
5. Select exact resources or subjects. Discovery alone never authorizes ingestion.
6. Run the bounded canary and inspect the content-free counts, scope and authority receipt.
7. Activate only if the authority, selected scope and canary match the intended installation.
8. Confirm the source card shows the active generation and no recovery action.
9. Confirm the native ingestion worker separately loaded that enabled artifact and reports healthy
   initial-sync progress.

The native server admits at most8 simultaneous connections and allows10 seconds total for TLS,
headers and the complete request body. Excess connections close; expired or truncated requests
must be resent completely. A truncated body receives400 before credentials or actions are consumed.
The deadline ends after input admission; source operations retain their existing budgets. These
limits are implemented in the candidate, not a claim that the running deployment has been upgraded.

State-changing requests require both CSRF protection and the exact installation generation.
Replayed or stale actions fail closed. Provider OAuth state and device codes are one-use; restart
those provider exchanges after process replacement.

Set `admin_authentication` to `password` in the runtime JSON for the managed chart. The chart
projects only the salted password hash, never the plaintext password or a bootstrap token.
Use a unique password of at least 16 characters from a password manager. Generate its verifier
locally without placing the password in shell history:

```bash
umask 077
operator_hash_file=$(mktemp)
.venv/bin/python - <<'PY' > "$operator_hash_file"
from getpass import getpass
from pydantic import SecretStr
from fyralis.app.source_admin_password import create_source_admin_password_hash
password = getpass("New operator password: ")
if password != getpass("Confirm operator password: "):
    raise SystemExit("Passwords do not match")
print(create_source_admin_password_hash(SecretStr(password)).get_secret_value())
PY
```

Transfer the file named by `$operator_hash_file` to the deployment's secret store as `password-hash`, configure
`passwordHashSecretName`, then remove the temporary file after successful transfer. Treat the
verifier as a secret too. No credential is printed to the terminal. The example writes a verifier
only; it does not create/update a Kubernetes Secret or change a running connection.

Sessions expire after 30 minutes idle or 8 hours absolute. Operator session → Sign out revokes
all sessions; successful re-login also replaces prior sessions. Process replacement invalidates
cookies and allows re-login with the same managed password, preserving source state. To revoke
a stolen password, replace the hash Secret and restart the single onboarding pod; old cookies
and the old password then fail. Secret env updates require pod replacement to take effect.
Five login attempts per minute are admitted per process, including successful attempts. A
throttled operator can retry after the window; an exposed endpoint can still suffer denial of
service. Restrict production control-plane ingress to the operator network; general public
exposure requires an independently qualified edge admission policy. This is single-operator
authentication, not enterprise SSO/MFA or employee identity.

The default `local_bootstrap` runtime profile remains for existing local qualifications only.
It uses the one-use bootstrap token and now also expires sessions; restart/reissue is required
after expiry/logout. Do not expose this profile as a production control plane. The production
chart rejects the old bootstrap Secret configuration rather than silently retaining both paths.

## Source-specific recovery

- OAuth sources restart a fresh authorization attempt after callback/state expiry.
- A delayed Kubernetes Secret projection preserves the disabled generation; resubmit only after
  the projected credential is visible.
- Workspace re-verifies delegation and selected subjects/calendars/roots on restart.
- Telegram and Signal retain their encrypted/persistent provider session state and revalidate the
  current account before continuing.
- Active sources require the exact enabled artifact for the restored generation. Missing or
  mismatched artifacts stop recovery rather than silently reconnecting.

Disconnect, rotation and revocation create explicit lifecycle transitions; they must not delete
historical receipts or canonical Evidence already acquired under the prior authority.

## Qualification boundaries

Provider-free tests prove lifecycle order, route behavior, secret safety, restart recovery,
bounded canaries and Helm composition. They do not prove a live provider or deployed operation.

Before calling a source live-qualified, separately prove:

- its real provider authorization and callback/device flow;
- exact scope discovery and least-privileged access;
- credential rotation and provider revocation;
- persistent restart/replacement behavior;
- enabled-artifact uptake by the authorized native worker;
- PostgreSQL, Kafka and object-storage recovery in the target deployment.

HiBob and Ashby remain provider-free qualified until a real tenant is available. The Google
Workspace DWD path requires a Workspace domain for live qualification. These limitations do not
make their onboarding cards fake: configured adapters remain executable, but live status must be
reported separately.

`/healthz` reports only HTTP-process liveness. It is not provider readiness, ingestion health or a
production-qualification claim.

## Native authorization broker admission (candidate)

The broker now shares the operator's 8-connection/10-second absolute TLS/header/body admission
owner. Its existing 16384-byte body ceiling and post-admission/provider budgets remain unchanged.
A partial declared body receives 400/incomplete_body and must be resent completely; it cannot issue
a flow or grant. The standalone service constructs TLS before binding, negotiates inside workers
and requires TLS for wildcard listeners. Run make test-ingestion-http-admission with an available
FYRALIS_TEST_ADMIN_DSN for its isolated native proof. This code is not yet promoted to the running
broker/operator images; public-edge and other listener qualification remain separate.

## Shared webhook input admission (candidate)

Managed webhooks use the same 8-connection/10-second absolute input admission as operator/broker.
An incomplete declared body returns 400 with resend instructions before signature/custody/wake
handling. Providers must resend the complete request; successful acknowledgement still follows
source-owned verified custody. Handler budgets, exact/nonce routes and the external TLS boundary
are unchanged. make test-ingestion-http-admission includes native signed correction/replay proof.
This candidate is not deployed or qualified for public-edge load.
