# Jira Sources hub composition

The `source-onboarding` command composes the existing authenticated Sources hub, Jira native
onboarding, PostgreSQL lifecycle and Kubernetes Secret custody. Jira is the only mounted adapter;
other sources remain visible with their prerequisites. This command does not provision deployment
infrastructure or start acquisition workers.

Prepare the existing database migrations using the normal release migration procedure. Adapt
`docs/examples/source-onboarding-jira.json` to one tenant and installation generation. Configuration
contains identities, paths and the exact Secret target; provider tokens do not belong in it.

Supply `FYRALIS_DATABASE_URL` and `FYRALIS_SOURCE_ONBOARDING_BOOTSTRAP_TOKEN` through the deployment's
secret delivery. The bootstrap token authenticates one operator session through a POST form and must
never appear in a command argument, URL or log. A process restart invalidates sessions; provide a
fresh bootstrap token when restarting.

The process needs an exact pre-created Kubernetes Secret key, PATCH authority restricted to that
Secret name, its read-only projected Secret directory, and the standard in-cluster service-account
token and CA files. The custody client cannot create, list, read or delete Secrets. Secret mount
updates may lag a successful PATCH; preserve the disabled generation and retry only after the
submitted credential is visible through its mount. Writable disabled/active configuration paths
must survive process replacement. Run one control-plane process for this installation.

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
enabled artifact. Hand that artifact to the existing authorized acquisition composition separately;
the web request does not start ingestion, write Evidence or enable Think. Missing migrations,
inconsistent saved artifacts and provider recovery failures stop startup with a secret-safe error.

Provider-free tests cover the executable composition. Real Kubernetes Secret propagation/RBAC,
proxy/TLS, persistent-volume replacement, live Jira and worker uptake require separate deployment
qualification. The Helm chart and source-local onboarding pages are preserved until their existing
deployment and route-equivalence gates pass.
