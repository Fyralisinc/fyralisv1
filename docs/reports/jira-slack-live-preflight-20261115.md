# Jira and Slack live preflight — 2026-11-15

## Result and qualification boundary

Existing protected credentials and activated local artifacts exist for both sources. They are
candidates for governed reuse, not evidence that the current managed pre-Think path is live-qualified.
A bounded actual-provider, read-only check authenticated the existing Slack user token and verified
all ten previously selected conversation identities. Its granted scope header lacks `files:read`.
The existing Jira access token received HTTP 401 on accessible-resource discovery; no refresh was
attempted, so this does not establish revocation or a need for new administrator consent.

The sanitized receipt is protected local evidence at
`/home/sarthak/fyralis-live-qualification/slack-jira-readonly-20261115/receipt.json` (mode `0600`,
parent directory `0700`). Its timestamp is `2026-11-15T06:16:34.129653+00:00`. The receipt contains
scope names, identity-match booleans and hashed conversation/user identifiers, not token values,
provider response bodies or conversation content. The companion `validate_existing.py` records the
bounded validation procedure. Neither file is copied into the repository.

These are live authentication/scope/metadata observations. They do not prove live content custody,
canonical ingestion, grounding, current authorization, queue eligibility, managed recovery or
production readiness. Provider-free component and PostgreSQL proofs remain separate. Think and
route release remain disabled; domain/Cloudflare work remains deferred.

## Existing local authority and credential inventory

All paths below are beneath
`/home/sarthak/fyralis-live-qualification/onboarding-ui/complete-runtime/`.

| Source | Existing artifacts and secret custody | Safe authority metadata |
| --- | --- | --- |
| Slack | `provider-setups/oauth/disabled/slack-installation.json`; `provider-setups/oauth/active/slack-installation.json`; `provider-setups/oauth/slack/credential` | Tenant `tenant-live-onboarding-qualification`; source/installation `trial-slack-T0BV4FW35E1`; generation 3; active artifact enabled; ten selected conversation IDs |
| Jira | `provider-setups/jira-disabled.json`; `provider-setups/active/jira-installation.json`; `mounts/jira/credential` | Same tenant; source `jira:onboarding-qualification`; installation `jira-onboarding-ui`; generation 1; active artifact enabled; OAuth bearer mode; three selected projects |

The listed files are nonempty regular files, not symlinks, with mode `0600`. Their direct secret
and artifact directories are `0700`. The broader `complete-runtime` and `mounts` ancestors are
`0775`; the secret-specific directories provide the narrower boundary. Filesystem presence and
permissions do not establish current provider authorization or durable lifecycle state.

Slack's mounted credential is a raw user token, rather than the current rotating-token JSON bundle.
The legacy active/disabled artifacts omit `selected_conversations` and `authorized_user_id`.
Consequently, they cannot be supplied unchanged to the current activation provider, which requires
persisted per-conversation authority. The old channel allowlist must not be interpreted as public
access: live metadata identifies four selected direct messages.

Jira's mounted credential is a JSON bundle with these key names only: `access_token`, `expires_in`,
`refresh_token`, `schema_version`, `token_type`. A refresh token is therefore present in existing
custody. Its usability remains unverified. The credential references are
`FYRALIS_COMPANY_SLACK_USER_TOKEN` and `FYRALIS_JIRA_OAUTH_TOKENS`, respectively; absence of these
names from `credentials.env` does not mean the mounted credentials are absent.

## Executed bounded provider proof

The validation used the existing `SourceHttpClient`, bearer credentials in memory, disabled
redirects and no credential refresh callback. It used one attempt per request, a ten-second timeout,
a 1 MiB response ceiling and a 1.2-second minimum request interval. No source configuration,
installation state, access scope, provider app or credential was changed.

- **Slack:** an eleven-request ceiling covered `auth.test` and one `conversations.info` GET for each
  of the ten previously approved IDs. The workspace matched the existing approved artifact and the
  identity was a human user. All ten exact IDs were readable and not archived: six public channels
  with membership, and four direct messages. No unselected conversation or message content was read.
- **Slack scope receipt:** `channels:history`, `channels:read`, `groups:history`, `groups:read`,
  `identify`, `im:history`, `im:read`, `mpim:history`, `mpim:read`, `team:read`, `users:read`.
  `files:read` was absent from the actual `x-oauth-scopes` header.
- **Jira:** a two-request ceiling permitted accessible-resource discovery, followed by the approved
  site's current-user read only if the site and required scopes matched. The first GET to
  `/oauth/token/accessible-resources` returned HTTP 401, represented in the receipt as
  `SourceAuthenticationError`. The conditional current-user read did not occur. No token exchange
  or refresh request occurred.

Slack documents `files:read` for authenticated private-file downloads and requires checking the exact
HTTPS file host before attaching a bearer token. The current source fix uses only
`https://files.slack.com` for production downloads and rejects redirects; this preflight did not
exercise a real file download. See [Slack's file guidance](https://docs.slack.dev/messaging/working-with-files/).

The accepted customer-owned/internal-app model also matters to capacity: Slack states that internal
customer-built apps retain their history/replies rate tier; commercially distributed unlisted apps
have different restrictions. The remote existing app's distribution classification was not inspected
here. See [Slack's rate-limit clarification](https://docs.slack.dev/changelog/2025/05/29/rate-limit-changes-for-non-marketplace-apps/).

## Existing UI scaffold and minimal remaining setup work

The existing script is
`/home/sarthak/fyralis-live-qualification/onboarding-ui/run_onboarding_ui.py`. It was inspected,
not imported or executed. It is an older qualification harness, not the current production
composition, and cannot be restarted unchanged as the Jira/Slack completion path.

1. **Select current runtime and preserve existing custody.** The script points its `REPOSITORY` at
   an older worktree, imports test fixture configuration, constructs runtime configuration with
   `model_construct` and starts acquisition/downstream supervisors automatically. Replace that
   harness wiring with the current validated source composition, correct runtime/database roles and
   deliberate source-specific startup. Do not reset existing generations or reuse a default database
   connection merely because the old script supplied one. Existing artifacts, failed evidence and
   credentials remain preserved pending explicit native validation.
2. **Make callback origin exact.** The script's origin is `https://localhost:8790`, producing
   `https://localhost:8790/oauth/slack/callback` and
   `https://localhost:8790/oauth/jira/callback`. Its saved `slack-app-manifest.json` instead registers
   `https://127.0.0.1:8790/oauth/slack/callback`. Choose one local HTTPS origin and make the runtime,
   generated manifest and provider registrations match it exactly. Remote registrations were not
   inspected, so their current values remain unknown. This is an internal configuration mismatch,
   not evidence of provider rejection.
3. **Complete Slack signing and rotation setup.** The saved manifest lacks current rotation and
   event settings and omits `files:read`. The script inherits the fixture's `SLACK_SIGNING_SECRET`
   reference, while inspected `credentials.env` names include Slack client ID/client secret/workspace
   ID but no signing-secret name. The expected mounted
   `provider-setups/oauth/slack-signing/credential` is absent, and the harness never registers that
   signing target in its local Secret-patch map. Configure the distinct app Signing Secret and exact
   custody target; do not substitute the OAuth client secret. Generate current rotating-user-token
   configuration and the public `message.channels` event callback. Restricted conversations retain
   their selected member-authorized polling path. The provider-side settings and availability of the
   actual Signing Secret remain unverified, not proven unavailable.
4. **Review Slack authority before activation.** The existing token can support identity/metadata
   validation, but cannot authorize the offered attached-file reads without an explicit `files:read`
   grant. After internal setup is ready, use a fresh reviewed authorization for that scope and rotating
   token bundle. Recover exact authorized-user identity and explicitly review access compartments
   for the four selected DMs; do not manufacture public labels from the legacy allowlist. Run the
   bounded canary and explicit approval through the native lifecycle. Do not silently enlarge or
   activate the old scope.
5. **Try Jira's governed refresh before requesting new consent.** Use the existing native credential
   manager and its refresh/credential-version fences to validate the stored bundle, persist any
   authorized successor through existing custody and retry approved-site/current-user discovery.
   The observed 401 alone cannot distinguish normal access-token expiration from revocation. Request
   new OAuth consent only if the actual refresh/current-authority result requires it. Preserve the
   previously reviewed project scope rather than selecting newly visible projects automatically.
6. **Bind actual managed consumers before a completion claim.** The old harness schedules only
   GitHub, Fireflies and Telegram acquisition and builds their downstream processes; it has no
   Jira/Slack polling-to-pre-Think wiring. Use current source-owned polling, V3 raw normalization,
   native Evidence capability/projector and deterministic pre-Think worker composition. Then execute
   fresh approved content delivery, replay and lifecycle/restart gates. An enabled artifact or a
   successful metadata preflight does not prove worker uptake.

The script describes its existing Slack OAuth app as Fyralis-owned. Current repository onboarding
instead offers a guided customer-owned app for the accepted BYOC model. Environment client ID and
secret names alone do not establish the remote app's ownership, distribution class or compliance
with that model. No provider app administration was performed. Reconcile that ownership with the
administrator and qualify the guided customer-owned flow before calling the onboarding boundary
closed; do not invent a provider approval blocker while local composition/setup work remains.

## Change and closeout accounting

This report records executed preflight evidence and the concrete remaining setup inventory. It adds
no runtime path, schema, migration, configuration, compatibility flag or background work. No source
artifact, mounted credential, lifecycle row, historical receipt or provider resource was modified or
retired. The local validation script and sanitized receipt are new protected proof artifacts.

Requirement → affected paths → proof → remaining gaps:

- **Reuse existing authorized custody safely:** mounted artifacts/credentials → presence/permissions
  plus bounded native HTTP reads → Slack authenticated; Jira access rejected → native Jira refresh
  and current durable lifecycle/authority validation remain.
- **Exact reviewed Slack capability:** issued app scope, conversation authority and attached-file
  producer/consumer → actual scope header and ten exact metadata checks → missing file scope,
  rotating bundle and explicit restricted-conversation review remain.
- **Native UI through managed pre-Think:** callbacks, app custody, activation, polling, normalization,
  canonical projection and deterministic authorization → static local scaffold inventory only →
  current UI composition and real end-to-end qualification remain internal work.

No application tests were run for this documentation-only report. Reviewed the edited text and ran
scoped diff/whitespace checks. Consolidated implementation learning records are owned by the parent
integration task; this report makes no independent all-source completion claim.
