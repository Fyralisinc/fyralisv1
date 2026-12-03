# Jira BYOC managed authorization: local deployment and real consent

2026-11-20. Requirement: a partner BYOC deployment must authorize Jira without receiving the
Fyralis publisher secret or rotating refresh grant. Existing Jira connections must remain intact;
Think/release stay disabled. Employee access and public domain/Cloudflare remain deferred.

## Result and boundaries

Managed authorization service runs in `fyralis-jira-authorization`, separate from the fresh BYOC
namespace. Human created a separate resource-level Fyralis QA app, registered the service callback
`https://127.0.0.1:8793/oauth/jira/callback`, saved private publisher credentials and completed real
Atlassian consent. Native Jira reached `authorization_ready`, then human reported project selection.
This is real consent and mounted access-only custody proof, not yet activation, real rotating-refresh,
full source ingestion or production distribution/cloud qualification.

The existing `local-qualification`, `fyralis-github` and isolated `fyralis-slack-onboarding`
Deployment specs are unchanged. Existing fresh Slack generation/scope/lifecycle snapshots are
unchanged. Fresh Jira had no previous lifecycle/grant and its publisher slot remains empty.

## Affected paths and lifecycle

Added managed packaging and secret-safe one-time publisher import in
`scripts/prepare_local_jira_authorization.py`: one Recreate workload, RWO PVC, memory-only prepared
configuration, private files, non-root main process, HTTPS readiness/liveness and no service-account
mount. Publisher/encryption/TLS keys exist only in the separate authorization namespace. Native
onboarding/poll receive an enrollment Secret and public scoped CA. Both customer service accounts
are denied reads of the authorization namespace's publisher Secret by actual Kubernetes RBAC checks.

Changed broker config/client to accept an optional absolute CA path confined to that client; system
TLS verification, hostname checks, redirect rejection and no-proxy behavior remain. Extended existing
loopback-forward supervisor with explicit pod selector/target port while preserving its defaults.

Fresh Jira config now selects broker mode; its unused publisher mount and onboarding publisher-patch
permission were removed. Other sources' authority/scope were preserved. No schema/migration, queue,
canonical, employee identity or Think contract changed. Direct QA readers and other deployments remain
supported until explicitly migrated; no grant has simultaneous direct and broker refresh owners.
The empty old fresh publisher Secret remains as historical provisioning state; no credential was
placed there. Public/cloud operation remains a separate open gate.

Initial inventory limited image rollout to onboarding/poll. Final global-consumer search found that
Evidence/raw/webhook/document projection/document routes/Notion aggregate/pre-Think also parse the
same shared profile. Older readers would reject the new setting after restart. Corrected the plan:
all nine shared profile readers use v53, while only onboarding/poll receive enrollment/CA. Seven
additional Deployment changes are image-only, proved against their original specs. Their first45s
rollout wait expired during simultaneous local startup; all nine subsequently became ready without
another change. Retain this distinction from a runtime failure or provider recovery claim.

## Executed proof

| Requirement | Executed evidence | Limit |
| --- | --- | --- |
| Scoped verified TLS | Actual TLS client accepts configured CA; rejects system-untrusted certificate and wrong hostname; relative path rejected | Local certificates, not public trust |
| Private publisher import | Exact private JSON validation; import through stdin, no values in argv/output; rejects nonempty slot | Rotation intentionally requires reviewed operator procedure |
| Managed service | Actual non-root UID1000;0600 key/config/database;0700 state; encrypted SQLite; HTTPS readiness | Single writer local Kubernetes |
| Cold service restart | Real pending authorization flow retained exactly across managed rollout | No real grant existed at restart; live grant restart/rotation still open |
| Native UI/service | Actual mounted Jira profile GET200 without publisher form; native authenticated begin303; missing enrollment401; exact provider callback/scopes | Preflight generated URL only, no provider exchange |
| Real consent/custody | Human consent; native mounted `jira-broker-access-v1`, generation1, exact tenant/connector, no refresh/publisher fields | Site/project review and activation separate |
| Shared profile restart | All nine actual managed readers cold-started on new config and became ready | No ingestion campaign repeated |
| Isolation/off switches | Other three namespace specs unchanged; existing fresh lifecycle snapshots unchanged; Think/release false; publisher RBAC reads denied | Provider-side old grant not exercised |

15 scoped checks pass (broker HTTP/custody/recovery, new TLS case, service packaging/import and
existing local-forward compatibility). Mypy four changed modules/scripts and Ruff pass. The first
TLS test used a strict Python Path field with a string; corrected the fixture to a Path and retained
failed and corrected XML. Prior core/native/provider-free proof is reused, not rerun as an unrelated
ingestion campaign.

Frozen image `fyralis-collaboration-qualification:v53` derives from verified v52;16 overlaid files,
1,284 exact image file hashes, cold imports and installed cryptography50.0.1 checked, then loaded into
kind. The subsequent host import-script return annotation correction changes no deployed service
behavior; image snapshot remains the exact immutable build record.

Private receipts/scripts/logs live under
`/home/sarthak/fyralis-live-qualification/jira-byoc-managed-20261120/` (not committed): original
namespace snapshots, source/image parity, failed/corrected/final XML, native preflight, managed
before/after restart, live access custody and preservation receipts. Credential/key files are private;
no credential values or callback codes are copied into repository artifacts.

## Remaining gates

Human project selection, bounded sample review and activation are underway. After activation,
qualify real access refresh via the single service owner and a real-grant cold restart, preserving
native version projection and successor fencing; prior synthetic tests do not replace these checks.
No automatic claim of pre-Think delivery follows from consent. Existing shared ingestion proof is
reused unless a changed boundary or observed failure requires a targeted check.

Before design-partner production: deploy the service under Fyralis control with stable trusted HTTPS,
managed keys/enrollment/egress, backup/restore/rotation/monitoring/load and ingress redaction/rate
controls; qualify publisher sharing/distribution/provider policy and target-cloud operation. Local
QA app consent is not provider production approval. Employee access/domain setup remain deferred;
Think and route release remain disabled.


## Same-day correction — repeated canary POST

Human reached canary review with10 issues, but a repeated POST rendered both success and a generic
work-validation failure. Violated requirement: a completed step must show its durable result and
must not repeat reads or silently approve/activate. Affected producer is Jira HTTP `/canary`, shared
bridge rejects non-scope-selected states, durable lifecycle records pass, and page/hub render that
pass; protected sample custody and activation artifacts are unchanged. No other source action or
credential issuance/refresh path changes.

Actual mounted old handler reproduced400/error banner with canary_passed, one sealed ten-issue
sample and no new attempt. New handler redirects303 for that exact validated passed repeat, after
origin/content-type/form/CSRF/generation checks. Seven scoped Jira HTTP tests prove replay without
provider reads, invalid CSRF/stale generation rejection, and existing malformed sample→corrected
provider input→successful native retry/review/activation. Genuine canary failure stays disabled.
Mypy/Ruff/scoped whitespace pass. No new migrations/contracts/flags/compatibility paths.

v54 contains only the Jira HTTP overlay over verified v53,1,284 hash parity and cold imports. Only
fresh onboarding rolls; all other worker images, connections, authorization/scope and sample remain.
Build automation initially substituted the new snapshot name into its base input and then attempted
a missing-image rollout; promptly reverted to verified v53, corrected/built/verified/loaded v54 and
then rolled it. This briefly interrupted test UI, not durable grant/sample state. A first diagnostic
probe also assumed the unwrapped app; corrected to binding.current_lifecycle and retained failure.
Before/after native replay receipts and failed/corrected scripts remain in the private proof root.
Human approval/activation and real refresh/restart gates remain open; no extra ingestion campaign.


## Later live refresh/restart closeout

Human activation, two real forced rotations and managed real-grant/service/poll restart gates now
pass locally; prior pending entries above preserve their historical state. Native versions/revisions
1→2→3 and unchanged scope/checkpoint recovery proved. See
[jira-byoc-real-refresh-restart-20261120](jira-byoc-real-refresh-restart-20261120.md) for exact live
bounds, intermediate projection observations and remaining production/natural-expiry/revoke gates.
