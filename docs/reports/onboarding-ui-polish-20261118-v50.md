# Manifest-first Slack setup and shared UI polish — November 18

Fresh test UI onboarding is now v50 at https://127.0.0.1:8791/sources. The other eight fresh roles
remain v49 and both earlier namespaces are untouched. A browser session may need sign-in again
with the same protected fresh token after the UI restart; no tool read or submitted that token.

The human test exposed a real UX gap: a generated Slack manifest download existed, but the Create
App link did not carry it and the credential form had the first prominent heading. A named RED
reproduces the absent manifest_json parameter. The first action is now **Create Slack app with
prefilled manifest**, followed by explicitly numbered credential transfer and authorization steps.
Its URL-encoded JSON is exactly the authenticated download's manifest: read scopes, exact redirect,
rotation and event configuration. Neither form secrets nor CSRF enter that link. The download
remains a fallback. Slack app creation/review itself still requires human action on Slack.

Slack issues Client ID, Client secret and Signing Secret after creating a customer-owned app.
Those three values are copied once through the protected form. This is configuration generation,
not automatic credential return. Automatic creation/credential collection is possible through
Slack's separate apps.manifest.create API, which requires an app configuration token scoped to
user/workspace app management; that additional credential/authorization path was not introduced.
Official [manifest links](https://docs.slack.dev/app-manifests/configuring-apps-with-app-manifests/)
and [API requirements/response](https://docs.slack.dev/reference/methods/apps.manifest.create/).
No provider app was created or authorized by tools.

The shared UI now has a branded workspace header, a semantic sidebar progress nav with completed/
current/upcoming states, consistent source cards/forms/buttons and mobile adaptation. Upcoming
steps remain noninteractive so navigation cannot bypass native lifecycle review. Slack guidance and
credential/authorization controls are separate panels; longer permission/event explanations are
collapsible. Acquisition progress appears in the main workspace instead of crowding the sidebar.
No JavaScript, external fonts/assets or new app flags. Native provider actions, validation and all
existing CSP/security headers—including GitHub's exact external form-action exception—are retained.
Source-owned non-HTML downloads and OAuth redirects are unaffected.

Executed proof:65 focused app credential/shell/render/security/progress checks,3 affected local
image-profile checks, Ruff and strict mypy on4 files pass. Six offline Chrome viewport checks cover
Slack/GitHub/Grafana at1440 and390 pixels; each page's document client/scroll widths match. Slack
desktop/mobile and GitHub/Grafana desktop screenshots were inspected. Visual receipts distinguish
synthetic Slack form rendering from rewrapped frozen real empty-config GitHub/Grafana HTML.

Image parity covers1275 files over v49, with only three UI source modules changed. Fresh onboarding
alone was replaced. Other eight fresh deployment specs, both old namespace specs, all fresh provider
Secret resourceVersions, configuration and lifecycle snapshots are unchanged. Think/release stay
off. No source acquisition/normalization/canonical test or model call was repeated. Provider-side
manifest acceptance and fresh OAuth remain for the human test; local public events remain deferred.

Private receipts are under `fresh-onboarding-20261118/`: `slack-manifest-first-red.log`,
`professional-onboarding-ui-final-green.log`, `professional-ui-profile-green.log`,
`professional-ui-visual-v50/`, `v50-image-source-snapshot.json`, `ui-v50-rollout-receipt.json` and
the deployed native page check. Initial style-specific assertion failures are retained separately;
checks were corrected to target the semantic main landmark and moved progress panel boundary.
[Content-free proof summary](artifacts/onboarding-ui-polish-20261118-v50.json).

Added one shared offline stylesheet; replaced duplicated shell styles and the generic Slack
creation link. Preserved custody/OAuth/activation/ingestion schemas and runtime paths, old image
and failed evidence. No schema/migration or credential changes. Journey/decision/learning/TODO
records identify the scoped closure and remaining human provider qualification.
