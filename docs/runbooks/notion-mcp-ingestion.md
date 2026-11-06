# Notion MCP ingestion

> Superseded 2026-11-06 by native Notion acquisition. This document is historical
> qualification context; the MCP runner, source modules and example configuration have been
> retired. Do not execute the commands below. Use the retained native page/block/data-source
> acquisition and replay contracts; see the [source-local restoration report](../reports/native-ingestion-notion-20261106.md).

Status: provider-free implementation forward-ported onto V3 custody. A donor-branch personal-
workspace OAuth Free/base run is historical context only and is not inherited as current-branch or
production evidence. Live, paid-capability, file-byte and workspace-token qualification is pending.

## Installation choices

### OAuth — recommended for workspace discovery

1. For production, create a dedicated company-controlled Notion member and grant it only the
   workspace access Fyralis may ingest. A personal member is acceptable for an explicitly scoped
   test workspace when its private pages are intended test data.
2. Copy `docs/runbooks/notion-mcp-live-config.example.json` outside the repository and fill the
   expected workspace, principal ID and company email. Keep `enabled` false initially.
3. Generate a vault key with `openssl rand -base64 32` and expose it only as
   `FYRALIS_NOTION_MCP_VAULT_KEY`.
4. Run `uv run python scripts/run_notion_mcp_ingestion.py discover --config <config>`. The pending
   installation may use placeholder expected IDs; discovery prints the actual credential-free
   workspace/principal preflight so they can be reviewed and pinned before activation.
5. Open the printed Notion authorization URL, choose the intended workspace and approve it. When
   the browser and runner share localhost, the loopback callback is received automatically. If the
   browser cannot reach the runner's loopback address, paste the complete callback URL only into
   the runner's guarded terminal prompt—never into chat, logs or configuration. The callback is
   one-time sensitive input and its `state` and RFC 9207 `iss` values are validated. The MCP SDK
   performs protected-resource discovery, authorization-server
   discovery, dynamic client registration, PKCE and refresh. Fyralis stores the rotating OAuth and
   dynamic-client credentials only in the AES-GCM vault.
   Notion sessions use the hosted server's standard `initialize` negotiation; the newer
   `server/discover` negotiation used by other MCP servers is not selected for Notion.
6. Review the credential-free identity and catalog. Copy the actual workspace/principal IDs and
   approved read-tool names into the config, then rerun `discover` once to obtain the digest for
   that exact selected profile. Pin that profile digest and set `enabled` true. Keep the full
   catalog digest from discovery as audit evidence.
7. Run `ingest --output <proof.json>`. Identity is checked before content calls. The command fails
   if the workspace, dedicated principal, email or catalog differs. It also replays the complete
   run offline before writing the proof summary.

OAuth visibility is exactly the dedicated member's visibility. Do not authorize a personal member
if its personal/private pages must stay outside Fyralis.

### Workspace-owned MCP token — governed reduced coverage

1. A Notion workspace owner creates an MCP token and selects the available read tools.
2. Put it in `FYRALIS_NOTION_MCP_TOKEN`; only the secret reference belongs in configuration.
3. Set `auth_profile` to `workspace_token_governed` and provide at least one approved Notion page or
   database seed URL.
4. Run `discover`, pin the exact read-tool names and digest, then run `ingest`.

This mode traverses seeded content but is not described as full-workspace ingestion. Categories not
exposed by the token catalog remain explicitly `unavailable`, `plan_required`, or `incomplete`.

## Completeness and safety interpretation

- Every run has one disposition for all 15 required categories.
- Sidebar/directory/list cursors are exhausted, including empty pages with a continuation cursor.
- Disclosed pages, folders, databases, data sources, views and mentions are followed to a stable
  opening/closing fixed point. Omitted block-root IDs are retained but cannot be fetched by the
  qualified live `notion-fetch` schema, so any such resource remains incomplete.
- Database rows are accepted as exhaustive only when continuation is safe and two full ordered
  inventories have the same row-ID digest. `has_more` without continuation is `incomplete`.
- Connected-source observations are opt-in and retain their source type; they never become native
  Notion, Slack, Drive or GitHub records.
- Temporary file URLs are excluded from semantic hashes. File-byte custody still requires live
  qualification of the actual file tool response and download behavior.
- No write tool is called. Selected read-tool drift fails closed; unrelated catalog additions stay
  auditable without halting the approved profile.
- The current local runner produces a replay-verified qualification artifact. The reusable custody
  helper places an acquired run into raw custody V3, but no deployed worker currently promotes MCP
  snapshots or observations into canonical Notion Evidence. Native governed acquisition remains
  the canonical completeness path.

The live proof is not complete merely because the command succeeds. Review every category in the
manifest. Free-plan unavailable paid surfaces are acceptable only for the base OAuth gate; the
full-capability gate requires an approved paid workspace with representative data.
