# Jira BYOC authorization service — local core and native wiring

Implemented and locally qualified: a separate Fyralis-operated Jira authorization executable,
authenticated deployment enrollment, encrypted grant custody, single-use proof-bound handoff,
access-only BYOC credential DTO, native onboarding and managed refresh composition. Publisher and
provider refresh credentials remain service-side. Existing live deployment specs/profiles/grants
were not changed. Think/release remain false; employee access and public domain setup deferred.
This is not a claim of a deployed production service or live Atlassian approval/consent.

## Requirement → affected paths → implementation

**No publisher/refresh credentials in BYOC.** `jira_byoc_broker`, `store`, `http`, `provider`, `service`
form the authorization boundary. The official-provider adapter reuses native Jira code exchange,
refresh and response validation, asking only for eligible-site and account identity metadata.
No issue/search/comment/attachment proxy exists. The standalone service reads publisher/encryption
keys from separate private files and persists encrypted state on its own local SQLite volume,
not in the customer ingestion database. Fernet provides authenticated encryption; no custom crypto.
One configured high-entropy deployment credential is authenticated against its publisher-provisioned
SHA256 digest. Tenant, connector and exact HTTPS callback are fixed in enrollment and pinned in
state, not supplied by untrusted callers. Reassigning an enrolled ID to another binding fails.

**OAuth and handoff authority.** Begin requires authenticated enrollment. Provider state and local
return state, challenge and generation are persisted before exchange. The callback consumes provider
state, and returns only an opaque handoff/local state to the registered BYOC URL. An authenticated
backend proves its locally derived verifier before one-use redemption. Native local OAuth state
still must be consumed. Cross-deployment/verifier/replay/expired/stale cases are rejected before
credential release. A single provider account has one deployment owner for this pilot. Conflicting
account consent is denied and fences the earlier grant because its provider grant may have changed;
new credentials are never silently given to the other deployment or substituted into the old one.

**One refresh owner, durable uncertainty.** The service commits pending state before exchange or
rotation, without holding a database transaction across the network. Concurrent refresh sees pending;
a request with an older known revision receives the saved usable successor instead of rotating again.
Correct-key cold restart preserves that ownership. Unknown provider results or failed durable commit
remain pending; after the bounded in-flight interval explicit fresh authorization is required, never
reuse of a possibly consumed refresh token. Single-use handoff response loss also requires fresh
authorization. This favors explicit recovery over pretending an ambiguous external effect is safe.

**Native consumers.** `jira_byoc_client/types` bind the deployment/tenant/connector/generation and
strictly decode `jira-broker-access-v1` (access token, expiry, grant/revision and site metadata), with
no refresh field. Both onboarding and poll composition choose the broker adapter in `byoc_broker`
profiles, and reject direct publisher configuration in that mode. Shared access/expiry helpers
recognize the new DTO while preserving legacy token-pair readers. The direct coordinator rejects
a broker credential instead of attempting a local refresh. No silent fallback after broker errors.
The native shared versioned Secret custody and source credential manager are reused. Explicit new
transient service exceptions release the refresh lease without marking the grant reconnect-required;
the existing supervisor classifies that exact exception as retryable. Authority/credential rejection
still fences. BYOC Secret publication failure retains the existing native explicit-reconnect policy;
this change does not claim automatic recovery from every local custody error.

**Reviewed onboarding and successor.** Broker mode removes publisher credential UI, keeps Continue
with Atlassian and explains central refresh authority/direct BYOC data acquisition. Administrator/
site/project verification, canary, approval and activation are unchanged. Successor reconnect fences
local predecessor, retires broker generation and starts a disabled successor requiring fresh consent;
it does not copy an old access bundle or re-enable a reviewed scope automatically. Already-issued
provider bearer tokens are not claimed instantly revoked by broker retirement.

## Executed proof and evidence limits

Phase1 named core gate passed before persistence/HTTP/native layers:3 cases, synthetic provider,
success plus correction, account/deployment/replay/expiry/generation and refresh revision ownership.
Phase2 added real loopback HTTP/encrypted store and cold state/rotation/publication-failure probes.
Phase3 actual native composition exercised real disposable PostgreSQL stores and shared mounted
Secret projection against the loopback broker, with a synthetic Atlassian/Jira transport. It reaches
site/admin discovery, existing bounded canary/approval/activation, broker refresh, cold recompose and
fresh successor consent; no raw/canonical ingestion suite or model calls were added.

There are16 new core/HTTP/provider/executable/native cases, all passing. Shared OAuth, publisher,
HTTP, direct successor, poll composition, credential manager and transport controls add68 passing
cases:84 unique checks passed overall, including the separately added expired-access recovery gate.
The final scoped JUnit recorded83 passes plus one failure; the extra expiry case passed afterward.
One existing DB FaultProxy fixture could not execute with this Docker DSN: it binds a proxy on
loopback but connects to the container IP using the proxy's ephemeral port. This is
`test_dropped_established_connection_recovers_when_server_is_accepting`, a connection-refused setup
failure before exercising the code. It was retained, not repaired or silently counted green. The
changed broker transport classifier case and native outage/lease-release gates passed. No unrelated
fixture changes, timeout increases or broad retest campaign followed.

Meaningful checks include:
- actual broker HTTP and native callback/custody with no publisher/refresh bytes in BYOC bundles;
- fixed official provider endpoints, exchange and refresh secrets only in service-side requests,
  identity metadata only and no content requests;
- concurrent rotation, lost-response old-revision recovery, corrupt/wrong-key readiness and unchanged
  ciphertext, failed post-provider durable publication, pending recovery after cold restart;
- backup restoration with explicit fence before accepting traffic (old flows/grants unusable);
- genuine standalone process start/ready/shutdown/restart, nonloopback plaintext listener rejection,
  private/symlink key-file rejection, redacted errors and no token-bearing access logs;
- actual native lifecycle/projection: service outage does not retire a healthy credential; broker
  successors require new authorization; legacy direct QA successor/rotation controls remain green;
- strict broker profile forbids publisher fields/downgrade; poll composition works without a publisher
  secret; config example and already-locked cryptography50.0.1 metadata validate;
- Ruff clean, mypy14 source modules clean and scoped diff/whitespace review passes.

Retained local failure: the first native outage assertion compared the pre-confirmation active
credential version after staging a newer mount. Existing custody promotes it on the next resolver
read. The proof now explicitly confirms projection before comparing versions; no publisher/rotation
semantics were weakened. Initial type/style/fixture outputs and final JUnit are retained privately.
No human bootstrap, real provider token/configuration credential or production app was used. The
four older/current namespace deployment specs match the pre-work snapshots; no rollout was issued.

## Added, replaced, preserved and remaining

Added seven Jira-specific service/client/store/contract modules, five focused test files, publisher
and BYOC profile examples, standalone CLI and the runbook. Modified exact Jira issuance/decoding/
bridge/UI/onboarding/poll roots plus one narrow shared refresh-transport exception. Cryptography was
already locked/installed at50.0.1 through JWT; declare it directly at that same version, without
upgrading unrelated dependencies. Local service persistence adds its own private encrypted SQLite
state, not an application schema/migration or new database principal. No queue/canonical/Think/
employee-auth contract changed. No existing evidence, migration, profile or grant was deleted.

Superseded **only for broker profiles:** local publisher credential entry, direct exchange/refresh
and copying old grants into successors. Preserved intentionally: historical direct QA profiles,
token-pair readers, app custody and tests; source integration owns cleanup after each direct profile
is explicitly migrated through reauthorization and inventory proves no active consumer remains.
There is no runtime fallback/dual refresh owner for a broker grant. No real environment has yet
been switched to the new profile; the existing local Jira page remains direct QA until deliberately
deployed/enrolled in broker mode. This protects active connections while public setup is deferred.

Remaining internal deployment work before partner use: build/release and supervise the service
under Fyralis control, provision managed keys and its persistent volume, configure ingress limits/
redaction, execute target-cloud monitoring, key rotation, backup/restore and failure procedures,
provision exact BYOC enrollment/env/egress and switch that deployment to broker mode. Single-writer
local SQLite is sufficient for the bounded implementation/proof; HA/multi-writer storage and
representative production load are not qualified. The offline restore fence is implemented and
locally proved; automated KMS rotation is not claimed.

Remaining external/live gates: stable public trusted HTTPS callback (Cloudflare optional), publisher
registration/sharing and policy review for the intended deployment, partner acceptance of centrally
held refresh authority, any organization-required app approval and real administrator consent.
Then run one bounded target-cloud Jira onboarding/refresh/pre-Think acceptance using shared pipeline
proof. Employee access/public domain remain deferred and Think/release disabled. Local synthetic
proof cannot close those gates. See [service/runbook/examples](../../deploy/examples/jira-byoc-authorization/README.md).

Private evidence: `/home/sarthak/fyralis-live-qualification/jira-byoc-broker-20261119/` contains core/
native failed and corrected logs, final scoped JUnit, selected targets and source-hash receipt.
[Content-free proof summary](artifacts/jira-byoc-authorization-local-20261119.json).

Restore maintenance is an offline one-shot CLI command that exits before serving. Repeating it
without a newly active grant does not skip generations; normal service startup never retains the
maintenance flag. Three focused restore/executable checks pass after that correction. Primary
references: [Atlassian refresh](https://developer.atlassian.com/cloud/oauth/getting-started/refresh-tokens/),
[Atlassian publisher/distribution](https://developer.atlassian.com/cloud/jira/platform/oauth-2-3lo-apps/),
[Fernet authenticated encryption](https://cryptography.io/en/latest/fernet/).
