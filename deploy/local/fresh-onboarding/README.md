# Fresh first-time onboarding lab

Human test UI: **https://127.0.0.1:8791/sources**. This is deliberately a different host and port
from the existing https://localhost:8790 environment, so browser session cookies remain separate.
It uses a local self-signed certificate. The separate operator token is in
`/home/sarthak/fyralis-live-qualification/fresh-onboarding-20261118/bootstrap-token` (0600).
Read it locally and enter it in the UI; do not put it in chat, command arguments or screenshots.

Current UI: onboarding v51; other eight managed roles remain v49. Refresh after an update and
sign in again with the same fresh token if prompted. Slack's primary flow creates its app and saves
all three credentials automatically after you supply one temporary app configuration **access**
token and explicitly authorize creation. Generate it at https://api.slack.com/apps → Your App
Configuration Tokens; do not copy its refresh token. This broader token manages your apps in the
chosen workspace and is used once without persistence. It expires after12 hours; revoke it in
Slack when setup is complete. Data consent/selection/approval/activation still follow separately.
Manual manifest creation/import remains available. If an outcome is unknown, check the exact app
name displayed in Fyralis before confirming absence or importing that app; do not repeatedly create.
Delete only unused test apps you own through Slack's portal after review, never shared old apps.

2026-11-19 update: all nine roles are ready after address reconciliation, correct pre-Think
principal binding and v52 Evidence superseded-generation handling. Onboarding remainsv51; other
roles remainv49. Managed Evidence/pre-Think restart preserved four current records and eligibility.
See the local-worker-recovery-slack-lab report; this is bounded recovery, not full cloud qualification.
For fresh Slack app creation without touching the connected Slack here, use the separate
[Slack test lab](../slack-onboarding/README.md).

Docker container addresses can change after laptop restart. Start the three named fresh containers
if needed, then run `scripts/recover_local_onboarding_transport.py` with namespace
`fyralis-fresh-onboarding`, the existing kubectl/kubeconfig and a new protected `--receipt` path,
plus `--object-store-identity /absolute/private/trusted-object-store-identity.json` and
`--apply`. This updates infrastructure addresses and restarts only affected roles, preserving
provider credentials, principal identities, activation and loopback transport policy. A repeat run
with current addresses changes nothing. Check readiness before starting the existing8791 forward.

Start with **GitHub → Connect**, create a separate test App using the generated manifest, then
install it only on a disposable repository. Continue with the other Connect cards, preferably
using separate test apps where supported. Do not reset, revoke or uninstall provider apps/tokens
used by the old environment. Source identity, administrator authority and selected resources are
verified through the ordinary native flow; no old source credential or session has been imported.

The twelve configured families are GitHub, Jira, Slack, Notion, Discord, Telegram, Miro, Fireflies,
Grafana, Figma, Ashby and HiBob. Empty Secrets, a fresh tenant/database and new state volumes make
them start at **Needs setup**, generation1. The source's existing canary bounds are preserved.
Slack/Notion/Miro use guided app custody; Jira's app setup is publisher configuration, not a request
for each customer to create an Atlassian integration. Some pages require provider/account access
we do not have: Ashby/HiBob accounts, Figma quota, app permissions/review, etc. Google Workspace
enterprise authority and AWS account policies were not fabricated; Signal remains unsupported.

**Authorize → choose scope → bounded canary → approve → Activate** is unchanged. Authorization
alone enables no acquisition. After explicit activation the managed poll supervisor discovers the
approved artifact automatically; raw normalization, Evidence, document/Notion projection and
pre-Think roles are already running. The UI shows acquisition checkpoint progress. No source has
been automatically authorized or activated while preparing the lab. Existing ingestion proofs are
reused; this is not fresh live-provider/canonical qualification.

Public provider push cannot reach this loopback endpoint; polling remains source-specific and
public webhook/event checks remain deferred with ingress/domain setup. For Slack, for example,
selected-conversation polling does not establish old-message edit/delete coverage without Events.
GitHub code/indexing's separately paused memory-bound qualification is not resumed by this UI lab;
this deployment wires the native GitHub work-item pipeline, not a new embedding/model service.
Think and route release remain false, and employee access remains deferred.

## Isolation and operation

Namespace: `fyralis-fresh-onboarding`. Persistent Docker infrastructure on the existing kind
network: `fyralis-fresh-postgres`, `fyralis-fresh-kafka`, `fyralis-fresh-s3`, each with its own named
volume and no published host ports. Database roles/passwords, S3 bucket and scoped writer/reader
identities are new. Fixed native provider topic names live on the separate broker. The original
native loopback Kafka proxies target that new broker through the fresh transport Secret; do not
relax the runtime's plaintext-loopback restriction. Raw-reader credentials are GetObject-only;
S3 administrator credentials are not projected into workloads. Local transport is not cloud TLS/
IAM qualification. S3 derived service accounts expire after30 days; renew only this lab's accounts.

The supervised loopback forward is independent of the old UI forward. After restarting the local
cluster and the three fresh containers, run from the repository root if the fresh forward is absent:

```sh
.venv/bin/python scripts/run_local_collaboration_port_forward.py \
  --kubectl /home/sarthak/.local/share/fyralis-qualification/bin/kubectl \
  --kubeconfig /home/sarthak/.local/share/fyralis-qualification/kubeconfig \
  --namespace fyralis-fresh-onboarding --local-port 8791 \
  --log /home/sarthak/fyralis-live-qualification/fresh-onboarding-20261118/port-forward.log
```

The process can run in its own terminal; it follows the ready onboarding pod after restarts. Check
for an existing supervisor before starting another. Do not run reset/bootstrap scripts on either
environment. New policy/profile preparation is available through
`scripts/prepare_local_fresh_onboarding.py --help`; it writes only into a new protected output
directory, accepts secret-free deployment profiles and never applies resources or copies grants.
The example JSON is deployment scaffolding, not an activated source or customer provider identity.

Preparation receipts and retained failed attempts are under the protected fresh qualification
root above. Owner: local qualification maintainer. Keep the lab until human UI testing is complete;
cleanup then removes only this namespace, the three explicitly named fresh containers/volumes and
its forward, after retaining receipts. No existing namespace, provider app or old evidence is part
of that cleanup.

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
