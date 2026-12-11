# Isolated first-time Slack test

Open **https://127.0.0.2:8792/sources/slack/setup**. This literal loopback hostname has a separate
browser cookie from both localhost8790 and127.0.0.1:8791. Accept the local self-signed certificate
if prompted. Sign in at https://127.0.0.2:8792/ using the new protected file:

`/home/sarthak/fyralis-live-qualification/slack-onboarding-20261119/bootstrap-token`

Read it locally and enter only in Fyralis; do not share it in chat or screenshots. This is the
Fyralis operator token, distinct from Slack's app configuration access token.

1. Start at **Allow app creation in Slack**. Follow its link to Your App Configuration Tokens.
2. Generate an access token for the intended test workspace. Enter only the access token in
   Fyralis, confirm authorization and click **Create Slack app and save credentials**. No refresh
   token, Client ID, Client secret or Signing Secret copy is needed on this primary path.
3. Wait for credential projection, then click **Connect Slack** and approve workspace access.
4. Select only a disposable test conversation, save scope, run the bounded canary, review/approve
   and activate. Acquisition starts only after explicit activation; the managed native roles are
   already present. Public event delivery remains deferred, so this lab does not prove Slack
   old-message edit/delete coverage without a reachable Events endpoint.

Use the newly generated app. Do not reset, disconnect, replace or uninstall apps/tokens used by
existing installations. A fresh customer-owned app avoids overwriting prior app callback URLs.
The app-management token is broader than data authorization, expires after12 hours and is not
persisted by Fyralis. Revoke it through Slack when finished. If creation outcome is unknown, follow
Fyralis's exact app-name reconciliation instructions rather than creating repeatedly.

The Slack/Notion shared configuration also exposes an unused Notion setup; this acceptance run
is for Slack. No old provider credential, grant, session or source identity was copied. Eight
managed roles are ready. The general document-projection workload is omitted because it has no
supported configured source here; Slack canonical/pre-Think and Notion aggregate paths are reused.
Think and route release stay false. Employee login/access and public domain setup remain deferred.

## Isolation, restart and cleanup

Namespace `fyralis-slack-onboarding`, tenant `tenant-slack-onboarding-20261119`, separate PostgreSQL,
Kafka and S3-compatible Docker containers/volumes named `fyralis-slack-{postgres,kafka,s3}` (volumes
use `-data`). No infrastructure host ports are published. App/token Secrets start empty; all source
state PVCs, scoped database accounts, storage writer/reader identities and broker offsets are new.
Local TLS/plaintext proxy topology is not target-cloud security qualification.

After a laptop restart, start only this lab's three containers if necessary. Docker addresses may
change. From the repo root run the infrastructure-only reconciler with a new receipt path:

```sh
.venv/bin/python scripts/recover_local_onboarding_transport.py \
  --namespace fyralis-slack-onboarding \
  --object-store-identity /absolute/private/trusted-object-store-identity.json \
  --kubectl /home/sarthak/.local/share/fyralis-qualification/bin/kubectl \
  --kubeconfig /home/sarthak/.local/share/fyralis-qualification/kubeconfig \
  --receipt /home/sarthak/fyralis-live-qualification/slack-onboarding-20261119/resume-NEW.json \
  --apply
```

It changes only local database/transport addresses and restarts affected lab roles. It preserves
provider credentials, database principals, Kafka loopback policy, state and activation. It is an
explicit local resume operation, not an automatic host reboot daemon. Wait for workloads to become
ready, then start the forward only if its existing supervisor is absent:

```sh
.venv/bin/python scripts/run_local_collaboration_port_forward.py \
  --kubectl /home/sarthak/.local/share/fyralis-qualification/bin/kubectl \
  --kubeconfig /home/sarthak/.local/share/fyralis-qualification/kubeconfig \
  --namespace fyralis-slack-onboarding --local-port 8792 --local-address 127.0.0.2 \
  --log /home/sarthak/fyralis-live-qualification/slack-onboarding-20261119/port-forward.log
```

Do not run create/bootstrap scripts on an existing lab. Secret-free reproducible profiles:
`.venv/bin/python -m scripts.prepare_local_slack_onboarding --output-directory NEW_DIRECTORY`.
Provision each infrastructure Secret using the emitted `database-principals.json`; pre-Think uses
`identity-repair-redrive`, never `source-runtime`. Follow existing database policy and scoped raw
writer/reader setup. Credentials remain outside the repo.

Cleanup owner: local qualification maintainer. After human acceptance is finished, retain receipts
and explicitly remove only this namespace, its named three containers/volumes and dedicated
forward. Provider test-app cleanup is a separate administrator action. Preserve every old namespace,
provider app, connection and historical failed-run artifact. Qualification evidence is under the
protected directory above and `worker-recovery-20261119` alongside it.

December 2 recovery safeguard: both dry runs and apply require a prior trusted private JSON
receipt with `object_container_id` (the full Docker ID) and `mounts` (the original Docker Mounts
array). Use retained healthy provisioning/recovery evidence; do not bless the current container
solely to pass the check. Keep secret-bearing historical snapshots private. The reconciler checks
ID, mounts and running state, authenticates a bounded read-only bucket HEAD using the existing
storage credentials at the verified destination, and rechecks identity/address before mutation.
A failed preflight changes no Secret or workload. Run without `--apply` first. An apply replaces
workloads and may resume existing authorized work; it is not permission to resume paused work.
It does not clear ACTION_REQUIRED: use native source verification/canary/review/activation after
transport correction. A successful HEAD does not prove code publication or reboot-safe operation.
