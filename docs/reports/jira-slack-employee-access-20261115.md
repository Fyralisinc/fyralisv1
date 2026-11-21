# Jira/Slack employee current-access qualification — 2026-11-15

This is a new **provider-free employee-read core**, not a production employee-access claim. The
current Kubernetes source flows still use ingestion-service principals. Think/route release remain
disabled and domain/Cloudflare remains human-deferred. The user confirmed there are no disposable
second employee accounts, so live employee permission removal/token revocation is unavailable.

## Requirement and existing boundary

An authenticated employee may receive an item only if both current Fyralis source authority and
that employee's exact provider-object visibility permit it. Reusing the administrator's ingestion
token or trusting project/channel compartments alone cannot establish employee permission. An
employee denial must not revoke another employee's access or mutate shared ingestion READY state.

The audit covered these existing producers/consumers:

| Path | Current authority | Employee qualification implication |
| --- | --- | --- |
| Jira/Slack administrator onboarding and selected artifacts | App/user authorization, exact installation generation and selected projects/conversations | Acquisition authority; not a company-wide employee audience |
| Source activation, typed authority, raw/normalized witnesses | Exact source, tenant, generation, approved scope and service access labels | Preserve these guards; do not turn labels into employee grants |
| `ManagedSourcePreThinkWorker` | Constructs the ingestion principal from approved compartments | Service READY is intentionally separate from employee read permission |
| `EvidenceLedger` single/bulk/visible-ID/sequence reads | Trusted `PrincipalContext` plus current native source/document guards | Caller authentication and current provider-subject mapping are prerequisites |
| Route authorization and both claim APIs | Service principal digest, current lifecycle/scope/witness/readiness | No employee route owner or model execution added |
| `GoalHostPolicy` | Explicit static server-owned single-operator policy | No employee SSO/provider-account enrollment or dynamic provider grant issuer exists here |

Jira's typed authority binds installation/projects, but has no Cloud ID. Its durable lifecycle
`authority_reference` is the administrator **account ID**, not the Cloud ID. The new reader obtains
the Jira realm only from the existing protected enabled/disabled approved artifact pair: exact
tenant/source/connector/generation/account and derived typed-authority digest must agree. Missing
or changed protected configuration denies access; the employee binding cannot supply the realm.
Slack's realm comes from its exact typed workspace authority and current lifecycle.

## Smallest executable core and lifecycle inventory

Added `employee_evidence_access.py` and `employee_provider_access.py`, with focused HTTP and native
PostgreSQL tests. The application-level reader accepts only explicit Evidence IDs, at most eight;
its constructor receives server-owned verified identity/provider bindings and credential custody.
Read requests cannot supply a principal, provider account, token or compartments. It queries item
metadata without content, checks current native authority, verifies the exact provider object,
uses the existing native ledger, then rechecks identity, provider access, metadata and native
visibility before returning content or visible IDs. There is no cached positive grant.

The provider verifier resolves employee credentials afresh for each verification, uses official
provider origins and bounded read-only requests, and never falls back to the service token. Jira
checks the authenticated active account and exact issue/project, plus the exact comment when
needed. Slack checks the authenticated human/workspace, active user, exact public conversation and
exact top-level message timestamp. Unsupported files/replies/private/DM paths fail closed in this
first core. Existing public Slack producers may omit the conversation-kind attribute; this is
accepted only alongside typed public-channel authority and actual public-conversation metadata.

Maximum provider work is four GETs per verification, repeated before/after a read. A batch has at
most eight explicit IDs; oversized requests reject before identity/database/provider work. Provider
authentication/access/malformed/transport errors deny this response without changing canonical
content, service authorization, READY rows or source credentials. Checks are provider observations
and statement snapshots, not a cross-system transaction or a zero-latency revocation guarantee.

No schema/migration, database grant, background job, positive cache, runtime flag, deployment change
or provider write was added. Existing ingestion, static operator, grounding, claims and document
readers remain preserved internal paths. No historical receipt or failed-run artifact was removed.
No existing runtime contract was superseded or retired, and no compatibility path was added.
No existing employee-facing caller was silently left on an older implementation: none is composed
today. **The new core is deliberately unwired.** Ingestion/root owns the application integration
gate: verified employee sessions/account linking, managed per-user credential acquisition/refresh/
revocation/reconnect, and routing every employee-serving surface through the verified boundary.
Do not expose raw internal ledger access as an employee endpoint or mark this gate complete from
component tests. No IAM persistence layer was built ahead of this core's executable gate.

## Executed proof

The finite proof uses existing Jira/Slack V3 custody/canonical seeds and native managed grounding;
it does not repeat GitHub transport/backup/load suites. Native reader tests run as the exact
nonowner identity role with tenant RLS. Provider tests use scripted HTTP responses at literal
loopback origins; they are not live provider or spammer qualification.

The [sanitized proof receipt](artifacts/jira-slack-employee-access-core-20261115.json) records
59 HTTP cases and three exact-nonowner native cases (Jira issue, Jira comment, Slack public message),
all passing. The native cases compose the concrete provider verifier with the native reader: token
401 and exact-object/comment 404 deny employee A before any content query, B remains readable, and
explicit A correction succeeds through the same reader. Changed source modules pass mypy; all four
new Python files pass Ruff and diff whitespace checks. The cases cover two
different employee subjects, missing/wrong bindings, wrong realm/generation/tenant, permission
removal, OAuth revocation, provider errors, explicit same-boundary restoration, revocation during
the read, native pause/successor fencing, and unchanged shared READY/routes. No test invokes Think.

## Remaining work and external blockers

- **Internal:** authenticated employee composition and provider-account linking; per-user credential
  consent/custody/refresh/revocation/reconnect; all employee retrieval/serving callers and any later
  employee-scoped admission/release must use current checks. Static operator or service identities
  are insufficient. Qualify a select-only serving database identity when composing that endpoint;
  the existing nonowner identity-worker role used by this component proof is not a production
  employee-web-host credential. Current code does not make the deployed product employee-isolated.
- **Internal:** extend and qualify private channels/DMs, thread replies and files; Jira restricted
  comment/issue-security behavior needs representative account/permission coverage. Do not confuse
  a standard employee leaving a public Slack channel with loss of permission to browse it.
- **External:** two authorized disposable employee accounts and representative permissions are
  unavailable. No real account was deactivated, removed or revoked. No provider-free result closes
  those live gates. Owned public Slack events remain deferred with domain/Cloudflare; uncached
  per-use checks do not qualify event delivery or missed-change recovery.
- **Shared:** cloud SSO/Secret/IAM/KMS, transport/backup/restore/retention/load/release and other source
  readiness remain open as in the previous matrix. Think and route release remain off.

During the first disposable-test setup, a diagnostic exposed a local database connection string.
The local database credential was rotated and a new connection verified; provider/runtime-role
credentials were unaffected. Current protected admin references were updated. The final test runner
captures child output privately, suppresses tracebacks, checks it for the current credential and
prints only finite status/count summaries. No credential value is retained in repository records.

## Provider references

Exact object context matters: Jira distinguishes project, issue and comment permissions, and
checking another user through the bulk endpoint has separate administrator/scope requirements.
See [Jira permission APIs](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-permissions/),
[issue reads](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issues/#api-rest-api-3-issue-issueidorkey-get)
and [comment reads](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issue-comments/).
The first core uses the employee's own token context instead of inferring comment access from an
administrator's project-level check.

Slack's `is_member` identifies the calling token's membership, and non-public visibility depends
on that token's access. See [conversation objects](https://docs.slack.dev/reference/objects/conversation-object/),
[user status](https://docs.slack.dev/reference/methods/users.info/),
[user conversations](https://docs.slack.dev/reference/methods/users.conversations/) and
[history reads](https://docs.slack.dev/reference/methods/conversations.history/).
