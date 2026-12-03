# Fresh Jira onboarding acceptance prepared

Entry: https://127.0.0.1:8791/sources/jira/setup. Reuse the existing independent fresh environment;
Jira remains Needs setup/generation1, publisher and grant slots empty, no Jira acquisition record.
Nine managed roles are ready. Existing healthy Slack here, the separate accepted Slack laboratory
at127.0.0.2:8792 and both older environments were not reset, reconfigured or disconnected.

Inventory/preparation: existing source-owned Jira issuer/callback, publisher app custody/projection,
OAuth token custody, site/project discovery and explicit canary/approval/activation remain the only
onboarding path. Existing poll/raw/Evidence/pre-Think workers consume approved activation. No code,
profile, schema, migration, principal grant, provider app/grant, Secret value, acquisition budget,
queue offset or state PVC was changed. No new stack or compatibility path was added. Only the absent
8791 loopback-forward supervisor was restored; the working8792 supervisor stayed untouched.

Executed read-only proof:
- Real deployed Jira configuration mounted behind the actual native hub with a throwaway in-process
  operator session: Needs setup, generation1, HTTP200, exact callback and scopes, protected publisher
  Client ID/secret form; authorization unavailable until publisher configuration is projected.
- This proof composes only the Jira subset of the deployed configuration. It intentionally does
  not recompose active Slack, whose startup can legitimately project signing credentials. No GET
  Secret patch/provider request is allowed. No human bootstrap/config token is read or submitted.
- Real loopback HTTPS login and health return200. All nine current managed Deployments are ready.
- Before/after all four namespaces' Deployment specs are identical. Existing fresh lifecycle
  snapshots are identical. Jira publisher and OAuth slots remain empty, zero Jira acquisition rows.
  Per-namespace Secret resource-version observations are in the content-free receipt; preparation
  reads metadata only and makes no Secret writes.
- Reuse existing Jira first-time publisher setup/custody/projection/callback/refresh/security proof
  in `tests/app/test_source_onboarding_jira_publisher_setup.py` and the first-time onboarding report.
  No executable application behavior changed, so no application or ingestion suite was rerun.
  Document and whitespace/diff review only, plus the operational native setup smoke check above.

Remaining external setup: a **Fyralis-owned QA publisher integration**, separate from the app used
by existing live qualification. Separate local state alone is not evidence of independent provider
grant state for the same app/account. Keep the original app's callbacks/scopes/secret/grants intact.
The human is acting as the Fyralis publisher/deployment administrator for this step; design partners
should authorize the distributable Fyralis integration rather than create individual 3LO apps.
Atlassian documents publisher registration, exact callback matching, scopes and per-user access
constraints in its [3LO guide](https://developer.atlassian.com/cloud/jira/platform/oauth-2-3lo-apps/).
Account-level grants can cover multiple sites; do not claim that independently deployed test state
alone isolates that authorization. Resource-level grant behavior is not established by this setup.

Register the QA integration in the developer console, add classic `read:jira-user` and
`read:jira-work`, request `offline_access` through the existing OAuth URL, register exactly
`https://127.0.0.1:8791/oauth/jira/callback`, then enter its Client ID/secret through the protected
publisher form. The UI and [Jira test runbook](../../deploy/local/jira-onboarding/README.md) contain
exact steps. No Slack-style registration API is invented or provider approval implied. Normal
company administrator flow remains Continue with Atlassian → site/project scope → canary → review
and activate. Test one disposable project with an account holding Administer Jira; actual authority
and issue-security boundaries are verified only after that consent.

Preparation is complete; real new Jira consent/activation remains pending that publisher setup and
human authorization. No new real-source backfill/live/canonical/restart claim follows. Think and
route release stay false; employee access and domain/Cloudflare remain deferred. All previous
failed evidence and source qualification receipts are preserved. No resource was removed. Since
this reuses a shared lab, cleanup must never delete its namespace or Slack state for Jira-only QA.

Changed records: journey/current position, TODO, the existing fresh-lab plan, this report and runbook.
Decisions/learnings unchanged: the accepted publisher ownership and source-isolation principles
are reused, with no new implementation or architectural choice.

[Content-free receipt](artifacts/fresh-jira-onboarding-preparation-20261119.json).
Private evidence: `/home/sarthak/fyralis-live-qualification/jira-onboarding-20261119/` contains
before snapshots, native Jira GET proof and preservation receipt; no provider credentials.
