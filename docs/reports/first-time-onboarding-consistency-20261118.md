# First-time onboarding consistency — November 18, 2026

Fresh human-test environment now ready for all twelve configured families; see [fresh lab handoff](fresh-onboarding-lab-20261118.md). This does not change the per-provider live qualification flags below.

Provider-free first-time setup checks cover **15 source families / 17 capabilities**. Root’s consolidated run reports **98 passed across exactly 12 onboarding test files** (run `7784`, pinned Helm); changed Python files pass Ruff, and root’s strict mypy reports no issues in six source files (session `55022`); agent-owned typing checks also pass. The initial offline stage ran no ingestion tests, provider calls, credential reads, canary/backfill or live operations. The authorized local rollout below adds operational checks without provider ingestion retesting.

**Current continuation: UI and poll main containers are locally deployed as v49; the other seven workload specs and all lifecycle snapshots are unchanged.** The initial offline stage below preceded this authorized rollout. Think and route release remain off; employee access and domain/Cloudflare remain deferred. Existing ingestion proofs are reused, not reclassified as first-time setup proof.

| Capability | Setup outcome | External prerequisite / qualification |
|---|---|---|
| [GitHub](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/creating-a-github-app-from-a-manifest) | Generated app manifest remains the reference; shared ownership/current-step shell. | Organization/app installation consent and selected repositories. |
| [Slack](https://docs.slack.dev/authentication/installing-with-oauth/) | Generated manifest; Client ID, Client Secret and distinct Signing Secret saved in UI; both projections, cold correction, reviewed app reuse and refresh consumer binding. | Create/own Slack app; enable rotating USER OAuth, register exact callback and consent. Public event verification requires reachable HTTPS. |
| [Notion](https://developers.notion.com/guides/authorization/overview) | Existing guided app custody preserved; blank profile opens protected form; explicit audience choice and actionable correction retain selection, with no default audience. | Own provider connection, register callback, authorize and explicitly share resources. |
| [Jira Cloud](https://developer.atlassian.com/cloud/jira/platform/oauth-2-3lo-apps/) | Protected Fyralis publisher app setup; company administrator authorizes the integration; current-generation refresh composition uses saved publisher app. | Publisher registration/distribution and exact callback/hosting trust remain externally qualified prerequisites; this is not customer-per-integration app registration. |
| [Google Workspace Gmail](https://support.google.com/a/answer/1621064) | Service-account JSON file/paste UI derives identity/key ID, verifies approved policy and preserves active enterprise DWD authority. | Organization super administrator approves exact DWD scopes; key-creation restrictions/API availability may require organization action. |
| [Google Workspace Calendar](https://support.google.com/a/answer/1621064) | Same protected DWD key UI and immutable approved enterprise policy; capability-specific scope guidance. | Organization super administrator, exact DWD scopes and approved delegated subject policy. |
| [Google Workspace Drive](https://support.google.com/a/answer/1621064) | Same protected DWD key UI and derived key identity; approved authority remains mandatory. | Organization super administrator, exact DWD scopes and approved delegated subject policy. |
| [Discord](https://discord.com/developers/applications) | Ordered app/bot/OAuth setup links and new-install preparation, retaining source-owned authority checks. | Application ownership, bot permissions and human server consent; no real Identify/consent qualification in this tranche. |
| [Telegram](https://my.telegram.org/apps) | App creation and login hints clarify the guided protected credential/session flow. | Provider-issued app credentials and explicit human phone/login/account consent. |
| [Fireflies](https://app.fireflies.ai/settings/developer-settings) | Ordered API-key guide and actionable missing-input correction on existing protected form. | Account/API availability and administrator access to provider key settings. |
| [Grafana](https://grafana.com/docs/grafana/latest/administration/service-accounts/) | Ordered service-account/read-only token guide and actionable correction. | Instance administrator creates the least-privilege service account/token. |
| [Figma](https://developers.figma.com/docs/rest-api/plan-access-tokens/) | Ordered token/app permissions guide and existing protected input/correction path. | Provider plan/API availability, account authority and permitted scopes. |
| [Ashby](https://developers.ashbyhq.com/reference/authentication) | Ordered API-key/admin setup guide; existing bounded Jobs Read permission requirements remain explicit. | Authorized account/API access and separate confidential-job permission where required; no HR history claim. |
| [HiBob](https://apidocs.hibob.com/docs/api-service-users) | Ordered service-user/permission-group guide; read-only audience/field restrictions remain explicit. | Authorized service-user account and permitted audience/fields; sensitive Edit-required fields are not promised; no HR history claim. |
| [Miro](https://developers.miro.com/docs/getting-started-with-oauth) | Ordered visible app guide and download of the exact generated manifest. | Provider app ownership, callback registration and human team authorization. |
| [AWS](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_common-scenarios_third-party.html) | Guided generated CloudFormation role setup; role MaxSessionDuration corrected to provider minimum 3600 seconds. | Account administrator reviews/deploys the role trust/actions; actual existing STS request remains 900 seconds. |
| Signal | Externally unsupported; catalog blocks connection and exposes no mounted handler. | A supported provider/source integration is unavailable. |

## Proof and evidence

The focused gates cover wrong input → actionable feedback → explicit correction, protected app/key custody, mounted projection/cold restore, generation/active-profile fences, reviewed reuse and OAuth consumer composition. The Notion audience gate writes a real disabled scope through the setup bridge, with neither canary nor activation. Rendering/audit and package validation supplement these checks; no live provider-first-time claim follows.

Receipts are retained under the protected qualification root. Reusable, content-free references:

- `slack-guided-app-setup-final-freeze-20261118T090817727428Z.json`
- `slack-notion-blank-guided-profile-freeze-20261118T091823417326Z.json`
- `notion-explicit-audience-setup-freeze-20261118T092408937164Z.json`
- `provider-app-refresh-composition-freeze-20261118T091324746056Z.json`
- `chat-first-time-app-setup-freeze-20261118T085703326720Z.json`
- `machine-first-time-app-setup-freeze-20261118T090035207193Z.json`
- `first-time-onboarding-ui-audit-final-20261118T090629014485Z.json`
- `first-time-app-credential-packaging-freeze-20261118T091903579543Z.json`
- `first-time-onboarding-consolidated-proof-20261118.json`
- `jira-google-first-time-onboarding-freeze-20261118.json`

The retained consolidated receipt records the exact test files, executed results and hashes. A Discord wording-only change after pytest now says “protected Secret”, without an encryption claim; that timing is disclosed in the receipt.

The companion [JSON matrix](artifacts/first-time-onboarding-consistency-20261118.json) records per-capability evidence references, deployment requirements and proof boundaries.

## Deployment and lifecycle

The secret-free [profile example](../../deploy/examples/first-time-oauth-source-profiles.json) contains no legacy provider Client ID values. UI-updated credentials use directory projections at `0440`, exact Secret PATCH permission, optional absent/empty bootstrap slots and the approved API-server single-host CIDR on TCP `443`. Onboarding can update the configured app target; poll reads app bundles. App bundles are not mounted into raw/Evidence/webhook roles; the separate existing Slack signing target remains scoped to its required roles. The local onboarding/poll subset is now applied as described below; Helm/cloud packaging is still offline-qualified only.

Added protected source-specific setup ports, guides, correction/security/composition gates and examples. Changed ownership/current-step labels, credential consumer wiring and projection packaging. Superseded guided env-edit/restart instructions and Notion’s placeholder-only cue; removed Signal’s working connect action. No schema, migration, queue, source owner or ingestion allowance changed. AWS’s generated role maximum is `3600`; actual STS remains `900`.

Explicit legacy configured profiles remain for existing grants until reviewed migration/reconnect; no active source is changed automatically. Historical migrations, failed approaches and receipts remain evidence. Earlier ingestion/live qualification records do not establish blank first-time app setup, and this report does not overwrite them. Root owns the dated journey/decision/TODO/learning and plan-index updates.

## Remaining boundaries

No further internal onboarding code gap is identified by this scoped tranche. Jira publisher registration/distribution and direct callback hosting/trust require external qualification; the direct callback is not an invented central broker or approval of arbitrary hosting. Provider app creation, API availability, organization/key restrictions, administrator approval and human consent remain legitimate external steps. Signal remains unsupported. Broad cloud/permission/provider qualification and full design-partner readiness are not established.

## Authorized local rollout and ingestion progress — v49

The UI is reachable at `https://localhost:8790/sources`. Sign in again with the existing protected
bootstrap-token file if needed; no tool read or submitted it. Authorization and scope selection
keep acquisition disabled. Existing canary→review→Activate publishes the approved generation;
the managed poll supervisor discovers it and starts bounded acquisition, then continuing live
work. No extra worker launch is required. Provider event endpoints/configuration remain distinct;
a local-only origin does not establish public webhook delivery.

Added read-only, tenant/current-generation checkpoint summaries to source detail and mounted setup:
bounded backfill resource cycles complete/registered, live resource count, checkpoint advances,
last checkpoint time and Refresh progress. They are not item totals, completion percentages,
canonical delivery or webhook-liveness proof. Google services remain independent; paused/action-
required connections retain progress without becoming enabled. Missing progress displays a retry
hint without hiding or changing lifecycle state. No schema, worker, scope, cursor or ingestion
semantics changed.

Executed 48 focused reader/controller/render checks, then five checks after adding independent
Google service coverage and updating the local image contract; four changed source files pass
mypy and Ruff is clean. Existing ingestion tests were not repeated. Frozen image parity covers
1274 files with a 23-module source overlay over v48; cold imports pass. Only onboarding and poll
main containers were replaced, and all nine deployments are ready with Think/release false.

Real in-cluster onboarding Secret PATCH and eventually consistent directory projection passed
for both newly created empty app slots into both existing pods, using noncredential markers only.
Onboarding can PATCH; poll cannot. Both markers were removed from the Secrets and mounts; both
updated pods have zero container restarts. Existing local Jira/Slack profiles remain legacy-backed,
so this is not a real first-time save/consent or migration qualification of those apps.

An initial preservation assertion failed because the existing legacy Slack startup path re-saved
its configured signing Secret, changing resourceVersion. Its mounted bytes match the existing
configured input; all other preexisting Secret versions, configuration and all lifecycle snapshots
are unchanged. No pre-rollout signing byte hash was retained, so no stronger historical byte claim
is made. A first observer incorrectly passed JSON snapshot data to strict Python validation; it
was corrected to the native JSON parser. Both failures remain private evidence. An early marker-
cleanup observer saw poll's eventual-projection delay before subsequent removal confirmation.

Private rollout folder: `onboarding-v49-rollout-20261118T100323752276Z/`; see `receipt.json`,
`projection-receipt.json`, `projection-cleanup-receipt.json`, `progress-receipt.json` and retained
failure/diagnostic output. The real read-only progress query returned current metadata for ten
of seventeen active historical snapshots; obsolete/unregistered generations produced no progress.
Local login and health endpoints passed without authentication/credential use.

Live first-time provider consent remains for the human UI test. Google Workspace enterprise
prerequisites, AWS credentials and separate GitHub deployment composition were not invented or
silently added to this existing collaboration tenant. Jira/Slack guided-profile migration still
requires explicit reviewed reconnect. No all-source/cloud/design-partner-ready claim follows.
