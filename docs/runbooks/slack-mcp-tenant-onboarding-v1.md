# Slack MCP tenant onboarding V1

> Superseded on 2026-11-06 by native source restoration. This document preserves historical
> qualification evidence; its MCP commands and onboarding instructions are no longer an active
> operating procedure. See [native Slack restoration](../reports/native-ingestion-slack-20261106.md).

- Date: 2026-11-04
- Runtime: local qualification on `integration/v1-mcp-v3`
- Audience: Fyralis operators, frontend/backend engineers and live-source testers
- Scope: public and private Slack channels through Slack MCP; direct and group messages are excluded

## Outcome

A new tenant starts from a Fyralis **Connect Slack** button. The tenant does not paste a token,
client ID, client secret, channel ID or vault passphrase. After Slack consent, Fyralis stores the
user credential under a tenant-scoped encrypted-vault key, validates the live Slack MCP catalog,
inventories every public/private channel visible to that user, emits a token-free worker handoff and
starts the existing MCP ingestion pipeline.

The live qualification completed this flow in Brave for workspace `T0BBMDKU1KP` and user
`U0BCK5BEN00`. Fyralis discovered seven public channels and no DMs, normalized 149 canonical Slack
items, and preserved five threads containing five roots and 13 replies.

## Responsibility boundary

### Fyralis operator: one-time Slack app setup

The Slack app is product infrastructure. It must be configured before any tenant can connect:

1. Create or approve the Fyralis Slack app and enable Slack MCP for it.
2. Register one stable HTTPS callback owned by Fyralis. The local qualification used:

   ```text
   https://angle-briary-valentina.ngrok-free.dev/oauth/slack/callback
   ```

   The ngrok address is disposable. Production must use a stable Fyralis domain.
3. Configure these user-token scopes:

   ```text
   channels:history
   channels:read
   groups:history
   groups:read
   ```

   Do not add IM/MPIM history scopes for this ingestion mode. `mcp:connect` is not needed when
   Fyralis is the MCP client connecting to Slack's MCP server.
4. Store the Slack client ID and client secret in the Fyralis backend secret store. They never
   enter the browser or tenant configuration.
5. Configure a managed tenant credential vault and a durable OAuth state/session store for a hosted
   deployment. The local demo uses an encrypted GPG vault and process-local one-time state.
6. Rotate any Slack client secret exposed during local setup before production reuse.

Slack publishes the following discovery documents; Fyralis reads them at connection time instead
of hardcoding authorization and token endpoints:

```text
https://mcp.slack.com/.well-known/oauth-protected-resource
https://mcp.slack.com/.well-known/oauth-authorization-server
```

Discovery does not register a Slack app, choose Fyralis collection scope or establish tenant
ownership. Those remain installation-owned backend configuration.

### Tenant: UI-only onboarding

The tenant experience is intentionally short:

```text
Fyralis Data sources
        |
        v
    Connect Slack
        |
        v
Slack workspace selection and consent
        |
        v
Fyralis: Connected
```

The tenant:

1. opens **Data sources → Slack**;
2. clicks **Connect Slack**;
3. selects the Slack workspace and reviews the four channel-read scopes; and
4. approves Slack consent.

There is no per-channel credential or channel-ID entry. One consenting user grant inventories all
public channels plus the private channels visible to that user. Fyralis rejects any DM/MPIM
resource before content custody.

## Backend connection sequence

1. The frontend calls `GET /oauth/slack/start`.
2. Fyralis discovers and identity-checks Slack's MCP protected-resource and authorization-server
   metadata.
3. Fyralis intersects Slack's advertised scopes with its fixed four-scope channel-ingestion set.
4. Fyralis issues one unpredictable, one-time state value bound to the tenant and a ten-minute
   expiry.
5. A transition page navigates the browser to Slack and provides a visible **Continue to Slack**
   fallback when automatic navigation is blocked.
6. Slack redirects to `/oauth/slack/callback` with an authorization code and the original state.
7. Fyralis consumes the state before exchanging the code with its server-side client identity.
8. If Slack returns both bot and user credentials, Fyralis selects only the user credential. It
   rejects bot token types and checks the granted user scopes.
9. Fyralis stores the user token under a tenant-derived encrypted-vault key. The frontend never
   receives it.
10. Fyralis resolves the vaulted token into `StreamableHttpMcpClientV1`, exhausts tool discovery and
    validates the exact `slack_read_channel` and `slack_read_thread` argument schemas.
11. Fyralis inventories only `public_channel,private_channel`, rejects IM/MPIM results, and uses
    Slack's authenticated inventory as the authoritative workspace/user identity proof.
12. Fyralis writes a mode-0600 worker configuration containing only the vault reference, workspace,
    user, tool bindings and pinned complete-catalog digest.
13. The ingestion worker reads each authorized channel through Slack MCP, custodies the exact
    credential-free exchange in S3/MinIO, publishes the raw receipt through Kafka, normalizes only a
    qualified response shape and writes canonical Evidence plus thread projections to PostgreSQL.

## Local live-test setup

The tenant never runs these commands. They are local Fyralis operator setup for the disposable UI.

Required backend environment variable names:

```text
FYRALIS_SLACK_CLIENT_ID
FYRALIS_SLACK_CLIENT_SECRET
FYRALIS_SLACK_MCP_DEMO_VAULT_PASSPHRASE
FYRALIS_SLACK_MCP_DEMO_PUBLIC_BASE_URL
```

Start PostgreSQL, pgAdmin, Kafka and MinIO using `deploy/local/ingestion/compose.yaml`, then start the
onboarding server:

```bash
uv run python scripts/run_slack_mcp_onboarding_demo.py --port 8787
```

Open the public HTTPS URL in the tenant's normal browser. After consent, the demo writes:

```text
/tmp/fyralis-slack-mcp-demo/credentials.gpg
/tmp/fyralis-slack-mcp-demo/slack-mcp-ingestion.json
```

The JSON file contains no Slack token. With the vault runtime available, the same backend can run:

```bash
uv run python scripts/run_slack_mcp_ingestion.py inventory \
  --config /tmp/fyralis-slack-mcp-demo/slack-mcp-ingestion.json

uv run python scripts/run_slack_mcp_ingestion.py ingest \
  --config /tmp/fyralis-slack-mcp-demo/slack-mcp-ingestion.json \
  --accept-discovered-channels
```

For a truly fresh local tenant, stop the onboarding process and archive or remove only the
disposable `/tmp/fyralis-slack-mcp-demo` directory before restarting. Do not delete PostgreSQL,
MinIO, Kafka receipts or historical migrations when resetting browser state.

## What the completed live test proved

The 2026-11-04 run proved:

- Slack redirect registration, browser consent and callback completion;
- server-side token exchange with no tenant token copy/paste;
- encrypted tenant credential storage and a token-free worker handoff;
- live Slack MCP catalog discovery and exact read-tool binding;
- seven public-channel inventory results, zero private channels and zero DMs for the test user;
- seven channel-history MCP calls containing 136 messages;
- 149 canonical current source items after thread hydration;
- five complete thread projections with five roots and 13 replies; and
- visible PostgreSQL/pgAdmin landing with immutable raw lineage retained.

The initial calls under the newly observed catalog digest remained `unsupported_shape` until their
seven immutable raw envelopes were checked against the strict parser. All seven yielded the exact
qualified wrapper, channel, timestamp, author and terminal-pagination grammar. Only then was the
new selected-tool profile digest accepted and ingestion repeated. The failed observations remain in the
operational table as evidence of the fail-closed gate.

Inspect the result in pgAdmin at the locally configured port (the qualification environment used
`http://127.0.0.1:55050`) or with:

```sql
SELECT normalization_status, count(*)
FROM connector_runtime.slack_mcp_observations
WHERE source_instance_id = 'slack-mcp:T0BBMDKU1KP'
GROUP BY normalization_status;

SELECT count(*)
FROM evidence.source_items
WHERE source_instance_id = 'slack-mcp:T0BBMDKU1KP';

SELECT member_role, count(*)
FROM evidence.slack_thread_members
WHERE source_instance_id = 'slack-mcp:T0BBMDKU1KP'
GROUP BY member_role;
```

## Failure behavior

- Redirect mismatch: the Fyralis operator must register the exact stable callback once. This is not
  a tenant setting.
- Denied or expired consent: the one-time state is consumed and the tenant starts a new connection.
- Missing/wrong scopes or bot-only token: activation fails before vault handoff.
- Workspace/user mismatch or a DM/MPIM inventory result: activation fails before ingestion.
- MCP tool or complete-catalog drift: raw calls remain custodied as `unsupported_shape`; no
  canonical Evidence is manufactured.
- Slack rate limits: the worker paces calls below the qualified limit and treats `Retry-After` as
  authoritative.

Browser-safe failures contain no token, authorization code, client secret or Slack message body.

## Not yet production-complete

This qualification does not implement hosted multi-tenant deployment, durable distributed OAuth
state, managed-cloud secret storage, refresh/revocation workers, scheduled polling, cursor-bearing
continuation, file ingestion or native edit/delete lifecycle convergence. Those remain explicit
deferred gates; they are not implied by the successful local tenant experience.
