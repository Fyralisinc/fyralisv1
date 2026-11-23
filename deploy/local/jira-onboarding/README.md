# Fresh Jira onboarding acceptance

## Current route — managed BYOC authorization (2026-11-20)

Open **https://127.0.0.1:8791/sources/jira/setup**. Sign in with the protected token at
`/home/sarthak/fyralis-live-qualification/fresh-onboarding-20261118/bootstrap-token` if prompted.
Do not use the separate Slack lab's token or share token/secret values in chat.

The fresh Jira profile uses the separate Fyralis authorization service. Customers see **Continue
with Atlassian**; they never enter publisher credentials. The publisher secret and refresh grant
remain in `fyralis-jira-authorization`; BYOC receives enrolled short-lived access credentials and
acquires Jira content directly. This central authorization authority is disclosed on the setup page.

For this local test, first open **https://127.0.0.1:8793/readyz** and accept the local certificate
warning if shown. Native clients use an explicitly configured CA with hostname verification; no
verification bypass or global trust override is used. Port8791 is the BYOC browser return endpoint;
port8793 is the **provider-registered OAuth callback origin**. Do not interchange them.

Use **Continue with Atlassian**, authorize the new QA app for the test Jira site with an account
having **Administer Jira**, verify the selected site, and choose only one disposable project.
Save disabled scope → bounded canary → review/approve → activate. Managed polling starts after
activation; Think/release stay disabled. Jira administrator status does not bypass issue security.
Do not disconnect/reset the earlier Jira connection or change its app.

## One-time Fyralis publisher QA configuration

The user chose a separate QA app to preserve the old provider grant. This is publisher setup by the
Fyralis operator, not a task for partner administrators. At https://developer.atlassian.com/console/myapps/:

1. Create a separate OAuth2.0 integration with **Resource-level** access.
2. Permissions → Jira API → Configure → Classic scopes: `read:jira-user`, `read:jira-work`.
   No write/admin scope is needed. The authorization request adds `offline_access`.
3. Authorization → OAuth2.0(3LO) → Configure: register exactly
   `https://127.0.0.1:8793/oauth/jira/callback`.
4. Save Settings' Client ID/Secret only in a private0600 JSON file with keys `client_id` and
   `client_secret`, outside the repository. Load it into the empty service publisher slot using:

   ```bash
   .venv/bin/python scripts/prepare_local_jira_authorization.py \
     --publisher-credentials /home/sarthak/fyralis-live-qualification/jira-byoc-managed-20261120/publisher-credentials.json \
     --kubectl /home/sarthak/.local/share/fyralis-qualification/bin/kubectl \
     --kubeconfig /home/sarthak/.local/share/fyralis-qualification/kubeconfig
   ```

   The command refuses non-private files and a nonempty publisher slot; it sends values via stdin,
   never argv/output. Do not rerun it to rotate an existing app without reviewed maintenance.
5. The app owner can perform private QA consent. Another account requires provider sharing/distribution.
   QA consent is not production policy/distribution qualification.

The managed service, enrollment and local TLS are already provisioned for this run. Packaging is in
`scripts/prepare_local_jira_authorization.py`; production service/enrollment/key/state guidance is in
[the authorization-service runbook](../../examples/jira-byoc-authorization/README.md).
All nine shared profile readers must understand broker config before a shared ConfigMap switch;
only onboarding/poll receive enrollment and scoped trust. Older images that are currently healthy
may still fail on restart if they cannot parse a newly introduced shared config field.

## Preservation and remaining qualification

Old `local-qualification` Jira and separate Slack acceptance deployment remain unchanged. Existing
fresh Slack generation/scope/lifecycle is preserved. Do not delete the shared namespace for Jira
cleanup. Preserve encrypted state and separate keys; use the documented offline restore fence for
stale backups. Local state/key backups are not production backup/rotation qualification.

Real consent, activation, two service-owned real forced rotations and managed real-grant/poll
restarts passed locally. Native versions1→2→3 promoted through normal managed projection; same scope
and checkpoints retained. Natural expiry, real revoke/successor and production qualification remain
separate gates. See [the live refresh/restart report](../../../docs/reports/jira-byoc-real-refresh-restart-20261120.md).
No broad ingestion retest was performed for this authorization qualification.
See [the managed local report](../../../docs/reports/jira-byoc-managed-local-20261120.md).
The Nov19 direct-secret QA route is superseded for this fresh profile; its historical evidence remains
in [the prior preparation report](../../../docs/reports/fresh-jira-onboarding-preparation-20261119.md).
Employee access and public domain/Cloudflare remain deferred; production needs trusted service HTTPS
and publisher/target-cloud qualification before partner use.


## QA reconnect qualification (2026-11-20)

Real provider-side QA revocation, rejected bearer/refresh, reviewed generation retirement and fresh
human consent/review/activation passed. Current QA connector is healthy generation2 with the same
single project. Managed authorization-service and polling restarts retained its grant/checkpoints;
a scheduled live tick advanced the successor afterward. Native/broker/activation/typed-authority
reads reject predecessor1. The older original Jira connection remains independent and untouched.
See [the revoke/reconnect report](../../../docs/reports/jira-byoc-revoke-reconnect-20261120.md).
No additional UI action is needed for this accepted local run. Production and natural-expiry/
stale-backup gates remain; Think/release stay off.
