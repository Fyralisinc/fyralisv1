# First-time source onboarding consistency — November 18

Status: phases 1–5 code/offline proof complete; live rollout and first-time provider qualification remain open. User-authorized scope is onboarding product experience only. Existing ingestion
qualification is reused; do not run backfill, live ingestion, raw/normalization/canonical or model
checks. Think/release remain disabled. Employee access and domain/Cloudflare remain deferred.
Baseline: pushed 2b7bc113 on codex/design-partner-ingestion-v1.

## Requirement and executable core

Every catalog family must explain ownership/administrator authority, guide credential/app creation
with exact provider links/configuration and minimal irreducible input, securely save/verify without
shell/env edits, authorize, select resources and show existing review/activation/recovery stages.
Provider-native differences remain visible; identical click counts or automatic provider app
creation are not promised. GitHub generated-manifest custody is the reference. A preconfigured
qualification app is not first-time onboarding proof. Externally unsupported Signal stays blocked.

Phases:
1. Audit all 15 families/17 capabilities against current rendered routes and composition, verify
   provider instructions using primary documentation, and record precise UI/custody/deployment gaps.
2. Close OAuth app bootstrap gaps (Slack/Jira/Google); preserve source-owned native credential
   custody/reconnect/authority contracts and account/provider approval boundaries.
3. Close guided app/token setup for Discord/Telegram, machine sources, Miro and AWS, with generated
   artifacts where supported. Shared shell shows ownership, current step and next steps consistently.
4. Prove first-time saved credentials and correction/projection/reuse through authenticated UI and
   actual composition boundaries using focused onboarding/security fixtures only. Validate rendered
   guidance and every mounted family; do not repeat ingestion tests or provider consents.
5. Update deployment mounts/exact Secret RBAC/examples where needed, final per-source onboarding
   matrix/records, and leave current live installations/credentials/scopes/generations untouched.

## Inventory and lifecycle before implementation

Issuers: source-owned HTML forms/manifests/provider authorization callbacks. Decoders: strict POST
forms/CSRF/origin/generation checks and credential DTOs. Consumers: OAuth managers, mounted credential
resolvers and current source adapters; source account/grant secrets remain distinct from app secrets.
Staging/publication: existing Kubernetes Secret custody/projection plus protected generation-bound
metadata; no source content publication is added. Durable recovery: existing app reuse/reconnect,
lifecycle receipts and mounted secret verification. Active roots are source_onboarding_runtime and
source-owned Slack/Notion, Discord, Telegram, Google, machine/Miro runtime roots and deployment profiles.

Add only missing protected app-setup forms/custody bindings and exact generated provider configuration,
plus first-time UI tests/matrix. Modify source instructions, shared mounted shell/catalog, setup/error
rendering, relevant mounts/RBAC and tests. Supersede operator env-file/secret-paste-and-restart as the
customer setup flow where a protected custody path exists. Remove obsolete instructions/call sites
in each changed path; no perpetual alternate architecture or new compatibility flags.

Preserve all native ingestion/canary/activation/refresh/revocation semantics, historical migrations,
failed receipts and existing installed source/grant credentials. No canonical schema/migration, data
plane role, ingestion policy/budget, queue, Think/employee serving or domain setup changes. Deployment
infrastructure remains deployer configuration, never hidden customer provider setup. Existing grant
compatibility is explicit and bounded by a reviewed reconnect; do not mutate an active app profile.

Parallel ownership: Slack/Notion agent owns shared Slack/Notion HTTP/runtime/app custody; Jira/Google
agent owns their modules and Jira central runtime blocks; Discord/Telegram agent owns their HTTP/
source-local helpers. Root owns machine/Miro/AWS/common hub/catalog, deployment, plan and records.
No shared file edits without coordination. Provider policy can revise old ownership decisions;
record actual policy restrictions rather than calling every customer-created app production-ready.

## Verification boundary

Named RED → corrected successful first-time UI action, retained/projection retry and reuse where
applicable; reject CSRF/origin/stale generations, secret echo/logging and active-profile overwrite.
Use test credentials/fake provider authorization responses and Secret patch/projection fixtures;
no real customer credentials, bootstrap token, provider writes/consents, source activation or ingestion
calls. Provider/account review unavailable is external qualification, never a passing live claim.

## Audit findings before root corrections

Machine first-time guide/correction tests reproduce seven REDs: token pages give a generic paragraph
rather than ordered provider setup, and missing credentials return unactionable generic failure.
Close these at the existing form renderer/parser; no provider requests or source verification policy
changes. Common mounted shell will show the same state-derived steps/ownership/next action for all
supported families. Unsupported Signal must not expose a working connection action despite its
catalog label; block it before any mounted handler. Jira ownership becomes publisher/Fyralis-owned
because current Atlassian policy prohibits customer-per-integration 3LO registrations.

AWS generated CloudFormation also specifies MaxSessionDuration900, below IAM's documented3600
minimum. Issuer is aws_cloudformation_template_v1, consumers are its download and provider stack
creation; existing test mirrored900 rather than provider constraints. Change only generated role
maximum to3600 (provider minimum), retaining the existing actual STS request DurationSeconds900,
trust principal/external ID and exact read-only actions. No ingestion allowance/cap is increased.
Add a provider-schema-based artifact RED before changing it; no AWS account call/ingestion test.

## Closeout

Phases1–5 are implemented and scoped offline gates pass:98 cases/12 files, Ruff and source typing.
The per-capability matrix and external/deployment boundaries are in
`docs/reports/first-time-onboarding-consistency-20261118.md`. The new UI has not been built or
applied. Source grants and existing images are unchanged. No ingestion retest, credential read,
provider consent or activation was run. No schema/migration or acquisition semantics changed.
Legacy profile removal owner and exact migration gate are recorded in TODO; historical evidence
remains intact. This plan's product UX implementation is complete, not a cloud-readiness claim.

## Authorized continuation — rollout and visible ingestion progress

The user now authorizes local rollout and asks whether activation automatically starts bounded
backfill/live, plus UI progress. Existing issuance/approval publishes enabled generation artifacts;
source_poll_runtime_environment discovers these in its managed supervisor, invokes native runners,
and records HEALTHY after durable initial probes. Preserve this working acquisition path; do not
rerun source ingestion qualification or autoactivate any source.

Violated display requirement: UI exposes only lifecycle labels, no durable resource checkpoints.
Add a read-only exact-tenant/current-generation progress reader; consume it in the common Sources
detail and mounted setup shell, including independent Google component snapshots. Existing
acquisition_resources/installations are the producers, no writes or new schema/migration. Display
resource-cycle counts/checkpoint advances/last checkpoint time, not item totals, invented percent,
or webhook/liveness promises. Keep state gates and optional display-failure isolation. Replace no
native worker, publication, recovery or credentials. Add scoped reader/controller/render tests;
retain all ingestion proofs. Build an immutable overlay image and replace only affected onboarding
and poll roles/mounts; preserve other seven specs, active grants, scopes, credentials and Think-off.
Legacy configured active app profiles remain until explicit reviewed migration, not silent switch.

Continuation complete: locally deployed v49 onboarding/poll main containers; seven other specs,
configuration and all lifecycle snapshots unchanged. Read-only progress visible on detail/setup,
48 scoped UI/reader cases plus five affected component/package cases pass, four source mypy clean.
Actual in-cluster app-slot PATCH/projection/cleanup uses noncredential markers only. Existing Slack
startup signing write and strict-JSON observer failures are preserved, with bounded corrected proof.
See updated report/matrix for receipts and legacy-profile/live provider prerequisites. No ingestion
requalification, schema migration, new provider consent, Think or employee/domain enablement.

## Human fresh-test correction — Slack manifest-first creation

User saw the credential form as the primary step. Requirement violated: generate/prefill supported
provider configuration and lead the user through app creation, rather than presenting unexplained
credentials. Existing manifest producer slack_trial_manifest_v1 feeds the authenticated download;
Slack HTTP initial page had a generic unprefilled creation URL and plain ordered instructions,
followed by its first prominent heading at the credential form. Native credential POST/custody,
projection, OAuth issuance/exchange/refresh and activation consumers remain unchanged.

Add Slack's documented URL-encoded manifest_json creation link using that same manifest, prominent
numbered creation→credential transfer→authorization steps, explicit fallback download and accurate
explanation of Slack-issued credentials. No broader configuration token/app-management API is added:
it requires a distinct user/workspace-wide configuration authorization. No schema, migration,
provider grant, native ingestion policy or callback contract changes. Retain existing custody,
correction/reuse tests and reject secrets in generated links. Scope proof to page/manifest/custody
boundaries; update only the fresh onboarding image, preserving worker and old namespace specs,
credentials and lifecycle. No provider write or ingestion test. Retain historical image and RED.

The human additionally requested professional shared UI layout. Active affected surfaces are the
hub login/cards/detail renderer and every mounted provider HTML response through the common secure
shell. Replace the old duplicated inline styles with one offline stylesheet, a semantic sidebar
progress nav (upcoming steps stay noninteractive), workspace header and responsive main area.
Slack guidance and credential/authorization controls get separate panels. Preserve origin/CSRF/
generation/credential handling and existing CSP, including GitHub's exact form-action exception;
non-HTML manifest/OAuth responses remain unchanged. No JavaScript, external fonts, new source
settings or app lifecycle code. Prove affected shell/render/security contracts and actual desktop/
mobile layout, not an ingestion retest. Preserve old style artifacts as historical receipts.

UI continuation closeout: fresh onboarding v50 only, three UI modules, parity1275. Named manifest-
prefill RED→GREEN,65 UI/custody/security/progress gates plus3 image-profile checks, mypy4/Ruff and
six offline Chrome layout checks pass. Sidebar/main panels inspected; all twelve deployed initial
pages use the shared shell. Old namespaces/eight fresh worker specs and all credential/lifecycle/
configuration state preserved. Real provider app creation remains human qualification. No ingestion
or model tests, source activation, new schema/migration or human bootstrap use.
