# First-time OAuth source profiles

`first-time-oauth-source-profiles.json` is a secret-free deployment example for the existing
source-onboarding configuration. It contains no provider client IDs, client secrets, bot tokens or
private keys. Set the deployment tenant, namespace, exact public HTTPS origin and approved history
floor before installation; use separate targets/directories per provider. Source credentials are
then supplied through the authenticated UI, not environment files. Do not apply this example over
an existing live tenant or switch an active legacy profile without reviewed migration/reconnect.

The Slack and Notion app slots can start empty and independent; their `unconfigured` compatibility
settings are internal only and cannot start authorization before an acknowledged real app is saved.
The generated Slack manifest and Miro/GitHub configuration are provider app setup, not grants of
workspace-wide access. Resource selection and existing canary/review/activation remain mandatory.

Jira uses the single distributable **Fyralis publisher app**. Its protected app form is for the trusted
Fyralis deployment/publisher administrator; company administrators authorize that integration, not
create individual 3LO apps. Publisher registration/distribution, exact callback registration and
trusted secret placement must be qualified before production. The direct-callback example is not
a new multi-tenant broker or an approved arbitrary customer-owned hosting model. See Atlassian's
[3LO guidance](https://developer.atlassian.com/cloud/jira/platform/oauth-2-3lo-apps/).

Declare each writable app/key target in `sourceOnboarding.credentialSecrets` with `directoryMount:
true`, `optional: true`, its exact mount directory and `writable: true`. Set the approved single-host
`sourceOnboarding.apiServerNetwork` endpoint (TCP443). Role poll credential declarations for app
bundles use the same directory with `writable: false`; poll can refresh grants but cannot reconfigure
app secrets. The chart projects directories at0440 for updates; do not use subPath for UI-updated
credentials. Never declare app bundles for raw, Evidence or webhook workloads. The distinct raw
Slack signing Secret remains available only to its existing required roles.

Create only absent empty Secret slots before installing a fresh deployment. The local create-only
example is `deploy/local/collaboration-app-bootstrap`; it must never overwrite existing Secrets.
Provider app ownership, API availability and human consent are shown inside each setup page.

Google Workspace key upload uses the existing approved enterprise DWD authority, key target and
subject policy. Provision that nonsecret deployment policy first; uploading a key cannot invent
administrator authority or company coverage. The UI derives service-account identity, validates it
against that policy, and presents the exact provider scopes and API steps. Personal Gmail does not
satisfy this prerequisite. Employee login and public domain/Cloudflare setup remain deferred; Think
and route release stay disabled. This tranche adds no ingestion deployment or qualification claim.
