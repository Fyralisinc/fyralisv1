# Jira BYOC real refresh and managed restart qualification

2026-11-20. User activated the separate resource-level QA Jira grant and authorized real refresh /
restart checks. Existing Jira connection must remain untouched; Think and route release stay false.
Employee access and public domain/Cloudflare remain deferred.

## Outcome

PASS for the bounded local live-provider qualification. Two controlled **real forced refreshes**
advanced broker revisions1→2→3 and native credential versions1→2→3. Each returned access token
verified against the same real Jira account. A managed authorization-service restart preserved the
current encrypted successor exactly; Atlassian accepted that saved successor for the second rotation.
A managed polling-worker restart retained acquisition checkpoints and resumed live polling.
Final Jira state is healthy, generation1, one selected project, access-only mounted credentials,
no pending projection and no held refresh lease. Think/release remain disabled.

This is real provider refresh and current-state restart evidence, not natural-expiry timing,
revocation/reconnect, stale-backup restore, production cloud operation or publisher approval.

## Inventory and scope

Existing executable path exercised without implementation changes:

- Native Jira bridge/current-generation guard and `JiraOAuthCredentialManagerV1` obtain a durable
  refresh lease; `JiraBrokerOAuthCoordinatorV1` authenticates the enrolled deployment over verified TLS.
- The service alone owns publisher credentials, rotating refresh family, encrypted store and revision
  publication. The new QA app is independent of the previous app/connection.
- Native versioned custody stages the successor and patches the exact Jira Secret; managed polling
  confirms the matching mounted projection and promotes the active version. Only access credentials
  plus bound grant/site metadata enter BYOC.
- Actual Jira `myself` calls validate the returned access token/account. Existing acquisition tables
  provide bounded checkpoint/raw-status observations; no new ingestion campaign or model work.

Added only private qualification scripts/receipts and repository records. No runtime code, image,
configuration, schema, migration, contract, feature flag, token policy, scope or authorization setting
changed. Only service/poll pod-template restart timestamps changed; no other Deployment spec changed.
No existing app, grant, namespace or paused code worker was reset or resumed. No compatibility path
was added/retired. Historical direct readers/images/failed receipts remain preserved under prior
explicit migration cleanup gates.

## Executed proof

| Requirement | Live executable evidence | Bound |
| --- | --- | --- |
| Activation retained | Initial healthy generation1 with one project and active native version1 | Separate QA grant only |
| Real rotation ownership | Native forced refresh, service revision1→2, changed provider refresh-token fingerprint, same-account bearer validation | One deliberate exchange; no simulated token response |
| Managed projection | Read-only observations of both mounts and durable version rows prove version2 promotion by managed path | Initial stale mount observation correctly returned projection pending |
| Real-grant service restart | New ready managed pod; decrypted-state fingerprint/revision/refresh fingerprint identical before/after restart | Current encrypted PVC and same key; not stale restore |
| Native polling restart | New ready managed poll pod; same resource identities, backfill cursor1/complete retained; live cursor2→3 after restart | Bounded existing project; no full-history/no-loss claim |
| Successor usable after restart | Second forced exchange revision2→3 with a distinct refresh successor; returned bearer verifies same account | Proves service persisted usable provider successor |
| Final projection and leases | Both mounts revision3, native version3 active; versions1/2 superseded; no pending projection or refresh lease | Natural expiry not awaited |
| Acquisition continued | Completed raw capture count2 initially,3 before restart,4 afterward; no prepared/custody-pending row in sampled counts | Existing acquisition only; not a new canonical/pre-Think campaign |
| Isolation/off switches | Other three namespace Deployment specs exact; only two authorized restart annotations differ in current namespaces; existing fresh non-Jira lifecycle snapshots unchanged; all9 fresh workers and service ready | No old Jira provider request/refresh made |

### Projection observations

The first post-refresh native read occurred before kubelet projection and returned
`SourceCredentialProjectionPendingError`; it did not fence the grant or cause another rotation.
After the second rotation, the first40s read-only observation window ended with both mounts already
at revision3 but durable version3 still pending. The existing supervisor retry path subsequently
confirmed it; a second bounded observation passed. No manual version promotion, policy change,
reauthorization or third provider refresh was used. Retain those intermediate observations rather
than treating mount readiness as automatic proof of version activation.

The two refreshes are explicit forced refreshes through the deployed native manager; this does not
claim the wall-clock expiry trigger was observed. Existing scoped component/provider-free tests are
reused. No application suite was rerun because no executable behavior changed. Repository text and
scoped whitespace reviewed.

## Receipts and remaining gates

Sanitized executable-result summary: [qualification receipt](artifacts/jira-byoc-real-refresh-restart-20261120.json).

Private evidence root:
`/home/sarthak/fyralis-live-qualification/jira-byoc-refresh-20261120/`.
Contains pre-run namespace specs, native/service before/after receipts, two real refresh validations,
read-only mount/version observations, managed restart receipts, checkpoint comparisons, isolation
checks and final qualification receipt. Only safe booleans/counts/version metadata are summarized
here. Credential/grant bytes and account/issue content are not copied into repository artifacts.

OPEN separately: natural-expiry-triggered refresh observation, real destructive revoke/successor
reconnect through this broker, stale-backup recovery qualification and production service trusted
HTTPS/secret and key management/enrollment/egress/rotation/backup/monitoring/load/ingress controls,
publisher sharing/distribution/provider-policy qualification and target-cloud operation. Prior shared
and synthetic fences remain valid component evidence but do not close those live/production gates.
Employee access and public domain setup remain explicitly deferred, Think/release remain off.
