# Google Workspace native deployment and key lifecycle

Scope: customer-owned service account with administrator-approved domain-wide delegation (DWD),
explicit Gmail mailboxes, subject/calendar copies and Drive roots for the configured impersonated
subject. This does not inventory every employee's private Drive automatically. Employee sign-in
and public ingress remain separate, deferred work.

The available account is personal Gmail only (confirmed 2026-11-16). Real Workspace administrator
qualification remains externally blocked. Local native tests do not establish real DWD access.

## Deployment boundary

Use the frozen, verified integrated Google image and matching forward migration/access-policy
bundle. Set `roles.documentProjection.runtime.normalizedKafkaClusterId` from trusted Kafka
administration/provisioning metadata; it must remain stable across Pod restarts and is not supplied
by source messages. The integrated local v25 contains the frozen Google pipeline and matching 241-migration/access-policy
bundle. v26 overlays the Miro cycle-budget repair and v27 its explicit verified recovery action. Google remains unconfigured locally because
Workspace administrator delegation is unavailable. Preserve the existing Evidence worker. Enable the separate
`documentProjection` owner and `documentRoutes`, alongside polling and raw normalization.

The [Helm key contract](../../deploy/helm/fyralis/README.md#google-workspace-read-only-key-mounts)
requires the shared DWD key only on onboarding and polling, with `writable: false`. Set polling
`stateReadOnly: true`; keep onboarding's review state writable. Raw normalization, document
projection and document routes receive reviewed metadata read-only and no DWD key. Supply credential
references through the deployment secret store; never commit, log or send the JSON private key.

Local qualification declares a separate `collaboration-document-projection` Deployment at zero
replicas while Google configuration is absent. Its database reference is the existing
`document-projection` role, its normalized consumer group is separate, and it mounts neither source
keys nor S3 credentials nor a Kubernetes API token. Zero replicas is an unconfigured state, not a
READY or connected-provider qualification. Enable it only after the integrated Google candidate,
matching database policy and real reviewed Workspace configuration are available.

## Administrator authorization

Create the company-owned service account and grant only the listed read-only scopes through
[Google's DWD instructions](https://developers.google.com/identity/protocols/oauth2/service-account#delegatingauthority).
Then use each service's onboarding page to verify authority, discover resources, explicitly select
scope, run the bounded canary, approve and activate. Services share the key but have independent
installation generations and approvals. A service reconnect retires only its local grant and starts
an explicitly reviewed successor; it preserves the key and other services.

[Restricted-scope verification requirements](https://developers.google.com/identity/protocols/oauth2/production-readiness/restricted-scope-verification)
depend on the actual distribution model; Google lists internal use and domain-wide installation
among exceptions. Do not assume that a customer-owned internal deployment needs the same approval
as a publicly distributed Fyralis OAuth application.

## Rotate the shared key

1. An authorized company operator creates the replacement key for the same service account using
   [Google's key-management procedure](https://docs.cloud.google.com/iam/docs/best-practices-for-managing-service-account-keys).
2. Project it into the existing deployment Secret/key through the approved secret store. Retain
   the reviewed account/client identity and read-only scope ceiling.
3. Restart onboarding and polling so they load the replacement. The current issuer caches its key,
   and the chart mounts individual credential keys using `subPath`; changing the Secret alone is
   insufficient. Kubernetes documents this [projection limitation](https://kubernetes.io/docs/concepts/configuration/secret/#using-secrets-as-files-from-a-pod).
4. Verify fresh token issuance/provider authority and ordinary resumed capture, then disable/delete
   the old key in Google. Retain rotation metadata and receipts, never either private key value.

For Helm deployments, role labels derive the restart targets:

```sh
kubectl -n <namespace> rollout restart deployment -l 'fyralis.io/role in (source-onboarding,poll-backfill)'
```

A changed service-account/client identity or scope ceiling requires reviewed reauthorization and
fresh scope/canary/approval for each affected service. Preserve checkpoints and historical custody;
do not reset offsets or backfill progress to repair credentials. Real key rotation/revocation has
not been qualified without a Workspace account.

## Revoke and recover

Pause/disconnect in Fyralis to fence that source locally. For company-wide provider revocation,
remove the service-account client authorization in
[Google Admin DWD](https://admin.google.com/ac/owl/domainwidedelegation) and manage its keys in
[Google Cloud service accounts](https://console.cloud.google.com/iam-admin/serviceaccounts).
This shared provider action affects every consumer of that delegation. Credential/authority
failures remain fenced; restore the authorized provider configuration and use the reviewed
successor flow rather than retrying with a guessed identity or widening scopes. Each source must
resume through fresh current custody, canonical publication and durable pre-Think admission.
