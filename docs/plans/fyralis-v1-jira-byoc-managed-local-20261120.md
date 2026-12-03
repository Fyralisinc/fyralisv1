# Managed local Jira BYOC authorization

User resumes the authorized Jira BYOC service/onboarding work. No separate QA publisher app exists.
Keep employee access/public domain setup deferred and Think/release off. No existing provider app,
active grant, bootstrap token or paused GitHub code run may be reset/read/resumed.

Requirement/inventory: service CLI/private encrypted state and native broker client exist but are
not managed workloads or wired into current UI. Issuers: publisher service callback and enrolled
native begin/redeem. Consumers: only onboarding/poll need enrollment credential and scoped broker
TLS trust; service alone gets publisher/encryption keys and grant PVC. Existing canonical/raw/
pre-Think paths and accepted source generations stay unchanged. Native config currently has an
empty guided Jira publisher slot, not an authorized Jira connection; prove that before switching.

Add a separate authorization namespace, single managed Recreate workload/PVC, private prepared
service/TLS configuration and exact service port, empty publisher Secret, deployment enrollment
and pinned local CA. Add opt-in broker CA trust confined to that HTTP client, pure deployment
packaging and one-time publisher import with no secret values on argv/output. Extend existing
loopback-forward supervisor for this concrete workload without changing old defaults. Publisher
init waits for missing credentials; do not fabricate an app or call synthetic health live acceptance.
Temporary isolated deployment-only qualification with dummy app values may test TLS/readiness/
restart, makes no OAuth/provider call, and is deleted after retaining receipts.

Build a frozen versioned image from the previous verified source snapshot. Switch only fresh Jira
profile and onboarding/poll image/env/trust mounts once all current source-spec overlays are accounted
for; preserve active Slack artifacts/credentials/generations and both older namespace specs. Remove
only the unused empty Jira publisher mount/RBAC from these new broker consumers, not old evidence or
legacy QA runtime readers. No schema/migration/queue/ingestion or employee-auth contract changes.

Prove scoped TLS/no-downgrade and default direct compatibility; pure packaging, exact trust/credential
scope, deployed private key ownership/readiness, encrypted PVC/current-state restart, unauthenticated
rejection, customer UI no publisher fields, and pre/post existing lifecycle/grant preservation. Reuse
prior provider-free core/native proofs; no new ingestion/model campaign. Record waiting-for-publisher
as externally blocked, with exact creation/callback/private import instructions. Public production
TLS/service identity, provider sharing/consent and target-cloud operation remain separately open.

Lifecycle: source integration owns separate service/proof namespace resources and artifacts. Delete
only temporary proof namespace after evidence; retain managed service awaiting publisher setup.
Legacy direct profiles remain until explicitly migrated; none are silently changed. New CA option
is permanent supported scoped enterprise/local trust, no global SSL environment override. No runtime
feature flag or dual provider refresh owner. Keep historical plans/images/failed receipts immutable.

## Execution correction and current gate

Human chose a separate QA app, supplied private publisher configuration and completed real consent.
Use actual managed service proof instead of the planned temporary synthetic namespace; none was
created. Native access-only mounted custody passed; project selection is underway. Existing apps/
grants preserved and Think/release off.

Global consumer search corrected the image inventory: all nine shared config parsers need v53,
not only onboarding/poll. Seven additional changes are image-only and grant no enrollment/trust
capability. Actual cold starts and preservation checks passed after concurrent startup exceeded the
initial45s wait. Initial preflight/preservation receipt retains its narrower two-reader state; later
live-consent receipt records the final nine-reader rollout. No main migration/ingestion change.
See report jira-byoc-managed-local-20261120 for executed boundaries and open real-refresh/cloud gates.


## Resumed real refresh/restart qualification

User activated the separate QA connection and authorized real refresh/restart checks. Exercise two
controlled native forced refreshes, before and after service/managed poll restart; service alone
rotates provider tokens, normal native lease/custody and managed mount promotion remain unchanged.
Verify same grant generation/account/project scope, encrypted successor persistence, access-only
native credentials, released leases, durable checkpoints and existing namespace preservation.
No implementation/schema/contract/key/policy change is planned; no destructive revoke/restore or
new source ingestion campaign is authorized by this narrow qualification. Keep original failed
projection observations as pending evidence and allow normal kubelet convergence rather than
repeating provider rotation. Real expiry scheduling remains distinct from forced refresh proof.


## Refresh/restart result

Two real rotations and managed service/poll current-state restarts passed. Broker/native versions
1→2→3, real successor preserved/accepted after restart, both mounts confirmed by managed promotion,
leases released, same generation/project scope, backfill retained and live checkpoint advanced.
Intermediate projection-pending observations retained; no third rotation or manual promotion.
Existing deployments/lifecycles preserved, Think/release false. No executable changes or broader
application tests. Report: jira-byoc-real-refresh-restart-20261120. Natural expiry, real broker revoke/
successor and production qualification remain separate gates; original deferrals unchanged.
