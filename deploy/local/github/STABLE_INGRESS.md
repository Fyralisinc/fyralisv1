# Stable GitHub ingress handoff

Local prerequisites are implemented and qualified. Public activation is externally blocked: the
administrator confirms there is no registered domain and nothing managed in Cloudflare. No account
access or credentials are available in this environment. No domain,
account, subscription or placeholder tunnel token was created by the agent. The current temporary
URL remains active while this handoff is pending.

## What the administrator needs to supply

1. Register a domain you will own for Fyralis. [Cloudflare Registrar](https://www.cloudflare.com/domains/)
   is one option; another registrar works too. Registration/billing stays with the administrator.
   We will use **`connect.<registered-domain>`**, one level below that zone, for onboarding and
   `/webhooks/github`. No particular domain availability or purchase price is assumed.
2. Create or use a [Cloudflare account](https://dash.cloudflare.com/sign-up),
   [add the domain](https://developers.cloudflare.com/fundamentals/manage-domains/add-site/) and
   complete the instructed nameserver change if registered elsewhere. Wait for the zone to be active.
3. Preferred setup access: create a short-lived [API token](https://dash.cloudflare.com/profile/api-tokens)
   scoped to that one account/zone with **Account → Cloudflare Tunnel → Edit**, **Zone → DNS → Edit**,
   and **Zone → Zone → Read**. The last permission permits deriving zone/account IDs from the domain.
   Save it in a mode-0600 local file outside Git, for example
   `/home/sarthak/.local/share/fyralis-qualification/cloudflare-setup.token`.
   Provide only its path and the domain in chat. Do not send the token value or a Global API key.

Cloudflare documents tunnel/DNS setup permissions and API calls in
[Create a tunnel using the API](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/get-started/create-remote-tunnel-api/).
Alternatively, the administrator can create the named tunnel/routes/DNS below in their dashboard
and supply only that tunnel's runtime token in a protected local file. This avoids granting setup
API access, but the exact configuration still needs readback/qualification.

The setup API token is not a runtime credential and is never mounted in a connector. It can be
revoked after verified setup. Runtime uses only the named tunnel's token, stored in a Kubernetes
Secret and mounted as a file. Existing GitHub credentials/consent are reused.

## Exact named-tunnel configuration

Create one remotely managed tunnel named `fyralis-github` (`config_src: cloudflare`). Read back and
retain its UUID; do not create a new tunnel when merely restarting a connector. Generate its API
configuration body after substituting the owned hostname:

```bash
PYTHONPATH=src:. .venv/bin/python scripts/render_local_github_tunnel_config.py \
  --hostname connect.YOUR-REGISTERED-DOMAIN > /absolute/private/tunnel-config.json
```

Use the real lowercase hostname in place of the explanatory uppercase placeholder. The renderer
rejects schemes, wildcards, paths and temporary trycloudflare hostnames. It emits:

- Exact `/webhooks/github` route → `http://github-webhook.fyralis-github.svc.cluster.local:8788`.
- Remaining paths on the same hostname →
  `https://github-onboarding.fyralis-github.svc.cluster.local:8443`, with `originServerName: localhost`,
  `caPool: /etc/cloudflared/origin-ca/tls.crt` and TLS verification enabled.
- Final catch-all → HTTP 404 for unrelated hostnames.

Apply the JSON with `PUT /accounts/{account_id}/cfd_tunnel/{tunnel_id}/configurations` and read it
back. The account ID comes from the selected zone, not customer-typed opaque IDs. Create/read back
a proxied CNAME for `connect.<domain>` pointing to `<tunnel-id>.cfargotunnel.com`. Do not replace an
unrelated existing record. The webhook path must not require interactive Cloudflare Access login;
GitHub authenticates through its webhook signature. Onboarding retains operator authentication.
See [origin TLS parameters](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/configure-tunnels/origin-parameters/).

Read the named tunnel's runtime token using the setup API or dashboard, put only that value in a
protected local file, then create the Kubernetes Secret without displaying its value:

```bash
kubectl -n fyralis-github create secret generic cloudflare-tunnel \
  --from-file=token=/absolute/private/cloudflare-tunnel.token \
  --dry-run=client -o yaml | kubectl -n fyralis-github apply -f -
kubectl apply -f deploy/local/github/named-tunnel.yaml
kubectl -n fyralis-github rollout status deployment/github-cloudflared
```

Use the qualification kubeconfig/context from README for these commands. The manifest has two
replicas, rolling updates with maxUnavailable=0, a digest-pinned official cloudflared image, a
token-file mount and only the public origin CA certificate. It mounts no GitHub credentials or
service-account token. `/ready` reflects an active Cloudflare connection; `/metrics` liveness avoids
restarting solely because the edge is unreachable. The manifest was server-validated but is
**not applied** without real credentials. Two pods on this single node do not establish node HA.

## Cutover and executable completion gate

1. Verify the named route and both connected replicas before changing GitHub. Preserve the current
   quick tunnel and a protected copy of the old runtime config for rollback.
2. Change onboarding `origin` in the private runtime file and ConfigMap to `https://connect.<domain>`;
   validate with the existing runtime loader, then restart `deployment/github-onboarding`. Its PVC,
   App Secret, database and Service stay intact. Operator sessions are in memory and require login
   after server replacement; no new GitHub installation consent is needed.
3. Run `scripts/qualify_local_github_public_ingress.py --origin https://connect.<domain>` with
   `PYTHONPATH=src:. .venv/bin/python`. It verifies public health/current authority, updates/read-backs
   the exact App webhook URL and requests one provider-native redelivery. Require provider 204,
   exact raw/control custody and fresh provider work lineage into canonical Evidence.
4. Delete one connector pod and roll out the connector Deployment. Require connected replacements,
   unchanged DNS/tunnel UUID/webhook URL and a second provider-native delivery/lineage proof. Record
   interruptions honestly; do not reset source generations, offsets, checkpoints or permissions.
5. Rotate the token for this same tunnel when testing credential rotation, update the Secret and
   restart the connector Deployment. Token files are read at process startup. Verify replacements
   before retiring old connectors. Revocation/reconnect and real outage behavior need live proof.
6. Only after these gates pass, stop the old host quick-tunnel process, HTTPS router and loopback
   forward. Convert the webhook Service from NodePort to ClusterIP in `ingestion.yaml` and the
   deployed Service, removing nodePort 30788. Keep historical receipts/logs as evidence. Update the
   App Homepage navigation link to the stable origin if desired; Manifest registration redirects
   derive from the new origin, not an OAuth callback setting.

Temporary-bridge owner: source-ingestion integration/root. Removal gate: steps 1–4 pass on the
owned hostname, then remove the host bridge and webhook NodePort in the same cutover. This is an
explicit transition, not a permanent second ingress architecture. Do not remove the working bridge
while the account/domain prerequisite is unresolved.

## What is already proved locally

`scripts/qualify_local_github_managed_ingress.py` validates the generated config with the actual
pinned cloudflared binary in a network-disabled container, checks five routing cases and probes
the real Kubernetes Services before/after onboarding/webhook pod replacement. It verifies trusted
origin TLS, untrusted-CA rejection, operator-auth rejection, good/bad signature handling and exact
completed control receipts with unchanged canonical counts/checkpoints. `connect.fyralis.invalid`
is a reserved test label, not a public hostname or proof of a Cloudflare connection.

The existing temporary public endpoint is separately requalified with real GitHub-native redelivery
after this migration. That does not qualify named-tunnel connectivity, stable public DNS, connector
restart/rotation or production HA. See
[the dated report](../../../docs/reports/github-managed-ingress-20261114.md) for precise evidence.
