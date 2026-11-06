# Native Sources hub composition

The `source-onboarding` command composes the authenticated Sources hub with any configured subset
of Jira, Slack, Notion, Telegram and the Gmail slice of Google Workspace DWD. It uses the shared
PostgreSQL lifecycle; Jira/Slack/Notion use exact Kubernetes Secret custody, Google resolves one
exact pre-provisioned service-account key mount, and Telegram retains its official TDLib owner.
Other sources remain visible with their prerequisites but unavailable. This command does not
provision infrastructure, start acquisition workers, write canonical Evidence or run Think.

Prepare the existing database migrations using the normal release migration procedure. Adapt
`docs/examples/source-onboarding-native.json` to one tenant and the exact source generations being
connected. `docs/examples/source-onboarding-jira.json` remains the smallest Jira-only example, and
`docs/examples/source-onboarding-google-gmail.json` shows the enterprise-delegation slice.
Configuration contains identities, paths and exact Secret targets; provider tokens and private
keys do not belong in it.

Supply `FYRALIS_DATABASE_URL` and `FYRALIS_SOURCE_ONBOARDING_BOOTSTRAP_TOKEN` through the deployment's
secret delivery. The bootstrap token authenticates one operator session through a POST form and must
never appear in a command argument, URL or log. A process restart invalidates sessions; provide a
fresh bootstrap token when restarting.

For Jira, Slack and Notion, the process needs an exact pre-created Kubernetes Secret key, PATCH
authority restricted to that Secret name, its read-only projected Secret directory, and the
standard in-cluster service-account token and CA files. The custody client cannot create, list,
read or delete Secrets. Secret mount updates may lag a successful PATCH; preserve the disabled
generation and retry only after the submitted credential is visible through its mount. A delayed
Slack/Notion OAuth token projection requires starting a fresh OAuth attempt because authorization
state and provider codes are one-use.

Google Workspace Gmail uses a pre-created Secret containing the service-account JSON key and a
read-only projected file. The service-account client ID, exact Directory and Gmail read-only
scopes, subject allowlist and subject-to-Fyralis-principal mappings are non-secret deployment
configuration. A Workspace super administrator must grant those exact scopes through domain-wide
delegation before setup. The DWD authority is enabled only for subject-bound token minting; the
Gmail acquisition configuration remains disabled through Directory verification, explicit active
mailbox selection, bounded representative read and operator review. The browser never receives the
key or access token.

Slack and Notion client IDs are non-secret configuration. Resolve their client-secret references
from `FYRALIS_SLACK_CLIENT_SECRET` and `FYRALIS_NOTION_CLIENT_SECRET` (or the exact variable names
selected in the configuration). Their provider redirect URIs remain
`<origin>/oauth/slack/callback` and `<origin>/oauth/notion/callback`.

Telegram requires its protected onboarding-authority file, pinned TDLib native library metadata,
session directory, exact prepared/enabled installation paths and the three environment references
named by the authority file. It launches the packaged `fyralis.connectors.telegram.tdlib_owner_cli`
module lazily; shutdown closes that owner. The bounded canary reads at most one selected chat page
from an exact disabled installation. It does not run the activated acquisition worker.

Writable disabled/active configuration paths and Telegram session state must survive process
replacement. Run one control-plane process for this installation.

```sh
fyralis source-onboarding --config /etc/fyralis/source-onboarding-jira.json \
  --host 127.0.0.1 --port 8790
```

Serve the configured HTTPS origin through a proxy that reaches this literal-loopback listener and
preserves the browser Origin header. Secure, HttpOnly, SameSite=Strict cookies require that HTTPS
entry point. Direct browser access to the plain HTTP listener is not the supported login boundary.
The exact configured origin is required on mutation requests. `/healthz` reports HTTP process
liveness; successful startup/restoration checks the lifecycle database, but it is not an ongoing
provider or acquisition readiness probe.

The Jira route verifies provider account authority, discovers visible projects, saves an explicitly
selected disabled configuration, runs a bounded canary, requires review and writes a separate
enabled artifact. Slack/Notion perform the same lifecycle using verified OAuth workspaces and exact
resource selection. Telegram verifies the current account, discovers dialogs, records the audience
mapping and applies the same disabled-canary-review-activation sequence. Google verifies Directory
through the approved administrator, offers only active allowlisted mailboxes with explicit owner
mappings, and activates only Gmail after its representative first-mailbox canary. Calendar and
Drive are not activated by this route; they require their own calendar/root access mappings and a
defined multi-service activation contract. Hand enabled artifacts to
the existing authorized acquisition composition separately;
the web request does not start ingestion, write Evidence or enable Think. Missing migrations,
inconsistent saved artifacts and provider recovery failures stop startup with a secret-safe error.

Provider-free PostgreSQL tests cover the executable composition and exact restart recovery for all
mounted routes, including Gmail DWD with a strict local token/Directory/Gmail provider. Real
Kubernetes Secret propagation/RBAC, proxy/TLS, persistent-volume replacement, live providers,
installed-wheel TDLib execution and worker uptake require separate deployment qualification. The
Helm chart and source-local onboarding pages are preserved until their existing deployment and
route-equivalence gates pass.
