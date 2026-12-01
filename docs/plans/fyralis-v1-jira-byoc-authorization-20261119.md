# Jira BYOC authorization service

Authorized: implement a Fyralis-owned Jira authorization service, prove the executable core locally,
then wire onboarding and refresh. Keep Think/release false, employee/public domain setup deferred.
Never mutate existing real provider apps/grants or consume human bootstrap/config tokens.

Requirement: BYOC must not receive publisher secret or rotating refresh grants. Current producers
JiraOAuthCoordinatorV1.begin/complete/refresh, direct publisher form, protected credential DTO and
publisher Secret feed onboarding bridge, credential manager, poll composition and successor handoff.
Current generic credential decoding assumes jira-oauth-token-pair-v1. Inventory these consumers,
version the broker access-only bundle, preserve legacy QA decoding/wiring and all existing active
profiles. Broker profiles must reject direct publisher settings, remove the publisher UI, authenticate
a pre-enrolled deployment, bind tenant/connector/generation and callback, use single-use OAuth state
and proof-bound handoff. Source selection/canary/approval/activation and pre-Think contracts remain.

Phase1 core gate before persistence/operations: in-memory authenticated enrollment, exact-generation
fencing, provider code exchange, single-use handoff, grant-account ownership, access-only leases,
refresh serialization/ambiguous-result fencing; prove success, correction and cross-deployment/replay
rejections with a synthetic provider. No provider content or paid/model calls.
Phase2 minimum durable service: separate encrypted local control-plane store and HTTP composition,
private config/key custody, persisted pending operations before provider side effects. Unknown exchange/
refresh after crash requires explicit reauthorization, never blind token reuse. Prove cold restart,
rotation, failed publication and repeat requests through actual local HTTP. No application migration.
Phase3 native wiring: opt-in broker enrollment config, versioned access bundle, coordinator adapter,
shared credential projection/manager and poll composition, fresh reauthorization on successor rather
than copying old grant. No publisher/refresh secrets in BYOC; broker-only customer UI. Preserve direct
QA as explicit configured alternative, never fallback from broker errors. Reuse shared native tests.
Phase4 local integrated proof/runbook/records: real loopback service with synthetic Atlassian endpoint,
actual onboarding/callback/credential projection and refresh boundaries, tenant/generation/replay/
expiry/restart controls. No broad ingestion retest. Production deployment/provider consent remain
externally unqualified; stable public TLS service and provider sharing/review are explicit launch gates.

Lifecycle: add only Jira-specific broker core/client/store/HTTP runner and tests/config/runbook.
Modify exact Jira producers/consumers and scoped error handling where required. Supersede publisher-
credential entry and direct token rotation only in broker profiles. Retain historical direct profiles,
migrations, receipts, failed bundles and QA tests; owner source integration, removal gate migration/
reauthorization of every direct deployment (not authorized here). No dual refresh owners per grant,
new background queue, ingestion/canonical schema, employee auth or Think layer. Credentials in this
control plane can obtain provider access and must be disclosed; BYOC means content data plane here.

## Local closeout

Core gate passed before encrypted store/HTTP; native wiring and actual local service proof complete.
See jira-byoc-authorization-local-20261119 report:16 new cases plus68 shared pass, with one existing
FaultProxy/container-host fixture failure retained separately. No current deployment/provider app/
grant switched, no human credential consumed, no production approval inferred. Direct QA profiles
are deliberately preserved with explicit migration cleanup gate. New broker profile uses no local
publisher/refresh token and has no direct fallback. Only standalone private service persistence is
added; no main migration/queue/schema. Remaining cloud release/key/supervision/operational work,
public callback/provider consent and live gates stay open; employee/domain deferred, Think off.
