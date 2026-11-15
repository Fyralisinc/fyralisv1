# Local Jira/Slack qualification

This composition reuses the GitHub qualification cluster, Kafka/S3 transports and native role
entrypoints. It is local qualification, not a cloud deployment or company-wide access grant.
Think and route release are explicitly disabled in every role. The code-index worker remains
separately stopped after its preserved memory-limit failure.

## Configuration and authorization

Provision protected `onboarding-config`, provider/client Secrets, role-specific database Secrets,
TLS and persistent onboarding state before applying the manifests. Never commit credentials,
OAuth bundles, bootstrap tokens or provider bodies. This machine's protected configuration and
receipts live under `/home/sarthak/fyralis-live-qualification/collaboration-20261115/`.
The repository manifests deliberately do not contain those values or a bootstrap provisioning
script that could overwrite a rotated credential.

Jira uses the existing customer-owned Atlassian OAuth app. Register the exact callback shown in
setup; authorize as a user with `Administer Jira`. Select the discovered site and projects. This
does not bypass the user's issue visibility/security restrictions. See
[Atlassian 3LO setup](https://developer.atlassian.com/cloud/jira/platform/oauth-2-3lo-apps/).
Reconnect through the authenticated UI, preserving the reviewed account/site/project boundary,
then select scope, run a fresh canary, approve and activate the successor. Do not copy predecessor
enabled artifacts or reset lifecycle/checkpoints with SQL.

Slack uses the existing customer-owned app, rotating user authorization and a **distinct Signing
Secret**. In [Slack app settings](https://api.slack.com/apps), apply the generated manifest/scopes,
register exactly `https://localhost:8790/oauth/slack/callback` under OAuth & Permissions, and save
Redirect URLs. Opt in to token rotation under Advanced token security before authorization;
the separate PKCE setting is not that control. Rotation is irreversible; follow
[Slack's rotation guidance](https://docs.slack.dev/authentication/using-token-rotation/).
Copy Basic Information → App Credentials → Signing Secret into the deployment's protected
`slack-signing-secret/credential` Secret. Never substitute the OAuth client secret. The setup
page names the configured Secret reference and explains missing configuration. Authorize from
Connect Slack, verify authority, select conversations, save disabled scope, run canary, approve
and activate. Public channels and member-visible restricted conversations are distinct access
boundaries; this flow is not Enterprise Discovery or employee ACL qualification.

An authorization can wait for Kubernetes Secret projection. Retry verification after the mounted
bytes match the staged credential digest; do not create another grant to resolve projection lag.
All refreshes must use the native version/lease/custody manager and persist the single-use
successor before another exchange. Never rerun old bootstrap scripts over a current Secret.

## Running and checking

Create the `local-qualification` namespace first. `resources.yaml` declares storage/ServiceAccount/
RBAC within it. `workloads.yaml` runs onboarding,
poll/backfill, raw normalization, canonical Evidence, managed pre-Think and internal webhook roles.
Build using
`deploy/local/github/Dockerfile`, load the chosen image into kind, and use the same tag in all
roles. Keep poll at zero replicas until reviewed sources are activated and canonical/authority
workers are ready; then explicitly scale it to one. No exec-launched ingestion worker is needed.

`scripts/run_local_collaboration_port_forward.py` follows the current ready onboarding pod across
Recreate rollouts and exposes local HTTPS on port 8790. Sign in at `/` with the protected local
bootstrap token before opening `/sources`. The token is single-use per onboarding process; choose
one login owner before testing. During a human handoff, automation must not POST it or restart
onboarding until the human completes the flow. GET `/` or `/healthz` is enough for readiness.
This local bootstrap session is not production SSO.
Worker readiness probes query the actual running process; Kafka proxy startup probes use pod
loopback, since that proxy deliberately does not bind the pod IP.

The webhook workload runs `scripts/run_local_collaboration_role.py webhook`, listens internally on
8788 and uses the same native readiness endpoint on 8799. Its ClusterIP Service has no public
ingress. For local signed-request qualification, forward only loopback:

```sh
kubectl -n local-qualification port-forward --address 127.0.0.1 service/collaboration-webhook 8788:8788
```

The local callback is `http://127.0.0.1:8788/webhooks/slack`. The pod mounts only configuration,
read-only onboarding state and the Signing Secret; it uses `poll-runtime` for the source-runtime
database principal and `transport-runtime` for Kafka/S3. It does not mount Slack OAuth credentials
or provider client secrets. This forwarding command does not expose Slack's public Events API URL.

Jira's local history limit is seven days (`FYRALIS_JIRA_BACKFILL_DAYS=7`); Slack retains the approved
oldest timestamp in its protected artifact. Preserve registered time bounds across restart. Do
not widen them to manufacture a positive sample. Empty canary success validates configuration
only; fresh work must separately traverse custody, normalization, canonical persistence, grounding
and current-authorized reads before claiming a live flow.

Slack polls for newly created messages in incremental windows. Edits/deletes to earlier messages
need the signed Events API path; incremental history alone is not edit/delete coverage. Public
Events API delivery is unqualified while the owned domain/ingress remains deferred. Once ingress
is available, configure the app's exact `/webhooks/slack` URL and generated event subscriptions,
verify Slack's challenge/signatures/retries and real edit/delete delivery before claiming closure.
Local signed fixtures are not real Slack webhook delivery. The generated subscriptions also
include app_uninstalled/tokens_revoked for signed ambiguous control custody; they do not directly
retire the current grant. Private/DM earlier-message edit/delete and file lifecycle Events are not
handled by the public-message handler. Do not promise that broader live coverage from polling.

The [latest bounded local closure](../../../docs/reports/jira-slack-admin-ingestion-closure-20261115.md)
and [v10 matrix](../../../docs/reports/artifacts/design-partner-source-readiness-20261115-prethink-v10.json)
record six ready v11 roles, actual Jira2/Slack5 provider scopes and remaining cloud/capability limits.

Preserve original raw/DLQ/quarantine receipts and historical migrations. Recover rejected pages
only with the audited bounded redrive API and an operator reason, never offset resets or silent
raw rewrites. Read-only proof helpers record hashes/marker booleans, not provider content.

## Employee access boundary

These Deployments qualify ingestion-service access, not individual employee permission. The new
`EmployeeEvidenceReaderV1` / `EmployeeProviderAccessVerifierV1` core is not composed into this
deployment or an employee endpoint. Before employee serving, supply verified sessions, exact
provider-account linking and managed employee credentials; route employee reads through that core.
Do not substitute the onboarding administrator token or the service principal's compartments.
Jira additionally needs the protected enabled/approved configuration pair for its source realm;
its lifecycle authority reference is an account ID, not a Cloud ID. The initial core covers Jira
issues/comments and Slack public top-level messages. Private/DM/file/reply and real two-account
removal/revocation qualification remain open. See the
[employee qualification report](../../../docs/reports/jira-slack-employee-access-20261115.md).
