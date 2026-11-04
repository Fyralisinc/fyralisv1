# Disposable local ingestion infrastructure

This stack provides local PostgreSQL, pgAdmin, Kafka and S3-compatible raw custody for Fyralis V1
connector qualification. It starts no Fyralis application role, connects to no source by itself and
runs no model. Every port binds only to loopback. The host-side Slack MCP runner is the only process
that receives the Slack OAuth token.

Use synthetic credentials and synthetic or sanitized data only:

```bash
cd deploy/local/ingestion
cp .env.example .env
# Fill both blank credential values with new disposable local values.
docker compose config --quiet
docker compose up -d --wait postgres pgadmin kafka minio
docker compose run --rm kafka-init
docker compose run --rm minio-init
docker compose ps
```

Apply the exact installed migration set to local PostgreSQL:

```bash
set -a
. ./deploy/local/ingestion/.env
set +a
export FYRALIS_DATABASE_URL="postgresql://fyralis:${FYRALIS_LOCAL_POSTGRES_PASSWORD}@127.0.0.1:${FYRALIS_LOCAL_POSTGRES_PORT:-5432}/fyralis"
export FYRALIS_EXPECTED_MIGRATION_SET_DIGEST=276c8079a89c0b461ac9fbd3115d08f9c948cbd925cba8719c9f8138c9bae101
export FYRALIS_MIGRATION_ATTEMPT_ID=0123456789abcdef0123456789abcdef
uv run fyralis migrations apply
```

Kafka auto-topic creation is disabled. The one-shot `kafka-init` service creates exactly the topics
in `topics.txt`. The one-shot `minio-init` service creates the raw bucket and enables versioning.
All three images are pinned by digest. On the reference four-core development host, first-time
creation of all twenty-two currently active topics takes about one minute. That is stack initialization, not
signal-processing latency.

For a local S3-adapter test, expose the same synthetic values through the standard AWS SDK
credential chain; Fyralis does not accept credentials in `S3RawObjectStoreConfig`:

```bash
cd ../../..
set -a
. ./deploy/local/ingestion/.env
set +a
export AWS_ACCESS_KEY_ID="$FYRALIS_LOCAL_MINIO_ROOT_USER"
export AWS_SECRET_ACCESS_KEY="$FYRALIS_LOCAL_MINIO_ROOT_PASSWORD"
export AWS_EC2_METADATA_DISABLED=true
export AWS_DEFAULT_REGION=us-east-1
export FYRALIS_MINIO_INTEGRATION=1
pytest tests/connectors/test_s3_raw_object_store.py
```

## Slack MCP browser onboarding demo

The default demo path no longer starts with a pre-issued token in an environment variable. It
starts with a tenant-facing **Connect Slack** page, discovers Slack's OAuth metadata, completes the
user-token consent flow, stores the token in a tenant-namespaced encrypted local vault and writes a
private token-free configuration that the existing ingestion runner can consume.

This is intentionally a loopback throwaway experience, not a production web service. OAuth state
is memory-local, one process represents one tenant, the vault uses the existing local GPG adapter,
and no scheduler or refresh-token worker is included.

In the Slack app configuration:

1. enable Slack MCP for the internal or Marketplace app;
2. configure only the user scopes `channels:history`, `channels:read`, `groups:history` and
   `groups:read`; and
3. add the exact callback URL shown by the demo. For a public HTTPS tunnel forwarding local port
   `8787`, it is `<public-base-url>/oauth/slack/callback`.

Start the local services as described above, then run the browser onboarding:

```bash
export FYRALIS_SLACK_CLIENT_ID='replace-with-app-client-id'
export FYRALIS_SLACK_CLIENT_SECRET='replace-with-app-client-secret'
export FYRALIS_SLACK_MCP_DEMO_VAULT_PASSPHRASE='replace-with-a-disposable-strong-passphrase'
export FYRALIS_SLACK_MCP_DEMO_PUBLIC_BASE_URL='https://replace-with-your-tunnel.example'

uv run python scripts/run_slack_mcp_onboarding_demo.py --port 8787
```

Open `http://127.0.0.1:8787`, click **Connect Slack**, choose the workspace and approve the four
channel scopes. The backend reads both standard metadata documents at runtime:

```text
https://mcp.slack.com/.well-known/oauth-protected-resource
https://mcp.slack.com/.well-known/oauth-authorization-server
```

After callback it verifies the OAuth workspace/user against channel inventory, rejects DM/MPIM
resources, resolves the vaulted token into `StreamableHttpMcpClientV1`, exhausts tool discovery,
checks the exact channel/thread argument schemas and pins the resulting catalog digest. It writes:

```text
/tmp/fyralis-slack-mcp-demo/credentials.gpg
/tmp/fyralis-slack-mcp-demo/slack-mcp-ingestion.json
```

The JSON file contains only a tenant-scoped vault reference, never the access token. With the vault
passphrase still present, inspect inventory or begin the existing custody/normalization flow:

```bash
uv run python scripts/run_slack_mcp_ingestion.py inventory \
  --config /tmp/fyralis-slack-mcp-demo/slack-mcp-ingestion.json

uv run python scripts/run_slack_mcp_ingestion.py ingest \
  --config /tmp/fyralis-slack-mcp-demo/slack-mcp-ingestion.json
```

Delete the disposable vault and handoff files after the local exercise. Slack token revocation is a
separate provider action.

## Slack MCP environment-token escape hatch

Install the local Kafka/S3 runtime dependencies:

```bash
uv sync --extra ingestion-runtime
```

For non-browser local debugging, an already-issued user access token can still be supplied only in
the host shell:

```bash
export FYRALIS_SLACK_MCP_ACCESS_TOKEN='replace-with-user-oauth-token'
```

The OAuth **user token** needs `channels:history`, `groups:history`, `channels:read` and
`groups:read`. Fyralis inventories every non-archived public channel and every private channel
visible to that user, then ingests their content through MCP. It never requests, inventories or
ingests IM or MPIM resources. Slack's `mcp:connect` scope is bot-only for adding external MCP
servers to Slackbot; it is not required when Fyralis connects to Slack's MCP server. Every private
channel receives its own required Fyralis compartment.

Copy the source configuration, add only the verified workspace and user IDs, and discover the exact
tools visible to this token:

```bash
cp deploy/local/ingestion/slack-mcp.example.json /tmp/slack-mcp.json
uv run python scripts/run_slack_mcp_ingestion.py discover --config /tmp/slack-mcp.json \
  > /tmp/slack-mcp-tools.json
```

Use `/tmp/slack-mcp-tools.json` to replace the tool names and argument names in the configuration,
then pin its `catalog_digest` as `expected_tool_catalog_digest`. Tool discovery is runtime-bound;
the runner deliberately does not guess Slack's current tool names or schemas.

Inspect the automatically derived public/private authority before ingestion:

```bash
uv run python scripts/run_slack_mcp_ingestion.py inventory --config /tmp/slack-mcp.json
```

Inventory uses Slack's cursor-paginated `conversations.list` control-plane method with only
`public_channel,private_channel`. No message content is acquired there. Public channels receive no
extra compartment; a private channel receives `slack-private-channel:<channel-id>`. Ingestion
repeats and identity-checks this inventory before any MCP content call.

Make MinIO credentials available through the standard AWS SDK chain and ingest:

```bash
export AWS_ACCESS_KEY_ID="$FYRALIS_LOCAL_MINIO_ROOT_USER"
export AWS_SECRET_ACCESS_KEY="$FYRALIS_LOCAL_MINIO_ROOT_PASSWORD"
export AWS_EC2_METADATA_DISABLED=true
export AWS_DEFAULT_REGION=us-east-1
export FYRALIS_S3_ENDPOINT_URL=http://127.0.0.1:9000
export FYRALIS_KAFKA_BOOTSTRAP=127.0.0.1:9092
uv run python scripts/run_slack_mcp_ingestion.py ingest --config /tmp/slack-mcp.json
```

Calls are paced at no more than 48 per minute by default, below Slack's documented Tier 3
50+-calls/minute read-channel/read-thread limit. `Retry-After` remains authoritative when the MCP
server applies a narrower limit.

To hydrate thread roots already present in normalized channel observations without refetching
channel history, run:

```bash
uv run python scripts/run_slack_mcp_ingestion.py threads --config /tmp/slack-mcp.json
```

This reuses only qualified stored roots, calls the configured `slack_read_thread` tool, custodies
each reply result and then creates reply Evidence plus complete thread membership projections.

If a newly qualified parser must be applied to already custodied calls, use an explicit channel
authority snapshot from the original acquisition and replay the immutable Kafka/S3 lineage without
calling Slack again:

```bash
uv run python scripts/run_slack_mcp_ingestion.py replay --config /tmp/slack-mcp-replay.json
```

Replay never auto-discovers or guesses channel access. Its configuration must list the exact public
and private channels, including every private compartment, that were authorized when captured.

Every successful MCP call is first visible in:

```sql
SELECT observed_at, resource_kind, resource_id, tool_name, normalization_status,
       normalization_detail, raw_object_key
FROM connector_runtime.slack_mcp_observations
ORDER BY observed_at DESC;
```

Qualified structured or catalog-bound rendered messages appear in `evidence.items`. Confirm their
canonical heads with:

```sql
SELECT split_part(source_item_key, ':', 1) AS channel_id, count(*)
FROM evidence.source_items
WHERE source_instance_id = 'slack:local-mcp'
GROUP BY 1
ORDER BY 1;
```

Normal messages have no thread membership; thread roots and replies can be inspected with:

```sql
SELECT thread.channel_id, thread.root_timestamp, member.member_role,
       member.message_timestamp, item.content
FROM evidence.slack_threads AS thread
JOIN evidence.slack_thread_members AS member
  USING (tenant_id, source_instance_id, workspace_id, channel_id, root_timestamp)
JOIN evidence.source_items AS head
  ON head.tenant_id = member.tenant_id
 AND head.source_instance_id = member.source_instance_id
 AND head.source_item_key = member.message_source_item_key
JOIN evidence.items AS item
  ON item.tenant_id = head.tenant_id
 AND item.evidence_id = head.current_head_evidence_id
ORDER BY thread.channel_id, thread.root_timestamp, member.message_timestamp;
```

Slack documents its MCP output as human-readable. Fyralis accepts rendered text only for an
explicitly qualified Slack server version and complete tool-catalog digest. The parser requires the
exact JSON wrapper, channel authority, labelled message timestamps, author IDs and terminal
channel/thread pagination observed for that catalog. Any drift or ambiguity remains
`unsupported_shape`; an LLM is never used to manufacture message identity. A broad Slack grant may
expose many tools, but this runner's call authority remains limited to the configured read-channel
and read-thread names and its inventory still rejects IM/MPIM resources.

## pgAdmin

Open `http://127.0.0.1:${FYRALIS_LOCAL_PGADMIN_PORT:-5050}` (the default is
<http://127.0.0.1:5050>) and sign in with `FYRALIS_LOCAL_PGADMIN_EMAIL` and
`FYRALIS_LOCAL_PGADMIN_PASSWORD`. The `Fyralis local` server is pre-registered. Enter
`FYRALIS_LOCAL_POSTGRES_PASSWORD` when pgAdmin first connects.

The host ports are configurable because local development databases often already occupy 5432 or
5050. Only the host-side URL changes; pgAdmin continues to reach PostgreSQL as `postgres:5432`
inside the Compose network.

Destroy the complete local environment, including its Kafka and MinIO data:

```bash
cd deploy/local/ingestion
docker compose down --volumes --remove-orphans
rm .env
```

Do not reuse these root credentials, OAuth tokens, volumes, or artifacts for production.
