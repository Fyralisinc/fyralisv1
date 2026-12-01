# Customer-owned app creation: supported automation and boundaries

Fresh onboarding UI is v51 at https://127.0.0.1:8791/sources. Only that namespace's
onboarding Deployment changed; its other eight worker specs, both older namespace specs and
fresh lifecycle snapshots are unchanged. Think/release remain false. Employee access and public
hostname/Cloudflare work stay deferred. This is onboarding proof, not another ingestion qualification.

## Slack: one temporary token instead of three app credentials

The primary setup flow links to Your App Configuration Tokens on https://api.slack.com/apps.
The administrator generates a workspace-bound configuration **access** token and enters it once
in the protected form, explicitly authorizing creation. Fyralis sends the generated manifest to
`apps.manifest.create`, takes the returned Client ID, Client secret and Signing Secret directly
into existing Secret custody, and projects signing credentials through the existing target.
The configuration access token and its refresh token are never persisted. The refresh token is
not requested. Workspace data consent still follows through native stateful OAuth, resource
selection, bounded canary, review and explicit activation.

This is not a zero-copy management OAuth redirect: Slack documents generating this distinct token
in its developer UI. The access token expires after12 hours and can manage that user's apps in the
chosen workspace; Slack adds its Tooling Tokens Vendor app. The UI explains this authority and
revocation. Existing app import and prefilled-manifest creation remain supported fallbacks.

Creation has no assumed idempotency. A generation-bound metadata-only intent precedes the single
request. A timeout/unknown response blocks repeated creation until the human checks Slack for the
exact generated `Fyralis-<digest>` name and explicitly confirms absence, or imports that app's
credentials. Known app IDs/bindings survive credential-projection failure. Retry resumes custody
without another provider create call. An expired/rejected configuration token can be corrected;
active or stale generations cannot create/change apps. Customer-created apps are never deleted
automatically: unused apps and configuration-token revocation remain explicit provider actions.

Sources: [manifest creation API](https://docs.slack.dev/reference/methods/apps.manifest.create/),
[configuration tokens and manifests](https://docs.slack.dev/app-manifests/configuring-apps-with-app-manifests/).

## Provider-specific matrix

“No registration API found” is bounded to the reviewed native provider documentation. It is not a
claim about every private/partner API or a reason to scrape signed-in account sessions.

| Source | Product automation / ownership | Remaining provider action |
| --- | --- | --- |
| GitHub | Existing customer-owned App manifest registration returns credentials into custody; generated callbacks, permissions and installation links | Administrator reviews app creation and repository installation |
| Slack | **New:** configuration-token manifest API creates customer-owned app and saves all three credentials; manual import/prefill fallback preserved | Generate/copy one temporary configuration access token, authorize data access |
| Notion | Customer-owned OAuth integration; exact read-only capabilities/callback guide and protected credential custody | Developer Portal creates integration and issues ID/secret; no supported native registration/credential-return API found; Notion MCP registration is a different protocol |
| Miro | Customer-owned app; generated YAML scopes/callback, portal links and guided expiring-token setup | Create in developer team with immutable expiring-token setting, transfer provider-issued ID/secret; reviewed CLI opens app creation rather than returning newly registered credentials |
| Discord | Customer-owned bot; exact intents/configuration guide and generated least-privilege install URL; **new:** Server ID optional, Discord server picker chooses it | Developer Portal issues bot token; no supported customer-app registration/token-return API found; never reset a token used by another connection |
| Telegram | Customer-owned API app; guide plus native QR/phone login and session-key creation | Register API ID/hash at my.telegram.org; no documented registration API found; codes/passwords stay in UI |
| Figma | Current connector uses scoped PAT/plan tokens, not a newly introduced OAuth connector | Settings/token portal issues credential, scopes and expiry; native OAuth-app registration also remains portal-driven in reviewed docs |
| Jira | Fyralis publisher 3LO app; customer authorizes one publisher integration | Publisher/deployment administrator configures the app; do not instruct every customer to register a separate 3LO app |
| Google Workspace | Existing service-account/DWD authority setup; key-derived identity and exact administrator guidance | Approved Cloud project/IAM authority and Workspace super-admin DWD review; personal Gmail is not enterprise qualification |
| AWS | Existing generated CloudFormation role/trust/console setup | Account administrator reviews/applies role; no new IAM provisioning subsystem |
| Fireflies / Ashby / HiBob | Guided provider API-key/service-user setup, not customer OAuth-app registration | Authorized provider administrator issues the credential; Ashby/HiBob account availability remains blocked |
| Grafana | Guided read-only service-account/token setup, not OAuth-app registration | Organization authority issues token. Grafana administrative provisioning APIs exist but require separate broader authority; that is not implemented by this app-registration change |
| Signal | Unsupported | No fabricated onboarding path |

Primary references for manual/publisher boundaries:
[GitHub App manifests](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/creating-a-github-app-from-a-manifest),
[Notion authorization](https://developers.notion.com/guides/authorization/overview),
[Miro app manifest](https://developers.miro.com/docs/app-manifest),
[Miro app setup](https://developers.miro.com/docs/build-your-first-hello-world-rest-api-app),
[Discord setup](https://docs.discord.com/developers/quick-start/getting-started),
[Discord token display/reset](https://support-dev.discord.com/hc/en-us/articles/6470840524311-Why-can-t-I-copy-my-bot-s-token),
[Telegram API app registration](https://core.telegram.org/api/obtaining_api_id),
[Figma authentication](https://developers.figma.com/docs/rest-api/authentication/),
[Figma OAuth apps](https://developers.figma.com/docs/rest-api/oauth-apps/),
[Atlassian publisher 3LO](https://developer.atlassian.com/cloud/jira/platform/oauth-2-3lo-apps/).

## Requirement → affected paths → executed proof → limits

- Minimize input: fixed official Slack transport uses the existing generated manifest.77 focused
  app setup/custody/render/security tests pass, including actual native composition with only the
  provider transport substituted. Discord server-ID-free URL issuance is covered in the same set.
- Safe automatic custody: exact returned app credentials feed existing app/signing Secret targets
  and OAuth consumers. Tests prove expiry correction, unknown-outcome reconciliation, manual
  correction after failed Secret publication, cold recovery without duplicate creation, delayed
  stale-generation rejection and no management token/plaintext credentials in metadata receipts.
- Authenticated creation: same-origin, CSRF, generation and explicit-confirmation checks pass at
  source and hub boundaries. The provider-returned authorization URL is ignored; native OAuth
  state issuance remains authoritative.
- Product presentation: offline Chrome desktop/mobile screenshots reviewed; six layout samples
  have no horizontal document overflow. No provider login/session was used for rendering.
- Packaging: Ruff clean, mypy five source files clean, three fresh deployment-profile checks pass.
  Frozen v51 overlay parity passes; only onboarding was rolled. Login and health return200.
- The additional in-pod twelve-empty-source rendering check **did not complete**: Slack was already
  healthy in the pre-rollout snapshot, and composition attempted its existing signing projection,
  which the read-only proof deliberately rejected. No Secret was patched by that check. The
  deployment preserved this connection; it was not reset to manufacture empty-source evidence.
- The original rollout's all-workers-ready assertion failed. Evidence and pre-Think were already
  unready in its before snapshot and remain separately unqualified; specs are unchanged. The
  narrower versioned receipt verifies onboarding readiness and preservation rather than silently
  claiming every worker healthy. Do not infer that current fresh ingestion is operational.
- No real `apps.manifest.create`, provider consent, ingestion suite or model call was executed.
  Human first-time Slack creation/authorization remains the live acceptance gate. Provider app
  approval, enterprise accounts, quota and public events retain their existing external gates.

New code: Slack one-shot client and token-free receipt/recovery hooks. Changed: native Slack setup
and composition, Discord preparatory URL/form, fresh UI image pin. Removed now: primary requirement
to copy three Slack values and mandatory Discord Server ID. Preserved intentionally: manual app
import, generated manifests, existing profiles/grants/OAuth/ingestion, old images/receipts. No schema,
migration, queue, capture, employee-auth or Think change. Manual import is a supported alternative,
not temporary compatibility awaiting removal. Unused provider apps remain customer-owned.

Private evidence root: `/home/sarthak/fyralis-live-qualification/fresh-onboarding-20261118/`:
`app-creation-v51-final.xml`, `app-creation-visual-v51/`, `v51-image-source-snapshot.json`,
`ui-v51-deployments-before.json`, `ui-v51-rollout-receipt.json`, and the retained failed
`ui-v51-native-errors.log`. [Content-free summary](artifacts/provider-app-creation-automation-20261118.json).
